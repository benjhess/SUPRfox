"""The search in the history and in the log.

A query is a list of conditions that all have to apply. Upper and lower case and accents do not matter:

    fox snow         both words, in any order and also inside a longer one ("snowy")
    "red fox"        exactly these words in a row
    fox|wolf         one of the two
    -night           not this word
    ^fox             only at the beginning of a word: "foxes" but not "outfox"
    model:klein      only in this field: one of FIELDS or any setting of the job
    steps:8          a setting with this value
    lora:            jobs that have this field at all

A number only counts as a whole, 8 finds neither 18 nor 8.5 nor v8. A long one is also found by its beginning, nobody types a whole seed.
Needs nothing but the standard library.
"""
import collections, json, os, re, threading, time, unicodedata

TYPES = ("image", "video", "music", "speech", "stems")
FILTERS = ("type", "model", "cmd", "by")
FIELDS = {"title", "prompt", "lyrics", "sent", "negative", "project", "voice", "lora", "model", "type", "cmd", "by", "file", "input", "size", "orientation", "seed", "date"}
# Where a word without a field name is looked up. The rest needs its name, otherwise "studio" would find every job of the web interface and "auto"
# every setting that was left alone. Type, command and model only count from the beginning of a word: "age" does not mean every Z-Image.
WORDS = ("title", "prompt", "lyrics", "sent", "project", "voice", "lora", "file", "input", "size", "aspect", "aspect_to", "control_type", "camera", "move", "vocal", "key", "meter",
         "format", "text", "select_text", "behind", "via", "loop", "turbo", "instrumental", "vocals", "cover")
STARTS = ("type", "cmd", "model", "by", "orientation")
SCOPES = {"word": WORDS, "start": STARTS[:3], "number": ("title", "prompt", "lyrics", "sent", "project", "voice", "lora", "model", "size", "seed", "text", "select_text", "behind")}

# suprfox.py reports all options of a command with their default values. These say something about one way of editing a video only, or never.
VEDIT_ONLY = {
    "azimuth": "angle", "elevation": "angle", "azimuth_end": "angle", "elevation_end": "angle", "distance": "angle", "insert_fit": "screen", "insert_rotate": "screen",
    "insert_timing": "screen", "insert_audio": "screen", "insert_brightness": "screen", "key_color": "screen", "key_tolerance": "screen", "gloss": "screen",
    "backdrop": "matte", "passes": "remove", "aspect": "outpaint", "color": "upscale", "scale": "upscale", "factor": "interpolate", "slowmo": "interpolate",
    "deflicker": "deflicker", "shape": "replace remove", "crop": "replace remove background", "strength": "replace remove background",
    "ring": "", "start_step": "", "block_swap": "", "max_frames": "", "max_objects": "", "threshold": "", "resolution": ""}
# files on the machine of whoever sent the job, or just how many there are: only their name is worth a search
FILES = {"image", "first", "last", "ref", "refs", "ref_video", "ref_videos", "ref_audio", "ref_audios", "control", "keyframe", "keyframes", "mask", "layout", "video", "file",
         "insert", "dataset", "init", "backdrop_image", "backdrop_video", "backdrop_file"}

_SPACE = str.maketrans("\n\r\t\u00a0", "    ")
_TOKEN = re.compile(r'(?:[^\s"]|"[^"]*"?)+')
_PART = re.compile(r'(?:[^|"]|"[^"]*"?)+')
_FIELD = re.compile(r"([a-z][a-z0-9_]*):(.*)", re.S)
_NUMBER = re.compile(r"-?\d+(?:[.,]\d+)?")
_DATE = re.compile(r"\d+[./-]\d+[./-]?\d*")


def fold(text):
    """The text as it is compared: lower case and without accents."""
    text = str(text).translate(_SPACE).casefold()
    if text.isascii():
        return text
    return "".join(c for c in unicodedata.normalize("NFKD", text.replace("×", "x")) if not unicodedata.combining(c))


# ---------------------------------------------------------------- what there is to find in a job

def job_type(job):
    """What a job made, in the words of the people who look for it. The kind of a job only tells images, videos and audio apart."""
    if job.get("kind") != "audio":
        return job.get("kind") or ""
    return {"speech": "speech", "voice": "speech", "stems": "stems"}.get(job.get("cmd"), "music")


def job_cmd(job):
    op = (job.get("args") or {}).get("op") if job.get("cmd") == "vedit" else None
    return "vedit:%s" % op if op else job.get("cmd") or ""


