# Hardware: what runs on which machine

SUPRfox was built on an NVIDIA RTX 5090 with 32 GB of video memory and 32 GB of RAM. This page says what to expect from other machines, what the installer changes for them, and what to do when something does not fit.

- [In short](#in-short)
- [How the memory is used](#how-the-memory-is-used)
- [Memory tiers](#memory-tiers)
- [Measured: from 8 to 32 GB](#measured-from-8-to-32-gb)
- [How fast is another card](#how-fast-is-another-card)
- [When it does not fit](#when-it-does-not-fit)
- [Switches for ComfyUI](#switches-for-comfyui)
- [Older NVIDIA cards](#older-nvidia-cards), [AMD and Intel](#amd-and-intel), [Apple silicon](#apple-silicon), [no graphics card](#no-graphics-card)
- [A whole film on a small card](#a-whole-film-on-a-small-card)

## In short

| Computer | Images | Video with sound | Editing videos | Music | Speech |
| --- | --- | --- | --- | --- | --- |
| NVIDIA with 8 GB | Z-Image, Klein, MOSS, Krea 2, Qwen-Image | LTX-2.5, 10 s in 1280x704 or 5 s in 1920x1088 | everything with LTX, lip sync, camera moves, cutting out, sound effects | yes | yes |
| NVIDIA with 12 or 16 GB | also ERNIE, Ming, Ideogram 4.6 | 20 s in 1280x704 or 10 s in 1920x1088 | also VOID | yes | yes |
| NVIDIA with 24 or 32 GB | every model, most of them in full precision | the same, with room for more | the same | yes | yes, quickly with 32 GB |
| Mac with Apple silicon | 1 to 3 minutes per picture | far too slow | the small tools | 5 minutes for 20 s | no |
| AMD, Intel | should work, nobody has tried it | should work, nobody has tried it | in part, nobody has tried it | should work | no |
| no graphics card | many minutes per picture | no | the small tools | no | no |

- **RAM counts as much as the card.** 16 GB are enough for the smaller image models and for music. **Video, speech and the larger image models need 32 GB, with any card.** The table assumes that they are there. With 16 GB, short clips are possible but slow, see [below](#measured-from-8-to-32-gb).
- **A small card is slower because it computes more slowly**, hardly because of its memory. See [the factors](#how-fast-is-another-card).
- **The small tools** work everywhere, even without a graphics card: the video editor, the green screen, in-between frames, deflickering and splitting sound into stems.

## How the memory is used

**A model does not have to fit into the video memory.** ComfyUI streams the weights piece by piece from RAM, or from the disk if the RAM is full, while it computes. What has to fit at once are the intermediate results of a step. That is why the memory limits these things:

- **Video memory limits size and length:** resolution of a picture, resolution times seconds of a video. It hardly limits the choice of the model.
- **RAM limits the choice of the model.** The parts that are not in use wait there. 16 GB are enough for the small image models, 32 GB are the minimum for video and speech, 64 GB make switching between models quick.
- **The disk decides how long the first run takes.** Video models have 20 GB and more. From an NVMe drive that is half a minute, from a hard disk many minutes. Keep `models` on the fastest drive.
- **The card decides the speed.** Streaming costs little on a fast PCIe slot, the computing itself is what takes long on a small card.

## Memory tiers

The installer measures the video memory and picks a tier: 8, 12, 16, 24 or 32. The tier decides which variant of each model is downloaded, nothing else. Everything stays the same model, only the numbers in it are stored more coarsely. Some examples:

| Model | Tier 8 | Tier 12 and 16 | Tier 24 and 32 |
| --- | --- | --- | --- |
| Z-Image Turbo | nvfp4, 4.5 GB | int8, 6.2 GB | bf16, 12.3 GB |
| FLUX.3 Klein | int8, 5.8 GB | int8, 5.8 GB | bf16, 11.1 GB |
| Qwen-Image 2.1 | int8, 7.3 GB | int8, 7.3 GB | bf16, 14.2 GB |
| LTX-2.5 | nvfp4, 18.7 GB | int8, 21.5 GB | int8, 21.5 GB |
| Text encoder Qwen 3.5 9B | w4a8, 7.3 GB | w4a8, from 16 GB int8, 9.7 GB | int8, 9.7 GB |
| SeedVR2 | nvfp4, 4.8 GB | nvfp4, from 16 GB int8, 8.3 GB | int8, 8.3 GB |

- A smaller tier than measured is always possible and saves disk space, RAM and loading time: `install --tier 8`, or later `config set tier 8` and `models add PACK`. A larger one gives slightly finer detail and takes longer.
- `install` saves the tier, so it also decides about everything `models add` downloads later. `config set tier 16` changes it, `doctor` shows it next to the measured one.
- When several variants are installed, up to tier 16 the smallest one runs, above that the most precise one.
- "Card from" in the [table of packs](models.md#tables) is the size a model feels comfortable on, not a hard limit.

## Measured: from 8 to 32 GB

All numbers come from the RTX 5090 with 32 GB of RAM. For the smaller sizes ComfyUI had to leave the rest of the memory alone and ran the files of that tier. So these tables show **what fits and what the streaming costs**. A real card of that size also computes more slowly, multiply the times with [its factor](#how-fast-is-another-card).

**Video and speech.** The time is that of the second job with the same model. The first one reads the files from the disk, which adds 40 to 100 seconds for LTX and up to two and a half minutes for Drama 3. A new prompt adds 6 to 18 seconds for LTX, because its text model takes turns with the video model.

| Job | 8 GB | 12 GB | 16 GB | 24 GB | 32 GB |
| --- | --- | --- | --- | --- | --- |
| LTX-2.5, 5 s in 832x448 | 33 s | 39 s | 23 s | 19 s | 15 s |
| LTX-2.5, 5 s in 1920x1088 | 65 s | | | | |
| LTX-2.5, 10 s in 1280x704 | 55 s | 51 s | 47 s | 45 s | 43 s |
| LTX-2.5, 10 s in 1920x1088 | no | 131 s | 128 s | 122 s | 122 s |
| LTX-2.5, 20 s in 1280x704 | no | 105 s | 104 s | 100 s | 98 s |
| SeedVR2, 5 s from 832x448 to 1664x896 | 99 s | 87 s | 67 s | 68 s | 69 s |
| Drama 3, 10 s of speech | 111 s | 91 s | 81 s | 49 s | 4.6 s |

- **"no":** ten seconds in 1920x1088 ran out of memory, twenty seconds took 11 GB.
- **8 GB are tight:** LTX needed 6.3 GB for ComfyUI alone, with short peaks of up to 8 GB while it was loading. Close the programs that use the card. If the memory still runs out, make five seconds and use `extend`.
- **RAM:** ComfyUI took 17 to 23 GB for LTX and for upscaling a video, 25 to 26 GB for Drama 3. With 32 GB in the computer close the browser and other large programs before that.
- **With less RAM** the weights are read from the disk again and again. On a Linux with 15 GB, LTX made 3 seconds in 832x448 in 206 seconds, the next clip in 80, and less than 1 GB stayed free (files of the 8 GB tier, on a slow path to the Windows drive). Longer clips and Drama 3 were not tried there.
- **Only Drama 3 gains a lot from a 32 GB card,** because it fits in there as a whole.
- **MiniMax H3** is made for 16 GB and more and was only measured with 32 GB: 11.5 minutes for ten seconds in 1280x736, 20 minutes for twelve seconds with four reference images.

**Editing videos.** A clip of 5 seconds in 1280x704, first job with the model, so the loading is part of it. An empty field was not measured:

| Job (engine) | 8 GB | 12 GB | 32 GB |
| --- | --- | --- | --- |
| Replacing a thing (`ltx`) | 3:30 min | 3:50 min | 2:45 min |
| Removing a thing (`ltx-fill`) | 2:35 min | 3:10 min | 1:55 min |
| Removing a thing (`void`) | no | 5:40 min | 5:20 min |
| Day to night (`night`) | 3:00 min | 2:30 min | 1:25 min |
| Gray blockout to film (`layout`) | 2:55 min | 1:45 min | 1:05 min |
| Cutting out a person (`matanyone`) | 55 s | | 40 s |
| Sound effects (`mmaudio`) | 25 s | | 75 s |
| Sound effects (`ltx-foley`) | 6:30 min | | 2:40 min |
| Camera move (`recam`) | 10 min | 10 min | 10:30 min |
| Lip sync, 4 s (`infinitetalk`) | 4:05 min | 4:25 min | 2:50 min |

- **The results look the same on every card.** With 8 GB a clip is decoded in shorter pieces, and no seam shows.
- **"no":** VOID took 11 GB.
- **The RAM is the tight spot here.** On the small cards only 2 to 5 of the 32 GB were left while LTX edited a clip. Close the browser, and take `--mp-scale 0.7` when it still runs out.

**Images and music**, first job / next job with the same prompt. A new prompt adds up to 2 seconds:

| Job | 8 GB | 32 GB |
| --- | --- | --- |
| Z-Image Turbo, 1360x768 | 81 s / 2.5 s | 33 s / 4.6 s |
| Z-Image Turbo with `zimage-control`, a marked area of a picture | 23 s / 4.6 s | 63 s / 6.7 s |
| FLUX.3 Klein, 1360x768 | 34 s / 4.6 s | 19 s / 4.6 s |
| FLUX.3 Klein, editing a photo | 27 s / 6.4 s | 11 s / 8.5 s |
| MOSS-Image, 1360x768 | 35 s / 6.4 s | 33 s / 15 s |
| Krea 2 Turbo, 1360x768 | 16 s / 6.4 s | 19 s / 6.4 s |
| Qwen-Image 2.1 Turbo, 1360x768 | 12 s / 4.6 s | 20 s / 4.6 s |
| Qwen-Image 2.1 Turbo, editing a photo | 11 s / 8.6 s | 8.5 s / 6.4 s |
| SeedVR2, a picture at twice the size | 19 s / 4.6 s | 11 s / 4.6 s |
| YuE2, 60 s of music | 38 s / 16 s | 37 s / 19 s |

- **The small files are not slower.** On an RTX 50 they are even faster at times, because the card computes with their formats directly. The large ones are slightly more precise.
- The image models took 3 to 11 GB of RAM.

## How fast is another card

Nobody has measured SUPRfox on these cards yet. The factor is estimated from the raw computing power, and it only applies when nothing has to be streamed from a full RAM. Multiply the times in this repository, all of them measured on an RTX 5090, with it.

| Card | Factor | Card | Factor |
| --- | --- | --- | --- |
| RTX 4090 | 1.3 | RTX 5060 Ti, 4060 Ti | 4 to 5 |
| RTX 5080, 4080 | 2 | RTX 5060 | 5 to 6 |
| RTX 5070 Ti, 4070 Ti Super | 2.5 | RTX 4060 | 7 |
| RTX 3090 | 3 | RTX 3060 | 8 |
| RTX 5070, 4070 | 3.5 | Apple M1 Max | 40 to 50, measured with images |

## When it does not fit

`out of memory` names the card, a frozen computer or a ComfyUI that disappears without an error means that the RAM is full. In this order:

1. **Close what uses the card:** browser windows with video, games, other AI programs. `suprfox.py status` shows what is free, `suprfox.py free` unloads the models of ComfyUI.
2. **Smaller or shorter:** `--mp 0.4` for a video test, five seconds instead of ten and then `extend`. Memory grows with pixels times frames. Afterwards `upscale` or `vedit --op upscale` brings the size back.
3. **A smaller tier:** `config set tier 8`, `models add PACK`. That helps the RAM more than the card.
4. **One model at a time:** `config set comfy_args --cache-none` keeps no results between jobs. It costs loading time.
5. **More swap space** when the RAM is the problem: a page file of 32 GB or more on Windows, on an SSD.

## Switches for ComfyUI

SUPRfox starts ComfyUI without special switches, because ComfyUI manages the memory well by itself. `manage.py config set comfy_args SWITCH ...` sets some, `config unset comfy_args` takes them back, both count from the next `restart comfyui`.

| Switch | When |
| --- | --- |
| `--vram-headroom 2` | keep 2 GB of the card free, for a game or a video editor that runs at the same time |
| `--cache-none` | keep no intermediate results in RAM. For 16 GB of RAM, or when long sessions with many models fill it |
| `--cache-ram 8` | keep results only while 8 GB of RAM are free |
| `--fast-disk` | the models lie on a very fast NVMe drive: read them again instead of keeping them in RAM. `--disable-fast-disk` for the opposite |
| `--disable-pinned-memory` | less locked RAM. Try it when Windows runs out of memory although some is free |
| `--disable-dynamic-vram` | the old way of loading in blocks. Try it when streaming makes trouble, on AMD for example |
| `--novram` | the last resort for tiny cards: everything stays in RAM. Slow |
| `--force-fp16` | when a card produces black pictures with bf16 |
| `--cpu-vae` | when only the last step, the decoding, runs out of memory. Slow |
| `--cuda-device 1` | use the second card |
| `--cpu` | no card at all. `manage.py` sets it by itself when there is none |

`--highvram` and `--gpu-only` switch the streaming off and usually make things worse, also on large cards. The exception are Macs, see [Apple silicon](#apple-silicon). `--lowvram` has no effect any more.

## Older NVIDIA cards

The driver has to be version 580 or newer.

| Generation | What to know |
| --- | --- |
| RTX 50 | computes all formats directly, nvfp4 is even the fastest one |
| RTX 40 | int8 and fp8 directly. nvfp4 is unpacked on the card before use: saves memory, costs time |
| RTX 20, RTX 30, GTX 16 | int8 directly. fp8 and nvfp4 are unpacked on the card. With enough memory `--tier 12` is faster than tier 8 |
| GTX 10 and older | not supported any more by current PyTorch |

GGUF files are not used here. In ComfyUI they are slower than the int8 files of the same size.

## AMD and Intel

Prepared, but **not tested by anyone yet**. The installer picks the matching PyTorch, ComfyUI supports both.

- **AMD:** RX 7000 and RX 9000 on Linux (ROCm) or Windows 11. The RX 6000 series works in ComfyUI, but without the fast int8 path.
- **Intel:** Arc cards through the XPU version of PyTorch.
- **What will not work:** speech (Drama 3 has CUDA kernels only). Cutting out people with MatAnyone runs on the CPU. The node pack for lip sync and camera moves is made for NVIDIA.
- Start with `install --packs none`, then `start` and `doctor`. If PyTorch does not find the card, that shows before any model is downloaded. Then `models add zimage-turbo` and `test`. If the picture is black, try `config set comfy_args --force-fp16`.

Reports about what works are welcome.

## Apple silicon

Tested on a MacBook Pro with M1 Max and 64 GB, macOS 26. The first run after the start takes 10 to 50 seconds longer.

| Job | M1 Max |
| --- | --- |
| Z-Image Turbo, 8 steps, 944x528 / 1360x768 | 1:10 min / 2:20 min, the same with every number format |
| Z-Image Turbo, a marked area of a picture in 1360x768 | 2:20 min, with `zimage-control` 2:40 min |
| SeedVR2, picture to 1360x768 / 2040x1152 / 2720x1536 | 32 s / 64 s / 1:55 min |
| Upscaling with Z-Image Turbo to 2560x1440 | 7:50 min |
| SeedVR2, 14 frames of a video to 1664x896 | 5:25 min |
| Selecting something by name | 7 to 10 s |
| In-between frames, deflicker, clip of 3 s at 640x360 | 11 s, 9 s |
| Green screen, 2 s at 960x540 | 4 s |
| Music with YuE2, 20 s instrumental | 5 min |
| Rewriting a short prompt (`--rewrite`) | 2:40 min |
| Stems, 20 s | 10 s |
| Export from the Studio, 7 s in 1080p | 6 s |

- **Does not work:** speech, its kernels exist for NVIDIA only. Cutting out people runs on the CPU, slowly.
- **Not tested:** ACE Music and the larger image models. Video with LTX should run with 64 GB, but estimated from the image models it takes half an hour for five seconds. Generate clips on a computer with an NVIDIA card and [use it over the network](installation.md#gpu-in-another-computer), or build films from still images.
- **Memory:** the graphics part uses the same memory as everything else. Macs below 24 GB get tier 8, with 24 GB tier 12, from 32 GB tier 16. 16 GB should be enough for Z-Image Turbo and Klein when little else is open.
- From 32 GB on `manage.py` starts ComfyUI with `--gpu-only`. Without it text models run on the CPU: music takes a third longer, rewriting a prompt a quarter of an hour instead of three minutes. Once you set `comfy_args` yourself, add the switch there.
- Writing prompts in English is faster than `--rewrite`, and agents do that anyway.

## No graphics card

`manage.py` installs the CPU version of PyTorch and starts ComfyUI with `--cpu`. That is good for trying the interface, for cutting in the Studio and for the small tools (green screen, in-between frames, deflicker, stems). A single image takes many minutes, video is out of reach. The better way: put the models on a computer with a card and [use it over the network](installation.md#gpu-in-another-computer).

## A whole film on a small card

The Studio does not care where its material comes from. A film from still images with slow zooms, music, titles and transitions needs no video model at all. An 8 GB card makes that in minutes. A generated narrator works on 8 GB too, but only with 32 GB of RAM and not on a Mac. A recorded voice can be imported everywhere. In the storyboard a scene becomes a still when it has an `image` instead of a `prompt`, `skills/suprfox/references/studio.md` explains the file. Single shots can be replaced by generated clips later.
