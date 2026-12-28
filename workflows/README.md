# ComfyUI workflows

The graphs behind the most important commands, written by `tools/workflows.py`. SUPRfox does not need this folder: `suprfox.py` builds the graphs itself and fits them to size, length, memory and the installed files. The examples are here to see how something is done, and to use it in other programs.

- **Format:** ComfyUI's API format, one entry per node. Send it as `{"prompt": GRAPH}` to `POST http://127.0.0.1:8188/prompt`, or open the file in ComfyUI.
- **Placeholders:** `PROMPT`, `STYLE`, `photo.png`, `clip.mp4` and so on. Input files belong in ComfyUI's `input` folder.
- **Model files:** the names are those for cards with 24 GB and more. Smaller cards use other variants of the same models, see [docs/model-files.md](../docs/model-files.md).
- **Several files** with `.1`, `.2` run one after the other. SUPRfox cuts and joins what is in between with ffmpeg.
- **Nodes** whose names start with `Suprfox` come from [comfy_nodes](../comfy_nodes). Other node packs are named in the last column.

## Images

| File | What it does | Command | Model packs | Node packs |
| --- | --- | --- | --- | --- |
| [image-zimage-turbo](image-zimage-turbo.json) | Text to image, Z-Image Turbo | `image "PROMPT" --model zimage-turbo` | `zimage-turbo` |  |
| [image-zimage](image-zimage.json) | Text to image, Z-Image with negative prompt | `image "PROMPT" --model zimage --negative "blurry"` | `zimage` |  |
| [image-zimage-pose](image-zimage-pose.json) | Text to image with the pose of a picture (ControlNet) | `edit photo.png "PROMPT" --model zimage-turbo --ref-mode control` | `zimage-turbo`, `zimage-control` |  |
| [image-klein](image-klein.json) | Text to image, FLUX.3 Klein | `image "PROMPT" --model klein` | `klein` |  |
| [edit-klein](edit-klein.json) | Edit a picture with a second one as reference, FLUX.3 Klein | `edit photo.png "PROMPT" --ref other.png --model klein` | `klein` |  |
| [image-moss](image-moss.json) | Text to image, MOSS-Image | `image "PROMPT" --model moss` | `moss` |  |
| [edit-moss](edit-moss.json) | Edit a picture, MOSS-Image | `edit photo.png "PROMPT" --model moss` | `moss` |  |
| [image-qwen-turbo](image-qwen-turbo.json) | Text to image, Qwen-Image 2.1 with the 8-step LoRA | `image "PROMPT" --model qwen-turbo` | `qwen-turbo` |  |
| [edit-qwen](edit-qwen.json) | Edit a picture with a second one as reference, Qwen-Image 2.1 | `edit photo.png "PROMPT" --ref other.png --model qwen` | `qwen` |  |
| [image-krea](image-krea.json) | Text to image, Krea 2 Turbo | `image "PROMPT" --model krea` | `krea` |  |
| [image-krea-style](image-krea-style.json) | Text to image in the style of a picture, Krea 2 | `edit photo.png "PROMPT" --model krea` | `krea` |  |
| [image-ideogram4](image-ideogram4.json) | Text to image, Ideogram 4 | `image "PROMPT" --model ideogram4` | `ideogram4`, `rewrite` |  |
| [edit-ideogram46](edit-ideogram46.json) | Edit a picture, Ideogram 4.6 | `edit photo.png "PROMPT" --model ideogram46` | `ideogram46` |  |
| [image-ernie](image-ernie.json) | Text to image, ERNIE-Image | `image "PROMPT" --model ernie` | `ernie` |  |
| [image-ming](image-ming.json) | Text to image, Ming-Image Design | `image "PROMPT" --model ming` | `ming` |  |
| [image-flux2](image-flux2.json) | Text to image, FLUX.2 dev | `image "PROMPT" --model flux2` | `flux2` |  |
| [image-glm](image-glm.json) | Text to image, GLM-Image through diffusers | `image "PROMPT" --model glm` | `glm` |  |
| [image-h3](image-h3.json) | Text to image, MiniMax H3 Image | `image "PROMPT" --model h3image` | `h3image` |  |
| [inpaint-qwen](inpaint-qwen.json) | Redraw a large masked area, Qwen-Image 2.1 | `inpaint photo.png mask.png "PROMPT" --model qwen --no-crop` | `qwen` |  |
| [inpaint-klein](inpaint-klein.json) | Redraw a large masked area, FLUX.3 Klein | `inpaint photo.png mask.png "PROMPT" --model klein --no-crop` | `klein` |  |
| [inpaint-zimage-turbo](inpaint-zimage-turbo.json) | Redraw a large masked area without an editing model, Z-Image Turbo | `inpaint photo.png mask.png "PROMPT" --model zimage-turbo --no-crop --context 0` | `zimage-turbo` |  |
| [inpaint-zimage-control](inpaint-zimage-control.json) | The same with a ControlNet that makes the area follow its surroundings | `inpaint photo.png mask.png "PROMPT" --model zimage-turbo --no-crop` | `zimage-turbo`, `zimage-control` |  |
| [select-object](select-object.json) | Mask of a thing named in words, SAM 3.1 | `select photo.png --what object --text umbrella` | `select` |  |
| [select-subject](select-subject.json) | Mask of the main subject, BiRefNet | `select photo.png --what subject` | `select` |  |
| [upscale-seedvr2](upscale-seedvr2.json) | Enlarge a picture, SeedVR2 | `upscale photo.png --scale 2` | `upscale` |  |
| [upscale-zimage](upscale-zimage.json) | Enlarge a picture and add detail, Z-Image Turbo | `upscale photo.png --model zimage` | `zimage-turbo`, `upscale` |  |
| [rewrite-prompt.1](rewrite-prompt.1.json), [rewrite-prompt.2](rewrite-prompt.2.json) | Turn a short wish into a full prompt, Qwen 3.5, then the picture | `image "PROMPT" --model zimage-turbo --rewrite` | `zimage-turbo`, `rewrite` |  |
| [caption](caption.json) | Describe pictures for training | `caption photo.png --trigger TRIGGER` | `rewrite` |  |

