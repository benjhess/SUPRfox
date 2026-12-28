#!/usr/bin/env python3
"""Maintains catalog/models.json, the list of all model files with their source, size, checksum and license.

  tools/catalog.py check [PACK ...]             ask Hugging Face whether every file still exists as described, and what changed since
  tools/catalog.py add REPO PATH [DEST]         describe a new file (DEST: folder/name under ComfyUI's models folder, default: PATH)
  tools/catalog.py update REPO                  move a repository to its newest revision and renew sizes and checksums of its files
  tools/catalog.py format                       write the file in its canonical layout after editing it by hand
  tools/catalog.py docs                         renew the tables in docs/models.md and docs/model-files.md

A new file also needs its place in a pack ("packs"), a new repository its license ("licenses"), then run "docs". "python3 -m unittest tests.test_catalog tests.test_packs"
then checks that everything fits together. Standard library only.
"""
import argparse, json, os, re, sys, urllib.error, urllib.parse, urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
from installer import download

FILE = os.path.join(REPO, "catalog", "models.json")


def dump(o, ind=0):
    """JSON that people and diffs can read: an inner object stays on one line as long as it is short."""
    s = json.dumps(o, ensure_ascii=False)
    if ind and (len(s) + ind <= 170 or not isinstance(o, (dict, list))):
        return s
    pad = " " * (ind + 1)
    if isinstance(o, dict):
        return "{\n" + ",\n".join(pad + json.dumps(k) + ": " + dump(v, ind + 1) for k, v in o.items()) + "\n" + " " * ind + "}"
    if isinstance(o, list):
        return "[\n" + ",\n".join(pad + dump(v, ind + 1) for v in o) + "\n" + " " * ind + "]"
    return s


def load():
    with open(FILE, encoding="utf-8") as f:
        return json.load(f)


def save(cat):
    cat["repos"], cat["files"] = dict(sorted(cat["repos"].items())), dict(sorted(cat["files"].items()))
    with open(FILE, "w", encoding="utf-8", newline="\n") as f:
        f.write(dump(cat) + "\n")


def ask(path):
    tok = download.token()
    req = urllib.request.Request(download.HF + "api/models/" + path, headers=dict(download.AGENT, **({"Authorization": "Bearer " + tok} if tok else {})))
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def describe(repo, rev="main"):
    """Revision, access restriction, license tag and all files of a repository: {path: (size, sha256 or "")}."""
    d = ask("%s/revision/%s?blobs=true" % (repo, urllib.parse.quote(rev, safe="")))
    files = {s["rfilename"]: (s.get("size") or 0, (s.get("lfs") or {}).get("sha256", "")) for s in d.get("siblings", [])}
    card = d.get("cardData") or {}
    return {"rev": d["sha"], "gated": bool(d.get("gated")), "license": card.get("license_name") or card.get("license") or "none stated", "files": files}


def entry(repo, path, meta):
    size, sha = meta["files"][path]
    return dict({"repo": repo, "path": path, "size": size}, **({"sha256": sha} if sha else {}))


def check(cat, packs):
    want = {f for p in packs or cat["packs"] for e in cat["packs"][p]["files"] for f in ([e] if isinstance(e, str) else e.values())}
    bad = 0
    for repo in sorted({cat["files"][f]["repo"] for f in want if "repo" in cat["files"][f]}):
        r = cat["repos"][repo]
        mine = {f: e for f, e in cat["files"].items() if f in want and e.get("repo") == repo}
        try:
            now = describe(repo)
            old = now if now["rev"] == r["rev"] else describe(repo, r["rev"])
        except (urllib.error.URLError, OSError) as e:
            print("ERROR    %s: %s" % (repo, e))
            bad += 1
            continue
        for f, e in mine.items():
            is_, new = old["files"].get(e["path"]), now["files"].get(e["path"])
            if is_ != (e["size"], e.get("sha256", "")):
                print("WRONG    %s: the catalog says %d bytes, %s has %s" % (f, e["size"], repo, is_))
                bad += 1
            elif new != is_:
                print("CHANGED  %s: the author has %s it since (the pinned revision still works)" % (f, "replaced" if new else "removed"))
        if now["gated"] != bool(r.get("gated")):
            print("ACCESS   %s: %s" % (repo, "now asks to accept its terms" if now["gated"] else "is open now"))
            bad += 1
        print("ok       %-55s %2d files, license tag: %s%s" % (repo, len(mine), now["license"], "" if now is old else ", newer revision available"))
    for f in sorted(want):
        e = cat["files"][f]
        if "url" in e:
            with urllib.request.urlopen(urllib.request.Request(e["url"], headers=dict(download.AGENT, Range="bytes=0-0")), timeout=60) as r:
                size = int((r.headers.get("Content-Range") or "/0").rsplit("/", 1)[-1])
            print("%-8s %s" % ("ok" if size == e["size"] else "WRONG", e["url"]))
            bad += size != e["size"]
    print("%d files checked, %d problems" % (len(want), bad))
    return 1 if bad else 0


