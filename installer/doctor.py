"""Checks the whole installation and says for every problem how to fix it."""
import os, platform, re, shutil, sys

from . import comfy, download, hardware, models, service, skill
from .common import WINDOWS, count, existing, gtconfig, out, size_text


def driver_check(add, hw):
    g = hw["gpu"]
    add("ok" if g["vendor"] != "none" else "warn", "Computer", "%s. Memory tier %s%s" % (
        hardware.text(hw), models.tier(), "" if not gtconfig.get("tier") or int(gtconfig.get("tier")) == hw["tier"] else " (configured, measured: %d)" % hw["tier"]))
    for n in hw["notes"]:
        add("warn", "Computer", n)


def ffmpeg_check(add):
    ff, fp = gtconfig.find_tools()
    if not ff or not fp:
        add("fail", "ffmpeg", "ffmpeg or ffprobe is missing", gtconfig.ffmpeg_hint())
        return
    v = re.search(r"version (\S+)", out([ff, "-version"]) or "")
    filters = out([ff, "-hide_banner", "-filters"]) or ""
    lack = [f for f in ("rubberband", "zscale") if not re.search(r"\s%s\s" % f, filters)]
    text = "%s, %s" % (v.group(1) if v else "unknown version", ff)
    if lack:
        text += ". Without %s SUPRfox uses simpler replacements (%s)" % (" and ".join(lack), " and ".join({"rubberband": "transposing audio", "zscale": "HDR video"}[f] for f in lack))
    add("ok", "ffmpeg", text)
    if "libx264" not in (out([ff, "-hide_banner", "-encoders"]) or ""):
        add("fail", "ffmpeg", "this build has no H.264 encoder (libx264), videos cannot be exported", gtconfig.ffmpeg_hint())


def python_check(add):
    """Before the installation: is there a Python the environment can be made from?"""
    base = None if shutil.which("uv") else comfy.base_python()
    if shutil.which("uv") or base:
        add("ok", "Python", "for ComfyUI: %s" % (base or "uv is there and brings Python %s" % comfy.SW["python"][0]))
    else:
        add("fail", "Python", *comfy.no_python())


def comfy_check(add, hw):
    folder, python = gtconfig.get("comfy_dir"), gtconfig.get("python")
    if not comfy.there():
        lost = gtconfig.source("comfy_dir") != "default"        # the installer writes this setting, so there was one
        add("fail" if lost else "info", "ComfyUI", ("not found in " if lost else "not installed yet, it would go to ") + folder, "manage.py install, or manage.py install --comfy PATH for an existing one")
        python_check(add)
        return False
    version, want = comfy.version_of(folder), comfy.SW["comfyui"]
    older = comfy.older(version, want["version"])
    add("warn" if older else "ok", "ComfyUI", "%s in %s%s" % (version or "unknown version", folder, "" if comfy.commit_of(folder) == want["commit"] else ", tested with %s" % want["version"]),
        "update ComfyUI, newer models need it" if older else "")
    t = comfy.torch_info(python)
    if not t:
        add("fail", "Python", "%s cannot load PyTorch" % python, "manage.py install repeats the missing steps")
        return False
    cuda, mps, xpu = t["cuda"], t["mps"], t["xpu"]
    gpu = cuda or mps or xpu
    add("ok" if gpu or hw["gpu"]["vendor"] == "none" else "fail", "PyTorch", "%s with Python %s, %s" % (t["torch"], t["python"], "CUDA or ROCm works" if cuda else "Apple GPU works" if mps else "Intel GPU works" if xpu else "CPU only"),
        "" if gpu or hw["gpu"]["vendor"] == "none" else "PyTorch was installed without support for this GPU. Update the driver, then: manage.py install --torch reinstall")
    lack = [m for m in ("aiohttp", "PIL", "numpy", "cv2") if not comfy.importable(python, m)]
    if lack:
        add("fail", "Python", "missing modules: " + ", ".join(lack), "manage.py install")
    return True


def node_check(add):
    here = os.path.isfile(comfy.custom_nodes(comfy.SW["own_nodes"]["folder"], "__init__.py"))
    add("ok" if here and comfy.own_nodes_current() else "fail" if not here else "warn", "SUPRfox nodes", "current" if here and comfy.own_nodes_current() else "missing" if not here else "older than this repository",
        "" if here and comfy.own_nodes_current() else "manage.py update")
    packs = comfy.node_packs()
    running = bool(service.answer("comfyui")) and not service.other_comfy()
    if running and here and not service.answer("comfyui", "/object_info/SuprfoxScreenFill"):
        add("warn", "SUPRfox nodes", "installed, but the running ComfyUI has not loaded them", "manage.py restart comfyui, then look at manage.py logs comfyui")
    for name, state in packs.items():
        if state == "missing":
            need = [p for p in models.PACKS if name in models.PACKS[p].get("nodes", []) and models.installed(p)]
            if need:
                add("fail", name, "missing, but needed by: " + ", ".join(need), "manage.py nodes add " + name)
            continue
        loaded = not running or bool(service.answer("comfyui", "/object_info/" + comfy.SW["node_packs"][name]["provides"][0]))
        add("ok" if loaded else "fail", name, ("tested version" if state == "ok" else "another version than the tested one") + ("" if loaded else ", but the running ComfyUI has not loaded it"),
            "" if loaded else "manage.py restart comfyui. If that does not help: manage.py logs comfyui -n 200 shows the import error")


