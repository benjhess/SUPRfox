#!/usr/bin/env python3
"""Maintenance: writes tests/fixtures/nodes.json, the descriptions of all ComfyUI nodes that SUPRfox uses.

    python3 tools/node_fixture.py [http://127.0.0.1:8188 | object_info.json]

The tests simulate ComfyUI with this file. Run it after a new version of ComfyUI or of a node pack, on a machine that has all node packs.
Names of models and of files in the input folder do not get into the fixture: lists of files are replaced by a marker for their folder.
"""
import json, os, re, sys, urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILE = re.compile(r"\.(safetensors|ckpt|pt|pth|gguf|sft|bin|npz|png|jpe?g|webp|mp4|mov|webm|mkv|wav|mp3|flac|ogg|opus|m4a)$", re.I)
INPUT = {"LoadImage", "LoadImageMask", "LoadVideo", "LoadAudio", "Drama3LoadReferenceAudio"}
FOLDER = {"CheckpointLoaderSimple": "checkpoints", "VAELoader": "vae", "LoraLoader": "loras", "CLIPLoader": "text_encoders", "UNETLoader": "diffusion_models",
          "CLIPVisionLoader": "clip_vision", "LoraLoaderModelOnly": "loras", "UpscaleModelLoader": "upscale_models", "TrainLoraNode": "loras",
          "LatentUpscaleModelLoader": "latent_upscale_models", "ModelPatchLoader": "model_patches", "AudioEncoderLoader": "audio_encoders",
          "LoadBackgroundRemovalModel": "background_removal", "FrameInterpolationModelLoader": "frame_interpolation", "OpticalFlowLoader": "optical_flow",
          "LoadMoGeModel": "geometry_estimation", "Drama3Loader": "diffusion_models", "Drama3CodecLoader": "vae", "Qwen3ASRLoader": "asr",
          "LTXICLoRALoaderModelOnly": "loras", "MMAudioModelLoader": "mmaudio", "MMAudioFeatureUtilsLoader": "mmaudio", "WanVideoModelLoader": "diffusion_models",
          "WanVideoVAELoader": "vae", "WanVideoLoraSelect": "loras", "MultiTalkModelLoader": "diffusion_models", "Wav2VecModelLoader": "wav2vec2",
          "SuprfoxGLMImage": "diffusers"}
DROP = ("tooltip", "display_name", "image_upload", "video_upload", "audio_upload", "image_folder", "control_after_generate", "dynamicPrompts", "remote", "display")


def clean(value):
    """Removes texts for the interface, keeps everything that decides whether a graph is valid."""
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items() if k not in DROP}
    return [clean(v) for v in value] if isinstance(value, list) else value


def source_texts():
    for base, dirs, names in os.walk(REPO):
        if base == REPO:       # the installation may be in the same folder, it does not count
            dirs[:] = [d for d in dirs if d not in (".git", "tests", "ComfyUI", "venv", "data", "logs")]
        for n in names:
            if n.endswith((".py", ".json")) and "catalog" not in base:
                with open(os.path.join(base, n), encoding="utf-8") as f:
                    yield f.read()


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8188"
    if src.startswith("http"):
        with urllib.request.urlopen(src.rstrip("/") + "/object_info", timeout=60) as r:
            info = json.load(r)
    else:
        with open(src, encoding="utf-8") as f:
            info = json.load(f)
    text = "\n".join(source_texts())
    nodes = {}
    for name in sorted(info):
        if '"%s"' % name not in text:
            continue
        d, inputs = info[name], {}
        for group in ("required", "optional"):
            for field, spec in (d["input"].get(group) or {}).items():
                spec = clean(spec)
                plain = isinstance(spec[0], list)
                items = spec[0] if plain else spec[1].get("options") if len(spec) > 1 and isinstance(spec[1], dict) else None
                if isinstance(items, list) and any(isinstance(x, str) and FILE.search(x) for x in items) or (name == "SuprfoxGLMImage" and field == "model"):
                    if name not in INPUT and name not in FOLDER:
                        sys.exit("%s.%s lists files, add the node to FOLDER in this script" % (name, field))
                    marker = ["$input" if name in INPUT else "$" + FOLDER[name]]
                    if len(spec) > 1 and isinstance(spec[1], dict):
                        spec[1].pop("default", None)
                    if plain:
                        spec[0] = marker
                    else:
                        spec[1]["options"] = marker
                inputs.setdefault(group, {})[field] = spec
        module = d.get("python_module", "")
        pack = module.split(".")[1] if module.startswith("custom_nodes.") else "core"
        nodes[name] = {"input": inputs, "output": clean(d.get("output", [])), "output_node": bool(d.get("output_node")),
                       "pack": "suprfox" if name.startswith("Suprfox") else pack}
    dest = os.path.join(REPO, "tests", "fixtures", "nodes.json")
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest, "w", encoding="utf-8") as f:
        f.write("{\n" + ",\n".join("%s: %s" % (json.dumps(k), json.dumps(v, sort_keys=True)) for k, v in nodes.items()) + "\n}\n")
    print("%d nodes -> %s" % (len(nodes), dest))


if __name__ == "__main__":
    main()