def add(cat, repo, path, dest):
    known = cat["repos"].get(repo)
    meta = describe(repo, known["rev"] if known else "main")
    if path not in meta["files"]:
        near = [p for p in meta["files"] if os.path.basename(path).lower() in p.lower()] or sorted(meta["files"])
        raise SystemExit("%s does not exist in %s. There is: %s" % (path, repo, ", ".join(near[:20])))
    cat["files"][dest or path] = entry(repo, path, meta)
    if not known:
        cat["repos"][repo] = dict({"rev": meta["rev"], "license": "unknown"}, **({"gated": True} if meta["gated"] else {}))
        print("New repository, its license tag is \"%s\". Read the text and enter the matching key from \"licenses\" (now: unknown)." % meta["license"])
    save(cat)
    print("%s: %.2f GB. Now add it to a pack." % (dest or path, meta["files"][path][0] / 1e9))


def update(cat, repo):
    meta = describe(repo)
    mine = {f: e for f, e in cat["files"].items() if e.get("repo") == repo}
    gone = [e["path"] for e in mine.values() if e["path"] not in meta["files"]]
    if gone:
        raise SystemExit("The newest revision of %s no longer has: %s" % (repo, ", ".join(gone)))
    for f, e in mine.items():
        new = dict(entry(repo, e["path"], meta), **({"license": e["license"]} if "license" in e else {}))
        print("%-9s %s" % ("same" if new == e else "changed", f))
        cat["files"][f] = new
    cat["repos"][repo]["rev"] = meta["rev"]
    save(cat)


GROUPS = {"image": "Images", "video": "Video", "music": "Music", "speech": "Speech", "edit": "Editing videos", "tool": "Tools", "uncensored": "Uncensored community models"}


def sizes(cat, packs):
    """Download size in GB per tier, one number if it is the same for all."""
    from installer import models
    gb = [sum(cat["files"][f]["size"] for f in models.files_of(packs, t)) / 1e9 for t in cat["tiers"]]
    gb = ["%.1f" % x if x >= 0.05 else "< 0.1" for x in gb]
    return gb[0] if len(set(gb)) == 1 else " / ".join(gb)


def rights(cat, name):
    """What the licenses of a pack say about commercial use, in short."""
    from installer import models
    r = [x for x in dict.fromkeys(cat["licenses"][l]["commercial"] for l in sorted({l for t in cat["tiers"] for l in models.terms([name], t)})) if x != "yes"] or ["yes"]
    return "; ".join(["no"] + [x for x in r if x.startswith("no ")] if "no" in r else r)