def model_check(add):
    have = [p for p in models.PACKS if models.installed(p)]
    add("ok" if have else "warn", "Models", "installed packs: " + ", ".join(have) if have else "no model pack is installed", "" if have else "manage.py models add starter")
    for f in models.FILES:
        if models.state(f) == "size":
            add("warn", "Models", "%s has another size than in the catalog (a different version or an incomplete download)" % f)
    lack = comfy.missing_packages(models.packages(), gtconfig.get("python"))
    if lack:
        add("warn", "Python", "packages are missing that some of the installed models and node packs need: " + ", ".join(p.split("=")[0] for p in lack), "manage.py update, then manage.py restart comfyui")


def download_check(add):
    folder = existing(gtconfig.get("models_dir"))
    free, device = shutil.disk_usage(folder).free, os.stat(folder).st_dev
    more = ["%s on %s" % (size_text(f), d) for d, f in hardware.drives() if os.stat(d).st_dev != device and f > 20e9]
    add("ok" if free > 20e9 else "warn", "Disk", "%s free for models (%s)%s" % (size_text(free), gtconfig.get("models_dir"), ". Also free: " + ", ".join(more) if more else ""),
        "" if free > 20e9 else "a folder on another drive: manage.py install --home FOLDER")
    add("info", "Hugging Face", "an access token is stored" if download.token() else "no access token. Only needed for models whose authors want an account, manage.py models add says which")


def service_check(add):
    other = service.other_comfy()
    for name, s in service.status().items():
        text = "running at " + s["url"] if s["running"] else "not running" + (", configured at " + s["url"] if s.get("remote") else "")
        if name == "comfyui" and s["running"]:
            text += ", %s, %s in the queue" % (s.get("device") or "unknown device", count(s.get("queue", 0), "job"))
        if name == "comfyui" and other and comfy.there():
            add("fail", service.TITLE[name], "%s. But this is the one in %s, not the one SUPRfox is set up with" % (text, other), "ask the user, manage.py start names the choices")
        elif name == "comfyui" and other:
            add("info", service.TITLE[name], "%s. It is the one in %s, SUPRfox did not install it" % (text, other), "ask the user whether SUPRfox should use it (manage.py install --comfy PATH) or get its own")
        else:
            add("ok" if s["running"] else "info", service.TITLE[name], text, "" if s["running"] else "start it on that computer" if s.get("remote") else "manage.py start" if comfy.there() else "")
    for key, what in (("comfy_listen", "ComfyUI"), ("studio_listen", "The web server")):
        if gtconfig.get(key) not in ("127.0.0.1", "localhost", "::1"):
            add("warn", "Network", "%s is open to the local network (%s = %s). There is no login: only do that in a network you trust, never on the internet" % (what, key, gtconfig.get(key)))
    where = skill.places()
    if where:
        old = [k for k, v in where.items() if not skill.current(v)]
        add("warn" if old else "ok", "Skill", "installed for " + ", ".join(where) + (" (outdated: %s)" % ", ".join(old) if old else ""), "manage.py skill install" if old else "")
    else:
        add("info", "Skill", "not installed for any agent", "manage.py skill install")


def check():
    rows = []

    def add(level, area, text, fix=""):
        rows.append({"level": level, "area": area, "text": text, "fix": fix})
    hw = hardware.detect()
    if service.local("comfyui"):
        driver_check(add, hw)
    else:
        add("ok", "Computer", "%s. The computing is done at %s" % (hardware.text(hw), service.url_of("comfyui")))
    add("ok" if sys.version_info >= (3, 9) else "fail", "Python", "manage.py runs with %s" % platform.python_version())
    add("ok" if shutil.which("git") else "info", "git", "found" if shutil.which("git") else "missing, ComfyUI and node packs are downloaded as archives instead",
        "" if shutil.which("git") else "winget install Git.Git" if WINDOWS else "install git with the package manager")
    ffmpeg_check(add)
    if service.local("comfyui"):
        if comfy_check(add, hw):
            node_check(add)
            model_check(add)
        download_check(add)
    service_check(add)
    return {"ok": not any(r["level"] == "fail" for r in rows), "installed": comfy.there() or not service.local("comfyui"), "hardware": hw, "checks": rows,
            "config": {k: {"value": gtconfig.get(k), "source": gtconfig.source(k)} for k in gtconfig.KEYS}}
