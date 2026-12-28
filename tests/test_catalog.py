"""The catalog fits together and fits the code: every file name in suprfox.py can be downloaded, every pack is complete."""
import json, os, re, sys, unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [REPO, os.path.join(REPO, "skills", "suprfox", "scripts")]
from installer import comfy, models
import suprfox as cli

# Named in the code because it works as well if somebody has it, but no pack downloads it. Other precisions of a model in the catalog are fine anyway.
ALTERNATIVES = re.compile(r"""
    ^Z-Image-Turbo-Fun-Controlnet-Union(-2\.1(-lite)?(-260[12])?(-8steps)?)?\.safetensors$    # larger and older versions of the ControlNet
    |^minimax_h3_fun_controlnet_union_pruned_int8_convrot|^minimax_music3_text_encoder_bf16|^moge_2_
    |^qwen3\.8_27b_|^qwen3_asr_0\.6b_|^moge_3_vitl_                                    # larger or smaller sizes of the same model
    |CrossView-Prompt                                                                # not selectable, see VEDIT_OPS
""", re.X)


def stem(name):
    return cli.PRECISION.sub("", name.lower())


def strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for k, v in x.items():
            yield from strings(k)
            yield from strings(v)
    elif isinstance(x, (list, tuple, set)):
        for v in x:
            yield from strings(v)


class Catalog(unittest.TestCase):
    def test_every_entry_is_complete(self):
        used = set()
        for name, p in models.PACKS.items():
            with self.subTest(pack=name):
                self.assertIn(p["min_tier"], models.CAT["tiers"])
                self.assertTrue(p["title"] and p["use"] and p["files"])
                for r in p.get("requires", []):
                    self.assertIn(r, models.PACKS)
                for n in p.get("nodes", []):
                    self.assertIn(n, comfy.SW["node_packs"])
                if p.get("post"):
                    self.assertIn(p["post"], comfy.POST)
                for t in models.CAT["tiers"]:
                    used.update(models.files_of([name], t))
        self.assertEqual(sorted(used), sorted(models.FILES), "every file belongs to a pack and every file of a pack is described")
        for f, e in models.FILES.items():
            with self.subTest(file=f):
                self.assertGreater(e["size"], 0)
                self.assertIn(models.license_of(f), models.LICENSES)
                url, _ = models.urls(f)
                self.assertTrue(url.startswith("https://"))
                if "repo" in e:
                    self.assertRegex(models.REPOS[e["repo"]]["rev"], r"^[0-9a-f]{40}$")
                if not f.endswith((".json", ".txt", ".jinja", ".model", ".py")):
                    self.assertRegex(e.get("sha256", ""), r"^[0-9a-f]{64}$")

    def test_bundles_never_contain_what_needs_a_decision(self):
        for b, packs in models.BUNDLES.items():
            for p in models.expand([b]):
                with self.subTest(bundle=b, pack=p):
                    self.assertFalse(models.PACKS[p].get("adult"))
                    if not b.startswith("h3"):
                        excluded = [l for l in models.terms([p], 32) if models.LICENSES[l].get("excluded")]
                        self.assertFalse(excluded, "license that excludes regions")

    def test_a_license_that_excludes_regions_has_a_notice(self):
        """The installer needs it for the question "Install anyway?", and the pages for agents and users have to offer the same choice."""
        pages = []
        for name in ("AGENTS.md", os.path.join("docs", "models.md")):
            with open(os.path.join(REPO, name), encoding="utf-8") as f:
                pages.append(f.read())
        for k, l in models.LICENSES.items():
            with self.subTest(license=k):
                self.assertEqual(bool(l.get("excluded")), "notice" in l)
                if "notice" in l:
                    self.assertTrue(l.get("confirm"), "nothing of it is installed without a question")
                    n = models.NOTICES[l["notice"]]
                    for page in pages:
                        self.assertIn("# %s: install anyway?\n" % n["title"], page)
                    for link in re.findall(r"https://\S+", " ".join(n["text"])):
                        self.assertIn(link, pages[1])

    def test_the_notice_of_drama_3_is_on_display(self):
        """Its license wants these words where people can see them: below the button in the Speech tab."""
        for path in (("README.md",), ("server", "static", "app.js")):
            with open(os.path.join(REPO, *path), encoding="utf-8") as f:
                self.assertIn("Built with Fish Audio", f.read())

    def test_the_link_to_ace_music_is_on_display(self):
        """Its license wants it where music is made, in the README, and in the help and the manual of the command line."""
        for path in ("README.md", "server/static/app.js", "skills/suprfox/scripts/suprfox.py", "skills/suprfox/references/music.md"):
            with open(os.path.join(REPO, path), encoding="utf-8") as f:
                self.assertIn("https://acemusic.ai", f.read())

    def test_every_model_in_the_code_can_be_downloaded(self):
        tables = [v for k, v in vars(cli).items() if k.isupper() and isinstance(v, (str, dict, list, tuple))]
        have = {f.rsplit("/", 1)[-1] for f in models.FILES} | {"ministral-3-3b-abliterated.safetensors", "ernie-image-prompt-enhancer-abliterated.safetensors"}
        lost = sorted({s for s in strings(tables) if re.search(r"^[\w.\-]+\.(safetensors|ckpt|pt|pth)$", s)} - have)
        known = {stem(h) for h in have}
        self.assertEqual([s for s in lost if not ALTERNATIVES.search(s) and stem(s) not in known], [])

    def test_workflows_use_known_models(self):
        folder = os.path.join(REPO, "skills", "suprfox", "workflows")
        have = {f.rsplit("/", 1)[-1] for f in models.FILES}
        for n in os.listdir(folder):
            if n.endswith(".json"):
                with open(os.path.join(folder, n), encoding="utf-8") as f:
                    for s in strings(json.load(f)):
                        if s.endswith(".safetensors"):
                            self.assertIn(s, have, n)

    def test_software(self):
        sw = comfy.SW
        self.assertRegex(sw["comfyui"]["commit"], r"^[0-9a-f]{40}$")
        for n, p in sw["node_packs"].items():
            with self.subTest(pack=n):
                self.assertRegex(p["commit"], r"^[0-9a-f]{40}$")
                self.assertTrue(p["license"] and p["provides"] and p["repo"].startswith("https://github.com/"))
        with open(os.path.join(REPO, "tests", "fixtures", "nodes.json"), encoding="utf-8") as f:
            nodes = json.load(f)
        for n, p in sw["node_packs"].items():
            self.assertTrue({k for k, v in nodes.items() if v["pack"] == n} & set(p["provides"]), "%s provides none of the nodes in the fixture" % n)

    def test_matplotlib_comes_along(self):
        """Without matplotlib, colour-science leaves an empty placeholder in its place. diffusers trips over it ("matplotlib.__spec__ is not set"), and with it
        every node pack that is loaded afterwards. ReCamMaster in ComfyUI-WanVideoWrapper imports it too."""
        for n, p in comfy.SW["node_packs"].items():
            have = {re.split("[=<>~]", x)[0] for x in p["pip"]}
            if "colour-science" in have or n == "ComfyUI-WanVideoWrapper":
                self.assertIn("matplotlib", have, n)


if __name__ == "__main__":
    unittest.main()
