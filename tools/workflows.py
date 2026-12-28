#!/usr/bin/env python3
"""Writes the folder workflows/: the ComfyUI graphs behind the most important commands, as examples to read or to use without SUPRfox.

  tools/workflows.py              renew all of them (needs ffmpeg, no graphics card and no models)
  tools/workflows.py --check      only say which ones are out of date

suprfox.py builds its graphs while it runs. Here it talks to the stand-in for ComfyUI from the tests, and what it submits gets saved.
"""
import itertools, json, os, re, shlex, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
from tests.fake_comfy import NODES, FakeComfy, catalog_files, ffmpeg
from installer import models

OUT = os.path.join(REPO, "workflows")
SCRIPT = os.path.join(REPO, "skills", "suprfox", "scripts", "suprfox.py")

# file name, what it does, the command. Placeholders for the inputs: photo.png, other.png, mask.png, clip.mp4, mask.mp4, sound.wav, lyrics.txt
SAMPLES = [
    ("Images", [
        ("image-zimage-turbo", "Text to image, Z-Image Turbo", 'image "PROMPT" --model zimage-turbo'),
        ("image-zimage", "Text to image, Z-Image with negative prompt", 'image "PROMPT" --model zimage --negative "blurry"'),
        ("image-zimage-pose", "Text to image with the pose of a picture (ControlNet)", 'edit photo.png "PROMPT" --model zimage-turbo --ref-mode control'),
        ("image-klein", "Text to image, FLUX.3 Klein", 'image "PROMPT" --model klein'),
        ("edit-klein", "Edit a picture with a second one as reference, FLUX.3 Klein", 'edit photo.png "PROMPT" --ref other.png --model klein'),
        ("image-moss", "Text to image, MOSS-Image", 'image "PROMPT" --model moss'),
        ("edit-moss", "Edit a picture, MOSS-Image", 'edit photo.png "PROMPT" --model moss'),
        ("image-qwen-turbo", "Text to image, Qwen-Image 2.1 with the 8-step LoRA", 'image "PROMPT" --model qwen-turbo'),
        ("edit-qwen", "Edit a picture with a second one as reference, Qwen-Image 2.1", 'edit photo.png "PROMPT" --ref other.png --model qwen'),
        ("image-krea", "Text to image, Krea 2 Turbo", 'image "PROMPT" --model krea'),
        ("image-krea-style", "Text to image in the style of a picture, Krea 2", 'edit photo.png "PROMPT" --model krea'),
        ("image-ideogram4", "Text to image, Ideogram 4", 'image "PROMPT" --model ideogram4'),
        ("edit-ideogram46", "Edit a picture, Ideogram 4.6", 'edit photo.png "PROMPT" --model ideogram46'),
        ("image-ernie", "Text to image, ERNIE-Image", 'image "PROMPT" --model ernie'),
        ("image-ming", "Text to image, Ming-Image Design", 'image "PROMPT" --model ming'),
        ("image-flux2", "Text to image, FLUX.2 dev", 'image "PROMPT" --model flux2'),
        ("image-glm", "Text to image, GLM-Image through diffusers", 'image "PROMPT" --model glm'),
        ("image-h3", "Text to image, MiniMax H3 Image", 'image "PROMPT" --model h3image'),
        ("inpaint-qwen", "Redraw a large masked area, Qwen-Image 2.1", 'inpaint photo.png mask.png "PROMPT" --model qwen --no-crop'),
        ("inpaint-klein", "Redraw a large masked area, FLUX.3 Klein", 'inpaint photo.png mask.png "PROMPT" --model klein --no-crop'),
        ("inpaint-zimage-turbo", "Redraw a large masked area without an editing model, Z-Image Turbo", 'inpaint photo.png mask.png "PROMPT" --model zimage-turbo --no-crop --context 0'),
        ("inpaint-zimage-control", "The same with a ControlNet that makes the area follow its surroundings", 'inpaint photo.png mask.png "PROMPT" --model zimage-turbo --no-crop'),
        ("select-object", "Mask of a thing named in words, SAM 3.1", 'select photo.png --what object --text umbrella'),
        ("select-subject", "Mask of the main subject, BiRefNet", 'select photo.png --what subject'),
        ("upscale-seedvr2", "Enlarge a picture, SeedVR2", 'upscale photo.png --scale 2'),
        ("upscale-zimage", "Enlarge a picture and add detail, Z-Image Turbo", 'upscale photo.png --model zimage'),
        ("rewrite-prompt", "Turn a short wish into a full prompt, Qwen 3.5, then the picture", 'image "PROMPT" --model zimage-turbo --rewrite'),
        ("caption", "Describe pictures for training", 'caption photo.png --trigger TRIGGER'),
    ]),
    ("Video", [
        ("video-ltx-text", "Text to video with sound, LTX-2.5", 't2v "PROMPT" --seconds 5'),
        ("video-ltx-start", "Start image to video, LTX-2.5", 'i2v photo.png "PROMPT" --seconds 5'),
        ("video-ltx-start-end", "Start and end image to video, LTX-2.5", 'flf2v photo.png other.png "PROMPT" --seconds 5'),
        ("video-ltx-loop", "Seamless loop: a short lead-in, then the loop from its last picture", 't2v "PROMPT" --loop'),
        ("video-ltx-extend", "Continue a clip, LTX-2.5", 'extend clip.mp4 "PROMPT" --seconds 4'),
        ("video-ltx-layout", "Turn a 3D blockout into a finished film, LTX Layout to Render", 'layout clip.mp4 "PROMPT" --first photo.png'),
        ("video-h3-text", "Text to video with sound, MiniMax H3", 't2v "PROMPT" --model h3 --seconds 6'),
        ("video-h3-keyframes", "Pictures at fixed times, MiniMax H3", 't2v "PROMPT" --model h3 --keyframe 0:photo.png --keyframe 5:other.png'),
        ("video-h3-reference", "Video with people and voices from references, MiniMax H3 Reference", 't2v "PROMPT" --model h3-ref --ref photo.png --ref-video clip.mp4 --ref-audio sound.wav'),
        ("video-h3-control", "Movement from another video, MiniMax H3 ControlNet", 't2v "PROMPT" --model h3 --control clip.mp4 --control-type canny'),
    ]),
    ("Editing videos", [
        ("vselect", "Follow a thing named in words through a video, SAM 3.1", 'vselect clip.mp4 --text umbrella'),
        ("vedit-edit-ltx", "Change by instruction, LTX Edit Anything", 'vedit clip.mp4 "PROMPT" --op edit --engine ltx'),
        ("vedit-remove-clean", "Empty the scene, LTX Clean Plate", 'vedit clip.mp4 --op remove --engine clean'),
        ("vedit-remove-fill", "Remove a marked thing, LTX In-/Outpainting", 'vedit clip.mp4 --op remove --mask mask.mp4 --engine ltx-fill'),
        ("vedit-remove-void", "Remove a marked thing with shadow and reflection, VOID", 'vedit clip.mp4 --op remove --mask mask.mp4 --text umbrella --engine void'),
        ("vedit-night", "Day to night, LTX", 'vedit clip.mp4 --op night'),
        ("vedit-outpaint-ltx", "Another aspect ratio, LTX In-/Outpainting", 'vedit clip.mp4 --op outpaint --aspect 21:9 --engine ltx-fill'),
        ("vedit-replace-h3", "Replace a marked thing, MiniMax H3 ControlNet", 'vedit clip.mp4 "PROMPT" --op replace --mask mask.mp4 --engine inpaint'),
        ("vedit-restyle-h3", "New style, MiniMax H3", 'vedit clip.mp4 "PROMPT" --op restyle --engine style'),
        ("vedit-swap-h3", "Put another person into the scene, MiniMax H3", 'vedit clip.mp4 --op swap --ref photo.png'),
        ("vedit-angle-h3", "New camera angle, MoGe depth and MiniMax H3", 'vedit clip.mp4 --op angle --azimuth 30 --engine warp'),
        ("vedit-camera-move", "New camera move, ReCamMaster", 'vedit clip.mp4 --op angle --engine recam --camera pan_left'),
        ("vedit-matte", "Cut out the main subject, MatAnyone 2", 'vedit clip.mp4 --op matte --backdrop green'),
        ("vedit-screen", "Fill a green area with a picture or video", 'vedit clip.mp4 --op screen --insert photo.png'),
        ("vedit-lipsync", "Move the mouth to a recording, InfiniteTalk", 'vedit clip.mp4 --op lipsync --sound sound.wav'),
        ("vedit-foley", "Sound effects for a silent video, MMAudio", 'vedit clip.mp4 --op foley --engine mmaudio'),
        ("vedit-upscale", "Enlarge a video, SeedVR2", 'vedit clip.mp4 --op upscale'),
        ("vedit-interpolate", "In-between frames, FILM", 'vedit clip.mp4 --op interpolate --factor 2'),
        ("vedit-deflicker", "Remove flicker, RAFT", 'vedit clip.mp4 --op deflicker'),
    ]),
    ("Music and speech", [
        ("music-yue2", "Song with score, YuE2", 'music "STYLE" --lyrics-file lyrics.txt'),
        ("music-yue2-cover", "Cover with the melody of a recording, SheetSage 2 and YuE2", 'music "STYLE" --lyrics-file lyrics.txt --cover sound.wav'),
        ("music-ace", "Song, ACE Music V1 Flash", 'music "STYLE" --lyrics-file lyrics.txt --model ace-flash'),
        ("music-minimax", "Song, MiniMax Music 3", 'music "STYLE" --lyrics-file lyrics.txt --model minimax-music3'),
        ("speech", "Text to speech with a cloned voice, Drama 3", 'speech "TEXT" --voice sound.wav --voice-text "WORDING OF THE SAMPLE"'),
        ("voice-transcribe", "Wording of a voice sample, Qwen3-ASR", 'voice sound.wav'),
        ("stems", "Split into speech, music and effects, Bandit v2", 'stems sound.wav'),
    ]),
]


