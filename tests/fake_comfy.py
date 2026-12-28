"""A stand-in for ComfyUI, so that everything can be tested without a graphics card and without models.

It knows the nodes from fixtures/nodes.json and only the model files it is given, checks every graph the way ComfyUI does (node types, required inputs,
allowed values, types of the links) and answers with placeholder pictures, videos and sounds in the size the real nodes would deliver.

    python3 tests/fake_comfy.py 8188          with every model of the catalog, for work on the web interface
"""
import http.server, json, math, os, re, shutil, socket, struct, subprocess, sys, tempfile, threading, time, urllib.parse, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "fixtures", "nodes.json"), encoding="utf-8") as _f:
    NODES = json.load(_f)
ANY = ("*", "COMFY_MATCHTYPE_V3", "COMFY_AUTOGROW_V3", "COMFY_DYNAMICCOMBO_V3")
SCORE = "X:1\nT:Test\nM:4/4\nL:1/8\nQ:1/4=96\nK:C\nV:1\n\"C\"C2E2 G2c2 | \"F\"A2c2 f2c2 | \"G\"B2d2 g2d2 | \"C\"c8 |"
CONTENT = {".png": "image/png", ".jpg": "image/jpeg", ".mp4": "video/mp4", ".flac": "audio/flac", ".mp3": "audio/mpeg", ".wav": "audio/wav"}


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def ffmpeg(*args):
    subprocess.run([shutil.which("ffmpeg"), "-v", "error", "-y", *map(str, args)], check=True, stdin=subprocess.DEVNULL)


