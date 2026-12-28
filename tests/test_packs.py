"""Every model pack, in every memory tier, with nothing but its own files: do the functions it promises build valid graphs and finish?

ComfyUI is simulated (fake_comfy.py), ffmpeg is real. This finds file names that do not match, missing node packs and broken steps between two jobs,
on any computer and without models. SUPRFOX_TEST_ALL=1 runs every command in every tier instead of only where the files differ.
"""
import json, os, shlex, shutil, subprocess, sys, tempfile, unittest
from concurrent.futures import ThreadPoolExecutor

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
from installer import models
from tests.fake_comfy import FakeComfy, ffmpeg

CLI = os.path.join(REPO, "skills", "suprfox", "scripts", "suprfox.py")
EDIT, PAINT = 'edit a.png "make it night" --model %s', 'inpaint a.png m.png "a red umbrella" --model %s'
COMMANDS = {
    "zimage-turbo": ['image "a red fox" --model zimage-turbo --count 2', EDIT % "zimage-turbo --ref-mode init --strength 0.6", PAINT % "zimage-turbo", PAINT % "zimage-turbo --denoise 0.3 --crop"],
    "zimage": ['image "a red fox" --model zimage --negative blurry', PAINT % "zimage --negative blurry"],
    "zimage-control": [EDIT % "zimage-turbo --ref-mode control", PAINT % "zimage-turbo", PAINT % "zimage-turbo --context 0"],
    "moss": ['image "a red fox" --model moss --aspect 16:9', EDIT % "moss --ref b.png", PAINT % "moss"],
    "klein": ['image "a red fox" --model klein', EDIT % "klein --ref b.png", PAINT % "klein"],
    "klein-base": ['image "a red fox" --model klein-base', EDIT % "klein-base", PAINT % "klein-base"],
    "klein-enhance": [],        # needs klein, see EXTRA
    "krea": ['image "a red fox" --model krea', EDIT % "krea"],
    "krea-raw": ['image "a red fox" --model krea-raw'],
    "qwen": ['image "a red fox" --model qwen', EDIT % "qwen --ref b.png", PAINT % "qwen --denoise 0.5"],
    "qwen-turbo": ['image "a red fox" --model qwen-turbo', EDIT % "qwen-turbo"],
    "ideogram4": ['image "a poster" --model ideogram4', 'image "a poster" --model ideogram4-turbo'],
    "ideogram46": ['image "a poster" --model ideogram46', EDIT % "ideogram46"],
    "ernie": ['image "a red fox" --model ernie'],
    "ernie-turbo": ['image "a red fox" --model ernie-turbo'],
    "ernie-enhance": [],
    "ming": ['image "a red fox" --model ming', EDIT % "ming --ref b.png", PAINT % "ming"],
    "flux2": ['image "a red fox" --model flux2', 'image "a red fox" --model flux2-turbo', EDIT % "flux2 --ref b.png", PAINT % "flux2"],
    "glm": ['image "a red fox" --model glm', EDIT % "glm"],
    "h3image": ['image "a red fox" --model h3image', EDIT % "h3image", 'edit a.png "" --ref b.png --model h3image-swap', PAINT % "h3image"],
    "ltx": ['t2v "a red fox in the snow"', 'i2v a.png "she turns"', 'flf2v a.png b.png "a morph"', 'extend v.mp4 "she walks on" --seconds 4', 't2v "a torch" --loop', 'i2v a.png "a torch" --loop'],
    "ltx-enhance": ['t2v "a red fox" --enhance'],
    "ltx-layout": ['layout v.mp4 "a street at dusk" --first a.png --last b.png'],
    "h3": ['t2v "a red fox" --model h3', 't2v "a red fox" --model h3 --turbo', 'i2v a.png "she turns" --model h3 --keyframe 2.5:b.png', 'flf2v a.png b.png "a morph" --model h3',
           'extend v.mp4 "she walks on" --model h3', 't2v "a torch" --model h3 --loop'],
    "h3-ref": ['t2v "a woman like <Picture 1>" --model h3-ref --ref a.png --ref b.png --ref-video v.mp4 --ref-audio s.wav', 'vedit v.mp4 "make it snow" --op edit --engine ref'],
    "h3-control": [],
    "upscale": ["upscale a.png", 'vedit v.mp4 "" --op upscale'],
    "select": ["select a.png --what subject", "select a.png --what background", "select a.png --what object --text umbrella", "select a.png --what object --points 300,200",
               "vselect v.mp4 --text umbrella", "vselect v.mp4 --points 300,200", 'vedit v.mp4 "" --op screen --insert b.png', 'vedit v.mp4 "" --op screen --insert v.mp4 --mask m.mp4'],
    "rewrite": ["caption a.png"],
    "interpolate": ['vedit v.mp4 "" --op interpolate --factor 2', 'vedit v.mp4 "" --op interpolate --engine rife --factor 4 --slowmo'],
    "deflicker": ['vedit v.mp4 "" --op deflicker'],
    "stems": ["stems s.wav", "stems v.mp4 --keep speech"],
    "matte": [],
    "yue2": ['music "English, pop, 96 BPM" --lyrics-file l.txt', 'music "lofi piano" --instrumental'],
    "yue2-ftw": ['music "English, pop, 96 BPM" --lyrics-file l.txt --model yue2-ftw'],
    "cover": ['music "English, pop" --lyrics-file l.txt --cover s.wav'],
    "ace-flash": ['music "English, pop, 96 BPM" --lyrics-file l.txt --model ace-flash', 'music "lofi piano" --instrumental --model ace-flash --seconds 60'],
    "minimax-music3": ['music "English, warm pop" --lyrics-file l.txt --model minimax-music3'],
    "speech": ['speech "Hello [laugh] world"', 'speech "Hello" --voice s.wav', 'speech "Hello" --speed 1.3', 'speech "Speaker 1: Hello. Speaker 2: Hi."', "voice s.wav"],
    "vedit-ltx": ['vedit v.mp4 "make it snow" --op edit', 'vedit v.mp4 "" --op night', 'vedit v.mp4 "" --op remove --engine clean', 'vedit v.mp4 "" --op outpaint --engine ltx-fill --aspect 21:9',
                  'vedit v.mp4 "a beach" --op background --engine ltx-fill --mask m.mp4'],
    "vedit-h3": ['vedit v.mp4 "make it snow" --op edit --engine vfx', 'vedit v.mp4 "watercolor" --op restyle', 'vedit v.mp4 "" --op swap --ref b.png', 'vedit v.mp4 "from the left" --op angle --azimuth 30'],
    "void": ['vedit v.mp4 "" --op remove --engine void --mask m.mp4'],
    "foley": ['vedit v.mp4 "rain" --op foley'],
    "foley-ltx": ['vedit v.mp4 "rain" --op foley --engine ltx-foley'],
    "lipsync": ['vedit v.mp4 "" --op lipsync --sound s.wav'],
    "recam": ['vedit v.mp4 "" --op angle --engine recam --camera pan_left'],
    "zimage-uncensored": ['image "a red fox" --model zimage-turbo-uncensored'],
    "krea-uncensored": ['image "a red fox" --model krea-uncensored'],
    "moss-uncensored": ['image "a red fox" --model moss-uncensored', EDIT % "moss-uncensored"],
    "qwen-uncensored": ['image "a red fox" --model qwen-uncensored', 'image "a red fox" --model qwen-uncensored-turbo', EDIT % "qwen-uncensored"],
    "ernie-uncensored": ['image "a red fox" --model ernie-uncensored'],
    "ltx-uncensored": ['t2v "a red fox" --model ltx-uncensored'],
    "rewrite-uncensored": ["caption a.png"],
}
# Functions that need more than one pack
EXTRA = [
    ("klein klein-enhance", ['image "a red fox" --model klein --enhance']),
    ("ernie ernie-enhance", ['image "a red fox" --model ernie --enhance']),
    ("ming rewrite", ['image "a red fox" --model ming --enhance']),
    ("h3image rewrite", ['image "a red fox" --model h3image --enhance']),
    ("h3 h3-control", ['t2v "a street" --model h3 --control v.mp4 --control-type canny']),
    ("h3-ref h3-control", ['vedit v.mp4 "a red umbrella" --op replace --mask m.mp4']),
    ("h3-ref h3-control select", ['vedit v.mp4 "a red umbrella" --op replace --text umbrella --ref b.png', 'vedit v.mp4 "a beach" --op background', 'vedit v.mp4 "" --op remove --text umbrella']),
    ("matte select", ['vedit v.mp4 "" --op matte --backdrop green']),
    ("void select", ['vedit v.mp4 "" --op remove --engine void --text umbrella']),
    ("zimage-turbo upscale", ["upscale a.png --model zimage"]),
    ("zimage-turbo rewrite", ['image "ein roter Fuchs" --model zimage-turbo --rewrite', EDIT % "zimage-turbo --ref-mode describe"]),
    ("zimage-turbo qwen", [EDIT % "zimage-turbo --ref-mode via"]),
    ("moss rewrite", [EDIT % "moss --rewrite"]),
    ("zimage-turbo rewrite select", ['inpaint a.png m.png "ein roter Regenschirm" --model zimage-turbo --rewrite']),
    ("ltx rewrite", ['t2v "ein roter Fuchs im Schnee" --rewrite']),
    ("yue2 rewrite", ['music "deutscher Schlager" --lyrics-file l.txt --rewrite']),
    ("zimage-turbo rewrite-uncensored", ['image "ein roter Fuchs" --model zimage-turbo --rewrite']),
]


