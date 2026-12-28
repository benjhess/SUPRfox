"""GLM-Image (zai-org) as a ComfyUI node, for SUPRfox and suprfox.py.

ComfyUI does not support GLM-Image out of the box. This node calls the official diffusers pipeline (GlmImagePipeline),
which already ships with ComfyUI's Python environment. The weights are a diffusers folder under models/diffusers/GLM-Image
(from huggingface.co/zai-org/GLM-Image, MIT). Together they are 33 GB, more than most graphics
cards can hold at once. So the model runs in two stages, with everything unloaded again in between:
stage 1 loads only the language part (19 GB) and lets it write the image tokens, stage 2 loads image model, text encoder and VAE
(15 GB) and computes the image from them. So every run reloads both parts from disk.
"""
import gc
import glob
import json
import os
import sys

import numpy as np
import torch

import comfy.model_management as mm
import comfy.utils
import folder_paths

ROOT = os.path.join(folder_paths.models_dir, "diffusers")
PARTS = ("text_encoder", "transformer", "vae", "vision_language_encoder")


def complete(folder):
    """Offer only fully downloaded folders (no .part leftovers, all shards of the split weights present)."""
    if not os.path.isfile(os.path.join(folder, "model_index.json")):
        return False
    for part in PARTS:
        d = os.path.join(folder, part)
        if not os.path.isdir(d) or glob.glob(os.path.join(d, "*.part")):
            return False
        index = glob.glob(os.path.join(d, "*.safetensors.index.json"))
        if index:
            try:
                need = set(json.load(open(index[0], encoding="utf-8"))["weight_map"].values())
            except Exception:
                return False
            if any(not os.path.isfile(os.path.join(d, n)) for n in need):
                return False
        elif not glob.glob(os.path.join(d, "*.safetensors")):
            return False
    return True


def models():
    if not os.path.isdir(ROOT):
        return []
    return sorted(n for n in os.listdir(ROOT) if complete(os.path.join(ROOT, n)))


def free(pipe=None):
    if pipe is not None:
        try:
            pipe.to("cpu")
        except Exception:
            pass
    del pipe
    gc.collect()
    mm.soft_empty_cache()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


def pipeline_class():
    """Imports the pipeline. ComfyUI sometimes has an empty placeholder for matplotlib in sys.modules (without __spec__),
    on which the diffusers package lookup fails ('matplotlib.__spec__ is not set'). The placeholder is briefly set aside for the import."""
    held = {}
    for name, mod in list(sys.modules.items()):
        if name.split(".")[0] in ("matplotlib",) and getattr(mod, "__spec__", None) is None:
            held[name] = sys.modules.pop(name)
    try:
        from diffusers.pipelines.glm_image import GlmImagePipeline
    finally:
        for name, mod in held.items():
            sys.modules.setdefault(name, mod)
    return GlmImagePipeline


def patch_encoder(vle):
    """Compensates for a version difference: transformers already delivers the image features per reference as [C, h, w],
    but the diffusers pipeline still concatenates them as before as a flat list [patches, C] (error 'expected input ... to have
    1536 channels'). Here they are flattened for the pipeline and reshaped again before quantization."""
    feats, toks = vle.get_image_features, vle.get_image_tokens

    def features(*args, **kw):
        out = feats(*args, **kw)
        # Only the pipeline's call (two positional values) gets the flat form. generate() calls the same function
        # with keyword values and passes the result on internally, there it has to stay as it is.
        if len(args) != 2 or kw:
            return out
        po = out.pooler_output
        if isinstance(po, (list, tuple)) and po and all(torch.is_tensor(e) and e.dim() == 3 for e in po):
            out.pooler_output = [e.flatten(1).transpose(0, 1) for e in po]
        return out

    def tokens(hidden_states, image_grid_thw=None):
        if torch.is_tensor(hidden_states) and hidden_states.dim() == 2 and image_grid_thw is not None:
            parts = torch.split(hidden_states, image_grid_thw.prod(-1).tolist())
            hidden_states = [x.transpose(0, 1).reshape(-1, int(g[1]), int(g[2])).contiguous() for x, g in zip(parts, image_grid_thw)]
        return toks(hidden_states, image_grid_thw)

    vle.get_image_features, vle.get_image_tokens = features, tokens


