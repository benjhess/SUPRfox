"""Command line of manage.py."""
import argparse, json, os, shutil, subprocess, sys, tempfile, time

from . import comfy, doctor, hardware, models, service, skill
from .common import NEEDS_USER, Problem, REPO, SCRIPTS, confirm, count, existing, gtconfig, run, say, size_text

EPILOG = """typical order on a new machine:
  manage.py doctor                          what is there, what is missing
  manage.py install --dry-run               hardware, memory tier and the plan, changes nothing
  manage.py install --packs starter --yes   ComfyUI, Python environment, nodes and the first models
  manage.py start                           ComfyUI and the web interface on http://127.0.0.1:8189
  manage.py test                            generates a small image
  manage.py skill install                   the skill for Claude Code, Codex and other agents
exit codes: 0 fine, 1 error, 3 the user has to decide something first (license terms, access token, confirmation)"""


def comfy_folder(path):
    """The folder with main.py, also when the folder around it was given (portable Windows build)."""
    path = os.path.abspath(os.path.expanduser(path))
    for p in (path, os.path.join(path, "ComfyUI"), os.path.join(path, "ComfyUI_windows_portable", "ComfyUI")):
        if os.path.isfile(os.path.join(p, "main.py")):
            return p
    raise Problem("There is no ComfyUI in %s (no main.py)." % path)