def settings(job):
    """The settings of a job that had an effect."""
    a, labels = job.get("args") or {}, [str(f.get("label") or "") for f in job.get("inputs") or []]
    refs = any(a.get(k) for k in ("ref", "refs", "ref_video", "ref_videos", "ref_audio", "ref_audios")) or any(x.startswith("Reference") for x in labels)
    control = bool(a.get("control")) or "Control video" in labels
    out = {}
    for k, v in a.items():
        if k in FILES or v in (None, "", False) or isinstance(v, dict):
            continue
        if (k == "canny" or k.startswith("control_")) and not control or (k == "style_strength" or k.startswith("ref_")) and not refs:
            continue
        if job.get("cmd") == "vedit" and k in VEDIT_ONLY and a.get("op") not in VEDIT_ONLY[k].split():
            continue
        v = ", ".join(str(x) for x in v if isinstance(x, (str, int, float))) if isinstance(v, (list, tuple)) else "%.15g" % v if isinstance(v, float) else k if v is True else str(v)
        if v:
            out[k] = v
    return out


def _inputs(job):
    """The names of the files that went into a job. The ones in ComfyUI's input folder begin with suprfox_ and eight random characters, uploads just with those."""
    names = [f.get("name") for f in (job.get("inputs") or []) + [job.get("before") or {}]]
    for k, v in (job.get("args") or {}).items():
        if k in FILES:
            names += [re.split(r"[/\\:]", x)[-1] for x in (v if isinstance(v, list) else [v]) if isinstance(x, str)]
    return ", ".join(dict.fromkeys(re.sub(r"^(suprfox_)?[0-9a-f]{8}_", "", n) for n in names if n))


def _called(kind, w, h):
    """The names people have for a size, in brackets. Models round it to multiples of 32 or 64, so 1920x1088 is 1080p as well."""
    names = [n for side, n in ((480, "480p"), (720, "720p"), (1080, "1080p, Full HD"), (1440, "1440p"), (2160, "2160p")) if kind == "video" and abs(min(w, h) - side) <= side * .03]
    names += [n for low, high, n in ((3.6, 4.4, "2K"), (7.9, 9.2, "4K")) if low < w * h / 1e6 < high]
    return " (%s)" % ", ".join(names) if names else ""


def _shape(job, use):
    """(width x height, orientation) of an image or video, as far as known."""
    f = next((f for f in job.get("files") or [] if f.get("w") and f.get("h")), {})
    m = re.fullmatch(r"(\d+)[x:](\d+)", "%sx%s" % (f.get("w") or use.get("width"), f.get("h") or use.get("height")))
    ratio = m or re.fullmatch(r"(\d+)[x:](\d+)", use.get("aspect_to") or use.get("aspect") or "")
    if job.get("kind") == "audio" or not ratio:
        return "", ""
    w, h = int(ratio.group(1)), int(ratio.group(2))
    return m.group() + _called(job.get("kind"), w, h) if m else "", "square" if w == h else "landscape" if w > h else "portrait"


def fields(job, model="", made="", project=""):
    """Everything someone could remember about a job, as (field, text). A hit is explained with the first field that contains it."""
    p, use = job.get("params") or {}, settings(job)
    size, orientation = _shape(job, use)
    pick = lambda k: str(use.pop(k, None) or p.get(k) or "")
    key, seed, lora, lyrics = job.get("model") or "", pick("seed"), pick("lora"), pick("lyrics")
    if job.get("cmd") == "music" and job.get("source") == "studio" and not lyrics and "vocals" not in use:
        use["instrumental"] = "instrumental"            # the form only says when someone sings
    if "seconds" not in use and (job.get("ext") or {}).get("seconds"):
        use["seconds"] = "%g" % round(float(job["ext"]["seconds"]), 1)
    use.pop("op_name", None)
    out = [("title", pick("title")), ("prompt", job.get("prompt")), ("lyrics", lyrics), ("sent", job.get("prompt_used") if job.get("prompt_used") != job.get("prompt") else ""),
           ("project", project), ("voice", pick("voice_names")), ("lora", lora and "LoRA " + lora), ("model", model if key in ("", model) else ("%s (%s)" % (model, key)) if model else key),
           ("type", job_type(job)), ("cmd", (job_cmd(job) + " " + made).strip()), ("file", ", ".join(f.get("name") or "" for f in job.get("files") or [])), ("input", _inputs(job)),
           ("size", size), ("orientation", orientation), ("seed", seed if job.get("seed") is None else str(job["seed"])), ("negative", pick("negative")), ("by", job.get("by") or job.get("source")),
           ("date", time.strftime("%Y-%m-%d %d.%m.%Y %m/%d/%Y", time.localtime(job.get("created") or 0)))]
    return [(k, str(v)) for k, v in out if v] + list(use.items())


# ---------------------------------------------------------------- the query

