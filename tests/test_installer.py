"""Settings, memory tiers, choice of files and the download manager (against a small server with interruptions)."""
import contextlib, hashlib, http.server, io, json, os, random, shutil, subprocess, sys, tempfile, threading, unittest
from unittest import mock

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
from installer import comfy, doctor, download, hardware, models, service, skill
from installer.common import NEEDS_USER, Problem, confirm, gtconfig


class Folder(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="suprfox_test_")
        self.addCleanup(shutil.rmtree, self.dir, True)
        env = {k: v for k, v in os.environ.items() if k not in {e for e, _, _ in gtconfig.KEYS.values()}}
        env["SUPRFOX_CONFIG"] = os.path.join(self.dir, "config.json")
        p = mock.patch.dict(os.environ, env, clear=True)
        p.start()
        self.addCleanup(p.stop)
        gtconfig.load(True)
        self.addCleanup(gtconfig.load, True)


class Questions(unittest.TestCase):
    def test_nobody_there_to_answer(self):
        """No terminal, or the empty device of Windows, which claims to be one: the user has to decide, not a crash."""
        for terminal, typed, ok in ((False, "", False), (True, "", False), (True, "n\n", False), (True, "y\n", True)):
            with self.subTest(terminal=terminal, typed=typed):
                stdin = io.StringIO(typed)
                stdin.isatty = lambda: terminal
                with mock.patch.object(sys, "stdin", stdin), contextlib.redirect_stdout(io.StringIO()):
                    if ok:
                        confirm("Really?")
                    else:
                        with self.assertRaises(Problem) as e:
                            confirm("Really?")
                        self.assertEqual(e.exception.code, NEEDS_USER)
        confirm("Really?", yes=True)

    def terms(self, names, typed=None, **kw):
        """Exit code and everything that is said about the licenses of these packs. typed: the answer on a terminal, None = there is none."""
        stdin, out, code, end = io.StringIO(typed or ""), io.StringIO(), 0, ""
        stdin.isatty = lambda: typed is not None
        with mock.patch.object(sys, "stdin", stdin), contextlib.redirect_stdout(out), mock.patch.object(models, "state", return_value="missing"):
            try:
                models.check_terms(models.plan(names, 16), 16, **kw)
            except Problem as e:
                code, end = e.code, str(e)
        return code, out.getvalue() + end

    def test_minimax_h3_is_the_decision_of_the_user(self):
        """Its license leaves out whole countries. The installer says so and asks, it neither keeps the model back nor installs it unasked."""
        notice, question = "grants no rights in the European Union", "Install MiniMax H3 anyway?"
        code, text = self.terms(["h3"], accepted=False)
        self.assertEqual(code, NEEDS_USER)
        for part in (notice, "https://platform.minimax.io/h3-license", "at their own risk", question, "repeat the command with --accept-licenses."):
            self.assertIn(part, text)
        self.assertNotIn("leave", text, "nothing would be left to install")
        self.assertEqual([self.terms(["h3"], accepted=False, typed=x)[0] for x in ("y\n", "n\n", "\n")], [0, NEEDS_USER, NEEDS_USER])
        code, text = self.terms(["h3-all"], accepted=True)
        self.assertEqual((code, notice in text), (0, True), "who has said yes still gets to read it")
        code, text = self.terms(["h3-all"], accepted=False, dry=True)
        self.assertEqual((code, question in text), (0, True), "the plan names the question, so an agent can ask everything at once")

    def test_minimax_h3_together_with_others(self):
        code, text = self.terms(["ltx", "h3-all", "vedit-h3"], accepted=False)
        self.assertEqual(code, NEEDS_USER, "one question for everything")
        self.assertIn("LTX-2.x Community License (ltx)", text)
        self.assertEqual(text.count("grants no rights"), 1, "three licenses, one notice")
        self.assertIn("agree to the terms above, and should MiniMax H3 be installed anyway?", text)
        self.assertIn("repeat it without h3-all, vedit-h3.", text)
        self.assertIn("repeat it without h3-all, vedit-h3.", self.terms(["ltx", "h3-all", "vedit-h3"], accepted=False, typed="n\n")[1])
        self.assertNotIn("MiniMax", self.terms(["ltx"], accepted=False)[1])