def phone_photo(path, w, h, turn, order=">"):
    """A JPEG of w x h pixels with a note in its EXIF data how to turn it, like the photos of many phones. turn: 1 upright, 6 and 8 lying on its side."""
    ffmpeg("-f", "lavfi", "-i", "color=red:s=%dx%d,drawbox=x=0:y=0:w=%d:h=%d:color=blue:t=fill" % (w, h, w, h // 4), "-frames:v", "1", path)
    with open(path, "rb") as f:
        raw = f.read()
    note = b"Exif\0\0" + (b"MM\0*" if order == ">" else b"II*\0") + struct.pack(order + "IHHHIHHI", 8, 1, 0x0112, 3, 1, turn, 0, 0)
    with open(path, "wb") as f:
        f.write(raw[:2] + b"\xff\xe1" + struct.pack(">H", len(note) + 2) + note + raw[2:])


def probe(path):
    """Size, frame count, rate and length of a media file."""
    r = subprocess.run([shutil.which("ffprobe"), "-v", "error", "-show_entries", "stream=codec_type,width,height,r_frame_rate,nb_frames:format=duration", "-of", "json", path],
                       capture_output=True, text=True).stdout
    d = json.loads(r or "{}")
    secs = float(d.get("format", {}).get("duration") or 0)
    v = next((s for s in d.get("streams", []) if s["codec_type"] == "video"), None)
    if not v:
        return {"seconds": secs}
    a, b = v["r_frame_rate"].split("/")
    fps = float(a) / float(b or 1)
    n = int(v.get("nb_frames") or 0) or 1
    return {"w": v["width"], "h": v["height"], "n": n, "fps": fps, "seconds": secs}


CRASH = """Exception in thread Thread-1 (prompt_worker):
Traceback (most recent call last):
  File "execution.py", line 571, in execute
torch.AcceleratorError: CUDA error: out of memory
Search for `cudaErrorMemoryAllocation' in https://docs.nvidia.com/cuda for more information.

During handling of the above exception, another exception occurred:

Traceback (most recent call last):
  File "main.py", line 363, in prompt_worker
torch.AcceleratorError: CUDA error: out of memory
Error handling request from 127.0.0.1
Traceback (most recent call last):
RuntimeError: Event loop is closed
"""


class FakeComfy:
    """with FakeComfy(files, packs) as c: run something with COMFY_HOST=c.url, afterwards c.graphs holds what was submitted and c.errors what was wrong."""

    def __init__(self, files=None, packs=None, vram_gb=24, ram_gb=64, text="A red fox sits in deep snow at dawn, soft light, photograph.", port=0):
        self.files = {}
        for f in files if files is not None else catalog_files():
            top, rest = f.split("/", 1)
            self.files.setdefault(top, set()).add(rest.split("/", 1)[0] if top == "diffusers" else rest)
        self.packs = set(packs) if packs is not None else {n["pack"] for n in NODES.values()}
        self.vram, self.ram, self.text = int(vram_gb * 2**30), int(ram_gb * 2**30), text
        self.graphs, self.errors, self.history, self.requests = [], [], {}, []
        self.fail = None            # (node type, exception type, message) or "interrupted": how the next jobs end. "crash": ComfyUI's worker ends, its web server lives on
        self.fails = None           # how many jobs end like that, None: all of them
        self.slow, self.running = 0, {}         # how many seconds a job stands in the queue as running, and the ones that do
        self.film = None            # a video that is delivered instead of the placeholder, or a function that makes one out of what was uploaded
        self.line = 0               # so many looks at the queue the newest job still waits behind the one of somebody else
        self.log = "To see the GUI go to: http://127.0.0.1:8188\n"
        self.dir = tempfile.mkdtemp(prefix="fakecomfy_")
        fake = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def send(self, body, code=200, kind="application/json"):
                if not isinstance(body, bytes):
                    body = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                url = urllib.parse.urlsplit(self.path)
                fake.requests.append(("GET", url.path))
                self.send(*fake.get(urllib.parse.unquote(url.path), dict(urllib.parse.parse_qsl(url.query))))

            def do_POST(self):
                data = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                fake.requests.append(("POST", self.path))
                self.send(*fake.post(self.path, data, self.headers.get("Content-Type") or ""))

        class Server(http.server.ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, request, address):
                e = sys.exc_info()[1]
                if not isinstance(e, (ConnectionError, TimeoutError)):      # a client that hangs up early is fine
                    fake.errors.append("%s: %s" % (type(e).__name__, e))

        self.server = Server(("127.0.0.1", port), Handler)
        self.url = "http://127.0.0.1:%d" % self.server.server_address[1]

    def __enter__(self):
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()
        shutil.rmtree(self.dir, ignore_errors=True)

    # ------------------------------------------------------------ Answers

    def info(self, name):
        """The description of a node with the installed files filled in, or None if its node pack is missing."""
        n = NODES.get(name)
        if not n or n["pack"] not in self.packs | {"core", "suprfox"}:
            return None

        def fill(v):
            if isinstance(v, list):
                if len(v) == 1 and isinstance(v[0], str) and v[0].startswith("$"):
                    return sorted(os.listdir(self.dir)) if v[0] == "$input" else sorted(self.files.get(v[0][1:], ()))
                return [fill(x) for x in v]
            return {k: fill(x) for k, x in v.items()} if isinstance(v, dict) else v
        if name == "SuprfoxSplitStems":       # lists the names of its models, not the files
            n = json.loads(json.dumps(n))
            n["input"]["required"]["model"][0] = ["film"] if "bandit_v2_multi.ckpt" in self.files.get("stems", ()) else []
        return {"input": fill(n["input"]), "output": n["output"], "output_node": n["output_node"], "name": name, "python_module": n["pack"]}

    def get(self, path, query):
        if path.startswith("/object_info"):
            name = path[len("/object_info"):].strip("/")
            names = [name] if name else list(NODES)
            return ({k: self.info(k) for k in names if self.info(k)},)
        if path == "/system_stats":
            return ({"system": {"os": sys.platform, "ram_total": self.ram, "ram_free": self.ram // 2, "comfyui_version": "0.0.0", "pytorch_version": "0.0"},
                     "devices": [{"name": "cuda:0 Test GPU", "type": "cuda", "index": 0, "vram_total": self.vram, "vram_free": self.vram * 9 // 10, "torch_vram_total": 0, "torch_vram_free": 0}]},)
        if path == "/queue":
            if self.line:
                self.line -= 1
                return ({"queue_running": [[0, "x", {}, {}, []]], "queue_pending": [item for _, item in list(self.running.values())[-1:]]},)
            return ({"queue_running": [[1, "x", {}, {}, []]] if self.fail == "crash" else [item for end, item in list(self.running.values()) if end > time.time()], "queue_pending": []},)
        if path == "/internal/logs/raw":
            return ({"entries": [{"t": "2027-01-01T12:00:00.000000", "m": m} for m in re.findall(r".{1,40}\n?", self.log)], "size": {"cols": 80, "rows": 24}},)
        if path.startswith("/history"):
            pid = path[len("/history"):].strip("/")
            done = {k: v for k, v in list(self.history.items()) if self.running.get(k, (0,))[0] <= time.time() and not (self.line and k == list(self.running)[-1])}
            return ({pid: done[pid]} if pid in done else {} if pid else done,)
        if path == "/view":
            p = os.path.join(self.dir, "output", *query.get("subfolder", "").split("/"), query["filename"])
            if not os.path.isfile(p):
                p = os.path.join(self.dir, query["filename"])
            if not os.path.isfile(p):
                return b"", 404
            with open(p, "rb") as f:
                return f.read(), 200, CONTENT.get(os.path.splitext(p)[1].lower(), "application/octet-stream")
        return {"error": path}, 404

    def post(self, path, data, kind):
        if path.startswith("/upload/"):
            m = re.search(rb'filename="([^"]+)".*?\r\n\r\n', data, re.S)
            name, end = os.path.basename(m.group(1).decode()), data.index(b"\r\n--" + kind.split("boundary=")[1].encode(), m.end())
            with open(os.path.join(self.dir, name), "wb") as f:
                f.write(data[m.end():end])
            return ({"name": name, "subfolder": "", "type": "input"},)
        if path == "/prompt":
            job = json.loads(data)
            graph = job["prompt"]
            self.graphs.append(graph)
            bad = self.check(graph)
            if bad:
                self.errors += bad
                return {"error": {"type": "prompt_outputs_failed_validation", "message": "; ".join(bad)}, "node_errors": {}}, 400
            pid = str(uuid.uuid4())
            if self.fail == "crash":
                if CRASH in self.log:
                    return b"500 Internal Server Error\n\nServer got itself in trouble", 500, "text/plain"
                self.log += CRASH
                return ({"prompt_id": pid, "number": 1, "node_errors": {}},)
            if self.fail and self.fails != 0:
                self.fails = self.fails and self.fails - 1
                name, kind, text = (None, None, None) if self.fail == "interrupted" else self.fail
                end = ["execution_interrupted" if not name else "execution_error", {"prompt_id": pid, "node_type": name, "exception_type": kind, "exception_message": text, "traceback": ["..."]}]
                self.history[pid] = {"prompt": [1, pid, graph, {}, []], "status": {"completed": False, "status_str": "error", "messages": [["execution_start", {"prompt_id": pid}], end]}, "outputs": {}}
                return ({"prompt_id": pid, "number": 1, "node_errors": {}},)
            self.running[pid] = (time.time() + self.slow, [1, pid, graph, job.get("extra_data") or {}, []])
            self.history[pid] = {"prompt": [1, pid, graph, job.get("extra_data") or {}, []], "outputs": self.outputs(graph),
                                 "status": {"completed": True, "status_str": "success", "messages": [["execution_start", {"prompt_id": pid, "timestamp": int(time.time() * 1000)}]]}}
            return ({"prompt_id": pid, "number": 1, "node_errors": {}},)
        return ({},)

    # ------------------------------------------------------------ Validation

    def check(self, graph):
        bad = []
        for nid, n in graph.items():
            t, inputs = n.get("class_type"), n.get("inputs", {})
            info, where = self.info(t), "%s (%s)" % (nid, t)
            if not info:
                bad.append("%s: node type is not installed" % where)
                continue
            spec = dict(info["input"].get("required") or {})
            optional = info["input"].get("optional") or {}
            seen = set()
            for group, must in ((spec, True), (optional, False)):
                for field, s in group.items():
                    self.check_input(graph, where, inputs, field, s, must, seen, bad)
            for field in inputs:
                if field not in seen:
                    bad.append("%s: unknown input %s" % (where, field))
        if not any(self.info(n["class_type"]) and self.info(n["class_type"])["output_node"] for n in graph.values() if n.get("class_type") in NODES):
            bad.append("the graph has no output node")
        return bad

    def check_input(self, graph, where, inputs, field, spec, must, seen, bad):
        kind, opts = spec[0], spec[1] if len(spec) > 1 and isinstance(spec[1], dict) else {}
        if kind == "COMFY_AUTOGROW_V3":
            mine = [k for k in inputs if k.startswith(field + ".")]
            seen.update(mine)
            tpl = opts.get("template", {})
            sub = next(iter(((tpl.get("input") or {}).get("required") or (tpl.get("input") or {}).get("optional") or {}).values()), None)
            if must and len(mine) < int(tpl.get("min") or 0):
                bad.append("%s: %s needs at least %s entries" % (where, field, tpl.get("min")))
            for k in mine:
                if sub:
                    self.check_input(graph, where, inputs, k, sub, True, seen, bad)
            return
        if field not in inputs:
            if must and kind != "COMFY_DYNAMICCOMBO_V3":        # ComfyUI falls back to the first option there
                bad.append("%s: input %s is missing" % (where, field))
            return
        seen.add(field)
        v = inputs[field]
        if isinstance(v, list) and len(v) == 2 and isinstance(v[0], str):
            src = graph.get(v[0])
            if not src:
                bad.append("%s: %s is linked to the missing node %s" % (where, field, v[0]))
                return
            out = (NODES.get(src["class_type"]) or {}).get("output", [])
            if v[1] >= len(out):
                bad.append("%s: %s is linked to output %d of %s, which has only %d" % (where, field, v[1], src["class_type"], len(out)))
                return
            have, want = out[v[1]], kind if isinstance(kind, str) else "COMBO"
            if isinstance(have, str) and have not in ANY and want not in ANY and want != "COMBO" and not set(have.split(",")) & set(want.split(",")):
                bad.append("%s: %s wants %s, but gets %s from %s" % (where, field, want, have, src["class_type"]))
            return
        if kind == "COMFY_DYNAMICCOMBO_V3":
            chosen = next((o for o in opts.get("options", []) if o["key"] == v), None)
            if not chosen:
                bad.append("%s: %s = %r is not one of %s" % (where, field, v, [o["key"] for o in opts.get("options", [])]))
                return
            for group, need in (("required", True), ("optional", False)):
                for k, s in (chosen["inputs"].get(group) or {}).items():
                    self.check_input(graph, where, inputs, field + "." + k, s, need, seen, bad)
            return
        choices = kind if isinstance(kind, list) else opts.get("options") if kind == "COMBO" else None
        if choices is not None:
            if v not in choices and not opts.get("multiselect"):
                bad.append("%s: %s = %r is not available (%d options)" % (where, field, v, len(choices)))
        elif {"INT", "FLOAT"} & set(kind.split(",")):
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                bad.append("%s: %s = %r is not a number" % (where, field, v))
            elif ("min" in opts and v < opts["min"]) or ("max" in opts and v > opts["max"]):
                bad.append("%s: %s = %s is outside of %s to %s" % (where, field, v, opts.get("min"), opts.get("max")))
        elif kind == "STRING" and not isinstance(v, str):
            bad.append("%s: %s = %r is not a text" % (where, field, v))
        elif kind not in ("STRING", "BOOLEAN", "COMBO") and kind not in ANY and not isinstance(v, (dict, list)):
            bad.append("%s: %s has to be linked (%s)" % (where, field, kind))

    # ------------------------------------------------------------ Placeholder results

    def number(self, graph, v, depth=0):
        """Value of an input, also through links to primitive nodes."""
        if not isinstance(v, list):
            return v
        if depth > 20 or v[0] not in graph:
            return None
        n = graph[v[0]]
        t, i = n["class_type"], n["inputs"]
        if t.startswith("Primitive"):
            return self.number(graph, i.get("value"), depth + 1)
        if t == "ComfySwitchNode":
            return self.number(graph, i.get("on_true" if self.number(graph, i.get("switch"), depth + 1) else "on_false"), depth + 1)
        if t == "ComfyMathExpression":
            names = {k.split(".", 1)[1]: self.number(graph, x, depth + 1) for k, x in i.items() if k.startswith("values.")}
            try:
                r = eval(i["expression"], {"__builtins__": {}}, dict(names, max=max, min=min, round=round, floor=math.floor, ceil=math.ceil, abs=abs, int=int))
            except Exception:
                return None
            return r if v[1] == 0 else int(r)
        if t == "GetImageSize":
            s = self.shape(graph, i["image"][0], depth + 1)
            return (s.get("w"), s.get("h"), s.get("n", 1))[v[1]]
        if t == "GetVideoComponents" and v[1] == 2:
            return self.shape(graph, v[0], depth + 1).get("fps")
        if t == "ResolutionSelector":
            a, b = map(int, i["aspect_ratio"].split(" ")[0].split(":"))
            k, m = math.sqrt(self.number(graph, i["megapixels"], depth + 1) * 1024 * 1024 / (a * b)), int(i.get("multiple") or 8)
            return max(m, round((a, b)[v[1]] * k / m) * m)
        return None

    def shape(self, graph, nid, depth=0):
        """Rough size, frame count, rate and length of what a node delivers."""
        n = graph.get(nid)
        if not n or depth > 60:
            return {}
        t, i = n["class_type"], n["inputs"]
        for field in ("image", "file", "audio"):
            if t.startswith(("Load", "Drama3Load")) and isinstance(i.get(field), str):
                path = os.path.join(self.dir, i[field])
                return probe(path) if os.path.isfile(path) else {}
        s = {}
        first = ("latent", "video_latent", "images", "image", "video", "frames", "src_video", "latent_image", "samples", "input", "pixels", "source", "base_image", "destination")
        for field in sorted((k for k in i if isinstance(i[k], list) and len(i[k]) == 2), key=lambda k: (first.index(k) if k in first else 99, k)):
            up = self.shape(graph, i[field][0], depth + 1)
            for k, x in up.items():
                s.setdefault(k, x)
            if s.get("w") and s.get("n"):
                break

        def num(*names):
            for k in names:
                x = self.number(graph, i.get(k), depth + 1) if k in i else None
                if isinstance(x, (int, float)) and not isinstance(x, bool) and x > 0:
                    return x
        w, h = num("width", "resize_type.width"), num("height", "resize_type.height")
        if w and h:
            grid = 32 if t == "EmptyLTXVLatentVideo" else 1        # rounds down to whole latents
            s["w"], s["h"] = int(w) // grid * grid, int(h) // grid * grid
        elif t == "ImageScaleBy" or t == "ImageUpscaleWithModel" or t in ("LTXVLatentUpsampler", "LatentUpscale"):
            k = num("scale_by") or (4 if t == "ImageUpscaleWithModel" else 2)
            s.update({x: int(s[x] * k) for x in ("w", "h") if s.get(x)})
        elif t == "ImageScaleToTotalPixels" and s.get("w"):
            k, step = math.sqrt(num("megapixels") * 2**20 / (s["w"] * s["h"])), num("resolution_steps") or 1
            s["w"], s["h"] = round(s["w"] * k / step) * step, round(s["h"] * k / step) * step
        length = num("length", "num_frames", "frames_number", "video_length", "frame_window_size")
        if length and t != "ImageFromBatch":
            s["n"] = int(length)
        if t == "FrameInterpolate" and s.get("n"):
            s["n"] = (s["n"] - 1) * int(num("multiplier") or 2) + 1
        if num("batch_size") or (t == "RepeatLatentBatch" and num("amount")):
            s["n"] = s.get("n", 1) * int(num("batch_size") or num("amount"))
        if num("fps", "frame_rate"):
            s["fps"] = float(num("fps", "frame_rate"))
        if num("seconds", "duration"):
            s["seconds"] = float(num("seconds", "duration"))
        return s

    def outputs(self, graph):
        r = {}
        for nid, n in graph.items():
            t, i = n["class_type"], n["inputs"]
            if not NODES[t]["output_node"]:
                continue
            if t == "PreviewAny":
                src = graph[i["source"][0]]["class_type"] if isinstance(i.get("source"), list) else ""
                text = SCORE if "ABC" in src or nid == "score" else "English" if nid == "lang" else "Hello there." if nid.startswith("heard") else self.text
                r[nid] = {"text": [text]}
            elif t == "SuprfoxScreenFill":
                k = self.shape(graph, nid).get("n", 1)
                r[nid] = {"text": [json.dumps({"frames": k, "found": k, "filled": k, "grown": 0, "aspect": 1.778, "share": 0.1})]}
            elif t == "SuprfoxSaveLoRA":
                r[nid] = {"suprfox_lora": [{"file": "test.safetensors", "steps": 1}]}
            elif "filename_prefix" in i:
                sub, name = os.path.split(i["filename_prefix"])
                folder = os.path.join(self.dir, "output", *sub.split("/"))
                os.makedirs(folder, exist_ok=True)
                s = self.shape(graph, nid)
                kind = {"SaveImage": ".png", "SaveVideo": ".mp4"}.get(t) or "." + str(i.get("format") or "flac").split(" ")[0].lower()
                count = max(1, min(8, int(s.get("n") or 1))) if t == "SaveImage" else 1
                items = []
                for c in range(count):
                    f = "%s_%05d_%s" % (name, c + 1, kind)
                    if t == "SaveVideo" and callable(self.film):
                        sent = next(n["inputs"].get("file") or n["inputs"]["image"] for n in graph.values() if n["class_type"] in ("LoadVideo", "LoadImage"))
                        self.film(os.path.join(self.dir, sent), os.path.join(folder, f))
                    elif t == "SaveVideo" and self.film:
                        shutil.copy(self.film, os.path.join(folder, f))
                    else:
                        self.media(os.path.join(folder, f), s, t == "SaveVideo" and self.has_sound(graph, nid))
                    items.append({"filename": f, "subfolder": sub, "type": "output"})
                r[nid] = {"audio" if t.startswith("SaveAudio") else "images": items}
        return r

    def has_sound(self, graph, nid):
        """True if a video gets a sound track from CreateVideo."""
        v = graph[nid]["inputs"].get("video")
        n = graph.get(v[0]) if isinstance(v, list) else None
        return bool(n and (n["class_type"] != "CreateVideo" or n["inputs"].get("audio")))

    @staticmethod
    def media(path, s, sound):
        w, h = max(16, int(s.get("w") or 512) // 2 * 2), max(16, int(s.get("h") or 512) // 2 * 2)
        kind = os.path.splitext(path)[1]
        if kind == ".png":
            ffmpeg("-f", "lavfi", "-i", "testsrc2=size=%dx%d:rate=1" % (w, h), "-frames:v", 1, path)
        elif kind == ".mp4":
            fps, n = s.get("fps") or 24, int(s.get("n") or 25)
            ffmpeg("-f", "lavfi", "-i", "testsrc2=size=%dx%d:rate=%s" % (w, h, fps), *(("-f", "lavfi", "-i", "sine=frequency=220:sample_rate=48000") if sound else ()), "-frames:v", n,
                   "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", *(("-c:a", "aac", "-t", "%.3f" % (n / fps)) if sound else ()), path)
        else:
            ffmpeg("-f", "lavfi", "-i", "sine=frequency=220:sample_rate=48000", "-t", min(30.0, s.get("seconds") or 4), "-ac", 2, path)


def catalog_files():
    with open(os.path.join(HERE, "..", "catalog", "models.json"), encoding="utf-8") as f:
        return [k for k in json.load(f)["files"] if not k.startswith("custom_nodes/")]


if __name__ == "__main__":
    with FakeComfy(port=int(sys.argv[1]) if len(sys.argv) > 1 else 8188) as c:
        print("Simulated ComfyUI on %s, end with Ctrl+C" % c.url)
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            pass
