# Configuration

All settings are in one file, `~/.suprfox/config.json`. `manage.py`, the web server and the command line read it.

```bash
python3 manage.py config list                                  # every setting, its value and where it comes from
python3 manage.py config set studio_port 9000
python3 manage.py config set comfy_args --vram-headroom 2 --fast-disk
python3 manage.py config unset comfy_args
python3 manage.py restart
```

An environment variable beats the file, the file beats the default. `SUPRFOX_CONFIG` points to another file, which makes a second, separate installation possible.

| Setting | Variable | Default | Meaning |
| --- | --- | --- | --- |
| `home` | `SUPRFOX_HOME` | `~/SUPRfox` | folder for everything large |
| `comfy_dir` | `COMFY_DIR` | `home/ComfyUI` | folder with ComfyUI's `main.py` |
| `models_dir` | `COMFY_MODELS_DIR` | `comfy_dir/models` | model files |
| `python` | `SUPRFOX_PYTHON` | set by `install` | Python for ComfyUI and the web server |
| `comfy_url` | `COMFY_HOST` | `http://127.0.0.1:8188` | address of ComfyUI, change it when the GPU is in another computer |
| `studio_url` | `SUPRFOX_URL` | this computer | address of the web server, used by `studio.py` and the skill |
| `comfy_args` | `COMFY_ARGS` | empty | additional arguments for ComfyUI, see [hardware.md](hardware.md#switches-for-comfyui) |
| `comfy_listen` | `COMFY_LISTEN` | `127.0.0.1` | who may reach ComfyUI, `0.0.0.0` for the whole network |
| `studio_listen` | `STUDIO_LISTEN` | `127.0.0.1` | the same for the web interface |
| `studio_port` | `STUDIO_PORT` | `8189` | port of the web interface |
| `studio_hosts` | `STUDIO_HOSTS` | empty | further host names it answers to, for example behind a reverse proxy |
| `data_dir` | `SUPRFOX_DATA` | `home/data` | projects, history, uploads, results, the log shown in the web interface |
| `logs_dir` | `SUPRFOX_LOGS` | `home/logs` | log files |
| `comfy_input_dir`, `comfy_output_dir` | `COMFY_INPUT_DIR`, `COMFY_OUTPUT_DIR` | in `comfy_dir` | ComfyUI's own folders |
| `ffmpeg_dir` | `FFMPEG_DIR` | empty | folder with ffmpeg and ffprobe, if they are not on the PATH |
| `tier` | `SUPRFOX_TIER` | set by `install` | memory tier for new models: 8, 12, 16, 24 or 32 |
| `lora_tab` | `STUDIO_LORA_TAB` | `false` | show the tab for LoRA training |

## Default models

Without a choice the first installed model of a fixed order runs. These variables put another one first: `COMFY_IMAGE_MODEL` (text to image and editing), `COMFY_INPAINT_MODEL`, `COMFY_MODEL` (video). The order itself is `DEFAULT_MODELS` in `skills/suprfox/scripts/suprfox.py`.

## Language

The web interface follows the language of the browser, English or German. The switch at the top right overrides that for this browser. `docs/development.md` explains how to add another language.

## Network and safety

- Out of the box, only the computer itself reaches SUPRfox and ComfyUI.
- **There is no login.** Whoever reaches the port can generate, read the history and delete results. `studio_listen 0.0.0.0` is fine at home, not in a public network, and never with a port forwarded to the internet. For access from outside use a VPN, or a reverse proxy with authentication plus `studio_hosts`.
- The web server refuses requests from other websites and from unknown host names, so a page in the browser cannot misuse it.
- The log in the web interface contains prompts. It is kept in `data_dir` as `log.jsonl`, two files of 8 MB at most, and deleting a job there removes its lines too.
- ComfyUI's own port 8188 gives more power than SUPRfox's. Open it (`comfy_listen`) only when another computer uses the command line.
- Nothing leaves the machine during generation. `manage.py` contacts GitHub, PyPI, PyTorch and Hugging Face for downloads. MatAnyone loads two small files from pytorch.org on its first run.

## Several graphics cards

One job uses one card. ComfyUI takes the first one, `comfy_args --cuda-device 1` another. For two cards at the same time run a second installation with its own `SUPRFOX_CONFIG`, other ports in `comfy_url` and `studio_port`, and the same `models_dir`.
