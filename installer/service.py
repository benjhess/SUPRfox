"""Starts, stops and watches ComfyUI and the web server, and registers the autostart."""
import glob, json, os, re, shutil, signal, subprocess, sys, time, urllib.error, urllib.parse, urllib.request

from . import comfy, hardware
from .common import LINUX, MAC, NEEDS_USER, Problem, REPO, WINDOWS, gtconfig, out, powershell, run, say

NAMES = ("comfyui", "studio")
TITLE = {"comfyui": "ComfyUI", "studio": "SUPRfox web server"}
SCRIPT = {"comfyui": "main.py", "studio": "server.py"}      # must be part of a command line before manage.py stops the process
TASK = "SUPRfox"
AGENT_ID = "org.suprfox.autostart"


def url_of(name):
    return gtconfig.get({"comfyui": "comfy_url", "studio": "studio_url"}[name]).rstrip("/")


def port_of(name):
    return urllib.parse.urlsplit(url_of(name)).port or {"comfyui": 8188, "studio": 8189}[name]


def local(name):
    """False if the settings name another computer for this service. manage.py can then only look at it."""
    host = urllib.parse.urlsplit(url_of(name)).hostname
    return host in ("127.0.0.1", "localhost", "::1", None) or host == gtconfig.get({"comfyui": "comfy_listen", "studio": "studio_listen"}[name])


def answer(name, path=None, timeout=5):
    """JSON from a service, or None if it does not answer."""
    try:
        with urllib.request.urlopen(url_of(name) + (path or {"comfyui": "/system_stats", "studio": "/api/ping"}[name]), timeout=timeout) as r:
            return json.loads(r.read())
    except (OSError, ValueError):
        return None


def same_folder(a, b):
    try:
        return os.path.samefile(a, b)
    except OSError:
        return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def other_comfy():
    """The folder of the ComfyUI that answers on this machine if it is not the one from the settings, otherwise "". Somebody who already has a
    ComfyUI often has it running on the same port, with other models and nodes and with jobs of its own."""
    if not local("comfyui"):
        return ""
    program = ((answer("comfyui") or {}).get("system", {}).get("argv") or [""])[0]
    nodes = (answer("comfyui", "/internal/folder_paths") or {}).get("custom_nodes") or []
    folders = [os.path.dirname(p) for p in ([program] if os.path.isabs(program) else []) + nodes]
    return "" if not folders or any(same_folder(f, gtconfig.get("comfy_dir")) for f in folders) else folders[-1]


def check_comfy():
    """Ends the command instead of using the wrong ComfyUI. Without one in the settings any other may be used, it was started in another way then."""
    other = other_comfy() if comfy.there() else ""
    if other:
        raise Problem("Another ComfyUI is running at %s, the one in %s. SUPRfox is set up with the one in %s. The user has to choose:\n"
                      "  - stop the other one, then repeat the command\n"
                      "  - use the other one, it gets SUPRfox's nodes: manage.py install --comfy \"%s\" --packs none\n"
                      "  - keep both, SUPRfox's on a port of its own: manage.py config set comfy_url http://127.0.0.1:8288"
                      % (url_of("comfyui"), other, gtconfig.get("comfy_dir"), other), NEEDS_USER)


def pid_on(port):
    """Process that listens on a TCP port of this machine."""
    if WINDOWS:
        for line in (out(["netstat", "-ano", "-p", "TCP"]) or "").splitlines():
            p = line.split()
            # the state is translated on localized systems, but a listening socket always has the foreign port 0
            if len(p) >= 5 and p[1].endswith(":%d" % port) and p[2].endswith(":0") and p[-1].isdigit():
                return int(p[-1])
        return None
    if LINUX:
        return listener_in_proc(port)
    text = out(["lsof", "-nP", "-iTCP:%d" % port, "-sTCP:LISTEN", "-t"])
    return int(text.split()[0]) if text else None


