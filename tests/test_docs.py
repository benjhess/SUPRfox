"""The generated parts of the documentation are current, every link leads somewhere, every command in the manual exists."""
import argparse, os, re, shlex, sys, unittest
from unittest import mock

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(REPO, "skills", "suprfox")
sys.path[:0] = [REPO, os.path.join(REPO, "tools"), os.path.join(SKILL, "scripts")]
import catalog, workflows
import suprfox as cli
import studio
from installer import cli as manage


def pages():
    for base, dirs, names in os.walk(REPO):
        # the installation may be in the same folder (a clone in the home folder on Windows or macOS), it does not count
        dirs[:] = [d for d in dirs if not d.startswith(".") and d != "__pycache__" and not (base == REPO and d in ("ComfyUI", "venv", "data", "logs"))]
        for n in names:
            if n.endswith(".md"):
                path = os.path.join(base, n)
                yield path, content(path)


def content(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def anchors(text):
    """The anchors GitHub gives to the headlines of a page."""
    return {re.sub(r"[^\w\- ]", "", h.strip().lower()).replace(" ", "-") for h in re.findall(r"^#+ (.+)$", re.sub(r"```.*?```", "", text, flags=re.S), re.M)}


class Docs(unittest.TestCase):
    def test_generated_tables_are_current(self):
        self.assertEqual(catalog.docs(catalog.load(), write=False), [], "run: python3 tools/catalog.py docs")

    def test_workflows_are_current(self):
        self.assertEqual(workflows.stale(workflows.build()), [], "run: python3 tools/workflows.py")

    def test_links(self):
        text = dict(pages())
        for path, t in text.items():
            for link in re.findall(r"\]\(([^)\s]+)\)", re.sub(r"```.*?```", "", t, flags=re.S)):
                if re.match(r"[a-z]+:", link):
                    continue
                with self.subTest(page=os.path.relpath(path, REPO), link=link):
                    file, _, anchor = link.partition("#")
                    target = os.path.normpath(os.path.join(os.path.dirname(path), file)) if file else path
                    self.assertTrue(os.path.exists(target))
                    if anchor:
                        self.assertIn(anchor, anchors(text[target]))

    def test_named_files_exist(self):
        """Paths in backticks, also in the messages of the programs: docs/..., references/..., scripts/..., tools/..."""
        for path, t in list(pages()) + [(p, content(p)) for d in ("installer", "server", "tools", "skills/suprfox/scripts")
                                        for p in (os.path.join(REPO, d, n) for n in os.listdir(os.path.join(REPO, d))) if p.endswith(".py")]:
            for name in set(re.findall(r"(?<![\w/.~-])((?:docs|references|scripts|tools|catalog|tests)/[\w./-]+\.(?:md|py|json))\b", t)):
                with self.subTest(page=os.path.relpath(path, REPO), file=name):
                    self.assertTrue(any(os.path.exists(os.path.join(b, name)) for b in (REPO, SKILL)))

    def commands(self, prog):
        """Every call of a program in the code blocks of all pages, as argument lists."""
        for path, t in pages():
            for block in re.findall(r"```(?:bash|sh)\n(.*?)```", t, re.S):
                text = ""
                for line in block.replace("\\\n", " ").splitlines():
                    text = text + "\n" + line if text else line
                    try:
                        lex = shlex.shlex(text, posix=True, punctuation_chars=True)
                        lex.whitespace_split = True
                        words = list(lex)
                    except ValueError:              # a quoted text that goes on in the next line
                        continue
                    line, text, call = text.strip(), "", None
                    for w in words + [";"]:
                        if re.fullmatch(r"[|&;()<>]+", w):
                            if call is not None and "COMMAND" not in call:
                                yield os.path.relpath(path, REPO), line, call
                            call = None
                        elif call is not None:
                            call.append(w)
                        elif os.path.basename(w) == prog:
                            call = []

    def parses(self, prog, main):
        """Runs only the argument parser of a program: everything after it is cut off."""
        class Parsed(Exception):
            pass
        real = argparse.ArgumentParser.parse_args

        def parse(self, args=None, namespace=None):
            real(self, args, namespace)
            raise Parsed
        n = 0
        for page, line, args in self.commands(prog):
            with self.subTest(page=page, command=line), mock.patch.object(argparse.ArgumentParser, "parse_args", parse), mock.patch.object(sys, "argv", [prog] + args), \
                    mock.patch.object(sys, "stderr", open(os.devnull, "w")) as err:
                try:
                    main(args)
                except Parsed:
                    pass
                except SystemExit:
                    self.fail("the program does not accept these arguments")
                finally:
                    err.close()
            n += 1
        return n

    def test_commands_in_the_manual(self):
        self.assertGreater(self.parses("suprfox.py", lambda a: cli.main()), 40)
        self.assertGreater(self.parses("studio.py", lambda a: studio.main()), 3)
        self.assertGreater(self.parses("manage.py", manage.main), 15)


if __name__ == "__main__":
    unittest.main()
