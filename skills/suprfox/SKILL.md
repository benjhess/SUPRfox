---
name: suprfox
description: Create and edit images, videos, music and speech locally on the user's own GPU with SUPRfox (ComfyUI underneath, no cloud, no fees). Use it for text to image, photo edits with reference images, inpainting, automatic selection, upscaling, text or image to video with sound, seamless loops, extending clips, editing existing videos (replace, add or remove things, new background, style, character, camera angle, day to night, cut out, lip sync, sound effects, green screen, reframing, slow motion, upscaling), songs, instrumentals and covers, voiceovers and dialog with cloned voices, splitting sound into speech, music and effects, and whole films from a storyboard in its video editor, the Studio. Also use it to check, start or extend a local SUPRfox installation.
license: AGPL-3.0-only
---

# SUPRfox

SUPRfox runs open models for images, video, music and speech on the user's own GPU. Three ways lead to the same queue:

- `scripts/suprfox.py`: the command line for everything that is generated. Plain Python 3.9 or newer, no packages. **Your normal way.**
- `scripts/studio.py`: projects, storyboards and export in the Studio, the video editor of the web interface, and the search in everything that was made before.
- The web interface (default http://127.0.0.1:8189) for the user. Your jobs show up there too, marked as coming from an AI agent, and the user can load their settings and run them again.

ComfyUI does the computing. It may run on this computer or on another one in the network. Paths in this file are relative to the skill folder.

## Start here

```bash
python3 scripts/suprfox.py status
```

It names the GPU, free memory, the queue, what is ready and which pack brings the rest (`--json` for parsing). Use `python` or `py` on Windows.

- **Not reachable:** start it on the GPU machine with `python3 manage.py start`, in the SUPRfox repository (`python3 manage.py config get repo` or the field `repo` in `~/.suprfox/config.json` says where it is). `manage.py doctor` finds what is broken.
- **GPU in another computer:** set `COMFY_HOST=http://ADDRESS:8188` and `SUPRFOX_URL=http://ADDRESS:8189`, or put `comfy_url` and `studio_url` into `~/.suprfox/config.json`.
- **Model missing:** the error ends with a line `HINT: ... manage.py models add PACK`. Packs are several GB and carry licenses, so tell the user the size and the license and get a yes before you download.
- **Nothing installed at all:** `AGENTS.md` in the repository, https://github.com/benjhess/SUPRfox, describes the setup.

Files that go through ffmpeg (loops, extending, all video edits, stems of videos, looks) need `ffmpeg` and `ffprobe` on the computer that runs the script.

## Rules

1. **One queue for everybody.** Look at `status` before a long job. The user may be rendering. Never call `interrupt` or `free` while someone else's job is running. A second ComfyUI of the user on the same computer shares the card, and `status` does not see its queue.
2. **Small first.** Try the idea at low resolution (`--mp 0.2` to `0.4` for video), show it, then render in full size with the same prompt and seed.
3. **Look before you show.** Open every image. For videos extract a few frames (`ffmpeg -i clip.mp4 -vf "fps=1,scale=480:-1,tile=5x1" -frames:v 1 sheet.png`). You cannot hear: for sound say what you measured and let the user listen.
4. **Keep jobs of one model together.** Switching models costs 15 to 45 seconds of loading, with video models up to 100.
5. **Respect the licenses, and leave the decision to the user.** Several models forbid commercial use, see [Licenses](#licenses). Say once what a license says, then do what the user chooses. MiniMax H3 (`h3`, `h3-ref`, `h3image`, everything that needs the packs `h3*` and `vedit-h3`) grants no rights in the EU, the UK, South Korea and the USA. Offer it all the same where it does the job better: before the download `manage.py` shows the notice and asks "Install anyway?". Once it is installed, that question is answered. Use it like any other model.
6. **Real people.** No sexual or degrading content of real people, nothing sexual that involves minors, voices only with the consent of their owner. The packs with `uncensored` in the name are for users who asked for them.
7. **The original stays.** Every edit writes a new file. Tell the user where it is.

## What does what

| The user wants | Command | Details |
| --- | --- | --- |
| a picture from a description | `image "PROMPT"` | `references/images.md` |
| to change a photo, combine pictures, keep a person or product | `edit photo.png "PROMPT" --ref other.png` | `references/images.md` |
| to change only one area | `select photo.png --text "jacket"` for the mask, then `inpaint photo.png mask.png "PROMPT"` | `references/images.md` |
| a larger, sharper picture | `upscale photo.png --scale 2` | `references/images.md` |
| a video from text, an image, or a start and an end image | `t2v "PROMPT"`, `i2v start.png "PROMPT"`, `flf2v start.png end.png "PROMPT"` | `references/video.md` |
| a seamless loop | add `--loop` | `references/video.md` |
| a clip to go on | `extend clip.mp4 "What happens next"` | `references/video.md` |
| to turn a Blender animation into a photoreal film | `layout playblast.mp4 "PROMPT" --first look.png` | `references/video.md` |
| to change an existing video | `vedit clip.mp4 "PROMPT" --op replace` and 15 more types of edit | `references/video-editing.md` |
| a song, an instrumental, a cover | `music "STYLE" --lyrics-file song.txt` | `references/music.md` |
| a voiceover, a dialog, a cloned voice | `speech "TEXT" --voice sample.wav` | `references/speech.md` |
| speech, music and effects of a recording as separate tracks | `stems film.mp4` | `references/speech.md` |
| a color mood on a picture or video | `grade clip.mp4 --look amberteal` | `references/studio.md` |
| a whole film with scenes, titles and music | `studio.py storyboard board.json` | `references/studio.md` |
| to train a LoRA | `caption`, `lora-train` | `references/lora.md` |
| something that was made before | `studio.py history paper lanterns` | `references/api.md` |
| to use SUPRfox from other software | HTTP | `references/api.md` |

Read the page of the area before the first job in it. Prompts look different for every model, and most disappointing results come from the wrong form.

## Choosing a model

Without `--model` the first installed model of a fixed order runs (`status` marks it with `*`, the output names it). Two habits help: take the default for drafts, and name the model as soon as a series has to look the same.

- **Pictures:** `zimage-turbo` is quick and light, but it cannot look at pictures: it makes new ones and redraws marked areas. To change a photo by instruction take one of the next three. `klein` keeps faces when editing. `qwen` edits most precisely and leaves the rest alone. `moss` looks most like a photo. `ideogram46` for design and lettering. `h3image` for up to 4 megapixels and edits with up to 8 images.
- **Video:** `ltx` makes picture and sound in one go and is quick. `h3` keeps more exactly to motion, timing and keyframes, `h3-ref` works from reference images, videos and voices, both take about 15 times as long. All of them want 32 GB of RAM more than a large card.
- **Music:** `yue2` writes a score you can edit, `ace-flash` sings the lyrics most reliably and runs up to ten minutes.
- **Speech:** Drama 3, needs an NVIDIA card.

## Licenses

Ask what the results are for before you choose a model for paid work. A model belongs to the pack of the same name, a variant such as `flux2-turbo` to its base. The amounts are the yearly revenue of the user or their company.

<!-- tables: tools/catalog.py docs -->

| Commercial use of the results | Packs |
| --- | --- |
| yes | `zimage-turbo`, `zimage`, `zimage-control`, `moss`, `ernie`, `ernie-turbo`, `ernie-enhance`, `ming`, `glm`, `ltx-enhance`, `upscale`, `rewrite`, `interpolate`, `deflicker`, `void`, `lipsync`, `recam` |
| yes, not military | `select` |
| yes, share alike | `stems` |
| below USD 20M a year, show the name | `minimax-music3` |
| below USD 10M a year | `ltx`, `ltx-layout`, `vedit-ltx`, `foley-ltx` |
| below USD 5M a year | `klein`, `klein-base`, `klein-enhance` |
| below USD 1M a year | `krea`, `krea-raw`, `ideogram46` |
| below USD 500,000 a year | `ace-flash`, `speech` |
| no | `qwen`, `qwen-turbo`, `ideogram4`, `matte`, `yue2`, `yue2-ftw`, `cover`, `foley` |
| not the model, its pictures yes | `flux2` |
| no rights in EU, UK, South Korea, USA | `h3image`, `h3`, `h3-ref`, `h3-control`, `vedit-h3` |

<!-- end of tables -->

The packs with `uncensored` in the name have the limits of the model they are made from, and some state no license at all. All terms with links are in `docs/models.md` in the repository, `manage.py models list` shows the short form.

## Prompts

The models want English and detail: subject, action, setting, light, camera, and for video also sound and speech. Write the prompt yourself in the form of the reference page, that beats every shortcut. If the pack `rewrite` is installed, `--rewrite` lets a local language model turn a short request in any language into the right form, which is handy when you pass on the user's words. The line `Prompt: ...` shows what the model got. Text in quotation marks stays as it is.

## Output

- Files go to `--out` (default `./suprfox-output`). Their paths are the last lines of the output, intermediate steps lie in `parts/` below it.
- The output names the seed. Same seed, prompt and size give the same picture. Without `--seed` every run differs.
- Machine-readable lines start with `MUSIC {`, `SPEECH {`, `STEMS {`, `VEDIT {`, `EXTEND {`, `VSELECT {`, `VOICE {` or `CAPTIONS [`.
- Exit code 0 is success. Errors go to stderr as `ERROR: ...`, often followed by `HINT: ...`.
- `--dry-run` prints the ComfyUI graph instead of running it. `--timeout SECONDS` limits the computing time you wait for, the job itself goes on. Time in line behind other jobs does not count. `--free` unloads the models afterwards.
- Long jobs: run the command in the background and wait for it to end. The script waits for the queue by itself.

## When something goes wrong

- **Out of memory:** lower `--mp`, shorten `--seconds`, or `suprfox.py free` and try again. `docs/hardware.md` in the repository has the limits per card and the switches for small ones.
- **"ComfyUI has crashed":** it still answers, but computes nothing any more, usually because the RAM was full. `manage.py restart comfyui --force` on the GPU machine, then start the lost jobs again.
- **First run slow:** loading. The second run with the same model shows the real speed.
- **The connection broke:** the job goes on in ComfyUI. The result is in ComfyUI's output folder under `suprfox/` and in the history of the web interface.
- **A node is missing:** the error names the command, `manage.py update` for SUPRfox's own nodes and `manage.py nodes add NAME` for third-party packs, on the GPU machine. Then `manage.py restart comfyui`.
- Everything else: `docs/troubleshooting.md` in the repository and `manage.py logs comfyui`.
