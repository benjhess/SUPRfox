# Troubleshooting

Always start with these two. They name the problem and the fix in most cases.

```bash
python3 manage.py doctor
python3 manage.py logs comfyui -n 200
```

- [Installation](#installation)
- [Starting](#starting)
- [Memory](#memory)
- [Results](#results)
- [Web interface](#web-interface)
- [Reporting a bug](#reporting-a-bug)

## Installation

| What you see | Cause and fix |
| --- | --- |
| `CPU only` in `doctor` although there is a card | PyTorch without support for it. Update the driver (NVIDIA 580 or newer), then `manage.py install --torch reinstall` |
| Python 3.13 is missing | Install `uv`, it brings Python 3.13 along, or install Python 3.13 yourself, then repeat `install` |
| "Other files with these names are already there" | A model of the same name in another version. Nothing was overwritten. Rename or move the old one, after asking when it does not come from SUPRfox |
| "... cannot run on this computer, it needs an NVIDIA card" | Drama 3 (`speech`) computes with CUDA only. Bundles leave it out by themselves |
| Not enough disk space | `--home` on another drive, or a smaller choice of packs. `manage.py models list` shows sizes |
| Access denied, with links to Hugging Face | The author wants the terms accepted, see [models.md](models.md#restricted-downloads). The user has to do that |
| Terms accepted, still denied | The token belongs to another account, or it is a fine-grained token without the right "Read access to contents of all public gated repos" |
| A download stops | Run the same command again, it continues. Behind a slow connection use `--parallel 1 --connections 2` |
| Checksum wrong | The file was damaged on the way and put aside as `NAME.damaged`. Delete that one and run the command again |
| A pinned file no longer exists | The author removed it. `manage.py` then tries the newest one and compares the checksum. If that fails too: `python3 tools/catalog.py check PACK`, and look for a newer version of this repository |
| Packages collide after installing other node packs | `manage.py install` repeats the PyTorch and ComfyUI steps and puts the tested versions back |

## Starting

| What you see | Cause and fix |
| --- | --- |
| "Another ComfyUI is running at ..." | A ComfyUI from another folder uses the port. The user chooses: stop it, use it, or a port of its own for SUPRfox: [installation.md](installation.md#using-an-existing-comfyui) |
| Port 8188 or 8189 is in use | Another program has it. Choose other ports: `config set comfy_url http://127.0.0.1:8288`, `config set studio_port 8289` |
| ComfyUI does not answer in time | The first start after an installation can take minutes. `manage.py start --wait 600` |
| It ends right after the start | The last lines of the log are in the output. Usually a missing package or a driver problem |
| `Failed to find C compiler` on Linux | PyTorch wants to build kernels while computing. SUPRfox's own nodes switch that off, so they are missing or older than this repository: `manage.py update`, then `manage.py restart comfyui` |
| Everything stopped by itself in WSL | Windows ends Linux shortly after its last window is closed: [installation.md](installation.md#windows) |
| "A node is missing" when generating | `manage.py update` for SUPRfox's own nodes, `manage.py nodes add NAME` for others, then `manage.py restart comfyui`. If it is installed but does not load, the log has the import error (search for `IMPORT FAILED`) |
| `No module named ...` when generating | A Python package is missing in ComfyUI's environment, for example because the environment was created again. `manage.py update` brings what the installed models need, then `manage.py restart comfyui` |
| A model was downloaded, but ComfyUI does not see it | It lies in another folder than ComfyUI reads. Compare `config get models_dir` with the paths at the top of ComfyUI's log |

## Memory

`docs/hardware.md` explains how the memory is used and what each card can do.

| What you see | Cause and fix |
| --- | --- |
| `out of memory`, `CUDA error` while generating | Less resolution (`--mp`) or length (`--seconds`), close other programs that use the card (browser with videos, games), `suprfox.py free`, then again |
| It only happens after several different models | `suprfox.py free`, or start ComfyUI with `config set comfy_args --cache-none` |
| The computer freezes or swaps, ComfyUI disappears without an error | RAM is full, not VRAM. Close programs, use a smaller tier (`config set tier 12`, then `models add PACK`), give the system more swap space (page file on Windows at least 32 GB) |
| Drama 3: `cuMemHostAlloc` or `out of memory` when loading | It wants to lock 25 GB of RAM. SUPRfox only asks for that with 40 GB of RAM and more. If other programs need the RAM, set `SUPRFOX_DRAMA3_PIN=0`, see `speech.md` in the skill |
| "ComfyUI has crashed and computes nothing any more" | Its web server still answers, but the part that computes has ended. `manage.py restart comfyui --force`, then start the job again, smaller or alone if the memory was the reason |
| Memory stays occupied after a crash | `manage.py restart comfyui` |
| Everything got slow | Look at `status`: another job may be running, or the VRAM is used by another program. A model that does not fit is streamed from RAM, that costs speed |

## Results

| What you see | Cause and fix |
| --- | --- |
| Black or noisy pictures | A number format the card cannot compute. Try another one: `config set tier 24`, then `models add PACK` (bf16, larger), or `tier 8` (nvfp4). Up to tier 16 the smallest installed variant runs, above that the most precise one |
| Prompt is ignored | The model wants another form of prompt. Read its page in `skills/suprfox/references/`, or use `--rewrite` |
| Faces or hands break in videos | More resolution, shorter clips, less movement per clip |
| No sound in a video | Describe the sound in the prompt. LTX makes sound from the text only |
| Transposed music sounds hollow, HDR videos look pale | This ffmpeg lacks `rubberband` or `zscale`. A full build has them: `ffmpeg-full` from Homebrew, `Gyan.FFmpeg` on Windows |
| Export fails with an error about `libx264` | This ffmpeg cannot write H.264, install a full build |

## Web interface

| What you see | Cause and fix |
| --- | --- |
| "Unknown host name" | The page was opened under a name the server does not know: `manage.py config set studio_hosts NAME`, then `manage.py restart studio` |
| Other devices cannot open it | `config set studio_listen 0.0.0.0`, restart, and allow port 8189 in the firewall |
| A model says "not installed" | `manage.py models add PACK`, the name is shown there. The page notices it within a minute |
| The old interface after an update | Reload without cache (Ctrl or Cmd, Shift, R) |
| Wrong language | Switch at the top right (EN, DE) |
| A job hangs | Cancel it in the queue. If ComfyUI no longer reacts: `manage.py restart comfyui --force` |

After a restart of ComfyUI its queue is empty. Jobs that were running show an error and can be started again from the history with their settings.

## Reporting a bug

Please include the output of `manage.py doctor --json`, the last 100 lines of the log and the command or the settings of the job. Look through the text first: it contains folder names, and logs contain prompts.
