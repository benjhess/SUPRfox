"""Model packs: what belongs to them, what is installed, downloading and checking. The data is in catalog/models.json."""
import hashlib, os, shutil

from . import comfy, download, hardware
from .common import NEEDS_USER, Problem, REPO, catalog, confirm, count, existing, gtconfig, run, say, size_text

CAT = catalog("models")
PACKS, BUNDLES, FILES, REPOS, LICENSES, NOTICES = (CAT[k] for k in ("packs", "bundles", "files", "repos", "licenses", "notices"))


def tier(value=None):
    """The memory tier in use: given, configured or measured."""
    if value or gtconfig.get("tier"):
        return int(value or gtconfig.get("tier"))
    return hardware.detect()["tier"]


def expand(names):
    """Bundles and packs to an ordered list of packs, with everything they require in front."""
    out = []

    def add(p):
        if p not in PACKS:
            raise Problem("There is no model pack \"%s\". \"manage.py models list\" shows all of them." % p)
        for r in PACKS[p].get("requires", []):
            add(r)
        if p not in out:
            out.append(p)
    for n in names:
        for p in BUNDLES.get(n, [n]):
            add(p)
    return out


def choose(entry, t):
    """A file, or for a dict of tiers the file of the largest tier that is not above t."""
    if isinstance(entry, str):
        return entry
    keys = sorted(int(k) for k in entry)
    return entry[str(max([k for k in keys if k <= t] or keys[:1]))]


def files_of(packs, t):
    """The files of these packs for a tier, without duplicates."""
    return list(dict.fromkeys(choose(f, t) for p in packs for f in PACKS[p]["files"]))


def place(name):
    """Where a catalog file lives. Files of node packs are relative to the ComfyUI folder, everything else to the model folder."""
    base = gtconfig.get("comfy_dir") if name.startswith("custom_nodes/") else gtconfig.get("models_dir")
    return os.path.join(base, *name.split("/"))


def state(name):
    """"ok", "missing" or "size" (the file is there but has another size)."""
    try:
        return "ok" if os.path.getsize(place(name)) == FILES[name]["size"] else "size"
    except OSError:
        return "missing"


def installed(pack):
    """A pack counts as installed if one variant of every file is there, no matter which tier it was chosen for."""
    if PACKS[pack].get("post"):
        return comfy.POST[PACKS[pack]["post"]]["done"]()
    return all(any(state(f) != "missing" for f in ([e] if isinstance(e, str) else e.values())) for e in PACKS[pack]["files"])


def packages():
    """The Python packages that the node packs and models already on the drive bring along. A new environment needs them again."""
    nodes = [comfy.SW["node_packs"][n]["pip"] for n, s in comfy.node_packs().items() if s != "missing"]
    return list(dict.fromkeys(x for some in nodes + [PACKS[p]["pip"] for p in PACKS if PACKS[p].get("pip") and installed(p)] for x in some))


def license_of(name):
    f = FILES[name]
    return f.get("license") or REPOS[f["repo"]]["license"]


def urls(name):
    f = FILES[name]
    if "url" in f:
        return f["url"], None
    base = download.HF + f["repo"] + "/resolve/%s/" + "/".join(download.urllib.parse.quote(x) for x in f["path"].split("/"))
    return base % REPOS[f["repo"]]["rev"], base % "main"


def terms(packs, t):
    """The licenses of these packs: {license key: [packs]}."""
    out = {}
    for p in packs:
        for f in files_of([p], t):
            out.setdefault(license_of(f), [])
            if p not in out[license_of(f)]:
                out[license_of(f)].append(p)
    return out


def restricted(packs, t):
    """The packs with at least one license that restricts something. Free parts of theirs, such as a text encoder, do not change that."""
    return {p for k, ps in terms(packs, t).items() if LICENSES[k].get("confirm") for p in ps}


def info(pack, t):
    p = PACKS[pack]
    fs = files_of([pack], t)
    return {"pack": pack, "group": p["group"], "title": p["title"], "use": p["use"], "installed": installed(pack), "bytes": sum(FILES[f]["size"] for f in fs),
            "min_tier": p["min_tier"], "ram_gb": p["ram"], "needs": p.get("needs", ""), "requires": p.get("requires", []), "nodes": p.get("nodes", []),
            "note": p.get("note", ""), "adult": bool(p.get("adult")), "licenses": sorted(terms([pack], t)),
            "gated": sorted({FILES[f]["repo"] for f in fs if REPOS.get(FILES[f].get("repo"), {}).get("gated")})}


def low_ram(pack, have):
    """How much RAM a pack wants, if the computer has clearly less. A computer with 32 GB reports a little less than that."""
    want = PACKS[pack]["ram"]
    return want if have and have < want * 0.92 else 0


