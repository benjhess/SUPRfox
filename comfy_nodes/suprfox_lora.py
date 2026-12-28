"""LoRA training for SUPRfox: two small helper nodes around the training nodes that ComfyUI ships with.

The actual training is done by ComfyUI's MakeTrainingDataset, ResolutionBucket and TrainLoraNode. This only holds what is missing there:
- SuprfoxLoraDataset loads the training images from the input folder, brings each one to one of a few fixed sizes
  (same area, matching aspect ratio, center crop) and outputs images and captions as lists.
- SuprfoxSaveLoRA stores the result under models/loras/suprfox/<name>.safetensors (an existing one becomes a .bak file),
  writes origin and settings into the file and reports back the loss history.
- fix_training_latents brings the training images to the scale the model works with. ComfyUI 0.49's training node
  skips that in bucket mode (see there). SuprfoxTrainScaleFix signals to the outside that the fix is loaded.
"""
import json
import math
import os
import re

import numpy as np
import torch

import folder_paths

FOLDER = "suprfox"
RESUME = "_resume"


def buckets(megapixels, multiple):
    """Fixed image sizes of equal area for aspect ratios from 1:2 to 2:1."""
    area = megapixels * 1024 * 1024
    out = set()
    for ratio in (0.5, 0.5625, 0.667, 0.75, 0.8, 1.0, 1.25, 1.333, 1.5, 1.778, 2.0):
        w = max(multiple, round(math.sqrt(area * ratio) / multiple) * multiple)
        h = max(multiple, round(math.sqrt(area / ratio) / multiple) * multiple)
        out.add((w, h))
    return sorted(out)


class SuprfoxLoraDataset:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "items": ("STRING", {"multiline": True, "default": "[]", "tooltip": "JSON list: [{\"file\": \"name in the input folder\", \"caption\": \"...\"}]"}),
            "megapixels": ("FLOAT", {"default": 1.0, "min": 0.1, "max": 4.0, "step": 0.05}),
            "multiple": ("INT", {"default": 32, "min": 8, "max": 128, "step": 8}),
            "flip": ("BOOLEAN", {"default": False, "tooltip": "Also use a mirrored copy of each image"}),
        }}

    RETURN_TYPES = ("IMAGE", "STRING")
    RETURN_NAMES = ("images", "texts")
    OUTPUT_IS_LIST = (True, True)
    FUNCTION = "run"
    CATEGORY = "SUPRfox"

    def run(self, items, megapixels, multiple, flip):
        from PIL import Image, ImageOps
        rows = json.loads(items)
        if not rows:
            raise ValueError("No training images given.")
        fix_training_latents()   # second chance, in case it was not yet possible when the node was loaded
        sizes = buckets(megapixels, multiple)
        root = folder_paths.get_input_directory()
        images, texts = [], []
        for row in rows:
            path = os.path.realpath(os.path.join(root, row["file"]))
            if os.path.commonpath([path, os.path.realpath(root)]) != os.path.realpath(root) or not os.path.isfile(path):
                raise ValueError("Training image not found: %s" % row["file"])
            img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
            ratio = img.width / img.height
            w, h = min(sizes, key=lambda s: abs(math.log((s[0] / s[1]) / ratio)))
            img = ImageOps.fit(img, (w, h), Image.Resampling.LANCZOS, centering=(0.5, 0.4))
            variants = [img] + ([ImageOps.mirror(img)] if flip else [])
            for v in variants:
                images.append(torch.from_numpy(np.asarray(v).astype(np.float32) / 255.0)[None,])
                texts.append(str(row.get("caption") or "").strip())
        return (images, texts)


def train_globals():
    """Namespace of the module from which ComfyUI actually runs its training node (nodes_train.py, loaded by ComfyUI via file path)."""
    try:
        import nodes
        cls = nodes.NODE_CLASS_MAPPINGS.get("TrainLoraNode")
        fn = getattr(cls.execute, "__func__", cls.execute)
        return fn.__globals__
    except Exception:
        return None


