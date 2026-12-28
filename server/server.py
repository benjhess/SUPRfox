#!/usr/bin/env python3
"""SUPRfox web server: the browser interface for the local image, video, music and speech models. It runs next to ComfyUI on the same machine.

For every job the server starts suprfox.py, the same script an agent uses, and ComfyUI remains the only queue. Progress comes through
ComfyUI's WebSocket, the log from ComfyUI's log file. Needs aiohttp, Pillow and numpy, which are all part of ComfyUI's Python environment.
Settings: see skills/suprfox/scripts/gtconfig.py. Start it with "manage.py start", or directly with "python server/server.py".
"""
import asyncio, contextvars, copy, ipaddress, json, os, re, shutil, socket, statistics, subprocess, sys, time, urllib.parse, uuid
from aiohttp import web, ClientSession, ClientTimeout, WSMsgType

ROOT = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(ROOT)
SCRIPTS = os.path.join(REPO, "skills", "suprfox", "scripts")
sys.path[:0] = [SCRIPTS, ROOT]     # the portable Python of ComfyUI does not add the folder of the script by itself
import gtconfig

DATA = gtconfig.get("data_dir")
OUT = os.path.join(DATA, "outputs")
UP = os.path.join(DATA, "uploads")
LORA_DIR = os.path.join(DATA, "loras")
VOICE_DIR = os.path.join(DATA, "voices")      # voices for speech output: one shortened clip per voice, the list is in voices.json
FONT_DIR = os.path.join(DATA, "fonts")        # custom fonts for text clips: one entry in fonts.json per file
LUT_DIR = os.path.join(DATA, "luts")          # imported LUTs (.cube) for the Look tab: ID.cube, plus one entry in luts.json
FONT_MAX = 30 * 2**20
STATIC = os.path.join(ROOT, "static")
COMFY = gtconfig.get("comfy_url").rstrip("/")
COMFY_DIR = gtconfig.get("comfy_dir")
COMFY_OUT = gtconfig.get("comfy_output_dir")
COMFY_IN = gtconfig.get("comfy_input_dir")
COMFY_LOG = os.path.join(gtconfig.get("logs_dir"), "comfyui.log")
MANAGE = os.path.join(REPO, "manage.py")
# ComfyUI can only be started from the web interface if it is installed here
COMFY_LOCAL = urllib.parse.urlsplit(COMFY).hostname in ("127.0.0.1", "localhost", "::1") and os.path.isfile(os.path.join(COMFY_DIR, "main.py"))
HOST = gtconfig.get("studio_listen")
PORT = gtconfig.get("studio_port")
# The "LoRA" tab (training your own LoRAs) and the LoRA picker in the image form are experimental and hidden by default: reference images do the
# same job for characters and locations with far less effort. "manage.py config set lora_tab true" shows them after a restart of the server.
# The endpoints under /api/loras and the lora-train command are available in any case.
LORA_TAB = gtconfig.get("lora_tab")
CLI = os.path.join(SCRIPTS, "suprfox.py")
os.environ["COMFY_HOST"] = COMFY
gtconfig.find_tools()
for d in (OUT, UP, LORA_DIR):
    os.makedirs(d, exist_ok=True)

import suprfox as cli     # the command line script: model tables, defaults and limits
import gst                  # the Studio: project model, looks and export of the video editor
import find                 # the search in history and log

IMG_EXT = (".png", ".jpg", ".jpeg", ".webp")
VID_EXT = (".mp4", ".webm", ".mov", ".mkv")
AUD_EXT = (".wav", ".mp3", ".flac", ".m4a", ".ogg", ".aac")

# ---------------------------------------------------------------- Model catalog (texts for the web UI)

IMAGE_INFO = {
    "klein": ("FLUX.3 Klein", "Allrounder", "Fast and versatile, good for start images.", "ref_image_0", 6, "FLUX Kommunity, commercial use only below USD 5M in annual revenue and with content filters"),
    "klein-base": ("FLUX.3 Klein Base", "Thorough", "50 steps, slower, follows difficult prompts more closely.", "ref_image_0", 6, "FLUX Kommunity, commercial use only below USD 5M in annual revenue and with content filters"),
    "moss": ("MOSS-Image", "Photographic", "Looks like a real photo. When editing, it noticeably reworks the image.", "", 10, "Apache 2.0, free to use"),
    "moss-uncensored": ("MOSS-Image Uncensored", "Uncensored", "MOSS with an uncensored LoRA, same image quality.", "", 10, "Apache 2.0, free to use"),
    "krea": ("Krea 2 Turbo", "Fast", "Sharp and clean in 8 steps. Reference images only set the style.", "style", 3, "Krea 2 Community, commercial use only below USD 1M in annual revenue"),
    "krea-raw": ("Krea 2 Raw", "Rich in detail", "52 steps, stronger colors. No reference images.", None, 0, "Krea 2 Community, commercial use only below USD 1M in annual revenue"),
    "krea-uncensored": ("Krea 2 Uncensored", "Uncensored", "Uncensored version of Krea 2 Turbo.", "style", 3, "Krea 2 Community, commercial use only below USD 1M in annual revenue"),
    "qwen": ("Qwen-Image 2.1", "Most precise editing", "Looks like a press photo. When editing, it changes only what you ask for.", "image1", 16, "Qwen Research, non-commercial only"),
    "qwen-turbo": ("Qwen-Image 2.1 Turbo", "Fast", "Like Qwen, but in 8 steps. Can combine several reference images.", "image1", 16, "Qwen Research, non-commercial only"),
    "qwen-uncensored": ("Qwen 2.1 Uncensored", "Uncensored", "Uncensored finetune, more colorful and smoother. Try several seeds.", "image1", 16, "Qwen Research, non-commercial only"),
    "qwen-uncensored-turbo": ("Qwen 2.1 Uncensored Turbo", "Uncensored, fast", "Uncensored in 8 steps, a few seconds per image.", "image1", 16, "Qwen Research, non-commercial only"),
    "flux2": ("FLUX.2 dev", "Many references", "Large FLUX model, follows long prompts closely and mixes up to 10 reference images.", "", 10, "FLUX Non-Commercial, the model only for non-commercial purposes, its pictures for any"),
    "flux2-turbo": ("FLUX.2 dev Turbo", "Fast", "FLUX.2 dev in 8 steps instead of 20, slightly less refined.", "", 10, "FLUX Non-Commercial, the model only for non-commercial purposes, its pictures for any"),
    "h3image": ("MiniMax H3 Image", "2K, editing", "Renders directly at 2048 pixels, very clean with lettering. Edits images and mixes up to 8 references.", "picture1", 8, "MiniMax H3 Image Community (excludes the EU, UK, South Korea and USA)"),
    "h3image-swap": ("H3 Image Person Swap", "Swap person", "Puts the person from image 2 in the place of the person in image 1. Needs "
                                                                   "exactly 2 images, the prompt is already filled in.", "picture1", 2, "MiniMax H3 Image Community (excludes the EU, UK, South Korea and USA)"),
    "zimage": ("Z-Image", "Thorough", "The large Z-Image with 25 steps and a negative prompt. Versatile, good with styles.", None, 4, "Apache 2.0, free to use"),
    "zimage-turbo": ("Z-Image Turbo", "Very fast", "Photorealistic in 8 steps, a few seconds per image.", None, 4, "Apache 2.0, free to use"),
    "zimage-turbo-uncensored": ("Z-Image Turbo Uncensored", "Uncensored, fast", "Z-Image Turbo with an uncensored LoRA and an uncensored language model.", None, 4, "Apache 2.0 (base model), the LoRA states no license"),
    "ideogram4": ("Ideogram 4", "Lettering and design", "Strong with lettering, posters and logos. Works best with “Enhance prompt automatically”.", None, 4, "Ideogram Non-Commercial, non-commercial only"),
    "ideogram4-turbo": ("Ideogram 4 Turbo", "Fast", "Ideogram 4 in 12 steps instead of 20.", None, 4, "Ideogram Non-Commercial, non-commercial only"),
    "ideogram46": ("Ideogram 4.6", "Lettering, design, editing", "Successor to Ideogram 4, done in 12 steps. Also edits images and keeps "
                                                                  "everything that should not change pixel-perfect.", "", 4, "Ideogram 4.6 Non-Commercial, commercial use only below USD 1M in annual revenue"),
    "ernie": ("ERNIE-Image", "Text in images", "From Baidu. Good with lettering (including Chinese), posters and comics.", None, 4, "Apache 2.0, free to use"),
    "ernie-turbo": ("ERNIE-Image Turbo", "Fast", "ERNIE-Image in 8 steps instead of 20.", None, 4, "Apache 2.0, free to use"),
    "ernie-uncensored": ("ERNIE-Image Uncensored", "Uncensored", "ERNIE-Image with an abliterated language model that no longer refuses prompts. "
                                                                 "It still cannot draw what the image model never learned.", None, 4, "Baidu ERNIE-Image license"),
    "ernie-turbo-uncensored": ("ERNIE-Image Turbo Uncensored", "Uncensored, fast", "The uncensored version in 8 steps.", None, 4, "Baidu ERNIE-Image license"),
    "glm": ("GLM-Image", "Knowledge and lettering", "From Zhipu. Strong with infographics, diagrams and long text in images, also edits images. Slow, "
                                               "because its 33 GB are loaded in two halves on every run.", "", 4, "MIT, free to use"),
    "ming": ("Ming-Image 0.2 Design", "Graphics and layout", "Built for posters, user interfaces and graphic design with clean lettering. Also edits "
                                                           "images (up to 8 references).", "", 8, "MIT, free to use"),
}
VIDEO_INFO = {
    "ltx": ("LTX-2.5", "Fast, with sound", "Picture and sound in one pass. The only model for Layout to Render.", "LTX-2.x Community, commercial use only below USD 10M in annual revenue"),
    "ltx-uncensored": ("LTX-2.5 Uncensored", "Uncensored", "Uncensored finetune of LTX-2.5.", "LTX-2.x Community (base model), the finetune states no license"),
    "h3": ("MiniMax H3", "Best quality", "Very good motion and speech, also in languages other than English. Always 24 frames per second, up to 15 s.", "MiniMax H3 Community (excludes the EU, UK, South Korea and "
                                                                                                                                     "USA)"),
    "h3-ref": ("MiniMax H3 Reference", "With references", "For people, locations, objects and look from reference images, plus reference videos and "
                                                      "reference audio. Start and end image work in addition.", "MiniMax H3 Community (excludes the EU, UK, South Korea and "
                                                                                                                                                                                                    "USA)"),
}
UPSCALE_INFO = {
    "seedvr2": ("SeedVR2 7B", "True to the original", "Sharpens and enlarges in one step, stays true to the original and invents nothing.", "Apache 2.0, free to use"),
    "zimage": ("Z-Image-Turbo 2K", "Creative", "Redraws the enlarged image and invents fine details. Can change faces slightly.", "Apache 2.0, free to use"),
}
SELECT_INFO = {"sam": "SAM 3.1", "birefnet": "BiRefNet v2"}
NOISE = ("[assets-event]", "assets.seed", "Seeder start", "Asset scan [", "Fast scan complete", "Scan((", "model compiler graph breaks")
PHASES = (("YuE2GenerateABC", "Writing the score"), ("YuE2GenerateMusic", "Composing music"), ("SheetSage", "Picking out the melody"),
          ("TrainLora", "Training LoRA"), ("TextGenerate", "Captioning images"), ("SAM3", "Tracking the selection"), ("RemoveBackground", "Cutting out the subject"), ("FrameInterpolate", "Creating in-between frames"),
          ("VideoDeflicker", "Deflickering"), ("TrainingDataset", "Preparing training images"),
          ("LoraDataset", "Preparing training images"), ("Sampler", "Creating the image"), ("Decode", "Developing"), ("Save", "Saving"), ("TextEncode", "Reading the prompt"),
          ("H3", "Reading the prompt"), ("Loader", "Loading the model"), ("Upscale", "Upscaling"), ("Load", "Loading references"))
WEIGHTS = (("SAM3_VideoTrack", 60), ("FrameInterpolate", 100), ("VideoDeflicker", 100), ("YuE2GenerateABC", 60), ("YuE2GenerateMusic", 160), ("SheetSage", 30), ("TrainLora", 2000), ("TextGenerate", 20), ("TrainingDataset", 30), ("Sampler", 100), ("Decode", 15), ("TextEncode", 12), ("H3", 12), ("Loader", 6), ("Upscale", 8), ("Save", 3))

# ---------------------------------------------------------------- State

S = {"comfy_up": False, "system": None, "active": None, "queue": [], "jobs": {}, "order": [], "stats": {}, "logn": 0,
     "clients": set(), "dirty_tick": True, "dirty_jobs": True, "dirty_save": False, "dirty_old": False, "meta": None, "meta_t": 0, "dirty_loras": False, "lora_sig": None, "lora_rev": 0}
ACTIVE = ("starting", "queued", "running")
T_START = time.time()
TR = {}      # prompt_id -> tracking of a job in ComfyUI
SEEN = set()  # every prompt_id that was tracked once or found in ComfyUI's history
PROCS = {}   # job_id -> running suprfox.py process
CALLER = contextvars.ContextVar("caller", default=None)     # "agent" while a request from a script is answered, set in guard()
LOG = find.Log(os.path.join(DATA, "log.jsonl"))
http = None  # aiohttp ClientSession


def log(src, text, key=None, job=None):
    S["logn"] += 1
    e = {"n": S["logn"], "t": time.time(), "src": src, "text": text[:600]}
    if key:
        e["key"] = key
    if job:
        e["job"] = job["id"]
    if not key:                 # a progress bar is only of interest while it moves
        LOG.add(e)
    for q in list(S["clients"]):
        q.put_nowait(("log", e))


def headline(job):
    """What a job is about, so that the log can be searched for it: the title or the beginning of the prompt."""
    text = " ".join(str((job.get("params") or job["args"]).get("title") or job["prompt"] or "no prompt").split())
    return text if len(text) <= 80 else text[:80].rsplit(" ", 1)[0] + " ..."


def touch(jobs=False):
    S["dirty_tick"] = True
    if jobs:
        S["dirty_jobs"] = S["dirty_save"] = S["dirty_old"] = True


PART, LOADED = 500, 100         # older jobs are saved 500 to a file, the newest 100 of these files are loaded. A job takes about 14 KB of memory
PARTS = {}                      # number of such a file -> the ids of its jobs, the hash of its text
CHANGED = set()                 # jobs that were hidden or deleted: if they are older ones, their file is written at once and not within a minute


def part_name(number):
    return os.path.join("history", "%05d.json" % number)


def read_state(name):
    """What a file in the data folder says, and the hash of its text."""
    path = os.path.join(DATA, name)
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
        return json.loads(text), hash(text)
    except FileNotFoundError:
        pass
    except ValueError:
        os.replace(path, path + ".broken")       # otherwise the next save would write over what is left of it
        log("studio", "%s is damaged and was set aside as %s.broken" % (name, name))
    return None, None


def read_jobs(name):
    jobs, mark = read_state(name)
    ids = []
    for j in jobs or []:
        if j["id"] in S["jobs"]:          # it is in two files if the server ended between writing the one and the other
            continue
        if j["status"] in ACTIVE:
            # The job keeps running in ComfyUI, only its suprfox.py process died with the old server.
            # It is found again through the queue and its result is fetched directly from ComfyUI.
            j["orphan"] = True
        S["jobs"][j["id"]] = j
        S["order"].append(j["id"])
        ids.append(j["id"])
    return ids, mark


def load_state():
    S["logn"] = max([e["n"] for e in LOG.search(limit=1)["lines"]], default=0)
    os.makedirs(os.path.join(DATA, "history"), exist_ok=True)
    numbers = sorted(int(n[:-5]) for n in os.listdir(os.path.join(DATA, "history")) if re.fullmatch(r"\d+\.json", n))
    for number in numbers[-LOADED:]:
        PARTS[number] = read_jobs(part_name(number))
    read_jobs("jobs.json")
    S["stats"] = read_state("stats.json")[0] or {}


def save_text(name, text):
    path = os.path.join(DATA, name)
    with open(path + ".tmp", "w", encoding="utf-8", errors="replace") as f:       # replace: half an emoji, from a text that was cut off
        f.write(text)
    os.replace(path + ".tmp", path)


def save_part(number, ids):
    text = json.dumps([S["jobs"][i] for i in ids], ensure_ascii=False)
    if number not in PARTS or PARTS[number][1] != hash(text):
        save_text(part_name(number), text)
        PARTS[number] = ids, hash(text)


def save_state(everything=False):
    """The newest 500 to 1000 jobs are in jobs.json, which is written every few seconds while something runs. When there are more, the oldest 500 of them move
    into a file of their own in the folder history. It is only written again when one of them changes, so a long history costs no time and does not wear out the drive."""
    old = {i for ids, _ in PARTS.values() for i in ids}
    recent = [i for i in S["order"] if i not in old and not S["jobs"][i].get("temp")]
    for i in recent[:-200]:           # older ones keep only the end of their log
        S["jobs"][i]["log"] = (S["jobs"][i].get("log") or [])[-12:]
    while len(recent) >= 2 * PART:
        save_part(max(PARTS, default=0) + 1, recent[:PART])           # before jobs.json: whatever goes wrong in between, every job is in at least one file
        recent = recent[PART:]
    save_text("jobs.json", json.dumps([S["jobs"][i] for i in recent], ensure_ascii=False))
    save_text("stats.json", json.dumps(S["stats"], ensure_ascii=False))
    for number, (ids, _) in list(PARTS.items()):
        if everything or CHANGED.intersection(ids):
            save_part(number, ids)
    CHANGED.clear()


async def old_jobs_loop():
    """Writes the older jobs that have changed, once a minute and one file after the other, so that nobody has to wait for it."""
    while True:
        await asyncio.sleep(60)
        if S["dirty_old"]:
            S["dirty_old"] = False
            for number, (ids, _) in list(PARTS.items()):
                try:
                    save_part(number, ids)
                except OSError:
                    S["dirty_old"] = True       # again in a minute
                await asyncio.sleep(0.05)


def new_job(**kw):
    j = {"id": uuid.uuid4().hex[:10], "source": "studio", "kind": "image", "cmd": "", "model": "", "prompt": "", "args": {}, "params": None,
         "status": "starting", "created": time.time(), "started": None, "finished": None, "files": [], "error": None, "log": [],
         "prompts": [], "seed": None, "hidden": False, "by": CALLER.get()}
    j.update(kw)
    S["jobs"][j["id"]] = j
    S["order"].append(j["id"])
    touch(True)
    return j


MUSIC_INFO = {
    "yue2": {"tag": "Original", "desc": "Turns style and lyrics into a complete song with vocals and backing, or into an instrumental without "
                                        "lyrics. Can take over the melody of an existing song. The developers' version, fast and proven.",
             "license": "CC BY-NC 4.0, non-commercial only"},
    "yue2-ftw": {"tag": "Larger, slower", "desc": "Variant by Ruach Studio: YuE2 expanded from 28 to 38 layers and trained further (version "
                                                       "2). Meant to sound fuller and livelier, can have slight hiss in the highs. Takes about "
                                                       "twice as long.",
                 "license": "CC BY-NC-SA 4.0, non-commercial only"},
    "ace-flash": {"tag": "New, up to 10 min", "desc": "ACE Music V1 Flash (December 2026): first writes a plan and score, then the song. Up to 10 "
                                                    "minutes at 48 kHz, 30 languages, very fast. Can take over the melody of an existing song, but "
                                                    "cannot exclude styles.",
                  "license": "ACE Music v1 Flash Community License, commercial use below USD 500,000 in annual revenue"},
    "minimax-music3": {"tag": "Clear pronunciation", "desc": "MiniMax Music 3: very clear vocals and cohesive arrangements, up to 5 minutes. "
                                                          "Plans no score (no MIDI, no cover) and needs a lot of VRAM.",
                       "license": "MiniMax-Music3 Community License, commercial use below USD 20M in annual revenue"},
}


def pick_model(kind):
    """The model for a job that names none (image, edit, inpaint, video, music): the first installed one in the order of cli.default_order."""
    return ((S["meta"] or {}).get("defaults") or {}).get(kind) or cli.default_order(kind)[0]


def job_model(p, mode):
    """Which model a job without one gets. References only work with MiniMax H3 Reference, a control video and keyframes only with MiniMax H3."""
    refs = any(p.get(k) for k in ("refs", "ref_videos", "ref_audios"))
    if mode == "video":
        return "h3-ref" if refs else "h3" if p.get("control") or p.get("keyframes") else pick_model("video")
    return "seedvr2" if mode == "upscale" else pick_model("edit" if mode == "image" and refs else mode)


def pick_engine(op, refs=False):
    """The same for editing videos."""
    eng = {e["key"]: e["installed"] for e in ((S["meta"] or {}).get("vedit") or {}).get("engines") or []}
    return cli.vedit_default(op, refs, eng if any(eng.values()) else None)


def music_key(p):
    return p.get("model") if p.get("model") in cli.MUSIC_MODELS else pick_model("music")


def model_name(j):
    """The name of a job's model. Editing engines have keys of their own, one of them is the same as that of a video model."""
    key = j["model"]
    if key == "caption":
        return "Qwen 3.5 uncensored (captioning)"
    if key == "drama3":
        return "Drama 3"
    if key == "qwen3-asr":
        return "Qwen3-ASR (transcript)"
    if key == "bandit-v2":
        return "Bandit v2 (split stems)"
    if key in cli.MUSIC_MODELS:
        return cli.MUSIC_MODELS[key]["name"]
    if key == "studio":
        return "Studio"
    if key in cli.IMAGE_MODELS:
        return IMAGE_INFO.get(key, (cli.IMAGE_MODELS[key]["name"],))[0]
    if key in UPSCALE_INFO:
        return UPSCALE_INFO[key][0]
    if key in SELECT_INFO:
        return SELECT_INFO[key]
    if key in cli.VEDIT_ENGINES and (j["cmd"] == "vedit" or key not in VIDEO_INFO):
        return cli.VEDIT_ENGINES[key]
    return VIDEO_INFO.get(key, (key,))[0]


def sig(j):
    a = j.get("args") or {}
    return "|".join(str(x) for x in (j["cmd"], j["model"], round(float(a.get("mp") or 0), 1), a.get("seconds") or 0, a.get("count") or 1,
                                     a.get("steps") if j["cmd"] == "lora-train" else "", round(float(a.get("chars") or 0) / 200) if j["cmd"] == "speech" else "", (a.get("images") if isinstance(a.get("images"), int) else len(a.get("images") or [])) if j["cmd"] == "caption" else ""))


def estimate(j):
    hist = S["stats"].get(sig(j))
    if hist:
        return statistics.median(hist)
    a = j.get("args") or {}
    if j["cmd"] == "lora-train":
        secs = next((t.get("secs", 1.9) for t in cli.LORA_TRAIN.values() if t["base"] == j.get("model")), 1.9)     # seconds per step at 1 MP
        return 70 + float(a.get("steps") or 1000) * secs * max(0.4, float(a.get("mp") or 1.0)) * (a.get("batch") or 1)
    if j["cmd"] == "caption":
        n = a.get("images") or 1
        return 15 + 4 * (n if isinstance(n, int) else len(n))
    if j["cmd"] == "speech":
        return 25 + float(a.get("chars") or 300) * 0.12      # rough: 15 characters make one second of speech
    if j["cmd"] == "voice":
        return 25
    if j["kind"] == "audio":
        return 12 + float(a.get("seconds") or 120) * 0.3
    if j["kind"] == "image":
        return 45 * (a.get("count") or 1) ** 0.5
    return 90 + float(a.get("seconds") or 5) * float(a.get("mp") or 0.9) * 60


def file_entry(prefix, rel):
    ext = os.path.splitext(rel)[1].lower()
    return {"name": os.path.basename(rel), "token": prefix + ":" + rel, "url": "/files/%s/%s" % (prefix, rel),
            "type": "video" if ext in VID_EXT else "audio" if ext in AUD_EXT else "image"}


