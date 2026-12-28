# Work by others

SUPRfox itself is under the [GNU Affero General Public License, version 3](LICENSE) (AGPL-3.0). It would be nothing without the projects below, and each of them keeps its own license.

## In this repository

| What | Where | From | License |
| --- | --- | --- | --- |
| Bandit v2, the network that splits film sound into speech, music and effects | `comfy_nodes/suprfox_stems/bandit_v2` | Karn N. Watcharasupat and others, [bandit-v2](https://github.com/kwatcharasupat/bandit-v2), in the version of [Music-Source-Separation-Training](https://github.com/ZFTurbo/Music-Source-Separation-Training) by Roman Solovyev. Changes are listed in `ORIGIN.md` there | Apache-2.0 and MIT, texts next to the files |
| Graph templates for LTX-2.5, FLUX.3 Klein and MiniMax H3 | `skills/suprfox/workflows/*.json`, and in part the graphs in `workflows/` built from them | [Comfy-Org/workflow_templates](https://github.com/Comfy-Org/workflow_templates), converted to the API format | MIT, text below |
| Prompt templates of the model makers for the option `--enhance` (Ideogram, ERNIE-Image, Ming-Image, MiniMax H3 Image) | `skills/suprfox/workflows/enh_*.txt` | the same templates | MIT, text below |
| Fonts JetBrains Mono, Onest and Unbounded | `server/static/fonts` | [JetBrains Mono](https://github.com/JetBrains/JetBrainsMono), [Onest](https://github.com/googlefonts/onest), [Unbounded](https://github.com/googlefonts/unbounded), as WOFF2 from Google Fonts | SIL Open Font License 1.1, texts next to the files |

## Downloaded during the installation

Not part of this repository. `catalog/software.json` holds the exact versions.

| What | Used for | License |
| --- | --- | --- |
| [ComfyUI](https://github.com/Comfy-Org/ComfyUI) | the engine, runs as a program of its own | GPL-3.0 |
| [PyTorch](https://pytorch.org) and the packages in ComfyUI's `requirements.txt` | computing | BSD-3-Clause and others |
| [ComfyUI-LTXVideo](https://github.com/Lightricks/ComfyUI-LTXVideo) by Lightricks | layout, video edits with LTX | LTX-2 Community License |
| [ComfyUI-CrossViewWarp](https://github.com/cseti007/ComfyUI-CrossViewWarp) by cseti007 | new camera angles | Apache-2.0 |
| [ComfyUI-Drama3](https://github.com/PedroMarinhoDev/ComfyUI-Drama3) by PedroMarinhoDev | speech | GPL-3.0 |
| [ComfyUI-MatAnyone](https://github.com/FuouM/ComfyUI-MatAnyone) by FuouM | cutting people out of videos | MIT |
| [ComfyUI-MMAudio](https://github.com/kijai/ComfyUI-MMAudio) by kijai | sound effects | MIT |
| [ComfyUI-WanVideoWrapper](https://github.com/kijai/ComfyUI-WanVideoWrapper) by kijai | lip sync, camera moves | Apache-2.0 |
| [FFmpeg](https://ffmpeg.org), installed by the user | everything with video and sound | LGPL or GPL, depending on the build |

The nodes in `comfy_nodes` run inside ComfyUI. Version 3 of the AGPL and version 3 of the GPL both allow this combination in their section 13.

**Models** come from their authors, mostly through [Hugging Face](https://huggingface.co). Each has its own license, and several are not for commercial use or not for every country. [docs/models.md](docs/models.md) lists them all.

## MIT License of Comfy-Org/workflow_templates

Copyright (c) 2023-present Comfy Org

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