def material(folder):
    """Small test pictures, videos and a sound."""
    at = lambda n: os.path.join(folder, n)
    box = "color=black:size=%s:rate=24,drawbox=x=200:y=100:w=160:h=160:color=white:t=fill"
    ffmpeg("-f", "lavfi", "-i", "testsrc2=size=640x360:rate=24", "-f", "lavfi", "-i", "sine=frequency=330", "-t", 3, "-c:v", "libx264", "-pix_fmt", "yuv420p", at("v.mp4"))
    ffmpeg("-f", "lavfi", "-i", box % "640x360", "-t", 3, "-c:v", "libx264", "-pix_fmt", "yuv420p", at("m.mp4"))
    ffmpeg("-f", "lavfi", "-i", "testsrc2=size=768x512:rate=1", "-frames:v", 1, at("a.png"))
    ffmpeg("-f", "lavfi", "-i", "testsrc=size=640x640:rate=1", "-frames:v", 1, at("b.png"))
    ffmpeg("-f", "lavfi", "-i", box % "768x512", "-frames:v", 1, at("m.png"))
    ffmpeg("-f", "lavfi", "-i", "sine=frequency=330:sample_rate=48000", "-t", 6, "-ac", 2, at("s.wav"))
    with open(at("l.txt"), "w", encoding="utf-8") as f:
        f.write("[verse]\nHello my friend\nthe sun is up\n\n[chorus]\nSing it loud\n")


