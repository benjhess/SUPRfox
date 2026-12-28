"""What changes with the memory of the computer: ComfyUI is simulated with small and large machines, the submitted graphs show the decisions."""
import os, subprocess, sys, tempfile, unittest
from unittest import mock

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
from installer import hardware, service
from installer.common import gtconfig
from tests.fake_comfy import FakeComfy, ffmpeg

CLI = os.path.join(REPO, "skills", "suprfox", "scripts", "suprfox.py")


class Machines(unittest.TestCase):
    def node(self, vram, ram, kind, *args, **env):
        """The inputs of one node in the graph that a command submits on a computer of this size."""
        with FakeComfy(vram_gb=vram, ram_gb=ram) as c, tempfile.TemporaryDirectory() as d:
            clip = os.path.join(d, "v.mp4")
            ffmpeg("-f", "lavfi", "-i", "testsrc=s=864x480:r=8:d=1", "-c:v", "libx264", "-pix_fmt", "yuv420p", clip)
            e = dict(os.environ, COMFY_HOST=c.url, PYTHONIOENCODING="utf-8", **env)
            for name in ("SUPRFOX_DRAMA3_PIN", "SUPRFOX_DRAMA3_EXPERTS"):
                if name not in env:
                    e.pop(name, None)
            r = subprocess.run([sys.executable, CLI] + [clip if a == "CLIP" else a for a in args] + ["--out", d], capture_output=True, text=True, encoding="utf-8", env=e)
            self.assertEqual((r.returncode, c.errors), (0, []), r.stderr)
            return next(n["inputs"] for g in c.graphs for n in g.values() if n["class_type"] == kind)

    def test_speech(self):
        """Locking 25 GB of RAM fails on a computer with 32 GB, so it only happens with more, or when the user says so."""
        for vram, ram, place, locked, env in ((32, 32, "in VRAM", True, {}), (24, 64, "in RAM", True, {}), (24, 32, "in RAM", False, {}), (8, 32, "in RAM", False, {}),
                                              (8, 32, "in RAM", True, {"SUPRFOX_DRAMA3_PIN": "1"}), (12, 64, "in RAM", False, {"SUPRFOX_DRAMA3_PIN": "0"}),
                                              (32, 64, "in RAM", True, {"SUPRFOX_DRAMA3_EXPERTS": "in RAM"})):
            with self.subTest(vram=vram, ram=ram, env=env):
                n = self.node(vram, ram, "Drama3Loader", "speech", "Hello", **env)
                self.assertEqual((n["experts"], n["pin_experts"]), (place, locked))

    def test_upscaling_videos(self):
        """Small cards get pieces that fit instead of single frames, large ones leave it to ComfyUI."""
        def frames(vram, scale):
            return self.node(vram, 32, "SeedVR2TemporalChunk", "vedit", "CLIP", "", "--op", "upscale", "--scale", str(scale)).get("chunking_mode.frames_per_chunk")
        self.assertIsNone(frames(24, 2))
        eight, sixteen, large = frames(8, 2), frames(16, 2), frames(8, 4)
        self.assertTrue(1 < eight < sixteen, (eight, sixteen))
        self.assertLess(large, eight)
        for n in (eight, sixteen, large):
            self.assertEqual(n % 4, 1, "the node only accepts 4n+1 frames")
        self.assertTrue(self.node(8, 32, "VAEDecodeTiled", "vedit", "CLIP", "", "--op", "upscale"))         # decoding the whole clip at once does not fit there


class Mac(unittest.TestCase):
    def test_gpu_only(self):
        """Large Macs compute text models on the GPU, small ones need the memory, and own switches are left alone."""
        with tempfile.TemporaryDirectory() as d:
            open(os.path.join(d, "main.py"), "w").close()
            for ram, own, there in ((64, "[]", True), (16, "[]", False), (64, '["--cache-none"]', False)):
                with self.subTest(ram=ram, own=own), mock.patch.dict(os.environ, {"SUPRFOX_CONFIG": os.path.join(d, "none.json"), "COMFY_DIR": d, "COMFY_ARGS": own, "SUPRFOX_PYTHON": sys.executable}), \
                        mock.patch.object(service, "MAC", True), mock.patch.object(hardware, "detect", lambda: {"gpu": {"vendor": "apple"}, "ram_gb": ram}):
                    gtconfig.load(fresh=True)
                    self.assertEqual("--gpu-only" in service.comfy_command(), there)
        gtconfig.load(fresh=True)


if __name__ == "__main__":
    unittest.main()