def _place(term, start=False, whole=False):
    """A function that says where a term is in a folded text, -1 if it is not there. start: only at the beginning of a word, whole: a short one only as a word."""
    if _NUMBER.fullmatch(term):
        end = "" if len(term) > 4 and term.isdigit() else r"(?!\d|[.,]\d)"
        rx = re.compile(r"(?<![a-wyz\d])(?<!\d[.,])" + re.sub(r"\\?[.,]", "[.,]", re.escape(term)) + end)
    elif start or len(term) < 3:                        # one or two letters are part of nearly every text, at the beginning of a word they mean something
        rx = re.compile(r"(?<!\w)" + re.escape(term) + (r"(?![\w#])" if whole and len(term) < 3 else ""))
    else:
        return lambda text: text.find(term)
    return lambda text: next((m.start() for m in [rx.search(text)] if m), -1)


def _value(term, field, start=False):
    """The same for a term that was asked for in one field. Settings are compared as numbers, 1.50 is 1.5, the key C is neither C# nor Cm, and male is not female."""
    if not term or field == "date":
        return lambda text: text.find(term)
    place = _place(term, start or field in STARTS or field not in FIELDS, field not in FIELDS)
    if not _NUMBER.fullmatch(term):
        return place
    n = float(term.replace(",", "."))
    return lambda text: 0 if _NUMBER.fullmatch(text) and float(text.replace(",", ".")) == n else place(text)


def _ways(term, start=False):
    """Where a term without a field name can be: [(scope, term, function)]"""
    if _NUMBER.fullmatch(term):                         # short numbers are in the name of every file and in many settings
        return [(scope, term, _place(term)) for scope in ("number", "file", "input")[:3 if len(term) > 3 else 1]]
    kind = "start" if len(term) > 2 else "model"        # "h3" is a model, but the first letter of "ivy" should not bring up every image
    return [("word", term, _place(term, start)), (kind, term, _place(term, True))] + ([("date", term, _value(term, "date"))] if _DATE.fullmatch(term) else [])


class Query:
    """known: the names that count as fields. Without them everything is just text, as in the log."""

    def __init__(self, text, known=()):
        self.all = []                                   # [(unwanted, [(scope or field, term, function)])]
        for token in _TOKEN.findall(str(text or "")):
            no, ways = len(token) > 1 and token[0] == "-", []
            for part in _PART.findall(token[no:]):
                m = _FIELD.fullmatch(fold(part))
                field, term = m.groups() if m and m.group(1) in known else (None, fold(part))       # "Anna: hello" is text
                term = term.replace('"', "").strip() if '"' in term else term.strip(" ,;")
                start = len(term) > 1 and term[0] == "^"
                term = term[start:]
                ways += [(field, term, _value(term, field, start))] if field else _ways(term, start) if term not in ("", "-") else []
            if ways:
                self.all.append((no, ways))

    def __call__(self, texts):
        """texts: {field or scope: folded text}"""
        return all(any(scope in texts and where(texts[scope]) >= 0 for scope, _, where in ways) != no for no, ways in self.all)

    def found(self, raw):
        """Why a job was found: [field, the text around the hit] for each condition, every place only once."""
        out = []
        for no, ways in self.all:
            hit = None if no else next(([k, _around(t, term, where)] for k, t in raw for scope, term, where in ways if k in SCOPES.get(scope, (scope,)) and where(fold(t)) >= 0), None)
            if hit and hit not in out:
                out.append(hit)
        return out[:4]


def _around(text, term, where, room=44):
    """The part of a text with the hit. Folding can change the length (ß becomes ss), then each character is looked at on its own."""
    low, at = fold(text), None
    if len(low) != len(text):
        parts = [fold(c) for c in text]
        low, at = "".join(parts), [i for i, part in enumerate(parts) for _ in part]
    pos = max(0, where(low))
    pos = at[pos] if at else pos
    end = pos + len(term)
    a, b = max(0, pos - room), min(len(text), end + room)
    a = next((i + 1 for i in range(a, pos) if text[i].isspace()), a) if a else 0
    b = next((i for i in range(b, end, -1) if text[i].isspace()), b) if b < len(text) else b
    return ("… " if a else "") + " ".join(text[a:b].split()) + (" …" if b < len(text) else "")


# ---------------------------------------------------------------- history