class Settings(Folder):
    def test_order(self):
        self.assertEqual((gtconfig.get("studio_port"), gtconfig.source("studio_port")), (8189, "default"))
        gtconfig.save({"studio_port": "9000", "home": self.dir})
        self.assertEqual((gtconfig.get("studio_port"), gtconfig.source("studio_port")), (9000, "config"))
        self.assertTrue(gtconfig.get("comfy_dir").startswith(self.dir), "everything follows the home folder")
        with mock.patch.dict(os.environ, {gtconfig.KEYS["studio_port"][0]: "9001"}):
            self.assertEqual((gtconfig.get("studio_port"), gtconfig.source("studio_port")), (9001, "environment"))
        gtconfig.save({"studio_port": None})
        self.assertEqual(gtconfig.source("studio_port"), "default")

    def test_safe_defaults(self):
        for key in ("studio_listen", "comfy_listen"):
            self.assertEqual(gtconfig.get(key), "127.0.0.1", "nothing may be open to the network without being asked")
        self.assertFalse(gtconfig.get("lora_tab"))


class Tiers(unittest.TestCase):
    def test_cards(self):
        for vram, tier in ((4, 8), (8, 8), (7.996, 8), (10, 8), (12, 12), (11.99, 12), (16, 16), (15.9, 16), (20, 16), (24, 24), (23.99, 24), (31.8, 32), (48, 32)):
            self.assertEqual(hardware.tier_of({"vendor": "nvidia", "vram_gb": vram}, 64), tier, vram)
        for ram, tier in ((8, 8), (16, 8), (18, 8), (24, 12), (32, 16), (64, 16), (128, 16)):
            self.assertEqual(hardware.tier_of({"vendor": "apple", "vram_gb": ram}, ram), tier, ram)
        self.assertEqual(hardware.tier_of({"vendor": "none", "vram_gb": 0}, 64), 8)

    def test_ram_warnings(self):
        for ram, low in ((63.8, []), (31.1, []), (15.8, ["ltx", "speech"]), (0, [])):
            self.assertEqual([p for p in ("zimage-turbo", "upscale", "ltx", "speech") if models.low_ram(p, ram)], low, ram)
        def notes(ram):
            return " ".join(hardware.notes({"gpu": {"vendor": "nvidia", "vram_gb": 12, "driver": "610.10"}, "ram_gb": ram}))
        self.assertEqual(notes(31.1), "")
        self.assertIn("16 GB of RAM are enough for images", notes(15.8))
        self.assertIn("starter pack", notes(7.9))

    def test_linux_inside_windows(self):
        """Seen on a real one: the services were gone a minute after the terminal was closed."""
        for release, want in (("6.6.87.2-microsoft-standard-WSL2", True), ("6.8.0-90-generic", False)):
            with mock.patch.object(hardware, "LINUX", True), mock.patch.object(hardware.platform, "release", lambda: release), \
                 mock.patch.object(hardware, "nvidia", lambda: [{"vendor": "nvidia", "name": "Card", "vram_gb": 24, "driver": "617.42", "capability": "9.0"}]):
                hw = hardware.detect()
            self.assertEqual((hw["wsl"], "keep one open" in " ".join(hw["notes"])), (want, want), release)

    def test_choice(self):
        e = {"8": "small", "12": "middle", "24": "large"}
        self.assertEqual([models.choose(e, t) for t in models.CAT["tiers"]], ["small", "middle", "middle", "large", "large"])
        self.assertEqual(models.choose({"16": "only"}, 8), "only")
        self.assertEqual(models.expand(["vedit-h3"])[-1], "vedit-h3")
        self.assertIn("h3-ref", models.expand(["vedit-h3"]), "required packs come along")
        for p in models.PACKS:
            sizes = [sum(models.FILES[f]["size"] for f in models.files_of([p], t)) for t in models.CAT["tiers"]]
            self.assertEqual(sizes, sorted(sizes), "%s: a smaller card must not get larger files" % p)

    def test_packs_for_other_cards(self):
        def cards(vendor):
            return mock.patch.object(hardware, "detect", lambda: {"gpu": {"vendor": vendor, "name": vendor}})
        with cards("apple"):
            p = models.plan(["audio"], 16)
            self.assertEqual((p["unfit"], "speech" in p["packs"], "yue2" in p["packs"]), (["speech"], False, True), "a bundle goes on without the pack")
            self.assertFalse([f for f in p["todo"] if "drama" in f.lower()])
            with self.assertRaisesRegex(Problem, "needs an NVIDIA card"):
                models.plan(["yue2", "speech"], 16)
        with cards("nvidia"):
            self.assertIn("speech", models.plan(["audio"], 16)["packs"])

    def test_every_license_is_shown(self):
        for args, code, text in ((["starter"], 0, "SAM License"), (["starter"], 0, "Apache 2.0"), (["ltx"], 0, "LTX-2.x Community License")):
            with mock.patch.object(models, "say") as say, mock.patch.object(models.shutil, "disk_usage", return_value=mock.Mock(free=9e12)), mock.patch.object(models, "state", return_value="missing"):
                models.add(args, 8, dry=True)
            self.assertIn(text, "\n".join(c.args[0] for c in say.call_args_list if c.args))

    def test_restricted_packs_are_not_called_free(self):
        """The text encoder of klein is free, the pack is not."""
        with mock.patch.object(models, "say") as say, mock.patch.object(models, "state", return_value="missing"), \
                mock.patch.object(hardware, "ram_gb", lambda: 64):          # with little memory there is a note about each pack at the end
            models.print_plan(models.plan(["zimage-turbo", "klein"], 8), 8)
        text = "\n".join(c.args[0] for c in say.call_args_list if c.args)
        free = text.split("Licenses that allow commercial use:")[1]
        self.assertIn("zimage-turbo", free)
        self.assertNotIn("klein", free)
        self.assertEqual(models.restricted(["zimage-turbo", "klein"], 8), {"klein"})

    def test_torch(self):
        for vendor in ("nvidia", "amd", "intel", "apple", "none"):
            key, t = comfy.torch_choice({"gpu": {"vendor": vendor}})
            self.assertTrue(any(p.startswith("torch") for p in t["packages"]), key)