def media(folder):
    """Placeholders with fixed content, so the graphs always come out the same."""
    p = lambda n: os.path.join(folder, n)
    ffmpeg("-f", "lavfi", "-i", "testsrc2=size=1280x704:rate=24", "-f", "lavfi", "-i", "sine=frequency=330", "-t", "5", "-pix_fmt", "yuv420p", p("clip.mp4"))
    ffmpeg("-f", "lavfi", "-i", "color=black:size=1280x704:rate=24,drawbox=x=400:y=200:w=320:h=320:color=white:t=fill", "-t", "5", "-pix_fmt", "yuv420p", p("mask.mp4"))
    ffmpeg("-f", "lavfi", "-i", "testsrc2=size=1280x704:rate=1", "-frames:v", "1", p("photo.png"))
    ffmpeg("-f", "lavfi", "-i", "testsrc=size=1024x1024:rate=1", "-frames:v", "1", p("other.png"))
    ffmpeg("-f", "lavfi", "-i", "color=black:size=1280x704:rate=1,drawbox=x=400:y=200:w=320:h=320:color=white:t=fill", "-frames:v", "1", p("mask.png"))
    ffmpeg("-f", "lavfi", "-i", "sine=frequency=330:sample_rate=48000", "-t", "10", "-ac", "2", p("sound.wav"))
    with open(p("lyrics.txt"), "w", encoding="utf-8") as f:
        f.write("[Verse]\nThe harbor lights are fading\n\n[Chorus]\nSail on\n")