## Video

| File | What it does | Command | Model packs | Node packs |
| --- | --- | --- | --- | --- |
| [video-ltx-text](video-ltx-text.json) | Text to video with sound, LTX-2.5 | `t2v "PROMPT" --seconds 5` | `ltx` |  |
| [video-ltx-start](video-ltx-start.json) | Start image to video, LTX-2.5 | `i2v photo.png "PROMPT" --seconds 5` | `ltx` |  |
| [video-ltx-start-end](video-ltx-start-end.json) | Start and end image to video, LTX-2.5 | `flf2v photo.png other.png "PROMPT" --seconds 5` | `ltx` |  |
| [video-ltx-loop.1](video-ltx-loop.1.json), [video-ltx-loop.2](video-ltx-loop.2.json) | Seamless loop: a short lead-in, then the loop from its last picture | `t2v "PROMPT" --loop` | `ltx` |  |
| [video-ltx-extend](video-ltx-extend.json) | Continue a clip, LTX-2.5 | `extend clip.mp4 "PROMPT" --seconds 4` | `ltx` |  |
| [video-ltx-layout](video-ltx-layout.json) | Turn a 3D blockout into a finished film, LTX Layout to Render | `layout clip.mp4 "PROMPT" --first photo.png` | `ltx`, `ltx-layout` | ComfyUI-LTXVideo |
| [video-h3-text](video-h3-text.json) | Text to video with sound, MiniMax H3 | `t2v "PROMPT" --model h3 --seconds 6` | `h3` |  |
| [video-h3-keyframes](video-h3-keyframes.json) | Pictures at fixed times, MiniMax H3 | `t2v "PROMPT" --model h3 --keyframe 0:photo.png --keyframe 5:other.png` | `h3` |  |
| [video-h3-reference](video-h3-reference.json) | Video with people and voices from references, MiniMax H3 Reference | `t2v "PROMPT" --model h3-ref --ref photo.png --ref-video clip.mp4 --ref-audio sound.wav` | `h3-ref` |  |
| [video-h3-control](video-h3-control.json) | Movement from another video, MiniMax H3 ControlNet | `t2v "PROMPT" --model h3 --control clip.mp4 --control-type canny` | `h3`, `h3-control` |  |

## Editing videos