def resolve(tok):
    kind, _, rest = str(tok).partition(":")
    base = {"u": UP, "o": OUT, "c": COMFY_OUT, "i": COMFY_IN, "l": LORA_DIR, "v": VOICE_DIR}.get(kind)
    if not base:
        raise ValueError("Unknown file: %s" % tok)
    p = os.path.realpath(os.path.join(base, rest.replace("/", os.sep)))
    if not p.startswith(os.path.realpath(base) + os.sep) or not os.path.isfile(p):
        raise ValueError("File not found: %s" % rest)
    return p


async def body(req):
    """The JSON of a request. A text that was cut off in the middle of an emoji ends with half a character, which can neither be saved nor handed to a program."""
    return json.loads(re.sub(r"[\ud800-\udfff]", "", json.dumps(await req.json(), ensure_ascii=False)))


# ---------------------------------------------------------------- Querying ComfyUI

async def cget(path, timeout=8):
    async with http.get(COMFY + path, timeout=ClientTimeout(total=timeout)) as r:
        return await r.json(content_type=None)


async def cpost(path, obj):
    async with http.post(COMFY + path, json=obj, timeout=ClientTimeout(total=15)) as r:
        return await r.text()


def infer_meta(graph):
    """Jobs without a description (e.g. straight from the ComfyUI web UI): read model and prompt from the graph."""
    unet = next((n["inputs"].get("unet_name") for n in graph.values() if n.get("class_type") == "UNETLoader"), None)
    texts = [v for n in graph.values() for v in n.get("inputs", {}).values() if isinstance(v, str) and len(v) > 25 and " " in v]
    video = any("Video" in n.get("class_type", "") for n in graph.values())
    return {"source": "comfyui", "cmd": "t2v" if video else "image", "model": unet or "unknown", "prompt": max(texts, key=len)[:600] if texts else "", "args": {}}


INPUT_NODES = {"LoadImage": ("image",), "LoadImageMask": ("image",), "LoadVideo": ("file", "video"), "VHS_LoadVideo": ("video",), "LoadAudio": ("audio",)}


OUTER_MODE = {"t2v": "video", "i2v": "video", "flf2v": "video", "image": "image", "edit": "image", "upscale": "upscale", "vedit": "vedit"}
# arguments of suprfox.py that are paths on the sender's machine: they come from the graph as references, not as a form value
OUTER_SKIP = {"image", "first", "last", "ref", "ref_video", "ref_audio", "control", "keyframe", "mask", "layout", "video", "file", "dataset", "lora", "canny", "mode"}


def outer_params(job):
    """Form values for a job that does not come from the web UI (AI agent, command line): built from the arguments of suprfox.py
    (args) and the references from the ComfyUI graph (inputs). This way such a result can also be generated again in the web UI with
    “Load settings”, for example with a different model. Returns None if the kind of job does not allow it."""
    mode = OUTER_MODE.get(job.get("cmd") or "")
    if not mode:
        return None
    a = job.get("args") or {}
    p = {"mode": mode, "prompt": job.get("prompt") or "", "model": job.get("model") or ""}
    for k, v in a.items():
        if k not in OUTER_SKIP and isinstance(v, (str, int, float, bool)):
            p[k] = v
    m = re.fullmatch(r"\s*([0-9.]+)\s*,\s*([0-9.]+)\s*", str(a.get("canny") or ""))
    if m:
        p["canny_low"], p["canny_high"] = float(m.group(1)), float(m.group(2))
    ins = [f for f in job.get("inputs") or [] if f.get("token")]
    if mode == "image":         # Editing: the first image and all further ones are reference images in the form, in this order
        refs = [f["token"] for f in ins if f.get("type") == "image" and f.get("label") != "Mask"]
        if refs:
            p["refs"] = refs
    elif mode == "vedit":
        # the source video here is the version the model received (render size), and the mask matches it
        src = next((f["token"] for f in ins if f.get("label") == "Source video"), None)
        if not src or not a.get("op"):
            return None
        p.update(video=src, engine=p.pop("model", "") or None)
        mask = next((f["token"] for f in ins if f.get("label") == "Mask" and f.get("type") == "video"), None)
        if mask:
            p["mask"] = mask
        refs = [f["token"] for f in ins if f.get("type") == "image" and str(f.get("label") or "").startswith("Reference image")]
        if refs:
            p["refs"] = refs
        if a.get("text"):
            p["select_text"] = a["text"]
        if a.get("what") in ("subject", "background") and not mask:
            p["select"] = a["what"]
        if a.get("aspect"):
            p["aspect_to"] = a["aspect"]
        for k in ("what", "text", "points", "exclude", "init", "frame", "aspect", "start", "seconds", "crop", "max_frames", "max_objects", "threshold", "resolution", "color", "timeout"):
            p.pop(k, None)
    elif mode == "upscale":
        src = next((f["token"] for f in ins if f.get("type") == "image"), None)
        if not src:
            return None
        p["image"] = src
        p["size_by"] = "scale" if a.get("scale") else "mp" if a.get("mp") else ""
    else:
        one = {"Start image": "first", "End image": "last", "Control video": "control"}
        many = (("Reference image", "refs"), ("Reference video", "ref_videos"), ("Reference audio", "ref_audios"))
        keys = []
        for f in ins:
            label = f.get("label") or ""
            if label in one:
                p.setdefault(one[label], f["token"])
            elif label.startswith("Keyframe"):
                keys.append(f["token"])
            else:
                for start, key in many:
                    if label.startswith(start):
                        p.setdefault(key, []).append(f["token"])
        pos = [str(x).split(":", 1)[0].strip() for x in a.get("keyframe") or [] if ":" in str(x)]
        if keys and len(keys) == len(pos):
            p["keyframes"] = [{"pos": q, "file": t} for q, t in zip(pos, keys)]
    return p


def anchor_labels(job, ins):
    """H3 Reference anchors start and end image as images on the first and last frame (build_argv): the display names them as in the form."""
    p = job.get("params") or {}
    names = [n for n, k in (("Start image", "first"), ("End image", "last")) if p.get(k)] if p.get("model") == "h3-ref" else []
    for f in ins:
        m = re.fullmatch(r"Keyframe (\d+)", str(f.get("label") or ""))
        if m and int(m.group(1)) < len(names):
            f["label"] = names[int(m.group(1))]
    return ins


def graph_inputs(graph, cmd=""):
    """The references of a job, read from the ComfyUI graph: every loaded image, video or audio file with its role
    (start image, end image, reference ...). This way the web UI also shows them for jobs that do not come from it."""
    out = []
    for k, n in graph.items():
        keys = INPUT_NODES.get(n.get("class_type", ""))
        name = next((v for key in keys or () for v in [n.get("inputs", {}).get(key)] if isinstance(v, str) and v.strip()), None)
        if not name:
            continue
        m = re.match(r"^(.*?)\s*\[(input|output|temp)\]$", name)
        name, where = (m.group(1), m.group(2)) if m else (name, "input")
        if where == "temp":
            continue
        f = file_entry("c" if where == "output" else "i", name.replace("\\", "/"))
        t, num = str((n.get("_meta") or {}).get("title") or ""), ""
        mm = re.search(r"(\d+)\s*$", t)
        if mm:
            num = " " + mm.group(1)
        low = t.lower()
        if cmd == "vedit" and "source" in low:
            label, rank = "Source video", 0
        elif "last" in low:
            label, rank = "End image", 1
        elif "first" in low or "start" in low:
            label, rank = "Start image", 0
        elif "mask" in low or k == "mimg" or n.get("class_type") == "LoadImageMask":
            label, rank = "Mask", 1
        elif "tail" in low:
            label, rank = "Previous video", 0
        elif "control" in low:
            label, rank = "Control video", 3
        elif "keyframe" in low:
            label, rank = "Keyframe" + num, 2
        elif "reference" in low:
            label, rank = ("Reference video" if f["type"] == "video" else "Reference audio" if f["type"] == "audio" else "Reference image") + num, 2
        elif cmd in ("upscale", "inpaint", "select") or k in ("orig", "load"):
            label, rank = "Source image", 0
        elif f["type"] == "audio":
            label, rank = ("Source" if cmd == "stems" else "Voice sample" if cmd in ("speech", "voice") else "Melody reference"), 2
        elif f["type"] == "video":
            label, rank = ("Source" if cmd == "stems" else "Video reference"), 2
        else:
            label, rank = ("Start image" if cmd == "i2v" else "Reference"), 2
        out.append((rank, len(out), dict(f, label=label)))
    seen, res = set(), []
    for _, _, f in sorted(out, key=lambda x: x[:2]):
        if (f["label"], f["token"]) not in seen:
            seen.add((f["label"], f["token"]))
            res.append(f)
    return res[:24]


def track(item, running):
    pid, graph, extra = item[1], item[2], item[3] if len(item) > 3 and isinstance(item[3], dict) else {}
    tr = TR.get(pid)
    if not tr:
        meta = extra.get("studio") if isinstance(extra.get("studio"), dict) and extra["studio"].get("cmd") else infer_meta(graph)
        cls = {k: n.get("class_type", "") for k, n in graph.items()}
        deps = {k: [v[0] for v in n.get("inputs", {}).values() if isinstance(v, list) and len(v) == 2 and isinstance(v[0], str) and v[0] in graph]
                for k, n in graph.items()}
        w = {k: next((x for tag, x in WEIGHTS if tag in c), 1) for k, c in cls.items()}
        unet = next((n["inputs"].get("unet_name") for n in graph.values() if n.get("class_type") == "UNETLoader"), None)
        # Jobs from outside carry no job number: find them again after a server restart by the ComfyUI number, otherwise a duplicate appears
        job = S["jobs"].get(meta.get("job") or "") or next((j for j in S["jobs"].values() if pid in j.get("prompts", [])), None)
        if not job and meta.get("run"):
            # a call from outside often sends several steps (rewriting, tracking the selection, then the job): all of them belong in one entry
            job = next((j for j in S["jobs"].values() if j.get("run") == meta["run"] and j["source"] != "studio"), None)
            if job and job["status"] in ("done", "error", "canceled"):
                if job["status"] == "done" or meta.get("again"):
                    job.update(status="queued", finished=None, error=None)        # the previous step is done, the next one begins, or the same one a second time
                else:
                    job = None                                                    # after an error or cancellation it is a new entry
        if not job:
            kind = "lora" if meta["cmd"] in ("lora-train", "caption") else "audio" if meta["cmd"] in ("music", "speech", "voice", "stems") else "image" if meta["cmd"] in ("image", "edit", "upscale", "inpaint", "select") else "video"
            job = new_job(source=meta.get("source") or "agent", kind=kind, cmd=meta["cmd"], model=meta.get("model") or "", prompt=meta.get("prompt") or "",
                          args=meta.get("args") or {}, status="queued")
            if meta.get("run"):
                job["run"] = str(meta["run"])[:24]
            if job["source"] == "studio":
                # comes from another SUPRfox web server on the same ComfyUI or is no longer known here: there is no
                # suprfox.py process that finishes it. Without this flag it would stay "running" forever.
                job["orphan"] = True
            log("studio", "Job from outside detected (%s): %s, %s: %s" % (job["source"], model_name(job), job["cmd"], headline(job)), job=job)
        if pid not in job["prompts"]:
            job["prompts"].append(pid)
        if job["cmd"] == "inpaint" and not job.get("mask") and graph.get("mimg", {}).get("class_type") == "LoadImage":
            # remember the mask so the web UI can show progress on the marked area only
            job["mask"] = file_entry("i", str(graph["mimg"]["inputs"].get("image", "")).replace("\\", "/"))
        if job["cmd"] in ("upscale", "inpaint") and not job.get("before") and "w_gen" not in graph:
            # remember the source image (it is in ComfyUI's input folder) so the web UI can compare before and after. The step that rewrites the prompt
            # does not count, it gets a copy with a red frame around the marked area
            first = next((graph[k] for k in ("orig", "ref0", "load") if graph.get(k, {}).get("class_type") == "LoadImage"), None) \
                or next((n for k, n in graph.items() if n.get("class_type") == "LoadImage" and k != "mimg"), {})
            src = first.get("inputs", {}).get("image") if first.get("class_type") == "LoadImage" else None
            if isinstance(src, str) and src:
                job["before"] = file_entry("i", src.replace("\\", "/"))
        # Video editing first sends the tracking of the selection, then the actual job: the references of the latter count
        # ... and rewriting the prompt (node w_gen) is only a helper step: its images are not the references of the job
        if not job.get("inputs") and not (job["cmd"] == "vedit" and "src" not in graph) and "w_gen" not in graph:
            try:
                ins = anchor_labels(job, graph_inputs(graph, job["cmd"]))
            except Exception as e:      # displaying the references must never hold up a job
                ins = []
                log("studio", "Could not read the job's references: %s" % e)
            if ins:
                job["inputs"] = ins
        if not job.get("params") and job["source"] != "studio":
            # job from outside: store the form values right away so that "Load settings" also works here later
            try:
                par = outer_params(job)
            except Exception as e:      # must never hold up a job
                par = None
                log("studio", "Could not read the job's form values: %s" % e)
            if par:
                job["params"] = par
        SEEN.add(pid)
        tr = TR[pid] = {"pid": pid, "job": job["id"], "cls": cls, "deps": deps, "w": w, "unet": unet, "nodes": {}, "t0": None, "anc": {}, "seen": time.time()}
        if job["status"] == "starting":
            job["status"] = "queued"
        touch(True)
    if running and tr["t0"] is None:
        tr["t0"] = time.time()
        job = S["jobs"][tr["job"]]
        job["status"] = "running"
        job["started"] = job["started"] or tr["t0"]
        name = model_name(job)
        if S["active"] and S["active"].get("unet") != tr["unet"]:
            log("studio", "Switching models: unloading %s, loading %s" % (S["active"]["name"], name))
        elif not S["active"]:
            log("studio", "Loading model: %s" % name)
        S["active"] = {"name": name, "key": job["model"], "unet": tr["unet"]}
        log("studio", "Start: %s, %s (%s)" % (name, job["cmd"], job["source"]), job=job)
        touch(True)
    return tr


def ancestors(tr, nid):
    if nid not in tr["anc"]:
        seen, todo = set(), list(tr["deps"].get(nid, []))
        while todo:
            x = todo.pop()
            if x not in seen:
                seen.add(x)
                todo.extend(tr["deps"].get(x, []))
        tr["anc"][nid] = seen
    return tr["anc"][nid]


def progress(tr):
    """Fraction 0..1, phase and step display from the node states."""
    done, run = set(), []
    for nid, (v, m, st) in tr["nodes"].items():
        if nid not in tr["w"]:
            continue
        done |= ancestors(tr, nid)
        if st == "finished":
            done.add(nid)
        elif st == "running":
            run.append((tr["w"][nid], nid, v, m))
    total = sum(tr["w"].values()) or 1
    acc = sum(tr["w"][n] for n in done)
    phase, step = "Waiting for the GPU", None
    for w, nid, v, m in sorted(run, reverse=True)[:1]:
        if nid not in done:
            acc += w * min(1.0, v / m) if m else 0
        c = tr["cls"][nid]
        phase = next((label for tag, label in PHASES if tag in c), "Rendering")
        if "Sampler" in c:
            job = S["jobs"].get(tr["job"]) or {}
            phase = ({"video": "Creating the video", "audio": "Creating the audio"}.get(job.get("kind"), "Creating the image")) if v else "Loading the model into VRAM"
            if m and m > 1:
                step = [int(v), int(m)]
        if "TrainLora" in c:
            phase = "Training LoRA" if v else "Loading the model into VRAM"
            if m and m > 1:
                step = [int(v), int(m)]
    return min(0.99, acc / total), phase, step


def current():
    for tr in TR.values():
        if tr["t0"] is None:
            continue
        job = S["jobs"].get(tr["job"])
        if not job:
            continue
        p, phase, step = progress(tr)
        el = time.time() - tr["t0"]
        hist = S["stats"].get(sig(job))
        est = statistics.median(hist) if hist else None
        live = el * (1 - p) / p if p > 0.03 else None
        rest = max(est - el, 2) if est else None
        eta = (0.6 * live + 0.4 * rest) if live is not None and rest is not None and p > 0.1 else (rest if rest is not None else live)
        part = next((m for m in map(SECTION.match, reversed(job["log"])) if m), None)          # a long video is computed piece by piece
        if part:
            phase = "%s (Section %d of %d)" % (phase, int(part.group(1)), int(part.group(2)))
        return {"pid": tr["pid"], "job": job["id"], "pct": round(p * 100, 1), "phase": phase, "step": step, "elapsed": round(el, 1),
                "eta": None if eta is None else round(eta), "model": model_name(job)}
    return None


def queue_view():
    out, ahead = [], 0.0
    cur = current()
    for q in S["queue"]:
        job = S["jobs"].get(TR.get(q["pid"], {}).get("job"))
        if not job:
            continue
        est = estimate(job)
        rem = (cur["eta"] if cur and cur["pid"] == q["pid"] and cur["eta"] is not None else est) if q["running"] else est
        out.append({"pid": q["pid"], "running": q["running"], "job": job["id"], "wait": round(ahead), "est": round(est)})
        ahead += rem
    for jid in S["order"]:
        j = S["jobs"][jid]
        if j["status"] == "starting":
            out.append({"pid": None, "running": False, "job": jid, "wait": round(ahead), "est": round(estimate(j))})
            ahead += estimate(j)
    return out, round(ahead)


async def read_history(pid):
    try:
        return (await cget("/history/" + pid)).get(pid) or {}
    except Exception:
        return {}


def close_job(job, h):
    """Finishes a job based on the ComfyUI history (jobs from outside and those that survived a server restart)."""
    st = h.get("status", {})
    job["finished"] = time.time()
    job.pop("orphan", None)
    if st.get("completed"):
        job["status"] = "done"
        if job.get("lora"):
            lora_apply(job, outputs=h.get("outputs") or {})
        for node_out in h.get("outputs", {}).values():
            for items in node_out.values():
                for it in items if isinstance(items, list) else []:
                    if isinstance(it, dict) and it.get("filename") and it.get("type") == "output":
                        job["files"].append(file_entry("c", (it.get("subfolder", "") + "/" + it["filename"]).lstrip("/")))
    elif not h:
        job["status"], job["error"] = "canceled", "Removed from the queue."
    else:
        msgs = [m[1].get("exception_message", "") for m in st.get("messages", []) if m[0] == "execution_error"]
        interrupted = any(m[0] == "execution_interrupted" for m in st.get("messages", []))
        job["status"] = "canceled" if interrupted else "error"
        job["error"] = "Canceled." if interrupted else (msgs[0][:500] if msgs else "ComfyUI reports an error.")
    log("studio", "Done: %s (%s)" % (model_name(job), job["status"]), job=job)


async def finish_prompt(pid):
    tr = TR.pop(pid, None)
    if not tr:
        return
    job = S["jobs"].get(tr["job"])
    h = await read_history(pid)
    if job:
        if h.get("status", {}).get("completed") and tr["t0"]:
            S["stats"].setdefault(sig(job), []).append(round(time.time() - tr["t0"], 1))
            del S["stats"][sig(job)][:-6]
        if job["source"] != "studio" or job.get("orphan"):       # our own jobs otherwise end with their suprfox.py process
            close_job(job, h)
            more = next((t for t in TR.values() if t["job"] == job["id"]), None)
            if more and job["status"] == "done":                 # the next step of the same call is already under way
                job.update(status="running" if more["t0"] else "queued", finished=None)
    touch(True)


async def adopt_orphans():
    """After a restart: finish jobs that are no longer in the queue from the ComfyUI history."""
    tracked = {tr["job"] for tr in TR.values()}
    for job in [j for j in S["jobs"].values() if j.get("orphan") and j["id"] not in tracked]:
        if job["status"] not in ACTIVE:
            job.pop("orphan", None)
        elif job["prompts"]:
            close_job(job, await read_history(job["prompts"][-1]))
        elif time.time() - T_START > 90:
            job.update(status="error", error="The server was restarted before the job reached the queue.", finished=time.time())
            job.pop("orphan", None)
        else:
            continue
        touch(True)


async def catch_up():
    """What ComfyUI still has in its cache takes a moment only: such a job from outside is over before the next look at the queue. The history knows it."""
    for pid, h in (await cget("/history?max_items=12")).items():
        if pid in SEEN:
            continue
        SEEN.add(pid)
        try:
            began = next((m[1].get("timestamp") or 0 for m in h["status"]["messages"] if m[0] == "execution_start"), 0) / 1000
            meta = h["prompt"][3].get("studio") or {}
            if began > T_START and (meta.get("source") != "studio" or meta.get("job") in S["jobs"]):
                job = S["jobs"][track(h["prompt"], False)["job"]]
                job["started"] = job["started"] or began
                await finish_prompt(pid)
        except (KeyError, IndexError, TypeError, AttributeError) as e:
            log("studio", "Could not read a finished job from ComfyUI's history: %r" % e)


async def poll_loop():
    n = 0
    while True:
        try:
            q = await cget("/queue", 6)
            if not S["comfy_up"]:
                S["comfy_up"] = True
                log("studio", "ComfyUI is reachable.")
            items = [(it, True) for it in q.get("queue_running", [])] + [(it, False) for it in sorted(q.get("queue_pending", []), key=lambda x: x[0])]
            view, live = [], set()
            for it, running in items:
                track(it, running)
                live.add(it[1])
                view.append({"pid": it[1], "running": running})
            S["queue"] = view
            for pid in [p for p, tr in TR.items() if p not in live and time.time() - tr["seen"] > 3]:
                await finish_prompt(pid)
            await adopt_orphans()
            if n % 2 == 0:
                await catch_up()
                s = await cget("/system_stats", 6)
                d = s["devices"][0]
                S["system"] = {"comfy": s["system"].get("comfyui_version"), "gpu": re.sub(r"^cuda:\d+\s*|\s*:.*$", "", d["name"]),
                               "vram_free": d["vram_free"], "vram_total": d["vram_total"], "ram_free": s["system"]["ram_free"], "ram_total": s["system"]["ram_total"]}
                if S["active"] and d["vram_total"] - d["vram_free"] < 2.5 * 2**30 and not TR:
                    S["active"] = None
            touch()
        except Exception as e:
            if S["comfy_up"]:
                S["comfy_up"] = False
                log("studio", "ComfyUI not reachable (%s)." % type(e).__name__)
                touch()
        n += 1
        await asyncio.sleep(1.5)


async def ws_loop():
    while True:
        try:
            async with http.ws_connect(COMFY + "/ws?clientId=studio-" + uuid.uuid4().hex[:8], max_msg_size=0, heartbeat=30) as ws:
                async for m in ws:
                    if m.type != WSMsgType.TEXT:
                        continue
                    d = json.loads(m.data)
                    data = d.get("data") or {}
                    tr = TR.get(data.get("prompt_id"))
                    if d.get("type") == "progress_state" and tr:
                        for nid, n in (data.get("nodes") or {}).items():
                            tr["nodes"][n.get("real_node_id") or nid] = (n.get("value") or 0, n.get("max") or 0, n.get("state"))
                        touch()
                    elif d.get("type") == "progress" and tr and data.get("node") in tr["w"]:
                        tr["nodes"][data["node"]] = (data.get("value") or 0, data.get("max") or 0, "running")
                        touch()
        except Exception:
            pass
        await asyncio.sleep(3)


ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
SECTION = re.compile(r"Section (\d+) of (\d+)\b")
SEED = re.compile(r"(?:^|[,:] )seed (\d+)(?=,|$)")            # the line every program prints at the start


async def log_loop():
    pos = None
    is_bar = lambda line: "it/s]" in line or "s/it]" in line or "%|" in line
    while True:
        try:
            size = os.path.getsize(COMFY_LOG)
            first = pos is None or size < pos
            if first:
                pos = max(0, size - 6000)
            if size > pos:
                with open(COMFY_LOG, "rb") as f:
                    f.seek(pos)
                    chunk = f.read(200000)
                lines = [x.strip() for x in re.split(r"[\r\n]+", ANSI.sub("", chunk.decode("utf-8", "replace")))]
                lines = [x for x in lines[1 if first and pos else 0:] if x and not any(n in x for n in NOISE)]      # the reading started in the middle of a line
                pos += len(chunk)
                if first:                   # the server was restarted: it has already written down part of this
                    lines = find.unseen([x[:600] for x in lines if not is_bar(x)], [e["text"] for e in LOG.search(src=("comfy",))["lines"]])
                for line in lines:
                    log("comfy", line, "bar" if is_bar(line) else None)
        except OSError:
            pass
        await asyncio.sleep(1)


