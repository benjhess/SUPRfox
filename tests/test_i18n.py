"""The translations of the web interface: complete, with matching placeholders, without leftovers.

The English text in the source code is the key (see server/static/i18n.js). A new or reworded English text therefore needs a new entry in every
file under server/static/i18n/. Run it with: python3 -m unittest tests.test_i18n
"""
import ast
import glob
import json
import os
import re
import shutil
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC = os.path.join(ROOT, "server", "static")
PYTHON = ["server/server.py"] + ["skills/suprfox/scripts/%s.py" % n for n in ("suprfox", "gst", "gtconfig")]
STRING = r'"(?:[^"\\]|\\.)*"'
SPEC = re.compile(r"%[-+ 0#]*[\d.*]*([sdfgr])|%%")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def interface_keys():
    """Every tt("...") in the interface: {text: [file, ...]}."""
    keys = {}
    for path in sorted(glob.glob(os.path.join(STATIC, "*.js"))):
        code = read(path)
        if os.path.basename(path) == "i18n.js":
            continue
        for call in re.finditer(r"\btt\(\s*(%s)?" % STRING, code):
            if not call.group(1):
                raise AssertionError("%s: tt() needs a fixed text, found: %s" % (os.path.basename(path), code[call.start():call.start() + 60]))
            keys.setdefault(json.loads(call.group(1)), []).append(os.path.basename(path))
    return keys


def dictionary(path):
    entries, twice = {}, []
    for line in read(path).split("\n"):
        m = re.match(r"  (%s): (%s),?$" % (STRING, STRING), line)
        if m:
            key = json.loads(m.group(1))
            if key in entries:
                twice.append(key)
            entries[key] = json.loads(m.group(2))
    return entries, twice


def python_texts():
    texts = set()
    for name in PYTHON:
        for node in ast.walk(ast.parse(read(os.path.join(ROOT, name)))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                texts.add(node.value)
                texts.update(node.value.split("\n"))
                texts.add(node.value.strip())
    return texts


def fixed(node):
    """The fixed texts of a message: the template of "..." % x, the beginning of "..." + x, both sides of a condition."""
    if isinstance(node, ast.Constant):
        return [node.value] if isinstance(node.value, str) else []
    if isinstance(node, ast.BinOp):
        return fixed(node.left)
    return fixed(node.body) + fixed(node.orelse) if isinstance(node, ast.IfExp) else []


def messages():
    """Every error and hint that can end up in the interface: [(text, place), ...]."""
    is_text = lambda node, value: isinstance(node, ast.Constant) and node.value == value
    for name in PYTHON:
        for n in ast.walk(ast.parse(read(os.path.join(ROOT, name)))):
            found = []
            if isinstance(n, ast.Call):
                found = (n.args[:1] if getattr(n.func, "id", "") in ("die", "ValueError", "RuntimeError") else []) + [k.value for k in n.keywords if k.arg in ("error", "hint")]
            elif isinstance(n, ast.Dict):
                found = [v for k, v in zip(n.keys, n.values) if is_text(k, "error")]
            elif isinstance(n, ast.Assign) and any(isinstance(t, ast.Subscript) and is_text(t.slice, "error") for t in n.targets):
                found = [n.value]
            for text in (t for v in found for t in fixed(v)):
                if len(re.findall("[A-Za-z]{2,}", SPEC.sub("", text))) > 1:
                    yield text, "%s:%d" % (name, n.lineno)


class Translations(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        self.keys = interface_keys()
        self.files = sorted(glob.glob(os.path.join(STATIC, "i18n", "*.js")))
        self.assertTrue(self.files)

    def each(self):
        for path in self.files:
            entries, twice = dictionary(path)
            yield os.path.basename(path), entries, twice

    def test_complete(self):
        for name, entries, twice in self.each():
            self.assertEqual([], twice, "%s: entries that appear twice" % name)
            self.assertEqual([], sorted(k for k in self.keys if k not in entries), "%s: texts without a translation" % name)

    def test_messages(self):
        found = list(messages())
        self.assertGreater(len(found), 200)
        for name, entries, _ in self.each():
            self.assertEqual([], [(place, text) for text, place in found if text not in entries], "%s: messages without a translation" % name)

    @unittest.skipUnless(shutil.which("node"), "node is missing")
    def test_say(self):
        """Messages arrive with their values filled in: say() finds the template, the beginning of a message, every single line, and leaves the rest alone."""
        want = {"Video not found: a b.mp4": "Video nicht gefunden: a b.mp4",
                "Section 2 of 3 (frames 96 to 192): seed 42, 2 reference images": "Abschnitt 2 von 3 (Bilder 96 bis 192): Seed 42, 2 Referenzbilder",
                "Execution failed: VAEDecode: shapes do not fit (RuntimeError)": "Ausf\u00fchrung fehlgeschlagen: VAEDecode: shapes do not fit (RuntimeError)",
                "Loop: 120 frames (5.00 s), jump at the seam 3.4, usual within the video 2.8\nCanceled": "Schleife: 120 Bilder (5,00 s), Sprung an der Naht 3,4, im Video \u00fcblich 2,8\nAbgebrochen",
                "100% something else: 5.00": "100% something else: 5.00"}
        code = "const I18N = {}, window = {I18N}, navigator = {languages: ['de-DE']}, localStorage = {getItem: () => null}, document = {documentElement: {}};\n%s\n%s\nconsole.log(JSON.stringify(%s.map(say)));" % (
            read(os.path.join(STATIC, "i18n", "de.js")), read(os.path.join(STATIC, "i18n.js")), json.dumps(list(want)))
        r = subprocess.run(["node", "-"], input=code, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        self.assertEqual(json.loads(r.stdout), list(want.values()))

    def test_placeholders(self):
        for name, entries, _ in self.each():
            wrong = []
            for key, text in entries.items():
                if key in self.keys:
                    want, got = set(re.findall(r"\{\d\}", key)), set(re.findall(r"\{\d\}", text))
                else:
                    want, got = [m.group(1) for m in SPEC.finditer(key)], [m.group(1) for m in SPEC.finditer(text)]
                if want != got:
                    wrong.append((key, text))
            self.assertEqual([], wrong, "%s: placeholders differ" % name)

    def test_no_leftovers(self):
        texts = python_texts()
        for name, entries, _ in self.each():
            self.assertEqual([], [k for k in entries if k not in self.keys and k not in texts], "%s: entries nobody uses anymore" % name)

    def test_no_dashes(self):
        """House style: no em or en dashes in texts people read."""
        found = [k for k in self.keys if "\u2014" in k or "\u2013" in k]
        for _, entries, _ in self.each():
            found += [v for v in entries.values() if "\u2014" in v or "\u2013" in v]
        self.assertEqual([], found)


if __name__ == "__main__":
    unittest.main()