def fix_training_latents():
    """Fixes a bug in ComfyUI 0.49's training node: the training images go into training unscaled.

    Background: VAE.encode returns raw latents. During normal inference the sampler brings them to the model's
    scale with process_latent_in (Z-Image: (x - 0.1159) * 0.3611). In bucket mode and with mixed image sizes, TrainLoraNode does that
    only with a placeholder, the real training latents go in raw. The model then learns images with 2.8 times the amplitude,
    and the LoRA makes results harsh, oversharpened and grainy. With formats without scaling
    (Flux2, so MOSS) it goes unnoticed.

    The fix hooks in before TrainSampler.sample and scales once there. So it applies to every caller, including
    older copies of suprfox.py and workflows from the ComfyUI web UI. If ComfyUI fixes the bug itself (process_latent_in
    then shows up in nodes_train.py), it stays off. Returns: 'active', 'comfyui' (no longer needed) or 'missing'.
    """
    g = train_globals()
    sampler = (g or {}).get("TrainSampler")
    if sampler is None:
        return "missing"
    if getattr(sampler, "_suprfox_scaled", False):
        return "active"
    try:
        if "process_latent_in" in open(g["__file__"], encoding="utf-8").read():
            return "comfyui"
    except Exception:
        return "missing"
    original = sampler.sample

    def sample(self, model_wrap, *args, **kwargs):
        if not getattr(self, "_suprfox_done", False):
            process = model_wrap.inner_model.process_latent_in

            def scale(t):   # compute in fp32, otherwise bf16 already rounds during scaling
                return process(t.float()).to(t.dtype)
            if self.bucket_latents is not None:
                self.bucket_latents = [scale(t) for t in self.bucket_latents]
            if self.real_dataset is not None:
                self.real_dataset = [scale(t) for t in self.real_dataset]
            self._suprfox_done = True
        return original(self, model_wrap, *args, **kwargs)

    sampler.sample = sample
    sampler._suprfox_scaled = True
    print("[SUPRfox] Training latents are scaled before LoRA training (working around a bug in TrainLoraNode).")
    return "active"


class SuprfoxTrainScaleFix:
    """Signals to the outside that the training latent fix is loaded (suprfox.py asks for it) and reports its status."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {}}

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("stand",)
    FUNCTION = "run"
    CATEGORY = "SUPRfox"

    def run(self):
        return (fix_training_latents(),)


class SuprfoxSaveLoRA:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "lora": ("LORA_MODEL",),
            "name": ("STRING", {"default": "mein_lora"}),
            "meta": ("STRING", {"multiline": True, "default": "{}", "tooltip": "JSON with origin and settings, ends up in the file"}),
        }, "optional": {"loss": ("LOSS_MAP",), "steps": ("INT", {"forceInput": True})}}

    RETURN_TYPES = ()
    OUTPUT_NODE = True
    FUNCTION = "run"
    CATEGORY = "SUPRfox"

    def run(self, lora, name, meta, loss=None, steps=None):
        import safetensors.torch
        name = re.sub(r"[^A-Za-z0-9_-]+", "_", name).strip("_") or "lora"
        folder = os.path.join(folder_paths.get_folder_paths("loras")[0], FOLDER)
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, name + ".safetensors")
        if os.path.isfile(path):
            os.replace(path, path + ".bak")
        values = [float(v) for v in (loss or {}).get("loss", [])]
        info = dict(json.loads(meta or "{}"), steps=int(steps or len(values)))
        info.setdefault("latents", fix_training_latents())   # 'active' or 'comfyui': training images scaled correctly
        safetensors.torch.save_file(lora, path, metadata={"suprfox": json.dumps(info, ensure_ascii=False)})
        # To continue training, the training node reads the previous step count from the file name ('..._800_steps_...'),
        # hence a second name for the same file (hard link, takes no space). Older names of this LoRA are dropped.
        more = os.path.join(folder, RESUME)
        try:
            os.makedirs(more, exist_ok=True)
            for old in os.listdir(more):
                if re.fullmatch(re.escape(name) + r"_\d+_steps_\.safetensors", old):
                    os.remove(os.path.join(more, old))
            os.link(path, os.path.join(more, "%s_%d_steps_.safetensors" % (name, info["steps"])))
        except OSError as e:
            print("[SUPRfox] Could not create the name for continued training: %s" % e)
        # condense the history to at most 200 points for display
        curve = []
        if values:
            n = max(1, len(values) // 200)
            curve = [round(sum(values[i:i + n]) / len(values[i:i + n]), 5) for i in range(0, len(values), n)]
        tail = values[-max(1, len(values) // 10):]
        report = {"file": FOLDER + "/" + name + ".safetensors", "steps": info["steps"], "loss": curve, "latents": info["latents"],
                  "final_loss": round(sum(tail) / len(tail), 5) if tail else None, "bytes": os.path.getsize(path)}
        return {"ui": {"suprfox_lora": [report]}}


NODE_CLASS_MAPPINGS = {"SuprfoxLoraDataset": SuprfoxLoraDataset, "SuprfoxSaveLoRA": SuprfoxSaveLoRA,
                       "SuprfoxTrainScaleFix": SuprfoxTrainScaleFix}
NODE_DISPLAY_NAME_MAPPINGS = {"SuprfoxLoraDataset": "LoRA training images (SUPRfox)", "SuprfoxSaveLoRA": "Save LoRA (SUPRfox)",
                              "SuprfoxTrainScaleFix": "Latent fix status (SUPRfox)"}

try:
    fix_training_latents()
except Exception as e:   # the node should still load if ComfyUI restructures the training node
    print("[SUPRfox] Training latent fix not applied: %s" % e)