def cmd_install(a):
    hw = hardware.detect()
    say("This computer: " + hardware.text(hw))
    for n in hw["notes"]:
        say("Note: " + n)
    if hw["os"] == "macos" and hw["arch"] != "arm64":
        raise Problem("SUPRfox cannot be installed on this Mac, see the note above.")
    if a.tier:
        tier = a.tier
    else:
        tier = int(gtconfig.get("tier") or hw["tier"])
    if a.home:
        os.environ["SUPRFOX_HOME"] = os.path.abspath(os.path.expanduser(a.home))
    home = gtconfig.get("home")
    if a.comfy:
        os.environ["COMFY_DIR"] = comfy_folder(a.comfy)
    elif a.home and gtconfig.source("comfy_dir") == "config":
        os.environ["COMFY_DIR"] = os.path.join(home, "ComfyUI")
    folder = gtconfig.get("comfy_dir")
    there = os.path.isfile(os.path.join(folder, "main.py"))
    own = there and os.path.dirname(folder) == home          # set up by this installer, so it may be completed and repaired
    python = a.python or (gtconfig.get("python") if gtconfig.source("python") != "default" and not a.home and not a.comfy else None) or (comfy.find_python(folder) if there else None)
    if python and not os.path.isfile(python):
        python = None
    if there and not own and not python:
        raise Problem("The Python environment of the ComfyUI in %s was not found. Name it with --python PATH." % folder)
    key, torch = comfy.torch_choice(hw)
    packs = [] if a.packs in ("none", "") else a.packs.replace(",", " ").split()
    say("\nPlan")
    say("  folder       %s" % home)
    say("  ComfyUI      %s" % ("%s, version %s, already there%s" % (folder, comfy.version_of(folder) or "unknown", "" if own else ", stays as it is") if there else "%s, version %s from %s" % (folder, comfy.SW["comfyui"]["version"], comfy.SW["comfyui"]["repo"])))
    if there and comfy.older(comfy.version_of(folder), comfy.SW["comfyui"]["version"]):
        say("               WARNING: older than the tested version %s, newer models will not run in it. After this, \"manage.py update --comfy\" would update it, but ask the user first." % comfy.SW["comfyui"]["version"])
    if there and not own and os.path.isfile(os.path.join(folder, "extra_model_paths.yaml")):
        say("               Note: it also reads models from other folders (extra_model_paths.yaml). manage.py only looks in %s and would download those models again." % gtconfig.get("models_dir"))
    say("  Python       %s" % (python or "new environment in " + os.path.join(home, "venv")))
    say("  PyTorch      %s" % ("as installed there" if there and not own else "%s%s" % (" ".join(torch["packages"]), " from " + torch["index"] if torch.get("index") else "")))
    say("  memory tier  %d GB%s" % (tier, "" if tier == hw["tier"] else " (measured: %d)" % hw["tier"]))
    p = models.plan(packs, tier) if packs else None
    models.print_present(p["packs"] if p else [], tier)
    drive, model_drive = existing(home), existing(gtconfig.get("models_dir"))
    free, need = shutil.disk_usage(drive).free, 0 if there else torch["gb"] * 1e9
    if p and os.stat(drive).st_dev == os.stat(model_drive).st_dev:      # on a drive of their own models.add() checks the space
        need += p["bytes"]
    say("  model packs  %s" % (", ".join(packs) or "none"))
    say("  disk space   %s needed, %s free" % ("about " + size_text(need) if need else "nothing", size_text(free)))
    if p:
        say("")
        models.print_plan(p, tier)
        models.check_terms(p, tier, a.accept_licenses, a.dry_run)
    if need and free < need + 5e9:
        text = "Not enough disk space in %s: %s free, about %s needed plus 5 GB of reserve." % (home, size_text(free), size_text(need))
        if not a.dry_run:
            raise Problem(text)
        say("WARNING: " + text)
    other = service.other_comfy()
    if other:
        say("\nNote: another ComfyUI is running at %s, the one in %s. Before \"manage.py start\" it has to stop, or SUPRfox's gets a port of its own: "
            "manage.py config set comfy_url http://127.0.0.1:8288" % (service.url_of("comfyui"), other))
    if a.dry_run:
        say("\nDry run, nothing was changed.")
        return
    confirm("Set this up now?", a.yes)
    os.makedirs(home, exist_ok=True)
    if not there:
        say("\nComfyUI")
        comfy.fetch(comfy.SW["comfyui"]["repo"], comfy.SW["comfyui"]["commit"], folder)
    if not python:
        say("\nPython environment")
        python = comfy.make_env(home)
    # save early: a repeated start after an interruption continues with the same folders
    save = {"home": home, "comfy_dir": folder, "python": os.path.abspath(python), "tier": str(tier), "repo": REPO}
    if a.lan:
        save["studio_listen"] = "0.0.0.0"
    gtconfig.save(save)
    os.environ["SUPRFOX_PYTHON"] = save["python"]
    if own or not there:
        say("\nPyTorch and ComfyUI's packages")
        if a.torch != "skip":
            comfy.install_torch(python, hw, latest=a.torch == "latest", again=a.torch == "reinstall")
        comfy.install_requirements(python, folder)
    say("\nNodes")
    comfy.install_own_nodes(python)
    comfy.pip_install(models.packages(), python)
    if packs:
        say("\nModels")
        models.add(packs, tier, yes=True, accepted=True)
    say("\nDone. The settings are in %s." % gtconfig.path())
    if not all(gtconfig.find_tools()):
        say("ffmpeg is still missing, video and audio need it: " + gtconfig.ffmpeg_hint())
    say("Next: \"manage.py start\", then \"manage.py test\" and \"manage.py skill install\". \"manage.py models list\" shows what else there is.")


def cmd_doctor(a):
    r = doctor.check()
    if a.json:
        say(json.dumps(r, indent=1, ensure_ascii=False))
    else:
        for c in r["checks"]:
            say("%-5s %-16s %s%s" % ({"ok": "ok", "warn": "WARN", "fail": "FAIL", "info": "info"}[c["level"]], c["area"], c["text"], "\n%23s-> %s" % ("", c["fix"]) if c["fix"] else ""))
        say("\nPlease fix the lines marked FAIL first." if not r["ok"] else "\nEverything needed is in place." if r["installed"] else "\nThis computer is ready. SUPRfox is not installed yet, that is the next step: manage.py install --dry-run")
    return 0 if r["ok"] else 1


