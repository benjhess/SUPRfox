"""The web server end to end, with the simulated ComfyUI: jobs over the API, error messages, access rules, and a small film in the Studio."""
import json, os, re, shutil, subprocess, sys, tempfile, threading, time, unittest, urllib.error, urllib.request, uuid

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
from installer import models
from tests.fake_comfy import FakeComfy, ffmpeg, free_port, phone_photo, probe

SCRIPTS = os.path.join(REPO, "skills", "suprfox", "scripts")
PACKS = ["zimage-turbo", "zimage-control", "ltx", "vedit-ltx", "select", "speech", "lipsync", "rewrite"]


class Server(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="suprfox_test_")
        cls.addClassCleanup(shutil.rmtree, cls.dir, True)
        files = models.files_of(models.expand(PACKS), 12)
        cls.comfy = FakeComfy(files, {"ComfyUI", "suprfox", "ComfyUI-Drama3", "ComfyUI-LTXVideo", "ComfyUI-WanVideoWrapper"}, vram_gb=12)
        cls.comfy.__enter__()
        cls.addClassCleanup(cls.comfy.__exit__, None, None, None)
        cls.port = free_port()
        cls.url = "http://127.0.0.1:%d" % cls.port
        cls.env = {k: v for k, v in os.environ.items() if not k.startswith(("SUPRFOX", "STUDIO", "COMFY"))}
        cls.env.update(SUPRFOX_CONFIG=os.path.join(cls.dir, "config.json"), SUPRFOX_HOME=cls.dir, SUPRFOX_REPO=REPO, COMFY_HOST=cls.comfy.url, STUDIO_PORT=str(cls.port),
                       SUPRFOX_URL=cls.url, COMFY_DIR=os.path.join(cls.dir, "ComfyUI"), SUPRFOX_PYTHON=sys.executable,
                       COMFY_OUTPUT_DIR=os.path.join(cls.comfy.dir, "output"),
                       PYTHONSAFEPATH="1")          # like the portable Python of ComfyUI, which does not look for modules next to the script
        cls.log = open(os.path.join(cls.dir, "server.log"), "w+", encoding="utf-8")
        cls.addClassCleanup(cls.log.close)
        cls.proc = subprocess.Popen([sys.executable, os.path.join(REPO, "server", "server.py")], env=cls.env, stdout=cls.log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        cls.addClassCleanup(cls.proc.wait)
        cls.addClassCleanup(cls.proc.terminate)
        for _ in range(120):
            try:
                if cls.call("/api/ping")["comfyui"]:
                    break
            except OSError:
                pass
            time.sleep(0.5)
        else:
            cls.log.seek(0)
            raise RuntimeError("the server does not start:\n" + cls.log.read()[-3000:])
        cls.picture = os.path.join(cls.dir, "picture.png")
        ffmpeg("-f", "lavfi", "-i", "testsrc=s=640x384:d=1", "-frames:v", "1", cls.picture)

    @classmethod
    def call(cls, path, body=None, headers=None, raw=False, url=None):
        data = None if body is None else json.dumps(body).encode()
        with urllib.request.urlopen(urllib.request.Request((url or cls.url) + path, data, dict({"Content-Type": "application/json"}, **(headers or {}))), timeout=60) as r:
            text = r.read()
        return text if raw else json.loads(text)

    def code(self, path, body=None, headers=None):
        try:
            self.call(path, body, headers, raw=True)
            return 200
        except urllib.error.HTTPError as e:
            return e.code

    def upload(self, path):
        mark = uuid.uuid4().hex
        with open(path, "rb") as f:
            body = ('--%s\r\nContent-Disposition: form-data; name="file"; filename="%s"\r\n\r\n' % (mark, os.path.basename(path))).encode() + f.read() + ("\r\n--%s--\r\n" % mark).encode()
        with urllib.request.urlopen(urllib.request.Request(self.url + "/api/upload", body, {"Content-Type": "multipart/form-data; boundary=" + mark}), timeout=60) as r:
            return json.loads(r.read())

    def finish(self, job, secs=120):
        end = time.time() + secs
        while time.time() < end:
            j = next((x for x in self.call("/api/jobs") if x["id"] == job["id"]), None)
            if j and j["status"] in ("done", "error", "canceled"):
                return j
            time.sleep(0.3)
        self.fail("job %s does not finish" % job["id"])

    def second(self, name):
        """One more server with its own folder. Returns its environment and the process."""
        home, port = os.path.join(self.dir, name), free_port()
        os.makedirs(home, exist_ok=True)
        env = dict(self.env, SUPRFOX_CONFIG=os.path.join(home, "config.json"), SUPRFOX_HOME=home, STUDIO_PORT=str(port), SUPRFOX_URL="http://127.0.0.1:%d" % port)
        p = subprocess.Popen([sys.executable, os.path.join(REPO, "server", "server.py")], env=env, stdout=self.log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        for _ in range(120):
            try:
                if self.call("/api/ping", url=env["SUPRFOX_URL"])["comfyui"]:
                    return env, p
            except OSError:
                pass
            time.sleep(0.5)
        self.fail("the second server does not start")

    def script(self, name, *args, env=None):
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, name), *args], env=env or self.env, capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=180)
        self.assertEqual(r.returncode, 0, r.stdout[-1500:] + r.stderr[-1500:])
        return r.stdout

    def test_an_open_browser_window_does_not_hold_the_server_back(self):
        env, p = self.second("window")
        with urllib.request.urlopen(env["SUPRFOX_URL"] + "/api/events", timeout=30) as live:
            self.assertEqual(live.readline(), b"event: hello\n")
            p.terminate()
            p.wait(5)           # raises when it takes longer

    def test_meta(self):
        m = self.call("/api/meta?fresh=1")
        have = {x["key"]: x for x in m["image"] + m["video"]}
        self.assertTrue(have["zimage-turbo"]["installed"] and have["ltx"]["installed"] and m["speech"]["installed"])
        self.assertFalse(have["klein"]["installed"])
        self.assertEqual((have["klein"]["pack"], have["h3"]["pack"], have["moss"]["pack"]), ("klein", "h3", "moss"))
        for op in m["vedit"]["ops"]:
            self.assertTrue(op["installed"] or op["pack"] in models.PACKS, op["key"])
        self.assertTrue(next(o for o in m["vedit"]["ops"] if o["key"] == "screen")["installed"], "tools without models work although other node packs are missing")

    def test_image_job(self):
        job = self.finish(self.call("/api/jobs", {"mode": "image", "model": "zimage-turbo", "prompt": "a red fox", "aspect": "16:9", "count": 2, "seed": 7}))
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual([f["type"] for f in job["files"]], ["image", "image"])
        self.assertEqual(job["seed"], 7)
        path = os.path.join(self.dir, "result.png")
        with open(path, "wb") as f:
            f.write(self.call(job["files"][0]["url"], raw=True))
        size = probe(path)
        self.assertEqual((size["w"], size["h"]), (1360, 768))
        self.assertEqual(self.comfy.errors, [])

    def test_the_seed_is_read_from_every_kind_of_job(self):
        """The server takes it from the line the program prints at the start. Without it, the interface cannot offer to put the seed into the form."""
        def source(*path):
            with open(os.path.join(REPO, *path), encoding="utf-8") as f:
                return f.read()
        seed = re.compile(re.search(r'^SEED = re\.compile\(r"(.+?)"\)', source("server", "server.py"), re.M).group(1))
        lines = re.findall(r'print\("([^"]*seed %s[^"]*)"', source("skills", "suprfox", "scripts", "suprfox.py"), re.I)
        self.assertGreater(len(lines), 10)
        for line in lines:
            for part in ("", "Section 1 of 2 (frames 0 to 96): "):              # a long job names its section first
                found = seed.search(re.sub(r"%[\d.]*[sdfg]", "42", line.replace("%sseed", part + "seed")))
                self.assertEqual(found and found.group(1), "42", line)

    def test_video_from_uploaded_picture(self):
        up = self.upload(self.picture)
        self.assertEqual((up["type"], up["w"], up["h"]), ("image", 640, 384))
        job = self.finish(self.call("/api/jobs", {"mode": "video", "model": "ltx", "prompt": "the picture comes alive", "first": up["token"], "seconds": 3}))
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual((job["files"][0]["type"], job["model_name"]), ("video", "LTX-2.5"), "not the editing engine with the same key")
        self.assertIsInstance(job["seed"], int, "a random one is noted too")
        self.assertAlmostEqual(job["files"][0]["dur"], 3, delta=0.5)
        self.assertEqual((job["files"][0]["w"], job["files"][0]["h"]), (1216, 704), "the shape of the picture")

    def test_shape_of_a_video(self):
        """A start image gives it, "auto" says the same. Another shape has to be asked for, and new edges can go to one side only."""
        tall, clip = os.path.join(self.dir, "tall.png"), os.path.join(self.dir, "wide.mp4")
        ffmpeg("-f", "lavfi", "-i", "testsrc=s=360x640:d=1", "-frames:v", "1", tall)
        ffmpeg("-f", "lavfi", "-i", "testsrc=s=640x360:r=24", "-t", "1", "-pix_fmt", "yuv420p", clip)
        body = {"mode": "video", "model": "ltx", "prompt": "x", "first": self.upload(tall)["token"], "seconds": 2}
        edges = {"mode": "vedit", "op": "outpaint", "video": self.upload(clip)["token"], "aspect_to": "9:16"}
        for job, want in ((body, (704, 1280)), (dict(body, aspect="auto"), (704, 1280)), (dict(body, aspect="16:9"), (1280, 704)), (dict(edges, position="bottom"), (640, 1138))):
            with self.subTest(job=job):
                done = self.finish(self.call("/api/jobs", job))
                self.assertEqual(done["status"], "done", done.get("error"))
                self.assertEqual((done["files"][0]["w"], done["files"][0]["h"]), want)
        self.assertEqual(done["args"].get("position"), "bottom")
        self.assertEqual(self.code("/api/jobs", dict(edges, position="somewhere")), 400)
        self.assertEqual(self.comfy.errors, [])

    def test_photo_from_a_phone(self):
        """It lies on its side in the file, with a note how to turn it. The server turns it for good, not every program follows the note."""
        from PIL import Image
        photo, hdr, stored = (os.path.join(self.dir, n) for n in ("phone.jpg", "hdr.jpg", "turned.jpg"))
        phone_photo(photo, 320, 180, 6)
        with Image.open(photo) as im:                   # newer phones add a second picture for HDR
            im.save(hdr, "MPO", save_all=True, append_images=[im.convert("L")], exif=im.getexif(), quality=95)
        for path in (photo, hdr):
            with self.subTest(path=os.path.basename(path)):
                up = self.upload(path)
                self.assertEqual((up["w"], up["h"]), (180, 320))
                with open(stored, "wb") as f:
                    f.write(self.call(up["url"], raw=True))
                with Image.open(stored) as im:
                    self.assertEqual((im.format, im.size, im.getexif().get(0x0112, 1)), ("JPEG", (180, 320), 1))
                    right, left = im.convert("RGB").getpixel((170, 160)), im.convert("RGB").getpixel((10, 160))
                self.assertTrue(right[2] > 150 > right[0] and left[0] > 150 > left[2], "the top of the stored picture belongs on the right: %s %s" % (right, left))

    def test_job_without_a_model(self):
        """The server takes something that is installed. A reference image for a model without image input becomes the starting point."""
        self.assertEqual({k: v for k, v in self.call("/api/meta?fresh=1")["defaults"].items() if k in ("image", "video")}, {"image": "zimage-turbo", "video": "ltx"})
        up = self.upload(self.picture)["token"]
        for body, model in (({"mode": "image", "prompt": "a red fox"}, "zimage-turbo"), ({"mode": "image", "model": "zimage-turbo", "prompt": "a red fox", "refs": [up]}, "zimage-turbo"),
                            ({"mode": "video", "prompt": "a red fox", "seconds": 2}, "ltx"), ({"mode": "vedit", "op": "screen", "video": None, "insert": up}, "screen")):
            if "video" in body:
                clip = os.path.join(self.dir, "clip.mp4")
                ffmpeg("-f", "lavfi", "-i", "color=color=0x00d000:size=320x192:rate=24", "-t", "1", "-c:v", "libx264", "-pix_fmt", "yuv420p", clip)
                body["video"] = self.upload(clip)["token"]
            job = self.finish(self.call("/api/jobs", body))
            self.assertEqual((job["status"], job["model"]), ("done", model), job.get("error"))
        self.assertEqual(job["model_name"], "Greenscreen")
        self.assertEqual(self.comfy.errors, [])

    def test_area_follows_its_surroundings(self):
        """A model that does not see the picture gets a ControlNet for that, but not when it only refines what is there."""
        m = next(x for x in self.call("/api/meta?fresh=1")["inpaint"] if x["key"] == "zimage-turbo")
        self.assertTrue(m["blind"] and m["context"] and m["context_pack"])
        mask = os.path.join(self.dir, "mask.png")
        ffmpeg("-f", "lavfi", "-i", "color=black:s=640x384,drawbox=x=60:y=60:w=100:h=90:color=white:t=fill", "-frames:v", "1", mask)
        body = {"mode": "inpaint", "image": self.upload(self.picture)["token"], "mask": self.upload(mask)["token"], "prompt": "a red umbrella", "model": "zimage-turbo"}
        for more, want, crop in (({}, True, True), ({"denoise": 0.3}, False, True), ({"crop": "off"}, True, False)):
            with self.subTest(more=more):
                job = self.finish(self.call("/api/jobs", dict(body, **more)))
                self.assertEqual(job["status"], "done", job.get("error"))
                self.assertEqual(("ctl" in self.comfy.graphs[-1], "final" in self.comfy.graphs[-1]), (want, crop))
        self.assertEqual(self.comfy.errors, [])

    def test_before_and_after(self):
        """For comparison the web interface shows the source picture, not the copy with the red frame that the language model gets."""
        mask = os.path.join(self.dir, "mask.png")
        ffmpeg("-f", "lavfi", "-i", "color=black:s=640x384,drawbox=x=60:y=60:w=100:h=90:color=white:t=fill", "-frames:v", "1", mask)
        body = {"mode": "inpaint", "image": self.upload(self.picture)["token"], "mask": self.upload(mask)["token"], "prompt": "ein roter Regenschirm", "model": "zimage-turbo", "rewrite": True}
        graphs, self.comfy.slow = len(self.comfy.graphs), 2.5               # long enough for the server to see both steps while they run
        self.addCleanup(setattr, self.comfy, "slow", 0)
        job = self.finish(self.call("/api/jobs", body))
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual(["w_gen" in g for g in self.comfy.graphs[graphs:]], [True, False])
        self.assertIn("picture.png", job["before"]["token"])
        self.assertNotIn("marked", job["before"]["token"])

    def test_removing_from_a_video(self):
        """An engine that only fills the area needs no text and takes a description of what comes to light. The name of the thing must not reach it, or it gets painted
        again. The other engines have to be told what goes. Without a marked area, a text of any length names what disappears besides people and traffic."""
        clip, mask = os.path.join(self.dir, "street.mp4"), os.path.join(self.dir, "spot.png")
        ffmpeg("-f", "lavfi", "-i", "testsrc=s=640x384:r=24", "-t", "2", "-pix_fmt", "yuv420p", clip)
        ffmpeg("-f", "lavfi", "-i", "color=black:s=640x384,drawbox=x=60:y=60:w=100:h=90:color=white:t=fill", "-frames:v", "1", mask)
        body = {"mode": "vedit", "op": "remove", "video": self.upload(clip)["token"]}
        marked = dict(body, mask=self.upload(mask)["token"])
        thing = "the black bicycle leaning against the old stone wall"
        for job, want, never in ((dict(marked), "continues the surrounding scene", "bicycle"), (dict(marked, prompt=thing), "continues the surrounding scene", "bicycle"),
                                 (dict(marked, prompt=thing, behind="a calm open sea"), '"a calm open sea"', "bicycle"),
                                 (dict(marked, prompt=thing, behind="a calm open sea", engine="ltx"), "Remove " + thing, "open sea"),
                                 (dict(body, prompt=thing), "No " + thing[4:] + " anywhere", "Remove")):
            with self.subTest(job=job):
                before = len(self.comfy.graphs)
                done = self.finish(self.call("/api/jobs", job))
                self.assertEqual(done["status"], "done", done.get("error"))
                graphs = json.dumps(self.comfy.graphs[before:])
                self.assertIn(want, graphs)
                self.assertNotIn(never, graphs)
        self.assertEqual(self.code("/api/jobs", dict(marked, engine="ltx")), 400, "this one follows an instruction")
        self.assertEqual(self.comfy.errors, [])

    def test_lip_sync(self):
        """Fields with an underscore reach the command line, a small card holds no block of the large model by itself, and only a lot of RAM is locked."""
        clip, voice = os.path.join(self.dir, "talk.mp4"), os.path.join(self.dir, "voice.wav")
        ffmpeg("-f", "lavfi", "-i", "testsrc=s=640x384:r=25", "-t", "2", "-pix_fmt", "yuv420p", clip)
        ffmpeg("-f", "lavfi", "-i", "sine=f=220:r=16000", "-t", "2", voice)
        body = {"mode": "vedit", "op": "lipsync", "video": self.upload(clip)["token"], "sound": self.upload(voice)["token"]}
        self.addCleanup(setattr, self.comfy, "ram", self.comfy.ram)
        for more, start, swap, ram in (({}, 2, 40, 32), ({"start_step": 3, "block_swap": 10}, 3, 10, 64)):
            with self.subTest(more=more):
                self.comfy.ram = ram * 2**30
                done = self.finish(self.call("/api/jobs", dict(body, **more)))
                self.assertEqual(done["status"], "done", done.get("error"))
                g = self.comfy.graphs[-1]
                self.assertEqual((g["smp"]["inputs"]["start_step"], g["swap"]["inputs"]["blocks_to_swap"], g["swap"]["inputs"]["use_non_blocking"]), (start, swap, ram > 40))
        self.assertEqual(self.comfy.errors, [])

    def test_faster_speech(self):
        """The speed goes into the graph. Finished speech becomes faster without ComfyUI and keeps its text and settings. Slower does not exist."""
        body = {"mode": "speech", "prompt": "Hello there.", "title": "Intro", "temperature": 0.9}
        plain = self.finish(self.call("/api/jobs", dict(body, speed=1)))
        self.assertEqual(plain["status"], "done", plain.get("error"))
        self.assertNotIn("faster", self.comfy.graphs[-1])
        fast = self.finish(self.call("/api/jobs", dict(body, speed=1.2)))
        self.assertEqual((fast["status"], self.comfy.graphs[-1]["faster"]["inputs"]["speed"], fast["args"]["speed"]), ("done", 1.2, 1.2), fast.get("error"))
        sound, before = fast["files"][0], len(self.comfy.graphs)
        more = self.finish(self.call("/api/jobs", {"mode": "speech", "file": sound["token"], "speed": 1.25, "versions": 3}))
        self.assertEqual(more["status"], "done", more.get("error"))
        self.assertEqual((more["prompt"], more["seed"], more["args"]["speed"], more["params"]), ("Hello there.", fast["seed"], 1.5, dict(fast["params"], speed=1.5)))
        self.assertAlmostEqual(more["files"][0]["dur"] * 1.25, sound["dur"], delta=0.1)
        self.assertEqual(more["files"][0]["name"], "Intro 1.5x.flac")
        self.assertEqual(len(self.comfy.graphs), before)
        self.assertEqual(len([j for j in self.call("/api/jobs") if j["args"].get("speed") == 1.5]), 1)
        for wrong in ({"speed": 0.8}, {"speed": 2.5}, {"speed": "fast"}, {"file": sound["token"]}, {"file": self.upload(self.picture)["token"], "speed": 1.5}):
            self.assertEqual(self.code("/api/jobs", dict(body, **wrong)), 400, wrong)
        self.assertEqual(self.comfy.errors, [])

    def test_a_short_job_from_outside_is_not_missed(self):
        """What ComfyUI still has in its cache takes a moment only, the job is over before the server looks at the queue again."""
        self.script("suprfox.py", "speech", "A short one from outside.", "--speed", "1.4", "--out", os.path.join(self.dir, "outside"))
        def seen():
            return [(j["source"], j["status"], j["args"]["speed"], len(j["files"])) for j in self.call("/api/jobs") if j["prompt"] == "A short one from outside."]
        end = time.time() + 15
        while not seen() and time.time() < end:
            time.sleep(0.3)
        time.sleep(4)               # the next look must not add it a second time
        self.assertEqual(seen(), [("agent", "done", 1.4, 1)])

    def test_a_long_history_is_kept_in_small_files(self):
        """The older jobs are in files of their own, which are only written when something in them changes. Nothing gets lost or doubled on the way."""
        home, day = os.path.join(self.dir, "long"), time.time() - 30 * 86400
        data, first, second, new = os.path.join(home, "data"), os.path.join("history", "00001.json"), os.path.join("history", "00002.json"), "jobs.json"
        os.makedirs(data)
        def job(n):
            return {"id": "job%07d" % n, "source": "studio", "kind": "image", "cmd": "image", "model": "klein", "prompt": "picture", "args": {}, "params": None, "status": "done", "created": day + n,
                    "started": day + n, "finished": day + n + 1, "files": [{"name": "%d.png" % n, "type": "image", "token": "o:x/%d.png" % n, "url": "/files/o/x/%d.png" % n}], "log": [], "prompts": [], "seed": n,
                    "error": None}
        def read(name):
            with open(os.path.join(data, name), encoding="utf-8") as f:
                return json.load(f)
        def write(name, jobs):
            with open(os.path.join(data, name), "w", encoding="utf-8") as f:
                json.dump(jobs, f)
        def until(done):
            end = time.time() + 20
            while not done() and time.time() < end:
                time.sleep(0.2)
            self.assertTrue(done())
        def written():
            return [os.stat(os.path.join(data, name)).st_mtime_ns for name in (first, second)]
        write(new, [job(n) for n in range(1700)])
        env, server = self.second("long")
        history = lambda query="": self.call("/api/history?" + query, url=env["SUPRFOX_URL"])
        self.assertEqual(history()["total"], 1700)
        self.call("/api/jobs/job0000007/delete", {}, url=env["SUPRFOX_URL"])
        until(lambda: os.path.exists(os.path.join(data, first)) and read(first)[7].get("deleted") and len(read(new)) == 700)
        self.assertEqual([j["id"] for j in read(first) + read(second) + read(new)], ["job%07d" % n for n in range(1700)])
        before = written()
        self.call("/api/jobs/job0001699/hide", {}, url=env["SUPRFOX_URL"])
        until(lambda: read(new)[-1].get("hidden"))
        self.assertEqual(written(), before, "only a new job has changed")
        os.chmod(data, 0o555)
        self.call("/api/jobs/job0001698/hide", {}, url=env["SUPRFOX_URL"])
        time.sleep(4)                       # it cannot be saved now, and has to be later without another change
        os.chmod(data, 0o755)
        until(lambda: read(new)[-2].get("hidden"))
        server.kill()                       # this is how Windows stops a program, there is no time to save anything
        server.wait(10)
        write(new, read(second)[-5:] + read(new) + read(new)[-1:])          # as if it had ended between the two files
        env, server = self.second("long")
        self.assertEqual((history()["total"], history("limit=1")["jobs"][0]["id"], [j["id"] for j in history("q=seed:3")["jobs"]], history("q=seed:7")["total"]), (1697, "job0001697", ["job0000003"], 0))
        server.terminate()
        server.wait(10)
        with open(os.path.join(data, first), "r+", encoding="utf-8") as f:
            f.truncate(5000)
        env, server = self.second("long")
        self.assertEqual((history()["total"], os.path.getsize(os.path.join(data, first + ".broken"))), (1198, 5000), "what cannot be read is kept, and the rest is there")
        self.call("/api/jobs/job0001697/hide", {}, url=env["SUPRFOX_URL"])
        until(lambda: {j["id"]: j for j in read(new)}["job0001697"].get("hidden"))         # by its name: on Windows the doubled ones are still in the file until then
        self.assertEqual([j["id"] for j in read(second) + read(new)], ["job%07d" % n for n in range(500, 1700)], "nobody has moved")
        server.terminate()
        server.wait(10)
        for n in range(101):                # so long that not everything is loaded any more
            write(os.path.join("history", "%05d.json" % (n + 1)), [job(n)])
        write(new, [job(n) for n in range(101, 1200)])
        env, server = self.second("long")
        self.call("/api/jobs/job0001199/hide", {}, url=env["SUPRFOX_URL"])
        until(lambda: os.path.exists(os.path.join(data, "history", "00102.json")) and len(read(new)) == 599)
        self.assertEqual((history()["total"], read(first), read(os.path.join("history", "00102.json"))[0]["id"]), (1198, [job(0)], "job0000101"))

    def test_half_an_emoji_does_no_harm(self):
        """The rest of a text that was cut off in the middle of one, from the web interface and from another program. It must not stop the live view of everybody."""
        def job(prompt):
            for _ in range(100):
                found = [j for j in self.call("/api/jobs") if j["prompt"] == prompt and j["status"] in ("done", "error")]
                if found:
                    return found[0]
                time.sleep(0.2)
            self.fail("no finished job with the prompt %r" % prompt)
        self.call("/api/jobs", {"mode": "image", "model": "zimage-turbo", "prompt": "A fox and half of another\ud83e", "seed": 5})
        self.assertEqual(job("A fox and half of another")["status"], "done")
        graph = json.loads(self.script("suprfox.py", "image", "A fox", "--model", "zimage-turbo", "--dry-run"))
        sent = {"prompt": graph, "extra_data": {"studio": {"source": "agent", "cmd": "image", "model": "zimage-turbo", "prompt": "From elsewhere \ud83e", "args": {}}}}
        urllib.request.urlopen(urllib.request.Request(self.comfy.url + "/prompt", json.dumps(sent).encode(), {"Content-Type": "application/json"}), timeout=10).close()
        self.assertEqual(job("From elsewhere \ud83e")["status"], "done")
        with urllib.request.urlopen(self.url + "/api/events", timeout=10) as live:
            names = []
            while "tick" not in names:
                line = live.readline().decode()
                self.assertTrue(line, "the live view ended after %s" % names)
                names += [line[7:].strip()] if line.startswith("event: ") else []
        self.assertEqual(names[:3], ["hello", "jobs", "tick"])
        self.assertEqual(self.code("/api/jobs", {"mode": "image", "model": "zimage-turbo", "prompt": "A zero\0byte", "seed": 6}), 200)
        self.assertIn("Start failed", job("A zero\0byte")["error"] or "")

    def test_search(self):
        """The history and the log: found by words, settings and kind, also after a restart, and nothing is left of what was deleted."""
        home, day = os.path.join(self.dir, "search"), time.time() - 3 * 86400
        os.makedirs(os.path.join(home, "data"))
        os.makedirs(os.path.join(home, "logs"))
        base = {"source": "studio", "status": "done", "log": [], "prompts": [], "params": None, "started": day, "finished": day + 9, "seed": None, "error": None}
        with open(os.path.join(home, "data", "jobs.json"), "w", encoding="utf-8") as f:
            json.dump([dict(base, id="old0000001", created=day, kind="audio", cmd="music", model="yue2", prompt="indie folk", args={"title": "Paper Lanterns", "vocals": True},
                            params={"mode": "music", "lyrics": "Carry every word I kept"}, files=[{"name": "song.flac", "type": "audio", "token": "o:old0000001/song.flac", "url": "/files/o/old0000001/song.flac"}]),
                       dict(base, id="old0000002", created=day + 60, kind="image", cmd="image", model="klein", prompt="a lantern", args={"steps": 8}, files=[], error="failed", status="error"),
                       dict(base, id="old0000003", created=day + 120, kind="video", cmd="t2v", model="ltx", prompt="a ferry", args={"seconds": 1},
                            files=[{"name": "ferry.mp4", "type": "video", "token": "o:old0000003/ferry.mp4", "url": "/files/o/old0000003/ferry.mp4"}])], f)
        os.makedirs(os.path.join(home, "data", "outputs", "old0000003"))
        ffmpeg("-f", "lavfi", "-i", "color=navy:s=1920x1088:r=8:d=1", os.path.join(home, "data", "outputs", "old0000003", "ferry.mp4"))
        with open(os.path.join(home, "logs", "comfyui.log"), "w", encoding="utf-8") as f:
            f.write("got prompt\ngot prompt\nloaded completely\n")
        env, server = self.second("search")
        url = env["SUPRFOX_URL"]
        ids = lambda query: [j["id"] for j in self.call("/api/history?" + query, url=url)["jobs"]]
        lines = lambda query: self.call("/api/log?" + query, url=url)["lines"]

        voice = os.path.join(home, "harbor_guide.wav")
        ffmpeg("-f", "lavfi", "-i", "sine=220:d=12", voice)
        new = self.call("/api/jobs", {"mode": "image", "model": "zimage-turbo", "prompt": "Paper boats in the harbor", "aspect": "16:9", "seed": 4711}, url=url)["id"]
        self.script("suprfox.py", "speech", "The harbor is quiet tonight.", "--voice", voice, "--voice-text", "One two three.", "--out", os.path.join(self.dir, "search_out"), env=env)
        for _ in range(100):
            if len(ids("q=harbor")) == 2:
                break
            time.sleep(0.3)
        speech = next(i for i in ids("q=harbor") if i != new)
        measured = lambda: ids("q=1080p") == ["old0000003"] and "dur" in self.call("/api/history?q=voice:harbor_guide", url=url)["jobs"][0]["files"][0]
        end = time.time() + 15
        while not measured() and time.time() < end:         # nobody has measured these files so far: one is older, the other one comes from outside
            time.sleep(0.3)
        self.assertTrue(measured())
        for query, want in (("q=paper", [new, "old0000001"]), ("q=paper&type=music", ["old0000001"]), ("q=kept", ["old0000001"]), ("q=lantern", ["old0000001"]), ("q=aspect:16:9", [new]), ("q=seed:4711", [new]),
                            ("type=speech", [speech]), ("q=voice:harbor_guide", [speech]), ("by=agent", [speech, new]), ("model=drama3", [speech]), ("q=paper&after=%d" % (day + 86400), [new]), ("q=wolf", [])):
            self.assertEqual(ids(query), want, query)
        found = self.call("/api/history?q=kept", url=url)
        self.assertEqual((found["total"], found["jobs"][0]["type"], found["jobs"][0]["found"]), (1, "music", [["lyrics", "Carry every word I kept"]]))
        text = self.script("studio.py", "history", "paper -lanterns", env=env)
        self.assertTrue("Paper boats in the harbor" in text and "o:%s/" % new in text and "Lanterns" not in text, text)
        self.assertEqual([j["id"] for j in json.loads(self.script("studio.py", "history", "--type", "music", "--json", env=env))], ["old0000001"])
        for bad in ("/api/history?type=noise", "/api/history?limit=many", "/api/log?before=yesterday"):
            with self.assertRaises(urllib.error.HTTPError) as e:
                self.call(bad, url=url)
            self.assertEqual(e.exception.code, 400, bad)

        self.assertEqual([(e["src"], e["job"]) for e in lines("q=boats") + lines("q=4711")], [("studio", new), ("job", new)], "what it is about, and what the program printed")
        self.assertEqual(len(lines("src=comfy")), 3)
        last = lines("limit=1")[0]["n"]
        server.terminate()
        server.wait(10)
        with open(os.path.join(home, "logs", "comfyui.log"), "a", encoding="utf-8") as f:
            f.write("got prompt\n")
        env, server = self.second("search")
        url = env["SUPRFOX_URL"]
        for _ in range(40):
            if len(lines("src=comfy")) > 3:
                break
            time.sleep(0.2)
        self.assertEqual([e["text"] for e in lines("src=comfy")], ["got prompt", "got prompt", "loaded completely", "got prompt"], "only what is new since the last start")
        self.assertTrue(lines("q=boats") and lines("limit=1")[0]["n"] > last, "the log goes on where it ended")
        self.call("/api/jobs/%s/delete" % new, {}, url=url)
        self.assertEqual((ids("q=boats"), lines("q=boats"), lines("q=4711")), ([], [], []))
        self.assertEqual(ids("q=harbor"), [speech])

    def test_two_steps_from_outside(self):
        """Rewriting and the picture are one entry in the web interface, and it is not done while the second step still runs."""
        def seen():
            return [(j["status"], len(j["files"])) for j in self.call("/api/jobs") if j["prompt"] == "ein Fuchs im Schnee"]
        steps, self.comfy.slow = len(self.comfy.graphs), 5.9        # the script looks every two seconds: the second step follows the first one at once
        self.addCleanup(setattr, self.comfy, "slow", 0)
        call = threading.Thread(target=self.script, args=("suprfox.py", "image", "ein Fuchs im Schnee", "--rewrite", "--model", "zimage-turbo", "--out", os.path.join(self.dir, "two")))
        call.start()
        self.addCleanup(call.join)
        while len(self.comfy.graphs) < steps + 2 and call.is_alive():
            time.sleep(0.1)
        time.sleep(1.7)             # between two steps the server cannot know yet that another one follows
        end, states = time.time() + 3.2, set()
        while time.time() < end:
            states |= {tuple(seen())}
            time.sleep(0.2)
        self.assertLessEqual(states, {(("running", 0),), (("queued", 0),)})
        call.join()
        while seen() != [("done", 1)] and time.time() < end + 15:
            time.sleep(0.3)
        self.assertEqual(seen(), [("done", 1)])

    def test_second_try(self):
        """A job that starts again because the memory was still full stays one entry, whether it comes from the web interface or from outside."""
        def seen(prompt):
            return [(j["status"], len(j["files"]), j.get("error")) for j in self.call("/api/jobs") if j["prompt"] == prompt]
        self.addCleanup(vars(self.comfy).update, fail=None, fails=None)
        for prompt, start in (("second try here", lambda t: self.finish(self.call("/api/jobs", {"mode": "image", "model": "zimage-turbo", "prompt": t}))),
                              ("second try outside", lambda t: self.script("suprfox.py", "image", t, "--model", "zimage-turbo", "--out", os.path.join(self.dir, "again")))):
            with self.subTest(prompt=prompt):
                self.comfy.fail, self.comfy.fails = ("CLIPLoader", "RuntimeError", "HostBuffer.read_file_slice failed"), 1
                start(prompt)
                end = time.time() + 15
                while seen(prompt) != [("done", 1, None)] and time.time() < end:
                    time.sleep(0.3)
                self.assertEqual((seen(prompt), self.comfy.fails), ([("done", 1, None)], 0))

    def test_missing_model_names_the_pack(self):
        job = self.finish(self.call("/api/jobs", {"mode": "image", "model": "klein", "prompt": "a red fox"}))
        self.assertEqual(job["status"], "error")
        self.assertRegex(job["error"], r"missing[\s\S]*\nGet it on the GPU machine with: manage\.py models add klein$")

    def test_bad_requests(self):
        for body in ({}, {"mode": "nonsense"}, {"mode": "image", "model": "zimage-turbo"}, {"mode": "image", "model": "zimage-turbo", "prompt": "x", "refs": ["u:../../config.json"]}):
            self.assertEqual(self.code("/api/jobs", body), 400, body)

    def test_access_rules(self):
        self.assertEqual(self.code("/api/ping"), 200)
        self.assertEqual(self.code("/api/ping", headers={"Host": "evil.example"}), 403, "a foreign host name (DNS rebinding)")
        job = {"mode": "image", "model": "zimage-turbo", "prompt": "x"}
        for bad in ({"Origin": "https://evil.example"}, {"Origin": "null"}, {"Sec-Fetch-Site": "cross-site"}):
            self.assertEqual(self.code("/api/jobs", job, bad), 403, bad)
        for path in ("/files/u/../config.json", "/files/u/%2e%2e/config.json", "/files/u/..%2fconfig.json", "/files/o/%2e%2e/%2e%2e/config.json", "/files/x/y", "/static/%2e%2e/server.py"):
            self.assertIn(self.code(path), (403, 404), path)

    def test_film(self):
        """Create a project, put a picture, a title and a planned scene in, generate the scene, set a look, export the film."""
        board = os.path.join(self.dir, "board.json")
        with open(board, "w", encoding="utf-8") as f:
            json.dump({"name": "Test film", "format": "16:9", "fps": 24, "scenes": [{"title": "Opening", "prompt": "a fox walks through snow", "seconds": 3, "first_image": {"prompt": "a fox in snow", "model": "zimage-turbo"}}],
                       "texts": [{"content": "The Fox", "start": 0.5, "dur": 2}]}, f)
        self.script("studio.py", "storyboard", board, "--generate", "--wait")
        pid = self.call("/api/studio/projects")["projects"][0]["id"]
        self.call("/api/studio/projects/%s/ops" % pid, {"ops": [{"op": "add_clip", "type": "image", "file": self.upload(self.picture)["token"], "dur": 2}, {"op": "project", "look": {"preset": "noirred"}}]})
        film = os.path.join(self.dir, "film.mp4")
        self.script("studio.py", "export", pid, "--out", film, "--scale", "0.25")
        p = probe(film)
        self.assertEqual((p["w"], p["h"], round(p["fps"])), (480, 270, 24))
        self.assertGreater(p["seconds"], 2.8)
        jobs = [j for j in self.call("/api/jobs") if (j.get("studio") or {}).get("project") == pid]
        self.assertEqual((len(jobs), {j["by"] for j in jobs}), (3, {"agent"}))          # start image, scene, film: the history says who asked for it
        page = self.finish(self.call("/api/jobs", {"mode": "image", "model": "zimage-turbo", "prompt": "a red fox"}, headers={"Origin": self.url}))
        self.assertEqual((page["source"], page["by"]), ("studio", None))
        self.assertEqual(self.comfy.errors, [])

    def test_loud_sound_is_not_distorted(self):
        """One audio track alone goes through the limiter as well, and it does not turn everything up again."""
        tone = os.path.join(self.dir, "tone.wav")
        ffmpeg("-f", "lavfi", "-i", "sine=frequency=220:duration=2", "-af", "volume=17dB", "-ar", "48000", "-ac", "2", tone)
        pid = self.call("/api/studio/projects", {"name": "Loud"})["id"]
        self.call("/api/studio/projects/%s/ops" % pid, {"ops": [{"op": "add_clip", "type": "image", "file": self.upload(self.picture)["token"], "dur": 2}, {"op": "add_clip", "type": "audio", "file": self.upload(tone)["token"], "start": 0, "vol": 3}]})
        film = os.path.join(self.dir, "loud.mp4")
        self.script("studio.py", "export", pid, "--out", film, "--scale", "0.25")
        r = subprocess.run(["ffmpeg", "-hide_banner", "-i", film, "-af", "volumedetect", "-vn", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8")
        peak = float(re.search(r"max_volume: (-?[0-9.]+) dB", r.stderr).group(1))
        self.assertTrue(-2.5 < peak < -0.4, "peak %s dB" % peak)

    def test_one_clip_that_cannot_be_generated_does_not_stop_the_others(self):
        pid = self.call("/api/studio/projects", {"name": "Half a film"})["id"]
        r = self.call("/api/studio/projects/%s/ops" % pid, {"ops": [
            {"op": "add_clip", "type": "image", "image": {"prompt": "a fox in snow", "model": "zimage-turbo"}, "dur": 2, "start": 0},
            {"op": "add_clip", "type": "audio", "speech": {"text": "Hello.", "voice": "Nobody"}, "start": 1, "name": "Narrator"}, {"op": "generate_all"}]})
        self.assertEqual([len(r["started"]), len(r["failed"])], [1, 1])
        self.assertIn("Nobody", r["failed"][0]["error"])
        doc = self.call("/api/studio/projects/" + pid)
        state = {c["type"]: c["gen"]["status"] for c in doc["clips"]}
        self.assertEqual(state["audio"], "error")
        self.assertIn(state["image"], ("running", "done"))          # the project knows about the job that did start
        self.finish({"id": r["started"][0]["job"]})
        # nothing could be started at all: an error, and the project stays as it was
        clip = next(c["id"] for c in doc["clips"] if c["type"] == "audio")
        self.assertEqual(self.code("/api/studio/projects/%s/ops" % pid, {"ops": [{"op": "generate", "id": clip}]}), 400)

    def test_storyboard_from_the_manual(self):
        """The example in references/studio.md has to work as it is printed there."""
        with open(os.path.join(REPO, "skills", "suprfox", "references", "studio.md"), encoding="utf-8") as f:
            board = re.search(r"```json\n(\{.*?)```", f.read(), re.S).group(1)
        for name in re.findall(r'"file": "([^"]+)"', board):
            path = os.path.join(self.dir, "manual", name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            ffmpeg("-f", "lavfi", "-i", "testsrc=s=640x384:d=8", *(["-frames:v", "1"] if not name.endswith(".mp4") else ["-pix_fmt", "yuv420p"]), path)
        with open(os.path.join(self.dir, "manual", "board.json"), "w", encoding="utf-8") as f:
            f.write(board)
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "studio.py"), "storyboard", "board.json"], cwd=os.path.join(self.dir, "manual"), env=self.env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        plan = json.loads(board)
        doc = self.call("/api/studio/projects/" + r.stdout.split()[0])
        self.assertEqual(len(doc["clips"]), len(plan["scenes"]) + len(plan["texts"]) + len(plan["images"]) + len(plan["audio"]) + 1)
        self.assertEqual([m["name"] for m in doc["cast"]], [m["name"] for m in plan["cast"]])

    def test_storyboard_of_still_images(self):
        """Pictures line up like scenes. A storyboard with a mistake leaves no half project behind."""
        board = os.path.join(self.dir, "stills.json")
        def run(scenes):
            with open(board, "w", encoding="utf-8") as f:
                json.dump({"name": "Stills", "scenes": scenes}, f)
            return subprocess.run([sys.executable, os.path.join(SCRIPTS, "studio.py"), "storyboard", board], env=self.env, capture_output=True, text=True, encoding="utf-8")
        r = run([{"title": "One", "file": self.picture, "seconds": 3, "motion": "zoom-in"}, {"title": "Two", "image": {"prompt": "a fox in snow", "model": "zimage-turbo"}, "seconds": 2, "xfade": 0.5}])
        self.assertEqual(r.returncode, 0, r.stderr)
        clips = self.call("/api/studio/projects/" + r.stdout.split()[0])["clips"]
        self.assertEqual([(c["name"], c["type"], c["track"], c["start"], c["dur"], c["fit"]) for c in clips], [("One", "image", "v1", 0, 3, "cover"), ("Two", "image", "v1", 2.5, 2, "cover")])
        self.assertEqual((clips[0]["motion"], clips[1]["gen"]["mode"]), ("zoom-in", "image"))
        before = len(self.call("/api/studio/projects")["projects"])
        r = run([{"title": "One", "file": self.picture}, {"title": "Two", "file": __file__}])
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(len(self.call("/api/studio/projects")["projects"]), before)


if __name__ == "__main__":
    unittest.main()
