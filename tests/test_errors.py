"""What the user gets to read when ComfyUI stops a job, and the obstacles that comfy_nodes/suprfox_env.py clears away inside ComfyUI."""
import importlib.util, io, json, os, subprocess, sys, tempfile, types, unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [REPO, os.path.join(REPO, "skills", "suprfox", "scripts")]
import suprfox as cli
from installer import models
from tests.fake_comfy import FakeComfy
from tests.test_packs import CLI, clean_env


class Files(unittest.TestCase):
    def test_wrong_path(self):
        """Lyrics, score, text and storyboard: a typing mistake in the path ends with one line, not with a traceback."""
        studio = os.path.join(os.path.dirname(CLI), "studio.py")
        with FakeComfy([], []) as c, tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "half.json"), "w") as f:
                f.write('{"scenes": [')
            env = clean_env(COMFY_HOST=c.url, SUPRFOX_CONFIG=os.path.join(d, "none.json"))
            for want, args in (("File not found: nope.txt", [CLI, "music", "pop", "--lyrics-file", "nope.txt"]), ("File not found: nope.abc", [CLI, "music", "pop", "--abc", "nope.abc"]),
                               ("File not found: nope.txt", [CLI, "speech", "--text-file", "nope.txt"]), ("File not found: nope.wav", [CLI, "speech", "--file", "nope.wav", "--speed", "1.2"]),
                               ("needs --speed", [CLI, "speech", "--file", "nope.wav"]), ("--speed goes from 1", [CLI, "speech", "Hello", "--speed", "0.8"]), ("Cannot read nope.json", [studio, "storyboard", "nope.json"]),
                               ("half.json is not valid JSON", [studio, "ops", "ID", "half.json"])):
                with self.subTest(args=args[1:]):
                    r = subprocess.run([sys.executable, *args], cwd=d, env=env, capture_output=True, text=True, encoding="utf-8", timeout=60)
                    self.assertEqual((r.returncode, len(r.stderr.strip().split("\n"))), (1, 1), r.stderr)
                    self.assertIn(want, r.stderr)