def cmd_models(a):
    t = a.tier or models.tier()
    if a.action == "list":
        if a.json:
            say(json.dumps({"tier": t, "packs": [models.info(p, t) for p in models.PACKS], "bundles": models.BUNDLES, "licenses": models.LICENSES}, indent=1, ensure_ascii=False))
        else:
            models.print_list(t, a.packs[0] if a.packs else None)
    elif a.action == "verify":
        return 1 if models.verify(a.packs, t, a.deep) else 0
    elif not a.packs:
        raise Problem("Which packs? \"manage.py models list\" shows them.")
    elif not service.local("comfyui"):
        raise Problem("ComfyUI runs on another machine (%s), its models are there. Run this command on that machine." % service.url_of("comfyui"))
    elif a.action == "add":
        models.add(a.packs, t, a.yes, a.accept_licenses, a.dry_run, a.parallel, a.connections)
    else:
        models.remove(a.packs, a.yes, a.dry_run)


def cmd_nodes(a):
    if a.action == "list":
        state = comfy.node_packs()
        for n, p in comfy.SW["node_packs"].items():
            say("%-13s %-24s %-24s %s" % (state[n], n, p["license"], p["for"]))
        return
    names = a.names or [n for n, s in comfy.node_packs().items() if s == "other version" and a.action == "update"]
    for n in names:
        comfy.install_node_pack(n, update=a.action == "update")
    say("Restart ComfyUI to load them: manage.py restart comfyui" if names else "Nothing to do.")


def cmd_service(a):
    names = [a.name] if a.name else [n for n in service.NAMES if service.local(n)]
    if not names:
        raise Problem("ComfyUI and the web server are configured on another machine (%s, %s). Run this there." % tuple(map(service.url_of, service.NAMES)))
    if a.cmd in ("stop", "restart") and "comfyui" in names:
        service.check_comfy()
        n = 0 if a.force else service.queue_length()
        if n:
            raise Problem("ComfyUI still has %s in its queue. Wait for that, or repeat with --force to abort." % count(n, "job"), NEEDS_USER)
    if a.cmd in ("stop", "restart"):
        for n in reversed(names):
            service.stop(n)
    if a.cmd in ("start", "restart"):
        for n in names:
            service.start(n, a.wait)


def cmd_status(a):
    s = service.status()
    if a.json:
        say(json.dumps(s, indent=1))
        return
    for n, e in s.items():
        say("%-22s %s  %s" % (service.TITLE[n], "running    " if e["running"] else "not running", e["url"]))
        if e.get("version"):
            say("%22s ComfyUI %s, PyTorch %s, %s, %.1f of %.1f GB VRAM free, %s in the queue" % ("", e["version"], e["torch"], e["device"], e["vram_free"] / 2**30, e["vram_total"] / 2**30, count(e["queue"], "job")))
        if e.get("other"):
            say("%22s WARNING: this is the ComfyUI in %s, not the one SUPRfox is set up with (%s)" % ("", e["other"], gtconfig.get("comfy_dir")))
        if e["log"]:
            say("%22s log: %s" % ("", e["log"]))


def cmd_logs(a):
    path = service.log_file(a.name)
    for line in service.tail(path, a.n):
        say(line)
    if a.follow:
        with open(path, encoding="utf-8", errors="replace") as f:
            f.seek(0, 2)
            while True:
                line = f.readline()
                if line:
                    print(line, end="", flush=True)
                else:
                    time.sleep(0.5)


def cmd_autostart(a):
    if a.state == "status":
        say("Autostart is " + ("on." if service.autostart_on() else "off."))
    else:
        service.autostart(a.state == "on")


def cmd_skill(a):
    if a.action == "install":
        skill.install(a.target, a.link)
        return
    for k, v in skill.places().items():
        say("%-7s %-9s %s" % (k, "current" if skill.current(v) else "outdated", v))
    if not skill.places():
        say("Not installed for any agent.")


def cmd_config(a):
    if a.action == "path":
        say(gtconfig.path())
    elif a.action == "list" or not a.key:
        for k, (env, _, text) in gtconfig.KEYS.items():
            say("%-17s %-11s %s\n%30s%s (%s)" % (k, gtconfig.source(k), gtconfig.get(k), "", text, env))
    elif a.key not in gtconfig.KEYS:
        raise Problem("There is no setting \"%s\". \"manage.py config list\" shows all of them." % a.key)
    elif a.action == "get":
        v = gtconfig.get(a.key)
        say(json.dumps(v) if isinstance(v, (list, bool)) else str(v))
    else:
        if a.action == "set" and not a.value:
            raise Problem("Which value? For lists give several words or a JSON list.")
        gtconfig.save({a.key: " ".join(a.value[a.value[0] == "--":]) if a.action == "set" else None})
        say("%s = %s" % (a.key, gtconfig.get(a.key)))
        if gtconfig.source(a.key) == "environment":
            say("Note: the environment variable %s overrides this." % gtconfig.KEYS[a.key][0])
        if any(service.local(n) and service.answer(n) for n in service.NAMES):
            say("Restart to apply it: manage.py restart")


