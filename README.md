# SUPRfox

**Images, video, music and speech, made on your own graphics card.** No cloud, no account, no price per picture. Your coding agent installs it, your coding agent can work with it, and you can use it in the browser.

[![A fox in a space suit reaches for a cup of espresso, behind it an explosion. A click opens the film on YouTube](docs/images/film.jpg)](https://youtu.be/8DbJrbfZDh4)

**[Watch the film](https://youtu.be/8DbJrbfZDh4)** (7:42). It was made with Claude Code and SUPRfox on a gaming PC. Claude Code wrote the script, directed every shot and edited it, SUPRfox made the pictures, the videos, the voices and the music.

SUPRfox puts three things on top of [ComfyUI](https://github.com/Comfy-Org/ComfyUI):

- a **web interface** in English and German with a queue, a history you can search and a video editor, the **Studio**
- a **command line** for everything that can be generated
- a **skill** for coding agents such as Claude Code or Codex, so that they make pictures, clips and whole films on their own

![The Studio, the video editor of SUPRfox](docs/images/studio.jpg)

[Install](#install-it-with-your-agent) · [What it can do](#what-it-can-do) · [Your hardware](#what-your-computer-can-do) · [Smaller cards](#smaller-cards) · [Models](#models-from-hugging-face) · [Workflows](#comfyui-workflows) · [Settings](#settings) · [Disclaimer](#disclaimer) · [License](#license)

## Install it with your agent

Open your coding agent on the computer with the graphics card and tell it:

> Set this up on my computer: https://github.com/benjhess/SUPRfox

That is all. [AGENTS.md](AGENTS.md) tells the agent the rest: it looks at your hardware, asks what you want to make and which licenses you accept, downloads what you need and proves with a first picture that everything works. It needs between half an hour and a few hours, nearly all of it for downloads.

Afterwards just say what you want: "Make a ten second clip of a lighthouse in a storm", "Remove the car from this video", "Turn these five photos into a short film with a narrator and music".

<details>
<summary>The same by hand</summary>

```bash
git clone https://github.com/benjhess/SUPRfox suprfox && cd suprfox
python3 manage.py doctor                              # what is there, what is missing
python3 manage.py install --packs starter             # ComfyUI, Python environment, first models (18 to 34 GB)
python3 manage.py start                               # http://127.0.0.1:8189
python3 manage.py test                                # a first picture through the whole chain
python3 manage.py skill install                       # for the agents on this computer
```

On Windows write `py` instead of `python3`. Python 3.9 or newer and ffmpeg have to be there, everything else comes with the installation. Details: [docs/installation.md](docs/installation.md).

</details>

## What it can do

| | | Models |
| --- | --- | --- |
| **Images** | Text to image, photo edits with several reference images, redrawing a marked area, selecting things by name, poses, upscaling | Z-Image, FLUX.3 Klein, MOSS-Image, Qwen-Image 2.1, Krea 2, Ideogram 4, ERNIE-Image, Ming-Image, GLM-Image, FLUX.2 dev |
| **Video** | Text, start image or start and end image to video, with sound. Seamless loops, longer clips by extending, Blender animations as a photoreal film | LTX-2.5, MiniMax H3 |
| **Editing videos** | Replace, add or remove things, new background, other style, swapped character, new camera angle, day to night, cutting out, lip sync, sound effects, filling a green screen, other format, slow motion, upscaling, deflickering | LTX-2.5, VOID, SAM 3.1, MatAnyone 2, InfiniteTalk, ReCamMaster, MMAudio, SeedVR2, RIFE |
| **Music** | Songs with your lyrics, instrumentals, covers. Scores as ABC and MIDI | YuE2, [ACE Music](https://acemusic.ai), MiniMax Music 3 |
| **Speech** | Voiceovers and dialogs with stage directions and adjustable pace, voices cloned from a short sample, any recording split into speech, music and effects | Fish Audio Drama 3, Bandit v2 |
| **Studio** | A timeline with any number of tracks, scenes from a storyboard, a cast that stays the same, titles, transitions, equalizer, color looks, export as MP4. Agents build and change projects through the same interface | |

Short requests in any language can be turned into full English prompts by a local language model.

| | |
| --- | --- |
| ![The image tab with two reference photos and the finished picture](docs/images/images.jpg) | ![The video tab with a start image and the finished clip](docs/images/video.jpg) |
| **Images.** The man from one photo, the lantern from another. | **Video.** A start image comes alive, with matching sound. |
| ![A marked area in a street scene](docs/images/redraw.jpg) | ![A voiceover with stage directions](docs/images/speech.jpg) |
| **Editing.** Mark an area and say what should be there. | **Speech.** A voiceover with stage directions in brackets. |

The short film in the picture of the Studio has five scenes, a narrator, music and titles. An RTX 5090 needed about 8 minutes from the storyboard to the finished MP4.

## What your computer can do

| Computer | Images | Video with sound | Editing videos | Music | Speech |
| --- | --- | --- | --- | --- | --- |
| NVIDIA, 8 GB | the smaller models, photo edits included | 10 s in 1280x704 | nearly everything, lip sync included | yes | yes |
| NVIDIA, 12 or 16 GB | nearly all models | 20 s in 1280x704, 10 s in 1920x1088 | the same, and VOID | yes | yes |
| NVIDIA, 24 or 32 GB | all models, most in full precision | the same, with more room | everything | yes | yes, quickly with 32 GB |
| Mac with Apple silicon | 1 to 3 minutes per picture | far too slow | the small tools | slowly | no |
| AMD, Intel | should work, nobody has tried it | should work, nobody has tried it | in part, nobody has tried it | should work | no |

- **Video, speech and the larger image models want 32 GB of RAM, with any card.**
- **Speed on an RTX 5090:** a picture in 5 to 15 seconds, five seconds of video in 832x448 in 15 to 30, ten seconds in 1280x704 in 45 to 50, a minute of music in 20. The first job with a model takes half a minute to two minutes longer, because it has to be loaded. By estimate, an RTX 4070 needs about 3.5 times as long and an RTX 3060 about 8 times.
- **The Studio** with cutting, titles, looks and export, and small tools such as stems, green screen and slow motion run on every computer, even without a graphics card.

Everything measured, factors for other cards, and what to do when the memory runs out: [docs/hardware.md](docs/hardware.md).

## Smaller cards

The models do not have to fit into the video memory. ComfyUI streams them from RAM while it computes, so the memory of the card limits the **size and length** of the result, hardly the choice of the model. What SUPRfox does by itself and what you can change:

- The installer measures the card and downloads the matching variant of every model: 4-bit files for 8 GB, 8-bit files from 12 GB, full precision from 24 GB. `install --tier 8` or `config set tier 8` picks a smaller class by hand.
- **32 GB of RAM matter more than a larger card** once you want video or speech. With 16 GB of RAM stay with the smaller image models and music.
- Not enough memory: a smaller picture (`--mp 0.4`), fewer seconds, then `extend` and `upscale`. The interface has the same settings.
- Try `config set comfy_args --cache-none` when the RAM fills up over a long session. More switches are in [docs/hardware.md](docs/hardware.md#switches-for-comfyui).
- A film from still images with music, titles and slow zooms needs no video model and is done in minutes on 8 GB. A narrator needs 32 GB of RAM.

## Models from Hugging Face

This repository contains no models. `manage.py` downloads them in packs, straight from their authors and from the ComfyUI team, and checks every file against its checksum. Nothing is downloaded that you did not choose, and every license is shown first.

- **Start with the bundle `starter`** (18 to 34 GB): Z-Image Turbo with its ControlNet, automatic selection, upscaler, in-between frames, deflicker. Add `ltx` for video, `h3-all` for video with exact motion and from reference images (MiniMax H3), `yue2` or `ace-flash` for music, `speech` for voices, `rewrite` for short prompts in any language.
- **"Terms to accept"** means that the authors want you to agree on Hugging Face first. You need a free account and a token with read access, the agent shows you the links.
- **Licenses differ a lot.** "Yes" in the last column means free for everything. Several models are for non-commercial use, others are free below a yearly revenue. [docs/models.md](docs/models.md) has the details and a recommendation for every purpose, [docs/model-files.md](docs/model-files.md) every single file with its folder.
- **MiniMax H3 comes with a notice.** Its license grants no rights in the EU, the UK, South Korea and the USA. You read that before the download and decide yourself: install anyway, or leave it out. [Why that is so, and how companies get a license of their own](docs/models.md#minimax-h3-install-anyway).

GB is the download for the smallest and the largest class of cards.

<!-- tables: tools/catalog.py docs -->

| Pack | Model | GB | From Hugging Face | Commercial use |
| --- | --- | --- | --- | --- |
| `zimage-turbo` | Z-Image Turbo | 8.3 to 20.7 | [Comfy-Org/z_image_turbo](https://huggingface.co/Comfy-Org/z_image_turbo) | yes |
| `zimage` | Z-Image | 10.0 to 20.7 | [Comfy-Org/z_image](https://huggingface.co/Comfy-Org/z_image), [Comfy-Org/z_image_turbo](https://huggingface.co/Comfy-Org/z_image_turbo) | yes |
| `zimage-control` | Z-Image Turbo Fun ControlNet | 2.0 | [alibaba-pai/Z-Image-Turbo-Fun-Controlnet-Union-2.1](https://huggingface.co/alibaba-pai/Z-Image-Turbo-Fun-Controlnet-Union-2.1) | yes |
| `moss` | MOSS-Image SFT | 13.3 to 20.5 | [Comfy-Org/MOSS-Image](https://huggingface.co/Comfy-Org/MOSS-Image) | yes |
| `klein` | FLUX.3 Image Klein | 11.0 to 16.3 | [black-forest-labs/flux-3-image-klein-comfy](https://huggingface.co/black-forest-labs/flux-3-image-klein-comfy) (terms to accept), [Comfy-Org/Krea-2](https://huggingface.co/Comfy-Org/Krea-2), [Comfy-Org/MOSS-Image](https://huggingface.co/Comfy-Org/MOSS-Image) | below USD 5M a year |
| `klein-base` | FLUX.3 Image Klein Base | 11.0 to 16.3 | [black-forest-labs/flux-3-image-klein-comfy](https://huggingface.co/black-forest-labs/flux-3-image-klein-comfy) (terms to accept), [Comfy-Org/Krea-2](https://huggingface.co/Comfy-Org/Krea-2), [Comfy-Org/MOSS-Image](https://huggingface.co/Comfy-Org/MOSS-Image) | below USD 5M a year |
| `klein-enhance` | FLUX.3 prompt upsampler | 6.7 | [black-forest-labs/flux-3-image-klein-comfy](https://huggingface.co/black-forest-labs/flux-3-image-klein-comfy) (terms to accept) | below USD 5M a year |
| `krea` | Krea 2 Turbo | 13.2 to 18.7 | [Comfy-Org/Krea-2](https://huggingface.co/Comfy-Org/Krea-2) | below USD 1M a year |
| `krea-raw` | Krea 2 Raw | 18.3 | [Comfy-Org/Krea-2](https://huggingface.co/Comfy-Org/Krea-2) | below USD 1M a year |
| `qwen` | Qwen-Image 2.1 | 14.2 to 24.3 | [Comfy-Org/Qwen-Image-2.1](https://huggingface.co/Comfy-Org/Qwen-Image-2.1) | no |
| `qwen-turbo` | Qwen-Image 2.1 Turbo | 14.2 to 24.3 | [Comfy-Org/Qwen-Image-2.1](https://huggingface.co/Comfy-Org/Qwen-Image-2.1) | no |
| `ideogram4` | Ideogram 4 | 17.6 to 28.2 | [Comfy-Org/Ideogram-4](https://huggingface.co/Comfy-Org/Ideogram-4), [Comfy-Org/Qwen-Image-2.1](https://huggingface.co/Comfy-Org/Qwen-Image-2.1), [Comfy-Org/MOSS-Image](https://huggingface.co/Comfy-Org/MOSS-Image) | no |
| `ideogram46` | Ideogram 4.6 dev | 17.1 to 20.1 | [ideogram-ai/Ideogram-4.6-dev-Comfy](https://huggingface.co/ideogram-ai/Ideogram-4.6-dev-Comfy) (terms to accept), [Comfy-Org/Qwen-Image-2.1](https://huggingface.co/Comfy-Org/Qwen-Image-2.1), [Comfy-Org/MOSS-Image](https://huggingface.co/Comfy-Org/MOSS-Image) | below USD 1M a year |
| `ernie` | ERNIE-Image | 24.1 | [Comfy-Org/ERNIE-Image](https://huggingface.co/Comfy-Org/ERNIE-Image), [Comfy-Org/MOSS-Image](https://huggingface.co/Comfy-Org/MOSS-Image) | yes |
| `ernie-turbo` | ERNIE-Image Turbo | 24.1 | [Comfy-Org/ERNIE-Image](https://huggingface.co/Comfy-Org/ERNIE-Image), [Comfy-Org/MOSS-Image](https://huggingface.co/Comfy-Org/MOSS-Image) | yes |
| `ernie-enhance` | ERNIE-Image prompt enhancer | 6.9 | [Comfy-Org/ERNIE-Image](https://huggingface.co/Comfy-Org/ERNIE-Image) | yes |
| `ming` | Ming-Image 0.2 Design | 19.2 to 25.9 | [Comfy-Org/Ming-Image](https://huggingface.co/Comfy-Org/Ming-Image) | yes |
| `flux2` | FLUX.2 dev | 50.8 to 56.6 | [Comfy-Org/flux2-dev](https://huggingface.co/Comfy-Org/flux2-dev), [Comfy-Org/MOSS-Image](https://huggingface.co/Comfy-Org/MOSS-Image) | not the model, its pictures yes |
| `glm` | GLM-Image | 35.8 | [zai-org/GLM-Image](https://huggingface.co/zai-org/GLM-Image) | yes |
| `h3image` | MiniMax H3 Image | 29.6 to 38.0 | [Comfy-Org/MiniMax-H3-Image](https://huggingface.co/Comfy-Org/MiniMax-H3-Image), [Comfy-Org/MiniMax-H3](https://huggingface.co/Comfy-Org/MiniMax-H3), [akatz-ai/MiniMax-H3-Image-Character-Swap-LoRA](https://huggingface.co/akatz-ai/MiniMax-H3-Image-Character-Swap-LoRA) | no rights in EU, UK, South Korea, USA |
| `ltx` | LTX-2.5 | 36.9 to 39.7 | [Lightricks/LTX-2.5](https://huggingface.co/Lightricks/LTX-2.5) (terms to accept) | below USD 10M a year |
| `ltx-enhance` | Prompt enhancer of the LTX template | 5.2 | [Comfy-Org/gemma-4](https://huggingface.co/Comfy-Org/gemma-4) | yes |
| `ltx-layout` | LTX Layout to Render | 1.3 | [Lightricks/LTX-2.5-22b-IC-LoRA-Layout-To-Render](https://huggingface.co/Lightricks/LTX-2.5-22b-IC-LoRA-Layout-To-Render) (terms to accept) | below USD 10M a year |
| `h3` | MiniMax H3 | 37.0 to 42.0 | [Comfy-Org/MiniMax-H3](https://huggingface.co/Comfy-Org/MiniMax-H3) | no rights in EU, UK, South Korea, USA |
| `h3-ref` | MiniMax H3 Reference | 37.0 to 42.0 | [Comfy-Org/MiniMax-H3](https://huggingface.co/Comfy-Org/MiniMax-H3), [lightx2v/Minimax-h3-Turbo](https://huggingface.co/lightx2v/Minimax-h3-Turbo) | no rights in EU, UK, South Korea, USA |
| `h3-control` | MiniMax H3 Fun ControlNet | 4.5 | [Comfy-Org/MiniMax-H3](https://huggingface.co/Comfy-Org/MiniMax-H3) | no rights in EU, UK, South Korea, USA |
| `yue2` | YuE2 3B | 4.0 to 7.8 | [Comfy-Org/YuE2](https://huggingface.co/Comfy-Org/YuE2) | no |
| `yue2-ftw` | YuE2 FTW 4.6B | 9.8 | [goldhub/YuE2-RS-FTW-4.6B_v2](https://huggingface.co/goldhub/YuE2-RS-FTW-4.6B_v2) | no |
| `cover` | SheetSage 2 | 1.4 | [Comfy-Org/YuE2](https://huggingface.co/Comfy-Org/YuE2) | no |
| `ace-flash` | ACE Music V1 Flash | 6.9 | [Comfy-Org/ACE-Music-V1-Flash](https://huggingface.co/Comfy-Org/ACE-Music-V1-Flash) | below USD 500,000 a year |
| `minimax-music3` | MiniMax Music 3 | 11.9 to 21.8 | [Comfy-Org/MiniMax-Music-3](https://huggingface.co/Comfy-Org/MiniMax-Music-3) | below USD 20M a year, show the name |
| `speech` | Drama 3 | 27.7 to 30.2 | [PedroMarinhoDev/Drama-3-ComfyUI](https://huggingface.co/PedroMarinhoDev/Drama-3-ComfyUI), [PedroMarinhoDev/Qwen3-ASR-ComfyUI](https://huggingface.co/PedroMarinhoDev/Qwen3-ASR-ComfyUI) | below USD 500,000 a year |
| `vedit-ltx` | LTX editing LoRAs | 4.4 | [Alissonerdx/EditAnything](https://huggingface.co/Alissonerdx/EditAnything), [Lightricks/LTX-2.5-22b-IC-LoRA-Clean-Plate](https://huggingface.co/Lightricks/LTX-2.5-22b-IC-LoRA-Clean-Plate) (terms to accept), [Lightricks/LTX-2.5-22b-IC-LoRA-Day-To-Night](https://huggingface.co/Lightricks/LTX-2.5-22b-IC-LoRA-Day-To-Night) (terms to accept), [Lightricks/LTX-2.3-22b-IC-LoRA-In-Outpainting](https://huggingface.co/Lightricks/LTX-2.3-22b-IC-LoRA-In-Outpainting) (terms to accept) | below USD 10M a year |
| `vedit-h3` | H3 editing LoRAs | 3.4 to 5.1 | [Alissonerdx/Minimax-H3-ComfyUI](https://huggingface.co/Alissonerdx/Minimax-H3-ComfyUI), [akatz-ai/MiniMax-H3-Character-Swap-LoRA](https://huggingface.co/akatz-ai/MiniMax-H3-Character-Swap-LoRA), [Cseti/MiniMax-H3_Ref2VA-LoRA-CrossView-Warp_v1](https://huggingface.co/Cseti/MiniMax-H3_Ref2VA-LoRA-CrossView-Warp_v1), [Comfy-Org/MoGe](https://huggingface.co/Comfy-Org/MoGe) | no rights in EU, UK, South Korea, USA |
| `void` | VOID | 32.5 | [Comfy-Org/void-model](https://huggingface.co/Comfy-Org/void-model) | yes |
| `foley` | MMAudio | 5.6 | [Kijai/MMAudio_safetensors](https://huggingface.co/Kijai/MMAudio_safetensors), [nvidia/bigvgan_v2_44khz_128band_512x](https://huggingface.co/nvidia/bigvgan_v2_44khz_128band_512x) | no |
| `foley-ltx` | LTX Foley | 0.2 | [Lightricks/LTX-2.3-22b-LoRA-Foley-V2A](https://huggingface.co/Lightricks/LTX-2.3-22b-LoRA-Foley-V2A) (terms to accept) | below USD 10M a year |
| `lipsync` | InfiniteTalk | 31.3 | [Kijai/WanVideo_comfy](https://huggingface.co/Kijai/WanVideo_comfy), [Kijai/wav2vec2_safetensors](https://huggingface.co/Kijai/wav2vec2_safetensors), [Comfy-Org/Wan_2.1_ComfyUI_repackaged](https://huggingface.co/Comfy-Org/Wan_2.1_ComfyUI_repackaged) | yes |
| `recam` | ReCamMaster | 10.0 | [Kijai/WanVideo_comfy](https://huggingface.co/Kijai/WanVideo_comfy), [Comfy-Org/Wan_2.1_ComfyUI_repackaged](https://huggingface.co/Comfy-Org/Wan_2.1_ComfyUI_repackaged) | yes |
| `upscale` | SeedVR2 7B and Real-ESRGAN | 5.3 to 8.9 | [Comfy-Org/SeedVR2](https://huggingface.co/Comfy-Org/SeedVR2), [Comfy-Org/Real-ESRGAN_repackaged](https://huggingface.co/Comfy-Org/Real-ESRGAN_repackaged) | yes |
| `select` | SAM 3.1 and BiRefNet | 2.4 | [Comfy-Org/sam3.1](https://huggingface.co/Comfy-Org/sam3.1), [Comfy-Org/BiRefNet-v2](https://huggingface.co/Comfy-Org/BiRefNet-v2) | yes, not military |
| `rewrite` | Qwen 3.5 9B | 7.3 to 9.7 | [Comfy-Org/MOSS-Image](https://huggingface.co/Comfy-Org/MOSS-Image) | yes |
| `interpolate` | FILM and RIFE | 0.1 | [Comfy-Org/frame_interpolation](https://huggingface.co/Comfy-Org/frame_interpolation) | yes |
| `deflicker` | RAFT | < 0.1 | [Comfy-Org/void-model](https://huggingface.co/Comfy-Org/void-model) | yes |
| `stems` | Bandit v2 | 0.4 | zenodo.org | yes, share alike |
| `matte` | MatAnyone 2 | 0.1 | github.com | no |

<!-- end of tables -->

## ComfyUI workflows

[workflows/](workflows/README.md) holds the graph behind every important command as a JSON file for ComfyUI: open it there, or send it to the API. SUPRfox itself does not need the folder, it builds the graphs and fits them to your card, the size and the length.

Apart from the nodes that come with ComfyUI, two kinds are used, and `manage.py` installs both:

- SUPRfox's own nodes in [comfy_nodes/](comfy_nodes): stems, faster speech, green screen, blending a redrawn area into its surroundings, GLM-Image, scores for YuE2, LoRA training and help for other packs
- up to six node packs by others, each only for the function that needs it, in a fixed version: [catalog/software.json](catalog/software.json)

## Settings

`python3 manage.py config list` shows everything, `config set NAME VALUE` changes it. These are the ones people ask for:

| Setting | What for |
| --- | --- |
| `home`, `models_dir` | another drive for the installation or only for the models |
| `tier` | the memory class that decides which model variants are used |
| `comfy_args` | extra switches for ComfyUI |
| `studio_listen` | `0.0.0.0` opens the web interface to the local network. **There is no login**, everyone in the network can then use it. Never open it to the internet |
| `comfy_url`, `studio_url` | the graphics card is in another computer |

All settings, environment variables and ports: [docs/configuration.md](docs/configuration.md). Problems: `python3 manage.py doctor` and [docs/troubleshooting.md](docs/troubleshooting.md).

## Tested on

| System | Tested |
| --- | --- |
| Windows 11, NVIDIA RTX 5090, 32 GB of RAM | everything was built and used here. Installation, services and the main functions were tested again from a fresh copy of this repository. Smaller cards were simulated on this computer by limiting the memory |
| macOS 26, Apple M1 Max, 64 GB | installation, images, selection, redrawing areas, upscaling, video tools, music, stems, the Studio. Not video generation |
| Ubuntu 24.04 in WSL 2, NVIDIA RTX 5090, 15 GB of RAM | installation from a fresh copy, services, autostart, all node packs, images, selection, redrawing areas, upscaling, video tools, cutting out people, sound effects, music, stems, short LTX clips. Not speech, not the large models |
| Debian 12 in a container, without a graphics card | installation, services, web interface, the tools that run on the CPU, export |

Linux without Windows around it uses the same code and the same packages, but nobody has tried it with a graphics card yet. AMD and Intel cards have not been tried at all. Reports are welcome, please attach the output of `python3 manage.py doctor --json`.

## Privacy

Everything runs on your computer: no account, no telemetry, no cloud service. The internet is only used for downloads: huggingface.co, github.com, pypi.org, pytorch.org and, for one model, zenodo.org. Nothing you type or make is sent anywhere. The web interface listens on 127.0.0.1 unless you open it.

Please clone voices only of people who agreed, and do not make sexual or degrading pictures of real people.

## Changing the code

[docs/development.md](docs/development.md) explains the structure, how to add a model, and the tests, which need neither a graphics card nor models: `python3 manage.py test --units`.

## Disclaimer

SUPRfox is free software and comes **as is, without any warranty. You use it at your own risk.** As far as the law allows, Benjamin Hesse is not liable for any damage or loss that comes from using it or from not being able to use it. That includes lost data, damaged hardware, costs of any kind, claims of third parties, and whatever a coding agent does on your computer while it installs or uses SUPRfox.

- **You answer for what you make.** Follow the laws where you live and respect the rights of others: copyright, trademarks, the right to one's own image and voice, and the duty to label AI content where there is one.
- **The models come from other people.** They can produce wrong, offensive or protected content. Nobody here vouches for what they were trained on or what they put out. Check the license of a model before you publish or sell a result.
- **No affiliation.** SUPRfox has no connection to ComfyUI, Hugging Face or the makers of the models. Names and trademarks belong to their owners.
- **No promises.** Nothing in this repository is legal advice, and nobody is entitled to support, updates or fixes.

The legal text behind this is in sections 15 to 17 of the [GNU Affero General Public License](LICENSE).

## License

SUPRfox is made by Benjamin Hesse and published under the [GNU Affero General Public License, version 3](LICENSE) (AGPL-3.0). You may use it, change it and pass it on, also commercially. The main condition: if you pass it on, or let others use your changed version over a network, you have to give them the source code under the same license. That is about the program, not about the pictures, videos and songs you make with it.

ComfyUI and the node packs have licenses of their own, listed in [THIRD_PARTY.md](THIRD_PARTY.md), and so have the models, listed in [docs/models.md](docs/models.md#licenses-what-the-user-has-to-decide). **What you may do with a result is decided by the license of the model that made it.** Speech: Built with Fish Audio.

Thanks to the people behind ComfyUI and to everyone who publishes open models.