| File | What it does | Command | Model packs | Node packs |
| --- | --- | --- | --- | --- |
| [vselect](vselect.json) | Follow a thing named in words through a video, SAM 3.1 | `vselect clip.mp4 --text umbrella` | `select` |  |
| [vedit-edit-ltx](vedit-edit-ltx.json) | Change by instruction, LTX Edit Anything | `vedit clip.mp4 "PROMPT" --op edit --engine ltx` | `ltx`, `vedit-ltx` | ComfyUI-LTXVideo |
| [vedit-remove-clean](vedit-remove-clean.json) | Empty the scene, LTX Clean Plate | `vedit clip.mp4 --op remove --engine clean` | `ltx`, `vedit-ltx` | ComfyUI-LTXVideo |
| [vedit-remove-fill](vedit-remove-fill.json) | Remove a marked thing, LTX In-/Outpainting | `vedit clip.mp4 --op remove --mask mask.mp4 --engine ltx-fill` | `ltx`, `vedit-ltx` | ComfyUI-LTXVideo |
| [vedit-remove-void](vedit-remove-void.json) | Remove a marked thing with shadow and reflection, VOID | `vedit clip.mp4 --op remove --mask mask.mp4 --text umbrella --engine void` | `void` |  |
| [vedit-night](vedit-night.json) | Day to night, LTX | `vedit clip.mp4 --op night` | `ltx`, `vedit-ltx` | ComfyUI-LTXVideo |
| [vedit-outpaint-ltx](vedit-outpaint-ltx.json) | Another aspect ratio, LTX In-/Outpainting | `vedit clip.mp4 --op outpaint --aspect 21:9 --engine ltx-fill` | `ltx`, `vedit-ltx` | ComfyUI-LTXVideo |
| [vedit-replace-h3](vedit-replace-h3.json) | Replace a marked thing, MiniMax H3 ControlNet | `vedit clip.mp4 "PROMPT" --op replace --mask mask.mp4 --engine inpaint` | `h3-ref`, `h3-control` |  |
| [vedit-restyle-h3](vedit-restyle-h3.json) | New style, MiniMax H3 | `vedit clip.mp4 "PROMPT" --op restyle --engine style` | `h3-ref`, `vedit-h3` |  |
| [vedit-swap-h3](vedit-swap-h3.json) | Put another person into the scene, MiniMax H3 | `vedit clip.mp4 --op swap --ref photo.png` | `h3-ref`, `vedit-h3` |  |
| [vedit-angle-h3](vedit-angle-h3.json) | New camera angle, MoGe depth and MiniMax H3 | `vedit clip.mp4 --op angle --azimuth 30 --engine warp` | `h3-ref`, `vedit-h3` | ComfyUI-CrossViewWarp |
| [vedit-camera-move](vedit-camera-move.json) | New camera move, ReCamMaster | `vedit clip.mp4 --op angle --engine recam --camera pan_left` | `recam` | ComfyUI-WanVideoWrapper |
| [vedit-matte.1](vedit-matte.1.json), [vedit-matte.2](vedit-matte.2.json) | Cut out the main subject, MatAnyone 2 | `vedit clip.mp4 --op matte --backdrop green` | `select`, `matte` | ComfyUI-MatAnyone |
| [vedit-screen](vedit-screen.json) | Fill a green area with a picture or video | `vedit clip.mp4 --op screen --insert photo.png` |  |  |
| [vedit-lipsync](vedit-lipsync.json) | Move the mouth to a recording, InfiniteTalk | `vedit clip.mp4 --op lipsync --sound sound.wav` | `lipsync` | ComfyUI-WanVideoWrapper |
| [vedit-foley](vedit-foley.json) | Sound effects for a silent video, MMAudio | `vedit clip.mp4 --op foley --engine mmaudio` | `foley` | ComfyUI-MMAudio |
| [vedit-upscale.1](vedit-upscale.1.json), [vedit-upscale.2](vedit-upscale.2.json) | Enlarge a video, SeedVR2 | `vedit clip.mp4 --op upscale` | `upscale` |  |
| [vedit-interpolate](vedit-interpolate.json) | In-between frames, FILM | `vedit clip.mp4 --op interpolate --factor 2` | `interpolate` |  |
| [vedit-deflicker](vedit-deflicker.json) | Remove flicker, RAFT | `vedit clip.mp4 --op deflicker` | `deflicker` |  |

## Music and speech

| File | What it does | Command | Model packs | Node packs |
| --- | --- | --- | --- | --- |
| [music-yue2](music-yue2.json) | Song with score, YuE2 | `music "STYLE" --lyrics-file lyrics.txt` | `yue2` |  |
| [music-yue2-cover](music-yue2-cover.json) | Cover with the melody of a recording, SheetSage 2 and YuE2 | `music "STYLE" --lyrics-file lyrics.txt --cover sound.wav` | `yue2`, `cover` |  |
| [music-ace](music-ace.json) | Song, ACE Music V1 Flash | `music "STYLE" --lyrics-file lyrics.txt --model ace-flash` | `ace-flash` |  |
| [music-minimax](music-minimax.json) | Song, MiniMax Music 3 | `music "STYLE" --lyrics-file lyrics.txt --model minimax-music3` | `minimax-music3` |  |
| [speech](speech.json) | Text to speech with a cloned voice, Drama 3 | `speech "TEXT" --voice sound.wav --voice-text "WORDING OF THE SAMPLE"` | `speech` | ComfyUI-Drama3 |
| [voice-transcribe](voice-transcribe.json) | Wording of a voice sample, Qwen3-ASR | `voice sound.wav` | `speech` | ComfyUI-Drama3 |
| [stems](stems.json) | Split into speech, music and effects, Bandit v2 | `stems sound.wav` | `stems` |  |