def cmd_update(a):
    """Brings everything outside of the repository to the state of the repository."""
    if a.comfy:
        folder = gtconfig.get("comfy_dir")
        say("ComfyUI %s -> %s" % (comfy.version_of(folder), comfy.SW["comfyui"]["version"]))
        confirm("Switch the ComfyUI in %s to the tested version? Local changes to its files would stop this." % folder, a.yes)
        comfy.fetch(comfy.SW["comfyui"]["repo"], comfy.SW["comfyui"]["commit"], folder)
        comfy.install_requirements(gtconfig.get("python"), folder)
        for n, s in comfy.node_packs().items():
            if s == "other version":
                comfy.install_node_pack(n, update=True)
    if service.local("comfyui"):
        comfy.install_own_nodes()
        comfy.pip_install(models.packages())
    for folder in skill.places().values():
        if not skill.current(folder):
            skill.install(os.path.dirname(folder))
    gtconfig.save({"repo": REPO})
    say("Up to date. Restart to load it: manage.py restart")


def cmd_test(a):
    """One real image through the whole chain, or with --units the unit tests of the repository."""
    if a.units:
        run([gtconfig.get("python"), "-s", "-W", "ignore::ResourceWarning", "-m", "unittest", "discover", "-s", os.path.join(REPO, "tests"), "-t", REPO], cwd=REPO)
        return
    if not service.answer("comfyui"):
        raise Problem("ComfyUI is not running. Start it first: manage.py start")
    service.check_comfy()
    dest = a.out or os.path.join(tempfile.gettempdir(), "suprfox-test")
    os.makedirs(dest, exist_ok=True)
    begin = time.time()
    cmd = [gtconfig.get("python"), "-s", os.path.join(SCRIPTS, "suprfox.py"), "image", "a red fox sitting in fresh snow, photograph, soft morning light", "--seed", "1", "--out", dest]
    run(cmd + ["--model", a.model or next((m for m in ("zimage-turbo", "klein", "moss", "krea", "qwen-turbo") if models.installed(m)), "zimage-turbo")])
    say("The whole chain works. It took %d seconds, the first time includes loading the model." % (time.time() - begin))