def source_table(cat):
    """Markdown for the README: every pack with its sources on Hugging Face, without the community versions that lack a content filter."""
    from installer import models
    out = ["| Pack | Model | GB | From Hugging Face | Commercial use |", "| --- | --- | --- | --- | --- |"]
    for g in GROUPS:
        for name, p in cat["packs"].items():
            if p["group"] != g or g == "uncensored":
                continue
            gb = sizes(cat, [name]).split(" / ")
            repos = dict.fromkeys(cat["files"][f]["repo"] for t in cat["tiers"] for f in models.files_of([name], t) if "repo" in cat["files"][f])
            src = ", ".join("[%s](%s%s)%s" % (r, download.HF, r, " (terms to accept)" if cat["repos"][r].get("gated") else "") for r in repos)
            other = sorted({urllib.parse.urlsplit(cat["files"][f]["url"]).netloc for t in cat["tiers"] for f in models.files_of([name], t) if "repo" not in cat["files"][f]})
            out.append("| `%s` | %s | %s | %s | %s |" % (name, p["title"], gb[0] if len(gb) == 1 else "%s\u00a0to\u00a0%s" % (gb[0], gb[-1]), ", ".join([src] * bool(src) + other), rights(cat, name)))
    return "\n".join(out)


def pack_tables(cat):
    """Markdown for docs/models.md: bundles, packs by group, licenses."""
    from installer import models
    lic = cat["licenses"]
    out = ["### Bundles", "", "| Bundle | Packs | GB (%s GB cards) |" % " / ".join(map(str, cat["tiers"])), "| --- | --- | --- |"]
    out += ["| `%s` | %s | %s |" % (b, ", ".join(ps), sizes(cat, models.expand([b]))) for b, ps in cat["bundles"].items()]
    for g, title in GROUPS.items():
        out += ["", "### " + title, "", "| Pack | What it does | GB | Card from | RAM | Commercial use | Notes |", "| --- | --- | --- | --- | --- | --- | --- |"]
        for name, p in cat["packs"].items():
            if p["group"] != g:
                continue
            i = models.info(name, 32)
            notes = (["needs " + ", ".join("`%s`" % r for r in i["requires"])] if i["requires"] else []) + (["NVIDIA only"] if i["needs"] == "nvidia" else [])
            notes += (["accept the terms on Hugging Face"] if i["gated"] else []) + ([i["note"].rstrip(".")] if i["note"] else [])
            notes = ". ".join(n[0].upper() + n[1:] for n in notes)
            out.append("| `%s` | **%s.** %s | %s | %d GB | %d GB | %s | %s |" % (name, i["title"], i["use"].rstrip(".").replace("|", "/"), sizes(cat, [name]), i["min_tier"], i["ram_gb"], rights(cat, name), notes.replace("|", "/")))
    out += ["", "### Licenses", "", "A pack is as free as its strictest part. Where one license restricts something, the pack is not listed again for a text encoder or a decoder under a free license.", "",
            "| License | Terms in short | Packs |", "| --- | --- | --- |"]
    used = {}
    for t in cat["tiers"]:
        limits = models.restricted(cat["packs"], t)
        for k, ps in models.terms(cat["packs"], t).items():
            used.setdefault(k, []).extend(p for p in ps if p not in used.get(k, []) and (lic[k].get("confirm") or p not in limits))
    for k, l in sorted(lic.items(), key=lambda kv: (bool(kv[1].get("confirm")), kv[1]["name"].lower())):
        if used.get(k):
            ps = [p for p in cat["packs"] if p in used[k]]
            out.append("| %s | %s | %s |" % ("[%s](%s)" % (l["name"], l["url"]) if l["url"] else l["name"], l["terms"], ", ".join(ps)))
    return "\n".join(out)


def rights_table(cat):
    """Markdown for the skill: who may earn money with the results, one line per answer. The packs without a content filter are explained in docs/models.md."""
    rows = {}
    for name, p in cat["packs"].items():
        if p["group"] != "uncensored":
            rows.setdefault(rights(cat, name), []).append("`%s`" % name)

    def order(r):               # free, then up to a revenue (the highest first), then no
        m = re.search(r"USD ([\d,]+)(M?)", r)
        return 3 if r.startswith("no rights") else 2 if r.startswith("no") else 1 if m else 0, -int(m.group(1).replace(",", "")) * (10**6 if m.group(2) else 1) if m else 0, r
    return "\n".join(["| Commercial use of the results | Packs |", "| --- | --- |"] + ["| %s | %s |" % (r, ", ".join(rows[r])) for r in sorted(rows, key=order)])