class Stopped(unittest.TestCase):
    def go(self, fail):
        with FakeComfy(models.files_of(["zimage-turbo"], 8), []) as c, tempfile.TemporaryDirectory() as d:
            c.fail = fail
            r = subprocess.run([sys.executable, CLI, "image", "a red fox", "--out", d], capture_output=True, text=True, encoding="utf-8", timeout=60,
                               env=clean_env(COMFY_HOST=c.url, SUPRFOX_CONFIG=os.path.join(d, "none.json")))
        self.assertEqual((r.returncode, c.errors), (1, []), r.stdout + r.stderr)
        self.freed = ("POST", "/free") in c.requests
        return r.stderr.strip()

    def test_one_line_instead_of_the_whole_report(self):
        self.assertEqual(self.go(("VAEDecode", "RuntimeError", "shapes do not fit\n  at layer 3")), "ERROR: Execution failed: VAEDecode: shapes do not fit at layer 3 (RuntimeError)")
        self.assertFalse(self.freed)

    def test_memory(self):
        """ComfyUI's own advice is about its editor, so the user gets ours. The memory is cleared, or the next job would fail as well."""
        for kind, text in (("torch.OutOfMemoryError", "Allocation on device 0 would exceed allowed memory.\nThis error means you ran out of memory on your GPU.\n\nTIPS: If the workflow worked before, press the button."),
                           ("RuntimeError", "Invalid buffer size: 37.25 GiB")):
            with self.subTest(kind=kind):
                error, hint = self.go(("KSampler", kind, text)).split("\n")
                self.assertTrue(error.startswith("ERROR: Execution failed: KSampler: ") and error.endswith("(%s)" % kind), error)
                self.assertNotIn("TIPS", error)
                self.assertIn("smaller size", hint)
                self.assertTrue(self.freed)

    def test_missing_package(self):
        error, hint = self.go(("SuprfoxGLMImage", "ModuleNotFoundError", "No module named 'diffusers'")).split("\n")
        self.assertEqual(error, "ERROR: Execution failed: SuprfoxGLMImage: No module named 'diffusers' (ModuleNotFoundError)")
        self.assertIn("manage.py update", hint)

    def test_missing_file_of_a_node_pack(self):
        """Its own files are not in ComfyUI's lists, so this only comes out while the job is running."""
        error, hint = self.go(("MatAnyone2", "FileNotFoundError", "MatAnyone2 checkpoint not found at /home/me/ComfyUI/custom_nodes/ComfyUI-MatAnyone/checkpoint/matanyone2.pth. Download it.")).split("\n")
        self.assertTrue(error.startswith("ERROR: Execution failed: MatAnyone2: "), error)
        self.assertEqual(hint, "HINT: " + cli.PACK_HINT % "matte")

    @staticmethod
    def quick(c, limit=3600):
        """One small job, on a clock that jumps 20 seconds with every look at it. Returns what was said and the error."""
        clock, said, error = iter(range(0, 10**6, 20)), io.StringIO(), io.StringIO()
        with mock.patch.object(cli, "HOST", c.url), mock.patch.object(cli, "time", types.SimpleNamespace(time=lambda: next(clock), sleep=lambda s: None)), \
                redirect_stdout(said), redirect_stderr(error):
            try:
                cli.execute({"1": {"class_type": "PreviewAny", "inputs": {"source": "x"}}}, "", limit, raw=True)
            except SystemExit:
                pass
        return said.getvalue(), error.getvalue().strip()

    def test_full_main_memory(self):
        """Right after a large model, ComfyUI's loader can fail without saying why. Once the memory is cleared, the same job works. If it does not, that was not the reason."""
        for fails, tries in ((1, 2), (None, 2)):
            with self.subTest(fails=fails), FakeComfy([], []) as c:
                c.fail, c.fails = ("Drama3Load", "RuntimeError", "HostBuffer.read_file_slice failed"), fails
                said, error = self.quick(c)
                self.assertEqual((len(c.graphs), c.graphs[0] == c.graphs[1], ("POST", "/free") in c.requests), (tries, True, True))
                self.assertIn("the job starts again", said)
                self.assertEqual(error, "" if fails else "ERROR: Execution failed: Drama3Load: HostBuffer.read_file_slice failed (RuntimeError)\nHINT: " + cli.MEMORY_HINT)

    def test_time_in_line_does_not_count(self):
        """The limit is for the computing. Rewriting a prompt waits ten minutes at most, and that used to pass behind a long video of somebody else."""
        with FakeComfy([], []) as c:
            c.line = 40
            said, error = self.quick(c, 200)
            self.assertEqual((error, c.line), ("", 0))
            self.assertGreater(int(said.strip().split("\n")[-1].split("s,")[0].strip(" .")), 800)
            c.line, c.slow = 3, 60
            self.assertIn("Time limit of 200s reached", self.quick(c, 200)[1])

    def test_crashed_comfyui(self):
        """Its web server lives on: the job seems to run forever, and the next one gets "500 Internal Server Error". Both end with the reason and the way out."""
        with FakeComfy(models.files_of(["zimage-turbo"], 8), []) as c, tempfile.TemporaryDirectory() as d:
            c.fail = "crash"
            said = self.quick(c)[1]
            env = clean_env(COMFY_HOST=c.url, SUPRFOX_CONFIG=os.path.join(d, "none.json"))
            again, status = [subprocess.run([sys.executable, CLI, *args], capture_output=True, text=True, encoding="utf-8", timeout=60, env=env)
                             for args in (["image", "a red fox", "--out", d], ["status", "--json"])]
        self.assertEqual((again.returncode, status.returncode), (1, 0), again.stdout + status.stderr)
        for text in (said, again.stderr):
            self.assertEqual(text.strip(), "ERROR: ComfyUI has crashed and computes nothing any more: AcceleratorError: CUDA error: out of memory\nHINT: " + cli.CRASH_HINT)
        self.assertEqual(json.loads(status.stdout)["crashed"], "AcceleratorError: CUDA error: out of memory")

    def test_canceled(self):
        self.assertEqual(self.go("interrupted"), "ERROR: The job was canceled.")


class Tensor:
    """Just enough of a tensor: where it lies."""
    def __init__(self, device):
        self.device = device

    def cpu(self):
        return Tensor("cpu")

    def to(self, device):
        return Tensor(device)


class Output:
    def __init__(self, *args):
        self.args = args


class GrowMask:
    @classmethod
    def execute(cls, mask, expand, tapered_corners):
        if mask.device != "cpu":
            raise TypeError("can't convert %s device type tensor to numpy" % mask.device)
        return Output(mask)