def listener_in_proc(port):
    """pid_on for Linux, from /proc: small systems have neither lsof nor ss."""
    sockets = set()
    for table in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            with open(table, encoding="ascii") as f:
                rows = [line.split() for line in f.read().splitlines()[1:]]
        except OSError:
            continue
        sockets |= {"socket:[%s]" % r[9] for r in rows if r[3] == "0A" and int(r[1].rsplit(":", 1)[1], 16) == port}       # 0A = listening
    for fd in glob.glob("/proc/[0-9]*/fd/*") if sockets else []:
        try:
            if os.readlink(fd) in sockets:
                return int(fd.split("/")[2])
        except OSError:
            continue        # a process of another user, or one that just ended
    return None


def command_of(pid):
    if WINDOWS:
        return powershell("(Get-CimInstance Win32_Process -Filter 'ProcessId=%d').CommandLine" % pid) or ""
    if LINUX:
        try:
            with open("/proc/%d/cmdline" % pid, "rb") as f:
                return f.read().replace(b"\0", b" ").decode("utf-8", "replace").strip()
        except OSError:
            return ""
    return out(["ps", "-ww", "-o", "command=", "-p", str(pid)]) or ""


def alive(pid):
    if WINDOWS:
        return str(pid) in (out(["tasklist", "/FI", "PID eq %d" % pid, "/NH"]) or "")
    try:
        os.waitpid(pid, os.WNOHANG)     # a child of this very process has to be collected, otherwise it stays in the process table
    except ChildProcessError:
        pass
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def log_file(name):
    return os.path.join(gtconfig.get("logs_dir"), name + ".log")


def tail(path, n):
    try:
        with open(path, "rb") as f:
            f.seek(max(0, os.path.getsize(path) - 400 * n))
            return f.read().decode("utf-8", "replace").replace("\r\n", "\n").replace("\r", "\n").splitlines()[-n:]
    except OSError:
        return []


def comfy_command():
    main = os.path.join(gtconfig.get("comfy_dir"), "main.py")
    if not os.path.isfile(main):
        raise Problem("There is no ComfyUI in %s. Install it with \"manage.py install\", or point to an existing one with \"manage.py install --comfy PATH\"." % gtconfig.get("comfy_dir"))
    cmd = [gtconfig.get("python"), "-s", main, "--disable-auto-launch", "--listen", gtconfig.get("comfy_listen"), "--port", str(port_of("comfyui"))]
    extra = gtconfig.get("comfy_args")
    for key, flag in (("models_dir", "--models-directory"), ("comfy_output_dir", "--output-directory"), ("comfy_input_dir", "--input-directory")):
        if gtconfig.source(key) != "default" and flag not in extra:
            cmd += [flag, gtconfig.get(key)]
    if "--cpu" not in extra and cpu_only():
        cmd.append("--cpu")
    elif MAC and not extra and hardware.detect()["ram_gb"] >= 30:
        # Text models (YuE2, --rewrite) then run on the GPU too, ComfyUI leaves them on the CPU of a Mac otherwise. Smaller Macs need the memory.
        cmd.append("--gpu-only")
    return cmd + extra


def cpu_only():
    """True without a card that PyTorch can use. ComfyUI does not notice that by itself, it ends with an error."""
    if hardware.detect()["gpu"]["vendor"] != "none":
        return False
    t = comfy.torch_info(gtconfig.get("python"))
    return bool(t) and not (t["cuda"] or t["mps"] or t["xpu"])


def command(name):
    return comfy_command() if name == "comfyui" else [gtconfig.get("python"), "-s", os.path.join(REPO, "server", "server.py")]


def environment():
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    if MAC:
        env.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")      # a few operations do not exist on Apple GPUs, those run on the CPU
    return env


def spawn(cmd, log, cwd):
    """Starts a process that outlives this one, with its output in a log file. Returns the process object or None."""
    if os.path.isfile(log):
        os.replace(log, log + ".1")
    if WINDOWS and os.environ.get("SSH_CONNECTION"):
        # everything started in an SSH session dies with it, a process created through WMI does not
        env = " && ".join('set "%s=%s"' % (k, v) for k, v in environment().items() if k.startswith("PYTHON") or k in {e for e, _, _ in gtconfig.KEYS.values()} or k == "SUPRFOX_CONFIG")
        line = 'cmd /c "cd /d "%s" && %s && %s > "%s" 2>&1"' % (cwd, env, subprocess.list2cmdline(cmd), log)
        r = powershell("(Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{CommandLine='%s'}).ReturnValue" % line.replace("'", "''"))
        if r != "0":
            raise Problem("Windows refused to start the process (code %s)." % r)
        return None
    with open(log, "ab") as f:
        kw = dict(cwd=cwd, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, env=environment())
        if not WINDOWS:
            return subprocess.Popen(cmd, start_new_session=True, **kw)
        for flags in (0x08000000 | 0x00000200 | 0x01000000, 0x08000000 | 0x00000200):       # no window, own group, outside of the job if allowed
            try:
                return subprocess.Popen(cmd, creationflags=flags, **kw)
            except PermissionError:
                continue
    raise Problem("Windows refused to start the process.")


