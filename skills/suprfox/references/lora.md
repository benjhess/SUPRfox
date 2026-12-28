# Training a LoRA

`suprfox.py` stands for `python3 scripts/suprfox.py` with the path to this skill. Times were measured on an RTX 5090.

**Try reference images first.** For one person, product or place, `edit --ref` with `klein` or `qwen` works at once and usually looks better (`images.md`), and a start image carries it into a video. A LoRA pays off for a style or a subject that is needed in hundreds of pictures.

Trainable are `zimage` (0.85 s per step at 0.5 MP, needs about 9 GB of VRAM at 1 MP) and `moss` (1.5 s per step, the cleanest results). The other families do not work: they are quantized, use operations without a backward pass, or need more than 32 GB. The script says which reason applies.

## Steps

```bash
suprfox.py caption photos/*.jpg --kind object --trigger "zorb lamp"      # prints CAPTIONS [...] and writes nothing
suprfox.py lora-train photos/ --name zorb --model zimage --trigger "zorb lamp" --steps 800 --mp 0.5
suprfox.py image "a zorb lamp on a wooden desk in a dark study" --model zimage-turbo --lora zorb:0.9
```

1. **Pictures:** 10 to 25 good ones, different in background, light, distance and angle. No duplicates, no other people, no text. What is the same in all of them gets learned.
2. **Captions:** a text file with the name of each picture (`photo1.jpg`, `photo1.txt`), or one JSON file with `[{"file": "...", "caption": "..."}]`. `caption` writes them with a local language model (pack `rewrite`). It describes everything except what the LoRA is to learn, that belongs to the trigger word. `--kind` is `person`, `object` or `style`. Read them before you train.
3. **Trigger:** an unusual word or two that the model does not know yet.
4. **Training:** 800 to 1500 steps. 12 pictures with 800 steps at 0.5 MP took 12 minutes with `zimage`. The loss jumps between 0.5 and 3 and says little, judge a test picture.
5. **Using it:** `--lora NAME:STRENGTH` on every model of the family. Repeatable, 0.7 to 1 is normal. `loras` lists what is installed.

## Good to know

- The learning rate is 0.002, about ten times the usual value, because ComfyUI's training node fixes alpha at 1.
- `--resume` continues the LoRA with the same name. Without it training starts over, the old file is kept as `.bak`.
- Grainy, harsh pictures come from training images that were not scaled. SUPRfox's nodes correct that, so check in `manage.py logs comfyui` that `suprfox_lora` was loaded.
- After an out of memory error restart ComfyUI, it does not release the memory.
- Leave `--checkpoint-depth` at 2. With 1, `zimage` needed 38 GB.
- Pictures of a real person only with their consent.
- The web interface has a tab for all this. It is off by default: `manage.py config set lora_tab true`, then `manage.py restart studio`.