def parser():
    p = argparse.ArgumentParser(prog="manage.py", description="Installs and runs SUPRfox: ComfyUI, model packs, the web interface and the agent skill.", epilog=EPILOG,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="cmd", required=True, metavar="command")

    def sub(name, fn, text):
        c = s.add_parser(name, help=text, description=text)
        c.set_defaults(fn=fn)
        return c
    c = sub("doctor", cmd_doctor, "check hardware, ComfyUI, ffmpeg, nodes, models and services")
    c.add_argument("--json", action="store_true")
    c = sub("install", cmd_install, "set up ComfyUI, the Python environment, nodes and model packs, can be repeated at any time")
    c.add_argument("--home", help="folder for everything large (default: %s)" % gtconfig.get("home"))
    c.add_argument("--comfy", metavar="PATH", help="use an existing ComfyUI instead of a new one, it is not updated")
    c.add_argument("--python", metavar="PATH", help="Python of that ComfyUI, if it is not found by itself")
    c.add_argument("--tier", type=int, choices=hardware.TIERS, help="memory tier in GB (default: measured). It is saved and also decides about later downloads")
    c.add_argument("--packs", default="starter", help="model packs or bundles, separated by commas (default: starter), none for no models")
    c.add_argument("--torch", choices=("tested", "latest", "reinstall", "skip"), default="tested", help="which PyTorch (default: the tested version)")
    c.add_argument("--lan", action="store_true", help="open the web interface to the local network (there is no login)")
    c.add_argument("--accept-licenses", action="store_true", help="the user has seen the license terms and agrees, or wants MiniMax H3 anyway")
    c.add_argument("--yes", action="store_true", help="do not ask")
    c.add_argument("--dry-run", action="store_true", help="only show the plan")
    c = sub("models", cmd_models, "list, download, check and delete model packs")
    c.add_argument("action", choices=("list", "add", "verify", "remove"))
    c.add_argument("packs", nargs="*", help="packs or bundles")
    c.add_argument("--tier", type=int, choices=hardware.TIERS, help="memory tier for this call")
    c.add_argument("--dry-run", action="store_true")
    c.add_argument("--accept-licenses", action="store_true", help="the user has seen the license terms and agrees, or wants MiniMax H3 anyway")
    c.add_argument("--yes", action="store_true")
    c.add_argument("--deep", action="store_true", help="verify: compare the SHA-256 checksums, not only the size")
    c.add_argument("--parallel", type=int, default=2, help="files at the same time")
    c.add_argument("--connections", type=int, default=4, help="connections per file")
    c.add_argument("--json", action="store_true")
    c = sub("nodes", cmd_nodes, "third-party ComfyUI node packs")
    c.add_argument("action", choices=("list", "add", "update"))
    c.add_argument("names", nargs="*")
    for name, text in (("start", "start ComfyUI and the web interface"), ("stop", "stop them"), ("restart", "restart them")):
        c = sub(name, cmd_service, text)
        c.add_argument("name", nargs="?", choices=service.NAMES, help="only this one")
        if name != "stop":
            c.add_argument("--wait", type=int, default=240, help="seconds to wait for the start")
        if name != "start":
            c.add_argument("--force", action="store_true", help="stop ComfyUI even if jobs are in its queue")
    c = sub("status", cmd_status, "what is running")
    c.add_argument("--json", action="store_true")
    c = sub("logs", cmd_logs, "last lines of a log")
    c.add_argument("name", choices=service.NAMES)
    c.add_argument("-n", type=int, default=60)
    c.add_argument("-f", "--follow", action="store_true")
    c = sub("autostart", cmd_autostart, "start everything when the user signs in")
    c.add_argument("state", choices=("on", "off", "status"))
    c = sub("skill", cmd_skill, "install the skill for coding agents")
    c.add_argument("action", choices=("install", "status"))
    c.add_argument("--target", help="claude, codex, agents or a folder (default: every agent found on this machine)")
    c.add_argument("--link", action="store_true", help="link instead of copy, so it follows the repository")
    c = sub("config", cmd_config, "show and change settings")
    c.add_argument("action", choices=("list", "get", "set", "unset", "path"))
    c.add_argument("key", nargs="?")
    c.add_argument("value", nargs=argparse.REMAINDER, help="words or a JSON list, may start with --")
    c = sub("update", cmd_update, "after a git pull: bring nodes and skill to the state of the repository")
    c.add_argument("--comfy", action="store_true", help="also switch ComfyUI and the node packs to the tested versions")
    c.add_argument("--yes", action="store_true")
    c = sub("test", cmd_test, "generate a small image to check the whole chain")
    c.add_argument("--model", help="image model (default: the smallest one that is installed)")
    c.add_argument("--out", help="folder for the image (default: a temporary one)")
    c.add_argument("--units", action="store_true", help="run the unit tests of the repository instead, for changes to the code")
    return p


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["--config"] and len(argv) > 1:          # like SUPRFOX_CONFIG, for places where no environment variable can be set
        os.environ["SUPRFOX_CONFIG"] = argv[1]
        gtconfig.load(fresh=True)
        argv = argv[2:]
    a = parser().parse_args(argv)
    try:
        code = a.fn(a) or 0
        comfy.clean()
        return code
    except Problem as e:
        print("ERROR: %s" % e if e.code == 1 else str(e), file=sys.stderr)
        return e.code
    except KeyboardInterrupt:
        print("\nInterrupted. Repeat the command to continue.", file=sys.stderr)
        return 130