def tidy(graph):
    """The same graph with stable names: no random upload names, no dates in the file names of the results."""
    text = json.dumps(graph, ensure_ascii=False)
    text = re.sub(r"suprfox_[0-9a-f]{8}_", "", text)
    text = re.sub(r"_?20\d{6}_\d{6}", "", text)
    return json.loads(text)


def record(job):
    name, _, command, folder = job
    args = shlex.split(command)
    seed = [] if args[0] in ("voice", "stems", "select", "vselect") or "interpolate" in args or "deflicker" in args or "screen" in args else ["--seed", "1"]
    adult = {f for q in models.PACKS.values() if q.get("adult") for e in q["files"] for f in ([e] if isinstance(e, str) else e.values())}
    plain = {f for p in PLAIN for e in models.PACKS[p]["files"] for f in ([e] if isinstance(e, str) else e.values())}
    with FakeComfy([f for f in catalog_files() if f not in adult - plain], vram_gb=32) as fake, tempfile.TemporaryDirectory() as out:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("COMFY_", "SUPRFOX_"))}
        r = subprocess.run([sys.executable, SCRIPT, *args, *seed, "--out", out], cwd=folder, capture_output=True, text=True, encoding="utf-8", timeout=300,
                           env=dict(env, COMFY_HOST=fake.url, SUPRFOX_CONFIG=os.path.join(out, "none.json"), PYTHONUTF8="1"))
        if r.returncode or fake.errors:
            raise SystemExit("%s: %s" % (command, fake.errors or r.stderr[-1500:]))
        graphs = [tidy(g) for g in fake.graphs]
    return {name + (".%d" % (i + 1) if len(graphs) > 1 else "") + ".json": json.dumps(g, ensure_ascii=False, indent=1) + "\n" for i, g in enumerate(graphs)}


def pack_files(p):
    """One set of names per file of a pack, with all its variants."""
    short = lambda f: f.split("/")[1] if f.startswith("diffusers/") else f.rsplit("/", 1)[-1]
    return [{short(f) for f in ([e] if isinstance(e, str) else e.values())} for e in models.PACKS[p]["files"]]