def load(name, **without):
    """Loads the pipeline without the named parts (e.g. transformer=None) directly onto the GPU."""
    GlmImagePipeline = pipeline_class()
    pipe = GlmImagePipeline.from_pretrained(os.path.join(ROOT, name), torch_dtype=torch.bfloat16, local_files_only=True, **without)
    pipe.set_progress_bar_config(disable=True)
    return pipe.to(mm.get_torch_device())


class SuprfoxGLMImage:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "model": (models(), {"tooltip": "Folder under models/diffusers with the GLM-Image weights"}),
                "prompt": ("STRING", {"multiline": True, "default": ""}),
                "width": ("INT", {"default": 1152, "min": 512, "max": 2048, "step": 32}),
                "height": ("INT", {"default": 1024, "min": 512, "max": 2048, "step": 32}),
                "steps": ("INT", {"default": 50, "min": 1, "max": 200}),
                "guidance": ("FLOAT", {"default": 1.5, "min": 1.0, "max": 10.0, "step": 0.1}),
                "seed": ("INT", {"default": 0, "min": 0, "max": 0xffffffffffffffff}),
                "batch_size": ("INT", {"default": 1, "min": 1, "max": 8}),
            },
            "optional": {"image_1": ("IMAGE",), "image_2": ("IMAGE",), "image_3": ("IMAGE",), "image_4": ("IMAGE",)},
        }

    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "run"
    CATEGORY = "SUPRfox"

    def run(self, model, prompt, width, height, steps, guidance, seed, batch_size,
            image_1=None, image_2=None, image_3=None, image_4=None, **_):
        from PIL import Image
        width, height = int(width) // 32 * 32, int(height) // 32 * 32
        mm.unload_all_models()
        mm.soft_empty_cache()
        refs = []
        for t in (image_1, image_2, image_3, image_4):
            if t is not None:
                refs.append(Image.fromarray((t[0].cpu().numpy() * 255.0).clip(0, 255).astype(np.uint8)).convert("RGB"))
        dev = mm.get_torch_device()
        gens = [torch.Generator(device="cpu").manual_seed((seed + n) % (2 ** 63)) for n in range(batch_size)]
        total = steps * batch_size
        bar = comfy.utils.ProgressBar(total + batch_size)

        # stage 1: the language part writes the image tokens (without image model, text encoder and VAE)
        priors = []
        pipe = load(model, transformer=None, text_encoder=None, vae=None)
        if refs:
            patch_encoder(pipe.vision_language_encoder)
        try:
            for n in range(batch_size):
                mm.throw_exception_if_processing_interrupted()
                with torch.inference_mode():
                    ids, img_ids, grid = pipe.generate_prior_tokens(prompt=prompt, height=height, width=width,
                                                                    image=[refs] if refs else None, device=dev, generator=gens[n])
                cpu = lambda v: None if v is None else [x.to("cpu") for x in v]
                priors.append((ids.to("cpu"), cpu(img_ids), cpu(grid)))
                bar.update_absolute(n + 1, total + batch_size)
        finally:
            free(pipe)
            pipe = None

        # stage 2: image model, text encoder and VAE compute the image from the tokens
        out = []
        pipe = load(model, vision_language_encoder=None)
        try:
            for n in range(batch_size):
                def step(p, i, t, kw, n=n):
                    mm.throw_exception_if_processing_interrupted()
                    bar.update_absolute(batch_size + n * steps + i + 1, total + batch_size)
                    return kw

                ids, img_ids, grid = priors[n]
                gpu = lambda v: None if v is None else [x.to(dev) for x in v]
                kw = dict(prompt=prompt, height=height, width=width, num_inference_steps=steps, guidance_scale=guidance,
                          generator=gens[n], callback_on_step_end=step, prior_token_ids=ids.to(dev))
                if refs:
                    kw.update(image=refs, prior_token_image_ids=gpu(img_ids), source_image_grid_thw=gpu(grid))
                with torch.inference_mode():
                    img = pipe(**kw).images[0]
                out.append(torch.from_numpy(np.asarray(img.convert("RGB")).astype(np.float32) / 255.0))
        finally:
            free(pipe)
            pipe = None
        return (torch.stack(out),)


NODE_CLASS_MAPPINGS = {"SuprfoxGLMImage": SuprfoxGLMImage}
NODE_DISPLAY_NAME_MAPPINGS = {"SuprfoxGLMImage": "GLM-Image (SUPRfox)"}
