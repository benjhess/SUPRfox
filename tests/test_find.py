"""The search in the history and in the log, without a server."""
import os, sys, tempfile, time, unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "server"))
import find

DAY = time.mktime((2026, 12, 20, 12, 0, 0, 0, 0, -1))
MODELS = {"klein": "FLUX.3 Klein", "ace-flash": "ACE Music V1 Flash", "drama3": "Drama 3", "bandit-v2": "Bandit v2 (split stems)", "ltx": "LTX-2.5", "h3": "MiniMax H3"}


def job(i, **more):
    return dict({"id": "job%d" % i, "source": "studio", "kind": "image", "cmd": "image", "model": "klein", "prompt": "", "args": {}, "status": "done", "created": DAY + i * 3600,
                 "finished": DAY + i * 3600 + 5, "files": [{"name": "klein_%d.png" % i}], "seed": 1000 + i}, **more)


JOBS = [
    job(1, prompt="A red fox in the snowy forest", args={"steps": 8, "aspect": "1:1", "mp": 1.0}, seed=123456789),
    job(2, prompt="Mädchen mit rotem Schal\nauf der Straße", args={"steps": 30, "width": 1024, "height": 768, "cfg": 4.0}),
    job(3, kind="audio", cmd="music", model="ace-flash", prompt="calm piano, warm female vocal", args={"title": "Winter Song", "seconds": 120.0, "key": "C", "vocals": True, "vocal": "female"},
        params={"lyrics": "The fox runs through the night\nand nobody sees it"}, files=[{"name": "ace_3.mp3"}]),
    job(4, kind="audio", cmd="speech", model="drama3", prompt="Anna: Hello, how are you?", args={"voice_names": "Anna, Paul", "language": "auto"}, files=[{"name": "drama3_4.flac"}]),
    job(5, kind="audio", cmd="stems", model="bandit-v2", prompt="Split stems: trailer.mp4", files=[{"name": "trailer Speech.flac"}]),
    job(6, kind="video", cmd="vedit", model="ltx", source="agent", prompt="a cat", args={"op": "replace", "azimuth": 30.0, "scale": 2.0},
        inputs=[{"label": "Source video", "name": "suprfox_a1b2c3d4_street.mp4"}], files=[{"name": "ltx_6.mp4"}]),
    job(7, kind="video", cmd="t2v", model="h3", source="agent", prompt="studio light, an old man", args={"aspect": "9:16", "seconds": 5, "lora": "ink:0.8", "keyframe": ["0:C:\\Users\\me\\harbor.png"]},
        files=[{"name": "h3_7.mp4"}], studio={"project": "p1"}),
    job(8, kind="audio", cmd="music", model="ace-flash", prompt="slow strings", args={"key": "C#", "vocal": "male"}, files=[{"name": "ace_8.mp3"}]),
]


