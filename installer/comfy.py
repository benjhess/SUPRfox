"""Sets up ComfyUI: source at a fixed commit, Python environment, PyTorch for the hardware, node packs and SUPRfox's own nodes."""
import io, json, os, re, shutil, tarfile, tempfile, urllib.request

from .common import MAC, Problem, REPO, WINDOWS, catalog, gtconfig, out, run, say

SW = catalog("software")
# These packages belong to ComfyUI. No node pack may change them, or ComfyUI itself breaks.
PROTECTED = ("torch", "torchvision", "torchaudio", "numpy", "transformers", "tokenizers", "safetensors", "pillow", "aiohttp", "huggingface_hub", "einops", "kornia",
             "scipy", "comfy-aimdo", "comfy-kitchen", "comfyui-frontend-package", "comfyui-workflow-templates")


# ---------------------------------------------------------------- Source code

def fetch(repo, commit, dest):
    """Brings a GitHub repository to exactly this commit: with git (so it can be updated later), without git as an archive."""
    git = shutil.which("git")
    if git:
        if not os.path.isdir(os.path.join(dest, ".git")):
            os.makedirs(dest, exist_ok=True)
            run([git, "init", "-q", dest])
            run([git, "-C", dest, "remote", "add", "origin", repo])
        run([git, "-C", dest, "fetch", "-q", "--depth", "1", "origin", commit])
        run([git, "-C", dest, "-c", "advice.detachedHead=false", "checkout", "-q", commit])
        return
    url = "%s/archive/%s.tar.gz" % (repo, commit)
    say("  git is missing, downloading " + url)
    with urllib.request.urlopen(url, timeout=300) as r:
        data = r.read()
    with tempfile.TemporaryDirectory() as tmp, tarfile.open(fileobj=io.BytesIO(data)) as t:
        root = os.path.realpath(tmp)
        for m in t.getmembers():        # never write outside of the folder, and no links
            if (m.isfile() or m.isdir()) and os.path.realpath(os.path.join(tmp, m.name)).startswith(root + os.sep):
                t.extract(m, tmp)
        shutil.copytree(os.path.join(tmp, os.listdir(tmp)[0]), dest, dirs_exist_ok=True)
    with open(os.path.join(dest, ".suprfox-commit"), "w", encoding="ascii") as f:
        f.write(commit)


def commit_of(folder):
    if os.path.isdir(os.path.join(folder, ".git")) and shutil.which("git"):
        return out([shutil.which("git"), "-C", folder, "rev-parse", "HEAD"]) or ""
    try:
        with open(os.path.join(folder, ".suprfox-commit"), encoding="ascii") as f:
            return f.read().strip()
    except OSError:
        return ""


def there():
    """True if the ComfyUI folder of the settings has a ComfyUI in it."""
    return os.path.isfile(os.path.join(gtconfig.get("comfy_dir"), "main.py"))


def older(version, than):
    return tuple(map(int, re.findall(r"\d+", version)[:3])) < tuple(map(int, than.split("."))) if version else False


def version_of(folder):
    try:
        with open(os.path.join(folder, "comfyui_version.py"), encoding="utf-8") as f:
            return re.search(r'__version__\s*=\s*"([^"]+)"', f.read()).group(1)
    except (OSError, AttributeError):
        return ""


# ---------------------------------------------------------------- Python environment

def embedded(python):
    return "python_embeded" in python.replace("\\", "/").split("/")


def find_python(comfy_dir):
    """The Python that belongs to an existing ComfyUI: portable Windows build or a virtual environment inside or next to it."""
    tail = os.path.join("Scripts", "python.exe") if WINDOWS else os.path.join("bin", "python")
    root = os.path.dirname(os.path.abspath(comfy_dir))
    places = [os.path.join(root, "python_embeded", "python.exe")] + [os.path.join(d, v, tail) for d in (comfy_dir, root) for v in (".venv", "venv")]
    return next((p for p in places if os.path.isfile(p)), None)


def base_python(need=", ensurepip"):
    """A Python 3.13 or 3.12 on this machine, for creating the environment without uv. Debian and Ubuntu leave out ensurepip, with that one it does not work."""
    for v in SW["python"]:
        for cmd in ([["py", "-" + v]] if WINDOWS else []) + [["python" + v]]:
            path = out(cmd + ["-c", "import sys%s; print(sys.executable)" % need]) if shutil.which(cmd[0]) else None
            if path:
                return path
    return None


def no_python():
    """Why the environment cannot be created, and what helps."""
    uv = ("uv, which also brings Python: https://docs.astral.sh/uv/getting-started/installation/ "
          "(Windows: winget install astral-sh.uv, macOS: brew install uv, Linux: curl -LsSf https://astral.sh/uv/install.sh | sh)")
    bare = base_python("")
    if bare:
        return "%s is there, but it cannot create environments" % bare, "sudo apt install %s-venv, or %s" % (os.path.basename(bare), uv)
    return "ComfyUI needs Python %s, this computer has neither one of them nor uv" % " or ".join(SW["python"]), "the simplest way is " + uv