class Packages(Folder):
    def test_a_new_environment_gets_what_is_already_there(self):
        """The environment was created again: node packs and models are still on the drive, their packages are gone."""
        gtconfig.save({"home": self.dir})
        self.assertEqual(models.packages(), [])
        for f in models.PACKS["glm"]["files"]:
            p = models.place(f)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "wb").close()
        with mock.patch.object(comfy, "node_packs", lambda: {"ComfyUI-MatAnyone": "other version", "ComfyUI-MMAudio": "missing"}):
            self.assertEqual({x.split("=")[0] for x in models.packages()}, {"omegaconf", "accelerate", "diffusers"})
            rows, have = [], {"omegaconf": "2.4.0", "accelerate": "1.16.0"}
            with mock.patch.object(comfy, "versions", lambda python: have):
                doctor.model_check(lambda *row: rows.append(row))
        self.assertTrue(rows[-1][2].endswith("need: diffusers"), rows[-1])
        self.assertIn("manage.py update", rows[-1][3])


class Commands(Folder):
    def test_comfyui_command(self):
        gtconfig.save({"home": self.dir, "python": sys.executable, "models_dir": os.path.join(self.dir, "elsewhere"), "comfy_args": '["--lowvram"]', "comfy_url": "http://127.0.0.1:8200"})
        os.makedirs(gtconfig.get("comfy_dir"))
        open(os.path.join(gtconfig.get("comfy_dir"), "main.py"), "w").close()
        cmd = service.comfy_command()
        self.assertEqual(cmd[cmd.index("--port") + 1], "8200")
        self.assertEqual(cmd[cmd.index("--listen") + 1], "127.0.0.1")
        self.assertEqual(cmd[cmd.index("--models-directory") + 1], os.path.join(self.dir, "elsewhere"))
        self.assertIn("--lowvram", cmd)
        self.assertNotIn("--output-directory", cmd, "only what differs from the default is passed on")

    def test_start_and_stop(self):
        """Starts a tiny program in place of ComfyUI, finds it by its port and stops it again."""
        with http.server.HTTPServer(("127.0.0.1", 0), http.server.BaseHTTPRequestHandler) as s:
            port = s.server_address[1]
        gtconfig.save({"home": self.dir, "python": sys.executable, "comfy_url": "http://127.0.0.1:%d" % port})
        os.makedirs(gtconfig.get("comfy_dir"))
        with open(os.path.join(gtconfig.get("comfy_dir"), "main.py"), "w") as f:
            f.write("import http.server, json, sys\n"
                    "class H(http.server.BaseHTTPRequestHandler):\n"
                    "    def log_message(self, *a): pass\n"
                    "    def do_GET(self):\n"
                    "        b = json.dumps({'system': {'comfyui_version': 'test'}, 'devices': []}).encode()\n"
                    "        self.send_response(200); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)\n"
                    "print('hello log', flush=True)\n"
                    "http.server.HTTPServer(('127.0.0.1', int(sys.argv[sys.argv.index('--port') + 1])), H).serve_forever()\n")
        with mock.patch("builtins.print"):
            service.start("comfyui", wait=60)
            try:
                self.assertEqual(service.answer("comfyui")["system"]["comfyui_version"], "test")
                self.assertIn("main.py", service.command_of(service.pid_on(port)))
                self.assertIn("hello log", service.tail(service.log_file("comfyui"), 5))
            finally:
                service.stop("comfyui")
        self.assertIsNone(service.answer("comfyui"))

    def test_packages_stay_on_the_chosen_drive(self):
        gtconfig.save({"home": self.dir})
        calls = []
        with mock.patch.dict(os.environ, {"TMPDIR": "/system", "TEMP": "/system", "TMP": "/system"}), mock.patch.object(comfy, "run", lambda cmd, env: calls.append((cmd, env))):
            comfy.pip(["six"], sys.executable)
        cmd, env = calls[-1]            # without uv, an environment that uv created gets its pip first
        self.assertEqual(cmd[-1], "six")
        for name in ("TMPDIR", "TEMP", "TMP", "PIP_CACHE_DIR", "UV_CACHE_DIR"):
            self.assertTrue(env[name].startswith(self.dir), name)
        self.assertTrue(os.path.isdir(env["TMPDIR"]))
        comfy.clean()
        self.assertFalse(os.path.isdir(comfy.cache()))

    def test_remove_keeps_what_others_need(self):
        gtconfig.save({"home": self.dir, "models_dir": os.path.join(self.dir, "models")})
        shared, own = [models.place(f) for f in ("vae/ae.safetensors", "diffusion_models/z_image_int8_convrot.safetensors")]
        for path in (shared, own):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            open(path, "w", encoding="ascii").close()
        with mock.patch.object(models, "installed", lambda p, *a: p == "zimage-turbo"), mock.patch.object(models, "say"):
            models.remove(["zimage"], dry=True)
            self.assertTrue(os.path.isfile(own))
            models.remove(["zimage"], yes=True)
        self.assertEqual((os.path.isfile(shared), os.path.isfile(own)), (True, False))

    def test_autostart_names_the_settings_file(self):
        self.assertEqual(service.manage_command()[-2:], ["--config", os.environ["SUPRFOX_CONFIG"]])
        with mock.patch.dict(os.environ):
            del os.environ["SUPRFOX_CONFIG"]
            self.assertEqual(os.path.basename(service.manage_command()[-1]), "manage.py")

    def test_somebody_elses_comfyui(self):
        """On the port answers a ComfyUI from another folder: neither use nor stop it."""
        mine, other = (os.path.join(self.dir, n, "ComfyUI") for n in ("home", "other"))
        for folder in (mine, other):
            os.makedirs(os.path.join(folder, "custom_nodes"))
        reply = {"/system_stats": {"system": {"argv": ["ComfyUI/main.py"]}}, "/internal/folder_paths": {"custom_nodes": [os.path.join(other, "custom_nodes")]}, "/queue": {}}
        gtconfig.save({"home": os.path.dirname(mine), "python": sys.executable})
        with mock.patch.object(service, "answer", lambda name, path=None, timeout=5: reply[path or "/system_stats"] if name == "comfyui" else None), mock.patch.object(service, "say"), \
                mock.patch.object(service, "pid_on", side_effect=AssertionError("must not get that far")):
            self.assertEqual(service.other_comfy(), other)
            service.start("comfyui")            # without a ComfyUI of its own SUPRfox uses what is there
            with self.assertRaisesRegex(Problem, "not started by SUPRfox"):
                service.stop("comfyui")
            open(os.path.join(mine, "main.py"), "w").close()
            for action in (service.start, service.stop):
                with self.assertRaises(Problem) as e:
                    action("comfyui")
                self.assertEqual(e.exception.code, NEEDS_USER)
                self.assertIn(other, str(e.exception))
            self.assertEqual(service.status()["comfyui"]["other"], other)
            reply["/internal/folder_paths"]["custom_nodes"] = [os.path.join(mine, "custom_nodes")]
            self.assertEqual(service.other_comfy(), "")
            reply["/internal/folder_paths"]["custom_nodes"] = []
            self.assertEqual(service.other_comfy(), "", "an old version that does not tell its folders")

    def test_services_on_another_computer(self):
        gtconfig.save({"comfy_url": "http://192.168.1.50:8188", "studio_url": "http://192.168.1.50:8189"})
        self.assertEqual([service.local(n) for n in service.NAMES], [False, False])
        self.assertEqual(service.url_of("studio"), "http://192.168.1.50:8189")
        with mock.patch.object(service, "answer", return_value=None):
            self.assertTrue(all(s["remote"] and not s["log"] for s in service.status().values()))
            for n in service.NAMES:
                for action in (service.start, service.stop):
                    with self.assertRaisesRegex(Problem, "another machine"):
                        action(n)
        gtconfig.save({"comfy_url": None, "studio_url": None, "studio_listen": "0.0.0.0", "studio_port": 9000})
        self.assertEqual((service.url_of("studio"), service.port_of("studio"), service.local("studio")), ("http://127.0.0.1:9000", 9000, True))
        gtconfig.save({"studio_listen": "192.168.1.50"})
        self.assertEqual((service.url_of("studio"), service.local("studio")), ("http://192.168.1.50:9000", True), "bound to one address it only answers there")

    def test_doctor_before_the_installation(self):
        gtconfig.save({"home": None})
        with mock.patch.dict(os.environ, {"SUPRFOX_HOME": os.path.join(self.dir, "home")}), mock.patch.object(service, "answer", return_value=None), \
                mock.patch.object(gtconfig, "find_tools", return_value=("ffmpeg", "ffprobe")), mock.patch.object(comfy.shutil, "which", return_value=None), \
                mock.patch.object(doctor, "out", return_value="ffmpeg version 8 libx264 T rubberband T zscale "):
            with mock.patch.object(comfy, "base_python", return_value="/python3.13"):
                r = doctor.check()
                self.assertEqual((r["ok"], r["installed"]), (True, False), "an empty computer is not broken: %s" % r["checks"])
                self.assertIn("Disk", [c["area"] for c in r["checks"]])
            with mock.patch.object(comfy, "base_python", return_value=None):
                self.assertFalse(doctor.check()["ok"], "without uv and Python 3.13 the installation would fail")
            gtconfig.save({"comfy_dir": os.path.join(self.dir, "gone")})
            with mock.patch.object(comfy, "base_python", return_value="/python3.13"):
                self.assertFalse(doctor.check()["ok"], "an installation that disappeared is a problem")

    def test_python_that_cannot_create_environments(self):
        """Debian and Ubuntu split off the package python3.x-venv. Without it the installation would stop halfway, so doctor names it."""
        def out(cmd, *a, **kw):
            return None if "ensurepip" in cmd[-1] else "/usr/bin/python3.12"

        rows = []
        with mock.patch.object(comfy.shutil, "which", side_effect=lambda name, *a, **kw: "/usr/bin/" + name if name in ("python3.12", "py") else None), \
                mock.patch.object(comfy, "out", side_effect=out):
            self.assertIsNone(comfy.base_python())
            doctor.python_check(lambda *row: rows.append(row))
            with self.assertRaisesRegex(Problem, "python3.12-venv"):
                comfy.make_env(self.dir)
        self.assertEqual([r[0] for r in rows], ["fail"])
        self.assertIn("python3.12-venv", rows[0][3])
        self.assertNotIn("venv", os.listdir(self.dir), "nothing half finished stays behind")

    def test_drives(self):
        d = hardware.drives()
        self.assertTrue(d and all(os.path.isdir(p) and free >= 0 for p, free in d))
        self.assertEqual(d, sorted(d, key=lambda x: -x[1]))

    def test_foreign_program_is_not_stopped(self):
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), http.server.BaseHTTPRequestHandler)
        self.addCleanup(server.server_close)
        gtconfig.save({"comfy_url": "http://127.0.0.1:%d" % server.server_address[1]})
        with mock.patch.object(service, "command_of", return_value="some other program"), self.assertRaisesRegex(Exception, "another program"):
            service.stop("comfyui")

    def test_skill_copy(self):
        with mock.patch("builtins.print"):
            skill.install(os.path.join(self.dir, "skills"))
        dest = os.path.join(self.dir, "skills", "suprfox")
        self.assertTrue(os.path.isfile(os.path.join(dest, "scripts", "suprfox.py")))
        self.assertTrue(skill.current(dest))
        with open(os.path.join(dest, "scripts", "gst.py"), "a", encoding="utf-8") as f:
            f.write("\n")
        self.assertFalse(skill.current(dest))

    def test_manage_py(self):
        env = dict(os.environ, SUPRFOX_HOME=os.path.join(self.dir, "home"))
        for args, code in ((["--help"], 0), (["models", "list"], 0), (["models", "list", "--json"], 0), (["install", "--dry-run", "--tier", "8"], 0), (["config", "list"], 0), (["nodes", "list"], 0),
                           (["status", "--json"], 0), (["models", "add", "nonsense", "--yes"], 1), (["models", "add", "h3", "--dry-run"], 0), (["models", "add", "matte", "--yes"], 3)):
            with self.subTest(args=args):
                r = subprocess.run([sys.executable, os.path.join(REPO, "manage.py"), *args], env=env, capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=120)
                self.assertEqual(r.returncode, code, r.stdout[-1500:] + r.stderr[-1500:])
                self.assertNotIn("Traceback", r.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "home")), "none of these calls may write anything")


