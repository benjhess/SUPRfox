# Video: create, loop, extend, layout to render

`suprfox.py` stands for `python3 scripts/suprfox.py` with the path to this skill. Changing existing videos has its own page: `video-editing.md`. Times were measured on an RTX 5090 (32 GB VRAM, 32 GB RAM).

- [Models](#models)
- [The basics](#the-basics)
- [Prompts for LTX](#prompts-for-ltx)
- [Loops](#loops)
- [Extending a clip](#extending-a-clip)
- [Layout to render](#layout-to-render)
- [MiniMax H3](#minimax-h3)
- [Finishing touches with ffmpeg](#finishing-touches-with-ffmpeg)

## Models

| `--model` | What it is | Commands | Limits | Time |
| --- | --- | --- | --- | --- |
| `ltx` (default) | LTX-2.5, picture and sound in one pass, two stages | `t2v`, `i2v`, `flf2v`, `extend`, `layout` | tested up to 20 s in one piece | 5 s at 0.4 MP: 15 s, 10 s at 1280x704: 43 s. A new prompt 6 to 16 s more, the first clip 40 to 100 s more |
| `ltx-uncensored` | community finetune of it | the same without `layout` | the same | the same |
| `h3` | MiniMax H3, more exact motion and timing | `t2v`, `i2v`, `flf2v`, `extend` | always 24 fps, about 15 s | 10 s at 1280x736: 11.5 min, `--turbo` (8 instead of 20 steps) is quicker and weaker |
| `h3-ref` | MiniMax H3 with reference images, videos and voices | `t2v` | the same, up to 9 images, 3 videos, 3 audio files | 12 s with 4 references: 20 min |

**License of MiniMax H3:** it grants no rights in the EU, the UK, South Korea and the USA, neither for the model nor for its results. `manage.py` shows that before the download and asks the user "Install anyway?". If it is installed, they have decided, use it wherever it fits better.

## The basics

```bash
suprfox.py t2v "PROMPT" --seconds 5 --mp 0.4                        # quick look
suprfox.py t2v "PROMPT" --seconds 5 --seed 1234                     # the same in 1280x704
suprfox.py i2v start.png "What happens, how the camera moves, what is heard" --seconds 5
suprfox.py flf2v first.png last.png "How the first picture turns into the last" --seconds 5 --width 1280 --height 704
```

- **Size:** `--mp 0.9` is 1280x704, `0.4` is 832x448 for tests. `--aspect` 16:9, 9:16, 1:1, 4:3, 3:4, 3:2, 2:3, 21:9.
- **Shape with a start image:** the video takes over the shape of the image, so make the image in the right shape first. With LTX, `--aspect` crops the image instead, H3 always follows it. `flf2v` follows its first picture unless `--width` and `--height` are given, the last one is cropped to match.
- **Length:** `--seconds`, `--fps` 24, 25, 48 or 50. Memory grows with pixels times frames. If it does not fit, make two parts and `extend`.
- **Work in two steps.** A test at `--mp 0.2` to `0.4` shows sequence, cuts and timing reliably. Show it, then repeat with the same seed and prompt in full size. Fine details differ a little, the sound differs clearly. If the sound of the test is right, enlarge the test instead: `vedit test.mp4 "" --op upscale --scale 2 --audio keep`.
- **Start images decide the quality.** A strong image from an image model plus `i2v` beats `t2v` whenever a certain look, person or product matters. Check the image for small mistakes first, they stay in the picture for the whole clip.
- `--enhance` lets a small language model expand the prompt (pack `ltx-enhance`, one to two minutes more), `--rewrite` does it with a better one (pack `rewrite`).
- `--negative` works for LTX only.

## Prompts for LTX

One paragraph in the present tense, in the order in which things happen: shot size and place, subject, action step by step, camera, light, then sound. Speech goes in quotation marks with a note on who says it and how.

> Medium shot of an old lighthouse keeper in a dark blue wool sweater at a rain-streaked window. He slowly lifts a brass lantern, the warm light moves across his face, and he turns his head toward the sea. The camera pushes in gently. Rain drums on the glass, a foghorn sounds far away. He says quietly, in a rough voice: "They are late tonight."

- One action per five seconds. Two or three events need eight to ten seconds.
- Say what the camera does, also when it does nothing: "static camera on a tripod".
- For `i2v` do not describe the picture again. Describe what changes.
- Name sounds explicitly, otherwise the model invents music. "No music" helps, `stems` removes the rest.
- **A single sound effect** is quickly made with `t2v` at `--mp 0.4`. Describe the source, the rhythm and the character of the sound and shut out the rest: "one step per second, hard clear knock of a heel on stone, no music, no voices".
- **Look at every clip before you use it.** LTX now and then shows a frame twice (how to find it: [Finishing touches](#finishing-touches-with-ffmpeg)) or adds things of its own, such as a badge on a plain space suit. Say what has to stay plain, or take another seed. What comes to light behind something that moves is made up too: behind a lifted cape the dark ground turned bright turquoise for a moment.
- For `flf2v` both pictures should show the same place in the same light. Very different pictures turn into a fade or a cut.

## Loops

```bash
suprfox.py t2v "A burning torch on a stone wall, the flame flickers in the wind, static camera, crackling fire" --loop --seconds 10
suprfox.py i2v torch.png "The flame flickers, static camera" --loop --seconds 8
```

The loop starts and ends on the same picture. Without a start image a short run of two seconds makes one. The doubled last frame is dropped, the sound is crossfaded over 0.4 s at the seam, the result is called `..._loop.mp4`. The output compares the jump at the seam with the usual difference between two frames. About the same size is good.

- The camera has to stand still, say so in the prompt. Good motifs are fire, water, smoke, rain, neon, breathing, leaves.
- Movement in one direction, such as a drive or a walk, gets slower around the seam, because both ends are the same picture. In a test it was a third, with another seed it can stand still for a second. Compare a few seeds.
- The script warns when the picture freezes at the end. Then use another seed or a longer clip.
- Works with `t2v`, `i2v`, `flf2v` and with `h3-ref` plus `--keyframe 0:IMAGE`. Not with `--control`, `--ref-video` or `extend`.
- 10 s at 1280x704: LTX 2 to 3 min, H3 14 min.

## Extending a clip

```bash
suprfox.py extend clip.mp4 "She opens the door and steps out into the snow" --seconds 5
```

- Works with any video, also with one from a camera or a phone. Size and frame rate follow the video, HDR turns into normal contrast. The prompt only says what happens next, `--seconds` is the length of the new part.
- LTX continues from the last nine frames (`--tail`, 8k+1), so motion carries on. H3 sees only the last frame and may change speed or direction.
- The result is `clip_plus1_<time>.mp4` with old and new part, the new part alone is in `parts/`. Voice and music can change at the seam. Every run writes a new file, so several seeds can be compared. Extending the result counts on: `clip_plus2_<time>.mp4`.
- The models give pictures back a little darker and softer, a start image just like the end of a clip. `extend` takes care of the brightness: the new part repeats the last frames of the old one, so it measures the difference there, evens it out and prints it. The new part stays a touch softer. In `parts/` it lies the way the model made it.
- **Black bars** come back as a very dark gray. Crop them off, extend, and put them back: `ffmpeg -i clip.mp4 -vf crop=1280:536:0:84 -crf 14 -c:a copy open.mp4` before, `-vf pad=1280:704:0:84` after.
- 4 s plus 4 s at 0.4 MP took 16 s, the first time 38 s.

## Layout to render

Turns a gray Blender animation (viewport render, clay render, playblast) into a photoreal film. The animation dictates camera, geometry and motion, pictures dictate the look. Pack `ltx-layout`, no sound.

```bash
suprfox.py layout camera.mp4 "A bright modern living room with an oak floor, white walls and large windows, soft daylight. Photoreal interior." \
  --first start.png --keyframe 120:gallery.png --keyframe 8s:kitchen.png --last end.png --width 1280 --height 704
```

- **The layout video** needs no text, no overlays, no gizmos. `--start` with `--seconds` or `--frames` picks a part.
- **Reference images:** at least one. They must be photoreal and match the camera position of their frame exactly. Extract the gray frame, let `edit` with `qwen` or `klein` turn it into a photo, and use that. A gray reference gives a gray film.
- **Prompt:** one or two sentences that describe the finished picture. Never write "clay", "3D" or "Blender".
- **Size:** multiples of 64, 1280x704 or 1920x1088.
- The seed is 42 unless you set one. `--layout-strength`, `--ref-strength` and `--lora-strength` are 1.0.
- Long videos are split into overlapping sections and joined softly (`--overlap`, default 9 frames).

## MiniMax H3

H3 follows timing to a tenth of a second and holds identities well, but it needs many times the computing time of LTX. Take it for keyframes, for an exact sequence of events, and for reference images, videos and voices.

### Keyframes

```bash
suprfox.py t2v "PROMPT" --model h3 --keyframe 0:start.png --keyframe 4.5:middle.png --keyframe end:final.png --seconds 10
```

- H3 hits every anchor exactly. Few anchors are better: start, end of the move, final picture.
- Very different pictures two or three seconds apart become hard cuts. Give each way enough time.
- Write a timeline into the prompt: `[0s-2.5s] The camera glides past the window. [2.5s-6s] It stops at the door, which opens.`
- The same picture twice holds the shot still, but it may freeze completely. A change starts about 0.2 s before its anchor.

### References

```bash
suprfox.py t2v "PROMPT" --model h3-ref --ref woman.png --ref coat.png --ref-video walk.mp4 --ref-audio voice.wav --seconds 5
```

In the prompt they are `<Picture 1>`, `<Video 1>` and `<Audio 1>`. This form works best:

```text
subject_definitions: <Picture 1> is the woman, a reference for her face and hair. It is not a shot of the video. <Picture 2> is her coat.
summary: The woman crosses a snowy square at night.
detailed_description: [Shot 1] Wide shot ... At 00:02.500 she stops and looks up ...
overall_soundscape: Crunching snow, distant bells. No music.
```

- Never write "exactly as in <Picture 1>" next to a time, it causes a hard cut to that picture.
- References must not contradict each other. Two views of the same building make the scene jump.
- No end anchor when something should still move after it. Write "living footage, not a freeze frame".
- A transformation without a cut: derive all stages from one picture with `edit`, pass the stages in between, write "in place, like a time-lapse".
- **Reference videos** (2 to 15 s) are taken loosely. Say what to take: "Use <Video 1> only for the camera motion and the layout of the scene, not for its gray look." `--ref-video-audio` passes their sound too.

### Control videos

`--control VIDEO` follows a video frame by frame, with `h3` and `h3-ref` (pack `h3-control`).

- `--control-type canny` computes edges (`--canny 0.2,0.5` finds more), the most exact guide. `gray` uses the brightness. `raw` takes a finished signal: depth (near is bright), white edges on black, or a DWPose skeleton.
- At least 22 frames, at most 15 s. `--control-strength` and `--control-end` loosen the guidance.
- 5 s at 0.3 MP: `canny` 146 s, `gray` 211 s, `--ref-video` 182 s. Even this size nearly fills 32 GB. `raw` with a real depth or pose pass has not been tested.

### A character that speaks a given recording

H3 rounds the length to a grid of 17n+5 frames: 3 s become 3.04, 4 become 4.46, 5 become 5.17, 6 become 6.58, 7 become 7.29, 8 stay 8.0, 9 become 9.42, 10 become 10.12. Pad the recording to that length first, with a short lead-in:

```bash
ffmpeg -i line.flac -af "aresample=44100,aformat=channel_layouts=stereo,adelay=300:all=1,apad" -t 5.16 voice.wav
suprfox.py t2v "PROMPT" --model h3-ref --keyframe 0:start.png --ref-audio voice.wav --seconds 5 --aspect 16:9 --mp 0.2
```

The prompt needs this passage, then the exact words with their times:

> <Audio 1> is the finished voice recording of the presenter. The soundtrack of the video is exactly <Audio 1>, unchanged, word for word and at exactly the same times, and her lips, jaw, tongue and facial expression move perfectly in sync with <Audio 1>. Clean evenly shaped clearly defined teeth, crisp lips. No music, no other voices.

- Close with "she is silent, her lips stay closed. Every word is spoken only once."
- The facial expression comes from the start image. Test at 0.2 MP, then `--mp 1.05` (about 80 s of computing per second of video).
- Put your own recording back as the sound track afterward and check the offset. A mouth up to 0.1 s early is not noticed, more than 0.05 s late is.
- For animals: "no human lips, the long furry muzzle opens and closes like the jaw of a real animal". Singing works better with LTX.
- For a video that already exists use `vedit --op lipsync`.

### Traps in H3 prompts

- Name the shot size of the start image. Otherwise the picture jumps in the second frame.
- "Stays at exactly the same place" freezes everything. "Camera on a tripod" can put a tripod into the picture. Write "Locked-off view, the framing never changes and nothing else ever enters the picture."
- "Looks at the viewer", not "into the camera".
- Say where things are: side of the steering wheel, direction of travel, left and right.
- Falls look slow, screams artificial. The sound starts with about 0.4 s of silence.
- `--negative` and `--enhance` do not exist for H3, `--rewrite` does.
- Fast motion sometimes brings every fourth frame twice. Measure the change per frame (below) and look for single values under a third of their neighbors.

## Finishing touches with ffmpeg

- **Contact sheet** to look at a clip: `ffmpeg -i clip.mp4 -vf "fps=2,scale=400:-1,tile=5x2" -frames:v 1 sheet.png`
- **Does it freeze?** `ffmpeg -i clip.mp4 -vf "tblend=all_mode=difference,signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-" -an -f null -`. Values near zero mean a still picture, a single one in a moving shot is a frame that comes twice.
- **Smoke, steam, sparks, snow** over a finished shot: generate them on pure black and add them: `ffmpeg -i shot.mp4 -i smoke.mp4 -filter_complex "[0:v]format=gbrp[a];[1:v]format=gbrp[b];[a][b]blend=all_mode=addition,format=yuv420p" out.mp4`
- **Sharper and smoother:** `vedit --op upscale`, then `--op interpolate --engine rife --factor 4`, then the frame rate of the film. See `video-editing.md`.
- **Several clips, titles, music:** `studio.md`.