def start(name, wait=240):
    if answer(name):
        if name == "comfyui":
            check_comfy()
        say("%s is already running: %s" % (TITLE[name], url_of(name)))
        return
    if not local(name):
        raise Problem("%s is configured at %s, another machine. Start it there." % (TITLE[name], url_of(name)))
    pid = pid_on(port_of(name))
    if pid:
        raise Problem("Port %d is in use by process %d (%s). Stop it or choose another port (manage.py config set %s)." % (
            port_of(name), pid, command_of(pid)[:160], "comfy_url http://127.0.0.1:PORT" if name == "comfyui" else "studio_port PORT"))
    os.makedirs(gtconfig.get("logs_dir"), exist_ok=True)
    os.makedirs(gtconfig.get("data_dir"), exist_ok=True)
    cmd, log = command(name), log_file(name)
    say("Starting %s, log: %s" % (TITLE[name], log))
    proc = spawn(cmd, log, os.path.dirname(cmd[2]))
    begin = time.time()
    while time.time() - begin < wait:
        time.sleep(1)
        if answer(name, timeout=3):
            say("%s is running: %s (%d s)" % (TITLE[name], url_of(name), time.time() - begin))
            return
        if proc and proc.poll() is not None:
            raise Problem("%s ended right after the start (exit code %s). The last lines of the log:\n  %s" % (TITLE[name], proc.returncode, "\n  ".join(tail(log, 25))))
    raise Problem("%s does not answer after %d seconds. The last lines of the log:\n  %s" % (TITLE[name], wait, "\n  ".join(tail(log, 25))))


def stop(name):
    if not local(name):
        raise Problem("%s runs on another machine (%s). Stop it there." % (TITLE[name], url_of(name)))
    if name == "comfyui":
        check_comfy()
        if other_comfy():
            raise Problem("The ComfyUI at %s (%s) was not started by SUPRfox, so it was not stopped." % (url_of(name), other_comfy()))
    pid = pid_on(port_of(name))
    if not pid:
        if answer(name):
            raise Problem("%s answers at %s, but its process belongs to another user or a container. Stop it there." % (TITLE[name], url_of(name)))
        say("%s is not running." % TITLE[name])
        return
    cmd = command_of(pid)
    if SCRIPT[name] not in cmd:
        raise Problem("Port %d belongs to another program (process %d: %s). It was not stopped." % (port_of(name), pid, cmd[:160]))
    if WINDOWS:
        out(["taskkill", "/PID", str(pid), "/T", "/F"])
    else:
        os.kill(pid, signal.SIGTERM)
    for i in range(40):
        time.sleep(0.5)
        if not alive(pid):
            break
        if i == 20 and not WINDOWS:
            os.kill(pid, signal.SIGKILL)
    else:
        raise Problem("%s (process %d) does not stop." % (TITLE[name], pid))
    say("%s stopped." % TITLE[name])


def queue_length():
    q = answer("comfyui", "/queue")
    return len(q.get("queue_running", [])) + len(q.get("queue_pending", [])) if q else 0


def status():
    r = {}
    for name in NAMES:
        a = answer(name)
        e = {"running": bool(a), "url": url_of(name), "log": log_file(name)}
        if name == "comfyui" and a:
            dev = (a.get("devices") or [{}])[0]
            e.update(version=a["system"].get("comfyui_version"), torch=a["system"].get("pytorch_version"), device=dev.get("name", ""), queue=queue_length(),
                     vram_total=dev.get("vram_total", 0), vram_free=dev.get("vram_free", 0))
            other = other_comfy()
            if other and comfy.there():
                e["other"] = other
        if name == "studio":
            e["listen"] = gtconfig.get("studio_listen") if local(name) else ""
        if not local(name):
            e.update(remote=True, log="")
        r[name] = e
    return r


