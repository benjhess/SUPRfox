"""Helpers shared by the installer modules. Standard library only, Python 3.9 or newer."""
import json, os, re, shutil, subprocess, sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(REPO, "skills", "suprfox")
SCRIPTS = os.path.join(SKILL, "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)
import gtconfig

WINDOWS, MAC = gtconfig.WINDOWS, gtconfig.MAC
LINUX = not WINDOWS and not MAC
NEEDS_USER = 3          # exit code: a person has to decide something first (license terms, an access token, a yes)


class Problem(Exception):
    """An expected error: the message goes to the user without a traceback."""

    def __init__(self, text, code=1):
        super().__init__(text)
        self.code = code


def say(text=""):
    print(text, flush=True)


def catalog(name):
    with open(os.path.join(REPO, "catalog", name + ".json"), encoding="utf-8") as f:
        return json.load(f)


def show(cmd):
    return " ".join('"%s"' % c if re.search(r"[\s\"]", c) else c for c in map(str, cmd))


def run(cmd, **kw):
    """Runs a command with its output visible. A failure ends the installer with the command in the message."""
    say("  $ " + show(cmd))
    try:
        r = subprocess.run([str(c) for c in cmd], **kw)
    except OSError as e:
        raise Problem("Could not start %s: %s" % (cmd[0], e))
    if r.returncode:
        raise Problem("This command failed with exit code %d: %s" % (r.returncode, show(cmd)))


def existing(path):
    """The path itself or the closest folder above it that exists, for questions about the drive."""
    while not os.path.isdir(path) and os.path.dirname(path) != path:
        path = os.path.dirname(path)
    return path


def out(cmd, timeout=30, **kw):
    """Output of a command as text, or None if it is missing or fails."""
    try:
        r = subprocess.run([str(c) for c in cmd], capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL, **kw)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.decode("utf-8", "replace").strip() if r.returncode == 0 else None


def powershell(script, timeout=60):
    exe = shutil.which("powershell") or shutil.which("pwsh")
    return out([exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script], timeout) if exe else None


def size_text(n):
    return "%.1f GB" % (n / 1e9) if n >= 1e9 else "%.0f MB" % (n / 1e6) if n >= 1e6 else "%.0f KB" % (n / 1e3)


def count(n, word):
    return "%d %s%s" % (n, word, "" if n == 1 else "s")


def confirm(question, yes=False, flag="--yes", no=""):
    """Asks on a terminal. Without one (an agent, a script) the matching flag has to be given. no: how to go on after a no."""
    if yes:
        return
    no = no and " " + no
    nobody = Problem("%s\nNothing was changed. Ask the user, then repeat the command with %s.%s" % (question, flag, no), NEEDS_USER)
    if not sys.stdin or not sys.stdin.isatty():
        raise nobody
    try:
        answer = input(question + " [y/N] ")
    except EOFError:                # Windows takes the empty device NUL for a terminal
        print()
        raise nobody from None
    if answer.strip().lower() not in ("y", "yes", "j", "ja"):
        raise Problem("Canceled, nothing was changed." + no, NEEDS_USER)
