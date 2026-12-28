# Models: packs, sizes, licenses

SUPRfox comes without models. `manage.py` downloads them from Hugging Face in packs: everything one model or tool needs, in the variant that fits the graphics card.

- [Commands](#commands)
- [Which packs to take](#which-packs-to-take)
- [Licenses: what the user has to decide](#licenses-what-the-user-has-to-decide)
- [MiniMax H3: install anyway?](#minimax-h3-install-anyway)
- [Restricted downloads](#restricted-downloads)
- [Uncensored packs](#uncensored-packs)
- [Tables](#tables): bundles, all packs, licenses
- [model-files.md](model-files.md): every single file with its source, size and target folder

## Commands

```bash
python3 manage.py models list                          # all packs with size, license limits and what is installed
python3 manage.py models add ltx --dry-run             # what would be downloaded, how much, under which terms
python3 manage.py models add zimage-turbo ltx          # download, verify, install the node packs that belong to them
python3 manage.py models verify --deep                 # compare all files with their checksums
python3 manage.py models remove krea                   # delete what no other installed pack needs
```

- **Tier:** the size class of the card in GB of VRAM: 8, 12, 16, 24 or 32. It is measured, `--tier 12` or `manage.py config set tier 12` overrides it. Smaller tiers get smaller number formats of the same model, see [hardware.md](hardware.md).
- **Interrupted downloads** continue where they stopped, just run the command again. Files are written with a `.part` ending and get their name only when size and checksum are right.
- **Existing models** are found and kept, see [installation.md](installation.md#using-an-existing-comfyui). A pack also runs with another variant of its files, bf16 instead of int8 for example. `models add` still brings the one for the tier of the card, the dry run says when that is the case.
- **New models** need no restart, only new node packs do. `manage.py` says when.

## Which packs to take

Start with `starter`, look at the first results, then add what the user wants to do. Packs can be added at any time.

| For | Packs | Remarks |
| --- | --- | --- |
| a first look, small cards | `starter` | Z-Image Turbo with its ControlNet, automatic selection, upscaler, in-between frames, deflicker. New pictures, new marked areas, poses and layouts from a picture. For changes by instruction add one of the next two |
| editing photos with reference images | `klein` or `qwen-turbo` | `klein` is smaller and keeps faces, `qwen` is more precise and not for commercial use |
| pictures that look like photos | `moss` | free license |
| posters, logos, lettering | `ideogram46`, `ernie` | `ernie` has a free license, `ideogram46` is free below a yearly revenue of USD 1M |
| pictures in up to 4 megapixels, edits with up to 8 images | `h3image` | MiniMax H3, from 12 GB. The user decides about its license: [install anyway?](#minimax-h3-install-anyway) |
| video with sound | `ltx`, `rewrite` | quick, from 8 GB, but with 32 GB of RAM |
| video with exact motion and timing, from keyframes, reference images and voices | `h3`, `h3-ref` | MiniMax H3, from 16 GB and with 32 GB of RAM, about 15 times as slow as `ltx`. [Install anyway?](#minimax-h3-install-anyway) |
| changing videos | `vedit-ltx`, `matte`, `select`, `upscale`, `interpolate` | replace, remove, new background, instructions, day to night, cut out and more |
| another style, another character, a free camera angle, strong effects and precise replacing in a video | `vedit-h3`, with 24 GB also `h3-control` | MiniMax H3, brings `h3-ref` along. [Install anyway?](#minimax-h3-install-anyway) |
| songs | `ace-flash` or `yue2` | `yue2` writes editable scores and is not for commercial use |
| voiceovers and cloned voices | `speech` | NVIDIA only, needs 32 GB of RAM, quick with 48 GB or a card with 32 GB |
| short requests in any language | `rewrite` | turns them into good English prompts |

## Licenses: what the user has to decide

SUPRfox itself is under the AGPL-3.0, which covers the program and not what you make with it. Every model has a license of its own, and that one decides what may be done with the results. `manage.py` shows all limits before a download and asks for an answer (exit code 3 when nobody can answer). **An agent must not answer for the user,** and it must not keep a model from them because of its license either. One question settles most of it: do you want to earn money with the results?

- **Free for everything:** Z-Image, MOSS-Image, ERNIE-Image, Ming-Image, GLM-Image, SeedVR2, VOID, InfiniteTalk, ReCamMaster, Bandit v2 and others.
- **Free up to a yearly revenue:** LTX (USD 10M), FLUX.3 Klein (5M), Krea 2 and Ideogram 4.6 (1M), ACE Music and Drama 3 (500,000), MiniMax Music 3 (20M). A product or service that contains Drama 3 has to show the notice "Built with Fish Audio" on its website, in its interface or in its documentation. SUPRfox does so in the Speech tab, below the button. The license does not ask for that in finished recordings.
- **Not for commercial use:** Qwen-Image 2.1, Ideogram 4, YuE2, the MMAudio weights, MatAnyone 2. FLUX.2 dev is a special case: the model may only run for non-commercial purposes, the pictures made that way may be used for any purpose.
- **Free up to a yearly revenue, but not in every country:** MiniMax H3 (USD 20M) and H3 Image (1M), see [below](#minimax-h3-install-anyway).
- **Selection and upscaling:** the SAM and DINOv3 licenses behind `select` allow commercial use but no military use. The licenses of `upscale` have no such limits.

Free licenses such as Apache 2.0, MIT and BSD ask for a notice when the model itself is passed on, not for a mention in the pictures. This is a summary, not legal advice. The linked texts count.

## MiniMax H3: install anyway?

`h3`, `h3-ref`, `h3-control`, `h3image` and `vedit-h3`, together `h3-all`, are offered like all other packs, with this notice:

> **The license of MiniMax H3 and H3 Image grants no rights in the European Union, the United Kingdom, South Korea and the USA,** neither for the model nor for what it makes.
>
> - **Why:** [MiniMax says](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/docs/QA-about-License.md) that the laws on AI video are still changing there, and that it cannot control what is made with a model on other people's computers.
> - **A license of your own:** companies in these countries can ask for one with [this form](https://platform.minimax.io/h3-license). They promise to keep to the other rules of the license, to guard against misuse, and to answer for the damage if they break that promise. The contact for H3 Image is on [its model page](https://huggingface.co/MiniMaxAI/MiniMax-H3-Image).
> - **Without one,** whoever installs the model there does so at their own risk.
> - **Everywhere else** it may be used, commercially too: MiniMax H3 below USD 20M in yearly revenue, H3 Image below USD 1M and not as an online service for others. Commercial products have to show the name of the model.

**The user decides: install anyway, or leave it out.** `manage.py` prints the notice before the download and asks "Install MiniMax H3 anyway?". `--accept-licenses` is the yes, and without a terminal the command ends with exit code 3 until somebody has given it. An agent passes on the notice and the question, does what the user says, and from then on uses H3 like every other model.

No other bundle contains these packs, not even `everything`. So MiniMax H3 is always a choice of its own: `install --packs everything,h3-all`.

## Restricted downloads

Some authors want their terms accepted on Hugging Face first (`G` in `models list`). `manage.py` checks the access before it downloads anything and prints the links that are missing. What the user does, once:

1. Create a free account at <https://huggingface.co/join>.
2. Open every link that `manage.py` prints and accept the terms there. Access is usually granted at once.
3. Create a token with read access at <https://huggingface.co/settings/tokens> and store it on the machine that downloads: `hf auth login`, or the environment variable `HF_TOKEN`.

The token is sent to huggingface.co only. An agent should ask the user to store it, not to paste it into the chat.

## Uncensored packs

The group at the end of the list holds community versions without a content filter. They are in no bundle, never a default, and `status` shows them only when they are installed. They exist because the filters of some models also refuse harmless things such as medical pictures, classical nudes, horror or battle scenes. What stays forbidden, by law and by the terms of the models: sexual pictures of real people, anything sexual with minors, pictures and voices that pass real people off as doing something they did not do. Some of these files state no license at all, so keep the results private.

## Tables

GB is the download for cards with 8 / 12 / 16 / 24 / 32 GB of VRAM, one number if it is the same everywhere, without the packs it needs. "Card from" is the size the model is made for. Smaller cards can often run it too, by loading it piece by piece from RAM, only slower.

<!-- tables: tools/catalog.py docs -->

### Bundles

| Bundle | Packs | GB (8 / 12 / 16 / 24 / 32 GB cards) |
| --- | --- | --- |
| `starter` | zimage-turbo, zimage-control, select, upscale, interpolate, deflicker | 18.2 / 22.0 / 25.6 / 34.1 / 34.1 |
| `images` | zimage-turbo, zimage-control, moss, rewrite, select, upscale | 31.3 / 35.2 / 41.2 / 54.4 / 54.4 |
| `images-all` | zimage-turbo, zimage, zimage-control, moss, klein, klein-base, klein-enhance, krea, krea-raw, qwen, qwen-turbo, ideogram4, ideogram46, ernie, ernie-turbo, ernie-enhance, ming, flux2, glm, rewrite, select, upscale | 277.8 / 281.6 / 303.7 / 360.0 / 360.0 |
| `video` | ltx, rewrite, select, upscale, interpolate, deflicker | 52.1 / 54.9 / 60.8 / 60.8 / 60.8 |
| `audio` | yue2, ace-flash, cover, speech, stems | 40.4 / 40.4 / 46.8 / 46.8 / 46.8 |
| `edit` | vedit-ltx, matte, foley, recam, lipsync, select, upscale, interpolate, deflicker | 89.2 / 92.0 / 95.6 / 95.6 / 95.6 |
| `everything` | zimage-turbo, zimage, zimage-control, moss, klein, klein-base, klein-enhance, krea, krea-raw, qwen, qwen-turbo, ideogram4, ideogram46, ernie, ernie-turbo, ernie-enhance, ming, flux2, glm, ltx, ltx-enhance, ltx-layout, upscale, select, rewrite, interpolate, deflicker, stems, matte, yue2, yue2-ftw, cover, ace-flash, minimax-music3, speech, vedit-ltx, void, foley, foley-ltx, lipsync, recam | 460.7 / 467.3 / 498.2 / 562.0 / 562.0 |
| `h3-all` | h3, h3-ref, h3-control, h3image, vedit-h3 | 76.7 / 76.7 / 76.7 / 86.9 / 96.9 |

### Images

| Pack | What it does | GB | Card from | RAM | Commercial use | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| `zimage-turbo` | **Z-Image Turbo.** Text to image in 8 steps, redraws existing images, second image upscaler. The best first model: small, fast, free license | 8.3 / 12.2 / 12.2 / 20.7 / 20.7 | 8 GB | 16 GB | yes |  |
| `zimage` | **Z-Image.** Text to image in 25 steps with negative prompt | 10.0 / 12.2 / 12.2 / 20.7 / 20.7 | 8 GB | 16 GB | yes |  |
| `zimage-control` | **Z-Image Turbo Fun ControlNet.** Makes marked areas that Z-Image Turbo redraws match their surroundings, and takes a pose or a layout from a picture | 2.0 | 8 GB | 16 GB | yes | Needs `zimage-turbo` |
| `moss` | **MOSS-Image SFT.** Text to image and editing with reference images. The free choice for editing | 13.3 / 13.3 / 15.7 / 20.5 / 20.5 | 8 GB | 16 GB | yes |  |
| `klein` | **FLUX.3 Image Klein.** Text to image and editing with several reference images | 11.0 / 11.0 / 11.0 / 16.3 / 16.3 | 8 GB | 16 GB | below USD 5M a year | Accept the terms on Hugging Face |
| `klein-base` | **FLUX.3 Image Klein Base.** The undistilled Klein, 50 steps, more variety | 11.0 / 11.0 / 11.0 / 16.3 / 16.3 | 8 GB | 16 GB | below USD 5M a year | Accept the terms on Hugging Face |
| `klein-enhance` | **FLUX.3 prompt upsampler.** --enhance for Klein. --rewrite (pack rewrite) does the same for all models | 6.7 | 8 GB | 16 GB | below USD 5M a year | Accept the terms on Hugging Face |
| `krea` | **Krea 2 Turbo.** Text to image with a photographic look in 8 steps, reference images as a style | 13.2 / 13.2 / 18.7 / 18.7 / 18.7 | 8 GB | 24 GB | below USD 1M a year |  |
| `krea-raw` | **Krea 2 Raw.** The undistilled Krea 2, 52 steps | 18.3 | 16 GB | 24 GB | below USD 1M a year |  |
| `qwen` | **Qwen-Image 2.1.** Text to image and editing, strong with text in the picture | 14.2 / 14.2 / 17.3 / 24.3 / 24.3 | 8 GB | 24 GB | no |  |
| `qwen-turbo` | **Qwen-Image 2.1 Turbo.** Qwen-Image 2.1 in 8 steps | 14.2 / 14.2 / 17.3 / 24.3 / 24.3 | 8 GB | 24 GB | no |  |
| `ideogram4` | **Ideogram 4.** Text to image, posters and typography. Expands every prompt to a JSON description with the pack rewrite | 17.6 / 17.6 / 28.2 / 28.2 / 28.2 | 8 GB | 32 GB | no | Needs `rewrite` |
| `ideogram46` | **Ideogram 4.6 dev.** Text to image and editing, posters and typography | 17.1 / 17.1 / 20.1 / 20.1 / 20.1 | 12 GB | 32 GB | below USD 1M a year | Accept the terms on Hugging Face |
| `ernie` | **ERNIE-Image.** Text to image in 20 steps | 24.1 | 12 GB | 32 GB | yes |  |
| `ernie-turbo` | **ERNIE-Image Turbo.** Text to image in 8 steps | 24.1 | 12 GB | 32 GB | yes |  |
| `ernie-enhance` | **ERNIE-Image prompt enhancer.** --enhance for ERNIE-Image | 6.9 | 8 GB | 16 GB | yes |  |
| `ming` | **Ming-Image 0.2 Design.** Text to image and editing, layouts and design | 19.2 / 19.2 / 19.2 / 25.9 / 25.9 | 12 GB | 32 GB | yes |  |
| `flux2` | **FLUX.2 dev.** Text to image and editing with up to 10 reference images. The largest image model here | 50.8 / 50.8 / 50.8 / 56.6 / 56.6 | 24 GB | 48 GB | not the model, its pictures yes |  |
| `glm` | **GLM-Image.** Text to image and editing through the official diffusers pipeline (own node) | 35.8 | 24 GB | 32 GB | yes |  |
| `h3image` | **MiniMax H3 Image.** Text to image up to 4 megapixels, editing with up to 8 images, character swap | 29.6 / 29.6 / 29.6 / 38.0 / 38.0 | 12 GB | 32 GB | no rights in EU, UK, South Korea, USA |  |

### Video

| Pack | What it does | GB | Card from | RAM | Commercial use | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| `ltx` | **LTX-2.5.** Text, image and start/end frame to video with sound, extending, seamless loops | 36.9 / 39.7 / 39.7 / 39.7 / 39.7 | 8 GB | 32 GB | below USD 10M a year | Accept the terms on Hugging Face |
| `ltx-enhance` | **Prompt enhancer of the LTX template.** --enhance for LTX. --rewrite (pack rewrite) does the same with a better model | 5.2 | 8 GB | 16 GB | yes | Needs `ltx` |
| `ltx-layout` | **LTX Layout to Render.** Turns a gray 3D blockout or an animatic into a finished film (command layout) | 1.3 | 8 GB | 32 GB | below USD 10M a year | Needs `ltx`. Accept the terms on Hugging Face |
| `h3` | **MiniMax H3.** Text, image and start/end frame to video with sound, keyframes, loops | 37.0 / 37.0 / 37.0 / 37.0 / 42.0 | 16 GB | 32 GB | no rights in EU, UK, South Korea, USA |  |
| `h3-ref` | **MiniMax H3 Reference.** Video from up to 9 reference images, videos and voices | 37.0 / 37.0 / 37.0 / 37.0 / 42.0 | 16 GB | 32 GB | no rights in EU, UK, South Korea, USA |  |
| `h3-control` | **MiniMax H3 Fun ControlNet.** Control video (depth, edges, pose) and precise replacing in a video | 4.5 | 24 GB | 32 GB | no rights in EU, UK, South Korea, USA |  |

### Music

| Pack | What it does | GB | Card from | RAM | Commercial use | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| `yue2` | **YuE2 3B.** Songs with vocals and instrumentals from lyrics and style | 4.0 / 4.0 / 7.8 / 7.8 / 7.8 | 8 GB | 16 GB | no |  |
| `yue2-ftw` | **YuE2 FTW 4.6B.** Larger community version of YuE2 | 9.8 | 12 GB | 16 GB | no |  |
| `cover` | **SheetSage 2.** Reads the melody of a song: covers and note sheets with YuE2 | 1.4 | 8 GB | 16 GB | no | Needs `yue2` |
| `ace-flash` | **ACE Music V1 Flash.** Songs with vocals in a few seconds, very natural | 6.9 | 8 GB | 16 GB | below USD 500,000 a year |  |
| `minimax-music3` | **MiniMax Music 3.** Songs with vocals, wants detailed style texts | 11.9 / 11.9 / 14.3 / 21.8 / 21.8 | 12 GB | 32 GB | below USD 20M a year, show the name |  |

### Speech

| Pack | What it does | GB | Card from | RAM | Commercial use | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| `speech` | **Drama 3.** Speech with stage directions, voice cloning, dialogs with several speakers. Qwen3-ASR reads voice samples | 27.7 / 27.7 / 30.2 / 30.2 / 30.2 | 8 GB | 32 GB | below USD 500,000 a year | NVIDIA only. Keeps 24.6 GB of experts in VRAM (30 GB cards) or in locked RAM. With 32 GB of RAM close other programs, 48 GB are comfortable |

### Editing videos

| Pack | What it does | GB | Card from | RAM | Commercial use | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| `vedit-ltx` | **LTX editing LoRAs.** Edits videos: change by instruction, remove people and vehicles, day to night, extend the frame | 4.4 | 8 GB | 32 GB | below USD 10M a year | Needs `ltx`. Accept the terms on Hugging Face |
| `vedit-h3` | **H3 editing LoRAs.** Edits videos: effects, style, character swap, new camera angle | 3.4 / 3.4 / 3.4 / 5.1 / 5.1 | 16 GB | 32 GB | no rights in EU, UK, South Korea, USA | Needs `h3-ref` |
| `void` | **VOID.** Another way to remove an object, sometimes along with its shadow and reflection. The fill model in vedit-ltx was cleaner in most tests | 32.5 | 12 GB | 32 GB | yes |  |
| `foley` | **MMAudio.** Sound effects that match the picture | 5.6 | 8 GB | 16 GB | no |  |
| `foley-ltx` | **LTX Foley.** Sound effects that match the picture, second engine | 0.2 | 8 GB | 32 GB | below USD 10M a year | Needs `ltx`. Accept the terms on Hugging Face |
| `lipsync` | **InfiniteTalk.** Moves the mouth in an existing video to a new voice recording | 31.3 | 8 GB | 32 GB | yes |  |
| `recam` | **ReCamMaster.** Reshoots a scene with a camera move | 10.0 | 8 GB | 24 GB | yes |  |

### Tools

| Pack | What it does | GB | Card from | RAM | Commercial use | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| `upscale` | **SeedVR2 7B and Real-ESRGAN.** Upscales images and videos. Real-ESRGAN is the first step of the Z-Image upscaler | 5.3 / 5.3 / 8.9 / 8.9 / 8.9 | 8 GB | 16 GB | yes |  |
| `select` | **SAM 3.1 and BiRefNet.** Selection by click, text, subject or background, tracking in videos | 2.4 | 8 GB | 16 GB | yes, not military |  |
| `rewrite` | **Qwen 3.5 9B.** Rewrites short or non-English wishes into full English prompts, captions images, describes reference images | 7.3 / 7.3 / 9.7 / 9.7 / 9.7 | 8 GB | 16 GB | yes |  |
| `interpolate` | **FILM and RIFE.** Frame interpolation and slow motion | 0.1 | 8 GB | 16 GB | yes |  |
| `deflicker` | **RAFT.** Removes flicker from videos | < 0.1 | 8 GB | 16 GB | yes |  |
| `stems` | **Bandit v2.** Splits a recording into speech, music and effects | 0.4 | 8 GB | 16 GB | yes, share alike |  |
| `matte` | **MatAnyone 2.** Cuts people out of videos with soft edges | 0.1 | 8 GB | 16 GB | no | Computes on NVIDIA cards or on the CPU. Downloads two small ResNet files (143 MB) from pytorch.org on the first run |

### Uncensored community models

| Pack | What it does | GB | Card from | RAM | Commercial use | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| `zimage-uncensored` | **Z-Image Turbo without content filter.** Community LoRA and abliterated text encoder | 9.3 | 8 GB | 16 GB | no license stated | Needs `zimage-turbo` |
| `krea-uncensored` | **Krea 2 Noct.** Community merge on Krea 2 Turbo | 19.1 | 16 GB | 24 GB | below USD 1M a year |  |
| `moss-uncensored` | **MOSS-Image without content filter.** Community LoRA | 0.1 | 8 GB | 16 GB | yes | Needs `moss` |
| `qwen-uncensored` | **Qwen-Image 2.1 Omni.** Community finetune with an 8-step LoRA | 21.9 / 21.9 / 24.9 / 24.9 / 24.9 | 16 GB | 24 GB | no |  |
| `ernie-uncensored` | **ERNIE-Image with abliterated text encoder.** Builds two text encoders from the community weights (needs ERNIE-Image) | 20.6 | 12 GB | 32 GB | see model page | Needs `ernie`. Accept the terms on Hugging Face |
| `ltx-uncensored` | **LTX-2.5 Uncensored v1.1.** Community finetune with its own text encoder | 37.5 | 16 GB | 32 GB | below USD 10M a year; no license stated | Accept the terms on Hugging Face |
| `rewrite-uncensored` | **Qwen 3.5 9B without content filter.** Rewrites prompts and captions images where the original dodges | 9.4 / 9.4 / 12.3 / 12.3 / 12.3 | 8 GB | 16 GB | yes |  |

### Licenses

A pack is as free as its strictest part. Where one license restricts something, the pack is not listed again for a text encoder or a decoder under a free license.

| License | Terms in short | Packs |
| --- | --- | --- |
| [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0) | free, commercial use allowed | zimage-turbo, zimage, zimage-control, moss, ernie, ernie-turbo, ernie-enhance, ltx-enhance, upscale, rewrite, deflicker, void, lipsync, recam, moss-uncensored, rewrite-uncensored |
| [BSD 3-Clause](https://opensource.org/license/bsd-3-clause) | free, commercial use allowed | upscale |
| [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | commercial use allowed, name the authors, share changed weights under the same license | stems |
| [DINOv3 License](https://ai.meta.com/resources/models-and-libraries/dinov3-license) | commercial use allowed, no military use, trade sanctions apply | select |
| [MIT](https://opensource.org/license/mit) | free, commercial use allowed | ming, glm, lipsync |
| [MIT (RIFE), Apache 2.0 (FILM)](https://huggingface.co/Comfy-Org/frame_interpolation) | free, commercial use allowed | interpolate |
| [SAM License](https://huggingface.co/Comfy-Org/sam3.1/blob/main/LICENSE) | commercial use allowed, no military use, trade sanctions apply | select |
| [ACE Music V1 Flash Community License](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash/blob/main/LICENSE) | commercial use only below USD 500,000 in annual revenue, products and services that use the model show "ACE Music" with a link to acemusic.ai | ace-flash |
| [Baidu ERNIE-Image license](https://huggingface.co/ponpoke/ERNIE-Image-Abliterated) | see the model page | ernie-uncensored |
| [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/) | non-commercial only | yue2, cover |
| [CC BY-NC 4.0 (MMAudio weights)](https://huggingface.co/hkchengrex/MMAudio) | non-commercial only | foley |
| [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) | non-commercial only | yue2-ftw |
| [Fish Audio Community License](https://huggingface.co/fishaudio/drama-3/blob/main/LICENSE) | commercial use only below USD 500,000 in annual revenue, products and services that contain the model show the notice "Built with Fish Audio" | speech |
| [FLUX [dev] Non-Commercial License](https://huggingface.co/black-forest-labs/FLUX.2-dev) | the model only for non-commercial purposes, the pictures made that way for any purpose once they are checked for unlawful content | flux2 |
| [FLUX Kommunity License 1.0](https://huggingface.co/black-forest-labs/flux-3-image-klein-comfy) | non-commercial, commercial use of the results only below USD 5M in annual revenue and with content filters | klein, klein-base, klein-enhance |
| [Ideogram 4.6 Non-Commercial License](https://huggingface.co/ideogram-ai/Ideogram-4.6-dev-Comfy) | commercial use only below USD 1M in annual revenue and not as an online service for others | ideogram46 |
| [Ideogram Non-Commercial Model Agreement](https://huggingface.co/ideogram-ai/ideogram-4-fp8/blob/main/LICENSE.md) | non-commercial only | ideogram4 |
| [Krea 2 Community License](https://huggingface.co/krea/Krea-2-Turbo) | commercial use only below USD 1M in annual revenue | krea, krea-raw, krea-uncensored |
| [LTX-2 Community License](https://github.com/Lightricks/LTX-2/blob/main/LICENSE-2) | commercial use only below USD 10M in annual revenue | vedit-ltx, foley-ltx |
| [LTX-2.x Community License](https://github.com/Lightricks/LTX-2/blob/main/LICENSE-2_x) | commercial use only below USD 10M in annual revenue | ltx, ltx-layout, vedit-ltx, ltx-uncensored |
| [MiniMax H3 Community License](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE) | grants no rights in the European Union, the United Kingdom, South Korea and the USA, neither for the model nor for its results; elsewhere commercial use below USD 20M in annual revenue, commercial products must display "MiniMax H3" | h3image, h3, h3-ref, h3-control, vedit-h3 |
| [MiniMax H3 derivative (LoRA)](https://huggingface.co/Alissonerdx/Minimax-H3-ComfyUI/blob/main/LICENSES.md) | follows the MiniMax H3 Community License, which grants no rights in the European Union, the United Kingdom, South Korea and the USA | vedit-h3 |
| [MiniMax H3 Image Community License](https://huggingface.co/MiniMaxAI/MiniMax-H3-Image/blob/main/LICENSE) | grants no rights in the European Union, the United Kingdom, South Korea and the USA, neither for the model nor for its results; elsewhere commercial use below USD 1M in annual revenue and not as an online service for others, commercial products must display "MiniMax-H3-Image" | h3image |
| [MiniMax-Music3 Community License](https://huggingface.co/MiniMaxAI/MiniMax-Music3/blob/main/LICENSE) | commercial products must display "MiniMax-Music3", above USD 20M in annual revenue only with permission | minimax-music3 |
| no license stated | the author names no license, clarify before any use beyond private tests | zimage-uncensored, ltx-uncensored |
| [NTU S-Lab License 1.0](https://github.com/pq-yang/MatAnyone2/blob/main/LICENSE.txt) | non-commercial only | matte |
| [Qwen Research License](https://huggingface.co/Qwen/Qwen-Image-2.1/blob/main/LICENSE) | non-commercial only | qwen, qwen-turbo, qwen-uncensored |

<!-- end of tables -->