def make_env(home):
    """Creates <home>/venv and returns its Python."""
    env = os.path.join(home, "venv")
    python = os.path.join(env, "Scripts", "python.exe") if WINDOWS else os.path.join(env, "bin", "python")
    if os.path.isfile(python) and out([python, "-c", "print(1)"]):
        return python
    uv = shutil.which("uv")
    base = None if uv else base_python()
    if not uv and not base:
        raise Problem("%s. What helps: %s. Then repeat the command." % no_python())
    if os.path.isfile(os.path.join(env, "pyvenv.cfg")):
        say("  The environment does not start anymore, probably its Python was removed. Creating it again.")
        shutil.rmtree(env)
    if uv:
        run([uv, "venv", "--python", SW["python"][0], env])
    else:
        run([base, "-m", "venv", env])
        pip(["-q", "--upgrade", "pip"], python)
    return python


def cache():
    """Folder for packages on their way into the environment. They are several GB, so they stay on the drive of the installation instead of filling
    the system drive. After an interruption they are still there, once a command has finished clean() removes them."""
    return os.path.join(gtconfig.get("home"), "cache")


def clean():
    if USED:
        shutil.rmtree(cache(), ignore_errors=True)


USED = []


def pip(args, python=None):
    """pip install in ComfyUI's environment. uv is much faster and its environments have no pip, the portable Windows build only knows pip."""
    python = python or gtconfig.get("python")
    uv = shutil.which("uv")
    tmp = os.path.join(cache(), "tmp")
    os.makedirs(tmp, exist_ok=True)
    USED.append(tmp)
    env = dict(os.environ, TMPDIR=tmp, TEMP=tmp, TMP=tmp)
    env.setdefault("PIP_CACHE_DIR", os.path.join(cache(), "pip"))
    env.setdefault("UV_CACHE_DIR", os.path.join(cache(), "uv"))
    if uv and not embedded(python):
        run([uv, "pip", "install", "--python", python] + args, env=env)
    else:
        if not importable(python, "pip"):              # the environment was created by uv, and that is not there any more
            run([python, "-m", "ensurepip"], env=env)
        run([python, "-s", "-m", "pip", "install"] + args, env=env)


def versions(python, names=None):
    """Installed packages of an environment: {name: version}."""
    code = "import importlib.metadata as m, json; print(json.dumps({d.metadata['Name'].lower().replace('_', '-'): d.version for d in m.distributions() if d.metadata['Name']}))"
    text = out([python, "-s", "-c", code], timeout=120)
    try:
        have = json.loads(text.splitlines()[-1]) if text else {}
    except ValueError:
        have = {}
    return {n: have[n.replace("_", "-")] for n in names if n.replace("_", "-") in have} if names else have


def importable(python, module):
    return out([python, "-s", "-c", "import importlib.util as u; print(u.find_spec('%s') is not None)" % module]) == "True"


def missing_packages(packages, python):
    """Those of the packages that an environment does not have in any version."""
    have = versions(python)
    want = [p for p in packages if have.get(re.split(r"[=<>~\[]", p)[0].lower().replace("_", "-")) is None]
    if any(p.startswith("opencv-") for p in want) and importable(python, "cv2"):
        want = [p for p in want if not p.startswith("opencv-")]     # any OpenCV build will do, two of them get in each other's way
    return want


def pip_install(packages, python=None):
    """Installs extra packages without touching what ComfyUI needs. Tested versions first, any version if those do not exist for this system."""
    python = python or gtconfig.get("python")
    want = missing_packages(packages, python)
    if not want:
        return
    fixed = versions(python, PROTECTED)
    with tempfile.TemporaryDirectory() as tmp:
        rules = os.path.join(tmp, "constraints.txt")
        with open(rules, "w", encoding="ascii") as f:
            f.write("".join("%s==%s\n" % kv for kv in fixed.items()))
        try:
            pip(want + ["-c", rules], python)
        except Problem:
            say("  The tested versions are not available for this system, trying the newest ones.")
            pip([re.split(r"[=<>~]", p)[0] for p in want] + ["-c", rules], python)


def torch_info(python):
    """What the PyTorch of an environment can use, or None if it cannot be loaded."""
    code = ("import json, sys, torch; m = getattr(torch.backends, 'mps', None); x = getattr(torch, 'xpu', None); print(json.dumps(dict(python=sys.version.split()[0], "
            "torch=torch.__version__, cuda=torch.cuda.is_available(), mps=bool(m and m.is_available()), xpu=bool(x and x.is_available()))))")
    text = out([python, "-s", "-c", code], timeout=180)
    return json.loads(text.splitlines()[-1]) if text else None