# ---------------------------------------------------------------- Autostart

def quiet_python():
    """On Windows the variant without a console window."""
    p = sys.executable
    w = os.path.join(os.path.dirname(p), "pythonw.exe")
    return w if WINDOWS and os.path.isfile(w) else p


def unit_path():
    if MAC:
        return os.path.join(os.path.expanduser("~"), "Library", "LaunchAgents", AGENT_ID + ".plist")
    return os.path.join(os.path.expanduser("~"), ".config", "systemd", "user", "suprfox.service")


def manage_command():
    """The call of manage.py for the autostart. A second installation with its own settings file names that file."""
    own = os.environ.get("SUPRFOX_CONFIG")
    return [quiet_python(), os.path.join(REPO, "manage.py")] + (["--config", os.path.abspath(own)] if own else [])


def autostart(on):
    cmd = manage_command()
    if WINDOWS:
        if not on:
            powershell("Unregister-ScheduledTask -TaskName '%s' -Confirm:$false" % TASK)
            say("Autostart removed.")
            return
        r = powershell("$a = New-ScheduledTaskAction -Execute '%s' -Argument '%s' -WorkingDirectory '%s'; $t = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME; $t.Delay = 'PT20S'; "
                       "$p = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited; "
                       "$s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew; "
                       "(Register-ScheduledTask -TaskName '%s' -Action $a -Trigger $t -Principal $p -Settings $s -Description 'Starts ComfyUI and the SUPRfox web server.' -Force).State"
                       % tuple(x.replace("'", "''") for x in (cmd[0], subprocess.list2cmdline(cmd[1:] + ["start"]), REPO, TASK)))
        if not r:
            raise Problem("The task could not be registered. Try it in a terminal of the signed-in user.")
        say("Autostart is on: task \"%s\" runs 20 seconds after the sign-in." % TASK)
    elif MAC:
        import plistlib
        path = unit_path()
        if not on:
            out(["launchctl", "unload", path])
            if os.path.isfile(path):
                os.remove(path)
            say("Autostart removed.")
            return
        os.makedirs(os.path.dirname(path), exist_ok=True)
        os.makedirs(gtconfig.get("logs_dir"), exist_ok=True)
        with open(path, "wb") as f:
            plistlib.dump({"Label": AGENT_ID, "ProgramArguments": cmd + ["start"], "RunAtLoad": True, "AbandonProcessGroup": True, "WorkingDirectory": REPO,
                           "EnvironmentVariables": {"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"},
                           "StandardOutPath": log_file("autostart"), "StandardErrorPath": log_file("autostart")}, f)
        out(["launchctl", "unload", path])
        run(["launchctl", "load", path])
        say("Autostart is on: " + path)
    else:
        path = unit_path()
        if not shutil.which("systemctl"):
            raise Problem("Autostart needs systemd. On this system, run \"%s start\" at the sign-in in another way." % " ".join(cmd))
        if not on:
            out(["systemctl", "--user", "disable", "suprfox.service"])
            if os.path.isfile(path):
                os.remove(path)
            out(["systemctl", "--user", "daemon-reload"])
            say("Autostart removed.")
            return
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write("[Unit]\nDescription=ComfyUI and the SUPRfox web server\nAfter=network.target\n\n[Service]\nType=oneshot\nRemainAfterExit=yes\nTimeoutStartSec=600\n"
                    "ExecStart=%s start\nExecStop=%s stop\n\n[Install]\nWantedBy=default.target\n" % ((" ".join('"%s"' % c for c in cmd),) * 2))
        run(["systemctl", "--user", "daemon-reload"])
        run(["systemctl", "--user", "enable", "suprfox.service"])
        say("Autostart is on: %s. It starts with the sign-in, for a machine without a sign-in also run: loginctl enable-linger" % path)


def autostart_on():
    if WINDOWS:
        return bool(powershell("(Get-ScheduledTask -TaskName '%s' -ErrorAction SilentlyContinue).State" % TASK))
    return os.path.isfile(unit_path())
