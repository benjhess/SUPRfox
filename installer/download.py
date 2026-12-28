"""Download manager for large model files. Standard library only.

Every file is fetched in several parts at once. If a connection breaks, only that part continues where it stopped. The progress is kept in
<file>.part.json, so a new start resumes. At the end size and SHA-256 are checked, only then the file gets its final name.
"""
import hashlib, json, os, sys, threading, time, urllib.error, urllib.parse, urllib.request
from .common import size_text

HF = "https://huggingface.co/"
AGENT = {"User-Agent": "suprfox-installer"}


def token():
    """The Hugging Face access token, from the environment or from where "hf auth login" stores it."""
    for name in ("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN"):
        if os.environ.get(name):
            return os.environ[name].strip()
    home = os.environ.get("HF_HOME") or os.path.join(os.path.expanduser("~"), ".cache", "huggingface")
    try:
        with open(os.environ.get("HF_TOKEN_PATH") or os.path.join(home, "token"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kw):
        return None


def head(url, auth):
    """Follows redirects by hand while they stay on huggingface.co. Returns (address, needs the token). The token never leaves huggingface.co:
    the files themselves come from a signed address of the storage service, which needs no token."""
    opener = urllib.request.build_opener(NoRedirect)
    for _ in range(6):
        try:
            opener.open(urllib.request.Request(url, headers=dict(AGENT, **auth), method="HEAD"), timeout=60).close()
            return url, True
        except urllib.error.HTTPError as e:
            if e.code not in (301, 302, 303, 307, 308):
                raise
            url = urllib.parse.urljoin(url, e.headers["Location"])
            if not url.startswith(HF):
                return url, False
    raise IOError("too many redirects")


def access(url):
    """None if the file can be downloaded, otherwise "token" (none or an invalid one), "terms" (not accepted yet) or a short error text."""
    tok = token()
    try:
        head(url, {"Authorization": "Bearer " + tok} if tok else {})
    except urllib.error.HTTPError as e:
        return {401: "token", 403: "terms"}.get(e.code, "HTTP %d" % e.code)
    except OSError as e:
        return str(getattr(e, "reason", e))
    return None


class Downloader:
    def __init__(self, jobs, connections=4, parallel=2, log=print):
        """jobs: dicts with url, dest, size, sha256 (may be missing) and optionally alt (second address)."""
        self.jobs, self.connections, self.parallel, self.log = jobs, connections, parallel, log
        self.lock, self.signed, self.failed = threading.Lock(), {}, []
        self.total = sum(j["size"] for j in jobs)
        self.done, self.now, self.start = 0, {}, time.time()
        self.stop = threading.Event()

    def source(self, url, fresh):
        """Address and headers for a range request. Signed addresses are reused for ten minutes."""
        tok = token() if url.startswith(HF) else ""
        if not url.startswith(HF):
            return url, {}
        with self.lock:
            hit = self.signed.get(url)
        if hit and not fresh and time.time() - hit[2] < 600:
            return hit[0], hit[1]
        auth = {"Authorization": "Bearer " + tok} if tok else {}
        real, own = head(url, auth)
        with self.lock:
            self.signed[url] = (real, auth if own else {}, time.time())
        return real, auth if own else {}

    def part(self, url, path, seg, broken):
        """seg = [start, end, position]: fetches the bytes from position to end and writes them where they belong."""
        fails = 0
        while seg[2] <= seg[1] and not broken.is_set() and not self.stop.is_set():
            try:
                src, extra = self.source(url, fails > 0)
                req = urllib.request.Request(src, headers=dict(AGENT, Range="bytes=%d-%d" % (seg[2], seg[1]), **extra))
                with urllib.request.urlopen(req, timeout=60) as r, open(path, "r+b") as f:
                    if r.status != 206 and not (r.status == 200 and seg[2] == 0):
                        raise IOError("the server does not support resuming (HTTP %s)" % r.status)
                    f.seek(seg[2])
                    while seg[2] <= seg[1] and not self.stop.is_set():
                        chunk = r.read(min(1 << 20, seg[1] - seg[2] + 1))
                        if not chunk:
                            break
                        f.write(chunk)
                        seg[2] += len(chunk)
                        fails = 0
            except urllib.error.HTTPError as e:
                if e.code in (401, 403, 404, 410) and fails > 2:
                    self.note(broken, path, "HTTP %d" % e.code)
                    return
                fails += 1
                time.sleep(min(30, 1 + fails))
            except OSError as e:
                fails += 1
                if fails > 60:
                    self.note(broken, path, str(getattr(e, "reason", e)))
                    return
                time.sleep(min(30, 1 + fails))

    def note(self, broken, path, text):
        if not broken.is_set():
            broken.set()
            self.log("  %s: %s" % (os.path.basename(path)[:-5], text))

    def one(self, job):
        dest, size = job["dest"], job["size"]
        part, state, name = dest + ".part", dest + ".part.json", os.path.basename(dest)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        url, segs = job["url"], None
        if job.get("alt"):
            # the pinned revision may have been removed by the author: then take the current file, the checksum still decides
            try:
                self.source(url, True)
            except urllib.error.HTTPError as e:
                if e.code != 404:
                    raise
                url = job["alt"]
        try:
            with open(state, encoding="utf-8") as f:
                s = json.load(f)
            if s["size"] == size and s["url"] == url and os.path.getsize(part) == size:
                segs = s["segs"]
        except (OSError, ValueError, KeyError):
            pass
        if segs is None:
            n = max(1, min(self.connections, size // (32 << 20)))
            step = -(-size // n)
            segs = [[i * step, min(size, (i + 1) * step) - 1, i * step] for i in range(n)] if size else []
            with open(part, "wb") as f:
                f.truncate(size)

        def save():
            with open(state + ".tmp", "w", encoding="utf-8") as f:
                json.dump({"size": size, "url": url, "segs": segs}, f)
            os.replace(state + ".tmp", state)
        save()
        broken = threading.Event()
        threads = [threading.Thread(target=self.part, args=(url, part, s, broken), daemon=True) for s in segs]
        for t in threads:
            t.start()
        while any(t.is_alive() for t in threads):
            time.sleep(0.5 if size < 1e8 else 2)
            with self.lock:
                self.now[name] = size - sum(max(0, s[1] - s[2] + 1) for s in segs)
            save()
        if any(s[2] <= s[1] for s in segs):
            return "incomplete, the next start continues"
        if job.get("sha256"):
            h = hashlib.sha256()
            with open(part, "rb") as f:
                for chunk in iter(lambda: f.read(8 << 20), b""):
                    h.update(chunk)
            if h.hexdigest() != job["sha256"]:
                os.replace(part, dest + ".damaged")
                os.remove(state)
                return "the checksum does not match, the file was kept as %s.damaged" % name
        os.replace(part, dest)
        os.remove(state)
        with self.lock:
            self.done += size
            self.now.pop(name, None)
        self.log("  done: %s (%s)" % (name, size_text(size)))
        return None

    def worker(self, queue):
        while not self.stop.is_set():
            with self.lock:
                if not queue:
                    return
                job = queue.pop(0)
            name = os.path.basename(job["dest"])
            try:
                err = self.one(job)
            except urllib.error.HTTPError as e:
                err = "HTTP %d from %s" % (e.code, urllib.parse.urlsplit(job["url"]).hostname)
            except OSError as e:
                err = str(getattr(e, "reason", e))
            if err:
                with self.lock:
                    self.failed.append((name, err))
                    self.now.pop(name, None)
                self.log("  FAILED: %s: %s" % (name, err))

    def progress(self):
        with self.lock:
            return self.done + sum(self.now.values())

    def run(self):
        """Downloads everything. Returns the list of failures as (name, reason). Ctrl+C stops cleanly, a new start continues."""
        queue = list(self.jobs)
        workers = [threading.Thread(target=self.worker, args=(queue,), daemon=True) for _ in range(self.parallel)]
        for w in workers:
            w.start()
        tty, shown, last, begin = sys.stdout.isatty(), -100.0, 0, self.progress()
        try:
            while any(w.is_alive() for w in workers):
                time.sleep(1)
                have, t = self.progress(), time.time()
                pct = 100 * have / self.total if self.total else 100
                rate = (have - begin) / max(1, t - self.start)
                left = (self.total - have) / rate / 60 if rate > 1e5 else 0
                line = "  %5.1f %%  %s of %s  %.0f MB/s%s" % (pct, size_text(have), size_text(self.total), rate / 1e6, "  about %d min left" % (left + 1) if left else "")
                # a terminal gets a live line, a log or an agent only a line every five percent or two minutes
                if tty:
                    print("\r" + line + "   ", end="", flush=True)
                elif pct - shown >= 5 or t - last > 120:
                    self.log(line)
                    shown, last = pct, t
        except KeyboardInterrupt:
            self.stop.set()
            for w in workers:
                w.join(5)
            raise
        if tty:
            print()
        return self.failed
