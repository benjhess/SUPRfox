"""Settings shared by the command line scripts, the web server and manage.py. Standard library only.

Every setting is looked up in this order: environment variable, config file, default.
The config file is ~/.suprfox/config.json (or the path in SUPRFOX_CONFIG). It is written by "manage.py install" and "manage.py config set",
and a machine that only talks to a GPU machine elsewhere needs nothing but "comfy_url" and "studio_url" in it.
"""
import json, os, shutil, sys

WINDOWS, MAC = os.name == "nt", sys.platform == "darwin"
HOME = os.path.expanduser("~")

# key: (environment variable, default, meaning)
KEYS = {
    "home": ("SUPRFOX_HOME", os.path.join(HOME, "SUPRfox"), "folder that holds ComfyUI, the Python environment, data and logs"),
    "repo": ("SUPRFOX_REPO", "", "folder of the SUPRfox repository with manage.py (written by manage.py)"),
    "comfy_url": ("COMFY_HOST", "http://127.0.0.1:8188", "address of the ComfyUI API"),
    "studio_url": ("SUPRFOX_URL", None, "address of the SUPRfox web server (default: this machine, studio_port)"),
    "comfy_dir": ("COMFY_DIR", None, "ComfyUI folder, the one that contains main.py (default: <home>/ComfyUI)"),
    "models_dir": ("COMFY_MODELS_DIR", None, "ComfyUI's model folder (default: <comfy_dir>/models)"),
    "comfy_output_dir": ("COMFY_OUTPUT_DIR", None, "ComfyUI's output folder (default: <comfy_dir>/output)"),
    "comfy_input_dir": ("COMFY_INPUT_DIR", None, "ComfyUI's input folder (default: <comfy_dir>/input)"),
    "python": ("SUPRFOX_PYTHON", None, "Python that runs ComfyUI and the web server"),
    "comfy_args": ("COMFY_ARGS", [], "extra command line arguments for ComfyUI, a list"),
    "comfy_listen": ("COMFY_LISTEN", "127.0.0.1", "address ComfyUI listens on"),
    "studio_listen": ("STUDIO_LISTEN", "127.0.0.1", "address the web server listens on, 0.0.0.0 opens it to the local network (there is no login)"),
    "studio_port": ("STUDIO_PORT", 8189, "port of the web server"),
    "studio_hosts": ("STUDIO_HOSTS", [], "additional host names the web server accepts, a list"),
    "data_dir": ("SUPRFOX_DATA", None, "projects, history, uploads and results of the web server (default: <home>/data)"),
    "logs_dir": ("SUPRFOX_LOGS", None, "log files (default: <home>/logs)"),
    "ffmpeg_dir": ("FFMPEG_DIR", "", "folder with ffmpeg and ffprobe, if they are not on the PATH"),
    "tier": ("SUPRFOX_TIER", "", "memory tier the models were chosen for: 8, 12, 16, 24 or 32"),
    "lora_tab": ("STUDIO_LORA_TAB", False, "show the experimental LoRA training tab"),
}
_cache = None


def path():
    return os.environ.get("SUPRFOX_CONFIG") or os.path.join(HOME, ".suprfox", "config.json")


def load(fresh=False):
    """The config file as a dict, empty if there is none. A broken file is an error, not an empty configuration."""
    global _cache
    if _cache is None or fresh:
        try:
            with open(path(), encoding="utf-8-sig") as f:
                _cache = json.load(f)
        except FileNotFoundError:
            _cache = {}
        except ValueError as e:
            sys.exit("ERROR: %s is not valid JSON: %s" % (path(), e))
    return _cache


def convert(key, value):
    """Turns text (environment, command line) into the type of the setting."""
    default = KEYS[key][1]
    if isinstance(default, bool):
        return value if isinstance(value, bool) else str(value).strip().lower() in ("1", "true", "yes", "on")
    if isinstance(default, int):
        return int(value)
    if isinstance(default, list):
        if isinstance(value, list):
            return [str(v) for v in value]
        text = str(value).strip()
        return [str(v) for v in json.loads(text)] if text.startswith("[") else text.split()
    return os.path.expanduser(str(value)) if key in ("home", "repo", "python") or key.endswith("_dir") else str(value)


def get(key):
    env, default, _ = KEYS[key]
    if os.environ.get(env):
        return convert(key, os.environ[env])
    if load().get(key) not in (None, ""):
        return convert(key, load()[key])
    if default is not None:
        return default
    if key == "studio_url":
        host = get("studio_listen")
        return "http://%s:%d" % ("127.0.0.1" if host in ("0.0.0.0", "::", "::1", "localhost") else host, get("studio_port"))
    if key in ("comfy_dir", "data_dir", "logs_dir"):
        return os.path.join(get("home"), {"comfy_dir": "ComfyUI", "data_dir": "data", "logs_dir": "logs"}[key])
    if key in ("models_dir", "comfy_output_dir", "comfy_input_dir"):
        return os.path.join(get("comfy_dir"), {"models_dir": "models", "comfy_output_dir": "output", "comfy_input_dir": "input"}[key])
    if key == "python":
        return sys.executable
    return ""


def source(key):
    """Where the current value comes from: environment, config or default."""
    return "environment" if os.environ.get(KEYS[key][0]) else "config" if load().get(key) not in (None, "") else "default"


def save(changes):
    """Writes settings to the config file. A value of None removes the setting."""
    data = dict(load(True))
    for k, v in changes.items():
        if k not in KEYS:
            raise KeyError(k)
        if v is None:
            data.pop(k, None)
        else:
            data[k] = convert(k, v)
    os.makedirs(os.path.dirname(path()), exist_ok=True)
    tmp = path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path())
    load(True)


def find_tools():
    """Makes ffmpeg and ffprobe available on the PATH of this process. Services and desktop apps often start with a very short PATH."""
    own = get("ffmpeg_dir")
    if WINDOWS:
        dirs = [os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Links"), os.path.join(HOME, "scoop", "shims"), r"C:\ProgramData\chocolatey\bin", r"C:\ffmpeg\bin"]
    elif MAC:
        dirs = ["/opt/homebrew/bin", "/usr/local/bin"]
        # Homebrew's plain ffmpeg lacks some filters (rubberband, zscale), ffmpeg-full has them
        own = own or next((d for d in ("/opt/homebrew/opt/ffmpeg-full/bin", "/usr/local/opt/ffmpeg-full/bin") if os.path.isdir(d)), "")
    else:
        dirs = ["/usr/local/bin", "/usr/bin", "/snap/bin"]
    here = os.environ.get("PATH", "")
    if own and os.path.isdir(own):
        here = own + os.pathsep + here
    if not (shutil.which("ffmpeg", path=here) and shutil.which("ffprobe", path=here)):
        here = os.pathsep.join([here] + [d for d in dirs if os.path.isdir(d)])
    os.environ["PATH"] = here
    return shutil.which("ffmpeg"), shutil.which("ffprobe")


def ffmpeg_hint():
    """How to get ffmpeg on this system, for error messages."""
    return "winget install Gyan.FFmpeg" if WINDOWS else "brew install ffmpeg" if MAC else "sudo apt install ffmpeg, or your distribution's package manager"
