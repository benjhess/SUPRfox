#!/usr/bin/env python3
"""Control the Studio (the video editor of SUPRfox) from the command line.

  studio.py list                                   list projects
  studio.py new "Name" [--format 16:9] [--fps 30]  create an empty project
  studio.py show ID                                tracks and clips of a project
  studio.py storyboard file.json [--generate] [--wait] [--export film.mp4]
                                                   create a project from a storyboard (format: references/studio.md)
  studio.py ops ID file.json|-                     run editing operations (list of ops, references/studio.md)
  studio.py generate ID [--clip CLIP] [--slot main|first|last] [--cast NAME] [--only cast,first,last,main] [--wait]
                                                   generate what is missing: cast, start and end images, then scenes and music
  studio.py wait ID                                wait until all jobs of the project are done
  studio.py export ID [--out film.mp4] [--scale 1] [--crf 17]
                                                   render the film (on the CPU, the GPU stays free) and download it
  studio.py upload file...                         upload files, prints the file tokens
  studio.py delete ID                              move the project into the 'deleted' folder
  studio.py history [WORDS] [--type image|video|music|speech|stems] [--model NAME] [--cmd CMD] [--by agent|studio] [--days N] [--limit 20] [--json]
                                                   search everything that was ever made (syntax: references/api.md)

Address: environment variable SUPRFOX_URL, "studio_url" from ~/.suprfox/config.json or http://127.0.0.1:8189.
Standard library only.
"""
import argparse, json, mimetypes, os, sys, time, urllib.error, urllib.parse, urllib.request, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:        # the portable Python of ComfyUI does not add the folder of the script by itself
    sys.path.insert(0, HERE)
import gtconfig

BASE = gtconfig.get("studio_url").rstrip("/")
BUSY = ("running", "waiting")
STILL = (".png", ".jpg", ".jpeg", ".webp")


def call(path, body=None, timeout=120):
    req = urllib.request.Request(BASE + path, None if body is None else json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=timeout).read())
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            msg = json.loads(raw).get("error") or raw
        except ValueError:
            msg = raw[:300]
        sys.exit("Error %s: %s" % (e.code, msg))
    except urllib.error.URLError as e:
        sys.exit("SUPRfox is not reachable at %s (%s). Start it with \"manage.py start\" on the GPU machine, or set its address with \"manage.py config set studio_url URL\"." % (BASE, e.reason))


def read_json(path):
    try:
        with (sys.stdin if path == "-" else open(path, encoding="utf-8-sig")) as fh:
            return json.load(fh)
    except OSError as e:
        sys.exit("Cannot read %s: %s" % (path, e.strerror))
    except ValueError as e:
        sys.exit("%s is not valid JSON: %s" % (path, e))


def upload(path):
    """Uploads a file and returns its file entry (token, url, type, dur, w, h)."""
    name, bound = os.path.basename(path), uuid.uuid4().hex
    kind = mimetypes.guess_type(name)[0] or "application/octet-stream"
    with open(path, "rb") as fh:
        data = fh.read()
    head = ('--%s\r\nContent-Disposition: form-data; name="file"; filename="%s"\r\nContent-Type: %s\r\n\r\n' % (bound, name.replace('"', ""), kind)).encode()
    req = urllib.request.Request(BASE + "/api/upload", head + data + ("\r\n--%s--\r\n" % bound).encode(), {"Content-Type": "multipart/form-data; boundary=" + bound})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=600).read())
    except urllib.error.HTTPError as e:
        sys.exit("Upload of %s failed: %s" % (name, e.read().decode("utf-8", "replace")[:300]))


def token(v):
    """Pass file tokens through, upload local files first."""
    if isinstance(v, str) and os.path.isfile(os.path.expanduser(v)):
        return upload(os.path.expanduser(v))["token"]
    return v


def localize(o):
    """Replaces all local paths in an op (file, first, last, refs, cover) with uploaded tokens."""
    if isinstance(o, dict):
        for k, v in list(o.items()):
            if k in ("file", "first", "last", "cover") and isinstance(v, str):
                o[k] = token(v)
            elif k == "refs" and isinstance(v, list):
                o[k] = [token(x) for x in v]
            elif isinstance(v, (dict, list)):
                localize(v)
    elif isinstance(o, list):
        for x in o:
            localize(x)
    return o


