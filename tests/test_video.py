"""Videos: the shape a start image gives them, more frames per second than ComfyUI's own node allows, clips that go on, and new edges around a video."""
import glob, json, os, shutil, subprocess, sys, tempfile, unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [REPO, os.path.join(REPO, "skills", "suprfox", "scripts")]
import suprfox as cli
from installer import models
from tests.fake_comfy import FakeComfy, ffmpeg, probe
from tests.test_packs import CLI, clean_env, material

BT709 = ("-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv")
X264 = ("-c:v", "libx264", "-crf", 6, "-pix_fmt", "yuv420p")
# HDR from a phone. Newer versions of ffmpeg take the notes about the colors from the frames, older ones from the options
PHONE = "setparams=range=tv:color_primaries=bt2020:color_trc=arib-std-b67:colorspace=bt2020nc"
HLG = ("-colorspace", "bt2020nc", "-color_primaries", "bt2020", "-color_trc", "arib-std-b67", "-color_range", "tv")


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg is missing")
class Videos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="suprfox_test_")
        cls.addClassCleanup(shutil.rmtree, cls.dir, True)
        material(cls.dir)
        for name, size in (("tall.png", "576x1024"), ("wide.png", "1024x576")):
            ffmpeg("-f", "lavfi", "-i", "testsrc2=size=%s:rate=1" % size, "-frames:v", 1, os.path.join(cls.dir, name))
        # White all over, so that black rows where the video should be stand out. The size is the one LTX makes for 9:16
        ffmpeg("-f", "lavfi", "-i", "color=white:size=704x1280:rate=24", "-t", 1, "-c:v", "libx264", "-pix_fmt", "yuv420p", os.path.join(cls.dir, "tall.mp4"))
        ffmpeg("-f", "lavfi", "-i", "color=white:size=1280x704:rate=24", "-t", 1, "-c:v", "libx264", "-pix_fmt", "yuv420p", os.path.join(cls.dir, "wide.mp4"))

    def go(self, packs, *command, ok=True, film=None):
        """Runs one command. Returns its new videos (path, width, height, frames per second), the graphs and what it said. film: what ComfyUI delivers."""
        names = models.expand(packs.split())
        out = tempfile.mkdtemp(prefix="out_", dir=self.dir)
        with FakeComfy(models.files_of(names, 16), [n for p in names for n in models.PACKS[p].get("nodes", [])], vram_gb=16) as c:
            c.film = film
            r = subprocess.run([sys.executable, CLI, *map(str, command), "--out", out], cwd=self.dir, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
                               env=clean_env(COMFY_HOST=c.url, SUPRFOX_CONFIG=os.path.join(out, "none.json"), SUPRFOX_TIER="16"))
            sent = next((n["inputs"]["file"] for g in c.graphs for n in g.values() if n["class_type"] == "LoadVideo"), None)
            self.sent = sent and shutil.copy(os.path.join(c.dir, sent), os.path.join(tempfile.mkdtemp(dir=out), "sent.mp4"))       # what the model got to see
        self.assertEqual((r.returncode == 0, c.errors), (ok, []), r.stdout[-600:] + r.stderr[-900:])
        made = [(p, probe(p)) for p in sorted(glob.glob(os.path.join(out, "*.mp4")))]
        return [(p, s["w"], s["h"], s["fps"]) for p, s in made], c.graphs, r.stdout + r.stderr

    def test_a_start_image_gives_the_shape(self):
        """An upright picture used to end up in a wide video, cropped to a strip."""
        for command, want in ((["i2v", "tall.png", "x"], "tall"), (["i2v", "wide.png", "x"], "wide"), (["i2v", "b.png", "x"], "square"), (["i2v", "tall.png", "x", "--aspect", "16:9"], "wide"),
                              (["i2v", "tall.png", "x", "--mp", "0.4"], "tall"), (["i2v", "tall.png", "x", "--loop"], "tall"), (["i2v", "tall.png", "x", "--loop", "--aspect", "1:1"], "square"),
                              (["flf2v", "tall.png", "wide.png", "x"], "tall"), (["flf2v", "tall.png", "wide.png", "x", "--width", "1280", "--height", "704"], "wide"), (["t2v", "x"], "wide")):
            with self.subTest(command=command):
                (_, w, h, _), = self.go("ltx", *command)[0]
                self.assertEqual("tall" if w < h else "wide" if w > h else "square", want, (w, h))
                self.assertEqual((w % 32, h % 32), (0, 0))
                self.assertAlmostEqual(w * h / 1e6, 0.4 if "0.4" in command else 0.9, delta=0.09)

    def test_width_alone(self):
        self.assertIn("--width and --height must be used together", self.go("ltx", "flf2v", "tall.png", "wide.png", "x", "--width", 1280, ok=False)[2])

    def test_eight_times_the_frames(self):
        """ComfyUI's node for videos stops at 120 frames per second. The result has the full rate all the same, and no frame twice."""
        n = (probe(os.path.join(self.dir, "v.mp4"))["n"] - 1) * 8 + 1
        for more, fps in ((), 192), (("--slowmo",), 24):
            with self.subTest(more=more):
                (path, w, h, rate), = self.go("interpolate", "vedit", "v.mp4", "", "--op", "interpolate", "--factor", 8, *more)[0]
                self.assertEqual((w, h, rate, probe(path)["n"]), (640, 360, fps, n))

    def test_night_names_what_is_there(self):
        """What the prompt leaves out can turn into something else, an old car into a modern one. So the language model describes the picture, also when nobody
        asked for a certain light."""
        for wish in ("", "moonlight"):
            with self.subTest(wish=wish):
                ask, paint = self.go("vedit-ltx rewrite", "vedit", "v.mp4", wish, "--op", "night", "--rewrite")[1]
                self.assertIn("every vehicle", json.dumps(ask))
                self.assertIn("A realistic nighttime scene of the same shot: A red fox sits in deep snow", json.dumps(paint))

    def test_extending_never_overwrites(self):
        (path, *_), = self.go("ltx", "extend", "v.mp4", "x", "--seconds", 2)[0]
        self.assertRegex(os.path.basename(path), r"^v_plus1_\d{8}_\d{6}\.mp4$")
        (again, *_), = self.go("ltx", "extend", path, "x", "--seconds", 2)[0]
        self.assertRegex(os.path.basename(again), r"^v_plus2_\d{8}_\d{6}\.mp4$", "it counts on instead of adding a second number")

    @staticmethod
    def fields(path):
        """The brightness of every frame of a video with 640 x 360 in 16 x 9 fields, 16 is black and 235 is white. The scaler of ffmpeg 9 would be off by up to 3."""
        raw = subprocess.run([shutil.which("ffmpeg"), "-v", "error", "-i", path, "-f", "rawvideo", "-pix_fmt", "yuv420p", "-"], capture_output=True, check=True).stdout
        return [[sum(sum(raw[at:at + 40]) for at in range(first, first + 40 * 640, 640)) / 1600 for y in range(9) for first in range(frame + y * 25600, frame + y * 25600 + 640, 40)]
                for frame in range(0, len(raw), 640 * 360 * 3 // 2)]

    def test_extending_keeps_the_brightness(self):
        """The models give the end of the video back darker, and the new part went on like that. It is evened out in the lights and in the shadows, also while the light
        changes. Black bars, which come back as gray, do not count, and what turns dark in the scene itself stays dark."""
        film, old, new, other = (os.path.join(self.dir, n) for n in ("film.mp4", "old.mp4", "new.mp4", "other.mp4"))
        bars = "drawbox=w=iw:h=40:color=%s:t=fill,drawbox=y=ih-40:w=iw:h=40:color=%s:t=fill"
        ffmpeg("-f", "lavfi", "-i", "testsrc2=size=640x360:rate=24", "-vf", "fade=t=out:start_frame=30:nb_frames=160," + bars % ("black", "black"), "-frames:v", 96, *X264, *BT709, film)
        ffmpeg("-i", film, "-frames:v", 48, *X264, *BT709, old)
        ffmpeg("-i", film, "-vf", "trim=start_frame=39,setpts=PTS-STARTPTS,lutyuv=y=val*0.93-3,%s,fade=t=out:start_frame=37:nb_frames=12" % (bars % ("0x040404", "0x040404")), *X264, *BT709, new)
        (path, *_), = self.go("ltx", "extend", old, "x", "--seconds", 2, film=new)[0]
        want, got = self.fields(film), self.fields(path)
        self.assertEqual(len(got), 96)
        for i in range(76):                                                                         # up to the fade
            self.assertLess(max(abs(a - b) for a, b in zip(want[i][16:128], got[i][16:128])), 2.5, "frame %d" % i)
        self.assertLessEqual(max(got[-1]), 17, "it ends in black")
        ffmpeg("-f", "lavfi", "-i", "mandelbrot=size=640x360:rate=24", "-frames:v", 57, *X264, *BT709, other)      # nothing the two have in common: it stays as it is
        (path, *_), = self.go("ltx", "extend", old, "x", "--seconds", 2, film=other)[0]
        for a, b in zip(self.fields(other)[9:], self.fields(path)[48:]):
            self.assertLess(max(abs(x - y) for x, y in zip(a, b)), 3)

    def test_extending_out_of_the_dark(self):
        """A video that ends almost in black only shows what the model does to the dark. Taken over for everything, the daylight that came back afterwards glared."""
        film, old, new = (os.path.join(self.dir, n) for n in ("dawn.mp4", "dusk.mp4", "dawn_new.mp4"))
        ffmpeg("-f", "lavfi", "-i", "testsrc2=size=640x360:rate=24", "-filter_complex", "split[a][b];[a]trim=end_frame=60,fade=t=out:start_frame=20:nb_frames=22[c];"
               "[b]trim=start_frame=60:end_frame=96,setpts=PTS-STARTPTS[d];[c][d]concat=n=2:v=1:a=0", *X264, *BT709, film)
        ffmpeg("-i", film, "-frames:v", 48, *X264, *BT709, old)
        ffmpeg("-i", film, "-vf", "trim=start_frame=39,setpts=PTS-STARTPTS,lutyuv=y='if(lt(val,60),(val+1.2)/1.11,val-4)'", *X264, *BT709, new)     # measured on a clip that ended in black
        (path, *_), = self.go("ltx", "extend", old, "x", "--seconds", 2, film=new)[0]
        want, got = self.fields(film), self.fields(path)
        self.assertEqual(len(got), 96)
        for i in range(96):
            self.assertLess(max(abs(a - b) for a, b in zip(want[i], got[i])), 3, "frame %d" % i)

    def test_hdr_keeps_its_brightness(self):
        """A gray card and white paper the way a phone records them in HDR. They used to come out darker than any player shows them."""
        if not cli.ff_has("zscale"):
            self.skipTest("this ffmpeg lacks the zscale filter")
        phone, plain = os.path.join(self.dir, "phone.mp4"), os.path.join(self.dir, "plain.mp4")
        ffmpeg("-f", "lavfi", "-i", "color=size=640x360:rate=24,format=yuv420p10le,geq=lum='if(lt(X,320),397,721)':cb=512:cr=512," + PHONE, "-frames:v", 2, "-c:v", "libx264", "-crf", 6,
               "-pix_fmt", "yuv420p10le", *HLG, phone)
        ffmpeg("-i", phone, "-vf", cli.bt709_vf(phone, 360), *X264, plain)
        row = self.fields(plain)[0]
        self.assertAlmostEqual(row[2], 109, delta=4)            # 26 of the 203 cd/m2 of the paper
        self.assertGreater(row[13], 195)

    def test_extending_keeps_the_colors(self):
        """Whatever a video was recorded in, the model sees its colors the way a player shows them, and both parts have the same ones. Without a note about its colors red turned
        to orange at the seam, and older versions of ffmpeg lost that note with the first extension."""
        def note(path):
            return subprocess.run([shutil.which("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=color_space", "-of", "csv=p=0", path],
                                  capture_output=True, text=True, check=True).stdout.strip()

        def model(sent, dst):                                   # reads the note like ComfyUI does, and goes on for two seconds
            ffmpeg("-i", sent, "-vf", "scale=in_color_matrix=%s,format=gbrp,scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,fps=24,tpad=stop_mode=clone:stop=48"
                   % ("bt709" if note(sent) == "bt709" else "bt601"), *X264, *BT709, dst)

        def stripes(path, frame):                               # red, green and blue, each as it is on the screen
            self.assertEqual(note(path), "bt709")
            return list(subprocess.run([shutil.which("ffmpeg"), "-v", "error", "-i", path, "-vf", "trim=start_frame=%d:end_frame=%d,setpts=PTS-STARTPTS,"
                                        "scale=1:3:flags=neighbor:in_color_matrix=bt709,format=rgb24" % (frame, frame + 1), "-f", "rawvideo", "-"], capture_output=True, check=True).stdout)
        old, plain = os.path.join(self.dir, "colors.mp4"), [255, 0, 0, 0, 255, 0, 0, 0, 255]
        for name, (w, h), matrix, form, tags in (
                ("no note", (1280, 720), "bt709", "yuv420p", ("-bsf:v", "h264_metadata=colour_primaries=2:transfer_characteristics=2:matrix_coefficients=2")),
                ("television", (640, 480), "bt601", "yuv420p", ("-colorspace", "smpte170m", "-color_primaries", "smpte170m", "-color_trc", "smpte170m")),
                ("HDR", (1280, 720), "bt2020", "yuv420p10le", HLG)):
            with self.subTest(name):
                ffmpeg("-f", "lavfi", "-i", ";".join("color=%s:s=%dx%d:r=24,format=gbrp[%s]" % (c, w, h // 3, c) for c in ("red", "lime", "blue")) + ";[red][lime][blue]vstack=inputs=3",
                       "-vf", "scale=out_color_matrix=%s:out_range=tv,format=%s%s" % (matrix, form, "," + PHONE if name == "HDR" else ""), "-frames:v", 48, "-c:v", "libx264", "-crf", 6, "-pix_fmt", form, *tags, old)
                for family in ("ltx", "h3"):
                    (path, *_), = self.go(family, "extend", old, "x", "--seconds", 2, "--model", family, film=model)[0]
                    first, last, after = (stripes(path, i) for i in (0, 47, 48))
                    self.assertLess(max(abs(a - b) for a, b in zip(last, after)), 6, "the seam: %s %s" % (last, after))
                    if name != "HDR" or cli.ff_has("zscale"):
                        self.assertLess(max(abs(a - b) for a, b in zip(plain * 2, first + after)), 12, "the colors: %s %s" % (first, after))

    @staticmethod
    def light(path, w, h, x, y):
        """Average brightness of a part of the first frame, 0 to 255."""
        return subprocess.run([shutil.which("ffmpeg"), "-v", "error", "-i", path, "-frames:v", "1", "-vf", "crop=%d:%d:%d:%d,scale=1:1:flags=area,format=gray" % (w, h, x, y), "-f", "rawvideo", "-"],
                              capture_output=True, check=True).stdout[0]

    def test_new_edges_lie_where_they_should(self):
        """The video keeps its full height or width and goes where it is told, in what the model gets as well as in the result. It used to end a few rows
        too early there, and black rows stayed above and below it."""
        for name, aspect, place in (("tall.mp4", "16:9", None), ("tall.mp4", "16:9", "left"), ("tall.mp4", "16:9", "right"), ("wide.mp4", "21:9", None),
                                    ("wide.mp4", "9:16", None), ("wide.mp4", "9:16", "top"), ("wide.mp4", "9:16", "bottom")):
            with self.subTest(name=name, aspect=aspect, place=place):
                (path, W, H, _), = self.go("vedit-ltx", "vedit", name, "", "--op", "outpaint", "--aspect", aspect, *(["--position", place] if place else []))[0]
                w, h = (704, 1280) if name == "tall.mp4" else (1280, 704)
                x, y = {"left": 0, "right": W - w}.get(place, (W - w) // 2), {"top": 0, "bottom": H - h}.get(place, (H - h) // 2)
                self.assertGreater((W - w) + (H - h), 300)
                for film in (self.sent, path):
                    s = probe(film)
                    kx, ky = s["w"] / W, s["h"] / H
                    if W > w:           # the outermost rows of the video, away from its soft edge to the new area
                        rim = [(w * kx / 2, 4, (x + w / 4) * kx, at) for at in (0, s["h"] - 4)]
                    else:
                        rim = [(4, h * ky / 2, at, (y + h / 4) * ky) for at in (0, s["w"] - 4)]
                    self.assertGreater(min(self.light(film, *spot) for spot in rim), 240, "a gap at the rim")
                    if film == self.sent:                                                       # the new area is gray there
                        new = [(20, s["h"] / 2, at * kx, s["h"] / 4) for at in (x - 60, x + w + 40) if 0 < at < W] if W > w else [(s["w"] / 2, 20, s["w"] / 4, at * ky) for at in (y - 60, y + h + 40) if 0 < at < H]
                        self.assertEqual(len(new), 1 if place else 2)
                        self.assertLess(max(self.light(film, *spot) for spot in new), 140)

    def test_places_that_make_no_sense(self):
        self.assertIn("can only be left, center or right", self.go("vedit-ltx", "vedit", "tall.mp4", "", "--op", "outpaint", "--aspect", "16:9", "--position", "top", ok=False)[2])
        self.assertIn("can only be top, center or bottom", self.go("vedit-ltx", "vedit", "wide.mp4", "", "--op", "outpaint", "--aspect", "9:16", "--position", "left", ok=False)[2])


if __name__ == "__main__":
    unittest.main()
