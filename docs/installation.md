# Installation in detail

`AGENTS.md` has the short way. This page explains what happens there, and what to do when the machine is not the standard case.

- [What gets installed where](#what-gets-installed-where)
- [Requirements](#requirements)
- [The steps](#the-steps)
- [Windows](#windows), [Linux](#linux), [macOS](#macos)
- [Using an existing ComfyUI](#using-an-existing-comfyui)
- [GPU in another computer](#gpu-in-another-computer)
- [Installing by hand](#installing-by-hand)
- [Updating, moving, removing](#updating-moving-removing)

## What gets installed where

```
~/SUPRfox/                 "home", choose another place with --home
  ComfyUI/                   the engine, in the tested version
    custom_nodes/suprfox/  SUPRfox's own nodes
    models/                  the model files, by far the largest part
  venv/                      Python with PyTorch and all packages
  data/                      projects, history, log, uploads and results of the web interface
  logs/                      comfyui.log, studio.log
~/.suprfox/config.json     the settings
```

The repository stays where it was cloned. The web server and the command line run from there, so do not delete it after the installation. A clone called `suprfox` in the home folder is the same folder as `~/SUPRfox` on Windows and macOS. That is fine, git ignores the installation in there, just never run `git clean -x`. Nothing is installed system-wide, no administrator rights are needed, except for ffmpeg and drivers.

## Requirements

| | Minimum | Comfortable |
| --- | --- | --- |
| Graphics card | NVIDIA RTX with 8 GB | 16 GB and more |
| Others | Apple silicon with 16 GB, see [hardware.md](hardware.md). AMD (RX 7000, RX 9000) and Intel Arc are prepared, but untested | |
| Driver | NVIDIA 580 or newer (`nvidia-smi` shows it) | |
| RAM | 16 GB for images, 32 GB for video and speech | 64 GB |
| Disk | software: 2 GB on a Mac, 9 GB with NVIDIA, more than 20 GB with AMD. Models: 18 to 34 GB for the bundle `starter` | an SSD with 200 GB free |
| Download | software: 1 to 4 GB, 7 GB with AMD on Linux. Models: as many GB as they take on the disk | |
| Software | Python 3.9 or newer to start `manage.py`, ffmpeg with ffprobe | git, [uv](https://docs.astral.sh/uv/) |

Downloads need no additional space, every file is written to its place right away. What grows with use are the results, in `data` and in ComfyUI's folder `output`.

`manage.py` itself needs only the standard library. The environment for ComfyUI gets Python 3.13 (3.12 works too). With `uv` on the machine that Python is downloaded automatically, otherwise it has to be installed.

## The steps

```bash
python3 manage.py doctor
python3 manage.py install --dry-run --packs starter
python3 manage.py install --packs starter --yes
python3 manage.py start
python3 manage.py test
python3 manage.py skill install
```

1. **`doctor`** checks everything and names a fix for each problem. It changes nothing. On an empty machine it reports that ComfyUI is missing, that is what the next step solves.
2. **`install --dry-run`** shows hardware, memory tier, folders, versions, every file to download with its size, and the license terms.
3. **`install`** downloads ComfyUI in the pinned version, creates the environment, installs PyTorch for the card, copies the nodes and downloads the models. It can be repeated at any time and continues where it stopped. Useful options: `--home FOLDER`, `--packs none` (no models yet), `--tier 12`, `--lan` (open the web interface to the local network), `--torch latest` or `--torch reinstall`.
4. **`start`** runs ComfyUI and the web server in the background and waits until both answer. `status`, `stop`, `restart` and `logs comfyui` or `logs studio` do what they say. `autostart on` starts them when the user signs in.
5. **`test`** creates one real picture through the whole chain and says where it is.
6. **`skill install`** copies the skill to every coding agent it finds (`~/.claude/skills`, `~/.codex/skills`, `~/.agents/skills`). `--target FOLDER` picks another place, `--link` links instead of copying.

Exit code 3 means that the user has to decide something: license terms, an access token, a confirmation. The text says what.

**Long downloads:** run `install` in the background and watch its output. Agents often have a time limit per command, and an aborted download continues with the next call anyway. Installing in two parts helps: first `--packs none`, then `models add`.

## Windows

- Use `py manage.py …` or `python manage.py …`. SUPRfox was built and tested on Windows 11. Windows 10 should work with NVIDIA cards but was not tested, AMD cards need Windows 11.
- `winget install Python.Python.3.13`, `winget install Git.Git`, `winget install Gyan.FFmpeg`. Open a new terminal afterwards, so that the programs are found.
- Put `--home` on a drive with enough space: `--home D:\SUPRfox`.
- Started over SSH, the services keep running after the session ends. `manage.py` starts them outside of it.
- To reach the web interface from other devices: `install --lan` or `config set studio_listen 0.0.0.0`, then allow TCP port 8189 in the Windows firewall for private networks. That needs an administrator: `New-NetFirewallRule -DisplayName "SUPRfox" -Direction Inbound -Protocol TCP -LocalPort 8189 -Profile Private -Action Allow`.
- **WSL 2** works too, with the [Linux](#linux) steps, and the web interface opens in the browser on Windows. Installed directly on Windows it is simpler, though. Inside WSL:
  - Windows ends Linux shortly after its last window is closed, and SUPRfox with it. Keep one open, or set `instanceIdleTimeout=-1` under `[general]` in `%UserProfile%\.wslconfig`. That file counts for every distribution, so ask first.
  - Linux gets half of the computer's RAM. `memory=` under `[wsl2]` in the same file changes that.
  - The free space `doctor` shows is that of a virtual disk, which grows on the Windows drive. Look at that one before large downloads. Models on a Windows drive (`/mnt/d/...`) can be used with `models_dir`.

## Linux

- Packages on Debian and Ubuntu: `sudo apt install git ffmpeg python3 python3-venv`. Most distributions have an older Python than 3.13, so install `uv` as well.
- NVIDIA needs the proprietary driver from version 580. The CUDA toolkit is not needed, PyTorch brings its own libraries.
- AMD uses the ROCm wheels, the user must be in the groups `render` and `video`.
- To reach the web interface from other devices: `install --lan` or `config set studio_listen 0.0.0.0`, and with an active firewall for example `sudo ufw allow from 192.168.1.0/24 to any port 8189 proto tcp`.
- `autostart on` creates a systemd user service. On a server without a login, `sudo loginctl enable-linger $USER` keeps it running.
- Title clips have three fonts that come with SUPRfox (Unbounded, Onest, JetBrains Mono). Arial, Georgia, Impact and the like are taken from the system, on Linux a similar free font replaces them (package `fonts-liberation`). More fonts can be uploaded in the Studio.

## macOS

- Apple silicon only, macOS 14 or newer. `brew install ffmpeg git uv`. The formula `ffmpeg-full` has two more filters (transposing in better quality, HDR videos), SUPRfox also runs without them.
- Processor and graphics share the memory, so close large programs before big jobs.
- What works, how fast, and what does not is in [hardware.md](hardware.md#apple-silicon).

## Using an existing ComfyUI

There are three ways, the user decides:

| | What happens | Good when |
| --- | --- | --- |
| **its own ComfyUI** (default) | SUPRfox installs a second one, the old one is not touched. Only one of them can use a port, see below | there is enough space, or the old one is full of node packs |
| **own ComfyUI, shared models** | as above, plus `config set models_dir /path/to/ComfyUI/models` before `install` | many models are already there |
| **the existing one** | `install --comfy /path/to/ComfyUI` | it is current and works |

```bash
python3 manage.py install --comfy /path/to/ComfyUI --packs none --dry-run
```

- `--comfy` takes the folder with `main.py`, or the folder of the portable Windows build. The installer finds its Python (`python_embeded`, `.venv` or `venv`, otherwise name it with `--python`).
- It adds SUPRfox's nodes in `custom_nodes/suprfox` and the Python packages that are missing, above all OpenCV. ComfyUI itself, PyTorch and all packages that are there keep their versions.
- It should be ComfyUI 0.49 or newer, the plan warns about an older one. `manage.py update --comfy` brings it to the tested version, only do that when the user wants it.
- `manage.py start` has to start it from now on, so the old start script is not needed any more. Switches from that script go into `comfy_args`. If it is running at the moment, the user ends it first, because new nodes are only loaded at a start.
- **Models that are there are used**, no matter whether the folder is shared or belongs to that ComfyUI. The plan lists what is usable already, together with the licenses that restrict something: nobody asks about them again, but they apply.
- A pack counts as installed with any variant of its files. `install` and `models add` still bring the variant for the tier of the card, which can be many GB more. The dry run says so and names the `--tier` that needs no download. A file with the same name but another size stops the download, nothing is overwritten.
- Models in other folders (`extra_model_paths.yaml`) work, but `manage.py` does not see them and would download them again.
- The desktop app of ComfyUI cannot be used this way. Let SUPRfox install its own ComfyUI and share the models: `models_dir` is the folder `models` in the place that was chosen when the app was installed.

**Two ComfyUI on one computer** want the same port 8188. `manage.py` notices when another one answers there and stops with exit code 3 instead of using it. Either only one of them runs at a time, or SUPRfox's gets a port of its own: `manage.py config set comfy_url http://127.0.0.1:8288`. Both share the graphics card, so do not let them compute at the same time. `status` only knows SUPRfox's queue, the other one shows its own at `http://127.0.0.1:8188/queue`.

## GPU in another computer

ComfyUI and the models live on the machine with the card, the agent works on a laptop. Install SUPRfox on the GPU machine as usual and start it there. The laptop needs a clone of the same repository, Python and ffmpeg, no graphics card and no `install`.

**With SSH** nothing has to be opened to the network. On the laptop:

```bash
ssh -N -L 8188:127.0.0.1:8188 -L 8189:127.0.0.1:8189 gpu-machine      # keep it running
python3 manage.py skill install
python3 skills/suprfox/scripts/suprfox.py status
```

**Without SSH**, only in a network you trust: **neither port has a login**, whoever reaches them can generate, read and delete. On the GPU machine:

```bash
python3 manage.py config set studio_listen 0.0.0.0
python3 manage.py config set comfy_listen 0.0.0.0
python3 manage.py restart
```

On the laptop, with the address of the GPU machine:

```bash
python3 manage.py config set comfy_url http://192.168.1.50:8188
python3 manage.py config set studio_url http://192.168.1.50:8189
python3 manage.py skill install
python3 manage.py status
```

If it does not answer, the firewall of the GPU machine blocks TCP 8188 and 8189, see [Windows](#windows) and [Linux](#linux).

## Installing by hand

For cases the installer does not cover. `catalog/software.json` lists the exact versions.

1. Clone ComfyUI at the commit given there and create an environment with Python 3.13.
2. Install PyTorch for the card, then `pip install -r ComfyUI/requirements.txt`.
3. Copy the folder `comfy_nodes` to `ComfyUI/custom_nodes/suprfox` and install the packages under `own_nodes`.
4. Optional node packs: clone each one at its commit into `custom_nodes` and install its packages.
5. Download the model files from [model-files.md](model-files.md) into the folders named there.
6. Write `~/.suprfox/config.json` with `comfy_dir` and `python`, or set `comfy_url` if ComfyUI is started in another way.
7. Start ComfyUI, then the web server with the same Python: `python server/server.py`.

| Card | PyTorch | Index |
| --- | --- | --- |
| NVIDIA | `torch==2.14.1 torchvision==0.29.1 torchaudio==2.11.0` | `https://download.pytorch.org/whl/cu130` |
| Apple | `torch==2.16.0 torchvision==0.29.2 torchaudio==2.11.1` | PyPI |
| AMD, Linux | `torch torchvision torchaudio` | `https://download.pytorch.org/whl/rocm7.2` |
| AMD, Windows 11 | see `catalog/software.json` | `https://stable.repo.amd.com/rocm/whl-next/` |
| Intel Arc | `torch torchvision torchaudio` | `https://download.pytorch.org/whl/xpu` |

## Updating, moving, removing

- **Update:** `git pull`, `python3 manage.py update`, `python3 manage.py restart`. With `update --comfy` ComfyUI and the node packs move to the versions the repository was tested with. `doctor` says when that is needed. Updating ComfyUI on its own usually works, but new versions sometimes change nodes.
- **Move the repository:** move the folder, then run `python3 manage.py update` there once.
- **Move the models:** move the folder, then `manage.py config set models_dir /new/place`.
- **Remove:** `manage.py stop`, `manage.py autostart off`, then delete the home folder, `~/.suprfox`, the skill folders and the repository. Results and projects are in `data`, save them first.
