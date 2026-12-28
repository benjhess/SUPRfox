# SUPRfox for AI agents

SUPRfox makes images, video, music and speech on the graphics card of the user. ComfyUI does the computing, on top of it come a web interface with a video editor (the Studio), a command line, and a skill for agents like you.

- The user wants it **installed**: follow the next section.
- It is installed and the user wants to **make something**: read `skills/suprfox/SKILL.md`.
- It is installed and should be **updated**, moved or removed: [docs/installation.md](docs/installation.md#updating-moving-removing).
- You are supposed to **change the code**: read `docs/development.md`, the rules are at the end of this file.

## Setting it up

Everything goes through `manage.py`. It needs only Python 3.9 or newer, asks nothing when you pass `--yes`, and can be repeated after every interruption. It writes to `~/SUPRfox` and `~/.suprfox`, and to the skill folders and the autostart only when you tell it to. Most of the time goes into downloads: 1 to 4 GB of software (7 GB for AMD on Linux) plus the models. Unpacked, the software takes 2 GB on a Mac, 9 GB with an NVIDIA card and more than 20 GB with an AMD card.

### 1. Look at the machine

```bash
git clone https://github.com/benjhess/SUPRfox suprfox
cd suprfox
python3 manage.py doctor
```

- If the user gave you another address, a fork for example, clone that one.
- Clone to a place where the folder can stay. The programs run from there, not from a copy. If you are already in a clone and it lies in a temporary folder or among the downloads, move it first.
- On Windows the command is `py manage.py ...`. Without Python: install [uv](https://docs.astral.sh/uv/) and write `uv run --no-project --python 3.13 manage.py ...` everywhere.
- `doctor` finds the card, its memory and driver, ffmpeg, Python and the drives with free space, and names a fix for everything that is missing. ComfyUI is "not installed yet" at this point.
- If there is already a ComfyUI on the machine (`doctor` reports a running one), ask whether SUPRfox should use it, share only its models, or get everything of its own, and do not stop it without asking: [docs/installation.md](docs/installation.md#using-an-existing-comfyui).
- The graphics card is in another computer than the one you are working on: [docs/installation.md](docs/installation.md#gpu-in-another-computer).
- Less than 8 GB of video memory, an AMD or Intel card, a Mac, or no card at all: read [docs/hardware.md](docs/hardware.md) first and tell the user honestly what to expect.
- Look at the RAM too. 16 GB are enough for images and music, video and speech want 32 GB.

### 2. Ask the user, all at once

| Question | What it decides | Without an opinion |
| --- | --- | --- |
| What do you want to make: pictures, videos, music, speech? | the model packs, see [docs/models.md](docs/models.md#which-packs-to-take) | `starter` |
| For pictures and video, on a card with 12 GB or more: MiniMax H3 too? Show [its notice](#minimax-h3-install-anyway) and offer both answers: **Install anyway**, **Leave it out** | `h3-all` (77 to 97 GB) or single packs of it | leave it out, and say that it can be added at any time |
| Will you earn money with it? | which licenses are possible | treat it like a yes: only packs that allow commercial use without a limit |
| How much may be downloaded and stored, and on which drive? | `--home`, number of packs | the drive with the most space |
| Only on this computer, or for every device in your network? | `--lan`. There is no login, so everyone in the network can use it | only this computer |
| Should it start when you sign in? | `autostart on` | no |
| May the skill go into the folder of your agent, so that you can simply ask for pictures and clips from now on? | `skill install` | yes |

Say it together with these questions: SUPRfox comes without any warranty, the user runs it at their own risk and answers for what they make with it ([disclaimer](README.md#disclaimer)).

`python3 manage.py models list` shows all packs with sizes and license limits. `install --dry-run --packs ...` shows exactly what would happen, including every download and what the user has to answer before it.

#### MiniMax H3: install anyway?

Pass on both parts, in the user's language:

> **What it is good for:** MiniMax H3 follows motion and timing more exactly than LTX, makes videos from reference images, videos and voices, and is the only model here that gives a video another style, another character or a free camera angle. Its image model draws in up to 4 megapixels. It wants an NVIDIA card with 16 GB (`h3image` 12 GB, `h3-control` 24 GB) and 32 GB of RAM, and a new clip takes about 15 times as long as with LTX.
>
> **Its license** grants no rights in the EU, the UK, South Korea and the USA, neither for the model nor for what it makes. MiniMax gives as the reason that the laws on AI video are still changing there. Companies in these countries can [ask for a license of their own](https://platform.minimax.io/h3-license). Whoever installs it there without one does so at their own risk. Everywhere else it may be used, commercially too: the video model below USD 20M in yearly revenue, the image model below USD 1M. Commercial products have to show its name.

**The choice is the user's, not yours.** Do not leave H3 out without a word, and talk nobody into it or out of it. There is no need to ask where they live. More about it: [docs/models.md](docs/models.md#minimax-h3-install-anyway).

### 3. Install

```bash
python3 manage.py install --packs starter --yes          # or whatever the user chose, separated by commas
```

- Run it in the background with its output in a file and look at that from time to time. It takes minutes to hours, depending on the connection. When it is cut off, run the same command again, finished parts are kept.
- **Exit code 3** means: the user has to decide. The text says what about.
  - **License terms:** show them with the link, wait for the answer, then add `--accept-licenses`. Never answer for the user. For MiniMax H3 the question is "Install anyway?": a yes is the same option, a no the same command without its packs. What the user has answered in step 2 you need not ask again. The licenses that the plan only lists need no answer, just pass on what they say.
  - **Restricted downloads:** some authors want their terms accepted on Hugging Face. Give the user the links that were printed. They need an account and a token with read access, stored with `hf auth login` or in `HF_TOKEN`. Do not let them paste the token into the chat.
- Exit code 1 is an error, the last lines say which and usually how to go on. See [docs/troubleshooting.md](docs/troubleshooting.md).

### 4. Start and prove it

```bash
python3 manage.py start
python3 manage.py test
python3 manage.py skill install
```

`test` creates a picture through the whole chain and prints its path. Open it, check that it shows a fox in the snow, and show it to the user. The first picture takes longer because the model is loaded. `skill install` puts the skill into `~/.claude/skills`, `~/.codex/skills` and `~/.agents/skills`, whichever agent is there. If the user wants it: `python3 manage.py autostart on`.

### 5. Tell the user

- the address of the web interface (`status` prints it), and that it only works while the services run
- what is installed, what it is good for, and which license limits apply. That includes models that were there before, the plan lists them
- how to stop and start it: `manage.py stop`, `manage.py start`
- what else their card could do, with the size of the download

Then offer to make a first real picture or clip for them. For that, read the skill.

### What not to do

- Do not decide about licenses for the user, in either direction: accept no terms for them, and keep no model from them because of its license. Say once what it says, then do what they choose.
- Do not create accounts for the user.
- Do not open the web interface or ComfyUI to the network without being asked, and never to the internet. Neither has a login.
- Do not update, move or delete an existing ComfyUI, models or results without a clear yes.
- Do not download packs "just in case". They are large, and several forbid commercial use.

## What is where

| Folder | Content |
| --- | --- |
| `manage.py`, `installer/` | installation, models, services, settings |
| `catalog/models.json`, `catalog/software.json` | every model file with source, size, checksum and license, all software with exact versions |
| `server/` | web server (`server.py`) and web interface (`static/`), plain JavaScript without a build step |
| `skills/suprfox/` | the skill: `SKILL.md`, manuals in `references/`, the programs in `scripts/` |
| `comfy_nodes/` | SUPRfox's own ComfyUI nodes, copied to `custom_nodes/suprfox` |
| `workflows/` | the graphs for ComfyUI, one file per task, generated from the code |
| `docs/` | [installation](docs/installation.md), [hardware](docs/hardware.md), [models](docs/models.md), [model files](docs/model-files.md), [settings](docs/configuration.md), [troubleshooting](docs/troubleshooting.md), [development](docs/development.md) |
| `tests/`, `tools/` | tests that need neither a GPU nor models, and the generators for tables and workflows |

## Rules for changes

- Run `python3 manage.py test --units` before and after. If the tables or workflows are out of date, the test names the command that renews them.
- `manage.py` and everything in `skills/suprfox/scripts` except `gst.py` stay free of packages, the skill also has to work alone, without the repository.
- Texts are English. Whatever appears in the interface goes through `tt()` or `say()` and needs a German entry in `server/static/i18n/de.js`.
- A new model needs its license in the catalog. Nothing that limits commercial use goes into the bundles `starter` and `images`.
- No models, results, tokens or personal data in the repository.
- Look at pictures and videos before you call a change to a graph finished. The tests only see that the graph is valid.
- Changes by others reach this repository through a pull request, and only with their consent to the agreement in [CONTRIBUTING.md](CONTRIBUTING.md). If your user wants to send one in, show it to them and wait for a clear yes. Never tick the box on your own.