def runs_here(pack):
    """False if a pack needs a card this computer does not have. Everything else runs somehow, if only slowly."""
    need = PACKS[pack].get("needs")
    return not need or need == hardware.detect()["gpu"]["vendor"]


def print_list(t, only=None):
    say("Model packs for the %d GB tier. Sizes without the packs they require, * = installed, G = needs a free Hugging Face account and accepted terms.\n" % t)
    group, ram = None, hardware.ram_gb()
    for name in PACKS:
        i = info(name, t)
        if only and only not in (i["group"], name):
            continue
        if i["group"] != group:
            group = i["group"]
            say(group.upper() + ("  (community models without a content filter, never part of a bundle)" if group == "uncensored" else ""))
        warn = [] if i["min_tier"] <= t else ["made for %d GB and more" % i["min_tier"]]
        warn += ["wants %d GB of RAM" % i["ram_gb"]] if low_ram(name, ram) else []
        warn += ["NVIDIA only"] if i["needs"] == "nvidia" else []
        warn += ["license excludes %s: the user decides" % ", ".join(LICENSES[l]["excluded"]) for l in i["licenses"] if LICENSES[l].get("excluded")][:1]
        say("%s%s %-20s %8s  %s. %s%s" % ("*" if i["installed"] else " ", "G" if i["gated"] else " ", name, size_text(i["bytes"]), i["title"], i["use"], "  [" + ", ".join(warn) + "]" if warn else ""))
    if not only:
        say("\nBUNDLES")
        for b, ps in BUNDLES.items():
            say("   %-20s %8s  %s" % (b, size_text(sum(FILES[f]["size"] for f in files_of(expand([b]), t))), ", ".join(ps)))


def plan(names, t):
    packs = expand(names)
    unfit = [p for p in packs if not runs_here(p)]
    if any(p in names for p in unfit):
        raise Problem("%s cannot run on this computer, it needs an NVIDIA card (found: %s)." % (" and ".join(p for p in unfit if p in names), hardware.detect()["gpu"]["name"]))
    packs = [p for p in packs if p not in unfit]
    fs = files_of(packs, t)
    todo = [f for f in fs if state(f) != "ok"]
    # a finished build step no longer needs its raw material
    built = {f for p in packs if PACKS[p].get("post") and installed(p) for f in files_of([p], t) if "/build/" in f}
    todo = [f for f in todo if f not in built]
    # the same file in another number format, for example in a ComfyUI that was there before, and the tier that would do without a download
    variants = {p: [f for e in PACKS[p]["files"] if not isinstance(e, str) and choose(e, t) in todo for f in e.values() if state(f) == "ok"] for p in packs if installed(p)}
    enough = {p: next((x for x in reversed(hardware.TIERS) if all(state(f) == "ok" for f in files_of([p], x))), None) for p, fs in variants.items() if fs}
    return {"names": names, "packs": packs, "unfit": unfit, "variants": {p: fs for p, fs in variants.items() if fs}, "enough": enough, "files": fs, "todo": todo, "bytes": sum(FILES[f]["size"] for f in todo), "wrong": [f for f in todo if state(f) == "size"],
            "nodes": list(dict.fromkeys(n for p in packs for n in PACKS[p].get("nodes", []))), "pip": list(dict.fromkeys(x for p in packs for x in PACKS[p].get("pip", []))),
            "post": [PACKS[p]["post"] for p in packs if PACKS[p].get("post") and not installed(p)]}


def print_plan(p, t):
    say("Packs: %s" % ", ".join(p["packs"]))
    say("To download for the %d GB tier: %s, %s (%d of %d already there)" % (t, count(len(p["todo"]), "file"), size_text(p["bytes"]), len(p["files"]) - len(p["todo"]), len(p["files"])))
    for f in p["todo"]:
        say("  %9s  %s  from %s" % (size_text(FILES[f]["size"]), f, FILES[f].get("repo") or FILES[f]["url"]))
    limits = restricted(p["packs"], t)              # these are listed by check_terms()
    free = {k: [q for q in ps if q not in limits] for k, ps in terms(p["packs"], t).items()}
    free = {k: ps for k, ps in free.items() if ps}
    if free:
        say("Licenses that allow commercial use:")
    for k, ps in free.items():
        say("  %s (%s): %s. %s" % (LICENSES[k]["name"], ", ".join(ps), LICENSES[k]["terms"], LICENSES[k]["url"]))
    for name in p["unfit"]:
        say("Note: %s is left out, it needs an NVIDIA card." % name)
    for name, fs in p["variants"].items():
        say("Note: %s already runs with %s. This would add the variant for the %d GB tier. To do without it, leave the pack out%s." % (
            name, ", ".join(fs), t, " or take --tier %d" % p["enough"][name] if p["enough"].get(name) else ""))
    ram = hardware.ram_gb()
    for name in p["packs"]:
        q = PACKS[name]
        if low_ram(name, ram):
            say("Note: %s wants %d GB of RAM, this computer has %d. Expect long waits while the disk stands in for it." % (name, q["ram"], round(ram)))
        if q["min_tier"] > t:
            say("Note: %s is made for cards with %d GB and more. It can still run by loading the model piece by piece, but slowly." % (name, q["min_tier"]))
        if q.get("note"):
            say("Note on %s: %s" % (name, q["note"]))
    if p["nodes"]:
        say("ComfyUI node packs: " + ", ".join(p["nodes"]))


