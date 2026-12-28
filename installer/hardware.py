"""Finds out what this computer can do: GPU, memory, and from that the memory tier the models are chosen for."""
import ctypes, glob, json, os, platform, re, shutil

from .common import LINUX, MAC, WINDOWS, out, powershell

TIERS = (8, 12, 16, 24, 32)
# Apple chips share one memory between system, ComfyUI and models: (from GB, tier). Never above 16: the small number formats compute as fast
# as the large ones there (measured on an M1 Max), and everything has to fit at once.
UNIFIED = ((32, 16), (24, 12), (0, 8))


def ram_gb():
    try:
        if MAC:
            return int(out(["sysctl", "-n", "hw.memsize"])) / 2**30
        if LINUX:
            with open("/proc/meminfo", encoding="ascii") as f:
                return int(f.readline().split()[1]) / 2**20

        class Status(ctypes.Structure):
            _fields_ = [("size", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in "total free page_total page_free v_total v_free ext".split()]
        s = Status()
        s.size = ctypes.sizeof(s)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s))
        return s.total / 2**30
    except (TypeError, ValueError, OSError):
        return 0


def drives():
    """Places with room for models: [(folder, free bytes)], the largest first. Without network drives and system volumes."""
    if WINDOWS:
        kernel = ctypes.windll.kernel32
        roots = [c + ":\\" for i, c in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ") if kernel.GetLogicalDrives() >> i & 1 and kernel.GetDriveTypeW(c + ":\\") == 3]       # 3 = fixed drive
    elif MAC:
        mounted = re.findall(r"^/dev/\S+ on (/Volumes/.+) \(", out(["mount"]) or "", re.M)         # shares of a NAS start with // instead
        roots = [os.path.expanduser("~")] + [d for d in mounted if os.access(d, os.W_OK)]
    else:
        roots = [os.path.expanduser("~")]
        try:
            with open("/proc/mounts", encoding="utf-8", errors="replace") as f:
                rows = [line.split() for line in f]
            roots += [r[1].replace("\\040", " ") for r in rows if r[0].startswith("/dev/") and r[2] not in ("squashfs", "iso9660", "vfat") and os.access(r[1].replace("\\040", " "), os.W_OK)]
        except OSError:
            pass
    found, seen = [], set()
    for root in roots:
        try:
            device, free = os.stat(root).st_dev, shutil.disk_usage(root).free
        except OSError:
            continue
        if os.path.isdir(root) and device not in seen:
            seen.add(device)
            found.append((root, free))
    return sorted(found, key=lambda d: -d[1])


def nvidia():
    exe = shutil.which("nvidia-smi") or next((p for p in (r"C:\Windows\System32\nvidia-smi.exe", "/usr/lib/wsl/lib/nvidia-smi") if os.path.isfile(p)), None)
    if not exe:
        return []
    for fields in ("name,memory.total,driver_version,compute_cap", "name,memory.total,driver_version"):
        text = out([exe, "--query-gpu=" + fields, "--format=csv,noheader,nounits"])
        if text:
            break
    cards = []
    for line in (text or "").splitlines():
        p = [x.strip() for x in line.split(",")]
        if len(p) >= 3 and p[1].isdigit():
            cards.append({"vendor": "nvidia", "name": p[0], "vram_gb": round(int(p[1]) / 1024, 1), "driver": p[2], "capability": p[3] if len(p) > 3 else ""})
    return cards


def other_linux():
    cards = []
    for dev in glob.glob("/sys/class/drm/card*/device"):
        def read(name):
            try:
                with open(os.path.join(dev, name), encoding="ascii") as f:
                    return f.read().strip()
            except OSError:
                return ""
        vendor = {"0x1002": "amd", "0x8086": "intel"}.get(read("vendor"))
        if vendor:
            vram = read("mem_info_vram_total")
            text = out(["lspci", "-s", os.path.basename(os.path.realpath(dev))]) or ""
            cards.append({"vendor": vendor, "name": text.split(": ", 1)[-1] or vendor.upper() + " graphics", "vram_gb": round(int(vram) / 2**30, 1) if vram.isdigit() else 0, "driver": ""})
    return cards


def other_windows():
    text = powershell(r"Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}\0*' -ErrorAction SilentlyContinue | "
                      r"ForEach-Object { [pscustomobject]@{ name = $_.DriverDesc; mem = $_.'HardwareInformation.qwMemorySize'; driver = $_.DriverVersion } } | ConvertTo-Json -Compress")
    try:
        rows = json.loads(text or "[]")
    except ValueError:
        rows = []
    cards = []
    for r in rows if isinstance(rows, list) else [rows]:
        name = r.get("name") or ""
        vendor = "amd" if "radeon" in name.lower() or "amd" in name.lower() else "intel" if "intel" in name.lower() else None
        if vendor:
            mem = r.get("mem")
            cards.append({"vendor": vendor, "name": name, "vram_gb": round(mem / 2**30, 1) if isinstance(mem, int) else 0, "driver": r.get("driver") or ""})
    return cards


def tier_of(gpu, ram):
    """Largest tier the memory covers. Cards report slightly less than their label (24 GB = 23.99), hence the tolerance."""
    if gpu["vendor"] == "apple":
        return next(t for gb, t in UNIFIED if ram >= gb - 1)
    if gpu["vendor"] == "none":
        return 8
    return next((t for t in reversed(TIERS) if gpu["vram_gb"] >= t - 0.7), 8)


def detect():
    ram = round(ram_gb(), 1)
    arch = {"amd64": "x86_64", "x86_64": "x86_64", "arm64": "arm64", "aarch64": "arm64"}.get(platform.machine().lower(), platform.machine().lower())
    if MAC and out(["sysctl", "-n", "hw.optional.arm64"]) == "1":
        arch = "arm64"          # a Python made for Intel Macs reports the wrong processor
    if MAC:
        cards = [{"vendor": "apple", "name": out(["sysctl", "-n", "machdep.cpu.brand_string"]) or "Apple", "vram_gb": ram, "driver": ""}] if arch == "arm64" else []
    else:
        cards = nvidia() or (other_windows() if WINDOWS else other_linux())
    # the card with the most memory counts, integrated graphics lose against any real card
    gpu = max(cards, key=lambda c: c["vram_gb"]) if cards else {"vendor": "none", "name": "no supported GPU found", "vram_gb": 0, "driver": ""}
    hw = {"os": "windows" if WINDOWS else "macos" if MAC else "linux", "arch": arch, "ram_gb": ram, "gpu": gpu, "cards": len(cards), "wsl": LINUX and "microsoft" in platform.release().lower()}
    hw["tier"] = tier_of(gpu, ram)
    hw["notes"] = notes(hw)
    return hw


def notes(hw):
    """What the user should know before installing on this machine."""
    g, r = hw["gpu"], []
    if hw.get("os") == "macos" and g["vendor"] == "none":
        r.append("Macs with an Intel processor are not supported, there is no current PyTorch for them. The command line and the skill can use a SUPRfox on another computer.")
    elif g["vendor"] == "none":
        r.append("Without a supported GPU everything runs on the CPU. That is only good for testing: a single image takes many minutes.")
    if g["vendor"] == "nvidia":
        major = g["driver"].split(".")[0]
        if major.isdigit() and int(major) < 580:
            r.append("The NVIDIA driver %s is too old for PyTorch with CUDA 13, please update it to 580 or newer." % g["driver"])
        cap = g.get("capability") or ""
        if cap and float(cap) < 7.5:
            r.append("This card is older than the RTX 20 series. The int8 and fp4 kernels do not run on it, expect it to be slow or to fail.")
    if g["vendor"] == "apple":
        r.append("Macs make pictures, music and stems, but slowly: 1 to 3 minutes for a picture on an M1 Max. Generating video takes far too long, speech (Drama 3) needs an NVIDIA card.")
    if g["vendor"] in ("amd", "intel"):
        r.append("%s cards work with ComfyUI, but SUPRfox has not been tested on them. Speech (Drama 3) needs an NVIDIA card." % g["vendor"].upper().replace("INTEL", "Intel"))
        if not g["vram_gb"]:
            r.append("The size of the video memory could not be read, please set it with --tier.")
    if g["vendor"] not in ("none", "apple") and 0 < g["vram_gb"] < 7.3:
        r.append("Less than 8 GB of video memory: only the smallest image models are realistic.")
    if hw["ram_gb"] and hw["ram_gb"] < 15:
        r.append("Less than 16 GB of RAM: models are reloaded from disk all the time, stay with the starter pack.")
    elif hw["ram_gb"] and hw["ram_gb"] < 29:
        r.append("%d GB of RAM are enough for images and music. Video and speech want 32 GB, with less the disk has to stand in and everything waits for it." % round(hw["ram_gb"]))
    if hw.get("wsl"):
        r.append("This is Linux inside Windows (WSL). Windows ends it shortly after its last window is closed, and SUPRfox with it, so keep one open. It gets only half of the computer's RAM, "
                 "and the free space is that of a virtual disk: look at the Windows drive too. Installed directly on Windows, SUPRfox has none of these limits.")
    return r


def text(hw):
    g = hw["gpu"]
    mem = "" if g["vendor"] in ("apple", "none") else ", %g GB VRAM" % g["vram_gb"] if g["vram_gb"] else ", VRAM unknown"
    return "%s%s%s, %g GB RAM, %s %s" % (g["name"], mem, ", driver " + g["driver"] if g["driver"] else "", hw["ram_gb"], hw["os"], hw["arch"])