def torch_choice(hw):
    vendor = hw["gpu"]["vendor"]
    key = {"nvidia": "nvidia", "apple": "apple", "intel": "intel", "amd": "amd-windows" if WINDOWS else "amd-linux"}.get(vendor, "cpu" if WINDOWS or MAC else "cpu-linux")
    return key, SW["torch"][key]


def install_torch(python, hw, latest=False, again=False):
    t = torch_choice(hw)[1]
    have = versions(python, ("torch",)).get("torch")
    if have and not again:
        say("  PyTorch %s is already installed." % have)
        return
    packages = [p.split("==")[0] for p in t["packages"]] if latest else t["packages"]
    index = ["--index-url", t["index"]] if t.get("index") else []
    if again:
        index.append("--reinstall" if shutil.which("uv") and not embedded(python) else "--force-reinstall")
    try:
        pip(packages + index, python)
    except Problem:
        if latest or all("==" not in p for p in t["packages"]):
            raise
        say("  The tested PyTorch version is not available for this system, trying the newest one.")
        pip([p.split("==")[0] for p in packages] + index, python)


def install_requirements(python, comfy_dir):
    """ComfyUI's own packages. PyTorch stays as it is."""
    fixed = versions(python, ("torch", "torchvision", "torchaudio"))
    with tempfile.TemporaryDirectory() as tmp:
        rules = os.path.join(tmp, "constraints.txt")
        with open(rules, "w", encoding="ascii") as f:
            f.write("".join("%s==%s\n" % kv for kv in fixed.items()))
        pip(["-r", os.path.join(comfy_dir, "requirements.txt"), "-c", rules], python)


# ---------------------------------------------------------------- Nodes

def custom_nodes(*parts):
    return os.path.join(gtconfig.get("comfy_dir"), "custom_nodes", *parts)


def own_nodes_current():
    """True if the nodes in ComfyUI are the ones from this repository."""
    src, dest = os.path.join(REPO, "comfy_nodes"), custom_nodes(SW["own_nodes"]["folder"])
    for folder, _, names in os.walk(src):
        for n in names:
            if n.endswith((".py", ".md", "LICENSE")):
                p = os.path.join(folder, n)
                try:
                    with open(p, "rb") as a, open(os.path.join(dest, os.path.relpath(p, src)), "rb") as b:
                        if a.read() != b.read():
                            return False
                except OSError:
                    return False
    return True


def install_own_nodes(python=None):
    dest = custom_nodes(SW["own_nodes"]["folder"])
    if not own_nodes_current():
        shutil.copytree(os.path.join(REPO, "comfy_nodes"), dest, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
        say("  SUPRfox nodes copied to " + dest)
    pip_install(SW["own_nodes"]["pip"], python)


def node_packs():
    """State of the third-party node packs: {name: "missing" | "ok" | "other version"}."""
    r = {}
    for name, p in SW["node_packs"].items():
        folder = custom_nodes(name)
        r[name] = "missing" if not os.path.isfile(os.path.join(folder, "__init__.py")) else "ok" if commit_of(folder) == p["commit"] else "other version"
    return r


def install_node_pack(name, update=False):
    if name not in SW["node_packs"]:
        raise Problem("There is no node pack \"%s\". Known: %s" % (name, ", ".join(SW["node_packs"])))
    p, state = SW["node_packs"][name], node_packs()[name]
    if state == "missing" or (update and state != "ok"):
        say("Node pack %s (%s, %s)" % (name, p["repo"], p["license"]))
        fetch(p["repo"], p["commit"], custom_nodes(name))
    elif state != "ok":
        say("Node pack %s is there in another version, it stays as it is. \"manage.py nodes update %s\" brings the tested one." % (name, name))
    pip_install(p["pip"])


# ---------------------------------------------------------------- Build steps after a download

def ernie_files(*names):
    return [os.path.join(gtconfig.get("models_dir"), "text_encoders", *n.split("/")) for n in names]


def ernie_done():
    return all(os.path.isfile(f) for f in ernie_files("ministral-3-3b-abliterated.safetensors", "ernie-image-prompt-enhancer-abliterated.safetensors"))


def ernie_build():
    run([gtconfig.get("python"), "-s", os.path.join(REPO, "tools", "ernie_abliterated.py"), gtconfig.get("models_dir")])
    for f in ernie_files("build/ernie_abliterated_te.safetensors", "build/ernie_abliterated_pe.safetensors"):
        if os.path.isfile(f):
            os.remove(f)


POST = {"ernie_abliterated": {"done": ernie_done, "run": ernie_build}}
