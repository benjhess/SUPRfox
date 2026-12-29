# Development

- [Map of the repository](#map-of-the-repository)
- [How a job runs](#how-a-job-runs)
- [Tests](#tests)
- [Working without a GPU](#working-without-a-gpu)
- [Common changes](#common-changes)
- [Rules](#rules)

## Map of the repository

| Path | Content |
| --- | --- |
| `manage.py`, `installer/` | setup, model downloads, services, diagnosis. Standard library only, Python 3.9 |
| `catalog/models.json` | every model file with source, revision, size, checksum, license, and the packs |
| `catalog/software.json` | the tested versions of ComfyUI, PyTorch and the node packs |
| `skills/suprfox/scripts/suprfox.py` | the heart: builds the ComfyUI graphs, starts them, fetches results. Command line and library at the same time. Standard library only |
| `skills/suprfox/scripts/gst.py` | the model of a Studio project: operations, looks, export with ffmpeg |
| `skills/suprfox/scripts/studio.py` | command line for the Studio, talks to the web server |
| `skills/suprfox/scripts/gtconfig.py` | the settings |
| `skills/suprfox/SKILL.md`, `references/` | instructions for agents, also the manual of the command line |
| `skills/suprfox/workflows/` | graphs in ComfyUI's API format that `suprfox.py` fills in |
| `workflows/` | examples of all graphs, generated, for reading and for use outside of SUPRfox |
| `server/server.py` | web server (aiohttp): jobs, history, uploads, voices, projects |
| `server/find.py` | the search in the history and the log. What can be found is decided in `fields()`. Standard library only |
| `server/static/` | the interface, plain JavaScript without a build step |
| `comfy_nodes/` | SUPRfox's own ComfyUI nodes, copied to `custom_nodes/suprfox`. `suprfox_env.py` has no nodes, it works around obstacles in ComfyUI itself: a missing `CUDA_HOME` on Windows, kernels that want a C compiler on Linux, large pictures and masks on Macs, an error report that ends ComfyUI's worker when the memory is full |
| `tools/` | upkeep of the catalog and the test data |

The skill folder is installed as a copy, so it must work on its own: nothing in it may import from outside.

## How a job runs

1. The interface or an agent sends `POST /api/jobs`. The server turns the fields into a command line (`image_argv`, `vedit_argv` and so on) and starts `suprfox.py` as a process. The command line alone does the same without the server.
2. `suprfox.py` builds the graph, checks nodes and models (`use_installed` puts in the variant that is there) and sends it to ComfyUI's `/prompt`. In `extra_data.studio` it leaves a description, so every program sees whose job it is.
3. The server listens to ComfyUI's websocket. That is why jobs of agents and other programs show up in the queue and the history too.
4. The script prints lines the server understands: two spaces in front are progress, `Seed N`, `Prompt: ...`, `ENGINE x`, and results such as `MUSIC {json}`. Errors are `ERROR: ...`, with `HINT: ...` for what to do.

Jobs with several steps (loops, `extend`, most of `vedit`) run several graphs and put the parts together with ffmpeg. Restarting the web server does not stop a running job, it finds it again.

The history is in the data folder. `jobs.json` holds the newest 500 to 1000 jobs and is saved every few seconds while something runs. The older ones are in the folder `history`, 500 to a file, and a file is only written again when something in it changes. No job is ever dropped, but only the newest 50,000 are loaded and shown (`LOADED` in `server.py`), because each one takes about 14 KB of memory.

## Tests

```bash
python3 manage.py test --units               # with the Python of ComfyUI
python3 -m unittest discover -s tests -t .   # any Python with aiohttp, Pillow, NumPy, and ffmpeg on the PATH
```

They need neither a GPU nor models. `tests/fake_comfy.py` plays ComfyUI: it knows all nodes and models (`tests/fixtures/nodes.json`), checks every graph against the real node definitions and returns small files. What is covered: every pack with nothing but its own files, what runs when nobody names a model, the decisions that depend on the memory of the computer, error messages, the server with its jobs, the timeline rules, the translations, the installer, and that the generated tables are current. The arithmetic of our own nodes needs PyTorch, those tests are skipped where it is missing.

`.github/workflows/test.yml` runs them on Linux, macOS and Windows with every push. What fails is named on the page of the run.

What tests cannot see is whether a result looks good. Changes to graphs need a real run and a look at the picture.

## Working without a GPU

```bash
python3 tests/fake_comfy.py 18188 &
export COMFY_HOST=http://127.0.0.1:18188 STUDIO_PORT=18189 SUPRFOX_DATA=/tmp/suprfox-data
python3 server/server.py
```

`suprfox.py COMMAND --dry-run` prints the graph instead of running it.

## Common changes

**A new image model:** its files and pack in `catalog/models.json` (`tools/catalog.py add REPO PATH`, then `docs`), an entry in `IMAGE_MODELS` and, if the architecture is new, in `FAMILIES` in `suprfox.py`, a place in `DEFAULT_MODELS` if it should run without being asked for, name and description in `IMAGE_INFO` in `server.py`, its family in `MODEL_FAMILY` in `schema.js`, a row in `references/images.md`.

**A new type of video edit:** `VEDIT_OPS`, `VEDIT_NAMES`, `VEDIT_PACKS` and the graph in `suprfox.py`, `VE_OPS` and `VE_ENGINE_INFO` in `schema.js`, an icon in `ICO` in `pick.js`, a section in `references/video-editing.md`.

**A new setting:** `KEYS` in `gtconfig.py`, a row in `docs/configuration.md`.

**A newer model version:** `tools/catalog.py check` says what changed on Hugging Face, `tools/catalog.py update REPO` takes it over. Try it, then `tools/catalog.py docs`.

**A newer ComfyUI:** commit and version in `catalog/software.json`, install it, `tools/node_fixture.py` renews the node definitions, then the tests show which graphs no longer fit. At the end one real run per model family.

**Text in the interface:** English in the source, `tt("Text with {0}", value)`. The German text belongs in `server/static/i18n/de.js`, `tests/test_i18n.py` names what is missing. Messages of `suprfox.py` are translated by the same file, with `%s` as in the source.

**Another language:** copy `de.js`, translate the values, register it in `LANGS` in `i18n.js` and load it in `index.html`.

## Rules

- `gst.py` and `studio.js` contain the same timeline rules (`ripple`, `grow`, `close_gap` and `gRipple`, `gGrow`, `gCloseGap`), because the browser edits without asking the server. Change both.
- No model may be a fixed default. Ask for what is installed (`pick_model`, `first_installed`), and name the pack in the error when nothing is.
- No model is hidden or passed over because of its license. `manage.py` shows the terms before the download and asks, the user decides, and what is installed counts as decided. A license that leaves out whole countries gets `excluded` and a text under `notices` in the catalog, then the question is "Install anyway?". Its packs stay in a bundle of their own (`h3-all`), so that they are always chosen by name.
- Everything that listens on a port stays on 127.0.0.1 by default.
- A program that loads modules from its own folder puts this folder on `sys.path` itself, the portable Python of ComfyUI on Windows does not do it. The server tests run with `PYTHONSAFEPATH=1`, which has the same effect from Python 3.11 on.
- New dependencies only for good reasons. `manage.py`, `suprfox.py` and `studio.py` stay without any.
- Comments and texts in English, short, about why and not what.
- Changes by others come in through a pull request, with the agreement in [CONTRIBUTING.md](../CONTRIBUTING.md). Without it nothing is taken over, because SUPRfox could then no longer be offered under other licenses.
