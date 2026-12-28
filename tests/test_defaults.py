"""What runs when nobody names a model, an engine or a way to use reference images: something that is installed, in the preferred order."""
import json, os, shlex, shutil, subprocess, sys, tempfile, unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [REPO, os.path.join(REPO, "skills", "suprfox", "scripts")]
import suprfox as cli
from installer import models
from tests.fake_comfy import FakeComfy, ffmpeg, phone_photo
from tests.test_packs import CLI, clean_env, material

# packs, command, a file name that must be in the graph (or the text of the error message)
RUNS = [
    ("zimage-turbo", 'image "a red fox"', "z_image_turbo"),
    ("moss zimage-turbo", 'image "a red fox"', "z_image_turbo"),
    ("krea-uncensored", 'image "a red fox"', "krea2"),
    ("qwen klein", 'image "a red fox"', "flux3-image-klein"),
    ("qwen klein", 'inpaint a.png m.png "a red umbrella"', "qwen_image"),
    ("klein", 'inpaint a.png m.png "a red umbrella"', "flux3-image-klein"),
    ("zimage-turbo", 'inpaint a.png m.png "a red umbrella"', "z_image_turbo"),
    ("zimage-turbo klein", 'inpaint a.png m.png "a red umbrella"', "flux3-image-klein"),
    ("zimage-control", 'inpaint a.png m.png "a red umbrella"', "zimagefuncontrolnet"),
    ("moss krea", 'edit a.png "make it night"', "moss"),
    ("ltx-uncensored", 't2v "a red fox"', "uncensored"),
    ("h3-ref", 't2v "a woman like <Picture 1>" --ref a.png', "minimax_h3"),
    ("ace-flash", 'music "lofi piano" --instrumental', "ace"),
    ("zimage-turbo", 'edit a.png "make it night" --model zimage-turbo', "z_image_turbo"),
    ("zimage-turbo klein", 'edit a.png "make it night" --model zimage-turbo', "flux3-image-klein"),
    ("vedit-ltx select", 'vedit v.mp4 "a red umbrella" --op replace --text umbrella', "edit_anything"),
    ("vedit-ltx select", 'vedit v.mp4 "" --op remove --text umbrella', "in-outpainting"),
    ("vedit-ltx select", 'vedit v.mp4 "a beach" --op background', "in-outpainting"),
    ("vedit-ltx", 'vedit v.mp4 "" --op outpaint --aspect 21:9', "in-outpainting"),
    ("vedit-ltx h3-ref h3-control select", 'vedit v.mp4 "a red umbrella" --op replace --text umbrella', "minimax_h3"),
    ("recam", 'vedit v.mp4 "" --op angle', "recammaster"),
    ("foley-ltx", 'vedit v.mp4 "rain" --op foley', "foley"),
]
FAILS = [
    ("zimage-turbo", 'edit a.png "make it night"', "manage.py models add klein. Without it, --model zimage-turbo can redraw the whole picture"),
    ("zimage-turbo", 'inpaint a.png m.png "a red umbrella" --ref b.png', "cannot look at reference images"),
    ("krea", 'inpaint a.png m.png "a red umbrella" --model krea', "cannot repaint an area. These can: "),
    ("zimage-turbo", 'inpaint a.png m.png "a red umbrella" --context 0.5', "manage.py models add zimage-control"),
    ("klein", 'inpaint a.png m.png "a red umbrella" --context 0.5', "only works with zimage-turbo"),
    ("zimage-turbo", 't2v "a red fox"', "manage.py models add ltx"),
    ("select", 'vedit v.mp4 "" --op remove --text umbrella', "manage.py models add vedit-ltx"),
    ("vedit-ltx select", 'vedit v.mp4 "" --op replace --text umbrella --ref b.png', "manage.py models add h3"),
    ("vedit-ltx select", 'vedit v.mp4 --op remove --text umbrella --engine ltx --behind "a calm sea"', "one of the engines ltx-fill, inpaint, void"),
]


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg is missing")
class Defaults(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="suprfox_test_")
        cls.addClassCleanup(shutil.rmtree, cls.dir, True)
        material(cls.dir)

    def go(self, packs, command, vram_gb=16, text=None, **env):
        names = models.expand(packs.split())
        with FakeComfy(models.files_of(names, 16), [n for p in names for n in models.PACKS[p].get("nodes", [])], vram_gb=vram_gb, **({"text": text} if text else {})) as c, tempfile.TemporaryDirectory(prefix="suprfox_out_") as out:
            r = subprocess.run([sys.executable, CLI, *shlex.split(command), "--out", out], cwd=self.dir, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
                               env=clean_env(**{"COMFY_HOST": c.url, "SUPRFOX_CONFIG": os.path.join(out, "none.json"), "SUPRFOX_TIER": "16", **env}))
        return r, json.dumps(c.graphs).lower(), c.errors

    def test_something_installed_runs(self):
        for packs, command, want in RUNS:
            with self.subTest(packs=packs, command=command):
                r, graphs, errors = self.go(packs, command)
                self.assertEqual((r.returncode, errors), (0, []), r.stdout[-600:] + r.stderr[-900:])
                self.assertIn(want, graphs)

    def test_nothing_suitable_names_a_pack(self):
        for packs, command, want in FAILS:
            with self.subTest(packs=packs, command=command):
                r = self.go(packs, command)[0]
                self.assertEqual(r.returncode, 1, r.stdout[-600:])
                self.assertIn(want, r.stderr)

    def test_environment_wins(self):
        self.assertIn("moss", self.go("moss zimage-turbo", 'image "a red fox"', COMFY_IMAGE_MODEL="moss")[1])
        r = self.go("zimage-turbo", 'image "a red fox"', COMFY_IMAGE_MODEL="nonsense")[0]
        self.assertEqual(r.returncode, 1)
        self.assertIn("COMFY_IMAGE_MODEL names an unknown model", r.stderr)

    def test_status_names_what_is_ready_and_the_pack_for_the_rest(self):
        names = models.expand(["starter", "ltx"])
        with FakeComfy(models.files_of(names, 16), [n for p in names for n in models.PACKS[p].get("nodes", [])], vram_gb=16) as c:
            env = clean_env(COMFY_HOST=c.url, SUPRFOX_CONFIG=os.path.join(self.dir, "none.json"))
            r = [subprocess.run([sys.executable, CLI, "status", *more], capture_output=True, text=True, encoding="utf-8", timeout=60, env=env) for more in ([], ["--files"], ["--json"])]
        self.assertEqual([x.returncode for x in r], [0, 0, 0], r[0].stderr)
        d = json.loads(r[2].stdout)
        self.assertEqual((d["ready"]["image"], d["ready"]["video"], d["defaults"]["image"], d["defaults"]["edit"]), (["zimage-turbo"], ["ltx"], "zimage-turbo", None))
        self.assertIn("zimage-turbo*", r[0].stdout)
        self.assertEqual((d["defaults"]["inpaint"], d["redraw"]), ("zimage-turbo", ["zimage-turbo"]))
        self.assertIn("--model zimage-turbo redraws the whole picture", r[0].stdout)
        packs = {x["pack"] for v in d["missing"].values() for x in v.values()}
        self.assertEqual(packs - set(models.PACKS), set())

    def test_dry_run_shows_the_graph_of_the_installed_model(self):
        """The graph goes to the standard output alone, so that it can be read by a program."""
        r, graphs, _ = self.go("zimage-turbo", 'image "a red fox" --dry-run')
        self.assertEqual((r.returncode, graphs), (0, "[]"), r.stderr)
        self.assertIn("z_image_turbo", json.dumps(json.loads(r.stdout)))
        self.assertIn("Model: zimage-turbo", r.stderr)

    def test_small_areas_are_enlarged(self):
        """In the whole picture the models overlook a small area or paint beside it. A large one keeps the picture as its surroundings, --crop and --no-crop decide otherwise."""
        for name, box in (("small.png", "x=60:y=60:w=100:h=90"), ("medium.png", "x=60:y=60:w=200:h=150"), ("large.png", "x=60:y=40:w=460:h=280")):
            subprocess.run([shutil.which("ffmpeg"), "-v", "error", "-y", "-f", "lavfi", "-i", "color=black:s=640x360,drawbox=%s:color=white:t=fill" % box, "-frames:v", "1",
                            os.path.join(self.dir, name)], check=True)
        for packs, mask, more, crop in (("zimage-turbo", "small.png", "", True), ("zimage-turbo", "small.png", "--no-crop", False), ("zimage-turbo", "large.png", "", False),
                                        ("zimage-turbo rewrite", "small.png", "--rewrite", True), ("klein", "small.png", "", True), ("klein", "small.png", "--no-crop", False),
                                        ("klein", "small.png", "--denoise 0.3", True), ("klein rewrite", "small.png", "--rewrite", True),
                                        ("zimage-turbo", "medium.png", "", True), ("klein", "medium.png", "", False), ("klein", "medium.png", "--crop", True)):
            with self.subTest(packs=packs, mask=mask, more=more):
                r, graphs, errors = self.go(packs, 'inpaint a.png %s "a red umbrella" %s' % (mask, more))
                self.assertEqual((r.returncode, errors), (0, []), r.stdout[-600:] + r.stderr[-900:])
                self.assertEqual("imagecrop" in graphs, crop)
                if "--rewrite" in more:                 # the language model describes this part for Z-Image. To name a place it has to see more of the picture
                    ask, paint = json.loads(graphs)
                    self.assertEqual(("final" in ask, "final" in paint), (False, True))
                    seen, painted = (g[k]["inputs"]["width"] for g, k in ((ask, "w_crop"), (paint, "ref0")))
                    self.assertTrue(seen == painted if "zimage" in packs else seen > painted, (seen, painted))
        # What fills the enlarged part is taken for the subject and stays, so for removing something the models get to see the whole picture
        for packs, prompt, more, crop in (("klein", "Remove the umbrella.", "", False), ("klein", "Remove the umbrella.", "--crop", True), ("klein rewrite", "weg damit", "--rewrite", False),
                                          ("zimage-turbo", "Remove the umbrella.", "", True)):
            with self.subTest(packs=packs, prompt=prompt, more=more):
                r, graphs, errors = self.go(packs, 'inpaint a.png small.png "%s" %s' % (prompt, more), text="Remove the umbrella and fill in the sky.")
                self.assertEqual((r.returncode, errors), (0, []), r.stdout[-600:] + r.stderr[-900:])
                self.assertEqual("imagecrop" in json.dumps(json.loads(graphs)[-1]).lower(), crop)

    def test_language_model_sees_what_is_marked(self):
        """A red frame shows it the area. Models that see the picture get told the place that way, they choose one by themselves otherwise."""
        for packs in ("zimage-turbo rewrite", "klein rewrite"):
            with self.subTest(packs=packs):
                r, graphs, errors = self.go(packs, 'inpaint a.png m.png "a red umbrella" --rewrite')
                self.assertEqual((r.returncode, errors), (0, []), r.stdout[-600:] + r.stderr[-900:])
                ask, paint = json.loads(graphs)
                self.assertTrue(ask["w_img0"]["inputs"]["image"].endswith("_marked.png"))
                self.assertIn("red frame", ask["w_gen"]["inputs"]["system_prompt"])
                self.assertNotIn("_marked", json.dumps(paint))
        r, graphs, errors = self.go("klein rewrite", 'inpaint a.png m.png "a red umbrella" --rewrite', text="Add a red umbrella inside the red frame.")
        self.assertEqual((r.returncode, errors, len(json.loads(graphs))), (0, [], 4), "asked three times, then the wish itself counts")
        self.assertIn("the prompt stays as it is", r.stdout)
        self.assertNotIn("frame", json.dumps(json.loads(graphs)[-1]))

    def test_pictures_and_videos_from_phones(self):
        """Phones save upright pictures and videos lying on their side and note how to turn them. What counts is the size that is seen."""
        photo, flat, video, longer = (os.path.join(self.dir, n) for n in ("phone.jpg", "flat.mp4", "phone.mp4", "longer.mp4"))
        for turn, order, size in ((1, ">", (320, 180)), (3, "<", (320, 180)), (6, ">", (180, 320)), (8, "<", (180, 320))):
            phone_photo(photo, 320, 180, turn, order)
            self.assertEqual((cli.image_size(photo), cli.lies_on_side(photo)), (size, turn > 4))       # with and without Pillow
        ffmpeg("-f", "lavfi", "-i", "testsrc=s=320x180:r=24:d=1", "-pix_fmt", "yuv420p", flat)
        try:
            ffmpeg("-display_rotation", "90", "-i", flat, "-c", "copy", video)
        except subprocess.CalledProcessError:
            self.skipTest("this ffmpeg cannot write the note")
        self.assertEqual((cli.probe(flat)[:2], cli.probe(video)[:2]), ((320, 180), (180, 320)))
        cli.join_videos(video, video, longer)          # extend
        self.assertEqual((cli.probe(longer)[:2], cli.probe(longer)[3]), ((180, 320), 47))

    def test_surroundings_for_models_that_cannot_see(self):
        """The ControlNet shows Z-Image Turbo what surrounds the area. --context 0 turns it off, and it stays out when the old content is only reworked."""
        for more, want in (("", 0.7), ("--context 0.4", 0.4), ("--context 0", None), ("--denoise 0.4", None)):
            with self.subTest(more=more):
                r, graphs, errors = self.go("zimage-control", 'inpaint a.png m.png "a red umbrella" ' + more)
                self.assertEqual((r.returncode, errors), (0, []), r.stdout[-600:] + r.stderr[-900:])
                ctl = json.loads(graphs)[-1].get("ctl")
                self.assertEqual(ctl and ctl["inputs"]["strength"], want)
        self.assertIn("zimage-control", self.go("zimage-turbo", 'inpaint a.png m.png "a red umbrella"')[0].stdout, "a hint at the pack")

    def test_colors_for_models_that_cannot_see(self):
        """Z-Image starts from the colors around the area, and at least one step is left out for that. Models that see the picture do not need it, and reworking
        keeps what is there. At the end the tone along the rim is matched, before the area goes back into the picture."""
        for packs, more, ground in (("zimage-turbo", "", True), ("zimage-turbo", "--steps 4", True), ("zimage-turbo", "--denoise 0.8", False), ("klein", "", False)):
            with self.subTest(packs=packs, more=more):
                r, graphs, errors = self.go(packs, 'inpaint a.png m.png "a red umbrella" ' + more)
                self.assertEqual((r.returncode, errors), (0, []), r.stdout[-600:] + r.stderr[-900:])
                g = json.loads(graphs)[-1]
                self.assertEqual(g["enclat"]["inputs"]["pixels"][0], "ground" if ground else "fit")
                self.assertEqual(g["resfull"]["inputs"]["input"][0] == "tone", packs != "klein")
                if ground:
                    s = g["sampler"]["inputs"]
                    self.assertGreater(int(s["steps"] / s["denoise"]), s["steps"])

    def test_what_is_gone_is_not_mentioned(self):
        """A model that cannot see the picture paints every thing it reads, so the rewritten prompt loses 'where the sign was', and nothing else."""
        for text, want in (("Red planks continue where the text was, soft light.", "Red planks continue, soft light."), ("The wall goes on in place of the sign.", "The wall goes on."),
                           ("Grass grows where the path was wet and muddy.", None), ("A cat sits where the sun shines, on worn boards.", None)):
            self.assertEqual(cli.REWRITE_GONE.sub("", text), want or text)

    def test_removing_after_a_description(self):
        """--behind says what comes to light. MiniMax H3 follows instructions and is not taken for it, although it is first in line otherwise."""
        r, graph, errors = self.go("vedit-ltx h3-ref select", 'vedit v.mp4 "the umbrella" --op remove --text umbrella --behind "a calm open sea"')
        self.assertEqual((r.returncode, errors), (0, []), r.stdout + r.stderr)
        self.assertIn("in-outpainting", graph)
        self.assertIn('"a calm open sea"', graph)
        self.assertNotIn("minimax_h3", graph)

    def test_small_cards_decode_in_smaller_pieces(self):
        """The LTX decoder needs 7 GB for 128 frames at once. That was the only thing that kept 8 GB cards from editing videos. The tier counts, and the card if there is no tier."""
        for tier, vram_gb, frames in (("8", 32, 64), ("", 8, 64), ("12", 12, 128), ("", 24, 128)):
            for command in ('"a red umbrella" --op replace', '"" --op remove'):
                with self.subTest(tier=tier, vram_gb=vram_gb, command=command):
                    r, graphs, errors = self.go("vedit-ltx select", "vedit v.mp4 %s --text umbrella" % command, vram_gb, SUPRFOX_TIER=tier)
                    self.assertEqual((r.returncode, errors), (0, []), r.stdout[-600:] + r.stderr[-900:])
                    g = json.loads(graphs)[-1]
                    self.assertEqual({k: n["inputs"]["temporal_size"] for k, n in g.items() if n["class_type"] == "vaedecodetiled"}, {"s1dec": frames, "decode": frames})

    def test_void_is_on_time(self):
        """VOID's decoder makes four frames of the first latent instead of one. They have to go, or the filled area runs three frames late."""
        r, graphs, errors = self.go("void select", 'vedit v.mp4 "" --op remove --text umbrella --engine void')
        self.assertEqual((r.returncode, errors), (0, []), r.stdout[-600:] + r.stderr[-900:])
        g = next(g for g in json.loads(graphs) if "cond" in g)
        frames = g["cond"]["inputs"]["length"]
        self.assertEqual(frames % 8, 5, "an even number of latents")
        for node, source in ((g["wn"]["inputs"]["video"][0], "d1"), (g["cv"]["inputs"]["images"][0], "d2")):
            self.assertEqual(g[node]["inputs"], {"image": [source, 0], "batch_index": 3, "length": frames})

    def test_look_on_pictures_with_transparency(self):
        """A resize in front of the look must not lose the alpha plane."""
        for fmt in ("rgba", "ya8", "rgba64be", "rgb24"):
            src = os.path.join(self.dir, fmt + ".png")
            subprocess.run([shutil.which("ffmpeg"), "-v", "error", "-y", "-f", "lavfi", "-i", "color=red@0.5:s=640x360,format=" + fmt, "-frames:v", "1", src], check=True)
            for more in ([], ["--max", "300"]):
                with self.subTest(fmt=fmt, more=more):
                    r = subprocess.run([sys.executable, CLI, "grade", src, "--look", "noirred", "--out", os.path.join(self.dir, "look"), *more], capture_output=True, text=True, timeout=60, env=clean_env())
                    self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