def clean_env(**extra):
    """The environment without settings of a real installation on this machine."""
    return dict({k: v for k, v in os.environ.items() if not k.startswith(("SUPRFOX", "STUDIO", "COMFY"))}, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", **extra)


def built(files):
    """What a build step after the download turns its files into."""
    return ["text_encoders/ministral-3-3b-abliterated.safetensors", "text_encoders/ernie-image-prompt-enhancer-abliterated.safetensors"] if any("/build/" in f for f in files) else []


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg is missing")
class Packs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="suprfox_test_")
        material(cls.dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def one(self, job):
        packs, tier, command = job
        files = models.files_of(models.expand(packs), tier)
        nodes = [n for p in models.expand(packs) for n in models.PACKS[p].get("nodes", [])]
        with FakeComfy(files + built(files), nodes, vram_gb=tier) as c, tempfile.TemporaryDirectory(prefix="suprfox_out_") as out:
            env = clean_env(COMFY_HOST=c.url, SUPRFOX_CONFIG=os.path.join(out, "none.json"), SUPRFOX_TIER=str(tier))
            r = subprocess.run([sys.executable, CLI, *shlex.split(command), "--out", os.path.join(out, "out")],
                               cwd=self.dir, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
            made = [n for _, _, names in os.walk(os.path.join(out, "out")) for n in names]
            if r.returncode or c.errors or not c.graphs:
                return "%s, tier %d: %s\n    %s\n    %s" % (" ".join(packs), tier, command, c.errors[:3], (r.stderr or r.stdout).strip()[-500:])
            if not made and not command.startswith("caption"):
                return "%s, tier %d: %s\n    finished without a file" % (" ".join(packs), tier, command)

    def test_every_function(self):
        self.assertEqual(sorted(COMMANDS), sorted(models.PACKS), "every pack needs an entry in COMMANDS")
        jobs = []
        for packs, commands in [([p], c) for p, c in COMMANDS.items()] + [(p.split(), c) for p, c in EXTRA]:
            seen = set()
            for t in models.CAT["tiers"]:
                files = tuple(models.files_of(models.expand(packs), t))
                if (t < max(models.PACKS[p]["min_tier"] for p in packs) or files in seen) and not os.environ.get("SUPRFOX_TEST_ALL"):
                    continue
                seen.add(files)
                jobs += [(packs, t, c) for c in commands]
        with ThreadPoolExecutor(max(2, (os.cpu_count() or 4) - 2)) as pool:
            bad = [b for b in pool.map(self.one, jobs) if b]
        self.assertFalse(bad, "%d of %d runs failed:\n%s" % (len(bad), len(jobs), "\n".join(bad)))

    def test_status_sees_what_is_installed(self):
        """With every pack installed, status must not call anything missing. It names a function as ready, so it has to recognize its files."""
        for tier in (8, 32):
            files = models.files_of(list(models.PACKS), tier)
            nodes = [n for p in models.PACKS.values() for n in p.get("nodes", [])]
            with self.subTest(tier=tier), FakeComfy(files + built(files), nodes, vram_gb=tier) as c:
                r = subprocess.run([sys.executable, CLI, "status", "--json"], env=clean_env(COMFY_HOST=c.url, SUPRFOX_CONFIG=os.path.join(self.dir, "none.json")),
                                   capture_output=True, text=True, encoding="utf-8", timeout=60)
                self.assertEqual(r.returncode, 0, r.stderr)
                state = json.loads(r.stdout)
                self.assertEqual({k: v for k, v in state["missing"].items() if v}, {})
                self.assertEqual([op for op, engines in state["edit_video"].items() if not engines], [])

    def test_missing_models_are_named(self):
        """Without models every command has to stop with a clear message, before anything is submitted."""
        for command in ('image "a red fox" --model moss', 't2v "a red fox"', "upscale a.png", 'music "pop" --instrumental', 'speech "Hello"', "stems s.wav", 'vedit v.mp4 "" --op deflicker'):
            with self.subTest(command=command), FakeComfy([], []) as c:
                r = subprocess.run([sys.executable, CLI, *shlex.split(command)], cwd=self.dir, env=clean_env(COMFY_HOST=c.url, SUPRFOX_CONFIG=os.path.join(self.dir, "none.json")),
                                   capture_output=True, text=True, encoding="utf-8", timeout=60)
                self.assertEqual((r.returncode, c.graphs), (1, []), r.stdout + r.stderr)
                self.assertRegex(r.stderr, r"^ERROR: .*(missing|not installed|manage\.py)", r.stderr)


if __name__ == "__main__":
    unittest.main()