class InsideComfyUI(unittest.TestCase):
    def load(self, platform, **more):
        """Loads the module the way ComfyUI does, with stand-ins for the modules it finds there."""
        mm = types.SimpleNamespace(is_oom=lambda e: isinstance(e, MemoryError))
        node = type("GrowMask", (GrowMask,), {})
        self.execution = types.SimpleNamespace(format_value=str)
        fakes = {"execution": self.execution, "torch": types.SimpleNamespace(__file__=os.path.join("lib", "torch", "__init__.py")), "torch.backends": None, "comfy": types.SimpleNamespace(model_management=mm), "comfy.model_management": mm,
                 "nodes": types.SimpleNamespace(NODE_CLASS_MAPPINGS={"GrowMask": node}), **more}
        env = {k: v for k, v in os.environ.items() if k not in ("CUDA_HOME", "CUDA_PATH")}
        said = io.StringIO()
        with mock.patch.dict(sys.modules, fakes), mock.patch.object(sys, "platform", platform), mock.patch.dict(os.environ, env, clear=True), redirect_stdout(said):
            spec = importlib.util.spec_from_file_location("suprfox_env_test", os.path.join(REPO, "comfy_nodes", "suprfox_env.py"))
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            home = os.environ.get("CUDA_HOME")
        self.assertEqual(module.NODE_CLASS_MAPPINGS, {})
        return mm, node, home, said.getvalue()

    def test_limits_of_the_mac_count_as_memory(self):
        """Only then ComfyUI goes on with smaller steps and tiles."""
        errors = [(RuntimeError("MPSGraph does not support tensor dims larger than INT_MAX"), True), (RuntimeError("Invalid buffer size: 37.25 GiB"), True),
                  (RuntimeError("shapes do not fit"), False), (MemoryError(), True), (ValueError("INT_MAX"), False)]
        mm = self.load("darwin")[0]
        self.assertEqual([mm.is_oom(e) for e, _ in errors], [w for _, w in errors])
        mm = self.load("linux")[0]
        self.assertEqual([mm.is_oom(e) for e, _ in errors], [False, False, False, True, False], "other systems stay as they are")

    def test_masks_on_the_graphics_chip(self):
        node = self.load("darwin")[1]
        with self.assertRaises(TypeError):
            GrowMask.execute(Tensor("mps:0"), 4, True)
        self.assertEqual(node.execute(Tensor("mps:0"), 4, True).args[0].device, "mps:0")
        self.assertEqual(node.execute(Tensor("cpu"), expand=4, tapered_corners=True).args[0].device, "cpu")

    def test_cuda_home(self):
        self.assertEqual(self.load("win32")[2], os.path.join("lib", "torch"))
        self.assertIsNone(self.load("linux")[2])

    def test_no_compiler_needed(self):
        """On Linux PyTorch would build kernels with Triton while ComfyUI is running, and that stops every picture on a computer without a C compiler."""
        for platform, there, want in (("linux", ["triton"], False), ("linux", [], True), ("win32", ["triton"], True)):
            with self.subTest(platform=platform, there=there):
                native = types.SimpleNamespace(available_dsls=there, triton=types.SimpleNamespace(enabled=True))
                said = self.load(platform, **{"torch.backends": types.SimpleNamespace(python_native=native), "torch.backends.python_native": native})[3]
                self.assertEqual((native.triton.enabled, said), (want, ""))
        self.assertEqual(self.load("linux")[3], "", "an older PyTorch does not have the switch")

    def test_error_report_with_a_full_memory(self):
        """Writing a tensor as text needs memory too. If that fails, the report has to go on, or ComfyUI's worker ends."""
        class Full:
            def __str__(self):
                raise RuntimeError("CUDA error: out of memory")
        self.load("win32")
        self.assertEqual([self.execution.format_value(x) for x in (Full(), 3)], ["<Full>", "3"])

    def test_other_versions_of_comfyui_still_start(self):
        said = self.load("darwin", **{"comfy": types.SimpleNamespace(), "comfy.model_management": types.SimpleNamespace(), "nodes": types.SimpleNamespace(), "execution": types.SimpleNamespace()})[3]
        self.assertEqual(said.count("is not possible with this ComfyUI"), 3, said)


if __name__ == "__main__":
    unittest.main()
