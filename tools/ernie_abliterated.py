"""Builds the text encoders for the pack ernie-uncensored. "manage.py models add ernie-uncensored" calls it with ComfyUI's Python.

ponpoke/ERNIE-Image-Abliterated ships text encoder and prompt enhancer in the transformers format: the same tensor names as the ComfyUI files,
but without the tokenizer (tekken_model) and without the vision part. This script takes the ComfyUI file, replaces the weights of the language
model with the abliterated ones and saves the result under a new name.

Usage:  python ernie_abliterated.py MODELS_FOLDER     (reads text_encoders/build/, writes text_encoders/)
"""
import os
import sys

from safetensors import safe_open
from safetensors.torch import save_file

PAIRS = (("ministral-3-3b.safetensors", "ernie_abliterated_te.safetensors", "ministral-3-3b-abliterated.safetensors"),
         ("ernie-image-prompt-enhancer.safetensors", "ernie_abliterated_pe.safetensors", "ernie-image-prompt-enhancer-abliterated.safetensors"))


def main():
    folder = os.path.join(sys.argv[1], "text_encoders")
    for original, new, target in PAIRS:
        dest = os.path.join(folder, target)
        if os.path.isfile(dest):
            print("%s: already there" % target)
            continue
        tensors, changed = {}, 0
        with safe_open(os.path.join(folder, original), "pt") as f:
            meta = f.metadata()
            for k in f.keys():
                tensors[k] = f.get_tensor(k)
        with safe_open(os.path.join(folder, "build", new), "pt") as f:
            for k in f.keys():
                t = f.get_tensor(k)
                if k not in tensors:
                    sys.exit("ERROR: %s is not part of %s" % (k, original))
                if t.shape != tensors[k].shape:
                    sys.exit("ERROR: %s has another shape: %s instead of %s" % (k, tuple(t.shape), tuple(tensors[k].shape)))
                tensors[k] = t.to(tensors[k].dtype).contiguous()
                changed += 1
        save_file(tensors, dest + ".tmp", metadata=meta)
        os.replace(dest + ".tmp", dest)
        print("%s: done, %d of %d tensors replaced" % (target, changed, len(tensors)))


if __name__ == "__main__":
    main()