class History:
    """Searches jobs. Their text is prepared once and kept, so that thousands of them take a few milliseconds per key press."""

    def __init__(self, model_name=lambda job: "", made=lambda job: "", project_name=lambda pid: ""):
        self.model_name, self.made, self.project_name = model_name, made, project_name
        self.kept, self.known = {}, set(FIELDS)

    def _project(self, job):
        return self.project_name((job.get("studio") or {}).get("project") or "") or ""

    def _fields(self, job):
        return fields(job, self.model_name(job), self.made(job), self._project(job))

    def _entry(self, job):
        key = (job.get("finished"), [f.get("w") for f in job.get("files") or []], len(job.get("inputs") or []), len(job.get("args") or {}), self._project(job))
        e = self.kept.get(job["id"])
        if not e or e[0] != key:
            texts = {k: fold(t) for k, t in reversed(self._fields(job))}
            self.known.update(texts)
            texts.update([(scope, "\n".join(texts[k] for k in names if k in texts)) for scope, names in SCOPES.items()])
            e = self.kept[job["id"]] = (key, texts, {"type": job_type(job), "model": self.model_name(job), "cmd": job_cmd(job), "by": job.get("by") or job.get("source") or ""})
        return e

    def search(self, jobs, q="", only=None, kind=None, after=0, before=1e12, limit=60):
        """The jobs that match. They have to come newest first, before is where the next page goes on, total counts all pages.
        only: {filter: value}. The counts of a filter leave out this filter itself, so its other values stay on offer."""
        only = {k: fold(v) for k, v in (only or {}).items() if v and v != "all"}
        entries = [(j, *self._entry(j)[1:]) for j in jobs]
        if len(self.kept) > len(entries) + 500:
            ids = {j["id"] for j, *_ in entries}
            self.kept = {k: e for k, e in self.kept.items() if k in ids}
        query, hits, total, counts = Query(q, self.known), [], 0, {k: collections.Counter() for k in FILTERS}
        for job, texts, is_ in entries:
            created = job.get("created") or 0
            if kind in ("image", "video", "audio") and job.get("kind") != kind or created < after or not query(texts):
                continue
            # a model also goes by its key, and vedit stands for every way of editing a video
            miss = [k for k, v in only.items() if v != fold(is_[k]) and not (k == "model" and v == fold(job.get("model") or "")) and not (k == "cmd" and v == job.get("cmd"))]
            for k in FILTERS:
                if not miss or miss == [k]:
                    counts[k][is_[k]] += 1
            if not miss:
                total += 1
                if created < before and len(hits) <= limit:
                    hits.append(job)
        return {"jobs": hits[:limit], "more": len(hits) > limit, "total": total, "facets": {k: c.most_common() for k, c in counts.items()},
                "found": [query.found(self._fields(j)) for j in hits[:limit]] if query.all else []}


# ---------------------------------------------------------------- log

class Log:
    """The lines of the log on disk, one JSON object each. A full file becomes the old one, so there are never more than two."""

    def __init__(self, path, size=8 * 2**20):
        self.path, self.size, self.file, self.room = path, size, None, 0
        self.old = "%s.old%s" % os.path.splitext(path)
        self.lock = threading.RLock()                   # a search runs in a thread of its own, and Windows does not replace a file that is being read

    def close(self):
        with self.lock:
            if self.file:
                self.file.close()
            self.file = None

    def add(self, line):
        text = json.dumps(line, ensure_ascii=False) + "\n"
        with self.lock:
            try:
                if not self.file:
                    self.file = open(self.path, "a", encoding="utf-8", errors="replace", buffering=1)
                    self.room = self.size - os.path.getsize(self.path)
                self.file.write(text)
                self.room -= len(text)
                if self.room < 0:
                    self.close()
                    os.replace(self.path, self.old)
            except OSError:
                self.file = None                        # a full disk is no reason to stop, the line still reaches the web interface

    def _read(self, path):
        try:
            with self.lock, open(path, encoding="utf-8", errors="replace") as f:
                return f.read().split("\n")
        except OSError:
            return []

    def search(self, q="", src=(), before=None, limit=200):
        """The newest lines that match, in the order they were written."""
        query, hits = Query(q), []
        for path in (self.path, self.old):
            for text in reversed(self._read(path)):
                try:
                    line = json.loads(text)
                except ValueError:                      # empty, or cut off when the computer went down
                    continue
                if (src and line["src"] not in src) or (before is not None and line["n"] >= before) or not query(dict.fromkeys(SCOPES, fold(line["text"]))):
                    continue
                if len(hits) == limit:
                    return {"lines": hits[::-1], "more": True}
                hits.append(line)
        return {"lines": hits[::-1], "more": False}

    def drop(self, job):
        """Forgets the lines of a job. Whoever deletes a result does not want to come across its prompt here."""
        with self.lock:
            self.close()
            for path in (self.path, self.old):
                lines = self._read(path)
                keep = [x for x in lines if '"job": "%s"' % job not in x]
                if len(keep) < len(lines):
                    try:
                        with open(path + ".tmp", "w", encoding="utf-8") as f:
                            f.write("\n".join(keep))
                        os.replace(path + ".tmp", path)
                    except OSError:
                        pass


def unseen(new, old):
    """What a file has gained since it was last read: the lines of new after those that old ends with."""
    n = next((n for n in range(min(len(new), len(old)), 0, -1) if new[:n] == old[-n:]), 0)
    return new[n:]
