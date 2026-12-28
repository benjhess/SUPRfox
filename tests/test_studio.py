"""The editing rules of the Studio (gst.py), without a server."""
import os, shutil, subprocess, sys, tempfile, unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "skills", "suprfox", "scripts"))
import gst, studio


def entry(token):
    return {"name": token, "token": token, "url": "/" + token, "type": "video", "dur": 8.0, "w": 1280, "h": 720, "audio": True}


class Editing(unittest.TestCase):
    def row(self, doc):
        return sorted((c for c in doc["clips"] if c["track"] == "v1"), key=lambda c: c["start"])

    def test_no_gap_behind_a_crossfade_when_a_scene_gets_its_real_length(self):
        """Generated videos are a frame longer than asked (5.04 s instead of 5). The clips behind them move along and stay joined."""
        doc = gst.new_project("Test")
        scene = lambda n, s: {"op": "add_clip", "type": "scene", "title": n, "prompt": n, "seconds": s}
        gst.apply_ops(doc, [scene("one", 5), scene("two", 6), {"op": "add_clip", "type": "video", "file": "three.mp4", "dur": 4}], entry)
        one, two, three = self.row(doc)
        gst.apply_ops(doc, [{"op": "crossfade", "id": two["id"], "dur": 0.6}], entry)
        for c, secs in ((one, 5.04), (two, 6.04)):
            gst.set_src(doc, c, dict(entry(c["id"]), dur=secs), "job")
        gst.tidy(doc)
        one, two, three = self.row(doc)
        self.assertAlmostEqual(one["start"] + one["dur"] - two["start"], 0.6, 2)          # the crossfade keeps its length
        self.assertAlmostEqual(two["start"] + two["dur"], three["start"], 2)

    def test_longer_scene_moves_the_rest_along(self):
        doc = gst.new_project("Test")
        gst.apply_ops(doc, [{"op": "add_clip", "type": "scene", "prompt": "one", "seconds": 5}, {"op": "add_clip", "type": "scene", "prompt": "two", "seconds": 5}], entry)
        gst.apply_ops(doc, [{"op": "update_clip", "id": self.row(doc)[0]["id"], "set": {"seconds": 8}}], entry)
        self.assertEqual([(c["start"], c["dur"]) for c in self.row(doc)], [(0, 8), (8, 5)])

    def test_removing_a_clip_next_to_crossfades(self):
        """Three clips of 4 s joined by crossfades of 1 s: 0 to 4, 3 to 7, 6 to 10. Whichever goes, the others neither overlap without a crossfade nor leave a gap."""
        for gone, expected in ((0, [(0, 4), (3, 4)]), (1, [(0, 4), (4, 4)]), (2, [(0, 4), (3, 4)])):
            doc = gst.new_project("Test")
            gst.apply_ops(doc, [{"op": "add_clip", "type": "video", "file": "%d.mp4" % i, "dur": 4} for i in range(3)], entry)
            for c in self.row(doc)[1:]:
                gst.apply_ops(doc, [{"op": "crossfade", "id": c["id"], "dur": 1}], entry)
            self.assertEqual([(c["start"], c["dur"]) for c in self.row(doc)], [(0, 4), (3, 4), (6, 4)])
            gst.apply_ops(doc, [{"op": "remove_clip", "id": self.row(doc)[gone]["id"], "ripple": True}], entry)
            gst.tidy(doc)
            self.assertEqual([(c["start"], c["dur"]) for c in self.row(doc)], expected, "clip %d removed" % gone)

    def test_another_file_for_a_clip(self):
        """update_clip with a file: the clip stays where it is, a shorter file shortens it, and the file joins the earlier versions, so generating again does not lose it."""
        kinds = {"png": "image", "mp4": "video", "flac": "audio"}
        lengths = {"short.mp4": 3.0, "song.flac": 60.0}
        def files(token):
            kind = kinds[token.rsplit(".", 1)[1]]
            return dict(entry(token), type=kind, dur=None if kind == "image" else lengths.get(token, 8.0), audio=kind != "image")
        doc = gst.new_project("Test")
        gst.apply_ops(doc, [{"op": "add_clip", "type": "scene", "title": "Opening", "prompt": "one", "seconds": 5}, {"op": "add_clip", "type": "image", "image": {"prompt": "a boat"}, "dur": 4, "start": 6},
                            {"op": "add_clip", "type": "video", "file": "long.mp4", "start": 12, "off": 5, "dur": 3}, {"op": "add_clip", "type": "text", "text": "The End", "start": 1, "dur": 2}], files)
        scene, picture, video, title = (next(c for c in doc["clips"] if c["type"] == t) for t in ("scene", "image", "video", "text"))
        gst.set_src(doc, scene, files("take1.mp4"), "job1")
        swap = lambda c, f, **more: gst.apply_ops(doc, [dict({"op": "update_clip", "id": c["id"], "file": f}, **more)], files)
        swap(scene, "short.mp4")
        self.assertEqual((scene["src"]["token"], scene["dur"], scene["title"]), ("short.mp4", 3, "Opening"))
        self.assertEqual([t["file"]["token"] for t in scene["gen"]["takes"]], ["take1.mp4", "short.mp4"])
        swap(picture, "candle.png", set={"dur": 6})
        self.assertEqual((picture["src"]["token"], picture["start"], picture["dur"], [t["file"]["token"] for t in picture["gen"]["takes"]]), ("candle.png", 6, 6, ["candle.png"]))
        swap(video, "short.mp4")          # 5 s into a file of 3 s is not possible, so the clip shows all of it
        self.assertEqual((video["off"], video["dur"], video["start"], video["name"]), (0, 3, 15, "short.mp4"))          # 15: the scene before it got 3 s longer
        for clip, wrong in ((scene, "candle.png"), (picture, "long.mp4"), (video, "song.flac"), (title, "candle.png")):
            with self.assertRaises(ValueError):
                swap(clip, wrong)
        scene["gen"]["status"] = "running"
        with self.assertRaises(ValueError):
            swap(scene, "long.mp4")

    def test_waiting_is_not_running(self):
        """The project says "running" as soon as a job was sent. The command line looks into the queue."""
        clip = {"type": "scene", "gen": {"status": "running", "job": "a", "params": {}}, "refs": {"first": {"status": "running", "job": "b"}}}
        self.assertEqual(studio.state(clip, {"a": "queued", "b": "running"}), "queued, Start image running")
        self.assertEqual(studio.state(clip, {"a": "running", "b": "queued"}), "running, Start image queued")


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg is missing")
class Export(unittest.TestCase):
    """Every picture of the test video carries its number as a pattern of bars. So the export can be checked picture by picture."""
    W, H, BITS = 160, 32, 8

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name

    def video(self, rate, count=200):
        path = os.path.join(self.dir, "source%d.mp4" % rate)
        rows = (b"".join((b"\xe0" if n >> k & 1 else b"\x20") * (self.W // self.BITS) for k in range(self.BITS)) * self.H for n in range(count))
        subprocess.run([shutil.which("ffmpeg"), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", "%dx%d" % (self.W, self.H), "-r", str(rate), "-i", "-",
                        "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", path], input=b"".join(rows), check=True)
        return path

    def numbers(self, source, fps, start, seconds, cuts=(), off=0.0, speed=1):
        """Numbers of the pictures in the exported film, None for black."""
        doc = gst.new_project("Test", fps=fps)
        doc["width"], doc["height"] = self.W, self.H
        gst.apply_ops(doc, [{"op": "add_clip", "type": "video", "file": source, "start": start, "dur": seconds, "off": off, "speed": speed}], lambda t: dict(entry(t), dur=99.0, audio=False))
        for at in cuts:
            gst.split(doc, max(doc["clips"], key=lambda c: c["start"])["id"], at)
        out = os.path.join(self.dir, "film.mp4")
        subprocess.run(gst.export_plan(doc, lambda t: t, self.dir, out, "", ffmpeg=shutil.which("ffmpeg"))[0], check=True, stdout=subprocess.DEVNULL)
        raw = subprocess.run([shutil.which("ffmpeg"), "-v", "error", "-i", out, "-f", "rawvideo", "-pix_fmt", "gray", "-"], check=True, capture_output=True).stdout
        size, bar = self.W * self.H, self.W // self.BITS
        rows = [raw[i + size // 2:i + size // 2 + self.W] for i in range(0, len(raw), size)]
        return [None if max(row) < 24 else sum((row[k * bar + bar // 2] > 128) << k for k in range(self.BITS)) for row in rows]

    def test_no_picture_lost_or_doubled_at_a_cut(self):
        """5.0833 s is picture 122 at 24 per second. Rounded, it once fell on picture 121: the clip lost its first picture and showed the last one twice."""
        for rate in (24, 25, 30, 60):
            source = self.video(rate)
            cuts = [n / rate for n in (17, 35, 54, 74, 95, 117, 122, 128)]
            self.assertEqual(self.numbers(source, rate, 0, 150 / rate, cuts), list(range(150)), "%d pictures per second" % rate)
            for start in (1.25, 0.777, 0.313):               # between two pictures of the film, at 30 per second exactly in the middle
                got, black = self.numbers(source, rate, start, 2, (start + 0.5, start + 1.237), off=0.5), int(start * rate + 0.5)
                self.assertAlmostEqual(got[black], 0.5 * rate, delta=1)
                self.assertEqual(got, [None] * black + list(range(got[black], got[black] + len(got) - black)), "%d per second from %s s" % (rate, start))

    def test_cuts_change_nothing_at_another_rate_or_speed(self):
        source = self.video(24)
        for fps, speed in ((30, 1), (60, 1), (24, 0.5), (24, 2), (24, 1.5)):
            whole = self.numbers(source, fps, 0, 3, speed=speed)
            self.assertEqual(len(whole), 3 * fps)
            self.assertEqual(self.numbers(source, fps, 0, 3, [n / fps for n in (13, 29, 46, 64)], speed=speed), whole, "%d per second, speed %s" % (fps, speed))
            self.assertTrue(all(abs(n - i / fps * 24 * speed) <= 0.5 for i, n in enumerate(whole)), whole)


if __name__ == "__main__":
    unittest.main()
