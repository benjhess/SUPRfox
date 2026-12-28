"""The Studio: project model, editing operations and export of the SUPRfox video editor.

Works without a web server (testable). A project is a JSON document:
  tracks: [{id, kind: video|audio, name, mute, hidden}]            top of the list = front of the picture
  clips:  [{id, track, start, dur, type: scene|video|image|audio|text, ...}]
Times are in seconds. Position and size are fractions of the frame (x, y = offset of the center, scale = 1 fills the frame).
The same rules live in static/studio.js (preview and controls), the two must match.
"""
import array, copy, json, math, os, re, subprocess, time, uuid
from fractions import Fraction

FORMATS = {"16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080), "4:3": (1440, 1080), "21:9": (2520, 1080)}
ASPECTS = {"1:1": 1, "2:3": 2 / 3, "3:2": 3 / 2, "3:4": 3 / 4, "4:3": 4 / 3, "9:16": 9 / 16, "16:9": 16 / 9, "21:9": 21 / 9}
VISUAL = ("scene", "video", "image", "text")
DEF = {"off": 0.0, "speed": 1.0, "vol": 1.0, "mute": False, "afIn": 0.0, "afOut": 0.0, "x": 0.0, "y": 0.0, "scale": 1.0, "rot": 0.0,
       "opacity": 1.0, "fit": "contain", "flipH": False, "flipV": False, "motion": "none", "xf": 0.0, "pitch": 0}
# Equalizer: ten bands spaced one octave apart (peaking filters, Q 1.41), plus high pass (lo) and low pass (hi) at 24 dB per octave.
# c["eq"] = {"on": True, "g": [dB per band], "lo": Hz or 0, "hi": Hz or 0, "preset": name}. The preview computes the same curves (studio.js, gEqSet).
EQ_BANDS = (31, 63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000)
EQ_Q = 1.41
SEAM = 0.006        # half the length of the crossfade at audio cuts in the middle of the material (seconds)
AAC = ["-c:a", "aac", "-b:a", "384k", "-aac_pns", "0"]          # with less, or with its noise substitution, the encoder of ffmpeg makes a click now and then
LIMITER = "alimiter=limit=0.89:level=0"         # peaks end at -1 dB, because AAC adds a little on top. level=0: without it the filter turns everything up again
STEMS = (("speech", "Speech"), ("music", "Music"), ("effects", "Sound effects"))
# Look: color grade of an image clip, for the whole project (doc["look"]) or per clip (c["look"]; missing = like the project, {"off": True} = none).
# The per-pixel color math (look_color) is turned into a 3D LUT that ffmpeg applies, plus glow, vignette and grain.
# Preview and export use the same chain (look_filters). The same presets are in static/studio.js (GLOOK, LOOK_PRESETS).
LOOK = {"gray": 0.0, "keep": False, "hue": 350.0, "width": 28.0, "target": "", "shine": "", "bright": 1.0, "black": 0.0, "white": 1.0,
        "curve": 0.0, "hard": 0.0, "glow": 0.0, "vignette": 0.0, "grain": 0.0, "tint": "", "tintAmt": 0.0,
        # Split toning: saturation, one color shift (R, G, B) each for shadows, midtones and highlights, output black and white levels.
        "sat": 1.0, "shR": 0.0, "shG": 0.0, "shB": 0.0, "midR": 0.0, "midG": 0.0, "midB": 0.0, "hiR": 0.0, "hiG": 0.0, "hiB": 0.0, "con": 0.0, "lift": 0.0, "ceil": 1.0,
        # Custom LUT (.cube from LUT_HOME, ID without extension) and how strongly it applies. It comes first, everything else works on its result.
        "lut": "", "lutAmt": 1.0, "pre": False}
LOOK_RANGE = {"gray": (0, 1), "hue": (0, 360), "width": (4, 90), "bright": (0.4, 1.6), "black": (0, 0.4), "white": (0.6, 1), "curve": (0, 1),
              "hard": (0, 1), "glow": (0, 1), "vignette": (0, 0.5), "grain": (0, 1), "tintAmt": (0, 1), "sat": (0, 2), "con": (0, 0.5), "lift": (0, 0.3), "ceil": (0.7, 1), "lutAmt": (0, 1)}
SPLIT = (("sh", "Shadows"), ("mid", "Midtones"), ("hi", "Highlights"))
SPLIT_KEYS = tuple(p + ch for p, _ in SPLIT for ch in "RGB")
LOOK_RANGE.update({k: (-0.3, 0.3) for k in SPLIT_KEYS})
LOOK_PRESETS = (
    ("noirred", "Noir wine red", "Hard black and white, only red remains and turns into a fixed wine red.",
     {"gray": 1, "keep": True, "hue": 350, "width": 28, "target": "#e02145", "shine": "#f28c9e", "bright": 1.05, "black": 0.02, "white": 0.98, "curve": 0.3, "hard": 0.35, "glow": 0.12, "vignette": 0.18}),
    ("onlyred", "Red only", "Black and white, red tones keep their own color.",
     {"gray": 1, "keep": True, "hue": 355, "width": 30, "black": 0.02, "white": 0.98, "curve": 0.3, "vignette": 0.1}),
    ("bwhard", "Hard black and white", "Deep blacks, hard highlights with a slight glow.",
     {"gray": 1, "black": 0.02, "white": 0.98, "curve": 0.3, "hard": 0.6, "glow": 0.15, "vignette": 0.2}),
    ("bwsoft", "Soft black and white", "Gentle black and white without hard edges.",
     {"gray": 1, "curve": 0.15, "vignette": 0.08}),
    ("oldfilm", "Old film", "Brownish tint, with grain and darkened edges.",
     {"gray": 1, "tint": "#d2a56e", "tintAmt": 0.7, "white": 0.94, "curve": 0.2, "vignette": 0.3, "grain": 0.25}),
    ("bleach", "Bleached", "Half desaturated with hard contrast, like a war movie.",
     {"gray": 0.55, "curve": 0.3, "hard": 0.3, "vignette": 0.12}),
    ("amberteal", "Amber and teal", "Cinema look: teal shadows, amber highlights, warm against cold.",
     {"sat": 0.93, "shR": -0.075, "shG": 0.012, "shB": 0.060, "midR": 0.012, "midB": -0.012, "hiR": 0.060, "hiG": 0.015, "hiB": -0.085, "con": 0.12, "lift": 0.025, "ceil": 0.975, "glow": 0.1, "vignette": 0.07}),
    ("filmwarm", "Warm film print", "Golden midtones, creamy highlights, soft lifted blacks.",
     {"shR": 0.015, "shB": -0.008, "midR": 0.030, "midG": 0.008, "midB": -0.030, "hiR": 0.040, "hiG": 0.018, "hiB": -0.050, "con": 0.08, "lift": 0.045, "ceil": 0.96, "glow": 0.13, "vignette": 0.06}),
    ("winter", "Winter blue", "Cool and muted: silver-blue shadows, only the warm highlights glow.",
     {"sat": 0.75, "shR": -0.060, "shG": -0.004, "shB": 0.085, "midR": -0.022, "midB": 0.032, "hiR": 0.022, "hiG": 0.008, "hiB": -0.022, "con": 0.10, "lift": 0.03, "ceil": 0.97, "glow": 0.08, "vignette": 0.07}),
    ("cold", "Cold", "Cool, bluish cast with slightly muted colors.",
     {"gray": 0.25, "tint": "#8fb4dc", "tintAmt": 0.22, "curve": 0.2}),
    ("warm", "Warm", "Warm, golden cast with slightly muted colors.",
     {"gray": 0.2, "tint": "#f0b46e", "tintAmt": 0.22, "curve": 0.2}))
FX = {"brightness": 1.0, "contrast": 1.0, "saturation": 1.0, "blur": 0.0, "gray": False, "sepia": False, "vignette": False}
TEXT = {"content": "Text", "font": "Unbounded", "size": 0.09, "color": "#ffffff", "bold": True, "italic": False, "align": "center",
        "stroke": "#000000", "strokeW": 0.0, "shadow": 0.5, "bg": "#000000", "bgOp": 0.0, "spacing": 1.15}
ANIMS = ("none", "fade", "slide-left", "slide-right", "slide-up", "slide-down", "zoom")
MOTIONS = ("none", "zoom-in", "zoom-out", "pan-left", "pan-right")
SINGLE = ("first", "last", "image", "control", "layout_video", "extend", "cover", "mask")
GEN_KIND = {"video": "video", "image": "image", "music": "audio", "speech": "audio"}
CAST_KINDS = ("person", "object", "place", "style")
FILE_KEYS = ("name", "token", "url", "type", "dur", "w", "h", "audio")
EPS = 0.001


def nid(p="c"):
    return p + uuid.uuid4().hex[:8]


def g(c, k):
    v = c.get(k)
    return DEF[k] if v is None else v


def r3(v):
    return round(float(v), 3)


def fit_of(doc, c):
    """Fit: whatever the clip specifies. Otherwise a media item fills the frame if its aspect ratio almost matches
    (generated videos have edges divisible by 32, 1280x704 instead of 16:9), everything else is shown in full."""
    if c.get("fit"):
        return c["fit"]
    s = c.get("src") or {}
    if s.get("w") and s.get("h") and abs((s["w"] / s["h"]) / (doc["width"] / doc["height"]) - 1) < 0.06:
        return "cover"
    return "contain"


def new_project(name="New project", fmt="16:9", fps=30):
    w, h = FORMATS.get(fmt, FORMATS["16:9"])
    now = time.time()
    return {"id": uuid.uuid4().hex[:10], "name": str(name)[:80] or "New project", "created": now, "updated": now, "rev": 1, "width": w, "height": h, "fps": int(fps),
            "tracks": [{"id": "v2", "kind": "video", "name": "Text and logos"}, {"id": "v1", "kind": "video", "name": "Video"},
                       {"id": "a1", "kind": "audio", "name": "Audio"}, {"id": "a2", "kind": "audio", "name": "Music"}], "clips": [], "cast": []}


def aspect_of(doc):
    r = doc["width"] / doc["height"]
    return min(ASPECTS, key=lambda k: abs(math.log(ASPECTS[k] / r)))


def total(doc):
    return max([c["start"] + c["dur"] for c in doc["clips"]] or [0.0])


def clip_by(doc, cid):
    for c in doc["clips"]:
        if c["id"] == cid:
            return c
    raise ValueError("Clip not found: %s" % cid)


def track_by(doc, tid):
    for t in doc["tracks"]:
        if t["id"] == tid:
            return t
    raise ValueError("Track not found: %s" % tid)


def kind_of(ctype):
    return "audio" if ctype == "audio" else "video"


def span(c):
    """The range a clip occupies on its track. A crossfade (xf) may overlap the previous clip."""
    return c["start"] + min(g(c, "xf"), c["dur"] / 2), c["start"] + c["dur"]


def is_free(doc, tid, start, dur, ignore=()):
    for c in doc["clips"]:
        if c["track"] != tid or c["id"] in ignore:
            continue
        a, b = span(c)
        if start < b - EPS and start + dur > a + EPS:
            return False
    return True


def free_start(doc, tid, start, dur, ignore=()):
    """The free spot on the track closest to the requested position."""
    start = max(0.0, start)
    if is_free(doc, tid, start, dur, ignore):
        return start
    cand = []
    for c in doc["clips"]:
        if c["track"] != tid or c["id"] in ignore:
            continue
        cand += [c["start"] + c["dur"], c["start"] - dur]
    cand = [x for x in cand if x >= -EPS and is_free(doc, tid, max(0.0, x), dur, ignore)]
    return max(0.0, min(cand, key=lambda x: abs(x - start))) if cand else track_end(doc, tid)


def track_end(doc, tid):
    return max([c["start"] + c["dur"] for c in doc["clips"] if c["track"] == tid] or [0.0])


def add_track(doc, kind, name=None, index=None):
    n = sum(1 for t in doc["tracks"] if t["kind"] == kind) + 1
    t = {"id": nid("v" if kind == "video" else "a"), "kind": kind, "name": name or ("Video %d" % n if kind == "video" else "Audio %d" % n)}
    if index is None:      # new video tracks go to the top (front), new audio tracks to the end
        index = 0 if kind == "video" else len(doc["tracks"])
    doc["tracks"].insert(max(0, min(len(doc["tracks"]), int(index))), t)
    return t


def pick_track(doc, ctype, start, dur, want=None, gen=False):
    """Suitable track for a new clip: the requested one, else the usual one for its type, else a free one, else a new one."""
    kind = kind_of(ctype)
    tracks = [t for t in doc["tracks"] if t["kind"] == kind]
    if want:
        t = track_by(doc, want)
        if t["kind"] != kind:
            raise ValueError("The track “%s” cannot hold %s." % (t["name"], "audio" if kind == "audio" else "video"))
        return t
    if not tracks:
        return add_track(doc, kind)
    if ctype in ("scene", "video"):
        order = tracks[::-1]                        # the main track is the bottom video track
    elif ctype == "audio":
        order = tracks[::-1] if gen else tracks     # generated music goes on the music track
    else:
        order = tracks                              # text and images sit in front
    if start is None:
        return order[0]
    for t in order:
        if is_free(doc, t["id"], start, dur):
            return t
    return add_track(doc, kind)


def ripple(doc, tid, at, delta, ignore=()):
    """Shifts everything on the track that starts at or after 'at' by delta."""
    for c in doc["clips"]:
        if c["track"] == tid and c["id"] not in ignore and c["start"] >= at - 0.01:
            c["start"] = r3(max(0.0, c["start"] + delta))


def grow(doc, c, new):
    """Gives a clip a new length. Everything behind it on the track moves along, also a clip that already crossfades into it (otherwise a gap opens behind the crossfade)."""
    delta, c["dur"] = new - c["dur"], new
    ripple(doc, c["track"], c["start"] + 0.02, delta, ignore=(c["id"],))


def close_gap(doc, c):
    """Closes the space of a clip that has just been removed. What it shared with its neighbors in a crossfade was not its own space."""
    after = [x["start"] for x in doc["clips"] if x["track"] == c["track"] and x["start"] > c["start"]]
    shared = min(g(c, "xf"), c["dur"] / 2) + (max(0.0, c["start"] + c["dur"] - min(after)) if after else 0.0)
    ripple(doc, c["track"], c["start"] + 0.02, shared - c["dur"])


def tidy(doc):
    """After every change: round times, remove orphaned crossfades, sort clips."""
    for c in doc["clips"]:
        c["start"], c["dur"] = r3(max(0.0, c["start"])), r3(max(0.05, c["dur"]))
    for t in doc["tracks"]:
        row = sorted((c for c in doc["clips"] if c["track"] == t["id"]), key=lambda c: c["start"])
        for i, c in enumerate(row):
            if g(c, "xf") > 0 and (i == 0 or row[i - 1]["start"] + row[i - 1]["dur"] <= c["start"] + EPS):
                c["xf"] = 0.0
    doc["clips"].sort(key=lambda c: (c["start"], c["id"]))
    cast_sync(doc)
    return doc


# ---------------------------------------------------------------- Cast: characters, objects and locations that appear throughout the film
# doc["cast"] = [{id, name, kind, file, gen: {params, status, job, error}}]. Form values remember the selected cast in "_cast"
# (list of ids). This produces entries in "refs" with the field cast: they take the same path as any reference image,
# and a new image of a character automatically reaches all scenes that use it.

def cast_by(doc, key):
    """Cast entry by id or name."""
    cast = doc.get("cast") or []
    low = str(key).strip().lower()
    m = next((m for m in cast if m["id"] == key), None) or next((m for m in cast if str(m.get("name", "")).strip().lower() == low), None)
    if not m:
        raise ValueError("There is no “%s” in the cast." % key)
    return m


def cast_ids(doc, names):
    out = []
    for n in names if isinstance(names, (list, tuple)) else [names]:
        i = cast_by(doc, n)["id"]
        if i not in out:
            out.append(i)
    return out


def param_sets(doc):
    """All form values in the project with their owner: (id, values)."""
    for c in doc["clips"]:
        if isinstance(c.get("gen"), dict):
            yield c["id"], c["gen"].setdefault("params", {})
        for r in (c.get("refs") or {}).values():
            if isinstance(r, dict):
                yield c["id"], r.setdefault("params", {})
    for m in doc.get("cast") or []:
        if isinstance(m.get("gen"), dict):
            yield m["id"], m["gen"].setdefault("params", {})


def cast_sync(doc):
    """Syncs the reference images with the selected cast. Same logic in studio.js (gCastSync)."""
    cast = {m["id"]: m for m in doc.setdefault("cast", [])}
    for owner, p in param_sets(doc):
        chosen = p.get("_cast") or []
        want = [i for i in cast if i in chosen and i != owner]      # in cast order, not click order: deselecting and reselecting changes nothing
        refs = p.get("refs") or []
        if not want and not any(isinstance(r, dict) and r.get("cast") for r in refs):
            p.pop("_cast", None)
            continue
        ref = lambda m: dict({k: m["file"].get(k) for k in FILE_KEYS}, cast=m["id"], label=m.get("name") or "")
        # the cast comes first, in its stored order: this way a placeholder in the prompt always points to the same character
        p["refs"] = [ref(cast[i]) for i in want if cast[i].get("file")] + [r for r in refs if not (isinstance(r, dict) and r.get("cast"))]
        if want:
            p["_cast"] = want
        else:
            p.pop("_cast", None)
    return doc


# ---------------------------------------------------------------- Generation: form values and results

def form_to_payload(mode, values, doc=None):
    """Converts a clip's form values (files as entries) into the job for /api/jobs."""
    p = {"mode": mode}
    for k, v in (values or {}).items():
        if v in (None, "", [], False) or k.startswith("_"):
            continue
        if k == "keyframes":
            v = [{"pos": r["pos"], "file": r["file"]["token"]} for r in v if isinstance(r, dict) and r.get("file") and str(r.get("pos", "")).strip()]
            if not v:
                continue
        elif isinstance(v, list) and v and isinstance(v[0], dict) and "token" in v[0]:
            t = [x["token"] for x in v]
            v = t[0] if k in SINGLE else t
        elif isinstance(v, list) and k == "loras":
            pass
        p[k] = v
    custom = p.pop("custom", None)
    if mode == "video" and not (p.get("first") and (p.get("last") or p.get("loop"))):       # video only has pixel dimensions with a start and end image (in a loop the start image is both)
        custom = False
    if custom:
        p.pop("aspect", None)
        p.pop("mp", None)
    else:       # aspect ratio and resolution also apply with a start and end image (flf_dims), as long as "custom size" is off
        p.pop("width", None)
        p.pop("height", None)
    if mode == "video" and p.get("model") != "h3-ref":       # for videos, only H3 reference accepts reference images
        for k in ("refs", "ref_videos", "ref_audios"):
            p.pop(k, None)
    return flf_size(p, doc)


def flf_dims(p, first_path):
    """Pixel dimensions for a video with a start and end image. Fixed dimensions win, otherwise aspect ratio and megapixels as for other videos.
    Aspect ratio "auto", or none, takes the shape of the start image."""
    if p.get("width") and p.get("height"):
        return int(p["width"]), int(p["height"])
    a, r = p.get("aspect") or "auto", None
    if a == "auto":
        try:
            from PIL import Image, ImageOps
            with Image.open(first_path) as im:
                w, h = ImageOps.exif_transpose(im).size
            r = max(0.4, min(2.5, w / h))
        except Exception:
            r = None
    r = r or ASPECTS.get(a) or ASPECTS["16:9"]
    mp = max(0.2, min(2.1, float(p.get("mp") or 0.9))) * 1e6
    return max(256, int(round(math.sqrt(mp * r) / 32) * 32)), max(256, int(round(math.sqrt(mp / r) / 32) * 32))


def near_aspect(path, fallback=None):
    """The aspect ratio from ASPECTS that comes closest to the image's shape (H3 reference with a start image: the video follows the image)."""
    try:
        from PIL import Image, ImageOps
        with Image.open(path) as im:
            w, h = ImageOps.exif_transpose(im).size
        return min(ASPECTS, key=lambda k: abs(math.log(ASPECTS[k] / (w / h))))
    except Exception:
        return fallback if fallback in ASPECTS else "16:9"


def flf_size(p, doc):
    """Video with a start and end image: the script needs pixel dimensions for this instead of an aspect ratio."""
    if p.get("mode") == "video" and p.get("first") and (p.get("last") or p.get("loop")) and not (p.get("width") and p.get("height")) and not p.get("aspect") and doc:
        r, mp = doc["width"] / doc["height"], float(p.get("mp") or 0.9) * 1e6
        p["width"], p["height"] = int(round(math.sqrt(mp * r) / 32) * 32), int(round(math.sqrt(mp / r) / 32) * 32)
    return p


def pitch_of(c):
    """Transpose in semitones, an integer from -12 to 12."""
    try:
        return max(-12, min(12, int(round(float(c.get("pitch") or 0)))))
    except (TypeError, ValueError):
        return 0


def hex_rgb(v):
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", str(v or "").strip())
    return tuple(int(m.group(1)[i:i + 2], 16) / 255.0 for i in (0, 2, 4)) if m else None


def look_norm(v):
    """Validated look: None (nothing set, the clip inherits), {"off": True} (explicitly none) or all values within their limits."""
    if not isinstance(v, dict):
        return None
    if v.get("off"):
        return {"off": True}
    v = dict(next((p[3] for p in LOOK_PRESETS if p[0] == v.get("preset")), {}), **v) if set(v) <= {"preset", "pre"} else v     # just the name: the preset's values
    v = dict(v)
    for p, _ in SPLIT:                   # short form: "sh": [r, g, b]
        if isinstance(v.get(p), (list, tuple)) and len(v[p]) == 3:
            for ch, x in zip("RGB", v.pop(p)):
                v[p + ch] = x
    out = {}
    for k, d in LOOK.items():
        x = v.get(k, d)
        if isinstance(d, bool):
            out[k] = bool(x)
        elif k == "lut":
            out[k] = lut_id(x)
        elif isinstance(d, str):
            out[k] = ("#%02x%02x%02x" % tuple(int(round(c * 255)) for c in hex_rgb(x))) if hex_rgb(x) else ""
        else:
            try:
                x = float(x)
            except (TypeError, ValueError):
                raise ValueError("Look: “%s” needs a number." % k)
            lo, hi = LOOK_RANGE[k]
            out[k] = round(min(hi, max(lo, x)), 4)
    if any(p[0] == v.get("preset") for p in LOOK_PRESETS):
        out["preset"] = v["preset"]
    return out


def set_look(obj, v, project=False):
    """Sets the look of a clip or of the project as a whole. On the project, “off” means the same as none."""
    if isinstance(v, str):
        v = {"off": True} if v in ("off", "none") else {"preset": v} if v not in ("", "inherit") else None
    if isinstance(v, dict) and v.get("preset") and not v.get("off") and not any(p[0] == v["preset"] for p in LOOK_PRESETS) and set(v) <= {"preset", "pre"}:
        raise ValueError("Unknown look: %s (available: %s)" % (v["preset"], ", ".join(p[0] for p in LOOK_PRESETS)))
    n = look_norm(v)
    if n and n.get("lut") and not lut_file(n["lut"]):       # only when set via the API: a typo should be noticed
        have = sorted(f[:-5] for f in os.listdir(LUT_HOME) if f.endswith(".cube")) if LUT_HOME and os.path.isdir(LUT_HOME) else []
        raise ValueError("Unknown LUT: %s (available: %s)" % (n["lut"], ", ".join(have) or "none, upload with studio.py lut --add"))
    if n is None or (project and n.get("off")):
        obj.pop("look", None)
    else:
        obj["look"] = n


def look_neutral(L):
    """True if the look changes nothing in the picture."""
    tint = L["tintAmt"] > 0 and hex_rgb(L["tint"])
    keep = L["keep"] and (hex_rgb(L["target"]) or abs(L["bright"] - 1) > 1e-3)
    split = abs(L["sat"] - 1) > 1e-3 or L["con"] > 0 or L["lift"] > 0 or L["ceil"] < 1 or any(abs(L[k]) > 1e-4 for k in SPLIT_KEYS)
    lut = L["lutAmt"] > 0 and lut_file(L["lut"])
    return not (L["gray"] > 0 or tint or keep or split or lut or L["black"] > 0 or L["white"] < 1 or L["curve"] > 0 or L["hard"] > 0 or L["glow"] > 0 or L["vignette"] > 0 or L["grain"] > 0)


def look_of(doc, c, stage="video"):
    """The look that applies to this clip, with all values, or None. The clip's own look takes precedence over the project's; text gets none.
    stage "video": the finished picture in preview and export. If the video was generated from a start image that already had the look
    (src.pre, noted on the finished video by the server), hard contrast and glow are not added again: the video model carries them on from the start image.
    stage "ref": the start image, before it goes to the video model (full look)."""
    if c["type"] not in ("scene", "video", "image"):
        return None
    L = c.get("look") if isinstance(c.get("look"), dict) else doc.get("look")
    if not isinstance(L, dict) or L.get("off"):
        return None
    try:
        L = dict(LOOK, **look_norm(L))
    except (ValueError, TypeError):
        return None
    if stage == "video" and c["type"] == "scene" and (c.get("src") or {}).get("pre"):
        L = dict(L, hard=0.0, glow=0.0)
    return None if look_neutral(L) else L


# ---------------------------------------------------------------- custom LUTs (.cube)
LUT_HOME = None      # folder of the imported LUTs, set by the server
LUT_MAX = 65         # largest LUT edge size that is accepted
_LUTS = {}


def lut_id(x):
    return re.sub(r"[^a-z0-9_-]", "", str(x or "").lower())[:40]


def lut_file(i):
    """Path of the LUT with this ID, or None if it does not exist."""
    i = lut_id(i)
    p = os.path.join(LUT_HOME, i + ".cube") if LUT_HOME and i else None
    return p if p and os.path.isfile(p) else None


def lut_parse(path):
    """Reads a 3D LUT in .cube format (Adobe/Resolve). Returns (edge size, values, lower bound, upper bound).
    The values are ordered as in the file: red changes fastest, then green, then blue."""
    n, lo, hi, data = 0, [0.0, 0.0, 0.0], [1.0, 1.0, 1.0], array.array("f")
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            s = line.strip()
            if not s or s[0] == "#":
                continue
            c = s[0]
            if c.isdigit() or c in "-+.":
                parts = s.split()
                if len(parts) < 3:
                    raise ValueError("The LUT has a line with fewer than three values.")
                data.extend((float(parts[0]), float(parts[1]), float(parts[2])))
                continue
            key, _, rest = s.partition(" ")
            key = key.upper()
            if key == "LUT_1D_SIZE":
                raise ValueError("This is a 1D LUT. A 3D LUT (LUT_3D_SIZE) is required.")
            if key == "LUT_3D_SIZE":
                n = int(rest.split()[0])
            elif key in ("DOMAIN_MIN", "DOMAIN_MAX"):
                vals = [float(x) for x in rest.split()[:3]]
                if len(vals) == 3:
                    (lo if key == "DOMAIN_MIN" else hi)[:] = vals
    if not n:
        raise ValueError("The file is missing the LUT_3D_SIZE line. Is it a .cube file?")
    if n < 2 or n > LUT_MAX:
        raise ValueError("The LUT has %d steps per axis, 2 to %d are possible." % (n, LUT_MAX))
    if len(data) != 3 * n ** 3:
        raise ValueError("The LUT is incomplete: %d instead of %d color values." % (len(data) // 3, n ** 3))
    if any(h - l < 1e-6 for l, h in zip(lo, hi)):
        raise ValueError("The LUT has an invalid value range (DOMAIN_MIN, DOMAIN_MAX).")
    return n, data, lo, hi


def lut_get(i):
    """The parsed LUT (kept in memory as long as the file stays the same) or None."""
    p = lut_file(i)
    if not p:
        return None
    st = os.stat(p)
    sig = (st.st_mtime_ns, st.st_size)
    hit = _LUTS.get(p)
    if not hit or hit[0] != sig:
        try:
            hit = _LUTS[p] = (sig, lut_parse(p))
        except (ValueError, OSError):
            hit = _LUTS[p] = (sig, None)
    return hit[1]


def lut_apply(T, r, g, b):
    """Looks up a color in the LUT, interpolated between the eight neighbors."""
    n, d, lo, hi = T
    pos = []
    for v, l, h in zip((r, g, b), lo, hi):
        x = min(1.0, max(0.0, (v - l) / (h - l))) * (n - 1)
        i = min(n - 2, int(x))
        pos.append((i, x - i))
    (ri, rf), (gi, gf), (bi, bf) = pos
    out = [0.0, 0.0, 0.0]
    for db, wb in ((0, 1 - bf), (1, bf)):
        for dg, wg in ((0, 1 - gf), (1, gf)):
            for dr, wr in ((0, 1 - rf), (1, rf)):
                w = wb * wg * wr
                if w:
                    k = 3 * (((bi + db) * n + gi + dg) * n + ri + dr)
                    out[0] += w * d[k]
                    out[1] += w * d[k + 1]
                    out[2] += w * d[k + 2]
    return out


def look_color(L, r, g, b, T=None):
    """The color math for one pixel (values 0 to 1): custom LUT, contrast curve, desaturation, tinting, keeping one color and
    pulling it toward a target hue, finally split toning (saturation, color shift per tonal range) and output black and white levels."""
    if T:
        q, a = lut_apply(T, r, g, b), L["lutAmt"]
        r, g, b = (min(1.0, max(0.0, v + (x - v) * a)) for v, x in zip((r, g, b), q))
    mx, mn = max(r, g, b), min(r, g, b)
    y0 = 0.299 * r + 0.587 * g + 0.114 * b
    y = min(1.0, max(0.0, (y0 - L["black"]) / max(1e-4, L["white"] - L["black"])))
    y += (y * y * (3 - 2 * y) - y) * L["curve"]
    if L["hard"] > 0:                    # blacks crush, highlights turn hard
        z = min(1.0, max(0.0, (y - 0.10) / 0.62))
        y += (z * z * (3 - 2 * z) - y) * L["hard"]
    k = y / y0 if y0 > 1e-5 else 0.0
    col = [min(1.0, r * k), min(1.0, g * k), min(1.0, b * k)]          # the color with the same curve
    out = [c + (y - c) * L["gray"] for c in col]
    tint = hex_rgb(L["tint"]) if L["tintAmt"] > 0 else None
    if tint:
        ty = max(1e-3, 0.299 * tint[0] + 0.587 * tint[1] + 0.114 * tint[2])
        out = [o + (min(1.0, y * t / ty) - o) * L["tintAmt"] for o, t in zip(out, tint)]
    if L["keep"] and mx - mn > 1e-6:
        d = mx - mn
        h = (((g - b) / d) % 6 if mx == r else (b - r) / d + 2 if mx == g else (r - g) / d + 4) * 60
        dist = min(abs(h - L["hue"]), 360 - abs(h - L["hue"]))
        w = min(1.0, max(0.0, (L["width"] - dist) / (L["width"] / 2))) * min(1.0, max(0.0, (d / (mx + 1e-5) - 0.28) / 0.25)) * min(1.0, max(0.0, (mx - 0.06) / 0.1))
        if w > 0:
            target = hex_rgb(L["target"])
            if target:                   # fixed target hue, lightness from the image, specular highlights stay bright
                kk, sp = min(1.0, mx * L["bright"]), min(1.0, max(0.0, (y - 0.75) / 0.25))
                shine = hex_rgb(L["shine"]) or tuple(t + (1 - t) * 0.5 for t in target)
                keep = [kk * t * (1 - 0.6 * sp) + 0.6 * sp * s for t, s in zip(target, shine)]
            else:
                keep = [min(1.0, c * L["bright"]) for c in col]
            out = [o * (1 - w) + q * w for o, q in zip(out, keep)]
    # Split toning: weights by luminance (shadows (1-y)², midtones 4y(1-y), highlights y²), each with its own color shift
    if L["sat"] != 1 or any(L[k] for k in SPLIT_KEYS):
        yy = 0.2126 * out[0] + 0.7152 * out[1] + 0.0722 * out[2]
        out = [yy + (c - yy) * L["sat"] for c in out]
        ws, wm, wh = (1 - yy) ** 2, 4 * yy * (1 - yy), yy ** 2
        out = [c + ws * L["sh" + ch] + wm * L["mid" + ch] + wh * L["hi" + ch] for c, ch in zip(out, "RGB")]
    out = [min(1.0, max(0.0, c)) for c in out]
    if L["con"] > 0:                     # S-curve per color channel, after tinting (also boosts the colors)
        out = [c - L["con"] * math.sin(2 * math.pi * c) / (2 * math.pi) for c in out]
    if L["lift"] > 0 or L["ceil"] < 1:       # matte blacks, muted whites
        out = [L["lift"] + (L["ceil"] - L["lift"]) * c for c in out]
    return out


LOOK_LUT = 33


def look_key(L):
    sig, p = "", lut_file(L.get("lut")) if L.get("lutAmt", 1) > 0 else None
    if p:                                # a replaced LUT yields a new key
        st = os.stat(p)
        sig = "|%d|%d" % (st.st_mtime_ns, st.st_size)
    return uuid.uuid5(uuid.NAMESPACE_URL, json.dumps({k: L.get(k, d) for k, d in LOOK.items() if k != "pre"}, sort_keys=True) + "|%d" % LOOK_LUT + sig).hex[:16]


def look_cube(L, folder):
    """Writes the look's LUT (once per setting) and returns its path."""
    path = os.path.join(folder, "look_%s.cube" % look_key(L))
    if not os.path.isfile(path):
        n, rows = LOOK_LUT, ["LUT_3D_SIZE %d" % LOOK_LUT]
        T = lut_get(L["lut"]) if L.get("lut") and L.get("lutAmt", 1) > 0 else None
        for b in range(n):
            for g in range(n):
                for r in range(n):
                    rows.append("%.5f %.5f %.5f" % tuple(look_color(L, r / (n - 1.0), g / (n - 1.0), b / (n - 1.0), T)))
        tmp = path + ".%s.part" % uuid.uuid4().hex[:6]
        with open(tmp, "w", encoding="ascii") as fh:
            fh.write("\n".join(rows) + "\n")
        os.replace(tmp, path)
    return path


def look_vignette(strength, folder):
    """The darkened edges as a small grayscale image (PPM, no extra libraries) that the filter chain scales to frame size and multiplies in:
    v = 1 - strength * (x² + y²)^1.2 with x and y from -1 to 1, clamped at the bottom. It thus follows the shape of the frame."""
    path = os.path.join(folder, "look_vig_%d.ppm" % int(round(strength * 1000)))
    if not os.path.isfile(path):
        n, floor, px = 128, max(0.1, 1 - 1.667 * strength), bytearray()
        for y in range(n):
            for x in range(n):
                nx, ny = (x + 0.5) / (n / 2.0) - 1, (y + 0.5) / (n / 2.0) - 1
                px += bytes([int(round(255 * max(floor, 1 - strength * (nx * nx + ny * ny) ** 1.2)))]) * 3
        tmp = path + ".%s.part" % uuid.uuid4().hex[:6]
        with open(tmp, "wb") as fh:
            fh.write(b"P6\n%d %d\n255\n" % (n, n) + bytes(px))
        os.replace(tmp, path)
    return path


_FILTERS = _GRAPH = None


def ff_filter(name):
    """Whether the ffmpeg on the PATH has a filter. Asked once per process."""
    global _FILTERS
    if _FILTERS is None:
        try:
            kw = {"creationflags": 0x08000000} if os.name == "nt" else {}
            out = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True, timeout=30, **kw).stdout
            _FILTERS = {l.split()[1] for l in out.splitlines() if "->" in l and len(l.split()) > 2}
        except (OSError, subprocess.SubprocessError):
            _FILTERS = set()
    return name in _FILTERS


def graph_file(path, ffmpeg="ffmpeg"):
    """Arguments that read a filter graph from a file. The spelling changed with ffmpeg 7, Linux distributions often ship 5 or 6."""
    global _GRAPH
    if _GRAPH is None:
        try:
            kw = {"creationflags": 0x08000000} if os.name == "nt" else {}
            m = re.match(r"ffmpeg version n?(\d+)\.", subprocess.run([ffmpeg, "-version"], capture_output=True, text=True, timeout=30, **kw).stdout)
        except (OSError, subprocess.SubprocessError):
            m = None
        _GRAPH = "-filter_complex_script" if m and int(m.group(1)) < 7 else "-/filter_complex"
    return [_GRAPH, path]


def ffq(path):
    """A file path as a value in an ffmpeg filter chain (Windows: the colon after the drive letter)."""
    return "'" + str(path).replace("\\", "/").replace(":", "\\:") + "'"


ALPHA_PIX = ("rgba", "bgra", "argb", "abgr", "gbrap", "ya8", "ya16", "pal8")


def color_fix(info):
    """Videos without color tagging: otherwise ffmpeg reads them as BT.601 and the preview's browser as BT.709, at every
    size (measured in Chromium 156 with 432x768 to 1080x1920). Returns the filter that adds the missing BT.709
    tagging, or None if nothing is missing. The pixels stay as they are. Without it, the colors shift
    as soon as ffmpeg has to convert the picture (look, mixing with tagged videos)."""
    pix, cs = str((info or {}).get("pix") or ""), str((info or {}).get("cs") or "")
    if not pix.startswith("yuv") or cs not in ("", "unknown", "unspecified"):
        return None
    return "setparams=colorspace=bt709"


def look_filters(L, folder, size, info=None, tag="0"):
    """A look's filter chain as one link of a comma chain (with its own branches, tag makes their names unique).
    Processing happens in true RGB: videos without color tagging count as BT.709 (as in the browser, see color_fix). The chain returns
    the picture in the source's color space, always tagged, so that every later conversion is correct."""
    info = info or {}
    w, h = size
    pix, cs, full = str(info.get("pix") or ""), str(info.get("cs") or ""), info.get("cr") == "pc" or str(info.get("pix") or "").startswith("yuvj")
    rgb = not pix or pix.startswith(("rgb", "bgr", "gbr", "argb", "abgr", "pal", "gray", "ya", "mono"))
    alpha = pix.startswith(ALPHA_PIX) or pix.startswith("yuva")
    fix = color_fix(info)
    matrix = "bt601" if cs in ("smpte170m", "bt470bg") else "bt2020" if cs.startswith("bt2020") else "bt709"
    f = [fix] if fix else []
    f.append("format=gbrp")
    f.append("lut3d=file=%s:interp=tetrahedral" % ffq(look_cube(L, folder)))
    if L["glow"] > 0:                   # softly add up highlights above 70 percent
        e = "'clip((val-178.5)*%s,0,255)'" % num(L["glow"] * 255 / 76.5)
        f.append("split[lka%s][lkb%s];[lkb%s]colorchannelmixer=.299:.587:.114:0:.299:.587:.114:0:.299:.587:.114:0,lutrgb=r=%s:g=%s:b=%s,gblur=sigma=%s[lkg%s];[lka%s][lkg%s]blend=all_mode=addition"
                 % (tag, tag, tag, e, e, e, num(max(0.6, 0.0055 * min(w, h))), tag, tag, tag))
    if L["vignette"] > 0:
        f[-1] += "[lkp%s];movie=filename=%s,scale=%d:%d:flags=bilinear,format=gbrp[lkv%s];[lkp%s][lkv%s]blend=all_mode=multiply" % (tag, ffq(look_vignette(L["vignette"], folder)), w, h, tag, tag, tag)
    grain = "noise=c0s=%d:c0f=t" % int(round(L["grain"] * 40)) if L["grain"] > 0 and round(L["grain"] * 40) >= 1 else None
    if rgb:
        if grain:
            f += ["scale=out_color_matrix=bt709:out_range=pc", "format=yuv444p", grain, "format=gbrp"]
    else:
        f += ["scale=out_color_matrix=%s:out_range=%s" % (matrix, "pc" if full else "tv"), "format=yuv444p"] + ([grain] if grain else [])
    chain = ",".join(f)
    if alpha:                           # transparency stays as it is. Without a fixed format, a scale filter in front of this may drop the alpha plane
        chain = "format=%s," % ("rgba" if rgb else pix) + "split[lkc%s][lkx%s];[lkx%s]alphaextract[lkm%s];[lkc%s]%s[lkd%s];[lkd%s][lkm%s]alphamerge" % (tag, tag, tag, tag, tag, chain, tag, tag, tag)
    return chain


def look_argv(ffmpeg, src, out, L, folder, info, max_side=0, at=None):
    """ffmpeg call that rewrites a file with the look: a video (audio is copied), an image, or with at a still frame from a video."""
    w, h = int(info.get("w") or 0) or 1280, int(info.get("h") or 0) or 720
    pre = []
    if max_side and max(w, h) > max_side:
        k = max_side / float(max(w, h))
        w, h = max(2, int(round(w * k / 2)) * 2), max(2, int(round(h * k / 2)) * 2)
        pre = ["scale=%d:%d:flags=bicubic" % (w, h)]
    vf = ",".join(pre + [look_filters(L, folder, (w, h), info)]) if L else ",".join(pre) or "null"
    still = at is not None or not info.get("dur")
    argv = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error"] + (["-ss", num(at)] if at is not None else []) + ["-i", src, "-filter_complex", "[0:v:0]" + vf + "[lkout]", "-map", "[lkout]"]
    if still:
        return argv + ["-frames:v", "1"] + (["-q:v", "3"] if out.lower().endswith((".jpg", ".jpeg")) else []) + [out]
    webm = out.lower().endswith(".webm")
    return argv + ["-map", "0:a:0?", "-c:a", "copy"] + (["-c:v", "libvpx-vp9", "-crf", "24", "-b:v", "0"] if webm else ["-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]) + [out]


def eq_of(c):
    """Validated equalizer values (gain per band, high pass, low pass) or None if it is off or has no effect."""
    e = c.get("eq")
    if not isinstance(e, dict) or e.get("on") is False:
        return None
    try:
        gains = [max(-24.0, min(24.0, float(x or 0))) for x in (list(e.get("g") or []) + [0] * len(EQ_BANDS))[:len(EQ_BANDS)]]
        lo, hi = float(e.get("lo") or 0), float(e.get("hi") or 0)
    except (TypeError, ValueError):
        return None
    lo, hi = (max(20.0, min(2000.0, lo)) if lo > 0 else 0.0), (max(200.0, min(20000.0, hi)) if hi > 0 else 0.0)
    if not lo and not hi and not any(abs(x) > 0.05 for x in gains):
        return None
    return gains, lo, hi


def pitch_filters(c):
    """Transposes without changing the tempo. The rubberband filter sounds best. Builds without it (plain Homebrew ffmpeg, for example)
    play the audio faster or slower and stretch it back with atempo, which can be heard on large steps."""
    semi = pitch_of(c)
    if not semi:
        return []
    r = 2 ** (semi / 12.0)
    if ff_filter("rubberband"):
        return ["rubberband=pitch=%.6f:pitchq=quality" % r]
    return ["aresample=48000", "asetrate=%d" % round(48000 * r), "aresample=48000", "atempo=%.6f" % (1 / r)]


def eq_filters(c):
    e = eq_of(c)
    if not e:
        return []
    gains, lo, hi = e
    f = ["highpass=f=%s:t=q:w=0.7071" % num(lo)] * 2 if lo else []
    f += ["equalizer=f=%d:t=q:w=%s:g=%s" % (hz, num(EQ_Q), num(x)) for hz, x in zip(EQ_BANDS, gains) if abs(x) > 0.05]
    return f + (["lowpass=f=%s:t=q:w=0.7071" % num(hi)] * 2 if hi else [])


def clip_name(c):
    return (c.get("title") if c["type"] == "scene" else c.get("name")) or (c.get("src") or {}).get("name") or "Audio"


def stems_apply(doc, c, files):
    """Place split stems as separate audio clips at the same position, the clip itself is muted. files: {speech|music|effects: file}."""
    src, made = c.get("src") or {}, []
    for key, label in STEMS:
        f = files.get(key)
        if not f:
            continue
        cid, k = "%s-%s" % (c["id"], key), 1
        while clip_by_or_none(doc, cid):
            k += 1
            cid = "%s-%s%d" % (c["id"], key, k)
        n = {"id": cid, "type": "audio", "name": "%s · %s" % (clip_name(c), label), "start": c["start"], "dur": c["dur"],
             "src": {"name": f.get("name"), "token": f.get("token"), "url": f.get("url"), "type": "audio", "dur": f.get("dur") or src.get("dur"), "w": None, "h": None, "audio": True}}
        for a in ("off", "speed", "vol", "afIn", "afOut", "pitch"):
            if c.get(a) is not None:
                n[a] = c[a]
        if isinstance(c.get("eq"), dict):
            n["eq"] = copy.deepcopy(c["eq"])
        n["track"] = pick_track(doc, "audio", n["start"], n["dur"])["id"]
        doc["clips"].append(n)
        made.append(n)
    if made:
        c["mute"] = True
    return made


def clip_by_or_none(doc, cid):
    return next((c for c in doc["clips"] if c["id"] == cid), None)


def main_file(job, kind):
    files = [f for f in job.get("files") or [] if f.get("type") == kind]
    return files[0] if files else None


def set_src(doc, c, f, job=None):
    """Put a result into the clip. Scenes and music take on the actual length, the rest of the track moves along."""
    c["src"] = {k: f.get(k) for k in ("name", "token", "url", "type", "dur", "w", "h", "audio")}
    gen = c.get("gen")
    if gen is not None and job:
        takes = [t for t in gen.get("takes") or [] if t.get("job") != job]
        gen["takes"] = (takes + [{"job": job, "file": c["src"]}])[-12:]
    if f.get("type") in ("video", "audio") and f.get("dur"):
        old, new = c["dur"], r3(float(f["dur"]) / g(c, "speed"))
        c["off"] = 0.0
        if abs(new - old) > 0.02:
            if new > old or c["type"] == "scene":
                grow(doc, c, new)
            c["dur"] = new
    return c


def check_media(ctype, f):
    if ctype == "text":
        raise ValueError("A title has no media file.")
    want = {"scene": "video"}.get(ctype, ctype)
    if f["type"] != want and not (ctype == "audio" and f["type"] == "video" and f.get("audio")):
        raise ValueError("%s is not a suitable media file for a %s clip." % (f["name"], ctype))


def replace_src(c, f):
    """Another file for a clip. It keeps its place, its length and its excerpt as far as the new file reaches, and the file joins the earlier versions, so a
    clip that is generated again later does not lose it. Same logic in studio.js (gReplace)."""
    check_media(c["type"], f)
    if (c.get("gen") or {}).get("status") in ("running", "waiting"):
        raise ValueError("This clip is being generated and gets its file from there. Wait until it is done, or cancel the job first.")
    old = c.get("src") or {}
    if c["type"] != "scene" and c.get("name") in (None, "", old.get("name")):
        c["name"] = f["name"]
    c["src"] = f
    c.pop("stems", None)
    if c.get("gen") is not None:
        c["gen"]["takes"] = ([t for t in c["gen"].get("takes") or [] if (t.get("file") or {}).get("token") != f["token"]] + [{"job": "drop:" + f["token"], "file": f}])[-12:]
    if f["type"] in ("video", "audio") and f.get("dur"):
        speed = max(0.1, float(g(c, "speed")))
        have, off = float(f["dur"]) / speed, float(g(c, "off")) if old else 0.0
        if off / speed + c["dur"] > have + 0.02:
            off = max(0.0, (have - c["dur"]) * speed)
        c["off"] = r3(off)
        c["dur"] = r3(min(c["dur"], max(0.05, have - off / speed)))


def settle(doc, get_job):
    """Apply finished jobs to the clips. Same logic in studio.js: whoever comes first writes it, the result is the same."""
    changed = False
    for c in list(doc["clips"]):
        s = c.get("stems")
        if isinstance(s, dict) and s.get("status") == "running" and s.get("job"):       # split stems: three new audio clips, the clip is muted
            j = get_job(s["job"])
            if j is None:
                s["status"], s["error"] = "error", "The job no longer exists."
            elif j["status"] == "done":
                names, files = (j.get("ext") or {}).get("stems") or {}, {f.get("name"): f for f in j.get("files") or []}
                got = {k: files[n] for k, n in names.items() if n in files}
                if got and stems_apply(doc, c, got):
                    s["status"], s["error"] = "done", None
                else:
                    s["status"], s["error"] = "error", "The job did not deliver any stems."
            elif j["status"] in ("error", "canceled"):
                s["status"], s["error"] = "error", (j.get("error") or "Canceled.")[:400]
            if s["status"] != "running":
                changed = True
        gen = c.get("gen")
        if not gen:
            continue
        slots = [("main", gen)] + [(k, v) for k, v in (c.get("refs") or {}).items() if isinstance(v, dict)]
        for slot, s in slots:
            if s.get("status") != "running" or not s.get("job"):
                continue
            j = get_job(s["job"])
            if j is None:
                s["status"], s["error"] = "error", "The job no longer exists."
            elif j["status"] == "done":
                f = main_file(j, GEN_KIND.get(gen.get("mode"), "video") if slot == "main" else "image")
                if not f:
                    s["status"], s["error"] = "error", "The job did not deliver a matching file."
                elif slot == "main":
                    set_src(doc, c, f, j["id"])
                    s["status"], s["error"] = "done", None
                else:
                    gen.setdefault("params", {})[slot] = [f]
                    s["status"], s["error"] = "done", None
            elif j["status"] in ("error", "canceled"):
                s["status"], s["error"] = "error", (j.get("error") or "Canceled.")[:400]
            else:
                continue
            changed = True
    for m in doc.get("cast") or []:
        s = m.get("gen") or {}
        if s.get("status") != "running" or not s.get("job"):
            continue
        j = get_job(s["job"])
        if j is None:
            s["status"], s["error"] = "error", "The job no longer exists."
        elif j["status"] == "done":
            f = main_file(j, "image")
            if f:
                m["file"] = {k: f.get(k) for k in FILE_KEYS}
                s["status"], s["error"] = "done", None
            else:
                s["status"], s["error"] = "error", "The job did not deliver an image."
        elif j["status"] in ("error", "canceled"):
            s["status"], s["error"] = "error", (j.get("error") or "Canceled.")[:400]
        else:
            continue
        changed = True
    if changed:
        tidy(doc)
    return changed


# ---------------------------------------------------------------- editing operations (API)

def deep(dst, src):
    for k, v in src.items():
        if isinstance(v, dict) and isinstance(dst.get(k), dict):
            deep(dst[k], v)
        else:
            dst[k] = v
    return dst


def default_model(kind):
    """The model for scenes, images and music that name none (video, image, edit, music). The server replaces this with a choice from what is installed."""
    return {"video": "ltx", "music": "yue2"}.get(kind, "klein")


def scene_params(doc, o, entry):
    p = {"prompt": str(o.get("prompt") or "").strip(), "model": o.get("model") or default_model("video"), "seconds": int(round(float(o.get("seconds") or o.get("dur") or 5))), "aspect": aspect_of(doc)}
    deep(p, o.get("params") or {})
    for k in ("first", "last"):
        if o.get(k):
            p[k] = [entry(o[k])]
    if o.get("refs"):
        p["refs"] = [entry(t) for t in o["refs"]]
    if o.get("cast"):       # only has an effect with the h3-ref model, the other video models do not accept reference images
        p["_cast"] = cast_ids(doc, o["cast"])
    return p


def image_params(doc, o, entry):
    """o: prompt as text or an object with prompt, model and other form values."""
    o = {"prompt": o} if isinstance(o, str) else dict(o)
    refs, cast = o.pop("refs", None), o.pop("cast", None)
    p = {"prompt": str(o.pop("prompt", "")).strip(), "model": o.pop("model", None) or default_model("edit" if refs or cast else "image"), "aspect": aspect_of(doc)}
    deep(p, o)
    if refs:
        p["refs"] = [entry(t) for t in refs]
    if cast:
        p["_cast"] = cast_ids(doc, cast)
    return p


def apply_ops(doc, ops, entry):
    """Runs editing operations. entry(token) returns the file entry with length and size.
    Returns (results, generation requests); the server starts the requests as jobs."""
    out, todo = [], []
    for o in ops:
        op = o.get("op")
        if op == "project":
            if o.get("name"):
                doc["name"] = str(o["name"])[:80]
            if o.get("format"):
                if o["format"] not in FORMATS:
                    raise ValueError("Unknown format: %s (available: %s)" % (o["format"], ", ".join(FORMATS)))
                doc["width"], doc["height"] = FORMATS[o["format"]]
            for k, lo, hi in (("width", 128, 4096), ("height", 128, 4096), ("fps", 12, 60)):
                if o.get(k):
                    doc[k] = int(min(hi, max(lo, int(o[k]))))
            if "look" in o:                 # look for all image clips that do not have their own; None or {"off": true} removes it
                set_look(doc, o["look"], project=True)
            out.append({"ok": True})
        elif op == "add_track":
            if o.get("kind") not in ("video", "audio"):
                raise ValueError("A track needs kind video or audio.")
            out.append({"id": add_track(doc, o["kind"], o.get("name"), o.get("index"))["id"]})
        elif op == "update_track":
            t = track_by(doc, o["id"])
            t.update({k: v for k, v in (o.get("set") or {}).items() if k in ("name", "mute", "hidden")})
            out.append({"ok": True})
        elif op == "remove_track":
            track_by(doc, o["id"])
            doc["clips"] = [c for c in doc["clips"] if c["track"] != o["id"]]
            doc["tracks"] = [t for t in doc["tracks"] if t["id"] != o["id"]]
            out.append({"ok": True})
        elif op == "add_clip":
            ctype = o.get("type")
            if ctype not in VISUAL + ("audio",):
                raise ValueError("Unknown clip type: %s" % ctype)
            c = {"id": nid(), "type": ctype}
            src = entry(o["file"]) if o.get("file") else None
            if src:
                check_media(ctype, src)
                c["src"] = src
                c["name"] = o.get("name") or src["name"]
            dur = o.get("dur") or o.get("seconds")
            if ctype == "scene":
                c["title"] = str(o.get("title") or "Scene")[:80]
                c["fit"] = "cover"        # generated videos differ slightly from the project format (edges divisible by 32): show without borders
                c["gen"] = {"mode": "video", "params": scene_params(doc, o, entry), "status": "", "job": None, "takes": []}
                refs = {}
                for k in ("first", "last"):
                    if o.get(k + "_image"):
                        refs[k] = {"params": image_params(doc, o[k + "_image"], entry), "status": "", "job": None}
                if refs:
                    c["refs"] = refs
                dur = dur or c["gen"]["params"]["seconds"]
            elif ctype == "audio" and o.get("music"):
                m = dict(o["music"])
                c["gen"] = {"mode": "music", "params": deep({"prompt": "", "model": default_model("music"), "seconds": 120}, m), "status": "", "job": None, "takes": []}
                c["name"] = o.get("name") or "Music"
                dur = dur or float(c["gen"]["params"].get("seconds") or 120)
            elif ctype == "audio" and o.get("speech"):         # speech clip: {"prompt": text, "voices": [name or ID of a voice], ...} or just the text
                m = {"prompt": o["speech"]} if isinstance(o["speech"], str) else dict(o["speech"])
                if m.get("text") and not m.get("prompt"):
                    m["prompt"] = m.pop("text")
                if m.get("voice") and not m.get("voices"):
                    m["voices"] = [m.pop("voice")]
                c["gen"] = {"mode": "speech", "params": deep({"prompt": ""}, m), "status": "", "job": None, "takes": []}
                c["name"] = o.get("name") or "Speech"
                dur = dur or max(2.0, round(len(str(m.get("prompt") or "")) / 14.0, 1))
            elif ctype == "image" and o.get("image"):
                c["gen"] = {"mode": "image", "params": image_params(doc, o["image"], entry), "status": "", "job": None, "takes": []}
                c["name"] = o.get("name") or "Image"
            elif ctype == "text":
                t = o.get("text")
                c["text"] = deep(dict(TEXT), {"content": t} if isinstance(t, str) else (t or {}))
            elif not src:
                raise ValueError("Clips of type %s need a file (file) or a generation job." % ctype)
            if not dur:
                dur = (src or {}).get("dur") if ctype in ("video", "audio") else 5.0
            c["dur"] = r3(max(0.1, float(dur or 5.0)))
            if src and ctype in ("video", "audio") and src.get("dur"):
                c["dur"] = r3(min(c["dur"], float(src["dur"]) - float(o.get("off") or 0)))
            start = o.get("start")
            line = ctype in ("scene", "video") or (ctype == "image" and o.get("line"))        # lines up behind the last scene on the main track
            t = pick_track(doc, "scene" if line else ctype, start, c["dur"], o.get("track"), gen=bool(c.get("gen")) and c["gen"].get("mode") != "speech")
            c["track"] = t["id"]
            c["start"] = r3(track_end(doc, t["id"]) if start is None and line else free_start(doc, t["id"], float(start or 0), c["dur"]))
            deep(c, {k: v for k, v in o.items() if k in DEF or k in ("in", "out", "fx")})
            if isinstance(o.get("eq"), dict):       # equalizer as a whole: {"on", "g": [10 gains in dB], "lo", "hi"}
                c["eq"] = {"on": o["eq"].get("on") is not False, "g": [float(x or 0) for x in (list(o["eq"].get("g") or []) + [0] * 10)[:10]],
                           "lo": float(o["eq"].get("lo") or 0), "hi": float(o["eq"].get("hi") or 0), "preset": str(o["eq"].get("preset") or "")[:20]}
            elif "eq" in o and not o["eq"]:
                c.pop("eq", None)
            if "look" in o:
                set_look(c, o["look"])
            doc["clips"].append(c)
            out.append({"id": c["id"], "track": c["track"], "start": c["start"], "dur": c["dur"]})
        elif op == "update_clip":
            c = clip_by(doc, o["id"])
            s = dict(o.get("set") or {})
            if "track" in s:
                if track_by(doc, s["track"])["kind"] != kind_of(c["type"]):
                    raise ValueError("The clip does not fit on this track.")
            files = o.get("files") or {}
            if c.get("gen") is not None:
                for k, v in files.items():
                    c["gen"].setdefault("params", {})[k] = [entry(t) for t in (v if isinstance(v, list) else [v])] if v else []
                for k in ("prompt", "model", "seconds"):
                    if k in s:
                        c["gen"].setdefault("params", {})[k] = s.pop(k)
            if o.get("file"):
                replace_src(c, entry(o["file"]))
            for slot, names in (o.get("cast") or {}).items():       # {"main": [...], "first": [...], "last": [...]}
                t = c.get("gen") if slot == "main" else (c.get("refs") or {}).get(slot)
                if t is None:
                    raise ValueError("Nothing is planned for “%s” on this clip." % slot)
                t.setdefault("params", {})["_cast"] = cast_ids(doc, names or [])
            if isinstance(s.get("text"), str):
                s["text"] = {"content": s["text"]}
            if "look" in s or "look" in o:      # as a whole: values, {"preset": name}, {"off": true} (none) or None (like the project)
                set_look(c, s.pop("look") if "look" in s else o["look"])
            deep(c, s)
            if c.get("gen") and not c.get("src") and "seconds" in (o.get("set") or {}) and c["type"] == "scene":
                grow(doc, c, r3(float(c["gen"]["params"]["seconds"])))
            out.append({"ok": True})
        elif op == "remove_clip":
            c = clip_by(doc, o["id"])
            doc["clips"].remove(c)
            if o.get("ripple"):
                close_gap(doc, c)
            out.append({"ok": True})
        elif op == "split_clip":
            out.append({"id": split(doc, o["id"], float(o["at"]))["id"]})
        elif op == "crossfade":
            c = clip_by(doc, o["id"])
            d = float(o.get("dur") or 0.5)
            prev = max((x for x in doc["clips"] if x["track"] == c["track"] and x["id"] != c["id"] and x["start"] <= c["start"]), key=lambda x: x["start"], default=None)
            if not prev:
                raise ValueError("There is no preceding clip to crossfade from.")
            d = min(d, prev["dur"] / 2, c["dur"] / 2)
            delta = (prev["start"] + prev["dur"] - d) - c["start"]
            ripple(doc, c["track"], c["start"], delta, ignore=(prev["id"],))
            c["xf"], c["in"] = r3(d), {"type": o.get("type") or "fade", "dur": r3(d)}
            c["afIn"], prev["afOut"] = r3(d), r3(d)
            out.append({"ok": True})
        elif op == "add_cast":
            name = str(o.get("name") or "").strip()[:60]
            if not name:
                raise ValueError("A cast entry needs a name.")
            if any(str(m.get("name", "")).strip().lower() == name.lower() for m in doc.setdefault("cast", [])):
                raise ValueError("“%s” is already in the cast." % name)
            kind = o.get("kind") or "person"
            if kind not in CAST_KINDS:
                raise ValueError("Unknown kind: %s (available: %s)" % (kind, ", ".join(CAST_KINDS)))
            m = {"id": nid("k"), "name": name, "kind": kind, "file": None, "gen": {"params": {}, "status": "", "job": None}}
            if o.get("file"):
                f = entry(o["file"])
                if f["type"] != "image":
                    raise ValueError("%s is not an image." % f["name"])
                m["file"] = {k: f.get(k) for k in FILE_KEYS}
            if o.get("image"):
                m["gen"]["params"] = image_params(doc, dict({"aspect": "1:1", "_fmt": True}, **({"prompt": o["image"]} if isinstance(o["image"], str) else o["image"])), entry)
            doc["cast"].append(m)
            out.append({"id": m["id"]})
        elif op == "update_cast":
            m = cast_by(doc, o.get("id") or o.get("name"))
            s = o.get("set") or {}
            if s.get("name"):
                m["name"] = str(s["name"]).strip()[:60]
            if s.get("kind"):
                if s["kind"] not in CAST_KINDS:
                    raise ValueError("Unknown kind: %s" % s["kind"])
                m["kind"] = s["kind"]
            if "file" in o:
                f = entry(o["file"]) if o["file"] else None
                if f and f["type"] != "image":
                    raise ValueError("%s is not an image." % f["name"])
                m["file"] = f and {k: f.get(k) for k in FILE_KEYS}
            if o.get("image"):
                old = (m.get("gen") or {}).get("params") or {}
                m.setdefault("gen", {"status": "", "job": None})["params"] = image_params(doc, dict({"aspect": old.get("aspect") or "1:1", "_fmt": True}, **({"prompt": o["image"]} if isinstance(o["image"], str) else o["image"])), entry)
            out.append({"ok": True})
        elif op == "remove_cast":
            m = cast_by(doc, o.get("id") or o.get("name"))
            doc["cast"].remove(m)
            out.append({"ok": True})
        elif op in ("generate", "generate_all"):
            todo.append(o)
            out.append({"queued": True})
        else:
            raise ValueError("Unknown operation: %s" % op)
        tidy(doc)
    return out, todo


def split(doc, cid, at):
    c = clip_by(doc, cid)
    if not (c["start"] + 0.05 < at < c["start"] + c["dur"] - 0.05):
        raise ValueError("The cut point is not inside the clip.")
    b = copy.deepcopy(c)
    b["id"] = nid()
    cut = at - c["start"]
    b["start"], b["dur"], b["off"] = r3(at), r3(c["dur"] - cut), r3(g(c, "off") + cut * g(c, "speed"))
    c["dur"] = r3(cut)
    b["xf"], b["afIn"], c["afOut"] = 0.0, 0.0, 0.0
    b.pop("in", None)
    c.pop("out", None)
    if b.get("gen") is not None:
        if b.get("src"):        # the back part of a finished scene is an ordinary video clip from now on
            b.pop("gen", None)
            b.pop("refs", None)
            b["type"] = "video" if b["type"] == "scene" else b["type"]
            b["name"] = b.pop("title", None) or b.get("name")
        else:
            b["gen"] = dict(b["gen"], job=None, status="", takes=[])
            for r in (b.get("refs") or {}).values():
                r.update(job=None, status="")
    doc["clips"].append(b)
    return b


def generation_plan(doc, o):
    """Which jobs a generation request triggers: list of (clip, slot). Images first, then the scene's video."""
    plan = []
    if o["op"] == "generate" and o.get("cast"):
        m = cast_by(doc, o["cast"])
        if not ((m.get("gen") or {}).get("params") or {}).get("prompt") and not o.get("params"):
            raise ValueError("No image is described for “%s”." % m["name"])
        return [(m, "cast")]
    if o["op"] == "generate":
        c = clip_by(doc, o["id"])
        if c.get("gen") is None:
            raise ValueError("This clip is not generated.")
        slot = o.get("slot") or "main"
        if slot != "main" and slot not in (c.get("refs") or {}):
            raise ValueError("No image is planned for “%s” on this clip." % slot)
        return [(c, slot)]
    only = set(o.get("only") or ("cast", "first", "last", "main"))
    for m in doc.get("cast") or []:      # the cast first: scene images that use it wait for it
        s = m.get("gen") or {}
        if "cast" in only and not m.get("file") and s.get("status") not in ("running", "waiting") and (s.get("params") or {}).get("prompt"):
            plan.append((m, "cast"))
    for c in sorted(doc["clips"], key=lambda c: c["start"]):
        gen = c.get("gen")
        if gen is None:
            continue
        for k, r in (c.get("refs") or {}).items():
            if k in only and r.get("status") not in ("running", "waiting") and not (gen.get("params") or {}).get(k) and (r.get("params") or {}).get("prompt"):
                plan.append((c, k))
        if "main" in only and not c.get("src") and gen.get("status") not in ("running", "waiting") and (gen.get("params") or {}).get("prompt"):
            plan.append((c, "main"))
    return plan


# ---------------------------------------------------------------- text as image

FONTS = {"Arial": ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"), "Impact": ("impact.ttf",) * 4, "Georgia": ("georgia.ttf", "georgiab.ttf", "georgiai.ttf", "georgiaz.ttf"),
         "Times New Roman": ("times.ttf", "timesbd.ttf", "timesi.ttf", "timesbi.ttf"), "Courier New": ("cour.ttf", "courbd.ttf", "couri.ttf", "courbi.ttf"),
         "Verdana": ("verdana.ttf", "verdanab.ttf", "verdanai.ttf", "verdanaz.ttf"), "Trebuchet MS": ("trebuc.ttf", "trebucbd.ttf", "trebucit.ttf", "trebucbi.ttf"),
         "Comic Sans MS": ("comic.ttf", "comicbd.ttf", "comici.ttf", "comicz.ttf")}
HOUSE = {"Unbounded": ("unbounded.woff2", 400, 800), "Onest": ("onest.woff2", 400, 700), "JetBrains Mono": ("jetbrains-mono.woff2", 400, 700)}
FONT_DIRS = ([os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")] if os.name == "nt" else
             ["/System/Library/Fonts/Supplemental", "/System/Library/Fonts", "/Library/Fonts", os.path.expanduser("~/Library/Fonts"),
              "/usr/share/fonts", "/usr/local/share/fonts", os.path.expanduser("~/.local/share/fonts"), os.path.expanduser("~/.fonts")])
# The four files per family are named as on Windows (regular, bold, italic, bold italic). Other systems use other names for the same font,
# and Linux usually has a free font with the same widths instead.
FONT_ALIASES = {"arial": ("Arial", "LiberationSans", "Arimo", "DejaVuSans"), "georgia": ("Georgia", "Gelasio", "LiberationSerif", "DejaVuSerif"),
                "impact": ("Impact", "Anton", "LeagueGothic"), "times": ("Times New Roman", "LiberationSerif", "Tinos"), "cour": ("Courier New", "LiberationMono", "Cousine"),
                "verdana": ("Verdana", "DejaVuSans"), "trebuc": ("Trebuchet MS", "FiraSans", "DejaVuSans"), "comic": ("Comic Sans MS", "ComicNeue")}
FONT_STYLES = (("", "Regular", "-Regular"), (" Bold", "-Bold"), (" Italic", "-Italic", "-Oblique"), (" Bold Italic", "-BoldItalic", "-BoldOblique"))
_FONT_INDEX = None


def font_file(fn, style):
    """Path of an installed system font for a Windows file name, or None. style: 0 regular, 1 bold, 2 italic, 3 bold italic."""
    global _FONT_INDEX
    if _FONT_INDEX is None:
        _FONT_INDEX = {}
        for d in FONT_DIRS:
            for root, _, names in os.walk(d):
                for n in names:
                    if n.lower().endswith((".ttf", ".otf")):
                        _FONT_INDEX.setdefault(n.lower().replace(" ", ""), os.path.join(root, n))
    if fn.lower() in _FONT_INDEX:
        return _FONT_INDEX[fn.lower()]
    base = next((k for k in FONT_ALIASES if fn.lower().startswith(k)), None)
    for name in FONT_ALIASES.get(base, ()):
        for st in (style, 0):
            for tail in FONT_STYLES[st]:
                for ext in (".ttf", ".otf"):
                    hit = _FONT_INDEX.get((name + tail + ext).lower().replace(" ", ""))
                    if hit:
                        return hit
    return None

BASE_FONTS = list(HOUSE) + list(FONTS)          # built in, cannot be deleted
FONT_EXT = (".ttf", ".otf", ".woff", ".woff2")
FONT_HOME = None                                # folder of custom fonts; the server sets it
CUSTOM = []                                     # custom fonts, one entry per file {id, family, bold, italic, file, var}; the server maintains the list


def font_family_clean(name):
    """Family name as it appears in the picker. Without characters that cause trouble in CSS or paths."""
    return " ".join(re.sub(r"[^\w .,&+()-]", "", str(name or ""), flags=re.UNICODE).split())[:60]


def font_inspect(path, fallback=""):
    """Reads family and style from a font file: {family, bold, italic, var}. ValueError if the file is not a readable font.
    Regular, Bold, Italic and Bold Italic of a family belong together (the Bold and Italic toggles pick the file).
    Every other style (Light, Black, ...) becomes its own family, for example "Montserrat Black"."""
    from PIL import ImageFont
    try:
        f = ImageFont.truetype(path, 40)
        f.getlength("Ag")
        fam, style = f.getname()
    except Exception:
        raise ValueError("The file is not a readable font (TTF, OTF, WOFF or WOFF2).")
    fam, style = font_family_clean(fam) or font_family_clean(fallback) or "Font", " ".join(str(style or "Regular").split())
    italic = bool(re.search(r"(?i)italic|oblique|kursiv", style))
    rest = " ".join(re.sub(r"(?i)italic|oblique|kursiv", " ", style).split())
    bold = rest.lower() in ("bold", "fett")
    if rest.lower() not in ("", "regular", "normal", "roman", "book", "standard", "bold", "fett") and not fam.lower().endswith(rest.lower()):
        fam = font_family_clean(fam + " " + rest)
    var = None
    try:
        for i, ax in enumerate(f.get_variation_axes()):        # raises OSError if the font is not variable
            nm = ax.get("name")
            nm = nm.decode("latin-1", "ignore") if isinstance(nm, bytes) else str(nm or "")
            lo, hi = float(ax["minimum"]), float(ax["maximum"])
            if ("weight" in nm.lower() or nm.lower() == "wght") and 1 <= lo < hi <= 1000 and hi >= 100:      # only axes in CSS weights (100 to 900), old formats count differently
                var = [int(lo), int(hi), i]
                bold = False
    except Exception:
        pass
    return {"family": fam, "bold": bold, "italic": italic, "var": var}


def custom_font(name, px, bold, italic):
    """Load a custom font. Style is chosen as in the browser without synthetic bold or italic: first italic or not, then bold or not, else whatever is there."""
    from PIL import ImageFont
    fam = [e for e in CUSTOM if e.get("family") == name]
    if not fam or not FONT_HOME:
        return None
    pool = [e for e in fam if bool(e.get("italic")) == bool(italic)] or fam
    e = next((x for x in pool if bool(x.get("bold")) == bool(bold) and not x.get("var")), None) or next((x for x in pool if x.get("var")), None) or pool[0]
    try:
        f = ImageFont.truetype(os.path.join(FONT_HOME, e["file"]), px)
    except Exception:
        return None
    if e.get("var"):
        lo, hi, i = e["var"]
        try:
            vals = [a["default"] for a in f.get_variation_axes()]
            vals[i] = max(lo, min(hi, 700 if bold else 400))
            f.set_variation_by_axes(vals)
        except Exception:
            pass
    return f


def load_font(name, px, bold, italic, static_dir):
    from PIL import ImageFont
    own = None if name in BASE_FONTS else custom_font(name, px, bold, italic)
    if own:
        return own
    if name in HOUSE:
        fn, normal, heavy = HOUSE[name]
        f = ImageFont.truetype(os.path.join(static_dir, "fonts", fn), px)
        try:
            f.set_variation_by_axes([heavy if bold else normal])
        except Exception:
            pass
        return f
    files = FONTS.get(name, FONTS["Arial"])
    style = (1 if bold else 0) + (2 if italic else 0)
    path = font_file(files[style], style)
    if path:
        return ImageFont.truetype(path, px)
    return ImageFont.truetype(os.path.join(static_dir, "fonts", "onest.woff2"), px)


def rgba(hexcol, alpha=1.0):
    h = str(hexcol or "#ffffff").lstrip("#")
    h = "".join(ch * 2 for ch in h) if len(h) == 3 else h
    try:
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) + (int(round(255 * max(0.0, min(1.0, alpha)))),)
    except ValueError:
        return (255, 255, 255, int(round(255 * alpha)))


def render_text(text, H, path, static_dir):
    """Draws a text clip as a transparent PNG. Sizes are fractions of the frame height H. Lines break only at line ends."""
    from PIL import Image, ImageDraw, ImageFilter
    t = dict(TEXT, **(text or {}))
    px = max(6, int(round(float(t["size"]) * H)))
    font = load_font(t["font"], px, t.get("bold"), t.get("italic"), static_dir)
    lines = str(t.get("content") or " ").replace("\r", "").split("\n")
    sw = int(round(float(t.get("strokeW") or 0) * px))
    lh = int(round(px * float(t.get("spacing") or 1.15)))
    widths = [font.getlength(l) for l in lines]
    tw, th = int(math.ceil(max(widths + [1]))), lh * len(lines)
    padx, pady = int(round(px * 0.35)), int(round(px * 0.18))
    sh = float(t.get("shadow") or 0)
    blur = int(round(px * 0.12 * sh))
    m = sw + blur * 3 + 4                                  # margin for outline and shadow
    W2, H2 = tw + 2 * padx + 2 * m, th + 2 * pady + 2 * m
    img = Image.new("RGBA", (W2, H2), (0, 0, 0, 0))
    if float(t.get("bgOp") or 0) > 0:
        ImageDraw.Draw(img).rounded_rectangle([m, m, W2 - m, H2 - m], radius=int(px * 0.18), fill=rgba(t.get("bg"), float(t["bgOp"])))

    def draw(layer, fill, stroke=None, dx=0, dy=0):
        d = ImageDraw.Draw(layer)
        asc, desc = font.getmetrics()
        for i, l in enumerate(lines):
            x = m + padx + {"left": 0, "right": tw - widths[i]}.get(t.get("align"), (tw - widths[i]) / 2)
            y = m + pady + i * lh + (lh - (asc + desc)) / 2               # as in the browser: the text sits centered in its line
            d.text((x + dx, y + dy), l, font=font, fill=fill, stroke_width=sw if stroke else 0, stroke_fill=stroke)

    if sh > 0:
        s = Image.new("RGBA", (W2, H2), (0, 0, 0, 0))
        draw(s, (0, 0, 0, int(200 * min(1.0, sh))), stroke=(0, 0, 0, int(200 * min(1.0, sh))) if sw else None, dy=px * 0.04)
        img = Image.alpha_composite(img, s.filter(ImageFilter.GaussianBlur(max(1, blur))))
    top = Image.new("RGBA", (W2, H2), (0, 0, 0, 0))
    draw(top, rgba(t.get("color")), stroke=rgba(t.get("stroke")) if sw else None)
    Image.alpha_composite(img, top).save(path)
    return W2, H2


# ---------------------------------------------------------------- export with ffmpeg

def num(v):
    return ("%.6f" % float(v)).rstrip("0").rstrip(".") or "0"


def anim_of(c, key):
    a = c.get(key) or {}
    t = a.get("type") if a.get("type") in ANIMS else "none"
    d = min(float(a.get("dur") or 0.5), c["dur"] / 2) if t != "none" else 0.0
    return t, max(0.0, d)


def atempo(speed):
    out, s = [], float(speed)
    while s > 2.0 + 1e-9:
        out.append("atempo=2.0")
        s /= 2.0
    while s < 0.5 - 1e-9:
        out.append("atempo=0.5")
        s /= 0.5
    if abs(s - 1.0) > 1e-6:
        out.append("atempo=%s" % num(s))
    return out


def export_plan(doc, resolve, workdir, out_path, static_dir, scale=1.0, crf=17, fps=None, ffmpeg="ffmpeg", start=0.0, end=None):
    """Builds the ffmpeg call for the whole project. Returns (argv, length in seconds, notes)."""
    fps = int(fps or doc.get("fps") or 30)
    W, H = int(round(doc["width"] * scale / 2) * 2), int(round(doc["height"] * scale / 2) * 2)
    T = max([c["start"] + c["dur"] for c in doc["clips"] if c.get("src") or c["type"] == "text"] or [0.0])      # placeholders without content do not count
    notes = []
    if T <= 0.05:
        raise ValueError("The project is empty.")
    tracks = {t["id"]: t for t in doc["tracks"]}
    order = {t["id"]: i for i, t in enumerate(doc["tracks"])}
    ffprobe = os.path.join(os.path.dirname(ffmpeg), re.sub(r"ffmpeg", "ffprobe", os.path.basename(ffmpeg), flags=re.I))
    frame = lambda t: int(t * fps + 0.500001)                # nearest frame of the film, halves always go up
    inputs, chains, audio = [], ["color=c=black:s=%dx%d:r=%d:d=%s,format=yuv420p[b0]" % (W, H, fps, num((max(1, frame(T)) - 0.5) / fps))], []
    base, n = "b0", 0

    def add_input(args):
        inputs.append(args)
        return len(inputs) - 1

    visual = [c for c in doc["clips"] if c["type"] in VISUAL and c["track"] in tracks]
    visual.sort(key=lambda c: (-order[c["track"]], c["start"]))       # bottom track first, on a track the later clip goes on top
    skipped = 0
    for c in visual:
        tr = tracks[c["track"]]
        src, dur, S = c.get("src"), c["dur"], c["start"]
        speed = max(0.1, float(g(c, "speed")))
        is_text = c["type"] == "text"
        if not is_text and not src:
            skipped += 1
            continue
        kind = "text" if is_text else src["type"]
        idx = None
        # Snapped to the frame grid: the clip shows frames n0 to n1-1. If two clips touch (end equals start), they share
        # the same boundary, so no frame stays empty and none is doubled. Previously one frame stayed black at a cut off the grid.
        n0 = frame(S)
        n1 = max(n0 + 1, frame(S + dur))
        Sq, Dq = n0 / float(fps), (n1 - n0) / float(fps)
        info = probe(resolve(src["token"]), ffprobe) if kind == "video" else {}
        if kind == "video":
            # Times in the project are rounded to milliseconds. If a picture of the file became due exactly on a frame of the film, the first one of a clip
            # would be missing and the last one be there twice. So it is due up to half a picture early, halfway between the moments that film frames can hit.
            # Reading starts a second before the clip, setpts and fps below pick the picture.
            rate = info.get("fps") or 24
            q = Fraction(rate * speed / fps).limit_denominator(24).denominator
            at = g(c, "off") + (Sq - S) * speed + ((q - 1) // 2 + 0.498) / q / rate
            seek = max(0.0, at - 1)
            idx = add_input(["-ss", num(seek), "-t", num(at - seek + (Dq + 2.0 / fps) * speed + 0.05), "-i", resolve(src["token"])])
            if src.get("audio") and not g(c, "mute") and not tr.get("mute") and g(c, "vol") > 0:
                audio.append(c)
        if tr.get("hidden"):
            continue
        if kind == "image":
            idx = add_input(["-loop", "1", "-framerate", str(fps), "-t", num(Dq + 0.1), "-i", resolve(src["token"])])
        elif kind == "text":
            png = os.path.join(workdir, "text_%s.png" % c["id"])
            render_text(c.get("text"), H, png, static_dir)
            idx = add_input(["-loop", "1", "-framerate", str(fps), "-t", num(Dq + 0.1), "-i", png])
        elif kind != "video":
            continue
        E = S + dur
        sc = max(0.01, float(g(c, "scale")))
        f = ["settb=AVTB", "setpts=(PTS-%s/TB)/%s" % (num(at - seek), num(speed)), "fps=%d:start_time=0:round=up" % fps] if kind == "video" else []
        f.append("trim=end_frame=%d" % (n1 - n0))
        fix = color_fix(info) if kind == "video" else None
        if fix:                         # add missing color tagging, otherwise ffmpeg reads the video as BT.601 (see color_fix)
            f.insert(0, fix)
        if not is_text:
            bw, bh = max(2, int(round(W * sc))), max(2, int(round(H * sc)))
            if fit_of(doc, c) == "cover":
                f += ["scale=%d:%d:force_original_aspect_ratio=increase" % (bw, bh), "crop=%d:%d" % (bw, bh)]
            else:
                f += ["scale=%d:%d:force_original_aspect_ratio=decrease" % (bw, bh)]
            L = look_of(doc, c)
            if L:                       # look right after scaling, before the other effects; the size must be fixed by then
                info, lw, lh = probe(resolve(src["token"]), ffprobe), bw, bh
                sw, sh = int(info.get("w") or src.get("w") or 0), int(info.get("h") or src.get("h") or 0)
                if fit_of(doc, c) != "cover" and sw and sh:
                    k = min(bw / float(sw), bh / float(sh))
                    lw, lh = max(2, int(round(sw * k))), max(2, int(round(sh * k)))
                    f[-1] = "scale=%d:%d" % (lw, lh)
                elif fit_of(doc, c) != "cover":
                    f[-1] = "scale=%d:%d" % (bw, bh)
                f.append(look_filters(L, workdir, (lw, lh), info, tag=re.sub(r"[^0-9A-Za-z]", "", c["id"])))
        elif abs(sc - 1) > 1e-3:
            f += ["scale=iw*%s:ih*%s" % (num(sc), num(sc))]
        f.append("setsar=1")
        if g(c, "flipH"):
            f.append("hflip")
        if g(c, "flipV"):
            f.append("vflip")
        fx = dict(FX, **(c.get("fx") or {}))
        if not is_text:
            if abs(fx["contrast"] - 1) > 1e-3 or abs(fx["saturation"] - 1) > 1e-3:
                f.append("eq=contrast=%s:saturation=%s" % (num(fx["contrast"]), num(fx["saturation"])))
            if abs(fx["brightness"] - 1) > 1e-3:
                b = num(fx["brightness"])
                f.append("colorchannelmixer=rr=%s:gg=%s:bb=%s" % (b, b, b))
            if fx["gray"]:
                f.append("hue=s=0")
            if fx["sepia"]:
                f.append("colorchannelmixer=.393:.769:.189:0:.349:.686:.168:0:.272:.534:.131")
            if fx["blur"] > 0:
                f.append("gblur=sigma=%s" % num(fx["blur"] * H / 1080.0))
            if fx["vignette"]:
                f.append("vignette=PI/4.5")
        f.append("format=rgba")
        (ti, di), (to, do) = anim_of(c, "in"), anim_of(c, "out")
        # size animation: movement over the whole clip, zoom on fade in and out (t is the time within the clip here)
        z = []
        motion = g(c, "motion") if g(c, "motion") in MOTIONS else "none"
        if motion == "zoom-in":
            z.append("(1+0.14*t/%s)" % num(dur))
        elif motion == "zoom-out":
            z.append("(1.14-0.14*t/%s)" % num(dur))
        elif motion in ("pan-left", "pan-right"):
            z.append("1.14")
        if ti == "zoom":
            z.append("(1-0.35*pow(1-min(1,t/%s),3))" % num(di))
        if to == "zoom":
            z.append("(1-0.35*pow(max(0,(t-%s)/%s),3))" % (num(dur - do), num(do)))
        if z:
            zz = "*".join(z)
            f.append("scale=w='max(2,trunc(iw*%s/2)*2)':h='max(2,trunc(ih*%s/2)*2)':eval=frame" % (zz, zz))
        rot = float(g(c, "rot"))
        if abs(rot) > 0.01:
            f.append("rotate=%s*PI/180:c=none:ow=rotw(%s*PI/180):oh=roth(%s*PI/180)" % (num(rot), num(rot), num(rot)))
        op = float(g(c, "opacity"))
        if op < 0.999:
            f.append("colorchannelmixer=aa=%s" % num(max(0.0, op)))
        if ti in ("fade", "zoom") and di > 0:
            f.append("fade=t=in:st=0:d=%s:alpha=1" % num(di))
        if to in ("fade", "zoom") and do > 0:
            f.append("fade=t=out:st=%s:d=%s:alpha=1" % (num(dur - do), num(do)))
        f.append("setpts=round(PTS+%d/(%d*TB))" % (n0, fps))          # setpts itself cuts off decimals
        n += 1
        chains.append("[%d:v]%s[v%d]" % (idx, ",".join(f), n))
        # position: center plus offset, plus slide in and slide out (t is the time within the film here)
        x, y = "(W-w)/2+%s" % num(g(c, "x") * W), "(H-h)/2+%s" % num(g(c, "y") * H)
        if motion == "pan-left":
            x += "+%s*(0.5-(t-%s)/%s)" % (num(0.12 * W * sc), num(S), num(dur))
        elif motion == "pan-right":
            x += "-%s*(0.5-(t-%s)/%s)" % (num(0.12 * W * sc), num(S), num(dur))
        vec = {"slide-left": (-1, 0), "slide-right": (1, 0), "slide-up": (0, -1), "slide-down": (0, 1)}
        if ti in vec and di > 0:
            e = "pow(1-min(1,max(0,(t-%s)/%s)),3)" % (num(S), num(di))
            x += "+%s*%s" % (num(vec[ti][0] * W), e) if vec[ti][0] else ""
            y += "+%s*%s" % (num(vec[ti][1] * H), e) if vec[ti][1] else ""
        if to in vec and do > 0:
            e = "pow(min(1,max(0,(t-%s)/%s)),3)" % (num(E - do), num(do))
            x += "+%s*%s" % (num(vec[to][0] * W), e) if vec[to][0] else ""
            y += "+%s*%s" % (num(vec[to][1] * H), e) if vec[to][1] else ""
        chains.append("[%s][v%d]overlay=x='%s':y='%s':enable='between(t,%s,%s)':eof_action=repeat[b%d]" % (base, n, x, y, num(Sq - 0.25 / fps), num(Sq + Dq - 0.5 / fps), n))
        base = "b%d" % n
    if skipped:
        notes.append("1 scene without video left out (not generated yet)." if skipped == 1 else "%d scenes without video left out (not generated yet)." % skipped)
    for c in doc["clips"]:
        tr = tracks.get(c["track"])
        if c["type"] != "audio" or not tr or not c.get("src") or g(c, "mute") or tr.get("mute") or g(c, "vol") <= 0:
            continue
        audio.append(c)
    mix = []
    for k, c in enumerate(audio):
        # Every audio source gets its own input (including a video's). If the clip starts or ends in the middle of the material, it runs
        # SEAM seconds longer there and is faded linearly over 2 * SEAM. Two halves of a split clip thus crossfade at the seam:
        # unchanged, the sum is exactly the original again, with equalizer or speed on one side you get a smooth transition
        # instead of a jump (which clicks). The clip's own fades (afIn, afOut) take precedence.
        dur, speed, off, sdur = c["dur"], max(0.1, float(g(c, "speed"))), float(g(c, "off")), c["src"].get("dur")
        after = (float(sdur) - off) / speed - dur if sdur else 0.0
        cut_in, cut_out, room = off > 0.002, after > 0.002, dur >= 8 * SEAM
        pre = SEAM if cut_in and room and g(c, "afIn") <= 0 and off / speed >= SEAM and c["start"] >= SEAM else 0.0
        post = SEAM if cut_out and room and g(c, "afOut") <= 0 and after >= SEAM else 0.0
        idx = add_input(["-ss", num(off - pre * speed), "-t", num((dur + pre + post) * speed + 0.05), "-vn", "-i", resolve(c["src"]["token"])])
        f = ["aresample=48000", "aformat=sample_fmts=fltp:channel_layouts=stereo", "asetpts=PTS-STARTPTS"] + pitch_filters(c) + atempo(speed) + ["atrim=duration=%s" % num(dur + pre + post)] + eq_filters(c)
        if abs(g(c, "vol") - 1) > 1e-3:
            f.append("volume=%s" % num(g(c, "vol")))
        if g(c, "afIn") > 0:
            f.append("afade=t=in:st=0:d=%s" % num(min(g(c, "afIn"), dur)))
        elif cut_in and room:
            f.append("afade=t=in:st=0:d=%s" % num(pre + SEAM))
        if g(c, "afOut") > 0:
            d = min(g(c, "afOut"), dur)
            f.append("afade=t=out:st=%s:d=%s" % (num(pre + dur - d), num(d)))
        elif cut_out and room:
            f.append("afade=t=out:st=%s:d=%s" % (num(pre + dur - SEAM), num(SEAM + post)))
        f.append("adelay=%d:all=1" % int(round((c["start"] - pre) * 1000)))
        chains.append("[%d:a]%s[a%d]" % (idx, ",".join(f), k))
        mix.append("[a%d]" % k)
    if mix:
        chains.append("%s%s%s,apad,atrim=duration=%s[aout]" % ("".join(mix), "amix=inputs=%d:normalize=0:dropout_transition=0," % len(mix) if len(mix) > 1 else "", LIMITER, num(T)))
    else:
        chains.append("anullsrc=r=48000:cl=stereo,atrim=duration=%s[aout]" % num(T))
    script = os.path.join(workdir, "filter.txt")
    with open(script, "w", encoding="utf-8") as fh:
        fh.write(";\n".join(chains) + "\n")
    argv = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-nostats", "-progress", "pipe:1"]
    for a in inputs:
        argv += a
    cut = []
    if start > 0.01 or (end and end < T - 0.01):
        cut = ["-ss", num(start), "-t", num((end or T) - start)]
    argv += graph_file(script, ffmpeg) + ["-map", "[%s]" % base, "-map", "[aout]"] + cut + \
            ["-c:v", "libx264", "-preset", "medium", "-crf", str(int(crf)), "-pix_fmt", "yuv420p", "-r", str(fps),
             *AAC, "-movflags", "+faststart", "-t", num(((end or T) - start) if cut else T), out_path]
    return argv, (((end or T) - start) if cut else T), notes


# ---------------------------------------------------------------- probe media

_PROBE = {}


def probe(path, ffprobe="ffprobe"):
    """Length, size and audio track of a file. Determined once per file and modification time."""
    try:
        key = (path, os.path.getmtime(path))
    except OSError:
        return {}
    if key in _PROBE:
        return _PROBE[key]
    info = {}
    try:
        kw = {"creationflags": 0x08000000} if os.name == "nt" else {}
        r = subprocess.run([ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path], capture_output=True, timeout=30, **kw)
        d = json.loads(r.stdout.decode("utf-8", "replace") or "{}")
        v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), None)
        a = next((s for s in d.get("streams", []) if s.get("codec_type") == "audio"), None)
        dur = float((d.get("format") or {}).get("duration") or 0)
        if v:
            info["w"], info["h"] = int(v.get("width") or 0), int(v.get("height") or 0)
            info["pix"], info["cs"], info["cr"] = str(v.get("pix_fmt") or ""), str(v.get("color_space") or ""), str(v.get("color_range") or "")
            rate = [int(x) for x in str(v.get("avg_frame_rate") or "0/1").split("/")]
            if rate[0] and rate[-1]:
                info["fps"] = round(rate[0] / rate[-1], 4)
            rot = str((v.get("tags") or {}).get("rotate") or next((s.get("rotation") for s in v.get("side_data_list") or [] if "rotation" in s), 0))
            if rot.lstrip("-") in ("90", "270"):
                info["w"], info["h"] = info["h"], info["w"]
        if dur > 0 and not path.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif")):
            info["dur"] = round(dur, 3)
        info["audio"] = bool(a)
    except Exception:
        pass
    _PROBE[key] = info
    return info