class Downloads(Folder):
    def setUp(self):
        super().setUp()
        self.data = random.Random(1).randbytes(70 << 20) if hasattr(random.Random, "randbytes") else os.urandom(70 << 20)
        self.cuts, self.hits, self.lock = 5, [], threading.Lock()
        test = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                a, b = map(int, self.headers["Range"].split("=")[1].split("-"))
                with test.lock:
                    test.hits.append((a, b))
                    cut = test.cuts > 0
                    test.cuts -= cut
                if self.path != "/file":
                    self.send_error(404)
                    return
                body = test.data[a:b + 1]
                self.send_response(206)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body[:len(body) // 3] if cut else body)        # the first answers break off in the middle

        class Server(http.server.ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, *a):
                pass
        self.server = Server(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = "http://127.0.0.1:%d/file" % self.server.server_address[1]
        self.dest = os.path.join(self.dir, "models", "x.safetensors")

    def job(self, **kw):
        return dict({"url": self.url, "dest": self.dest, "size": len(self.data), "sha256": hashlib.sha256(self.data).hexdigest()}, **kw)

    def run_jobs(self, *jobs):
        with mock.patch("time.sleep"):
            return download.Downloader(list(jobs), log=lambda *a: None).run()

    def test_interrupted_connections(self):
        self.assertEqual(self.run_jobs(self.job()), [])
        with open(self.dest, "rb") as f:
            self.assertEqual(f.read(), self.data)
        self.assertEqual(os.listdir(os.path.dirname(self.dest)), ["x.safetensors"], "no leftovers")
        self.assertGreater(len(self.hits), 5)

    def test_resume(self):
        os.makedirs(os.path.dirname(self.dest))
        half = len(self.data) // 2
        with open(self.dest + ".part", "wb") as f:
            f.write(self.data[:half] + bytes(len(self.data) - half))
        with open(self.dest + ".part.json", "w") as f:
            json.dump({"size": len(self.data), "url": self.url, "segs": [[0, len(self.data) - 1, half]]}, f)
        self.assertEqual(self.run_jobs(self.job()), [])
        self.assertGreaterEqual(min(a for a, _ in self.hits), half, "the first half is not loaded again")
        with open(self.dest, "rb") as f:
            self.assertEqual(f.read(), self.data)

    def test_wrong_checksum(self):
        self.assertTrue(self.run_jobs(self.job(sha256="0" * 64)))
        self.assertFalse(os.path.exists(self.dest), "a damaged file never gets its final name")

    def test_missing_file(self):
        self.assertTrue(self.run_jobs(self.job(url=self.url + "nope")))
        self.assertFalse(os.path.exists(self.dest))


if __name__ == "__main__":
    unittest.main()