async def pump_loop():
    last_save, failed = 0, ""
    while True:
        await asyncio.sleep(0.4)
        if S["dirty_tick"] and S["clients"]:
            S["dirty_tick"] = False
            view, wait = queue_view()
            msg = ("tick", {"comfy_up": S["comfy_up"], "system": S["system"], "active": S["active"], "queue": view, "wait": wait, "current": current()})
            for q in list(S["clients"]):
                q.put_nowait(msg)
        if S["dirty_jobs"]:
            lsig = tuple((j["id"], j["status"]) for j in S["jobs"].values() if j.get("lora"))
            if lsig != S["lora_sig"]:
                S["lora_sig"], S["dirty_loras"] = lsig, True
        if S["dirty_loras"] and S["clients"]:
            S["dirty_loras"] = False
            S["lora_rev"] += 1
            for q in list(S["clients"]):
                q.put_nowait(("loras", {"rev": S["lora_rev"]}))
        if S["dirty_jobs"] and S["clients"]:
            S["dirty_jobs"] = False
            msg = ("jobs", jobs_view())
            for q in list(S["clients"]):
                q.put_nowait(msg)
        if S["dirty_save"] and time.time() - last_save > 3:
            S["dirty_save"], last_save = False, time.time()
            try:
                save_state()
                failed = ""
            except OSError as e:                # a full disk, or on Windows another program that is reading the file right now
                S["dirty_save"] = True
                if str(e) != failed:
                    failed = str(e)
                    log("studio", "Could not save the history: %s" % e)
        if TR:
            S["dirty_tick"] = True      # keep counting elapsed and remaining time


def parent_of(j):
    """The previous take of a video extension, as long as it still exists."""
    p = S["jobs"].get(j.get("parent") or "")
    return p["id"] if p and not p.get("hidden") and p.get("files") else None


def job_view(j):
    return {k: j[k] for k in ("id", "source", "kind", "cmd", "model", "prompt", "args", "params", "status", "created", "started", "finished",
                              "files", "error", "seed")} | {"type": find.job_type(j), "model_name": model_name(j), "log": j["log"][-12:], "before": j.get("before"), "mask": j.get("mask"),
                                                           "ext": j.get("ext"), "prompt_used": j.get("prompt_used"), "parent": parent_of(j), "abc": j.get("abc"), "studio": j.get("studio"), "progress": j.get("progress"), "notes": j.get("notes"), "inputs": j.get("inputs"), "by": j.get("by"),
                                                           "lora": {k: v for k, v in j["lora"].items() if k in ("project", "task", "family")} if j.get("lora") else None}


def jobs_view(limit=80):
    """The newest jobs for the live view. Older ones are loaded page by page from the history via /api/history."""
    out = []
    for jid in reversed(S["order"]):
        j = S["jobs"][jid]
        if j.get("hidden"):
            continue
        out.append(job_view(j))
        if len(out) >= limit:
            break
    return out


def project_name(pid):
    """The name of a project in the Studio. That way the search finds everything that was made for a film."""
    if not pid or pid in NO_PROJ:
        return ""
    try:
        return proj_load(pid)["name"]
    except web.HTTPNotFound:
        NO_PROJ.add(pid)
        return ""


HISTORY = find.History(model_name, lambda j: cli.VEDIT_NAMES.get((j.get("args") or {}).get("op"), "") if j["cmd"] == "vedit" else "", project_name)


def history_view(q="", only=None, **page):
    """Finished jobs with a result, newest first, as far as they match. See find.History.search for the options and the answer."""
    jobs = [j for j in (S["jobs"][i] for i in reversed(S["order"])) if j["status"] == "done" and j.get("files") and not j.get("hidden") and not j.get("temp")]
    r = HISTORY.search(jobs, q, only, **page)
    why = r.pop("found")
    return dict(r, jobs=[dict(job_view(j), found=why[i] if why else []) for i, j in enumerate(r["jobs"])])


# ---------------------------------------------------------------- Starting jobs

def need(p, key):
    if p.get(key) in (None, "", []):
        raise ValueError("Missing: " + key)
    return p[key]


def opt(argv, p, key, flag=None, cast=str):
    v = p.get(key)
    if v not in (None, "", [], False):
        argv += [flag or "--" + key.replace("_", "-"), cast(v)]


def lora_args(argv, p):
    """Custom LoRAs from the form: only those that match the model family."""
    picked = [l for l in (p.get("loras") or []) if isinstance(l, dict) and l.get("name")]
    if not picked:
        return
    known, fam = {l["name"]: l for l in lora_files()}, cli.lora_family(p["model"])
    for l in picked:
        k = known.get(str(l["name"]))
        if not k:
            raise ValueError("LoRA not found: %s" % l["name"])
        if k["family"] != fam:
            raise ValueError("The LoRA “%s” does not work with this model." % k["label"])
        argv += ["--lora", "%s:%.2f" % (k["name"], min(2.0, max(0.0, float(l.get("strength") or 1))))]


def text_file(text, ext):
    """Long text (lyrics, score) as a file for suprfox.py: this way line breaks survive any command line."""
    d = os.path.join(DATA, "texts")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, uuid.uuid4().hex[:12] + ext)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text + "\n")
    return path


VEDIT_SELECT = ("replace", "remove", "background", "edit", "restyle", "matte", "screen")
VEDIT_LIMIT = {"mmaudio": 30.0, "ltx-foley": 7.0, "infinitetalk": 30.0, "recam": 5.1, "void": 8.2}       # seconds an engine takes in one piece