class History(unittest.TestCase):
    def setUp(self):
        self.history = find.History(lambda j: MODELS[j["model"]], lambda j: "Replace" if j["args"].get("op") == "replace" else "", {"p1": "Harbor Lights"}.get)

    def search(self, q="", only=None, **page):
        return self.history.search(JOBS[::-1], q, only, **page)

    def hits(self, *args, **more):
        return sorted(int(j["id"][3:]) for j in self.search(*args, **more)["jobs"])

    def test_queries(self):
        every = [1, 2, 3, 4, 5, 6, 7, 8]
        for q, want in {
            "": every, "  ": every, "|": every, '"': every, "-": every,
            "fox": [1, 3], "FOX": [1, 3], "fox snow": [1], "fox, snow": [1], '"red fox"': [1], '"fox red"': [], "fox|cat": [1, 3, 6], "fox -snow": [3],
            # parts of a word count unless it starts with ^, a setting is always compared from the beginning of a word
            "low": [8], "^low": [], "^slow": [8], '^"slow str"': [8], "title:inter": [3], "title:^inter": [], "vocal:male": [8], "vocal:fem": [3], "^": [],
            "madchen": [2], "Mädchen": [2], "strasse": [2], "STRASSE": [2], '"schal auf"': [2],
            # what kind it is, how it was made and with which model
            "image": [1, 2], "video": [6, 7], "music": [3, 8], "speech": [4, 5], "stems": [5], "replace": [6], "klein": [1, 2], "h3": [7], "ltx": [6], "minimax h3": [7],
            # settings and other fields by name
            "steps:8": [1], "steps:3": [], "cfg:4": [2], "cfg:4.0": [2], "steps:": [1, 2], "-steps:": [3, 4, 5, 6, 7, 8], "key:c": [3], "key:c#": [8], "lora:": [7], "lora:ink": [7],
            "model:klein": [1, 2], "title:winter": [3], "lyrics:fox": [3], "voice:paul": [4], "by:agent": [6, 7], "cmd:vedit": [6], "file:mp3": [3, 8],
            # the text in front of a colon is not always a field
            "anna:": [4], "http://x": [],
            # numbers count as a whole, a long one also by its beginning
            "1024x768": [2], "1024×768": [2], "12345": [1], "seed:1234567": [1], "seed:234567": [], "8": [], "9:16": [7],
            "portrait": [], "orientation:portrait": [7], "orientation:landscape": [2], "orientation:square": [1],
            "2026-12-20": every, "20.12.2026": every, "12/20/2026": every, "date:2026-12": every, "date:2025": [],
            # the project a clip belongs to, and the files that went in, without the characters in front that nobody has ever seen
            "harbor lights": [7], "project:harbor": [7], "harbor.png": [7], "street": [6], "suprfox": [], "a1b2c3d4": [],
            # nothing that would bring up half of the history: parts of words, settings left alone, options without an effect
            "age": [], "auto": [], "studio": [7], "azimuth:": [], "scale:2": [],
            # only the form knows that nobody sings
            "instrumental": [8],
        }.items():
            with self.subTest(q=q):
                self.assertEqual(self.hits(q), want)

    def test_what_people_call_a_size(self):
        sized = lambda kind, w, h: job(9, kind=kind, files=[{"name": "x", "w": w, "h": h}])
        for kind, w, h, want in (("video", 1920, 1088, "1920x1088 (1080p, Full HD)"), ("video", 704, 1280, "704x1280 (720p)"), ("video", 3840, 2160, "3840x2160 (2160p, 4K)"), ("video", 768, 512, "768x512"),
                                 ("image", 2688, 1536, "2688x1536 (2K)"), ("image", 1104, 736, "1104x736")):
            self.assertEqual(dict(find.fields(sized(kind, w, h)))["size"], want)
        for q, want in {"1080p": 1, "full hd": 1, "1080": 1, "1920x1088": 1, "size:1080p": 1, "720p": 0, "4k": 0}.items():
            self.assertEqual(self.history.search([sized("video", 1920, 1088)], q)["total"], want, q)

    def test_types(self):
        types = [find.job_type(j) for j in JOBS] + [find.job_type({"kind": "audio", "cmd": "voice"})]
        self.assertEqual(types, ["image", "image", "music", "speech", "stems", "video", "video", "music", "speech"])

    def test_filters(self):
        self.assertEqual(self.hits(only={"type": "music"}), [3, 8])
        self.assertEqual(self.hits(only={"type": "all", "model": ""}), [1, 2, 3, 4, 5, 6, 7, 8])
        self.assertEqual((self.hits(only={"model": "klein"}), self.hits(only={"model": "FLUX.3 Klein"})), ([1, 2], [1, 2]), "by key and by name")
        self.assertEqual((self.hits(only={"cmd": "vedit"}), self.hits(only={"cmd": "vedit:replace"}), self.hits(only={"cmd": "vedit:remove"})), ([6], [6], []))
        self.assertEqual(self.hits("fox", {"type": "image"}), [1])
        self.assertEqual(self.hits(kind="audio"), [3, 4, 5, 8])
        self.assertEqual(self.hits(after=JOBS[5]["created"]), [6, 7, 8])

    def test_counts_leave_the_other_choices_on_offer(self):
        facets = {k: dict(v) for k, v in self.search("", {"type": "video"})["facets"].items()}
        self.assertEqual(facets["type"], {"image": 2, "video": 2, "music": 2, "speech": 1, "stems": 1}, "otherwise there would be no way to another type")
        self.assertEqual((facets["model"], facets["by"]), ({"LTX-2.5": 1, "MiniMax H3": 1}, {"agent": 2}), "only what goes with the chosen type")

    def test_pages(self):
        seen, before = [], 1e12
        while True:
            r = self.search(before=before, limit=3)
            seen += [j["id"] for j in r["jobs"]]
            self.assertEqual(r["total"], 8)
            if not r["more"]:
                break
            before = r["jobs"][-1]["created"]
        self.assertEqual(seen, [j["id"] for j in JOBS[::-1]])

    def test_reasons(self):
        self.assertEqual(self.search()["found"], [])
        self.assertEqual(self.search("fox night")["found"], [[["lyrics", "The fox runs through the night and nobody sees it"]]])
        self.assertEqual(self.search("strasse")["found"], [[["prompt", "Mädchen mit rotem Schal auf der Straße"]]], "the text as it was written")
        self.assertEqual(self.search("steps:30 scarf|schal")["found"], [[["steps", "30"], ["prompt", "Mädchen mit rotem Schal auf der Straße"]]])
        long = job(9, prompt="word " * 60 + "needle " + "word " * 60)
        (field, text), = self.history.search([long], "needle")["found"][0]
        self.assertTrue(field == "prompt" and text.startswith("… word") and " needle " in text and text.endswith("word …") and len(text) < 120, text)

    def test_a_job_that_changes_is_read_again(self):
        late = job(9, prompt="first", files=[])
        self.assertEqual(self.history.search([late], "ltx_9")["total"], 0)
        late["files"] = [{"name": "ltx_9.mp4"}]
        self.assertEqual((self.history.search([late], "ltx_9")["total"], self.history.search([late], "1280x704")["total"]), (1, 0))
        late["files"][0].update(w=1280, h=704)
        self.assertEqual(self.history.search([late], "1280x704")["total"], 1)