def clock(s):
    return "%d:%05.2f" % (s // 60, s % 60)


def job_states():
    return {j["id"]: j["status"] for j in call("/api/jobs")}


def phase(gen, jobs):
    """In the project a job is running from the moment it was sent, `jobs` knows whether it is still in the queue."""
    return "waiting" if gen.get("status") == "waiting" else "queued" if jobs.get(gen.get("job")) in ("starting", "queued") else "running"


def state(c, jobs):
    """What a clip is waiting for."""
    gen = c.get("gen")
    if gen is None:
        return ""
    parts = []
    for k, r in (c.get("refs") or {}).items():
        have = bool((gen.get("params") or {}).get(k))
        parts.append("%s %s" % ({"first": "Start image", "last": "End image"}[k], "ready" if have else phase(r, jobs) if r.get("status") in BUSY else r.get("status") or "missing"))
    main = "done" if c.get("src") and gen.get("status") not in BUSY else {"running": phase(gen, jobs), "waiting": "waiting for images", "error": "error: %s" % (gen.get("error") or "?")}.get(gen.get("status"), "Placeholder")
    return ", ".join([main] + parts)


def show(doc):
    jobs = job_states() if busy(doc) else {}
    end = max([c["start"] + c["dur"] for c in doc["clips"]] or [0])
    print("%s  %s  %dx%d  %d fps  %s  revision %s" % (doc["id"], doc["name"], doc["width"], doc["height"], doc["fps"], clock(end), doc.get("rev")))
    for m in doc.get("cast") or []:
        s = m.get("gen") or {}
        st = phase(s, jobs) if s.get("status") in BUSY else "image ready" if m.get("file") else "error: %s" % (s.get("error") or "?") if s.get("status") == "error" else "no image"
        uses = sum(1 for c in doc["clips"] for p in [(c.get("gen") or {}).get("params") or {}] + [(r or {}).get("params") or {} for r in (c.get("refs") or {}).values()] if m["id"] in (p.get("_cast") or []))
        print("  Cast %-10s %-10s %-24s %s, selected in %d images" % (m["id"], m.get("kind"), m.get("name", "")[:24], st, uses))
    for t in doc["tracks"]:
        print("  Track %-4s %-6s %s%s" % (t["id"], t["kind"], t["name"], "  (muted)" if t.get("mute") else "  (off)" if t.get("hidden") else ""))
        for c in sorted((c for c in doc["clips"] if c["track"] == t["id"]), key=lambda c: c["start"]):
            name = c.get("title") or c.get("name") or ((c.get("text") or {}).get("content") or "").replace("\n", " / ")
            print("    %-10s %-6s %8s to %8s  %-34s %s" % (c["id"], c["type"], clock(c["start"]), clock(c["start"] + c["dur"]), name[:34], state(c, jobs)))


def busy(doc):
    out = []
    for c in doc["clips"]:
        gen = c.get("gen") or {}
        if gen.get("status") in BUSY or any(r.get("status") in BUSY for r in (c.get("refs") or {}).values()):
            out.append(c)
    return out + [m for m in doc.get("cast") or [] if (m.get("gen") or {}).get("status") in BUSY]


def wait(pid, quiet=False):
    last = None
    while True:
        doc = call("/api/studio/projects/" + pid)
        b = busy(doc)
        jobs = job_states() if b else {}
        line = ", ".join("%s (%s)" % (c.get("title") or c.get("name") or c["id"], state(c, jobs) if c.get("type") else phase(c["gen"], jobs)) for c in b)
        if line != last and not quiet:
            print(time.strftime("%H:%M:%S"), line or "All done.", flush=True)
            last = line
        if not b:
            break
        time.sleep(5)
    bad = [c for c in doc["clips"] + (doc.get("cast") or []) if (c.get("gen") or {}).get("status") == "error" or any(r.get("status") == "error" for r in (c.get("refs") or {}).values())]
    for c in bad:
        errs = [(c.get("gen") or {}).get("error")] + [r.get("error") for r in (c.get("refs") or {}).values()]
        print("ERROR %s: %s" % (c.get("title") or c.get("name") or c["id"], "; ".join(e for e in errs if e)))
    return doc, not bad


def generate(pid, clip=None, slot=None, only=None, cast=None):
    op = {"op": "generate", "cast": cast} if cast else {"op": "generate", "id": clip, "slot": slot or "main"} if clip else {"op": "generate_all"}
    if only and not clip and not cast:
        op["only"] = only.split(",")
    r = call("/api/studio/projects/%s/ops" % pid, {"ops": [op]})
    n = len(r["started"])
    print("%d job started." % n if n == 1 else "%d jobs started." % n)
    for x in r.get("failed") or []:
        print("Not started, %s: %s" % (x["name"] or x["clip"], x["error"]), file=sys.stderr)
    return r


def export(pid, out=None, scale=1.0, crf=17):
    job = call("/api/studio/projects/%s/export" % pid, {"scale": scale, "crf": crf})["id"]
    last = -1
    while True:
        j = call("/api/jobs/" + job)
        if j["status"] in ("done", "error", "canceled"):
            break
        pct = int((j.get("progress") or 0) * 100)
        if pct // 10 != last:
            last = pct // 10
            print("Export %d %%" % pct, flush=True)
        time.sleep(2)
    if j["status"] != "done" or not j.get("files"):
        sys.exit("Export failed: %s" % (j.get("error") or j["status"]))
    f = j["files"][0]
    print("Done: %s%s" % (BASE, f["url"]))
    for note in j.get("notes") or []:
        print("Note:", note)
    if out:
        out = os.path.expanduser(out)
        urllib.request.urlretrieve(BASE + urllib.parse.quote(f["url"]), out)
        print("Saved:", out)
    return f


def storyboard(sb):
    """Builds a project from a storyboard. Returns the project and the IDs of the created clips. With a mistake in it, no half project stays behind."""
    doc = call("/api/studio/projects", {"name": sb.get("name") or "Storyboard", "format": sb.get("format") or "16:9", "fps": sb.get("fps") or 30})
    try:
        return fill(doc, sb)
    except BaseException:
        call("/api/studio/projects/%s/delete" % doc["id"], {})
        raise


def fill(doc, sb):
    ops, fades = [], []
    for m in sb.get("cast") or []:        # the cast first: scenes then refer to them by name
        ops.append(dict(m, op="add_cast"))
    for i, s in enumerate(sb.get("scenes") or []):
        s = dict(s)
        xf = s.pop("xfade", None)
        still = s.get("image") or str(s.get("file") or "").lower().endswith(STILL)
        if still or s.get("file"):
            s.setdefault("name", s.pop("title", None))
            ops.append(dict({"fit": "cover", "line": True} if still else {}, **dict(s, op="add_clip", type="image" if still else "video")))
        else:
            ops.append(dict(s, op="add_clip", type="scene", title=s.get("title") or "Scene %d" % (i + 1)))
        if xf and i:
            fades.append((len(ops) - 1, xf))
    m = sb.get("music")
    if m:
        m = dict(m)
        clip = {k: m.pop(k) for k in ("vol", "start", "afIn", "afOut", "dur", "name") if k in m}
        ops.append(dict(clip, op="add_clip", type="audio", file=m["file"]) if m.get("file") else dict(clip, op="add_clip", type="audio", music=m, start=clip.get("start", 0)))
    for a in sb.get("audio") or []:
        ops.append(dict(a, op="add_clip", type="audio"))
    for im in sb.get("images") or []:
        ops.append(dict(im, op="add_clip", type="image"))
    for t in sb.get("texts") or []:
        t = dict(t)
        clip = {k: t.pop(k) for k in ("start", "dur", "x", "y", "scale", "rot", "opacity", "in", "out", "motion", "track") if k in t}
        ops.append(dict(clip, op="add_clip", type="text", text=t))
    r = call("/api/studio/projects/%s/ops" % doc["id"], {"ops": localize(ops)})
    ids = [x.get("id") for x in r["results"]]
    if fades:
        r = call("/api/studio/projects/%s/ops" % doc["id"], {"ops": [{"op": "crossfade", "id": ids[i], "dur": d if isinstance(d, (int, float)) else 0.6} for i, d in fades]})
    return r["doc"], ids


def history(a):
    """Prints the finished jobs that match, newest first."""
    query = {"q": " ".join(a.words), "type": a.type, "model": a.model, "cmd": a.how, "by": a.by, "after": time.time() - a.days * 86400 if a.days else None}
    jobs, r = [], {"more": True}
    while r["more"] and len(jobs) < a.limit:
        page = dict(query, limit=min(200, a.limit - len(jobs)), before=repr(jobs[-1]["created"]) if jobs else None)
        r = call("/api/history?" + urllib.parse.urlencode({k: v for k, v in page.items() if v}))
        jobs += r["jobs"]
    if a.json:
        return print(json.dumps(jobs, ensure_ascii=False, indent=1))
    for j in jobs:
        text = " ".join(str((j.get("params") or j["args"]).get("title") or j["prompt"] or "").split())
        head = text if len(text) <= 100 else text[:100].rsplit(" ", 1)[0] + " ..."
        print("%s  %-6s  %s, %s: %s" % (time.strftime("%Y-%m-%d %H:%M", time.localtime(j["created"])), j["type"], j["model_name"] or j["model"], j["cmd"], head))
        for field, hit in j["found"]:
            if field not in ("type", "model", "cmd", "date") and hit.strip("… ") not in head:
                print("    found in %s: %s" % (field, hit))
        for f in j["files"]:
            size = clock(f["dur"]) if f.get("dur") else "%sx%s" % (f["w"], f["h"]) if f.get("w") else ""
            print("    %s  %s" % (f["token"], size))
    print("%d of %d results. The file of o:JOB/NAME is %s/files/o/JOB/NAME, all settings of a job: --json or %s/api/jobs/JOB" % (len(jobs), r["total"], BASE, BASE) if jobs else "Nothing found.")


def main():
    for stream in (sys.stdout, sys.stderr):         # prompts can be in any language, Windows writes files in an old encoding unless told otherwise
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Control the Studio, the video editor of SUPRfox", formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    p = sub.add_parser("new"); p.add_argument("name"); p.add_argument("--format", default="16:9"); p.add_argument("--fps", type=int, default=30)
    p = sub.add_parser("show"); p.add_argument("id"); p.add_argument("--json", action="store_true")
    p = sub.add_parser("storyboard"); p.add_argument("file"); p.add_argument("--generate", action="store_true"); p.add_argument("--wait", action="store_true"); p.add_argument("--export")
    p = sub.add_parser("ops"); p.add_argument("id"); p.add_argument("file")
    p = sub.add_parser("generate"); p.add_argument("id"); p.add_argument("--clip"); p.add_argument("--slot"); p.add_argument("--cast"); p.add_argument("--only"); p.add_argument("--wait", action="store_true")
    p = sub.add_parser("wait"); p.add_argument("id")
    p = sub.add_parser("export"); p.add_argument("id"); p.add_argument("--out"); p.add_argument("--scale", type=float, default=1.0); p.add_argument("--crf", type=int, default=17)
    p = sub.add_parser("upload"); p.add_argument("files", nargs="+")
    p = sub.add_parser("stems", help="Split stems: the audio of a clip into speech, music and sound effects, as three new audio clips"); p.add_argument("id"); p.add_argument("clip")
    p = sub.add_parser("look", help="Set the look (color mood) for the project or a clip", description="Examples: studio.py look ID --preset noirred   |   "
                                                                                                               "studio.py look ID --clip CLIP --off   |   studio.py look "
                                                                                                               "ID --clip CLIP --set hard=0.2 --set grain=0.1   |   "
                                                                                                               "studio.py look --list   |   split toning: --set "
                                                                                                               "sh=-0.075,0.012,0.06 --set hi=0.06,0.015,-0.085 (R,G,B "
                                                                                                               "color shift for shadows sh, midtones mid, highlights hi)   "
                                                                                                               "|   custom LUT: studio.py lut --add file.cube, then --set "
                                                                                                               "lut=ID --set lutAmt=0.8")
    p.add_argument("id", nargs="?"); p.add_argument("--clip", help="only this clip (otherwise the whole project)"); p.add_argument("--preset"); p.add_argument("--set", action="append", default=[], metavar="NAME=VALUE")
    p.add_argument("--off", action="store_true", help="no look (on a clip: none even if the project has one)"); p.add_argument("--inherit", action="store_true", help="the clip uses the project's look again")
    p.add_argument("--pre", action="store_true", help="apply the look to the start image before the video is generated"); p.add_argument("--list", action="store_true", help="show presets and values")
    p = sub.add_parser("lut", help="Custom LUTs (.cube) for looks: list, upload, delete", description="Examples: studio.py lut   |   studio.py lut --add "
                                                                                                                      "cinema.cube --name \"Cinema warm\"   |   studio.py lut "
                                                                                                                      "--delete cinema-warm")
    p.add_argument("--add", nargs="+", metavar="FILE", help="upload .cube files (3D LUT)"); p.add_argument("--name", help="display name (only for a single file)"); p.add_argument("--delete", metavar="ID")
    p = sub.add_parser("delete"); p.add_argument("id")
    p = sub.add_parser("history", help="search everything that was ever made", description="Examples: studio.py history paper lanterns   |   studio.py history \"fox -night\" "
                                                                                              "--type image --days 7   |   studio.py history steps:8 --model klein   |   "
                                                                                              "studio.py history --type speech --by agent")
    p.add_argument("words", nargs="*", help="what to look for, all of it has to match. A query with -WORD in it belongs in quotes")
    p.add_argument("--type", choices=("image", "video", "music", "speech", "stems")); p.add_argument("--model", help="key or name of the model")
    p.add_argument("--cmd", dest="how", metavar="CMD", help="how it was made: image, edit, t2v, i2v, vedit, vedit:replace, ..."); p.add_argument("--by", help="who asked for it: studio (the web interface) or agent")
    p.add_argument("--days", type=float, help="only the last days"); p.add_argument("--limit", type=int, default=20); p.add_argument("--json", action="store_true", help="everything about the jobs as JSON")
    a = ap.parse_args()

    if a.cmd == "list":
        for d in call("/api/studio/projects")["projects"]:
            print("%s  %-40s %dx%d  %s  %d clips" % (d["id"], d["name"][:40], d["width"], d["height"], clock(d.get("duration") or 0), d.get("clips") or 0))
    elif a.cmd == "new":
        d = call("/api/studio/projects", {"name": a.name, "format": a.format, "fps": a.fps})
        print(d["id"])
    elif a.cmd == "show":
        d = call("/api/studio/projects/" + a.id)
        print(json.dumps(d, ensure_ascii=False, indent=1)) if a.json else show(d)
    elif a.cmd == "storyboard":
        doc, _ = storyboard(read_json(a.file))
        show(doc)
        if a.generate:
            generate(doc["id"])
        if a.wait or a.export:
            doc, ok = wait(doc["id"])
            show(doc)
            if a.export and ok:
                export(doc["id"], a.export)
        print("In the browser: %s/  (Studio tab, project %s)" % (BASE, doc["id"]))
    elif a.cmd == "ops":
        ops = read_json(a.file)
        r = call("/api/studio/projects/%s/ops" % a.id, {"ops": localize(ops if isinstance(ops, list) else ops["ops"])})
        print(json.dumps({"results": r["results"], "started": r["started"], "failed": r.get("failed") or []}, ensure_ascii=False))
    elif a.cmd == "generate":
        generate(a.id, a.clip, a.slot, a.only, a.cast)
        if a.wait:
            doc, ok = wait(a.id)
            show(doc)
            sys.exit(0 if ok else 1)
    elif a.cmd == "wait":
        doc, ok = wait(a.id)
        show(doc)
        sys.exit(0 if ok else 1)
    elif a.cmd == "export":
        export(a.id, a.out, a.scale, a.crf)
    elif a.cmd == "upload":
        for f in a.files:
            print(upload(os.path.expanduser(f))["token"])
    elif a.cmd == "stems":
        print("Job %s started. When it is done, the stems sit as separate clips on the audio tracks, and the clip itself is muted." % call("/api/studio/projects/%s/stems" % a.id, {"clip": a.clip})["job"])
    elif a.cmd == "look":
        info = call("/api/studio/looks")
        if a.list or not a.id:
            for q in info["presets"]:
                print("%-10s %-20s %s" % (q["id"], q["name"], q["help"]))
            print("Values for --set: " + ", ".join("%s (%s to %s)" % (k, v[0], v[1]) for k, v in info["ranges"].items()) + ", keep (0/1), target, shine, tint (color as #rrggbb), pre "
                                                                                                                            "(0/1), lut (ID from 'studio.py lut'), plus the short forms "
                                                                                                                            "sh, mid, hi with three numbers R,G,B each")
            sys.exit(0)
        doc = call("/api/studio/projects/" + a.id)
        doc = doc.get("doc", doc)
        if a.off:
            look = {"off": True}
        elif a.inherit:
            look = None
        else:
            clip = next((c for c in doc["clips"] if c["id"] == a.clip), None) if a.clip else None
            if a.clip and not clip:
                sys.exit("Clip not found: " + a.clip)
            have = (clip.get("look") if clip and isinstance(clip.get("look"), dict) and not clip["look"].get("off") else None) or doc.get("look") or {}
            preset = next((q for q in info["presets"] if q["id"] == a.preset), None) if a.preset else None
            if a.preset and not preset:
                sys.exit("Unknown look: %s (available: %s)" % (a.preset, ", ".join(q["id"] for q in info["presets"])))
            look = dict(info["defaults"], **(dict(preset["look"], preset=preset["id"], pre=bool(have.get("pre"))) if preset else {k: v for k, v in have.items() if k != "preset" or not a.set}))
            for kv in a.set:
                k, _, v = kv.partition("=")
                if k in ("sh", "mid", "hi"):         # split toning in short form: three numbers for R, G, B
                    try:
                        rgb = [float(x) for x in v.split(",")]
                    except ValueError:
                        rgb = []
                    if len(rgb) != 3:
                        sys.exit("%s needs three numbers for R, G and B, for example %s=-0.075,0.012,0.06" % (k, k))
                    for ch, x in zip("RGB", rgb):
                        look[k + ch] = x
                    look.pop("preset", None)
                    continue
                if k not in info["defaults"]:
                    sys.exit("Unknown value: %s" % k)
                d = info["defaults"][k]
                look[k] = v.strip().lower() in ("1", "true", "yes", "on") if isinstance(d, bool) else v.strip() if isinstance(d, str) else float(v)
                look.pop("preset", None)
            if a.pre:
                look["pre"] = True
        r = call("/api/studio/projects/%s/ops" % a.id, {"ops": [{"op": "update_clip", "id": a.clip, "look": look} if a.clip else {"op": "project", "look": look}]})
        print("Look %s: %s" % ("for clip " + a.clip if a.clip else "for the project", "off" if a.off else "same as the project" if a.inherit else json.dumps({k: v for k, v in look.items() if v != info["defaults"].get(k)}, ensure_ascii=False)))
    elif a.cmd == "lut":
        if a.delete:
            r = call("/api/studio/luts/%s/delete" % urllib.parse.quote(a.delete, safe=""), {})
            print("Deleted: %s (%s)" % (r["removed"]["name"], r["removed"]["id"]))
        elif a.add:
            bound, body = uuid.uuid4().hex, b""
            if a.name and len(a.add) == 1:
                body += ('--%s\r\nContent-Disposition: form-data; name="name"\r\n\r\n%s\r\n' % (bound, a.name)).encode()
            for f in a.add:
                f = os.path.expanduser(f)
                with open(f, "rb") as fh:
                    body += ('--%s\r\nContent-Disposition: form-data; name="file"; filename="%s"\r\nContent-Type: text/plain\r\n\r\n' % (bound, os.path.basename(f).replace('"', ""))).encode() + fh.read() + b"\r\n"
            req = urllib.request.Request(BASE + "/api/studio/luts", body + ("--%s--\r\n" % bound).encode(), {"Content-Type": "multipart/form-data; boundary=" + bound})
            try:
                r = json.loads(urllib.request.urlopen(req, timeout=300).read())
            except urllib.error.HTTPError as e:
                raw = e.read().decode("utf-8", "replace")
                try:
                    raw = json.loads(raw).get("error") or raw
                except ValueError:
                    pass
                sys.exit("Error %s: %s" % (e.code, raw[:300]))
            for x in r["added"]:
                print("%s  %s (%d steps)%s" % (x["id"], x["name"], x["size"], ", replaced" if x.get("replaced") else ""))
            for x in r.get("errors") or []:
                print("Not imported: " + x["error"], file=sys.stderr)
        else:
            luts = call("/api/studio/luts")["luts"]
            for x in luts:
                print("%-28s %-32s %s steps  %s" % (x["id"], x["name"], x["size"], x.get("file") or ""))
            if not luts:
                print("No LUTs yet. To upload one: studio.py lut --add file.cube")
    elif a.cmd == "delete":
        call("/api/studio/projects/%s/delete" % a.id, {})
        print("Moved to data/projects/deleted.")
    elif a.cmd == "history":
        history(a)


if __name__ == "__main__":
    main()