def print_present(wanted, t):
    """What the model folder holds already. Nobody is asked about these licenses again, but they apply all the same, for example in a folder shared with another ComfyUI."""
    have = [p for p in PACKS if installed(p)]
    say("  models       %s%s" % (gtconfig.get("models_dir"), "\n               usable already: " + ", ".join(have) if have else ""))
    limits = {k: [p for p in ps if p not in wanted] for k, ps in terms(have, t).items() if LICENSES[k].get("confirm")}
    for k, ps in limits.items():
        if ps:
            say("               %s: %s. %s" % (", ".join(ps), LICENSES[k]["terms"], LICENSES[k]["url"]))


def check_terms(p, t, accepted, dry=False):
    """Shows every license that restricts something. Only the user can decide about them.
    A license that leaves out whole countries (MiniMax H3) does not keep a model from anybody: its notice says what that means, then the question is "Install anyway?"."""
    todo = set(p["todo"])
    need = {k: [q for q in ps if any(f in todo for f in files_of([q], t))] for k, ps in terms(p["packs"], t).items() if LICENSES[k].get("confirm")}
    need = {k: ps for k, ps in need.items() if ps}
    if not need:
        return
    noted = {}
    for k in need:
        if LICENSES[k].get("notice"):
            noted.setdefault(LICENSES[k]["notice"], []).append(k)
    plain = {k: ps for k, ps in need.items() if not LICENSES[k].get("notice")}
    if plain:
        say("\nLicense terms that restrict something:")
    for k, ps in plain.items():
        l = LICENSES[k]
        say("  %s (%s): %s.%s" % (l["name"], ", ".join(ps), l["terms"], " " + l["url"] if l["url"] else ""))
    if any(PACKS[q].get("adult") for ps in need.values() for q in ps) or any(PACKS[q].get("adult") for q in p["packs"]):
        say("  The uncensored packs have no content filter. No sexual content with real people or minors, see docs/models.md.")
    question, no, out = "Does the user agree to these terms?", "", []
    for n, ks in noted.items():
        packs = list(dict.fromkeys(q for k in ks for q in need[k]))
        out += [x for x in p["names"] if set(packs) & set(expand([x]))]
        say("\nGood to know before you install %s (%s):" % (NOTICES[n]["title"], ", ".join(packs)))
        for line in NOTICES[n]["text"] + ["%s: %s" % (LICENSES[k]["name"], LICENSES[k]["url"]) for k in ks]:
            say("  " + line)
    if noted:
        title = " and ".join(NOTICES[n]["title"] for n in noted)
        question = "Does the user agree to the terms above, and should %s be installed anyway?" % title if plain else "Install %s anyway?" % title
        if set(p["names"]) - set(out):
            no = "To leave %s out, repeat it without %s." % (title, ", ".join(dict.fromkeys(out)))
    if dry and not accepted:
        say(("\nBefore the download the user has to answer: %s A yes is --accept-licenses. %s" % (question, no)).rstrip())
        return
    confirm(question, accepted, "--accept-licenses", no)


def check_access(todo):
    """Tests one file of every restricted repository before anything is downloaded, so the user gets all links at once."""
    first = {}
    for f in todo:
        repo = FILES[f].get("repo")
        if repo and REPOS[repo].get("gated"):
            first.setdefault(repo, f)
    bad = {r: download.access(urls(f)[0]) for r, f in first.items()}
    bad = {r: why for r, why in bad.items() if why}
    if not bad:
        return
    text = ["These models are free, but their authors want every user to accept the terms with a Hugging Face account first:"]
    text += ["  %s%s" % (download.HF, r) + ("" if why in ("token", "terms") else "   (%s)" % why) for r, why in bad.items()]
    if "token" in bad.values():
        text += ["The user has to do two things in the browser: open each link, sign in and accept the terms, then create a token with \"Read\" rights at",
                 "  https://huggingface.co/settings/tokens",
                 "and store it on this machine with \"hf auth login\" (or in the environment variable HF_TOKEN). Never paste the token into a chat."]
    else:
        text += ["The token on this machine is valid, but the terms of these models have not been accepted with that account yet."]
    raise Problem("\n".join(text), NEEDS_USER)


