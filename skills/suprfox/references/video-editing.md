# Editing existing videos

`suprfox.py` stands for `python3 scripts/suprfox.py` with the path to this skill. Every edit writes a new file (`<name>_<edit>_<time>.mp4`), the original stays. The raw output of the model lies in `parts/`. ffmpeg is required. Times were measured with a 5 second clip in 1280x704 on an RTX 5090, unless another length is given. The first job with an engine takes up to two minutes longer.

- [All edits at a glance](#all-edits-at-a-glance)
- [Which engine for what](#which-engine-for-what)
- [Selecting a thing](#selecting-a-thing)
- [Length, size, crop, sound](#length-size-crop-sound)
- [Prompts per engine](#prompts-per-engine)
- [Green screen](#green-screen)
- [Camera angle](#camera-angle)
- [Lip sync and sound effects](#lip-sync-and-sound-effects)
- [Making clips ready for a film](#making-clips-ready-for-a-film)
- [Lessons](#lessons)

## All edits at a glance

```bash
suprfox.py vedit clip.mp4 "A bright red umbrella with white polka dots" --op replace --text umbrella
suprfox.py vedit clip.mp4 "" --op remove --text "bicycle, bicycle shadow"
suprfox.py vedit clip.mp4 "A wide sandy beach at sunset" --op background
suprfox.py vedit clip.mp4 "make it snow heavily" --op edit --rewrite
suprfox.py vedit clip.mp4 "watercolor painting with soft washes" --op restyle
suprfox.py vedit clip.mp4 "" --op swap --ref new_character.png
suprfox.py vedit clip.mp4 "" --op angle --azimuth 30
suprfox.py vedit clip.mp4 "" --op night
suprfox.py vedit clip.mp4 "" --op matte --backdrop green
suprfox.py vedit clip.mp4 "" --op screen --insert app.mp4
suprfox.py vedit clip.mp4 "rain on an umbrella, footsteps on wet cobblestones" --op foley --audio mix
suprfox.py vedit clip.mp4 "" --op lipsync --sound speech.flac
suprfox.py vedit clip.mp4 "" --op outpaint --aspect 9:16
suprfox.py vedit clip.mp4 "" --op outpaint --aspect 21:9 --position left      # all the new room on the right
suprfox.py vedit clip.mp4 "" --op upscale --scale 2
suprfox.py vedit clip.mp4 "" --op interpolate --factor 2 --slowmo
suprfox.py vedit clip.mp4 "" --op deflicker
suprfox.py vselect clip.mp4 --text umbrella          # only the mask, as a video
```

| `--op` | What happens | Engines, the preferred one first | Selection |
| --- | --- | --- | --- |
| `replace` | the marked thing turns into something else, or something new appears there | `inpaint`, `ref`, `ltx`, `vfx` | required |
| `remove` | the marked thing disappears. Without a selection `clean` removes all people and moving things | `ref`, `ltx-fill`, `ltx`, `inpaint`, `vfx`, `void`, `clean` | required, except for `clean` |
| `background` | the subject stays, everything around it is new | `inpaint`, `ltx-fill` | by itself, or your own |
| `edit` | a change by instruction | `ltx`, `vfx`, `ref` (with `--rewrite` a language model picks) | optional, limits the change |
| `restyle` | a new look for the whole video | `style`, `ref` | optional |
| `swap` | the person turns into the one in a picture (`--ref`) | `swap` | none |
| `angle` | the same scene from another angle or with a camera move | `warp`, `ref`, `recam` | none |
| `night` | day turns into night | `night` | none |
| `outpaint` | new edges for another format (`--aspect`). The video sits in the middle or at one edge (`--position left`, `right`, `top`, `bottom`) | `inpaint`, `ltx-fill` | none |
| `matte` | cuts out the subject: in front of a color, picture or video, or only the mask | `matanyone` | by itself, or your own |
| `screen` | a green area gets a picture or video (`--insert`) | `screen` (CPU only) | by itself, or your own |
| `foley` | sound effects that match the picture | `mmaudio`, `ltx-foley` | none |
| `lipsync` | mouth and expression follow a recording (`--sound`) | `infinitetalk` | none |
| `upscale` | larger and sharper | `seedvr2` | none |
| `interpolate` | more frames (`--factor 2`, `3`, `4`, `8`), with `--slowmo` slow motion | `film`, `rife` | none |
| `deflicker` | smooths flicker | `raft` | none |

Without `--engine` the first **installed** one runs. Which pack brings which engine:

| Pack | Engines |
| --- | --- |
| `vedit-ltx` (needs `ltx`) | `ltx`, `ltx-fill`, `clean`, `night` |
| `void`, `matte`, `recam`, `lipsync`, `foley`, `foley-ltx` | `void`, `matanyone`, `recam`, `infinitetalk`, `mmaudio`, `ltx-foley` |
| `upscale`, `interpolate`, `deflicker`, `select` | `seedvr2`, `film` and `rife`, `raft`, all selections |
| `h3-ref`, `h3-control`, `vedit-h3` | `ref`, `inpaint`, then `vfx`, `style`, `swap`, `warp` |

The last row is MiniMax H3. `restyle`, `swap` and `angle` with a free angle need it, everything else also works without it. Its license grants no rights in the EU, the UK, South Korea and the USA: `manage.py` shows that before the download, the user decides. `screen` needs no model at all.

Cards with 8 GB are enough, except for `void` (12 GB) and MiniMax H3 (16 GB). The engines that run on LTX, `void` and `infinitetalk` want 32 GB of RAM, and little else open while they work.

## Which engine for what

| Task | Best way | What to expect |
| --- | --- | --- |
| A large, clearly visible thing against one of the same shape (umbrella, coat) | `ltx` | 3 min, right perspective, everything else stays identical |
| The same with a picture of the new thing | `inpaint --ref` | 5.5 min, takes over the pattern of the picture |
| A thing against one with another shape (bicycle against a barrel) | `ref --shape box` | 6 min. `ltx` left the small bicycle standing, `inpaint` made it too small |
| Adding something (a dog walks along, gulls in the sky) | `ltx`, `--op edit` | 1 min, clean |
| Putting something in an empty spot (a poster on a wall) | `ref --shape box` or `ltx` | `inpaint` only paints new wall there |
| Removing | `ltx-fill` or `ref` | `ltx-fill` takes 2 min and leaves no trace, even when the camera moves. `ref` takes 5 min. **Select everything that belongs to the thing:** `--text "bicycle, bicycle shadow"`, `--text "boat, boat wake, boat reflection"`. A shadow that is not selected stays. When the wake or the reflection of the boat was left out, the model painted small new boats there. On an empty road `ltx-fill` can invent new traffic, so tell it what is there: `--behind "empty dry asphalt"` |
| Removing something whose shadow or reflection cannot be selected | `void` | 5.5 min, sometimes takes them along. Computes at 640x400, so it is softer, and thin things leave traces |
| Everybody out of the picture | `remove` without a selection (`clean`) | 1 min, parked things stay, the background changes slightly. What a person held can stay in the air, even when you name it. Mark it in a second run |
| Weather, time of day, effects on the whole picture | `vfx` | 6.5 min at 0.6 MP, by far the strongest effect. `ltx` stays weak here |
| New background | `inpaint`, quick: `ltx-fill` | 2.5 min for 3 s with a clean edge, the light on the person stays that of the original. `ltx-fill` 2 min, may leave colored remains at the edge |
| Style | `style` | 4.5 min at 0.5 MP, very good, with `--ref` it hits colors and brush of the style picture |
| Swapping a character | `swap` | 2.5 min for 3 s, gait and surroundings stay |
| Another format | `inpaint`, quick: `ltx-fill` | 2 min for 3 s, `ltx-fill` 1 min for 5 s. Legs, street, houses and waves are added plausibly |
| Day to night | `night` | 1 min, lanterns and lamps light up, faces change slightly |
| Cutting out | `matanyone` | 30 s, clean even with hair |
| Upscaling, frames, flicker | `seedvr2`, `film` or `rife`, `raft` | 70 s for 2 s to 2560x1408, the others 15 to 20 s |

## Selecting a thing

- `--text "umbrella"`: SAM 3 finds and tracks it. One to three English words, `"person in blue jacket"` works, several with commas. It also knows shadows, wakes and reflections: `"dog, dog shadow"`. With "reflection" it likes to take the glitter of the sun on the water too, which does no harm when something is removed. `"car:1"` limits the number of finds.
- **`--text` looks for the word, not for your thing.** Once it gets small or leaves the picture, the selection can jump to something similar, and "car shadow" takes the shadows of others along. Look at the preview, then pick the part with `--start` and `--seconds` or select with `--points`.
- `--points "640,360 700,400"` with `--frame N`: click points in video pixels in that frame. `--exclude` for points that do not belong to it.
- `--init mask.png --frame N`: a painted mask for one frame, tracked forward and backward. `--static` keeps it in place for all frames, right for a still camera.
- `--select subject` or `background`.
- `--mask file`: a finished mask video from `vselect`, or one picture. White is edited. `--invert` turns it around.
- `--grow` widens the selection (default 10 for replacing, 18 for removing, 4 for the background), `--blur` softens its edge.

Run `vselect` first when it is not obvious. It writes the mask and a tinted preview and says in how many frames it found something. Everything outside the selection stays pixel for pixel, in full resolution.

`--shape outline` computes exactly the outline (new thing with the same shape), `box` a box around it (another shape). `auto` takes a box only for removing with `inpaint`, and for replacing it lets the language model decide if you use `--rewrite`. Never take a box for removing with `ltx-fill`, it then paints things into it.

## Length, size, crop, sound

- `--start` and `--seconds` pick the part. Limits per run: H3 15 s, LTX 10.5 s, `mmaudio` and `infinitetalk` 30 s, `void` 8 s, `ltx-foley` 7 s, `recam` 5 s, helper tools 1800 frames. Cut longer videos into parts and join them in the Studio or with ffmpeg.
- `--mp` is the size the model computes at (default 0.9, `vfx` and `ref` 0.6, `style` and `warp` 0.5). `--mp-scale 0.7` is quicker, `1.4` finer.
- `--crop auto` computes only the surroundings of a selection, `zoom` enlarges small ones up to three times. Small things need that.
- `--audio keep` (default), `new` (H3 makes sound), `none`. For `foley`, `new` replaces the sound and `mix` lays the effects under it.
- Without a selection the result is scaled back to the original size if it is close, otherwise it has the size of the model. Then `--op upscale`.

## Prompts per engine

`--rewrite` (pack `rewrite`) writes all of this by itself: it sees three frames, the selection and the reference picture, and understands any language. Prompts that already have the right form stay untouched. If you write them yourself:

- **`ltx`:** starts with `edit_anything:`, then one sentence of 10 to 20 words per change that begins with `Replace`, `Add`, `Remove` or `Restyle`: `edit_anything: Replace the yellow raincoat of the woman with a dark red wool coat.` Name the target by color, owner and place. "Make it ..." is unknown to the model. If nothing happens: name it more exactly, split it, `--cfg 2`.
- **`vfx`:** `vfx_edit: <change> while preserving <everything that stays>`. List every visible person, garment and prop with its color: "her long reddish-brown hair, her mustard yellow raincoat, the bright blue umbrella she holds, pose, motion, framing". What is not named with its color gets recolored. Leave out light and background if they should change.
- **`style`:** `style_transfer: Transform this video into <style> style.` or with a picture `style_transfer: Re-render this video in the style of <Picture 1>: <three to five features>.` `--lora-strength 0.7` if the motion changes too much.
- **`inpaint`:** no instruction, only what the area shows afterwards. With `--ref` the picture is `<Picture 1>`.
- **`ltx-fill`:** for a new background and another format the prompt describes the place.
- **Removing with `ltx-fill`, `inpaint`, `void`:** needs no text, the selection says it all. The prompt may name the thing, it is not painted. `--behind "calm open sea in the evening light"` describes what comes to light, for the case that the model fills in something odd.
- **`ref`:** `Edit <Video 1>. ...` For removing the name of the thing is enough.
- **`night`:** first what the picture shows, then the light: "a woman with a red headscarf drives a cream-colored 1960s car along a dry coastal road, cool moonlight from above, headlights on, deep shadows". Whatever the prompt leaves out can turn into something else, an old car into a modern one. `--rewrite` writes such a description by itself, even without any text.
- **`clean`, `warp`:** have fixed sentences, your own text changes little.
- **Reference picture with `edit`:** `"Put the dog from <Picture 1> on the chair" --ref dog.png`. Runs with `vfx`, which moves more lively. `--engine ref` stays closer to the picture.

## Green screen

For a phone, a TV, a poster or a frame with a green area in the video. Works on the CPU, 5 s take 26 to 35 s.

```bash
suprfox.py vedit phone.mp4 "" --op screen --insert app.mp4 --insert-fit cover --insert-timing loop
suprfox.py vedit phone.mp4 "" --op screen --insert photo.png --insert-rotate 90 --gloss 0.3
```

- It finds the largest green area in every frame, fits straight lines to its four sides (so round corners and fingers over a corner do no harm), smooths the corners over time and puts the insert in with the right perspective. Fingers in front stay in front. Reflections move on over the new picture (`--gloss 0` removes them).
- `--insert-fit cover`, `contain`, `stretch`. `--insert-timing loop`, `hold`, `stretch`. `--insert-audio none`, `mix`, `replace`. `--insert-brightness` for dark scenes.
- Another color: `--key-color "#0047bb"`. Area without a key color: select it with `--text` or `--init`, then it is tracked.
- Making such a video: "the phone screen is a solid bright chroma key green, evenly lit, no reflections".
- Limit: something white or light gray in front of a strongly reflecting display is replaced too. Select the area yourself then.

## Camera angle

- `warp` (H3): `--azimuth` -45 to 45 degrees around the subject, `--elevation` -20 to 30, `--distance` below 1 is closer. With `--azimuth-end` and `--elevation-end` it becomes a move, for example `--azimuth 25 --azimuth-end=-25`. 5.5 to 6 min for 3 s at 0.5 MP. It only turns what the shot already shows.
- `ref` (H3) films the scene freely after a description. Take it for the opposite side of a subject and fix everything in the prompt: which side is visible, what is left and right in the picture, where the subject points.
- `recam` works without H3: `--camera pan_left`, `pan_right`, `tilt_up`, `tilt_down`, `zoom_in`, `zoom_out`, `translate_up`, `translate_down`, `orbit_left`, `orbit_right`. 832x480 at 16 fps, at most 81 frames, 10 min. The picture gets softer, and what comes into view at the edge is made up and can look patchy.

## Lip sync and sound effects

- `lipsync` films the clip again in 832x480 at 25 fps: the mouth follows the recording and the person stays recognizable, but gaze and head may drift in the second half. 2.8 min for 4.3 s. `--start-step 3` stays closer to the original. For a new talking scene, generate it with the recording right away (`video.md`, needs H3), that looks better.
- `foley` with `mmaudio`: short English list of what is heard, 45 s for 5 s of video, `ltx-foley` 2 min. `ltx-foley` makes single hits rather than continuous sound and is raised to a normal level. `--volume` sets the level when mixing. Listen to it before you use it.

## Making clips ready for a film

First enlarge, then add frames, then go to the frame rate of the film:

```bash
suprfox.py vedit clip.mp4 "" --op upscale --scale 1.5 --audio none --out big
suprfox.py vedit big/clip_*.mp4 "" --op interpolate --engine rife --factor 4 --audio none --out smooth
```

From 96 frames per second the 30 of the film can be picked without stutter, and every slow motion comes from this version. If the enlarged clip is wider than the film, scale it down before RIFE, that saves half of the time. Shrinking before SeedVR2 gains nothing.

With a fade, a flash or flickering light take `rife`. `film` gives all new frames between two old ones the same brightness, so with `--factor 3` and up the light changes in steps.

## Lessons

- **Small selections** (a few percent of the picture) give nothing or a flat shape when computed in the full frame. The enlarged crop (`--crop zoom`) solves it and is the default for `inpaint` and `ltx`.
- **Similar things next to each other:** a box with `ref` also replaces the second bicycle, which then sticks out at the edge of the box. Select both.
- **A spot on an even wall** is not an object for SAM 3. With a still camera use `--init` with `--static`.
- **The area must be as large as the new thing**, not as the old one. A cup-sized area does not hold a rubber duck, and `ref` cuts off whatever sticks out.
- **`swap` brings the background of the picture along.** Cut the character out first (`select`, then onto plain gray) and say in the prompt that only the person changes.
- **A small flaw in a finished clip:** do not film again. `--op remove` with a few points on the flaw, `--exclude` points around it, `--start` and `--seconds` for the affected part.
- **A mask for your own effects:** `--op matte --backdrop matte` writes a black and white video of the subject. Black in front of black comes out half transparent. Then make the mask from a brightened copy (`ffmpeg -i clip.mp4 -vf "curves=all='0/0 0.15/0.45 1/1'" bright.mp4`) and use it with the original.
- **Filled areas** (`remove`, `background`, `outpaint`, `replace` with `inpaint`) can differ slightly in color from the rest. They have no grain, and stains in them stand still while the ground moves. A mean over 20 frames shows it at once: `ffmpeg -i clip.mp4 -vf "tmix=frames=20" -frames:v 1 -ss 1 mean.png`. Grain over the whole clip evens out at least the missing grain: `-vf "noise=alls=6:allf=t"`.
- **`restyle` can flash:** about every 17 frames a single one shows a detail that is missing before and after it. Step through the clip. If a stop-motion look fits, hold every picture for two frames and take the calmer one of each pair.
- **Edited clips can be framed slightly differently.** Measure before you lay before and after on top of each other.
- `ltx-fill` fills with background and ignores what you want to put there. That is why `replace` does not offer it.