class Log(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "log.jsonl")

    def fill(self, count, **more):
        log = find.Log(self.path, **more)
        self.addCleanup(log.close)
        for n in range(1, count + 1):
            log.add({"n": n, "t": DAY + n, "src": ("studio", "job", "comfy")[n % 3], "text": "line %d of Größe %s" % (n, "even" if n % 2 == 0 else "odd"), "job": "job%d" % (n % 5)})
        return log

    def numbers(self, log, *args, **more):
        return [e["n"] for e in log.search(*args, **more)["lines"]]

    def test_search(self):
        log = self.fill(30)
        self.assertEqual(self.numbers(log), list(range(1, 31)))
        self.assertEqual(self.numbers(log, "GROSSE even", src=("job",)), [4, 10, 16, 22, 28])
        self.assertEqual((self.numbers(log, "3"), self.numbers(log, '"line 3"')), ([3], [3, 30]), "a number counts as a whole, text also while it is being typed")
        self.assertEqual(self.numbers(log, "text:line"), [], "there are no fields here")
        r = log.search("odd", limit=4)
        self.assertEqual(([e["n"] for e in r["lines"]], r["more"]), ([23, 25, 27, 29], True), "the newest ones, in the order they were written")
        r = log.search("odd", before=9, limit=4)
        self.assertEqual(([e["n"] for e in r["lines"]], r["more"]), ([1, 3, 5, 7], False))

    def test_it_never_grows_beyond_two_files(self):
        log = self.fill(400, size=4000)
        sizes = [os.path.getsize(p) for p in (self.path, log.old) if os.path.exists(p)]
        self.assertTrue(len(sizes) == 2 and max(sizes) < 4300, sizes)
        numbers = self.numbers(log, limit=1000)
        self.assertEqual(numbers, list(range(numbers[0], 401)), "the old file and the new one without a gap")
        self.assertGreater(len(numbers), 40)

    def test_a_deleted_job_leaves_no_lines(self):
        log = self.fill(400, size=20000)
        have = self.numbers(log, limit=1000)
        log.drop("job3")
        self.assertEqual(self.numbers(log, limit=1000), [n for n in have if n % 5 != 3])
        log.add({"n": 401, "t": DAY, "src": "studio", "text": "goes on", "job": None})
        self.assertEqual(self.numbers(log)[-1], 401)

    def test_a_line_that_was_cut_off(self):
        self.fill(3).close()
        with open(self.path, "a", encoding="utf-8") as f:
            f.write('{"n": 4, "t": 1, "src": "job", "te')
        self.assertEqual(self.numbers(find.Log(self.path)), [1, 2, 3])

    def test_what_a_file_has_gained(self):
        for new, old, want in ((["a", "b", "c"], ["x", "a", "b"], ["c"]), (["a", "b"], ["a", "b"], []), (["c", "d"], ["a", "b"], ["c", "d"]), (["a"], [], ["a"]), ([], ["a"], []),
                               (["a", "a", "b"], ["b", "a"], ["a", "b"])):
            self.assertEqual(find.unseen(new, old), want, (new, old))


if __name__ == "__main__":
    unittest.main()