def file_tables(cat):
    """docs/model-files.md: every file with its source, by target folder."""
    from installer import models
    use = {}
    for name, p in cat["packs"].items():
        for e in p["files"]:
            for t, f in ([("", e)] if isinstance(e, str) else e.items()):
                use.setdefault(f, []).append("%s%s" % (name, " (%s)" % t if t else ""))
    out = ["# All model files", "",
           "Written by `tools/catalog.py docs` from `catalog/models.json`, checked against Hugging Face on %s. `manage.py models add PACK` downloads the right ones for a card, in the exact revision "
           "linked here, and verifies size and checksum. This list is for looking things up, for installing by hand, or for finding what you already have." % cat["checked"], "",
           "The target folder is below ComfyUI's `models` folder, files below `custom_nodes` belong to a node pack in the ComfyUI folder. A number behind a pack is the smallest card (GB of VRAM) that gets "
           "this variant, without a number every card gets the file.", ""]
    folder = None
    for f in sorted(use, key=lambda f: (f.rsplit("/", 1)[0].lower(), f.lower())):
        d, base = f.rsplit("/", 1)
        if d != folder:
            folder = d
            out += ["## `%s`" % d, "", "| File | GB | Source | Packs |", "| --- | --- | --- | --- |"]
        e = cat["files"][f]
        if "repo" in e:
            url = "%s%s/blob/%s/%s" % (download.HF, e["repo"], cat["repos"][e["repo"]]["rev"], urllib.parse.quote(e["path"]))
            src = "[%s](%s)%s" % (e["repo"], url, ", terms to accept" if cat["repos"][e["repo"]].get("gated") else "")
        else:
            src = "[%s](%s)" % (urllib.parse.urlsplit(e["url"]).netloc, e["url"])
        out.append("| `%s` | %s | %s | %s |" % (base, "%.2f" % (e["size"] / 1e9) if e["size"] >= 1e7 else "< 0.01", src, ", ".join(use[f])))
        if f == max((x for x in use if x.rsplit("/", 1)[0] == d), key=str.lower):
            out.append("")
    return "\n".join(out).rstrip() + "\n"


def docs(cat, write=True):
    """Renews the generated parts of the documentation. Returns the names of the files that were out of date."""
    old, texts = {}, {"docs/model-files.md": file_tables(cat)}
    for name in ("README.md", "docs/models.md", "docs/model-files.md", "skills/suprfox/SKILL.md"):
        path = os.path.join(REPO, name)
        old[name] = open(path, encoding="utf-8").read() if os.path.isfile(path) else ""
    a, b = "<!-- tables: tools/catalog.py docs -->", "<!-- end of tables -->"
    for name, make in (("README.md", source_table), ("docs/models.md", pack_tables), ("skills/suprfox/SKILL.md", rights_table)):
        head, _, rest = old[name].partition(a)
        texts[name] = head + a + "\n\n" + make(cat) + "\n\n" + b + rest.partition(b)[2]
    stale = [n for n in texts if texts[n] != old[n]]
    for n in stale if write else []:
        with open(os.path.join(REPO, n), "w", encoding="utf-8", newline="\n") as f:
            f.write(texts[n])
    return stale


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check"); c.add_argument("packs", nargs="*")
    c = sub.add_parser("add"); c.add_argument("repo"); c.add_argument("path"); c.add_argument("dest", nargs="?")
    c = sub.add_parser("update"); c.add_argument("repo")
    sub.add_parser("format")
    sub.add_parser("docs")
    a = p.parse_args()
    cat = load()
    if a.cmd == "check":
        return check(cat, a.packs)
    if a.cmd == "add":
        return add(cat, a.repo, a.path, a.dest)
    if a.cmd == "update":
        return update(cat, a.repo)
    if a.cmd == "docs":
        print("Renewed: %s" % (", ".join(docs(cat)) or "nothing, all tables are up to date"))
        return 0
    save(cat)


if __name__ == "__main__":
    sys.exit(main())