PLAIN = {p: pack_files(p) for p, q in models.PACKS.items() if not q.get("adult")}
BY_NODE = {"SuprfoxSplitStems": "stems", "MatAnyone2": "matte"}       # nodes that find their model without a name in the graph


def needs(texts):
    """Model packs and node packs that a group of graphs uses: the smallest set of packs that has all files, with as few unused files as possible."""
    files, nodes, extra = set(), set(), set()
    for t in texts:
        for n in json.loads(t).values():
            nodes.add(NODES[n["class_type"]]["pack"])
            extra |= {BY_NODE[n["class_type"]]} if n["class_type"] in BY_NODE else set()
            files |= {str(v).replace("\\", "/").rsplit("/", 1)[-1] for v in n["inputs"].values() if isinstance(v, str)}
    files &= set().union(*(e for q in PLAIN.values() for e in q))
    some = [p for p, q in PLAIN.items() if any(e & files for e in q)]
    for n in range(5):
        fits = [c for c in itertools.combinations(some, n) if files <= set().union(set(), *(e for p in c for e in PLAIN[p]))]
        if fits:
            best = min(fits, key=lambda c: sum(not e & files for p in c for e in PLAIN[p]))
            return sorted(set(best) | extra, key=list(models.PACKS).index), sorted(nodes - {"core", "suprfox"})
    raise SystemExit("No packs for " + ", ".join(sorted(files)))


def build():
    """All files of the folder: {name: content}."""
    texts = {}
    with tempfile.TemporaryDirectory() as folder:
        media(folder)
        jobs = [(*s, folder) for _, rows in SAMPLES for s in rows]
        with ThreadPoolExecutor(min(8, os.cpu_count() or 4)) as ex:
            made = dict(zip([j[0] for j in jobs], ex.map(record, jobs)))
    out = ["# ComfyUI workflows", "",
           "The graphs behind the most important commands, written by `tools/workflows.py`. SUPRfox does not need this folder: `suprfox.py` builds the graphs itself and fits them to size, "
           "length, memory and the installed files. The examples are here to see how something is done, and to use it in other programs.", "",
           "- **Format:** ComfyUI's API format, one entry per node. Send it as `{\"prompt\": GRAPH}` to `POST http://127.0.0.1:8188/prompt`, or open the file in ComfyUI.",
           "- **Placeholders:** `PROMPT`, `STYLE`, `photo.png`, `clip.mp4` and so on. Input files belong in ComfyUI's `input` folder.",
           "- **Model files:** the names are those for cards with 24 GB and more. Smaller cards use other variants of the same models, see [docs/model-files.md](../docs/model-files.md).",
           "- **Several files** with `.1`, `.2` run one after the other. SUPRfox cuts and joins what is in between with ffmpeg.",
           "- **Nodes** whose names start with `Suprfox` come from [comfy_nodes](../comfy_nodes). Other node packs are named in the last column.", ""]
    for group, rows in SAMPLES:
        out += ["## " + group, "", "| File | What it does | Command | Model packs | Node packs |", "| --- | --- | --- | --- | --- |"]
        for name, what, command in rows:
            packs, nodes = needs(made[name].values())
            texts.update(made[name])
            out.append("| %s | %s | `%s` | %s | %s |" % (", ".join("[%s](%s)" % (f[:-5], f) for f in made[name]), what, command, ", ".join("`%s`" % p for p in packs), ", ".join(nodes)))
        out.append("")
    texts["README.md"] = "\n".join(out).rstrip() + "\n"
    return texts


def stale(texts):
    """Names of the files that are missing, different or no longer needed."""
    old = {}
    for n in os.listdir(OUT) if os.path.isdir(OUT) else []:
        with open(os.path.join(OUT, n), encoding="utf-8") as f:
            old[n] = f.read()
    return sorted(n for n in set(old) | set(texts) if old.get(n) != texts.get(n))


def main():
    texts = build()
    diff = stale(texts)
    if "--check" in sys.argv:
        print("Out of date: " + ", ".join(diff) if diff else "All %d files are up to date." % len(texts))
        return 1 if diff else 0
    os.makedirs(OUT, exist_ok=True)
    for n in diff:
        if n in texts:
            with open(os.path.join(OUT, n), "w", encoding="utf-8", newline="\n") as f:
                f.write(texts[n])
        else:
            os.remove(os.path.join(OUT, n))
    print("%d files, renewed: %d" % (len(texts), len(diff)))


if __name__ == "__main__":
    sys.exit(main())