def vedit_rate(src):
    """Frame rate at which suprfox.py processes the video (above 32 frames per second, every other frame)."""
    fps = 24.0
    try:
        kw = {"creationflags": 0x08000000} if os.name == "nt" else {}
        r = subprocess.run([ff("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate", "-of", "csv=p=0", src], capture_output=True, timeout=30, **kw)
        n, _, d = r.stdout.decode("utf-8", "replace").strip().split(",")[0].partition("/")
        fps = float(n) / float(d or 1) or 24.0
    except (ValueError, OSError, ZeroDivisionError, subprocess.SubprocessError):
        pass
    return fps / (2 if fps > 32 else 1)


def vedit_select_argv(p, src, argv):
    """The selection from the video editor as arguments for suprfox.py: finished mask video, marking painted on the frame, or description."""
    start = max(0.0, float(p.get("start") or 0))
    if start:
        argv += ["--start", "%.3f" % start]
    if p.get("seconds") not in (None, "", 0, "0"):
        argv += ["--seconds", "%.3f" % float(p["seconds"])]
    if p.get("mask"):
        m = resolve(p["mask"])
        if not m.lower().endswith(VID_EXT + IMG_EXT):
            raise ValueError("The mask must be a video or an image.")
        argv += ["--mask", m]
        return True
    text = re.sub(r"\s+", " ", str(p.get("select_text") or "")).strip()
    if p.get("init"):
        argv += ["--init", resolve(p["init"])]
        frame = int(round(max(0.0, float(p.get("frame_t") or 0) - start) * vedit_rate(src)))
        if frame:
            argv += ["--frame", str(frame)]
        if p.get("static"):
            argv.append("--static")
        return True
    if text:
        argv += ["--select", "object", "--text=" + text[:200]]
        return True
    if p.get("select") in ("subject", "background"):
        argv += ["--select", p["select"]]
        return True
    return False


def vedit_argv(p):
    """Edit video: turn form values into a call of suprfox.py vedit."""
    op = need(p, "op")
    if op not in cli.VEDIT_OPS:
        raise ValueError("Unknown edit type: %s" % op)
    src = resolve(need(p, "video"))
    if not src.lower().endswith(VID_EXT):
        raise ValueError("Only videos can be edited.")
    allowed, need_sel, need_prompt = cli.VEDIT_OPS[op][1:]
    eng = p.get("engine") or pick_engine(op, bool(p.get("refs")))
    routed = False
    if op == "edit" and not p.get("engine"):
        if p.get("refs"):
            if pick_engine("edit", True) != "ref":
                eng = cli.VEDIT_SCENE                # Edit Anything takes no reference images
        else:
            routed = bool(p.get("rewrite"))          # the script picks the engine based on the instruction and reports it with an ENGINE line
    if op == "replace" and not p.get("engine") and not p.get("refs"):
        routed = True                                # if the new thing has a different shape (box), the script uses H3 Reference and reports that as well
    if eng not in allowed:
        raise ValueError("This engine is not available for “%s”." % cli.VEDIT_NAMES[op])
    text = re.sub(r"\s+", " ", str(p.get("prompt") or "")).strip()
    argv = ["vedit", src] + ([" " + text if text.startswith("-") else text] if text else []) + ["--op", op] + ([] if routed else ["--engine", eng])
    refs = [resolve(t) for t in (p.get("refs") or [])][:3]
    if eng in cli.VEDIT_LTX + cli.VEDIT_TOOLS + ("void", "warp"):
        refs = []
    for r in refs:
        argv += ["--ref", r]
    selected = vedit_select_argv(p, src, argv) if op in VEDIT_SELECT else vedit_select_argv({"start": p.get("start"), "seconds": p.get("seconds")}, src, argv)
    if op == "background" and not selected:
        argv += ["--select", "background"]
        selected = True
    if op == "matte" and not selected:
        argv += ["--select", "subject"]             # without a marking, the main subject is cut out
        selected = True
    # Remove without any marking: Clean Plate empties the scene (people, vehicles, whatever moves) or removes what the text names
    clean = op == "remove" and (eng == "clean" or (not p.get("engine") and not selected))
    if clean and eng != "clean":
        eng = "clean"
        argv[argv.index("--engine") + 1] = eng
    if need_sel and not selected and not clean:
        raise ValueError("First mark in the video what should change.")
    if op == "lipsync":
        snd = resolve(need(p, "sound"))
        if not snd.lower().endswith(AUD_EXT + VID_EXT):
            raise ValueError("The voice recording must be an audio or video file.")
        argv += ["--sound", snd]
    if op == "angle" and eng == "ref" and not text:
        raise ValueError("Describe the new camera, for example “a low angle from the left side”.")
    behind = re.sub(r"\s+", " ", str(p.get("behind") or "")).strip()
    paints = op == "remove" and not clean and (eng or cli.VEDIT_OPS[op][0]) in cli.VEDIT_PAINTERS          # fills the area, the text would only say what is behind the thing
    if paints and behind:
        argv.append("--behind=" + behind[:600])
    if clean and text and not p.get("rewrite") and not any(x.startswith("--text=") for x in argv):
        argv[2:3] = []                              # a name of what should go as well. As a prompt, a longer one would describe the empty scene
        argv.append("--text=" + text[:200])
    if op == "remove" and not clean and not paints and not text and not str(p.get("select_text") or "").strip() and not p.get("rewrite"):
        raise ValueError("Briefly describe what should be removed (in English, for example “the bicycle”).")
    if need_prompt and not text and not (refs and op in ("replace", "background")):
        raise ValueError("The description is missing.")
    if op == "restyle" and not text and not refs:
        raise ValueError("A new style needs a description or a style image.")
    if op == "swap" and not refs:
        raise ValueError("To swap the character, add an image of the new character.")
    if op == "remove" and str(p.get("select_text") or "").strip() and "--text=" not in " ".join(argv):
        argv.append("--text=" + re.sub(r"\s+", " ", str(p["select_text"])).strip()[:200])       # the description tells the model what to remove, even if the mask is already there
    if p.get("turbo") and op == "angle" and (eng or cli.VEDIT_OPS[op][0]) == "warp":
        argv.append("--turbo")
    for k in ("grow", "blur", "steps", "seed", "factor", "passes", "ring", "start_step", "block_swap"):
        if p.get(k) not in (None, ""):
            argv += ["--" + k.replace("_", "-"), str(int(float(p[k])))]
    if p.get("detail") in ("fast", "fine") and not p.get("mp"):
        if routed:
            argv += ["--mp-scale", {"fast": "0.7", "fine": "1.4"}[p["detail"]]]
        else:
            p["mp"] = round(cli.VEDIT_MP.get(eng, 0.9) * {"fast": 0.7, "fine": 1.4}[p["detail"]], 2)
    for k in ("mp", "scale", "strength", "lora_strength", "deflicker", "cfg", "volume", "distance"):
        opt(argv, p, k, cast=lambda v: ("%.3f" % float(v)).rstrip("0").rstrip("."))
    if op == "angle" and eng in ("warp", "recam"):
        for k in ("azimuth", "elevation", "azimuth_end", "elevation_end"):          # 0 is a valid value here, negative angles need the "="
            if p.get(k) not in (None, ""):
                argv.append("--%s=%s" % (k.replace("_", "-"), ("%.1f" % max(-180.0, min(180.0, float(p[k])))).rstrip("0").rstrip(".")))
    if p.get("crop") in ("on", "off"):
        argv += ["--crop", p["crop"]]
    if p.get("shape") in ("outline", "box") and op in ("replace", "remove") and selected:
        argv += ["--shape", p["shape"]]
    if op == "foley":
        argv += ["--audio", "mix" if (p.get("mix") or p.get("audio") == "mix") else "new"]
    elif p.get("audio") in ("keep", "new", "none"):
        argv += ["--audio", p["audio"]]
    if eng == "recam" and p.get("camera") in cli.RECAM_CAMERAS:
        argv += ["--camera", p["camera"]]
    if op == "matte":
        b = str(p.get("backdrop") or "green").strip().lower()
        if b in ("file", "image", "video"):
            b = resolve(need(p, "backdrop_" + b))
            if not b.lower().endswith(IMG_EXT + VID_EXT):
                raise ValueError("The new background must be an image or a video.")
        elif b not in cli.BACKDROPS and b != "matte" and not re.fullmatch(r"#[0-9a-f]{6}", b):
            raise ValueError("Unknown background: %s" % b)
        argv += ["--backdrop", b]
    if op == "screen":
        # Fill green screen: "insert" directly, or insert_video or insert_image from the form, depending on insert_kind
        kind = str(p.get("insert_kind") or "video")
        tok = p.get("insert") or p.get("insert_" + kind) or p.get("insert_video") or p.get("insert_image")
        if isinstance(tok, list):
            tok = tok[0] if tok else None
        if not tok:
            raise ValueError("Choose the image or video that should go into the green area.")
        ins = resolve(tok)
        if not ins.lower().endswith(IMG_EXT + VID_EXT):
            raise ValueError("Only an image or a video can go into the area.")
        argv += ["--insert", ins]
        for k, allowed in (("insert_fit", ("cover", "contain", "stretch")), ("insert_timing", ("loop", "hold", "stretch")), ("insert_audio", ("none", "mix", "replace"))):
            if p.get(k) in allowed:
                argv += ["--" + k.replace("_", "-"), p[k]]
        if str(p.get("insert_rotate") or "0") in ("90", "180", "270"):
            argv += ["--insert-rotate", str(p["insert_rotate"])]
        kc = str(p.get("key_color") or "auto").strip().lower()
        if kc not in ("auto", "green"):
            if kc not in cli.BACKDROPS and not re.fullmatch(r"#[0-9a-f]{6}", kc):
                raise ValueError("Unknown key color: %s" % kc)
            argv += ["--key-color", kc]
        for k in ("key_tolerance", "gloss", "insert_brightness"):
            if p.get(k) not in (None, ""):
                argv += ["--" + k.replace("_", "-"), ("%.3f" % float(p[k])).rstrip("0").rstrip(".")]
    neg = re.sub(r"\s+", " ", str(p.get("negative") or "")).strip()
    if neg and eng in cli.VEDIT_LTX + ("void", "mmaudio", "ltx-foley"):
        argv.append("--negative=" + neg[:400])
    if op == "outpaint":
        a = str(p.get("aspect_to") or "16:9")
        if not re.fullmatch(r"\d{1,2}:\d{1,2}", a):
            raise ValueError("The target aspect ratio must look like 16:9.")
        argv += ["--aspect", a]
        if p.get("position") and p["position"] not in ("center", "left", "right", "top", "bottom"):
            raise ValueError("The position must be center, left, right, top or bottom.")
        opt(argv, p, "position")
    if op == "interpolate" and p.get("slowmo"):
        argv.append("--slowmo")
    if p.get("rewrite") and eng not in cli.VEDIT_UTIL + ("matanyone", "recam", "infinitetalk", "screen"):
        argv.append("--rewrite")
    return argv


def build_argv(p):
    """Turn the web UI's form values into a suprfox.py call. Returns (kind, argv)."""
    mode = need(p, "mode")
    if mode in ("image", "inpaint", "upscale", "video") and not p.get("model"):
        p["model"] = job_model(p, mode)
    num = lambda v: repr(float(v)) if float(v) != int(float(v)) else str(int(float(v)))
    if mode == "upscale":
        model = need(p, "model")
        if model not in UPSCALE_INFO:
            raise ValueError("Unknown upscaler: %s" % model)
        argv = ["upscale", resolve(need(p, "image")), "--model", model]
        if p.get("mp") and not p.get("scale"):
            argv += ["--mp", num(p["mp"])]
        elif p.get("scale"):
            argv += ["--scale", num(p["scale"])]
        if model == "zimage":
            if str(p.get("prompt") or "").strip():
                argv.append("--prompt=" + str(p["prompt"]).strip())
            opt(argv, p, "denoise", cast=num)
            opt(argv, p, "steps", cast=lambda v: str(int(v)))
        opt(argv, p, "color")
        opt(argv, p, "seed", cast=lambda v: str(int(v)))
        return "image", argv
    if mode == "inpaint":
        text = str(p.get("prompt") or "").strip()
        refine = p.get("denoise") not in (None, "") and float(p["denoise"]) < 1
        if not text and not refine:
            raise ValueError("Describe what should appear in the marked area.")
        argv = ["inpaint", resolve(need(p, "image")), resolve(need(p, "mask")), " " + text if text.startswith("-") else text, "--model", need(p, "model")]
        if refine:      # Refine details: rework with this strength and render only the crop around the marking
            argv += ["--denoise", "%.2f" % min(1.0, max(0.05, float(p["denoise"]))), "--crop"]
        elif p.get("crop") in ("on", "off"):
            argv.append("--crop" if p["crop"] == "on" else "--no-crop")
        for t in p.get("refs") or []:
            argv += ["--ref", resolve(t)]
        for k in ("grow", "blur", "steps", "seed"):
            if p.get(k) not in (None, ""):
                argv += ["--" + k, str(int(p[k]))]
        opt(argv, p, "mp", cast=num)
        if p.get("rewrite"):
            argv.append("--rewrite")
        lora_args(argv, p)
        return "image", argv
    if mode == "speech":
        speed = speech_speed(p)
        if p.get("file"):                   # finished speech that only becomes faster: nothing is generated
            src, old = resolve(p["file"]), speech_origin(p["file"])
            if speed <= 1:
                raise ValueError("A finished recording needs a speed above 1.")
            stem, ext = os.path.splitext(os.path.basename(src))
            name = str(p.get("title") or (old.get("args") or {}).get("title") or re.sub(r"(_\d{5}_)?( [\d.]+x)?$", "", stem)).strip()[:70]
            return "audio", ["speech", "--file", src, "--speed", num(speed), "--format", "mp3" if (p.get("format") or ext[1:]).lower() == "mp3" else "flac",
                             "--title=%s %gx" % (name, speech_total(p, old))]
        text = str(need(p, "prompt")).replace("\r\n", "\n").strip()[:SPEECH_MAX_CHARS]
        argv = ["speech", "--text-file", text_file(text, ".txt")]
        if speed > 1:
            argv += ["--speed", num(speed)]
        cast = speech_cast(p)
        for v in cast:                      # the order is that of the speakers, an empty slot gets a random voice
            if v and v.get("clip"):         # a clip just for this take: suprfox.py shortens it and writes down the transcript if none is included
                argv += ["--voice=" + v["clip"], "--voice-text=" + (text_file(v["text"], ".txt") if v.get("text") else "-"), "--voice-name=" + v.get("name", "")]
                continue
            if v and (v.get("busy") or not v.get("file")):
                raise ValueError("The voice “%s” is still being prepared." % v["name"] if v.get("busy") else "The voice “%s” has no clip." % v["name"])
            if v and not str(v.get("text") or "").strip():
                raise ValueError("The voice “%s” is missing the transcript of its clip." % v["name"])
            argv += ["--voice=" + (os.path.join(VOICE_DIR, v["file"]) if v else "-"), "--voice-text=" + (text_file(v["text"].strip(), ".txt") if v else "-"),
                     "--voice-name=" + (v["name"] if v else "")]
        if p.get("speakers") in cli.SPEECH_MODES and p["speakers"] != "line":
            argv += ["--speakers", p["speakers"]]
            if p["speakers"] in ("context", "together") and len(cast) > 1 and all(cast):
                # every voice has a clip: guidance keeps them apart (recommendation of the node pack), unless something else is requested
                g = 1.0 if p.get("voice_guidance") in (None, "") else max(0.0, min(3.0, float(p["voice_guidance"])))
                if g:
                    argv += ["--voice-guidance", num(g)]
        if re.fullmatch(r"[a-z]{2}", str(p.get("language") or "")):
            argv += ["--language", p["language"]]
        if p.get("temperature") not in (None, ""):
            argv += ["--temperature", num(max(0.3, min(1.5, float(p["temperature"]))))]
        if p.get("top_p") not in (None, ""):
            argv += ["--top-p", num(max(0.3, min(1.0, float(p["top_p"]))))]
        if p.get("lines_at_once") not in (None, "") and int(p["lines_at_once"]) > 1:
            argv += ["--lines-at-once", str(min(8, int(p["lines_at_once"])))]
        if p.get("keep_pauses"):
            argv += ["--keep-pauses"]
        if str(p.get("title") or "").strip():
            argv += ["--title=" + str(p["title"]).strip()[:80]]
        opt(argv, p, "seed", cast=lambda v: str(int(v)))
        if p.get("format") in ("flac", "mp3"):
            argv += ["--format", p["format"]]
        return "audio", argv
    if mode == "vedit":
        return "video", vedit_argv(p)
    if mode == "stems":
        # Split the audio of an audio or video file into speech, music and sound effects. file: token of an uploaded file or one from the history
        src = resolve(need(p, "file"))
        if not src.lower().endswith(AUD_EXT + VID_EXT):
            raise ValueError("Splitting stems needs an audio file or a video with sound.")
        argv = ["stems", src]

        def stems_of(key):
            v = p.get(key)
            got = [x.strip().lower() for x in (v.split(",") if isinstance(v, str) else v or []) if str(x).strip()]
            bad = [x for x in got if x not in cli.STEMS]
            if bad:
                raise ValueError("Unknown track: %s. Allowed are %s." % (", ".join(bad), ", ".join(cli.STEMS)))
            return [k for k in cli.STEMS if k in got]
        keep, mix = stems_of("keep"), stems_of("mix")
        if keep and len(keep) < len(cli.STEMS):
            argv += ["--keep", ",".join(keep)]
        if mix:
            argv += ["--mix", ",".join(mix)]
        name = str(p.get("title") or "").strip() or os.path.splitext(os.path.basename(src))[0]
        argv += ["--title=" + name[:70]]
        if p.get("format") in ("flac", "mp3"):
            argv += ["--format", p["format"]]
        return "audio", argv
    if mode == "music":
        style = str(need(p, "prompt")).strip()
        mkey = music_key(p)
        caps, mmax = cli.music_caps(mkey), cli.MUSIC_MODELS[mkey]["max_seconds"]
        argv = ["music", " " + style if style.startswith("-") else style, "--model", mkey]
        if p.get("seconds") not in (None, ""):
            p = dict(p, seconds=min(float(p["seconds"]), mmax))          # every model has its own maximum length
        if p.get("cover") and not caps["cover"]:
            raise ValueError("%s cannot take over the melody of a song. Use YuE2 or ACE Music for that." % cli.MUSIC_MODELS[mkey]["name"])
        if not caps["abc"]:
            p = dict(p, abc="")
        if not caps["exclude"]:
            p = dict(p, exclude="")
        if not caps["influence"]:
            p = dict(p, guidance="", style_influence=50)
        if cli.MUSIC_MODELS[mkey]["temperature"] is None:
            p = dict(p, temperature="")
        if str(p.get("lyrics") or "").strip():
            argv += ["--lyrics-file", text_file(str(p["lyrics"]).strip()[:20000], ".txt")]
        if p.get("plan") in ("full", "melody", "off"):
            argv += ["--plan", p["plan"]]
        if p.get("cover"):
            src = resolve(p["cover"])
            if not src.lower().endswith(AUD_EXT + VID_EXT):
                raise ValueError("A cover needs an audio file as its reference.")
            argv += ["--cover", src]
        elif str(p.get("abc") or "").strip():
            argv += ["--abc", text_file(str(p["abc"]).strip()[:60000], ".abc")]
        for k in ("seconds", "temperature", "guidance"):
            opt(argv, p, k, cast=num)
        for k in ("weirdness", "style_influence", "variety"):            # sliders like in Suno: 50 is the model's default
            if p.get(k) not in (None, "") and float(p[k]) != 50:
                argv += ["--" + k.replace("_", "-"), str(max(0.0, min(100.0, float(p[k]))))]
        if p.get("vocal") in ("male", "female"):
            argv += ["--vocal", p["vocal"]]
        if p.get("instrumental"):
            argv += ["--instrumental"]
        if p.get("bpm") not in (None, ""):
            argv += ["--bpm", str(max(30.0, min(260.0, float(p["bpm"]))))]
        if re.fullmatch(r"[A-G](#|b)?m?", str(p.get("key") or "")):
            argv += ["--key", p["key"]]
        if p.get("meter") in cli.METERS:
            argv += ["--meter", p["meter"]]
        if p.get("quality") in ("draft", "high"):
            argv += ["--quality", p["quality"]]
        if str(p.get("exclude") or "").strip():
            argv += ["--exclude=" + " ".join(str(p["exclude"]).split())[:400]]
        if p.get("rewrite"):
            argv.append("--rewrite")
        for k in ("steps", "seed"):
            opt(argv, p, k, cast=lambda v: str(int(v)))
        if p.get("format") in ("flac", "mp3"):
            argv += ["--format", p["format"]]
        return "audio", argv
    preset = cli.IMAGE_MODELS.get(str(p.get("model")), {}).get("default_prompt") if mode == "image" else None
    prompt = str(p.get("prompt") or "").strip() if preset else str(need(p, "prompt")).strip()
    if prompt.startswith("-"):
        prompt = " " + prompt
    files = lambda key: [resolve(t) for t in (p.get(key) or [])]
    if mode == "image":
        refs = files("refs")
        argv = (["edit", refs[0], prompt] if refs else ["image", prompt]) + ["--model", need(p, "model")]
        for r in refs[1:]:
            argv += ["--ref", r]
        if p.get("width") and p.get("height"):
            argv += ["--width", str(int(p["width"])), "--height", str(int(p["height"]))]
        else:
            if p.get("aspect") and p["aspect"] != "auto":
                argv += ["--aspect", p["aspect"]]
            opt(argv, p, "mp", cast=num)
        if refs:
            opt(argv, p, "ref_mp", cast=num)
            opt(argv, p, "style_strength", cast=num)
            m = cli.IMAGE_MODELS.get(p["model"], {})
            if m.get("family") in cli.MODERN and not m.get("edit"):
                mode_ = str(p.get("ref_mode") or "")            # without one, the script takes the best way that is installed
                if mode_ and mode_ not in cli.REF_MODES:
                    raise ValueError("Unknown reference type: %s" % mode_)
                if mode_:
                    argv += ["--ref-mode", mode_]
                if mode_ != "describe" and p.get("strength") not in (None, ""):
                    argv += ["--strength", "%.2f" % min(1.0, max(0.05, float(p["strength"])))]
                if mode_ in ("", "via") and p.get("via") in cli.VIA_MODELS:
                    argv += ["--via", p["via"]]
        for k in ("count", "steps", "seed"):
            opt(argv, p, k, cast=lambda v: str(int(v)))
        opt(argv, p, "cfg", cast=num)
        opt(argv, p, "negative")
        if refs and p.get("snapback") is False and cli.IMAGE_MODELS.get(p["model"], {}).get("family") == "ideogram46":
            argv.append("--no-snapback")
        if cli.IMAGE_MODELS.get(p["model"], {}).get("enhance_default"):
            if p.get("enhance") is False:
                argv.append("--no-enhance")
        elif p.get("enhance"):
            argv.append("--enhance")
        if p.get("rewrite"):
            argv.append("--rewrite")
        lora_args(argv, p)
        return "image", argv
    if mode == "layout":
        argv = ["layout", resolve(need(p, "layout_video")), prompt]
        for key in ("first", "last"):
            if p.get(key):
                argv += ["--" + key, resolve(p[key])]
        for kf in p.get("keyframes") or []:
            if kf.get("file") and str(kf.get("pos", "")).strip():
                argv += ["--keyframe", "%s:%s" % (str(kf["pos"]).strip(), resolve(kf["file"]))]
        if p.get("width") or p.get("height"):
            opt(argv, p, "width", cast=lambda v: str(int(v)))
            opt(argv, p, "height", cast=lambda v: str(int(v)))
        else:
            opt(argv, p, "mp", cast=num)
        for k in ("fps", "start", "seconds", "lora_strength", "layout_strength", "ref_strength"):
            opt(argv, p, k, cast=num)
        for k in ("frames", "chunk_frames", "overlap", "seed"):
            opt(argv, p, k, cast=lambda v: str(int(v)))
        opt(argv, p, "negative")
        return "video", argv
    if mode != "video":
        raise ValueError("Unknown type: %s" % mode)
    if p.get("extend"):
        # Extend video: size and frame rate follow the video, only prompt, model, length and a few switches count
        model = need(p, "model")
        if model not in ("ltx", "ltx-uncensored", "h3"):
            raise ValueError("Extending works with LTX-2.5 and MiniMax H3, not with H3 Reference.")
        src = resolve(p["extend"])
        if not src.lower().endswith(VID_EXT):
            raise ValueError("Only videos can be extended.")
        argv = ["extend", src, prompt, "--model", model]
        opt(argv, p, "seconds", cast=lambda v: str(int(float(v))))
        opt(argv, p, "seed", cast=lambda v: str(int(v)))
        if not model.startswith("h3"):
            opt(argv, p, "negative")
        for k in ("enhance", "turbo"):
            if p.get(k) and (k == "turbo") == model.startswith("h3"):
                argv.append("--" + k)
        if p.get("rewrite"):
            argv.append("--rewrite")
        return "video", argv
    first, last = p.get("first"), p.get("last")
    loop = bool(p.get("loop"))
    if loop:
        # Loop: start and end image are the same image (suprfox.py --loop), a separate end image does not count
        if p.get("control") or p.get("ref_videos"):
            raise ValueError("A loop cannot be combined with a control video or reference video.")
        last = None
    if any(p.get(k) for k in ("refs", "ref_videos", "ref_audios")) and p.get("model") != "h3-ref":
        raise ValueError("Reference images, reference videos and reference audio work only with MiniMax H3 Reference (model \"h3-ref\"). Omit the "
                         "model or choose H3 Reference.")
    anchors = []
    if p.get("model") == "h3-ref":
        # H3 Reference only knows text to video: start and end image are anchored as images on the first and last frame, the shape follows the start image
        if first:
            anchors.append("0:" + resolve(first))
            p["aspect"] = gst.near_aspect(resolve(first), p.get("aspect"))
        elif loop:
            raise ValueError("A loop with reference images needs a start image.")
        if last:
            anchors.append("end:" + resolve(last))
        first = last = None
        p.pop("turbo", None)
        if p.get("aspect") not in gst.ASPECTS:
            p["aspect"] = "16:9"
    if last and not first:
        raise ValueError("An end image also needs a start image.")
    if loop and first:
        last = first
    cmd = "flf2v" if first and last else "i2v" if first else "t2v"
    argv = [cmd] + [resolve(x) for x in (first, last) if x] + [prompt, "--model", need(p, "model")]
    if loop:
        argv.append("--loop")
    if not (p.get("control") and not p.get("limit_seconds")):
        opt(argv, p, "seconds", cast=lambda v: str(int(float(v))))
    if cmd == "flf2v":
        w, h = gst.flf_dims(p, resolve(first))
        argv += ["--width", str(w), "--height", str(h)]
    else:
        shape = p.get("aspect") if p.get("aspect") != "auto" else None         # none: a start image gives the video its shape
        if shape or cmd == "t2v":
            argv += ["--aspect", shape or "16:9"]
        opt(argv, p, "mp", cast=num)
    for k in ("fps", "seed", "steps"):
        opt(argv, p, k, cast=lambda v: str(int(v)))
    opt(argv, p, "negative")
    for k in ("enhance", "turbo", "ref_video_audio", "rewrite"):
        if p.get(k):
            argv.append("--" + k.replace("_", "-"))
    if p.get("ref_size") and p["ref_size"] != "match":
        argv += ["--ref-size", p["ref_size"]]
    for key, flag in (("refs", "--ref"), ("ref_videos", "--ref-video"), ("ref_audios", "--ref-audio")):
        for f in files(key):
            argv += [flag, f]
    if p.get("control"):
        argv += ["--control", resolve(p["control"]), "--control-type", p.get("control_type") or "raw"]
        if p.get("control_type") == "canny":
            argv += ["--canny", "%s,%s" % (num(p.get("canny_low") or 0.4), num(p.get("canny_high") or 0.8))]
        opt(argv, p, "control_strength", cast=num)
        opt(argv, p, "control_end", cast=num)
        opt(argv, p, "control_version")
    for spec in anchors:
        argv += ["--keyframe", spec]
    for kf in p.get("keyframes") or []:
        if kf.get("file") and str(kf.get("pos", "")).strip():
            argv += ["--keyframe", "%s:%s" % (str(kf["pos"]).strip(), resolve(kf["file"]))]
    return "video", argv


def error_of(lines, fallback, limit=1500):
    """The error message of a suprfox.py run: its last ERROR line and, if there is one, the HINT line (which model pack to install)."""
    lines = [l for l in lines if l.strip()]
    err = next((l for l in reversed(lines) if "ERROR" in l and not l.startswith("HINT: ")), next((l for l in reversed(lines) if not l.startswith("HINT: ")), fallback))
    hint = next((l[6:] for l in reversed(lines) if l.startswith("HINT: ")), "")
    return err.replace("ERROR: ", "")[:limit] + ("\n" + hint if hint else "")


async def run_job(job, argv):
    outdir = os.path.join(OUT, job["id"])
    os.makedirs(outdir, exist_ok=True)
    env = dict(os.environ, COMFY_HOST=COMFY, STUDIO_JOB=job["id"], STUDIO_SOURCE="studio", PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    env.pop("COMFY_CLIENT_ID", None)
    try:
        proc = await asyncio.create_subprocess_exec(sys.executable, "-u", CLI, *argv, "--out", outdir, "--timeout", "21600",
                                                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, env=env, cwd=outdir)
    except (OSError, ValueError) as e:
        job["status"], job["error"], job["finished"] = "error", "Start failed: %s" % e, time.time()
        touch(True)
        return
    PROCS[job["id"]] = proc
    while True:
        raw = await proc.stdout.readline()
        if not raw:
            break
        line = raw.decode("utf-8", "replace").rstrip()
        if not line or line.startswith("  ..."):
            continue
        if job.get("lora") and line.startswith(("CAPTIONS ", "LORA ")):
            try:
                job["lora"]["payload"] = json.loads(line.split(" ", 1)[1])
            except ValueError:
                pass
            continue
        job["log"].append(line)
        del job["log"][:-60]
        m = SEED.search(line)
        if m and not line.startswith("Prompt: "):
            job["seed"] = int(m.group(1))
        if line.startswith("ENGINE ") and job.get("cmd") == "vedit":
            eng = line[7:].strip()
            if eng in cli.VEDIT_ENGINES:                             # the engine the script chose based on the instruction
                job["model"] = eng
                if "mp" in (job.get("args") or {}) and "--mp" not in argv:
                    job["args"]["mp"] = round(cli.VEDIT_MP.get(eng, 0.9) * (float(argv[argv.index("--mp-scale") + 1]) if "--mp-scale" in argv else 1.0), 2)
                touch(True)
            continue
        if line.startswith("Prompt: "):
            job["prompt_used"] = line[8:].strip()                # this is how it went to the model (with trigger word, rewritten if applicable)
        if line.startswith(("EXTEND {", "MUSIC {", "SPEECH {", "STEMS {")):
            try:
                job["ext"] = json.loads(line[line.index("{"):])       # lengths for the display
                job["log"].pop()                        # machine-readable line, does not belong in the visible log
            except ValueError:
                pass
        log("job", "%s: %s" % (job["id"][:4], line), job=job)
        touch(True)
    rc = await proc.wait()
    PROCS.pop(job["id"], None)
    job["finished"] = time.time()
    if job["status"] != "canceled":
        names = sorted(f for f in os.listdir(outdir) if f.lower().endswith(IMG_EXT + VID_EXT + (AUD_EXT if job["kind"] == "audio" else ())))
        score = next((f for f in sorted(os.listdir(outdir)) if f.lower().endswith(".abc")), None)
        if score:
            try:
                job["abc"] = open(os.path.join(outdir, score), encoding="utf-8").read()[:60000]      # YuE2 score: view, edit, feed back in
            except OSError:
                pass
        if rc == 0 and (names or job.get("lora")):
            files = [file_entry("o", job["id"] + "/" + f) for f in names]
            for f in files:
                await asyncio.to_thread(with_info, f)       # length and size, before the job counts as done: the editor needs them for the timeline
                if job.get("lookpre"):
                    f["pre"] = True                         # generated from a start image with a look: hardness and glow are not added a second time (gst.look_of)
            job["files"], job["status"] = files, "done"
            if job.get("lora"):
                lora_apply(job, payload=job["lora"].pop("payload", None))
            if job.get("sample"):
                lora_sample_done(job)
        else:
            job["status"], job["error"] = "error", error_of(job["log"], "suprfox.py exited with code %s" % rc)
            if job["error"].startswith(cli.CANCELED):                    # stopped somewhere else, in ComfyUI itself or on the command line
                job["status"], job["error"] = "canceled", "Canceled."
            if job["cmd"] == "lora-train" and cli.MEMORY_HINT in job["error"]:
                job["error"] = "There was not enough VRAM for this training. Try a smaller resolution, 1 image per step or a lower rank."
                asyncio.ensure_future(comfy_restart_after_oom())
        log("studio", "Job %s: %s after %ds" % (job["id"][:4], job["status"], job["finished"] - job["created"]), job=job)
    touch(True)


# ---------------------------------------------------------------- Voices for speech output (Drama 3)

SPEECH_MAX_CHARS = 20000
VOICES = []      # [{id, name, file, text, language, seconds, created, busy, error}]
VOICE_LANG = {"German": "de", "English": "en", "French": "fr", "Spanish": "es", "Italian": "it", "Portuguese": "pt", "Dutch": "nl", "Polish": "pl", "Turkish": "tr",
              "Russian": "ru", "Chinese": "zh", "Japanese": "ja", "Korean": "ko", "Swedish": "sv", "Danish": "da", "Czech": "cs", "Greek": "el", "Hungarian": "hu"}


def speech_speed(p):
    """The speaking speed of a speech job: 1 as spoken, up to 2 twice as fast. Slower does not exist, stretched speech sounds bad."""
    try:
        v = float(p.get("speed") or 1)
    except (TypeError, ValueError):
        v = 0
    if not 1 <= v <= cli.SPEECH_FASTEST:
        raise ValueError("The speaking speed goes from 1 (as spoken) to 2 (twice as fast).")
    return v


def speech_origin(tok):
    """The job that made the finished speech with this token."""
    for j in S["jobs"].values():
        if j["cmd"] == "speech" and any(f.get("token") == tok for f in j.get("files") or []):
            return j
    raise ValueError("Only finished speech from the history can become faster here.")


def speech_total(p, old):
    """How much faster finished speech ends up than the model spoke it: it may already have been made faster before."""
    return round(speech_speed(p) * float((old.get("args") or {}).get("speed") or 1), 2)


def speech_cast(p):
    """The cast of a speech job, one entry per speaker: a saved voice (its entry from VOICES), a clip just for this take
    ({"clip": path, "text", "name"}) or None for a random voice. Allowed are the ID or name of a voice, a file token ("u:...")
    and {"file": token, "text": transcript, "name": name in the text}."""
    cast = []
    for x in (p.get("voices") or [])[:cli.SPEECH_MAX_SPEAKERS]:
        tok, text, name = (x.get("file"), x.get("text"), x.get("name")) if isinstance(x, dict) else (x, "", "")
        tok = str(tok or "").strip()
        if isinstance(x, dict) and x.get("voice"):
            tok = str(x["voice"]).strip()
        if not tok:
            cast.append(None)
            continue
        v = voice_get(tok) or next((o for o in VOICES if o["name"].lower() == tok.lower()), None)
        if v:
            cast.append(v)
        elif re.match(r"[uoci]:", tok):
            src = resolve(tok)
            if not src.lower().endswith(AUD_EXT + VID_EXT):
                raise ValueError("A voice sample must be an audio file or a video with sound.")
            cast.append({"clip": src, "text": str(text or "").strip()[:4000], "name": " ".join(str(name or "").split())[:40]})
        else:
            raise ValueError("The voice “%s” does not exist (anymore). Choose another one." % tok[:40])
    while cast and cast[-1] is None:
        cast.pop()
    return cast


def voices_load():
    os.makedirs(VOICE_DIR, exist_ok=True)
    try:
        VOICES[:] = json.load(open(os.path.join(VOICE_DIR, "voices.json"), encoding="utf-8"))
    except (OSError, ValueError):
        VOICES[:] = []
    for v in VOICES:
        if v.get("busy"):               # the server was stopped in the middle of the preparation
            v["busy"], v["error"] = False, "Preparation was interrupted. Delete the voice and create it again."


def voices_save():
    tmp = os.path.join(VOICE_DIR, "voices.json.tmp")
    json.dump(VOICES, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, os.path.join(VOICE_DIR, "voices.json"))


def voice_get(vid):
    return next((v for v in VOICES if v["id"] == vid), None)


def voices_view():
    return {"voices": [dict({k: v.get(k) for k in ("id", "name", "text", "language", "seconds", "created", "error")}, busy=bool(v.get("busy")),
                            url="/files/v/" + v["file"] if v.get("file") else None) for v in sorted(VOICES, key=lambda v: v["name"].lower())]}


async def voice_prepare(v, src, length):
    """Shortens the clip at a pause and has Qwen3-ASR write down the transcript (a short job in the queue)."""
    job = new_job(kind="audio", cmd="voice", model="qwen3-asr", prompt="Prepare voice “%s”" % v["name"], hidden=True, temp=True)
    outdir = os.path.join(VOICE_DIR, "tmp_" + v["id"])
    os.makedirs(outdir, exist_ok=True)
    env = dict(os.environ, COMFY_HOST=COMFY, STUDIO_JOB=job["id"], STUDIO_SOURCE="studio", PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    env.pop("COMFY_CLIENT_ID", None)
    out, rc = "", 1
    try:
        proc = await asyncio.create_subprocess_exec(sys.executable, "-u", CLI, "voice", src, "--voice-length", length, "--out", outdir, "--timeout", "3600",
                                                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, env=env, cwd=outdir)
        v["busy"] = job["id"]
        PROCS[job["id"]] = proc
        out = (await proc.communicate())[0].decode("utf-8", "replace")
        rc = proc.returncode
    except OSError as e:
        out = "ERROR: %s" % e
    PROCS.pop(job["id"], None)
    job["finished"] = time.time()
    info, clip = None, next((f for f in sorted(os.listdir(outdir)) if f.lower().endswith(AUD_EXT)), None)
    for line in out.splitlines():
        if line.startswith("VOICE {"):
            try:
                info = json.loads(line[6:])
            except ValueError:
                pass
    if v not in VOICES:                      # deleted in the meantime
        shutil.rmtree(outdir, ignore_errors=True)
        job["status"] = "canceled"
        touch(True)
        return
    if rc == 0 and clip and info is not None:
        v["file"] = v["id"] + os.path.splitext(clip)[1].lower()
        os.replace(os.path.join(outdir, clip), os.path.join(VOICE_DIR, v["file"]))
        v.update(text=str(info.get("transcript") or "").strip(), seconds=info.get("seconds"), language=VOICE_LANG.get(str(info.get("language") or "").split(",")[0], ""), error="")
        if not v["text"]:
            v["error"] = "No speech was detected in the clip. Enter the transcript by hand or use a different clip."
        job["status"] = "done"
        log("studio", "Voice “%s” is ready (%.0f s, %d characters of transcript)" % (v["name"], v["seconds"] or 0, len(v["text"])))
    else:
        v["error"] = error_of(out.splitlines(), "Preparation failed", 500)
        job["status"], job["error"] = "error", v["error"]
        log("studio", "Could not prepare the voice “%s”: %s" % (v["name"], v["error"]))
    v["busy"] = False
    shutil.rmtree(outdir, ignore_errors=True)
    voices_save()
    touch(True)


async def api_voices(req):
    return web.json_response(voices_view())


async def api_voice_create(req):
    d = await body(req)
    name = " ".join(str(d.get("name") or "").split())[:40]
    try:
        src = resolve(str(d.get("file") or ""))
    except ValueError as e:
        return web.json_response({"error": str(e)}, status=400)
    if not src.lower().endswith(AUD_EXT + VID_EXT):
        return web.json_response({"error": "A voice sample must be an audio file or a video with sound."}, status=400)
    if not name:
        return web.json_response({"error": "Give the voice a name."}, status=400)
    if any(v["name"].lower() == name.lower() for v in VOICES):
        return web.json_response({"error": "A voice with this name already exists."}, status=400)
    if not S["comfy_up"]:
        return web.json_response({"error": "ComfyUI is not reachable right now."}, status=503)
    length = d.get("length") if d.get("length") in cli.SPEECH_LENGTHS else "20 s"
    v = {"id": uuid.uuid4().hex[:10], "name": name, "file": "", "text": "", "language": "", "seconds": None, "created": time.time(), "busy": True, "error": ""}
    VOICES.append(v)
    voices_save()
    asyncio.ensure_future(voice_prepare(v, src, length))
    return web.json_response(dict(voices_view(), id=v["id"]))


async def api_voice_update(req):
    v, d = voice_get(req.match_info["id"]), await body(req)
    if not v:
        return web.json_response({"error": "Unknown voice"}, status=404)
    if "name" in d:
        name = " ".join(str(d["name"] or "").split())[:40]
        if not name:
            return web.json_response({"error": "Give the voice a name."}, status=400)
        if any(o is not v and o["name"].lower() == name.lower() for o in VOICES):
            return web.json_response({"error": "A voice with this name already exists."}, status=400)
        v["name"] = name
    if "text" in d and not v.get("busy"):
        v["text"] = str(d["text"] or "").strip()[:4000]
        if v["text"] and v.get("file"):
            v["error"] = ""
    voices_save()
    return web.json_response(voices_view())


async def api_voice_delete(req):
    v = voice_get(req.match_info["id"])
    if not v:
        return web.json_response({"error": "Unknown voice"}, status=404)
    VOICES.remove(v)
    proc = PROCS.get(v.get("busy")) if isinstance(v.get("busy"), str) else None
    if proc:
        try:
            proc.kill()
        except ProcessLookupError:
            pass
    if v.get("file"):
        try:
            os.remove(os.path.join(VOICE_DIR, v["file"]))
        except OSError:
            pass
    voices_save()
    log("studio", "Voice “%s” deleted" % v["name"])
    return web.json_response(voices_view())


async def api_submit(req):
    p = await body(req)
    if S["comfy_up"] and not p.get("model") and not p.get("engine"):
        await installed()           # the job leaves the choice to us: know what is there
    try:
        # Music: several versions of the same song are separate jobs, each with its own random seed
        more = max(0, min(3, int(p.pop("versions", 1) or 1) - 1)) if p.get("mode") in ("music", "speech") and not p.get("studio") and not p.get("file") else 0
        job = submit_job(copy.deepcopy(p))
        studio_claim(job)
        for i in range(more):
            q = copy.deepcopy(p)
            if q.get("seed") not in (None, ""):
                q["seed"] = int(q["seed"]) + i + 1
            submit_job(q)
    except (ValueError, TypeError, KeyError) as e:
        return web.json_response({"error": str(e)}, status=400)
    except RuntimeError as e:
        return web.json_response({"error": str(e)}, status=503)
    return web.json_response({"id": job["id"]})


def look_pregrade(p, studio):
    """Scene with a look and the switch “already on the start image”: start and end image go to the video model with the full look, which carries it on.
    The scene's images stay as they are; copies are created here. Returns True if this happened."""
    given = p.pop("look_pre", None)       # from the editor: the look as it currently is there (the project may not be saved yet)
    if not (isinstance(studio, dict) and studio.get("slot") == "main" and p.get("mode") == "video" and p.get("first")):
        return False
    if isinstance(given, dict):
        n = gst.look_norm(given)
        L = dict(gst.LOOK, **n) if n and not n.get("off") else None
        if L and gst.look_neutral(L):
            L = None
    else:
        try:
            doc = proj_load(studio.get("project"))
            L = gst.look_of(doc, gst.clip_by(doc, studio.get("clip")), "ref")
        except (web.HTTPNotFound, ValueError):
            return False
        L = L if L and L.get("pre") else None
    if not L:
        return False
    for k in ("first", "last"):
        if p.get(k):
            src = resolve(p[k])
            name = "%s_look_%s.png" % (uuid.uuid4().hex[:8], re.sub(r"[^0-9A-Za-z_-]", "_", os.path.splitext(os.path.basename(src))[0])[:40])
            r = subprocess.run(gst.look_argv(ff("ffmpeg"), src, os.path.join(UP, name), L, LOOK_DIR, gst.probe(src, ff("ffprobe"))), capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if r.returncode != 0 or not os.path.isfile(os.path.join(UP, name)):
                raise ValueError("Could not apply the look (%s): %s" % ("Start image" if k == "first" else "End image", (r.stderr or "").strip()[-200:]))
            p[k] = "u:" + name
    return True


def submit_job(p):
    """Starts a job from form values. ValueError for invalid input, RuntimeError if ComfyUI is missing."""
    studio = p.pop("studio", None)
    lookpre = look_pregrade(p, studio)
    kind, argv = build_argv(p)
    if not S["comfy_up"]:
        raise RuntimeError("ComfyUI is not reachable right now.")
    skip = ("mode", "prompt", "model", "image", "mask", "extend", "lyrics", "abc", "cover", "voices", "video", "init", "frame_t")
    args = {k: v for k, v in p.items() if k not in skip and v not in (None, "", [], False) and not isinstance(v, (list, dict))}
    for k in ("refs", "ref_videos", "ref_audios", "keyframes"):
        if p.get(k):
            args[k] = len(p[k])
    if p.get("loras") and "--lora" in argv:
        args["lora"] = ", ".join(str(l.get("name")) for l in p["loras"] if isinstance(l, dict))
    params, old = p, None
    if argv[0] == "speech" and p.get("file"):           # text, voices and settings of the first recording stay
        old = speech_origin(p["file"])
        new = dict({k: p[k] for k in ("title", "format") if p.get(k)}, speed=speech_total(p, old))
        args, params = dict(old.get("args") or {}, **new), old.get("params") and dict(old["params"], **new)
        p.update(model=old["model"], prompt=old["prompt"])
    elif argv[0] == "speech":
        if speech_speed(p) <= 1:
            p.pop("speed", None)
            args.pop("speed", None)
        cast = speech_cast(p)
        args.update(chars=len(str(p.get("prompt") or "")), speakers=cli.speech_script(str(p.get("prompt") or ""), [v.get("name", "") if v else "" for v in cast])[1],
                    voice_names=", ".join(v.get("name") or "Clip" for v in cast if v)[:200])
        p["model"] = "drama3"
    elif argv[0] == "vedit":
        p["model"] = argv[argv.index("--engine") + 1] if "--engine" in argv else pick_engine(p["op"], bool(p.get("refs")))
        dur = float(gst.probe(argv[1], ff("ffprobe")).get("dur") or 5.0) - float(p.get("start") or 0)
        limit = VEDIT_LIMIT.get(p["model"]) or (1e9 if p["model"] in cli.VEDIT_UTIL + cli.VEDIT_TOOLS else 15.0 if p["model"] in cli.VEDIT_H3 else 10.5)
        args.update(op_name=cli.VEDIT_NAMES[p["op"]], seconds=round(max(0.2, min(dur, limit, float(p.get("seconds") or 1e9))), 1))
        if p["model"] not in cli.VEDIT_UTIL + cli.VEDIT_TOOLS:
            args["mp"] = float(p.get("mp") or cli.VEDIT_MP.get(p["model"], 0.9))
        for k in ("start", "detail", "refs"):
            args.pop(k, None)
    elif argv[0] == "stems":
        p["model"] = "bandit-v2"
        p["prompt"] = "Split stems: %s" % next(a[8:] for a in argv if a.startswith("--title="))
        args = {k: (", ".join(v) if isinstance(v, list) else v) for k, v in p.items() if k in ("keep", "mix", "format") and v}
    elif kind == "audio":
        args.update({k: True for k, on in (("vocals", str(p.get("lyrics") or "").strip() and not p.get("instrumental")), ("cover", p.get("cover")), ("own_abc", not p.get("cover") and str(p.get("abc") or "").strip())) if on})
        p["model"] = music_key(p)
    job = new_job(kind=kind, cmd=argv[0], model=p.get("model") or "ltx", prompt=str(p.get("prompt") or "").strip(), args=args, params=params)
    if old:
        job.update(seed=old.get("seed"), inputs=copy.deepcopy(old.get("inputs")))
    if argv[0] == "extend":
        # remember the previous take: the web UI offers a way back to it from the extension
        tok = str(p["extend"])
        job["before"] = file_entry(*tok.split(":", 1))
        job["parent"] = next((j["id"] for j in S["jobs"].values() if j is not job and not j.get("hidden") and any(f.get("token") == tok for f in j.get("files") or [])), None)
    if argv[0] == "vedit":
        job["before"] = file_entry(*str(p["video"]).split(":", 1))       # the source video: the web UI shows it for comparison
    if lookpre:
        job["lookpre"] = True
    if isinstance(studio, dict):
        job["studio"] = {k: str(studio.get(k) or "")[:40] for k in ("project", "clip", "slot")}     # belongs to a clip in the Studio
    log("studio", "New job %s: %s, %s: %s" % (job["id"][:4], model_name(job), argv[0], headline(job)), job=job)
    asyncio.ensure_future(run_job(job, argv))
    return job


async def api_select(req):
    """Automatic selection for the image editor: returns a mask (white = selected) for subject, background or a clicked object."""
    p = await body(req)
    try:
        img = resolve(need(p, "image"))
        what = p.get("what") or "subject"
        if what not in ("subject", "background", "object"):
            raise ValueError("Unknown selection: %s" % what)
        argv = ["select", img, "--what", what]
        if what == "object":
            for key in ("points", "exclude"):
                pts = " ".join("%d,%d" % (int(x), int(y)) for x, y in (p.get(key) or []))
                if pts:
                    argv += ["--" + key, pts]
            if str(p.get("text") or "").strip():
                argv.append("--text=" + str(p["text"]).strip())
            if len(argv) == 4:
                raise ValueError("An object needs a click point or a description.")
    except (ValueError, TypeError, KeyError) as e:
        return web.json_response({"error": str(e)}, status=400)
    if not S["comfy_up"]:
        return web.json_response({"error": "ComfyUI is not reachable right now."}, status=503)
    job = new_job(kind="image", cmd="select", model="sam" if what == "object" else "birefnet", args={"what": what}, hidden=True, temp=True)
    sub = "sel_" + job["id"]
    outdir = os.path.join(UP, sub)
    os.makedirs(outdir, exist_ok=True)
    env = dict(os.environ, COMFY_HOST=COMFY, STUDIO_JOB=job["id"], STUDIO_SOURCE="studio", PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    env.pop("COMFY_CLIENT_ID", None)
    proc = await asyncio.create_subprocess_exec(sys.executable, "-u", CLI, *argv, "--out", outdir, "--timeout", "600",
                                                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, env=env, cwd=outdir)
    out = (await proc.communicate())[0].decode("utf-8", "replace")
    job["finished"] = time.time()
    names = sorted(f for f in os.listdir(outdir) if f.lower().endswith(".png"))
    if proc.returncode == 0 and names:
        job["status"] = "done"
        touch(True)
        return web.json_response(file_entry("u", sub + "/" + names[0]))
    job["status"], job["error"] = "error", error_of(out.splitlines(), "Selection failed", 500)
    log("studio", "Selection failed: %s" % job["error"])
    touch(True)
    return web.json_response({"error": job["error"]}, status=500)


async def api_vselect(req):
    """Tracks the selection from the video editor through the whole video and returns the mask video with a preview (green area).
    This lets you check before rendering whether the selection sits correctly everywhere."""
    p = await body(req)
    try:
        src = resolve(need(p, "video"))
        if not src.lower().endswith(VID_EXT):
            raise ValueError("Tracking only works in a video.")
        argv = ["vselect", src]
        q = dict(p, mask=None)
        tail = []
        if not vedit_select_argv(q, src, tail):
            raise ValueError("First mark something in the video or describe the object.")
        # vselect uses --what instead of --select
        argv += ["--what" if a == "--select" else a for a in tail]
    except (ValueError, TypeError, KeyError) as e:
        return web.json_response({"error": str(e)}, status=400)
    if not S["comfy_up"]:
        return web.json_response({"error": "ComfyUI is not reachable right now."}, status=503)
    job = new_job(kind="video", cmd="vselect", model="sam", args={}, hidden=True, temp=True)
    sub = "vsel_" + job["id"]
    outdir = os.path.join(UP, sub)
    os.makedirs(outdir, exist_ok=True)
    env = dict(os.environ, COMFY_HOST=COMFY, STUDIO_JOB=job["id"], STUDIO_SOURCE="studio", PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    env.pop("COMFY_CLIENT_ID", None)
    proc = await asyncio.create_subprocess_exec(sys.executable, "-u", CLI, *argv, "--out", outdir, "--timeout", "1800",
                                                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, env=env, cwd=outdir)
    PROCS[job["id"]] = proc
    out = (await proc.communicate())[0].decode("utf-8", "replace")
    PROCS.pop(job["id"], None)
    job["finished"] = time.time()
    names = sorted(f for f in os.listdir(outdir) if f.lower().endswith(".mp4"))
    mask = next((f for f in names if not f.endswith("_preview.mp4")), None)
    prev = next((f for f in names if f.endswith("_preview.mp4")), None)
    if proc.returncode == 0 and mask and prev:
        job["status"] = "done"
        touch(True)
        info = {}
        for line in out.splitlines():
            if line.startswith("VSELECT {"):
                try:
                    info = json.loads(line[8:])
                except ValueError:
                    pass
        return web.json_response({"mask": file_entry("u", sub + "/" + mask), "preview": file_entry("u", sub + "/" + prev), "info": info})
    err = error_of(out.splitlines(), "Tracking failed", 500)
    job["status"], job["error"] = ("canceled", "") if job["status"] == "canceled" else ("error", err)
    log("studio", "Selection in the video failed: %s" % err[:300])
    touch(True)
    return web.json_response({"error": err}, status=500)


async def cancel_prompts(job):
    running = {q["pid"] for q in S["queue"] if q["running"]}
    for pid in job["prompts"]:
        if pid in TR:
            try:
                if pid in running:
                    await cpost("/interrupt", {})
                else:
                    await cpost("/queue", {"delete": [pid]})
            except Exception as e:
                log("studio", "Could not send the cancel request to ComfyUI: %s" % e)


async def api_cancel(req):
    job = S["jobs"].get(req.match_info["id"])
    if not job:
        return web.json_response({"error": "Unknown job"}, status=404)
    if job["status"] in ("starting", "queued", "running"):
        if job["source"] == "studio":
            job["status"], job["error"], job["finished"] = "canceled", "Canceled.", time.time()
        proc = PROCS.get(job["id"])
        await cancel_prompts(job)
        if proc:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
        log("studio", "Job %s canceled" % job["id"][:4], job=job)
        touch(True)
    return web.json_response({"ok": True})


async def api_midi(req):
    """The score of a song as a MIDI file (vocal melody, instrumental melody, chords). YuE2 writes ABC, cli.abc_to_midi converts it."""
    job = S["jobs"].get(req.match_info["id"])
    if not job or not (job.get("abc") or "").strip():
        return web.json_response({"error": "There is no score for this song."}, status=404)
    try:
        data = cli.abc_to_midi(job["abc"])
    except Exception as e:
        return web.json_response({"error": "Could not convert the score to MIDI: %s" % e}, status=422)
    return web.Response(body=data, content_type="audio/midi", headers={"Content-Disposition": "attachment; filename=\"%s.mid\"" % job["id"]})


async def api_hide(req):
    job = S["jobs"].get(req.match_info["id"])
    if job and job["status"] not in ("starting", "queued", "running"):
        job["hidden"] = True     # files stay on disk, only the entry disappears
        CHANGED.add(job["id"])
        touch(True)
    return web.json_response({"ok": True})


def job_delete_files(job):
    """Deletes the result files of a job: everything under data/outputs/<job>/ (including subfolders such as parts/ of a video extension)
    and the originals in ComfyUI's output folder (output/suprfox/<name>, where suprfox.py puts everything). References, masks and before images
    in the input folder stay, since jobs share them. Returns (count, bytes)."""
    paths = []
    own = os.path.join(OUT, job["id"]) if re.fullmatch(r"[0-9a-f]{6,32}", str(job.get("id") or "")) else None
    if own and os.path.isdir(own):
        for root, _, names in os.walk(own):
            for name in names:
                paths += [os.path.join(root, name), os.path.join(COMFY_OUT, "suprfox", name)]
    for f in job.get("files") or []:
        kind, _, rel = str(f.get("token") or "").partition(":")
        base = {"o": OUT, "c": COMFY_OUT}.get(kind)
        if not base or not rel:
            continue
        path = os.path.realpath(os.path.join(base, rel.replace("/", os.sep)))
        if path.startswith(os.path.realpath(base) + os.sep):
            paths.append(path)
            if kind == "o":
                paths.append(os.path.join(COMFY_OUT, "suprfox", os.path.basename(rel)))
    n = size = 0
    for path in dict.fromkeys(paths):
        try:
            b = os.path.getsize(path)
            os.remove(path)
            n, size = n + 1, size + b
        except FileNotFoundError:
            pass
        except OSError as e:
            log("studio", "File not deleted: %s (%s)" % (os.path.basename(path), e))
    if own and os.path.isdir(own):
        for root, _, _ in os.walk(own, topdown=False):       # only empty folders disappear
            try:
                os.rmdir(root)
            except OSError:
                pass
    return n, size


async def api_job(req):
    """A single job, for example the previous take of an extension that the history has not loaded yet."""
    job = S["jobs"].get(req.match_info["id"])
    if not job or job.get("hidden"):
        return web.json_response({"error": "This entry no longer exists."}, status=404)
    return web.json_response(job_view(job))


async def api_delete(req):
    """Removes a job from the history and deletes its result files from the computer. Cannot be undone."""
    job = S["jobs"].get(req.match_info["id"])
    if not job:
        return web.json_response({"ok": True, "files": 0})
    if job["status"] in ("starting", "queued", "running"):
        return web.json_response({"error": "The job is still running. Cancel it first, then delete it."}, status=409)
    n, size = job_delete_files(job)
    job["hidden"], job["files"], job["deleted"] = True, [], time.time()
    for p in LP.values():       # a test image that no longer exists also disappears from the LoRA card
        hit = [r for r in p.get("results", {}).values() if r.get("sample_job") == job["id"] and r.get("sample")]
        for r in hit:
            r.pop("sample", None)
        if hit:
            lora_save(p)
            S["dirty_loras"] = True
    LOG.drop(job["id"])
    log("studio", "Job %s deleted, %d file(s), %.1f MB" % (job["id"][:4], n, size / 1e6))
    CHANGED.add(job["id"])
    touch(True)
    return web.json_response({"ok": True, "files": n, "bytes": size})


def upright(path):
    """Phones save many photos lying on their side and note in the file how to turn them. Here the picture is really turned, because not every program that
    gets it later follows the note."""
    try:
        from PIL import Image, ImageOps
        with Image.open(path) as im:
            if im.getexif().get(0x0112, 1) == 1:
                return
            kind, more = "JPEG" if im.format == "MPO" else im.format, {"icc_profile": im.info.get("icc_profile")}       # MPO: a JPEG with a second picture for HDR
            if kind in ("JPEG", "WEBP"):
                more["quality"] = 95
            ImageOps.exif_transpose(im).save(path + ".tmp", kind, **more)
        os.replace(path + ".tmp", path)
    except Exception as e:                             # then it stays as it is
        print("Could not turn %s: %s" % (os.path.basename(path), e), flush=True)


async def api_upload(req):
    reader = await req.multipart()
    part = await reader.next()
    while part is not None and part.name != "file":
        part = await reader.next()
    if part is None:
        return web.json_response({"error": "No file"}, status=400)
    base, ext = os.path.splitext(os.path.basename(part.filename or "file"))
    ext = ext.lower()
    if ext not in IMG_EXT + VID_EXT + AUD_EXT:
        return web.json_response({"error": "File type %s is not supported." % (ext or "?")}, status=400)
    name = "%s_%s%s" % (uuid.uuid4().hex[:8], re.sub(r"[^A-Za-z0-9_-]+", "_", base)[:60] or "file", ext)
    with open(os.path.join(UP, name), "wb") as f:
        while True:
            chunk = await part.read_chunk(1 << 20)
            if not chunk:
                break
            f.write(chunk)
    if ext in IMG_EXT:
        await asyncio.to_thread(upright, os.path.join(UP, name))
    return web.json_response(await asyncio.to_thread(with_info, file_entry("u", name)))


# ---------------------------------------------------------------- Custom fonts for text clips in the Studio
FONTS = gst.CUSTOM     # [{id, family, bold, italic, var, file, orig, size, added}], the same list the export picks the font from


def fonts_load():
    os.makedirs(FONT_DIR, exist_ok=True)
    gst.FONT_HOME = FONT_DIR
    try:
        FONTS[:] = [e for e in json.load(open(os.path.join(FONT_DIR, "fonts.json"), encoding="utf-8")) if e.get("family") and os.path.isfile(os.path.join(FONT_DIR, str(e.get("file"))))]
    except (OSError, ValueError):
        FONTS[:] = []


def fonts_save():
    tmp = os.path.join(FONT_DIR, "fonts.json.tmp")
    json.dump(FONTS, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, os.path.join(FONT_DIR, "fonts.json"))


def font_drop(e):
    if e in FONTS:
        FONTS.remove(e)
    try:
        os.remove(os.path.join(FONT_DIR, e["file"]))
    except OSError:
        pass


def fonts_view():
    fams = {}
    for e in FONTS:
        fams.setdefault(e["family"], []).append(e)
    own = [{"name": n, "base": False, "styles": [{"id": e["id"], "bold": bool(e.get("bold")), "italic": bool(e.get("italic")), "variable": e["var"][:2] if e.get("var") else None,
                                                  "url": "/fonts/" + e["file"], "file": e.get("orig"), "size": e.get("size")}
                                                 for e in sorted(es, key=lambda e: (bool(e.get("italic")), bool(e.get("bold"))))]}
           for n, es in sorted(fams.items(), key=lambda kv: kv[0].lower())]
    return {"fonts": [{"name": n, "base": True} for n in gst.BASE_FONTS] + own}


async def api_fonts(req):
    return web.json_response(fonts_view())


async def api_font_add(req):
    """Upload font files: multipart/form-data, field file (may be repeated), optional field name as the family name for all files of this request."""
    if not (req.content_type or "").startswith("multipart/"):
        return web.json_response({"error": "Send the font file as multipart/form-data in the field file."}, status=400)
    reader = await req.multipart()
    got, errors, family = [], [], ""
    os.makedirs(FONT_DIR, exist_ok=True)
    while True:
        part = await reader.next()
        if part is None:
            break
        if part.name == "name":
            family = gst.font_family_clean((await part.text())[:200])
            continue
        if part.name != "file" or not part.filename or len(got) >= 60:
            continue
        orig = os.path.basename(part.filename.replace("\\", "/"))
        ext = os.path.splitext(orig)[1].lower()
        if ext not in gst.FONT_EXT:
            errors.append({"file": orig, "error": "“%s” is not a font file. TTF, OTF, WOFF and WOFF2 work." % orig})
            continue
        fid = uuid.uuid4().hex[:8]
        path, size = os.path.join(FONT_DIR, fid + ext), 0
        with open(path, "wb") as f:
            while size <= FONT_MAX:
                chunk = await part.read_chunk(1 << 20)
                if not chunk:
                    break
                size += len(chunk)
                f.write(chunk)
        if size > FONT_MAX:
            os.remove(path)
            errors.append({"file": orig, "error": "“%s” is larger than 30 MB." % orig})
            continue
        got.append((fid, ext, orig, size, path))
    added, base = [], {b.lower() for b in gst.BASE_FONTS}
    for fid, ext, orig, size, path in got:
        try:
            info = await asyncio.to_thread(gst.font_inspect, path, os.path.splitext(orig)[0])
        except ValueError as e:
            os.remove(path)
            errors.append({"file": orig, "error": "“%s”: %s" % (orig, e)})
            continue
        if family:
            info["family"] = family
        if info["family"].lower() in base:
            os.remove(path)
            errors.append({"file": orig, "error": "“%s” has the same name as a built-in font. Enter a different name when uploading." % info["family"]})
            continue
        same = [e for e in FONTS if e["family"].lower() == info["family"].lower()]
        if same:
            info["family"] = same[0]["family"]
        for old in [e for e in same if bool(e.get("bold")) == info["bold"] and bool(e.get("italic")) == info["italic"]]:
            font_drop(old)                                  # the same face again: the new file replaces the old one
        FONTS.append(dict(info, id=fid, file=fid + ext, orig=orig[:120], size=size, added=time.time()))
        added.append({"name": info["family"], "id": fid, "bold": info["bold"], "italic": info["italic"], "variable": bool(info["var"])})
    if not added:
        return web.json_response({"error": errors[0]["error"] if errors else "No font file in the field file.", "errors": errors}, status=400)
    fonts_save()
    return web.json_response(dict(fonts_view(), added=added, errors=errors))


async def api_font_delete(req):
    """Delete a custom font. The key is the family name (all faces) or the ID of a single face."""
    key = req.match_info["key"]
    if key.lower() in {b.lower() for b in gst.BASE_FONTS}:
        return web.json_response({"error": "Built-in fonts cannot be deleted."}, status=400)
    hit = [e for e in FONTS if e["id"] == key] or [e for e in FONTS if e["family"].lower() == key.lower()]
    if not hit:
        return web.json_response({"error": "Unknown font"}, status=404)
    removed = [{"name": e["family"], "id": e["id"]} for e in hit]
    for e in hit:
        font_drop(e)
    fonts_save()
    return web.json_response(dict(fonts_view(), removed=removed))


async def font_file(req):
    name = req.match_info["name"]
    path = os.path.join(FONT_DIR, name)
    if not re.fullmatch(r"[0-9a-f]{8}\.(ttf|otf|woff2?)", name) or not os.path.isfile(path):
        raise web.HTTPNotFound()
    return web.FileResponse(path, headers={"Cache-Control": "public, max-age=31536000, immutable", "Access-Control-Allow-Origin": "*"})


# ---------------------------------------------------------------- Custom LUTs (.cube) for the Look tab in the Studio
LUTS = []           # [{id, name, size (steps per axis), orig, bytes, added}]
LUT_BYTES = 40 << 20


def luts_load():
    os.makedirs(LUT_DIR, exist_ok=True)
    gst.LUT_HOME = LUT_DIR
    try:
        LUTS[:] = [e for e in json.load(open(os.path.join(LUT_DIR, "luts.json"), encoding="utf-8")) if e.get("id") and gst.lut_file(e["id"])]
    except (OSError, ValueError):
        LUTS[:] = []


def luts_save():
    tmp = os.path.join(LUT_DIR, "luts.json.tmp")
    json.dump(LUTS, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, os.path.join(LUT_DIR, "luts.json"))


def luts_view():
    return [{"id": e["id"], "name": e["name"], "size": e.get("size"), "file": e.get("orig")} for e in sorted(LUTS, key=lambda e: e["name"].lower())]


async def api_luts(req):
    return web.json_response({"luts": luts_view()})


async def api_lut_add(req):
    """Upload LUTs: multipart/form-data, field file (may be repeated), optional field name (only for a single file) as the display name.
    A LUT with the same name replaces the old one and keeps its ID, so that looks using it stay correct."""
    if not (req.content_type or "").startswith("multipart/"):
        return web.json_response({"error": "Send the LUT as multipart/form-data in the field file."}, status=400)
    reader = await req.multipart()
    got, errors, given = [], [], ""
    os.makedirs(LUT_DIR, exist_ok=True)
    while True:
        part = await reader.next()
        if part is None:
            break
        if part.name == "name":
            given = re.sub(r"\s+", " ", (await part.text())[:80]).strip()
            continue
        if part.name != "file" or not part.filename or len(got) >= 20:
            continue
        orig = os.path.basename(part.filename.replace("\\", "/"))
        if os.path.splitext(orig)[1].lower() != ".cube":
            errors.append({"file": orig, "error": "“%s” is not a .cube file. Please convert other formats (3dl, look, png) to .cube first." % orig})
            continue
        path, size = os.path.join(LUT_DIR, "new_%s.part" % uuid.uuid4().hex[:8]), 0
        with open(path, "wb") as f:
            while size <= LUT_BYTES:
                chunk = await part.read_chunk(1 << 20)
                if not chunk:
                    break
                size += len(chunk)
                f.write(chunk)
        if size > LUT_BYTES:
            os.remove(path)
            errors.append({"file": orig, "error": "“%s” is larger than 40 MB." % orig})
            continue
        got.append((orig, size, path))
    added = []
    for orig, size, path in got:
        try:
            n = (await asyncio.to_thread(gst.lut_parse, path))[0]
        except (ValueError, OSError) as e:
            os.remove(path)
            errors.append({"file": orig, "error": "“%s”: %s" % (orig, e)})
            continue
        name = (given if given and len(got) == 1 else os.path.splitext(orig)[0].replace("_", " ").strip())[:80] or "LUT"
        old = next((e for e in LUTS if e["name"].lower() == name.lower()), None)
        if old:
            lid = old["id"]
            LUTS.remove(old)
        else:
            base = name.lower()
            for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
                base = base.replace(a, b)
            base = re.sub(r"[^a-z0-9]+", "-", base).strip("-")[:32].strip("-") or "lut"
            lid, i = base, 2
            while any(e["id"] == lid for e in LUTS):
                lid, i = "%s-%d" % (base, i), i + 1
        os.replace(path, os.path.join(LUT_DIR, lid + ".cube"))
        LUTS.append({"id": lid, "name": name, "size": n, "orig": orig[:120], "bytes": size, "added": time.time()})
        added.append({"id": lid, "name": name, "size": n, "replaced": bool(old)})
    if not added:
        return web.json_response({"error": errors[0]["error"] if errors else "No file in the field file.", "errors": errors}, status=400)
    luts_save()
    return web.json_response({"luts": luts_view(), "added": added, "errors": errors})


async def api_lut_delete(req):
    """Delete a LUT. Looks that use it are rendered without it from then on."""
    key = req.match_info["id"]
    e = next((e for e in LUTS if e["id"] == key), None) or next((e for e in LUTS if e["name"].lower() == key.lower()), None)
    if not e:
        return web.json_response({"error": "Unknown LUT"}, status=404)
    LUTS.remove(e)
    try:
        os.remove(os.path.join(LUT_DIR, e["id"] + ".cube"))
    except OSError:
        pass
    luts_save()
    return web.json_response({"luts": luts_view(), "removed": {"id": e["id"], "name": e["name"]}})


def cached_options():
    cache, orig = {}, cli.options

    def options(node, field):
        if (node, field) not in cache:
            cache[(node, field)] = orig(node, field)
        return cache[(node, field)]
    return orig, options


def vedit_pack(engines):
    """The model pack to suggest for a type of edit that no installed engine covers: one without MiniMax H3 if there is one, because it is much smaller."""
    packs = [cli.VEDIT_PACKS[e] for e in engines if e in cli.VEDIT_PACKS]
    return next((p for p in packs if not p.startswith(("h3", "vedit-h3"))), packs[0] if packs else "")


def build_meta():
    orig, cli.options = cached_options()
    try:
        image, video = [], []
        try:
            vias = cli.vias()
        except SystemExit:
            vias = []
        for key, m in cli.IMAGE_MODELS.items():
            info = IMAGE_INFO.get(key, (m["name"], "", "", None, 0, ""))
            try:
                miss = cli.image_files(key)[1]
                miss_edit = cli.image_files(key, edit=True)[1] if m.get("edit", "family" not in m) else []
            except SystemExit:
                miss, miss_edit = ["ComfyUI not reachable"], []
            fam = m.get("family") or "klein"
            edit = fam == "klein" or bool(m.get("edit"))
            modes = []
            if fam in cli.MODERN and not edit:      # models without their own image input: which workarounds for reference images are possible
                try:
                    if vias:
                        modes.append("via")
                    modes.append("init")
                    if cli.first_installed(cli.DESCRIBERS, cli.options("CLIPLoader", "clip_name")):
                        modes.append("describe")
                    if m.get("control") and cli.first_installed(cli.ZIMAGE_CONTROL, cli.options("ModelPatchLoader", "name")):
                        modes.append("control")
                except SystemExit:
                    modes = []
            enh = fam == "klein" or bool(cli.FAMILIES.get(fam, {}).get("enhance") or cli.FAMILIES.get(fam, {}).get("magic"))
            image.append({"key": key, "name": info[0], "tag": info[1], "desc": info[2], "ref_token": info[3], "max_refs": info[4] if edit or modes else 0,
                          "ref_modes": modes, "vias": vias if "via" in modes else [], "mp_default": m.get("mp", 1.0), "min_refs": m.get("min_refs", 0), "default_prompt": m.get("default_prompt", ""),
                          "enhance": enh, "enhance_default": bool(m.get("enhance_default")), "sampler_cfg": fam not in ("flux2", "ideogram4", "ideogram46", "ming", "h3image"),
                          "license": info[5], "family": fam, "steps": m["steps"], "cfg": m["cfg"],
                          "edit_steps": cli.MOSS_EDIT["steps"] if fam == "moss" else m["steps"], "edit_cfg": cli.MOSS_EDIT["cfg"] if fam == "moss" else m["cfg"],
                          "negative": m.get("negative", ""), "multiple": cli.FAMILIES[fam]["multiple"] if fam in cli.FAMILIES else 16,
                          "installed": not miss, "edit_installed": not miss_edit, "missing": list(dict.fromkeys(miss + miss_edit)),
                          "uncensored": "uncensored" in key})
        for key in cli.MODEL_FILES:
            info = VIDEO_INFO[key]
            try:
                miss = [x for x in cli.missing_models(key) if x != cli.H3_LORA]
                turbo = cli.H3_LORA not in cli.missing_models(key) if key == "h3" else False
            except SystemExit:
                miss, turbo = ["ComfyUI not reachable"], False
            video.append({"key": key, "name": info[0], "tag": info[1], "desc": info[2], "license": info[3], "installed": not miss, "missing": miss,
                          "h3": key.startswith("h3"), "ref": key == "h3-ref", "turbo": turbo, "uncensored": "uncensored" in key})
        try:
            patches = cli.options("ModelPatchLoader", "name")
            control = [v for v, f in sorted(cli.H3_CONTROL.items(), reverse=True) if f in patches]
            layout = cli.LAYOUT_LORA in cli.options("LoraLoaderModelOnly", "lora_name")
        except SystemExit:
            control, layout = [], False
        upscale = []
        for key, info in UPSCALE_INFO.items():
            try:
                miss = cli.upscale_missing(key)
            except SystemExit:
                miss = ["ComfyUI not reachable"]
            upscale.append({"key": key, "name": info[0], "tag": info[1], "desc": info[2], "license": info[3], "installed": not miss, "missing": miss})
        # community versions without a content filter only show up for people who installed them
        image, video = ([m for m in rows if m["installed"] or not m["uncensored"]] for rows in (image, video))
        # Regenerating an area: the models that understand an image, and Z-Image, which does not see it (blind) and takes no reference images.
        # context: the ControlNet that shows Z-Image Turbo what surrounds the area is installed, or could be
        blind = lambda m: {"blind": True, "context": "control" in m["ref_modes"], "context_pack": bool(cli.IMAGE_MODELS[m["key"]].get("control")), "max_refs": 0, "ref_modes": [], "vias": []}
        inpaint = [dict(m, installed=m["installed"] and m["edit_installed"], **blind(m) if cli.IMAGE_MODELS[m["key"]].get("blind") else {})
                   for m in image if cli.can_inpaint(m["key"])]
        try:
            select = {k: not cli.select_missing(k) for k in cli.SELECTORS}
        except SystemExit:
            select = {k: False for k in cli.SELECTORS}
        try:
            music, nodes = [], cli.music_exclude_ok()
            for k, m in cli.MUSIC_MODELS.items():
                miss, caps = cli.music_missing(False, k), cli.music_caps(k)
                music.append(dict(MUSIC_INFO[k], key=k, name=m["name"], installed=not miss, missing=miss, cover=caps["cover"] and not cli.music_missing(True, k),
                                  steps=m["steps"], temperature=m["temperature"], guidance=m["guidance"] or 1, exclude=nodes and caps["exclude"], nodes=nodes,
                                  caps=caps, max_seconds=m["max_seconds"]))
        except SystemExit:
            music = [{"key": "yue2", "name": "YuE2 3B", "tag": "", "desc": "", "license": "", "installed": False, "missing": ["ComfyUI not reachable"], "cover": False}]
        try:
            smiss = cli.speech_files(True)[1]
        except SystemExit:
            smiss = ["ComfyUI-Drama3 nodes"]
        speech = {"installed": not smiss, "missing": smiss, "name": "Drama 3", "modes": list(cli.SPEECH_MODES), "max_chars": SPEECH_MAX_CHARS, "max_speakers": cli.SPEECH_MAX_SPEAKERS,
                  "lengths": list(cli.SPEECH_LENGTHS), "license": "Fish Audio Community License, commercial use below USD 500,000 in annual revenue"}
        try:
            eng = cli.vedit_installed()
        except (SystemExit, Exception):
            eng = {}
        vedit = {"engines": [{"key": k, "name": n, "installed": bool(eng.get(k))} for k, n in cli.VEDIT_ENGINES.items()],
                 "ops": [{"key": k, "name": cli.VEDIT_NAMES[k], "engine": cli.vedit_default(k, ready=eng or None), "engines": list(v[1]), "select": v[2], "prompt": v[3],
                          "installed": any(eng.get(e) for e in v[1]), "pack": vedit_pack(v[1])} for k, v in cli.VEDIT_OPS.items()],
                 "select": all(select.get(k) for k in ("sam", "bg")), "only": find.VEDIT_ONLY}
        for m in image + video + upscale + music + inpaint + [speech]:       # which model pack brings what is missing
            m["pack"] = cli.pack_of(", ".join(m["missing"])) if m["missing"] else ""
        try:
            rewrite = bool(cli.first_installed(cli.QWEN35_UNCENSORED + cli.QWEN35, cli.options("CLIPLoader", "clip_name")))
        except SystemExit:
            rewrite = False
        first = lambda kind, rows, key="installed": next((k for k in cli.default_order(kind) if any(m["key"] == k and m["installed"] and m[key] for m in rows)), cli.default_order(kind)[0])
        defaults = {"image": first("image", image), "edit": first("edit", image, "edit_installed"), "inpaint": first("inpaint", inpaint), "video": first("video", video), "music": first("music", music)}
        return {"defaults": defaults, "rewrite": rewrite, "vedit": vedit, "speech": speech, "music": music, "image": image, "video": video, "upscale": upscale, "inpaint": inpaint, "select": select, "aspects": list(cli.ASPECTS), "control_versions": control, "layout": layout, "port": PORT, "lora_tab": LORA_TAB}
    finally:
        cli.options = orig


META_LOCK = asyncio.Lock()          # build_meta swaps cli.options for a version with a memory: two at the same time would leave the wrong one behind


async def installed(fresh=False):
    """What build_meta knows about models and tools, asked from ComfyUI at most once a minute."""
    async with META_LOCK:
        if fresh or not S["meta"] or time.time() - S["meta_t"] > 60:
            S["meta"] = await asyncio.get_running_loop().run_in_executor(None, build_meta)
            # Remember an incomplete response (ComfyUI is still starting) only briefly, otherwise a model counts as missing for a minute.
            partial = any("ComfyUI not reachable" in m["missing"] for m in S["meta"]["image"] + S["meta"]["video"] + S["meta"]["upscale"])
            S["meta_t"] = time.time() - (55 if partial else 0)
    return S["meta"]


async def api_meta(req):
    return web.json_response(await installed(bool(req.query.get("fresh"))))


async def api_events(req):
    resp = web.StreamResponse(headers={"Content-Type": "text/event-stream", "Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
    await resp.prepare(req)
    q = asyncio.Queue()
    S["clients"].add(q)

    def event(name, data):
        return ("event: %s\ndata: %s\n\n" % (name, json.dumps(data, ensure_ascii=False))).encode(errors="replace")      # replace: half an emoji in a prompt from elsewhere
    try:
        view, wait = queue_view()
        first = [("hello", {}), ("jobs", jobs_view()),
                 ("tick", {"comfy_up": S["comfy_up"], "system": S["system"], "active": S["active"], "queue": view, "wait": wait, "current": current()})]
        for item in first:
            await resp.write(event(*item))
        while True:
            try:
                item = await asyncio.wait_for(q.get(), 20)
                if item is None:            # the server is being stopped
                    break
                await resp.write(event(*item))
            except asyncio.TimeoutError:
                await resp.write(b": ping\n\n")
    except (ConnectionResetError, asyncio.CancelledError, RuntimeError):
        pass
    finally:
        S["clients"].discard(q)
    return resp


# ---------------------------------------------------------------- LoRA workshop

LORA_FILES = os.path.join(gtconfig.get("models_dir"), "loras", cli.LORA_FOLDER)
LORA_TRASH = os.path.join(LORA_DIR, "_trash")
LORA_KINDS = ("person", "object", "style")
LORA_SET = {"steps": (1000, 50, 6000, int), "rank": (16, 2, 128, int), "lr": (0.002, 0.00001, 0.01, float), "mp": (1.0, 0.25, 1.5, float), "batch": (1, 1, 4, int)}
LORA_SAMPLE = {"person": "{t}, portrait photo, looking at the camera, standing in a sunlit park, shallow depth of field",
               "object": "{t} on a wooden table in a bright living room, photo, soft daylight",
               "style": "a lighthouse on a cliff above the sea at sunset, {t}"}
LP = {}          # id -> LoRA project
LORA_HEAD = {}   # file name -> (modification time, size, metadata from the file)


def lpath(pid, *more):
    return os.path.join(LORA_DIR, pid, *more)


def lora_save(p):
    p["updated"] = time.time()
    tmp = lpath(p["id"], "project.json.tmp")
    json.dump(p, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, lpath(p["id"], "project.json"))
    S["dirty_loras"] = True


def lora_load():
    for d in sorted(os.listdir(LORA_DIR)):
        try:
            p = json.load(open(lpath(d, "project.json"), encoding="utf-8"))
        except (OSError, ValueError):
            continue
        LP[p["id"]] = p


def lora_settings(raw, base=None):
    out = dict(base or {k: v[0] for k, v in LORA_SET.items()})
    out.setdefault("flip", False)
    for k, (d, lo, hi, cast) in LORA_SET.items():
        if k in (raw or {}):
            try:
                out[k] = min(hi, max(lo, cast(raw[k])))
            except (TypeError, ValueError):
                raise ValueError("Invalid value for %s" % k)
    if "flip" in (raw or {}):
        out["flip"] = bool(raw["flip"])
    return out


def lora_families():
    meta = {m["key"]: m for m in (S["meta"] or {}).get("image", [])}
    return [{"key": k, "name": t["label"], "base": t["base"], "installed": meta.get(t["base"], {}).get("installed", True), "note": t.get("note", ""),
             "secs": t.get("secs", 1.9), "blocked": ""} for k, t in cli.LORA_TRAIN.items()] + \
           [{"key": k, "name": name, "base": k, "installed": True, "note": "", "secs": 0, "blocked": why} for k, (name, why) in cli.LORA_BLOCKED.items()]


def lora_head(path):
    """Reads the metadata that SUPRfox writes into the header of the LoRA file when saving (model family, trigger word, steps)."""
    st = os.stat(path)
    hit = LORA_HEAD.get(path)
    if hit and hit[:2] == (st.st_mtime, st.st_size):
        return hit[2]
    info = {}
    try:
        with open(path, "rb") as f:
            n = int.from_bytes(f.read(8), "little")
            if 0 < n < 64 * 2**20:
                info = json.loads(json.loads(f.read(n)).get("__metadata__", {}).get("suprfox") or "{}")
    except (OSError, ValueError, AttributeError):
        info = {}
    LORA_HEAD[path] = (st.st_mtime, st.st_size, info)
    return info


def lora_files():
    """All finished LoRAs in the folder models/loras/suprfox, including those an agent trained without a project."""
    out = []
    owner = {"%s_%s" % (p["id"], fam): p for p in LP.values() for fam in p["results"]}
    try:
        names = sorted(n for n in os.listdir(LORA_FILES) if n.endswith(".safetensors"))
    except OSError:
        names = []
    for n in names:
        path, base = os.path.join(LORA_FILES, n), n[:-len(".safetensors")]
        info, p = lora_head(path), owner.get(base)
        fam = info.get("family") or (base[len(p["id"]) + 1:] if p else None)
        if fam not in cli.LORA_TRAIN:
            continue
        out.append({"name": base, "label": p["name"] if p else base, "family": fam, "trigger": (p or info).get("trigger", ""), "project": p["id"] if p else None,
                    "steps": info.get("steps"), "rank": info.get("rank"), "trained": os.path.getmtime(path), "mb": round(os.path.getsize(path) / 2**20)})
    return out


def lora_sync(p):
    """Syncs a project with its jobs: whatever is no longer running no longer counts as busy."""
    changed = False
    for im in p["images"]:
        j = S["jobs"].get(im.get("busy") or "")
        if im.get("busy") and (not j or j["status"] not in ACTIVE):
            im.pop("busy")
            changed = True
    # families that are no longer offered (see LORA_BLOCKED in suprfox.py) disappear from the selection and results
    if [m for m in p["models"] if m not in cli.LORA_TRAIN] or [f for f in p["results"] if f not in cli.LORA_TRAIN]:
        p["models"] = [m for m in p["models"] if m in cli.LORA_TRAIN] or list(cli.LORA_TRAIN)[:1]
        p["results"] = {f: r for f, r in p["results"].items() if f in cli.LORA_TRAIN}
        changed = True
    for fam, r in list(p["results"].items()):
        if r.get("status") not in ("queued", "running"):
            continue
        j = S["jobs"].get(r.get("job") or "")
        if j and j["status"] in ACTIVE:
            st = "running" if j["status"] == "running" else "queued"
            if r["status"] != st:
                r["status"], changed = st, True
            continue
        changed = True
        path = os.path.join(LORA_FILES, "%s_%s.safetensors" % (p["id"], fam))
        if j and j["status"] == "done" and os.path.isfile(path) and os.path.getmtime(path) >= (j.get("created") or 0):
            p["results"][fam] = dict({k: v for k, v in r.items() if k != "prev"}, status="done", trained=os.path.getmtime(path), file="%s_%s" % (p["id"], fam))
        else:
            err = "Canceled." if j and j["status"] == "canceled" else (j or {}).get("error") or "The job was lost."
            prev = r.get("prev")
            p["results"][fam] = dict(prev, last_error=err) if prev else {"status": "canceled" if j and j["status"] == "canceled" else "error", "error": err}
    if changed:
        lora_save(p)


def lora_view(p, full=True):
    lora_sync(p)
    v = {k: p[k] for k in ("id", "name", "trigger", "kind", "models", "settings", "created", "updated")}
    v["results"] = {f: {k: x for k, x in r.items() if k != "prev"} | {"had": bool(r.get("prev"))} for f, r in p["results"].items()}
    v["count"] = len(p["images"])
    v["cover"] = "/files/l/%s/images/%s" % (p["id"], p["images"][0]["file"]) if p["images"] else None
    if full:
        v["images"] = [{"id": im["id"], "url": "/files/l/%s/images/%s" % (p["id"], im["file"]), "caption": im.get("caption", ""), "busy": bool(im.get("busy"))} for im in p["images"]]
    return v


def lora_apply(job, payload=None, outputs=None):
    """Records the result of a captioning or training job in the project."""
    info = job["lora"]
    p = LP.get(info.get("project"))
    if not p:
        return
    if info["task"] == "caption":
        ids = info.get("images") or []
        if payload is None and outputs is not None:
            payload = [{"caption": " ".join(cli.texts_from(outputs, "cout%d" % i).split()).strip("\"' ")} for i in range(len(ids))]
        for iid, row in zip(ids, payload or []):
            im = next((x for x in p["images"] if x["id"] == iid), None)
            if im and (row.get("caption") or "").strip():
                im["caption"] = row["caption"].strip()
            if im:
                im.pop("busy", None)
    else:
        fam = info["family"]
        if payload is None and outputs is not None:
            payload = ((outputs.get("save") or {}).get("suprfox_lora") or [None])[0]
        r = p["results"].get(fam) or {}
        if payload and payload.get("file"):
            p["results"][fam] = {"status": "done", "job": job["id"], "file": "%s_%s" % (p["id"], fam), "steps": payload.get("steps"), "loss": payload.get("loss") or [],
                                 "final_loss": payload.get("final_loss"), "mb": round((payload.get("bytes") or 0) / 2**20), "trained": time.time(),
                                 "seconds": round(time.time() - (job.get("started") or job["created"])), "images": r.get("images"), "settings": r.get("settings"),
                                 "trigger": r.get("trigger")}
            log("studio", "LoRA ready: %s for %s" % (p["name"], cli.LORA_TRAIN[fam]["label"]))
            lora_sample(p, fam)
    lora_save(p)


def lora_sample(p, fam):
    """Queue a test image with the new LoRA after training, so you can see right away whether it works."""
    name, model = "%s_%s" % (p["id"], fam), cli.LORA_TRAIN[fam].get("sample", fam)
    prompt = LORA_SAMPLE[p["kind"]].format(t=p["trigger"])
    job = new_job(kind="image", cmd="image", model=model, prompt=prompt, args={"aspect": "1:1", "lora": name},
                  params={"mode": "image", "prompt": prompt, "model": model, "aspect": "1:1", "loras": [{"name": name, "strength": 1}]},
                  sample={"project": p["id"], "family": fam})
    p["results"][fam]["sample_job"] = job["id"]
    extra = ["--no-enhance"] if cli.IMAGE_MODELS.get(model, {}).get("enhance_default") else []     # prompt enhancement would rewrite the trigger word
    asyncio.ensure_future(run_job(job, ["image", prompt, "--model", model, "--aspect", "1:1", "--lora", name + ":1.00"] + extra))


def lora_sample_done(job):
    p = LP.get(job["sample"]["project"])
    r = p["results"].get(job["sample"]["family"]) if p else None
    if r and r.get("sample_job") == job["id"] and job["files"]:
        r["sample"] = job["files"][0]["url"]
        lora_save(p)


def lora_project(req):
    p = LP.get(req.match_info["id"])
    if not p:
        raise web.HTTPNotFound(text=json.dumps({"error": "Unknown LoRA project"}), content_type="application/json")
    return p


async def api_loras(req):
    projects = sorted((lora_view(p, False) for p in LP.values()), key=lambda v: -v["updated"])
    return web.json_response({"projects": projects, "loras": lora_files(), "families": lora_families(), "rev": S["lora_rev"]})


async def api_lora_create(req):
    d = await body(req)
    name = str(d.get("name") or "").strip()[:60] or "New LoRA"
    slug = re.sub(r"[^a-z0-9]+", "_", name.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")).strip("_")[:24] or "lora"
    pid, n = slug, 2
    while pid in LP or os.path.exists(lpath(pid)):
        pid, n = "%s_%d" % (slug, n), n + 1
    os.makedirs(lpath(pid, "images"))
    fams = [f["key"] for f in lora_families() if f["installed"] and not f["blocked"]]
    p = LP[pid] = {"id": pid, "name": name, "trigger": str(d.get("trigger") or "").strip()[:40], "kind": d.get("kind") if d.get("kind") in LORA_KINDS else "person",
                   "models": [m for m in (d.get("models") or []) if m in fams] or fams[:1], "settings": lora_settings(d.get("settings")), "images": [], "results": {},
                   "created": time.time(), "updated": time.time()}
    lora_save(p)
    log("studio", "LoRA project created: %s" % name)
    return web.json_response(lora_view(p))


async def api_lora_get(req):
    return web.json_response(lora_view(lora_project(req)))


async def api_lora_update(req):
    p, d = lora_project(req), await body(req)
    try:
        if "settings" in d:
            p["settings"] = lora_settings(d["settings"], p["settings"])
    except ValueError as e:
        return web.json_response({"error": str(e)}, status=400)
    if "name" in d and str(d["name"]).strip():
        p["name"] = str(d["name"]).strip()[:60]
    if "trigger" in d:
        new = str(d["trigger"]).strip()[:40]
        old = p["trigger"] or {"person": "the person", "object": "the object", "style": "this style"}[p["kind"]]
        if new and new != old:       # carry the new word over into all captions
            for im in p["images"]:
                if im.get("caption"):
                    im["caption"] = re.sub(re.escape(old), lambda m: new, im["caption"], flags=re.I)
        p["trigger"] = new
    if d.get("kind") in LORA_KINDS:
        p["kind"] = d["kind"]
    if isinstance(d.get("models"), list):
        p["models"] = [m for m in d["models"] if m in cli.LORA_TRAIN]
    for iid, text in (d.get("captions") or {}).items():
        im = next((x for x in p["images"] if x["id"] == iid), None)
        if im:
            im["caption"] = str(text).strip()[:1500]
    lora_save(p)
    return web.json_response(lora_view(p))


async def api_lora_delete(req):
    """Moves the project along with its LoRA files into the trash folder (nothing is permanently deleted)."""
    p = lora_project(req)
    if any(r.get("status") in ("queued", "running") for r in lora_view(p, False)["results"].values()):
        return web.json_response({"error": "This LoRA is being trained right now. Cancel the job first."}, status=409)
    dest = os.path.join(LORA_TRASH, "%s_%s" % (p["id"], time.strftime("%Y%m%d_%H%M%S")))
    os.makedirs(LORA_TRASH, exist_ok=True)
    os.replace(lpath(p["id"]), dest)
    for fam in p["results"]:
        for ext in (".safetensors", ".safetensors.bak"):
            src = os.path.join(LORA_FILES, "%s_%s%s" % (p["id"], fam, ext))
            if os.path.isfile(src):
                os.replace(src, os.path.join(dest, os.path.basename(src)))
    LP.pop(p["id"], None)
    S["dirty_loras"] = True
    log("studio", "LoRA project moved to trash: %s" % p["name"])
    return web.json_response({"ok": True})


async def api_lora_image_add(req):
    p = lora_project(req)
    reader = await req.multipart()
    part = await reader.next()
    while part is not None and part.name != "file":
        part = await reader.next()
    if part is None:
        return web.json_response({"error": "No file"}, status=400)
    ext = os.path.splitext(part.filename or "")[1].lower()
    if ext not in IMG_EXT:
        return web.json_response({"error": "Only PNG, JPG and WebP work as training images."}, status=400)
    iid = uuid.uuid4().hex[:8]
    with open(lpath(p["id"], "images", iid + ext), "wb") as f:
        while True:
            chunk = await part.read_chunk(1 << 20)
            if not chunk:
                break
            f.write(chunk)
    p["images"].append({"id": iid, "file": iid + ext, "caption": ""})
    lora_save(p)
    return web.json_response({"id": iid})


async def api_lora_image_delete(req):
    p = lora_project(req)
    im = next((x for x in p["images"] if x["id"] == req.match_info["img"]), None)
    if im:
        os.makedirs(lpath(p["id"], "removed"), exist_ok=True)
        try:
            os.replace(lpath(p["id"], "images", im["file"]), lpath(p["id"], "removed", im["file"]))
        except OSError:
            pass
        p["images"].remove(im)
        lora_save(p)
    return web.json_response(lora_view(p))


def lora_job(p, cmd, model, text, args, argv, info):
    job = new_job(kind="lora", cmd=cmd, model=model, prompt=text, args=args, lora=dict(info, project=p["id"]))
    log("studio", "New job %s: %s" % (job["id"][:4], text))
    asyncio.ensure_future(run_job(job, argv))
    return job


async def api_lora_caption(req):
    p, d = lora_project(req), await body(req)
    if not S["comfy_up"]:
        return web.json_response({"error": "ComfyUI is not reachable right now."}, status=503)
    lora_sync(p)
    want = d.get("images")
    todo = [im for im in p["images"] if not im.get("busy") and (im["id"] in want if isinstance(want, list) else not d.get("only_empty") or not im.get("caption"))]
    if not todo:
        return web.json_response(lora_view(p))
    argv = ["caption"] + [lpath(p["id"], "images", im["file"]) for im in todo] + ["--kind", p["kind"]] + (["--trigger", p["trigger"]] if p["trigger"] else [])
    job = lora_job(p, "caption", "caption", "Caption %d %s for “%s”" % (len(todo), "image" if len(todo) == 1 else "images", p["name"]),
                   {"images": len(todo)}, argv, {"task": "caption", "images": [im["id"] for im in todo]})
    for im in todo:
        im["busy"] = job["id"]
    lora_save(p)
    return web.json_response(lora_view(p))


async def api_lora_train(req):
    p = lora_project(req)
    try:
        d = await body(req)
    except Exception:
        d = {}
    resume = d.get("resume") if isinstance(d, dict) else None      # family whose finished LoRA is trained further instead of starting over
    if not S["comfy_up"]:
        return web.json_response({"error": "ComfyUI is not reachable right now."}, status=503)
    view = lora_view(p, False)
    fams = {f["key"]: f for f in lora_families() if not f["blocked"]}
    models = [m for m in p["models"] if m in fams]
    if resume:
        if resume not in fams or view["results"].get(resume, {}).get("status") != "done":
            return web.json_response({"error": "Continuing training needs a finished LoRA."}, status=400)
        models = [resume]
    if not models:
        return web.json_response({"error": "Select at least one model."}, status=400)
    if not p["trigger"]:
        return web.json_response({"error": "The trigger word is missing."}, status=400)
    if len(p["images"]) < 3:
        return web.json_response({"error": "At least 3 training images are required, 10 to 30 work well."}, status=400)
    if any(im.get("busy") for im in p["images"]):
        return web.json_response({"error": "The images are still being captioned."}, status=409)
    busy = [fams[m]["name"] for m in models if view["results"].get(m, {}).get("status") in ("queued", "running")]
    if busy:
        return web.json_response({"error": "Already running: " + ", ".join(busy)}, status=409)
    miss = [fams[m]["name"] for m in models if not fams[m]["installed"]]
    if miss:
        return web.json_response({"error": "Not installed: " + ", ".join(miss)}, status=400)
    st = p["settings"]
    for fam in models:
        data = lpath(p["id"], "train_%s.json" % fam)
        json.dump([{"file": lpath(p["id"], "images", im["file"]), "caption": im.get("caption", "")} for im in p["images"]], open(data, "w", encoding="utf-8"), ensure_ascii=False)
        argv = ["lora-train", data, "--name", "%s_%s" % (p["id"], fam), "--model", fam, "--trigger", p["trigger"], "--steps", str(st["steps"]), "--rank", str(st["rank"]),
                "--lr", repr(st["lr"]), "--mp", str(st["mp"]), "--batch", str(st["batch"])] + (["--flip"] if st.get("flip") else []) + (["--resume"] if resume else [])
        job = lora_job(p, "lora-train", fams[fam]["base"], "LoRA “%s” (%d images, trigger word %s)" % (p["name"], len(p["images"]), p["trigger"]),
                       {"steps": st["steps"], "rank": st["rank"], "mp": st["mp"], "batch": st["batch"], "images": len(p["images"])}, argv, {"task": "train", "family": fam})
        old = p["results"].get(fam) or {}
        p["results"][fam] = {"status": "queued", "job": job["id"], "images": len(p["images"]), "settings": dict(st), "trigger": p["trigger"],
                             "prev": old if old.get("status") == "done" else old.get("prev")}
    lora_save(p)
    return web.json_response(lora_view(p))


async def api_ping(req):
    """Cheap sign of life for manage.py and for scripts: which program answers here, and whether ComfyUI does."""
    return web.json_response({"app": "suprfox", "comfyui": bool(S["comfy_up"]), "queue": len(S["queue"])})


async def api_free(req):
    try:
        await cpost("/free", {"unload_models": True, "free_memory": True})
    except Exception as e:
        return web.json_response({"error": str(e)}, status=503)
    S["active"] = None
    log("studio", "VRAM freed, no model loaded anymore.")
    touch()
    return web.json_response({"ok": True})


def comfy_manage(action):
    """Starts or restarts ComfyUI through manage.py, which knows how it is installed and started on this system."""
    kw = {"creationflags": 0x08000000} if os.name == "nt" else {"start_new_session": True}
    subprocess.Popen([gtconfig.get("python"), MANAGE, action, "comfyui"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)


async def api_comfy_start(req):
    if S["comfy_up"]:
        return web.json_response({"ok": True, "note": "already running"})
    if not COMFY_LOCAL:
        return web.json_response({"error": "ComfyUI at %s is not managed by this server. Please start it there." % COMFY}, status=409)
    comfy_manage("start")
    log("studio", "Starting ComfyUI, this takes about half a minute.")
    return web.json_response({"ok": True})


async def comfy_restart_after_oom():
    """After running out of memory during training, ComfyUI does not release the VRAM anymore (/free does not help either): only a restart
    frees the GPU again. Happens only if nothing else is in the queue."""
    await asyncio.sleep(4)
    if not COMFY_LOCAL or S["queue"] or any(j["status"] in ACTIVE for j in S["jobs"].values()):
        log("studio", "VRAM is still occupied after the failed training. Please restart ComfyUI as soon as the queue is empty.")
        return
    log("studio", "Restarting ComfyUI because VRAM stays occupied after running out of memory during training.")
    comfy_manage("restart")


async def api_jobs(req):
    return web.json_response(jobs_view(int(req.query.get("limit", 200))))


async def api_history(req):
    p = req.query
    if p.get("type", "all") not in ("", "all") + find.TYPES:
        return web.json_response({"error": "Unknown type: %s. Possible are %s." % (p["type"][:40], ", ".join(find.TYPES))}, status=400)
    try:
        after, before, limit = float(p.get("after") or 0), float(p.get("before") or 1e12), min(200, max(1, int(p.get("limit") or 60)))
    except ValueError:
        return web.json_response({"error": "after, before and limit must be numbers."}, status=400)
    return web.json_response(history_view(p.get("q", ""), {k: p.get(k) for k in find.FILTERS}, kind=p.get("kind"), after=after, before=before, limit=limit))


async def api_log(req):
    """The newest lines of the log that match, also from before the last start of the server. before: the number of the line to go on from."""
    p = req.query
    try:
        before, limit = int(p["before"]) if p.get("before") else None, min(50000, max(1, int(p.get("limit") or 200)))
    except ValueError:
        return web.json_response({"error": "before and limit must be numbers."}, status=400)
    return web.json_response(await asyncio.to_thread(LOG.search, p.get("q", ""), [x for x in p.get("src", "").split(",") if x], before, limit))


# ---------------------------------------------------------------- Studio: projects, editing, generating, export

gst.default_model = pick_model
PROJ_DIR = os.path.join(DATA, "projects")
STRIP_DIR = os.path.join(DATA, "strips")
PITCH_DIR = os.path.join(DATA, "pitch")       # transposed versions for the preview, can be regenerated at any time
PITCH_MAX = 4 * 2**30
PITCH_LOCK = {}
LOOK_DIR = os.path.join(DATA, "look")         # LUTs and edge images of the looks, can be regenerated at any time
WORK_DIR = os.path.join(DATA, "export")
PROJ = {}
NO_PROJ = set()  # projects that jobs still point to, but that were deleted
HARD = {}       # project -> revision of the last change to the content
SOFT = {}       # project -> [(revision, clip, slot, values)]: job states that the server filled in itself
CHAIN = {}      # (project, clip) -> job of the scene that is waiting for its reference images
for d in (PROJ_DIR, STRIP_DIR, WORK_DIR, PITCH_DIR, LOOK_DIR):
    os.makedirs(d, exist_ok=True)


def ff(name):
    return shutil.which(name) or name


def with_info(e):
    try:
        e.update(gst.probe(resolve(e["token"]), ff("ffprobe")))
    except ValueError:
        pass
    return e


async def measure_loop():
    """Size and length of results that came from outside. The jobs of the web UI measure their files when they finish. After the start this catches up on
    everything older, the newest first. A file that is gone is tried once."""
    tried = set()
    while True:
        todo = [f for i in reversed(S["order"]) for j in [S["jobs"][i]] if j["status"] == "done" and not j.get("hidden") for f in j["files"] if "audio" not in f and f["token"] not in tried]
        for n, f in enumerate(todo, 1):
            tried.add(f["token"])
            f.update(await asyncio.to_thread(with_info, dict(f)))
            if n == len(todo) or n % 500 == 0:
                touch(True)
        await asyncio.sleep(2)


def entry_of(tok):
    kind, _, rest = str(tok).partition(":")
    resolve(tok)
    return with_info(file_entry(kind, rest))


def proj_load(pid):
    if not re.fullmatch(r"[0-9a-f]{6,16}", str(pid)):
        raise web.HTTPNotFound()
    if pid not in PROJ:
        try:
            PROJ[pid] = json.load(open(os.path.join(PROJ_DIR, pid + ".json"), encoding="utf-8"))
            HARD[pid] = int(PROJ[pid].get("rev") or 0)
        except (OSError, ValueError):
            raise web.HTTPNotFound()
    return PROJ[pid]


def proj_save(doc, client=None, soft=None):
    """soft: the server only filled in job states (list of (clip, slot, values), may be empty). An editor with
    unsaved changes may still save after that; everything else counts as a content change from elsewhere."""
    doc["rev"] = int(doc.get("rev") or 0) + 1
    doc["updated"] = time.time()
    PROJ[doc["id"]] = doc
    if soft is None:
        HARD[doc["id"]] = doc["rev"]
        SOFT.pop(doc["id"], None)
    else:
        SOFT.setdefault(doc["id"], []).extend((doc["rev"], cid, slot, vals) for cid, slot, vals in soft)
    path = os.path.join(PROJ_DIR, doc["id"] + ".json")
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False)
    os.replace(path + ".tmp", path)
    for q in list(S["clients"]):
        q.put_nowait(("studio", {"id": doc["id"], "rev": doc["rev"], "client": client, "soft": soft is not None,
                                 "patch": [{"clip": cid, "slot": slot, "set": vals} for cid, slot, vals in soft or []]}))
    return doc


def studio_owner(doc, oid, slot):
    """Clip or cast entry (slot cast) with this id, otherwise None."""
    return next((x for x in (doc.get("cast") or [] if slot == "cast" else doc["clips"]) if x.get("id") == oid), None)


def studio_target(obj, slot):
    """The job state: on the clip itself (main), on one of its images (first, last) or on a cast entry (cast)."""
    if slot in ("main", "cast"):
        return obj.get("gen")
    if slot == "stems":       # Splitting stems: its own state, which clips without a generation job can have too
        return obj.get("stems")
    return (obj.get("refs") or {}).get(slot)


def gen_patch(doc, patches):
    for cid, slot, vals in patches:
        c = studio_owner(doc, cid, slot)
        t = c and studio_target(c, slot)
        if c and t is None and slot == "stems":
            t = c["stems"] = {}
        if t is not None:
            t.update(vals)


def proj_settle(doc):
    """Apply finished jobs to the clips (even when no browser is open)."""
    if gst.settle(doc, lambda jid: S["jobs"].get(jid)):
        proj_save(doc, soft=[])
    return doc


def proj_summary(doc):
    pic = next((c["src"] for c in sorted(doc["clips"], key=lambda c: c["start"]) if c.get("src") and c["src"].get("type") in ("image", "video")), None)
    return {"id": doc["id"], "name": doc["name"], "created": doc.get("created"), "updated": doc.get("updated"), "width": doc["width"], "height": doc["height"],
            "fps": doc["fps"], "duration": round(gst.total(doc), 2), "clips": len(doc["clips"]), "scenes": sum(1 for c in doc["clips"] if c["type"] == "scene"), "thumb": pic}


async def api_studio_list(req):
    docs = []
    for fn in os.listdir(PROJ_DIR):
        if fn.endswith(".json"):
            try:
                docs.append(proj_load(fn[:-5]))
            except web.HTTPNotFound:
                pass
    return web.json_response({"projects": [proj_summary(d) for d in sorted(docs, key=lambda d: -(d.get("updated") or 0))], "formats": gst.FORMATS})


async def api_studio_create(req):
    p = await body(req)
    doc = gst.new_project(p.get("name") or "New project", p.get("format") or "16:9", int(p.get("fps") or 30))
    if p.get("copy"):
        src = proj_load(p["copy"])
        doc = dict(copy.deepcopy(src), id=doc["id"], name=(p.get("name") or src["name"] + " copy")[:80], created=doc["created"], rev=0)
    proj_save(doc)
    log("studio", "Studio: project “%s” created" % doc["name"])
    return web.json_response(doc)


async def api_studio_get(req):
    return web.json_response(proj_settle(proj_load(req.match_info["id"])))


async def api_studio_put(req):
    """The editor saves the whole project. If someone else saved in the meantime (API, second window), their version wins."""
    cur = proj_load(req.match_info["id"])
    p = await body(req)
    doc = p.get("doc")
    if not isinstance(doc, dict) or doc.get("id") != cur["id"] or not isinstance(doc.get("clips"), list) or not isinstance(doc.get("tracks"), list):
        return web.json_response({"error": "Not a valid project."}, status=400)
    base, patches = int(p.get("rev") or 0), []
    if base != int(cur.get("rev") or 0):
        if base < HARD.get(cur["id"], 0) or base > cur["rev"]:
            return web.json_response({"error": "The project has been changed elsewhere in the meantime.", "doc": cur}, status=409)
        patches = [(cid, slot, vals) for rev, cid, slot, vals in SOFT.get(cur["id"], []) if rev > base]      # only job states are newer
        gen_patch(doc, patches)
    doc["created"], doc["rev"] = cur.get("created"), cur["rev"]
    proj_save(gst.tidy(doc), client=p.get("client"))
    return web.json_response({"rev": doc["rev"], "patch": [{"clip": cid, "slot": slot, "set": vals} for cid, slot, vals in patches]})


async def api_studio_delete(req):
    doc = proj_load(req.match_info["id"])
    trash = os.path.join(PROJ_DIR, "deleted")
    os.makedirs(trash, exist_ok=True)       # projects go into the subfolder, the media stay in the history
    os.replace(os.path.join(PROJ_DIR, doc["id"] + ".json"), os.path.join(trash, "%s_%d.json" % (doc["id"], time.time())))
    PROJ.pop(doc["id"], None)
    for q in list(S["clients"]):
        q.put_nowait(("studio", {"id": doc["id"], "deleted": True}))
    return web.json_response({"ok": True})


def studio_submit(doc, c, slot, payload=None):
    """Starts the job for a clip (slot main) or one of its reference images (first, last).
    payload: the finished job from the editor's form; if it is missing, it is built from the form values."""
    gen = c["gen"]
    target = studio_target(c, slot)
    mode = gen["mode"] if slot == "main" else "image"
    gst.cast_sync(doc)
    p = dict(payload, mode=mode) if isinstance(payload, dict) else gst.form_to_payload(mode, target.get("params"), doc)
    if p.pop("_castok", None):       # job from the editor: cast images that were only finished afterwards are added
        have = list(p.get("refs") or [])
        have += [r["token"] for r in (target.get("params") or {}).get("refs") or [] if r.get("cast") and r["token"] not in have]
        if have:
            p["refs"] = have
    if slot == "main" and mode == "video":       # start and end image may have only just been finished
        for k in ("first", "last"):
            f = (gen.get("params") or {}).get(k)
            if f:
                p[k] = f[0]["token"]
        gst.flf_size(p, doc)
    p["studio"] = {"project": doc["id"], "clip": c["id"], "slot": slot}
    job = submit_job(p)
    target.update(job=job["id"], status="running", error=None)
    return job


def studio_claim(job):
    """A job from the editor records itself on its clip right away. The editor does that too, but its save can get lost
    if the project is changed elsewhere at the same moment; then the job would run and the clip would know nothing about it."""
    s = job.get("studio") or {}
    slot = s.get("slot")
    if slot not in ("main", "first", "last", "cast", "stems"):
        return
    try:
        doc = proj_load(s.get("project"))
    except web.HTTPNotFound:
        return
    obj = studio_owner(doc, s.get("clip"), slot)
    if not obj or (slot not in ("cast", "stems") and not obj.get("gen")):
        return
    t = studio_target(obj, slot)
    if t is None:
        t = {"params": {}, "status": "", "job": None}
        if slot == "cast":
            obj["gen"] = t
        elif slot == "stems":
            t = obj["stems"] = {}
        else:
            obj.setdefault("refs", {})[slot] = t
    vals = {"job": job["id"], "status": "running", "error": None}
    t.update(vals)
    proj_save(doc, soft=[(obj["id"], slot, vals)])


def studio_waits(doc, obj, slot):
    """What a job has to wait for: cast images and its own start and end images that are still being created. List of (id, slot)."""
    t, wait, busy = studio_target(obj, slot), [], ("running", "waiting")
    if slot != "cast":
        for i in (t.get("params") or {}).get("_cast") or []:
            m = studio_owner(doc, i, "cast")
            if m and (m.get("gen") or {}).get("status") in busy:
                wait.append((i, "cast"))
    if slot == "main":
        wait += [(obj["id"], k) for k, r in (obj.get("refs") or {}).items() if isinstance(r, dict) and r.get("status") in busy]
    return wait


async def studio_chain(pid, oid, slot, wait):
    """A job only starts when the images it needs are done: scene images after the cast, the scene after its images."""
    key = (pid, oid, slot)
    try:
        while True:
            await asyncio.sleep(1.5)
            doc = proj_settle(proj_load(pid))
            state = [(studio_target(studio_owner(doc, i, s) or {}, s) or {}).get("status") for i, s in wait]
            if not any(s in ("running", "waiting") for s in state):
                break
        obj = studio_owner(doc, oid, slot)
        t = obj and studio_target(obj, slot)
        if t and t.get("status") == "waiting":
            if any(s != "done" for s in state):
                t.update(status="error", error="An image needed here was not finished. That is why nothing was started.")
            else:
                studio_submit(doc, obj, slot, CHAIN.get(key))
            proj_save(doc, soft=[(oid, slot, {k: t.get(k) for k in ("job", "status", "error")})])
    except (ValueError, RuntimeError, web.HTTPNotFound) as e:
        log("studio", "Studio: job not started: %s" % e)
        try:
            doc = proj_load(pid)
            t = studio_target(studio_owner(doc, oid, slot) or {}, slot)
            if t and t.get("status") == "waiting":
                t.update(status="error", error=str(e)[:400])
                proj_save(doc, soft=[(oid, slot, {k: t.get(k) for k in ("job", "status", "error")})])
        except web.HTTPNotFound:
            pass
    CHAIN.pop(key, None)


async def api_studio_ops(req):
    """Editing operations from outside (agent, script): {ops: [{op: add_clip, ...}, ...]}. Either all edits are saved or none. Response: results per operation,
    started and failed generation jobs, and the project."""
    doc = proj_settle(proj_load(req.match_info["id"]))
    p = await body(req)
    work = copy.deepcopy(doc)
    if S["comfy_up"]:
        await installed()           # scenes and images without a model get one that is there
    try:
        out, todo = gst.apply_ops(work, p.get("ops") or [], entry_of)
        plan = [(o, c, slot) for o in todo for c, slot in gst.generation_plan(work, o)]
    except (ValueError, TypeError, KeyError) as e:
        return web.json_response({"error": str(e)}, status=400)
    started, failed = [], []
    for o, c, slot in plan:
        payload = o.get("params") if o["op"] == "generate" else ((o.get("payloads") or {}).get(c["id"]) or {}).get(slot)
        wait = studio_waits(work, c, slot)
        if wait:
            studio_target(c, slot).update(status="waiting", error=None)
            CHAIN[(work["id"], c["id"], slot)] = payload
            asyncio.ensure_future(studio_chain(work["id"], c["id"], slot, wait))
            started.append({"clip": c["id"], "slot": slot, "waiting": True})
            continue
        try:
            job = studio_submit(work, c, slot, payload)
        except (ValueError, TypeError, KeyError, RuntimeError) as e:     # one clip that cannot be generated does not stop the others
            studio_target(c, slot).update(status="error", error=str(e)[:400], job=None)
            failed.append({"clip": c["id"], "slot": slot, "name": c.get("title") or c.get("name") or "", "error": str(e), "code": 503 if isinstance(e, RuntimeError) else 400})
            continue
        started.append({"clip": c["id"], "slot": slot, "job": job["id"]})
    if failed and not started:
        return web.json_response({"error": failed[0]["error"]}, status=failed[0]["code"])
    work["rev"] = doc["rev"]
    proj_save(work, client=p.get("client"))
    return web.json_response({"results": out, "started": started, "failed": failed, "doc": work})


async def api_studio_stems(req):
    """Split the audio of a clip into speech, music and sound effects: {clip: id}. When done, the three tracks sit as separate audio clips
    at the same position, and the clip itself is muted (gst.settle)."""
    doc = proj_settle(proj_load(req.match_info["id"]))
    p = await body(req)
    c = studio_owner(doc, p.get("clip"), "stems")
    src = (c or {}).get("src") or {}
    if not c or src.get("type") not in ("audio", "video") or src.get("audio") is False:
        return web.json_response({"error": "This clip has no audio that can be split."}, status=400)
    if (c.get("stems") or {}).get("status") == "running":
        return web.json_response({"error": "The stems of this clip are already being split."}, status=409)
    try:
        job = submit_job({"mode": "stems", "file": src["token"], "title": re.sub(r"\s+", " ", gst.clip_name(c))[:60],
                          "studio": {"project": doc["id"], "clip": c["id"], "slot": "stems"}})
        studio_claim(job)
    except (ValueError, TypeError, KeyError) as e:
        return web.json_response({"error": str(e)}, status=400)
    except RuntimeError as e:
        return web.json_response({"error": str(e)}, status=503)
    return web.json_response({"job": job["id"], "rev": doc["rev"]})


def pitch_prune():
    """The cache stays below PITCH_MAX: the versions unused for the longest time go first."""
    try:
        files = sorted((os.path.join(PITCH_DIR, f) for f in os.listdir(PITCH_DIR)), key=lambda f: os.path.getatime(f), reverse=True)
        used = 0
        for f in files:
            used += os.path.getsize(f)
            if used > PITCH_MAX:
                os.remove(f)
    except OSError:
        pass


async def api_studio_pitch(req):
    """Transposed version of an audio or video file for the preview: ?token=...&semi=-12..12. The picture of a video is only copied.
    The export applies the same filter itself (gst.pitch_filters), so preview and film sound the same."""
    try:
        src, semi = resolve(req.query.get("token", "")), int(req.query.get("semi", ""))
    except ValueError:
        raise web.HTTPNotFound()
    ext = os.path.splitext(src)[1].lower()
    if not 1 <= abs(semi) <= 12 or ext not in VID_EXT + AUD_EXT:
        raise web.HTTPBadRequest()
    st = os.stat(src)
    key = uuid.uuid5(uuid.NAMESPACE_URL, "%s|%d|%d|%d" % (src, st.st_mtime_ns, st.st_size, semi)).hex
    out = os.path.join(PITCH_DIR, key + (ext if ext in VID_EXT else ".flac"))
    async with PITCH_LOCK.setdefault(key, asyncio.Lock()):
        if not os.path.isfile(out):
            tmp = os.path.join(PITCH_DIR, key + ".part" + os.path.splitext(out)[1])
            codec = ["-map", "0:v:0", "-map", "0:a:0", "-c:v", "copy"] + (["-c:a", "libopus", "-b:a", "256k"] if ext == ".webm" else gst.AAC) if ext in VID_EXT else ["-map", "0:a:0", "-vn", "-c:a", "flac"]
            cmd = [ff("ffmpeg"), "-v", "error", "-y", "-i", src] + codec + ["-af", ",".join(["aresample=48000"] + gst.pitch_filters({"pitch": semi})), tmp]
            r = await asyncio.to_thread(subprocess.run, cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if r.returncode != 0 or not os.path.isfile(tmp):
                log("studio", "Studio: transposing failed: %s" % (r.stderr or "").strip()[-300:])
                raise web.HTTPInternalServerError()
            os.replace(tmp, out)
            await asyncio.to_thread(pitch_prune)
    PITCH_LOCK.pop(key, None)
    os.utime(out)
    return web.FileResponse(out)


def look_query(req):
    """The look from the URL (?look=JSON), validated and with all values, or None if it changes nothing."""
    raw = req.query.get("look", "")
    if not raw:
        return None
    try:
        L = gst.look_norm(json.loads(raw))
    except (ValueError, TypeError):
        raise web.HTTPBadRequest()
    if not L or L.get("off"):
        return None
    L = dict(gst.LOOK, **L)
    return None if gst.look_neutral(L) else L


async def cached_render(key, ext, build):
    """Get a version rendered for the preview from the cache, or render it once (build(tmp) returns the ffmpeg call)."""
    out = os.path.join(PITCH_DIR, key + ext)
    async with PITCH_LOCK.setdefault(key, asyncio.Lock()):
        if not os.path.isfile(out):
            tmp = os.path.join(PITCH_DIR, key + ".part" + ext)
            r = await asyncio.to_thread(subprocess.run, build(tmp), capture_output=True, text=True, encoding="utf-8", errors="replace",
                                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if r.returncode != 0 or not os.path.isfile(tmp):
                log("studio", "Studio: preview version failed: %s" % (r.stderr or "").strip()[-300:])
                raise web.HTTPInternalServerError()
            os.replace(tmp, out)
            await asyncio.to_thread(pitch_prune)
    PITCH_LOCK.pop(key, None)
    os.utime(out)
    return out


async def api_studio_media(req):
    """A file as the clip shows it in the preview: with look (?look=JSON) and, for audio or video, transposed (?semi=-12..12).
    ?max limits the long edge. The export applies the same filters itself (gst.look_filters, gst.pitch_filters)."""
    try:
        src, semi = resolve(req.query.get("token", "")), int(req.query.get("semi") or 0)
        side = max(0, min(4096, int(req.query.get("max") or 0)))
    except ValueError:
        raise web.HTTPNotFound()
    L, ext = look_query(req), os.path.splitext(src)[1].lower()
    if not -12 <= semi <= 12 or ext not in VID_EXT + AUD_EXT + IMG_EXT:
        raise web.HTTPBadRequest()
    if ext in AUD_EXT or ext in IMG_EXT:
        semi = semi if ext in AUD_EXT else 0
    if ext in AUD_EXT:
        L = None
    if not L and not semi:
        return web.FileResponse(src)
    if not L:
        return await api_studio_pitch(req)
    st, info = os.stat(src), await asyncio.to_thread(gst.probe, src, ff("ffprobe"))
    key = uuid.uuid5(uuid.NAMESPACE_URL, "%s|%d|%d|%d|%s|%d" % (src, st.st_mtime_ns, st.st_size, semi, gst.look_key(L), side)).hex
    video = ext in VID_EXT and info.get("dur")

    def build(tmp):
        argv = gst.look_argv(ff("ffmpeg"), src, tmp, L, LOOK_DIR, info, side)
        if video and semi and info.get("audio"):
            i = argv.index("-c:a")
            argv[i:i + 2] = ["-af", ",".join(["aresample=48000"] + gst.pitch_filters({"pitch": semi}))] + (["-c:a", "libopus", "-b:a", "256k"] if ext == ".webm" else gst.AAC)
        return argv
    return web.FileResponse(await cached_render(key, (ext if ext in (".mp4", ".webm", ".mov", ".mkv") else ".mp4") if video else ".png", build))


async def api_studio_lookframe(req):
    """A still frame with look for adjusting: ?token=...&t=seconds&look=JSON&max=edge. Without look, the image as it is (for the eyedropper)."""
    try:
        src, t = resolve(req.query.get("token", "")), max(0.0, float(req.query.get("t") or 0))
        side = max(64, min(1920, int(req.query.get("max") or 640)))
    except ValueError:
        raise web.HTTPNotFound()
    L, st, info = look_query(req), os.stat(src), await asyncio.to_thread(gst.probe, src, ff("ffprobe"))
    if os.path.splitext(src)[1].lower() not in VID_EXT + IMG_EXT:
        raise web.HTTPBadRequest()
    at = min(t, max(0.0, float(info.get("dur") or 0) - 0.05)) if info.get("dur") else None
    key = uuid.uuid5(uuid.NAMESPACE_URL, "still|%s|%d|%d|%s|%s|%d" % (src, st.st_mtime_ns, st.st_size, "%.2f" % (at or 0), gst.look_key(L) if L else "", side)).hex
    out = await cached_render(key, ".jpg", lambda tmp: gst.look_argv(ff("ffmpeg"), src, tmp, L, LOOK_DIR, info, side, at if at is not None else None))
    return web.FileResponse(out, headers={"Cache-Control": "private, max-age=600"})


async def api_studio_looks(req):
    return web.json_response({"defaults": gst.LOOK, "ranges": gst.LOOK_RANGE, "luts": luts_view(),
                              "presets": [{"id": i, "name": n, "help": h, "look": dict(gst.LOOK, **v)} for i, n, h, v in gst.LOOK_PRESETS]})


async def api_probe(req):
    try:
        return web.json_response(await asyncio.to_thread(entry_of, req.query.get("token", "")))
    except ValueError as e:
        return web.json_response({"error": str(e)}, status=404)


async def api_studio_frame(req):
    """Grab a still frame from a video (e.g. the last frame as the start image of the next scene)."""
    p = await body(req)
    try:
        src = resolve(p.get("token"))
    except ValueError as e:
        return web.json_response({"error": str(e)}, status=404)
    info = gst.probe(src, ff("ffprobe"))
    t = max(0.0, min(float(p.get("t") or 0), max(0.0, float(info.get("dur") or 0) - 0.05)))
    name = "%s_frame_%s.png" % (uuid.uuid4().hex[:8], re.sub(r"[^0-9]", "_", "%.2f" % t))
    kw = {"creationflags": 0x08000000} if os.name == "nt" else {}
    r = await asyncio.to_thread(lambda: subprocess.run([ff("ffmpeg"), "-y", "-loglevel", "error", "-ss", "%.3f" % t, "-i", src, "-frames:v", "1", os.path.join(UP, name)], capture_output=True, timeout=60, **kw))
    if r.returncode or not os.path.isfile(os.path.join(UP, name)):
        return web.json_response({"error": "Could not extract the image from the video."}, status=500)
    return web.json_response(with_info(file_entry("u", name)))


async def strip(req):
    """Filmstrip of a video for the timeline: n frames side by side, 54 pixels high. Built once per file."""
    try:
        src = resolve(req.match_info["kind"] + ":" + req.match_info["rest"])
    except ValueError:
        raise web.HTTPNotFound()
    info = gst.probe(src, ff("ffprobe"))
    dur = float(info.get("dur") or 0)
    if dur <= 0:
        raise web.HTTPNotFound()
    n = int(min(40, max(1, round(dur))))
    if req.query.get("n", "").isdigit():                 # the video editor requests as many frames as fit into its strip without distortion
        n = int(min(40, max(1, int(req.query["n"]))))
    out = os.path.join(STRIP_DIR, "%s_%d.jpg" % (uuid.uuid5(uuid.NAMESPACE_URL, "%s|%s" % (src, os.path.getmtime(src))).hex, n))
    if not os.path.isfile(out):
        kw = {"creationflags": 0x08000000} if os.name == "nt" else {}
        vf = "fps=%d/%.3f,scale=-2:54,tile=%dx1" % (n, dur, n)
        await asyncio.to_thread(lambda: subprocess.run([ff("ffmpeg"), "-y", "-loglevel", "error", "-i", src, "-vf", vf, "-frames:v", "1", "-q:v", "5", out + ".tmp.jpg"], capture_output=True, timeout=120, **kw))
        if not os.path.isfile(out + ".tmp.jpg"):
            raise web.HTTPNotFound()
        os.replace(out + ".tmp.jpg", out)
    return web.FileResponse(out, headers={"Cache-Control": "private, max-age=604800", "X-Frames": str(n)})


async def api_studio_export(req):
    doc = proj_settle(proj_load(req.match_info["id"]))
    p = await body(req) if req.can_read_body else {}
    scale = min(1.0, max(0.2, float(p.get("scale") or 1)))
    crf = int(min(30, max(12, int(p.get("crf") or 17))))
    if not any(c.get("src") or c["type"] == "text" for c in doc["clips"]):
        return web.json_response({"error": "There is nothing in the project yet that can be exported."}, status=400)
    job = new_job(kind="video", cmd="export", model="studio", prompt=doc["name"],
                  args={"width": int(round(doc["width"] * scale / 2) * 2), "height": int(round(doc["height"] * scale / 2) * 2), "fps": doc["fps"]}, params=None)
    job["studio"] = {"project": doc["id"], "clip": "", "slot": "export"}
    log("studio", "Studio: export of “%s” started (%s)" % (doc["name"], job["id"][:4]), job=job)
    asyncio.ensure_future(run_export(job, copy.deepcopy(doc), scale, crf))
    return web.json_response({"id": job["id"]})


async def run_export(job, doc, scale, crf):
    """Renders the project into a video with ffmpeg. Runs on the CPU, the GPU stays free."""
    outdir, work = os.path.join(OUT, job["id"]), os.path.join(WORK_DIR, job["id"])
    os.makedirs(outdir, exist_ok=True)
    os.makedirs(work, exist_ok=True)
    plain = doc["name"].translate(str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"}))
    name = (re.sub(r"[^A-Za-z0-9_-]+", "_", plain).strip("_")[:50] or "video") + ".mp4"
    job["status"], job["started"], job["progress"] = "running", time.time(), 0.0
    touch(True)
    try:
        argv, total, notes = await asyncio.to_thread(gst.export_plan, doc, resolve, work, os.path.join(outdir, name), STATIC, scale, crf, None, ff("ffmpeg"))
        job["log"] += notes
        job["notes"] = notes
        kw = {"creationflags": 0x08000000} if os.name == "nt" else {}
        proc = await asyncio.create_subprocess_exec(*argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, **kw)
        PROCS[job["id"]] = proc
        last = 0

        async def errors():
            return (await proc.stderr.read()).decode("utf-8", "replace")
        err_task = asyncio.ensure_future(errors())
        while True:
            raw = await proc.stdout.readline()
            if not raw:
                break
            m = re.match(rb"out_time_(?:us|ms)=(\d+)", raw)
            if m:
                job["progress"] = min(0.99, int(m.group(1)) / 1e6 / max(0.1, total))
                if time.time() - last > 0.7:
                    last = time.time()
                    touch(True)
        rc = await proc.wait()
        err = await err_task
        PROCS.pop(job["id"], None)
        job["finished"] = time.time()
        if job["status"] == "canceled":
            pass
        elif rc == 0 and os.path.isfile(os.path.join(outdir, name)):
            job["status"], job["progress"] = "done", 1.0
            job["files"] = [with_info(file_entry("o", job["id"] + "/" + name))]
            job["ext"] = {"seconds": round(total, 2)}
            log("studio", "Studio: export %s done after %d s" % (job["id"][:4], job["finished"] - job["started"]), job=job)
        else:
            job["status"], job["error"] = "error", ("ffmpeg: " + (err.strip().splitlines() or ["exited with code %s" % rc])[-1])[:1500]
            log("studio", "Studio: export %s failed: %s" % (job["id"][:4], job["error"]), job=job)
    except Exception as e:
        PROCS.pop(job["id"], None)
        job["status"], job["error"], job["finished"] = "error", str(e)[:1500], time.time()
    shutil.rmtree(work, ignore_errors=True)       # only temporary files of this export (text images, filter list)
    touch(True)


async def files(req):
    try:
        path = resolve(req.match_info["kind"] + ":" + req.match_info["rest"])
    except ValueError:
        raise web.HTTPNotFound()
    return web.FileResponse(path, headers={"Cache-Control": "private, max-age=86400"})


async def index(req):
    return web.FileResponse(os.path.join(STATIC, "index.html"), headers={"Cache-Control": "no-cache"})


async def on_start(app):
    global http
    http = ClientSession()
    load_state()
    lora_load()
    voices_load()
    fonts_load()
    luts_load()
    log("studio", "SUPRfox started on port %d, ComfyUI at %s" % (PORT, COMFY))
    app["tasks"] = [asyncio.ensure_future(f()) for f in (poll_loop, ws_loop, log_loop, pump_loop, measure_loop, old_jobs_loop)]


async def on_shutdown(app):
    """The server waits for open connections before it ends, and every browser window keeps one open for the live updates."""
    for q in list(S["clients"]):
        q.put_nowait(None)


async def on_stop(app):
    for t in app["tasks"]:
        t.cancel()
    save_state(True)
    LOG.close()
    await http.close()


def own_host(name):
    """Whether a Host header names this machine. IP addresses are fine: DNS rebinding, the attack this check is for, needs a host name."""
    name = (name or "").rsplit("]", 1)[0].lstrip("[") if (name or "").startswith("[") else (name or "").rsplit(":", 1)[0]
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        pass
    name = name.lower().rstrip(".")
    return name == "localhost" or name.endswith(".localhost") or name.split(".")[0] == socket.gethostname().lower().split(".")[0] or name in [
        h.lower() for h in gtconfig.get("studio_hosts")]


@web.middleware
async def guard(req, handler):
    """There is no login, so at least no other website may use the server through a visitor's browser: requests must address this machine by its
    own name or IP address, and changes only come from pages the server delivered itself (scripts send no Origin header and pass)."""
    host = req.headers.get("Host", "")
    if not own_host(host):
        return web.json_response({"error": "Unknown host name %s. Allow it with: manage.py config set studio_hosts %s" % (host[:80], host.rsplit(":", 1)[0][:80])}, status=403)
    if req.method not in ("GET", "HEAD", "OPTIONS"):
        origin = req.headers.get("Origin")
        if (origin and urllib.parse.urlsplit(origin).netloc.lower() != host.lower()) or req.headers.get("Sec-Fetch-Site") == "cross-site":
            return web.json_response({"error": "Requests from other websites are not allowed."}, status=403)
    CALLER.set(None if req.headers.get("Origin") or req.headers.get("Sec-Fetch-Site") else "agent")         # browsers name the page, scripts do not
    return await handler(req)


@web.middleware
async def nocache(req, handler):
    resp = await handler(req)
    if req.path.startswith("/static/"):
        resp.headers["Cache-Control"] = "no-cache"
    return resp


def main():
    app = web.Application(client_max_size=8 * 2**30, middlewares=[guard, nocache])
    app.add_routes([web.get("/", index), web.get("/api/ping", api_ping), web.get("/api/meta", api_meta), web.get("/api/events", api_events), web.get("/api/jobs", api_jobs), web.get("/api/history", api_history), web.get("/api/log", api_log),
                    web.post("/api/jobs", api_submit), web.post("/api/jobs/{id}/cancel", api_cancel), web.post("/api/jobs/{id}/hide", api_hide), web.get("/api/jobs/{id}/midi", api_midi), web.post("/api/jobs/{id}/delete", api_delete), web.get("/api/jobs/{id}", api_job),
                    web.post("/api/upload", api_upload), web.get("/api/voices", api_voices), web.post("/api/voices", api_voice_create), web.post("/api/voices/{id}", api_voice_update),
                    web.post("/api/voices/{id}/delete", api_voice_delete), web.get("/api/fonts", api_fonts), web.post("/api/fonts", api_font_add),
                    web.post("/api/fonts/{key}/delete", api_font_delete), web.get("/fonts/{name}", font_file), web.get("/api/loras", api_loras), web.post("/api/loras", api_lora_create),
                    web.get("/api/loras/{id}", api_lora_get), web.post("/api/loras/{id}", api_lora_update), web.post("/api/loras/{id}/delete", api_lora_delete),
                    web.post("/api/loras/{id}/images", api_lora_image_add), web.post("/api/loras/{id}/images/{img}/delete", api_lora_image_delete),
                    web.post("/api/loras/{id}/caption", api_lora_caption), web.post("/api/loras/{id}/train", api_lora_train), web.post("/api/select", api_select), web.post("/api/vselect", api_vselect), web.post("/api/free", api_free), web.post("/api/comfy/start", api_comfy_start),
                    web.get("/api/studio/projects", api_studio_list), web.post("/api/studio/projects", api_studio_create), web.get("/api/studio/projects/{id}", api_studio_get),
                    web.post("/api/studio/projects/{id}", api_studio_put), web.post("/api/studio/projects/{id}/delete", api_studio_delete), web.post("/api/studio/projects/{id}/ops", api_studio_ops),
                    web.post("/api/studio/projects/{id}/export", api_studio_export), web.post("/api/studio/projects/{id}/stems", api_studio_stems), web.get("/api/studio/media", api_studio_media),
                    web.get("/api/studio/lookframe", api_studio_lookframe), web.get("/api/studio/looks", api_studio_looks), web.get("/api/studio/luts", api_luts), web.post("/api/studio/luts", api_lut_add), web.post("/api/studio/luts/{id}/delete", api_lut_delete), web.get("/api/studio/pitch", api_studio_pitch), web.post("/api/studio/frame", api_studio_frame), web.get("/api/probe", api_probe),
                    web.get("/strip/{kind}/{rest:.+}", strip),
                    web.get("/files/{kind}/{rest:.+}", files), web.static("/static", STATIC)])
    app.on_startup.append(on_start)
    app.on_shutdown.append(on_shutdown)
    app.on_cleanup.append(on_stop)
    web.run_app(app, host=HOST, port=PORT, print=None, access_log=None, shutdown_timeout=5)


if __name__ == "__main__":
    main()
