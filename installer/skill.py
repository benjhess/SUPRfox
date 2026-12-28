"""Puts the agent skill where the coding agents on this machine look for it."""
import os, shutil

from .common import Problem, SKILL, say

HOME = os.path.expanduser("~")
TARGETS = {"claude": os.path.join(HOME, ".claude", "skills"), "codex": os.path.join(HOME, ".codex", "skills"), "agents": os.path.join(HOME, ".agents", "skills")}


def places():
    """Where the skill is installed: {target: folder}."""
    return {k: os.path.join(v, "suprfox") for k, v in TARGETS.items() if os.path.isfile(os.path.join(v, "suprfox", "SKILL.md"))}


def current(folder):
    """True for a link to this repository or an identical copy."""
    if os.path.realpath(folder) == os.path.realpath(SKILL):
        return True
    for base, _, names in os.walk(SKILL):
        for n in names:
            if n.endswith(".pyc"):
                continue
            p = os.path.join(base, n)
            try:
                with open(p, "rb") as a, open(os.path.join(folder, os.path.relpath(p, SKILL)), "rb") as b:
                    if a.read() != b.read():
                        return False
            except OSError:
                return False
    return True


def install(target=None, link=False):
    """Without a target: for every agent whose folder exists on this machine."""
    if target:
        roots = [TARGETS.get(target) or os.path.abspath(os.path.expanduser(target))]
    else:
        roots = [v for v in TARGETS.values() if os.path.isdir(os.path.dirname(v))]
        if not roots:
            raise Problem("No agent folder found (~/.claude, ~/.codex, ~/.agents). Name one with --target claude, codex, agents or a folder.")
    for root in roots:
        dest = os.path.join(root, "suprfox")
        os.makedirs(root, exist_ok=True)
        if os.path.islink(dest):
            os.unlink(dest)
        elif link and os.path.isdir(dest):
            raise Problem("%s is a folder. Move it away before linking." % dest)
        if link:
            os.symlink(SKILL, dest, target_is_directory=True)
        else:
            shutil.copytree(SKILL, dest, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        say("Skill %s: %s" % ("linked" if link else "copied", dest))
    say("A running agent session may need a restart to see it.")
