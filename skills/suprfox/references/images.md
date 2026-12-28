# Images: create, edit, inpaint, select, upscale

`suprfox.py` stands for `python3 scripts/suprfox.py` with the path to this skill. All times were measured on an RTX 5090 (32 GB VRAM, 32 GB RAM) at about one megapixel, "first" includes loading the model. Slower cards need more, see `docs/hardware.md` in the repository.

- [Models](#models)
- [Text to image](#text-to-image)
- [Editing and reference images](#editing-and-reference-images)
- [Reference images for models that cannot see](#reference-images-for-models-that-cannot-see)
- [Changing one area: select and inpaint](#changing-one-area-select-and-inpaint)
- [Upscaling and refining](#upscaling-and-refining)
- [Taking over a pose](#taking-over-a-pose)

## Models

| `--model` | Good at | Reads images | Name of an image in the prompt | Steps / CFG | First / next picture |
| --- | --- | --- | --- | --- | --- |
| `zimage-turbo` | photoreal, very quick, small | through `--ref-mode` | | 8 / 1 | 33 / 5 s |
| `zimage` | versatile, styles, negative prompt | through `--ref-mode` | | 25 / 4 | 39 / 16 s |
| `klein` | all-rounder, keeps faces when editing, smooth look | up to 6 | `<ref_image_0>`, `<ref_image_1>` | 16 / 1 | 19 / 5 s, edit 9 s |
| `klein-base` | more variety, difficult prompts | up to 6 | `<ref_image_0>` | 50 / 3.5 | 31 / 23 s |
| `qwen` | most precise editing, leaves the rest alone, lettering | up to 16 | `<image1>`, `<image2>` | 25 / 1 | 27 / 11 s, edit 13 s |
| `qwen-turbo` | the same in 8 steps | up to 16 | `<image1>` | 8 / 1 | 20 / 5 s, edit 6 s |
| `moss` | looks most like a real photo, rebuilds the picture when editing | up to 10 | in words | 25 / 2.5 | 33 / 15 s, edit 23 s |
| `krea` | sharp and clean, 1 to 4 MP | up to 3, as a style only | none | 8 / 1 | 19 / 6 s |
| `krea-raw` | strong colors, up to 1 MP | no | | 52 / 3.5 | 65 / 51 s |
| `flux2`, `flux2-turbo` | long prompts, blends many references | up to 10 | in words: "image 1" | 20 / 4, 8 / 4 | 45 / 33 s, 51 / 15 s |
| `ideogram4`, `ideogram4-turbo` | posters, logos, lettering | through `--ref-mode` | | 20 / 7, 12 / 7 | 41 / 31 s, turbo 21 s |
| `ideogram46` | lettering, design, editing that keeps untouched parts pixel for pixel | up to 4, the first one is edited | in words | 12 / none | 23 / 15 s, edit 11 s |
| `ernie`, `ernie-turbo` | text in pictures (Chinese too), posters, comics | through `--ref-mode` | | 20 / 4, 8 / 1 | 61 / 16 s, 41 / 5 s |
| `ming` | layouts, user interfaces, graphic design | up to 8 | in words | 12 / 1 | 21 / 3 s, edit 6 s |
| `glm` | infographics, long text, diagrams | up to 4 | in words | 50 / 1.5 | 246 / 222 s |
| `h3image` | renders at 4 MP, clean lettering, edits | up to 8 | `<Picture 1>` | 6 / 1 | 53 s, edit 18 to 22 s |
| `h3image-swap` | puts the person of picture 2 in the place of the person in picture 1 | exactly 2 | built in, the prompt may be left out | 6 / 1 | 52 s |

Times are from an RTX 5090 at 1360x768. The first picture with a model includes loading it. `docs/hardware.md` in the repository has the factors for other cards.

Variants with `uncensored` in the name (`zimage-turbo-uncensored`, `moss-uncensored`, `krea-uncensored`, `qwen-uncensored`, `qwen-uncensored-turbo`, `ernie-uncensored`, `ernie-turbo-uncensored`) take the same commands. They are separate packs and never a default. `h3image` and `h3image-swap` carry the MiniMax H3 license, which grants no rights in the EU, the UK, South Korea and the USA: `manage.py` shows that before the download, the user decides.

Every model writes short text into pictures correctly. For long text, tables and diagrams use `glm`, `ideogram46`, `ernie` or `ming`.

## Text to image

```bash
suprfox.py image "A red fox sitting in fresh snow at the edge of a pine forest, soft overcast light, shallow depth of field, 85mm photo" --aspect 3:2
suprfox.py image "..." --model moss --mp 1.5 --count 4 --seed 7
```

- **Size:** `--aspect` with `--mp` (default 1.0), or `--width` and `--height` (rounded to 16, Qwen 32). For a start image of a video use the size of the video: 1280x704 for LTX, 1280x736 for H3.
- **Prompt:** one dense English paragraph. Subject, action, place, light, camera or medium, then what should be written, in quotation marks. Klein needs expressions spelled out ("laughs with her mouth wide open, eyes squeezed shut"), a plain "happy" stays flat.
- **`--negative`** only works with a CFG above 1: `zimage`, `klein-base`, `moss`, `krea-raw`, `flux2`, `ideogram4`, `ernie`, `glm`.
- **`--count`** makes variants in one run, with one seed for all of them.
- **Ideogram** wants a structured description. Short prompts used to come back as a gray picture that says "Image blocked by safety filter", so `ideogram4` and `ideogram46` expand every prompt with a language model (pack `rewrite`). Pass your own JSON description with `--no-enhance`, a prompt that starts with `{` switches it off by itself.
- **`--enhance`** uses the model's own prompt expander (`klein`, `h3image`, `ideogram4`, `ideogram46`, `ernie`, `ming`), `--rewrite` works for all of them.

## Editing and reference images

```bash
suprfox.py edit photo.png "The same woman now wears a dark green wool coat. Face, hair, pose, background and light stay exactly the same."
suprfox.py edit room.png "<image1> with the armchair from <image2> next to the window, same perspective and light" --ref chair.png --model qwen
suprfox.py edit portrait.png "..." --aspect 9:16 --ref-mp 2
```

- The first image is the one you change, `--ref` adds more. Without a size the result keeps the aspect ratio of the first image at about one megapixel (1280x720 turns into 1360x768).
- **Describe the finished picture with the change in it, and say what stays.** Anything you leave out may change.
- Address images by the names in the table. With `moss`, `flux2`, `ideogram46`, `ming` and `glm` describe them instead: "the armchair from the second picture, brown leather with brass studs".
- Which one: `qwen` when everything else must stay untouched. `klein` for people and quick series. `ideogram46` when untouched parts have to be identical pixel for pixel. It puts them back from the source, `--no-snapback` turns that off for changes of the whole picture. `moss` when the result should look like a new photo.
- `krea` takes images only as a style: `edit style.png "A lighthouse at dusk" --model krea --style-strength 0.8`.
- **The same character in many pictures:** make one clean reference first (full body, plain light gray background) and pass it to every later picture. Derive all versions from this one picture, not from each other, otherwise it drifts.
- **Product shots:** put the photo of the product on white, pass it as a reference, describe the new scene around it.

## Reference images for models that cannot see

`zimage`, `zimage-turbo`, `ideogram4`, `ernie` and their variants have no image input. `edit` still works with them, `--ref-mode` decides how:

| `--ref-mode` | What happens | `--strength` | Use it for |
| --- | --- | --- | --- |
| `via` | an editing model (`--via`, default the best installed one) builds the picture from the references, then the chosen model redraws it in its own look | 0.5 | a real likeness. Default if an editing model is installed. Lower the strength if lettering breaks |
| `init` | the image is the starting point | 0.6, another time of day 0.7, style changes 0.75 to 0.85 | new look for the same composition. Default without an editing model |
| `describe` | a language model describes the images, the text goes into the prompt | | the same content without any likeness |
| `control` | the edges of the image set the composition (only `zimage-turbo`, pack `zimage-control`) | 1.0, at 0.8 a pose already drifts | the same room, layout or pose, everything else new |

Times with `zimage-turbo`: `init` 5 s, `describe` 6 s, `control` 4 s, `via` 35 s. The first picture takes about 35 s longer.

## Changing one area: select and inpaint

Only the white part of the mask changes. Everything else stays identical, in the original size of the picture.

```bash
suprfox.py select photo.png --text "jacket"                         # mask by description
suprfox.py select photo.png --points "640,420 700,500" --exclude "300,200"   # by click points in image pixels
suprfox.py select photo.png --what background                       # or subject
suprfox.py inpaint photo.png suprfox-output/select_object_...png "A red leather jacket with a silver zipper"
suprfox.py inpaint room.png mask.png "The dog from <image2> sits on the armchair" --ref dog.png --model qwen
```

- Any picture works as a mask, white means new. Draw masks for shapes that a click cannot find: `ffmpeg -f lavfi -i "color=black:s=1280x720,drawbox=x=400:y=200:w=320:h=320:color=white:t=fill" -frames:v 1 mask.png`, or with Pillow, which is in SUPRfox's own Python (`manage.py config get python`). **Make the area as large as the new thing**, not as large as the old one, plus room for its shadow.
- `--grow` (default 12) widens the mask, `--blur` (default 12) softens its edge. Raise `--grow` when a rim of the old thing stays visible.
- The picture itself counts as image 1. The first reference is `<image2>` with Qwen, `<ref_image_1>` with Klein and `<Picture 2>` with H3 Image. If the prompt does not mention it, the script adds "It looks exactly like the one in ...". With MOSS and FLUX.2 describe it in words.
- **A small area is computed enlarged, together with what is right next to it** (`--crop`). That gives more detail and is the default as long as this part is smaller than a quarter of the picture, with the Z-Image models half. `--no-crop` computes the whole picture. Take that when the new thing has to match something farther away. The exception are prompts that start with "Remove" for a model that sees the picture. A thing that fills the enlarged part is easily taken for the subject and stays, so these get the whole picture.
- These models look at the picture and take the change as an instruction: `klein`, `klein-base`, `qwen*`, `moss*`, `flux2*`, `ideogram46`, `ming`, `h3image`. Times once the model is loaded: `ideogram46` 5 s, `qwen-turbo` 6 s, `klein` 11 s, `qwen` 15 s, `moss` 23 s. If one model fails, try the next, they differ most here.
- **Say where when the area is large.** These models do not know which area is marked. They choose a place for the new thing by themselves, and whatever lands outside the mask is lost: nothing seems to happen, or only a glow is left. In the enlarged part of a small area this hardly happens, "a small brown dog" is enough there, and things outside of it are better not mentioned. In the whole picture name the place: "... on the left, right in front of the lamp post, next to the wall".
- To change or remove something, name it ("make the tram dark green"). With `--rewrite` short wishes in any language are enough ("ein kleiner Hund", "remove this"): the language model gets to see the marked area and names the place or the thing itself.
- **Without an editing model** `zimage-turbo` and `zimage` do it too. They do not see the picture and paint everything you name into the area. So describe the area alone, the way it looks afterwards: the new thing, what it stands on, the light. **Name the colors and the brightness of that very spot**, not the mood of the whole picture: "the dark red side of a boat in the shade, smooth paint without any writing" took the lettering off a boat almost without a trace, "glossy red planks in soft morning light" left a bright patch. Things that are elsewhere in the picture appear a second time when you mention them. Leave out `--ref`: `inpaint street.png mask.png "A small brown dog on a wet sidewalk of small pale stones, soft evening light, photograph" --model zimage-turbo`.
  - Light and color are taken care of: the model starts from the colors around the area, and what is left of a difference along the rim is evened out at the end.
  - With the pack `zimage-control` a ControlNet shows `zimage-turbo` what surrounds the area, and the lines and patterns of walls and ground go on in it. `--context` sets how strongly (default 0.7, 0 turns it off). Above 0.8 odd remains show up.
  - `--denoise 0.8` to `0.9` keeps the shape that is there and changes color or material.
  - For exact work, and for removing anything large, take a model that sees the picture. Where a tram had been, `zimage-turbo` painted another vehicle in three out of three tries.
- Not available here: `--aspect`, `--width`, `--height`, `--count` above 1, `--enhance`.
- **Removing something:** start with "Remove" and tell a model that sees the picture what goes and what comes to light: "Remove the tram and fill in the empty wet street and the houses behind it". For the Z-Image models describe only what is behind it ("the brick wall continues, evenly lit"), never the thing itself. The mask has to cover its shadow and its reflection too, otherwise they stay or something new appears on top of them. `select` finds shadows when you name them: `--text "bicycle, bicycle shadow"`. Where that fails, draw a simple box around all of it, that works well. If nothing changes at all, which happens with `klein` and small things, take `qwen`.

`select` uses SAM 3.1 for objects and BiRefNet for subject and background and needs 2 to 4 seconds. Describe objects in one to three English words. `--threshold` below 0.5 finds more.

## Upscaling and refining

| `upscale --model` | Behavior | Time |
| --- | --- | --- |
| `seedvr2` (default) | faithful, invents nothing, one step. `--scale` 2, 4 or 8 | 1360x768 to 2720x1536 in 5 s, 480x272 to 3840x2176 in 16 s |
| `zimage` | creative, adds detail, goes to 4 MP by default | 15 s, `--scale 3` 50 s |

- Portraits, lettering and anything that has to stay recognizable: `seedvr2`.
- `zimage` with `--denoise` 0.15 to 0.25 stays close, up to 0.35 adds more, above that errors creep in (default 0.33). Pass the prompt of the picture with `--prompt`, that keeps it stable.
- `--scale` and `--mp` exclude each other. `--color lab` (default) matches the colors to the original. Without it dark pictures lose about a fifth of their brightness.
- Transparency is not kept.
- Videos: `vedit clip.mp4 "" --op upscale`.

**Refining details** after upscaling: `inpaint big.png face-mask.png "" --denoise 0.3 --crop`. 0.2 to 0.3 sharpens, 0.35 to 0.45 adds detail, from 0.5 faces turn into other people. The prompt may stay empty.

## Taking over a pose

A photo as a pose reference brings its clothes and its face along. Two steps avoid that:

1. Turn the person into a mannequin: `edit pose.jpg "Replace the person in <image1> with a plain light gray featureless wooden artist mannequin in exactly the same pose, same camera angle and framing. Smooth blank head with no face and no hair, no clothes. Plain white empty background. No watermark, no text." --model qwen`
2. Use only the mannequin as a reference and describe the pose in words too: "`<image1>` is only a pose reference showing a gray mannequin. A woman in a yellow raincoat ... in exactly this pose. Do not show the mannequin, no wooden or gray body, no joints."

With `zimage-turbo` the pack `zimage-control` does it through edges: `--ref-mode control`.