def add(names, t, yes=False, accepted=False, dry=False, parallel=2, connections=4):
    p = plan(names, t)
    print_plan(p, t)
    free = shutil.disk_usage(existing(gtconfig.get("models_dir"))).free
    if p["wrong"]:
        raise Problem("Other files with these names are already there, perhaps another version for another program. Rename or move them, then repeat the command. "
                      "If they were not downloaded by SUPRfox, ask the user first:\n  " + "\n  ".join(place(f) for f in p["wrong"]))
    say("Free disk space: %s" % size_text(free))
    if p["bytes"] and p["bytes"] + 5e9 > free:
        text = "Not enough disk space: %s are needed, plus 5 GB of reserve. Choose fewer packs or another folder (manage.py config set models_dir PATH)." % size_text(p["bytes"])
        if not dry:
            raise Problem(text)
        say("WARNING: " + text)
    check_terms(p, t, accepted, dry)
    if dry:
        say("\nDry run, nothing was downloaded.")
        return p
    check_access(p["todo"])
    if p["todo"]:
        confirm("Download %s to %s?" % (size_text(p["bytes"]), gtconfig.get("models_dir")), yes)
        jobs = []
        for f in p["todo"]:
            url, alt = urls(f)
            jobs.append({"url": url, "alt": alt, "dest": place(f), "size": FILES[f]["size"], "sha256": FILES[f].get("sha256", "")})
        # node packs first: some models live inside their folder
        for n in p["nodes"]:
            comfy.install_node_pack(n)
        failed = download.Downloader(jobs, connections, parallel, say).run()
        if failed:
            raise Problem("%d of %s failed. Repeat the same command, finished parts are kept." % (len(failed), count(len(jobs), "file")))
    else:
        for n in p["nodes"]:
            comfy.install_node_pack(n)
    if p["pip"]:
        comfy.pip_install(p["pip"])
    for step in p["post"]:
        comfy.POST[step]["run"]()
    say("\nReady: " + ", ".join(p["packs"]))
    if p["nodes"] or p["pip"]:
        say("New node packs only work after a restart: manage.py restart comfyui")
    return p


def verify(names, t, deep=False):
    """Checks the installed files of packs (default: everything from the catalog that exists). Returns the number of problems."""
    names = expand(names) if names else [p for p in PACKS if installed(p)]
    seen, bad = set(), 0
    for p in names:
        for e in PACKS[p]["files"]:
            options = [e] if isinstance(e, str) else list(e.values())
            there = [f for f in options if state(f) != "missing"]
            if not there and not (PACKS[p].get("post") and installed(p)):
                say("MISSING  %s: %s" % (p, choose(e, t)))
                bad += 1
            for f in there:
                if f in seen:
                    continue
                seen.add(f)
                ok = state(f) == "ok"
                if ok and deep and FILES[f].get("sha256"):
                    h = hashlib.sha256()
                    with open(place(f), "rb") as fh:
                        for chunk in iter(lambda: fh.read(8 << 20), b""):
                            h.update(chunk)
                    ok = h.hexdigest() == FILES[f]["sha256"]
                say("%-8s %s" % ("ok" if ok else "DAMAGED", f))
                bad += not ok
    say("%s, %s checked%s, %s" % (count(len(names), "pack"), count(len(seen), "file"), " with checksum" if deep else " by size", count(bad, "problem")))
    return bad


def remove(names, yes=False, dry=False):
    """Deletes the files of packs, except those another installed pack needs."""
    packs = [p for n in names for p in BUNDLES.get(n, [n])]
    for p in packs:
        if p not in PACKS:
            raise Problem("There is no model pack \"%s\"." % p)
    every = lambda p: {f for e in PACKS[p]["files"] for f in ([e] if isinstance(e, str) else e.values())}
    keep = set().union(set(), *[every(p) for p in PACKS if p not in packs and installed(p)])
    gone = sorted(f for f in set().union(*[every(p) for p in packs]) - keep if state(f) != "missing")
    if not gone:
        say("Nothing to delete: no files of these packs are installed, or other packs need them.")
        return
    for f in gone:
        say("  %9s  %s" % (size_text(os.path.getsize(place(f))), place(f)))
    if dry:
        say("These files would be deleted. Nothing was changed.")
        return
    confirm("Delete %s (%s)? This cannot be undone." % ("this file" if len(gone) == 1 else "these %d files" % len(gone), size_text(sum(os.path.getsize(place(f)) for f in gone))), yes)
    for f in gone:
        os.remove(place(f))
    say("Deleted.")
