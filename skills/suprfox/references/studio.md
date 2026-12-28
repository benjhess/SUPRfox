# Studio: films from a storyboard

`studio.py` stands for `python3 scripts/studio.py` with the path to this skill. It talks to the web interface (`SUPRFOX_URL`, default http://127.0.0.1:8189), so that has to run. Projects are the same ones the user sees in the tab Studio, and both of you can work on one at the same time.

- [The way to a film](#the-way-to-a-film)
- [The storyboard file](#the-storyboard-file)
- [Cast](#cast)
- [Changing a project](#changing-a-project)
- [Sound: volume, pitch, equalizer, stems](#sound-volume-pitch-equalizer-stems)
- [Looks: the color mood](#looks-the-color-mood)
- [Export](#export)

## The way to a film

Generate in stages and show the user every stage. A wrong face costs seconds in the cast and an hour in ten finished scenes.

```bash
studio.py storyboard board.json                       # creates the project, prints its ID, generates nothing yet
studio.py generate ID --only cast --wait              # the characters and things
studio.py generate ID --only cast,first,last --wait   # the start and end images of the scenes
studio.py generate ID --wait                          # scenes, music, speech: everything that is still missing
studio.py export ID --out film.mp4                    # render (CPU, the GPU stays free)
```

`generate` only makes what is missing. To replace something, name it: `--cast NAME`, `--clip CLIP --slot first`, `--clip CLIP`. The new take goes into the film, the earlier ones stay in the project (in the editor under "Earlier versions"). `show ID` lists tracks, clips with their IDs, and what is ready, running or still in the queue. `wait ID` and `generate --wait` wait for all jobs of the project, name what went wrong and exit with 1 if something did. One clip that fails does not stop the others.

## The storyboard file

```json
{
  "name": "The Lighthouse",
  "format": "16:9",
  "fps": 30,
  "cast": [
    {"name": "Keeper", "kind": "person", "image": "Portrait of a lighthouse keeper around 60, gray beard, dark blue wool sweater, plain gray background, even light, photo"},
    {"name": "Lantern", "kind": "object", "file": "photos/lantern.jpg"}
  ],
  "scenes": [
    {"title": "Storm", "seconds": 5,
     "first_image": "A white lighthouse on a cliff at night, heavy rain, its beam cuts through the dark, wide shot, photo",
     "prompt": "Wide shot of a white lighthouse on a cliff at night. The beam sweeps through the rain, waves break on the rocks. Static camera. Wind, surf, distant thunder, no music."},
    {"title": "The stairs", "seconds": 6, "xfade": 0.6,
     "first_image": {"prompt": "The man from <ref_image_0> climbs a narrow spiral staircase and holds the lantern from <ref_image_1>, warm light on stone walls, medium shot, photo",
                     "model": "klein", "cast": ["Keeper", "Lantern"]},
     "prompt": "The old man climbs the last steps, the lantern swings in his hand. The camera follows from below. Footsteps on stone, his heavy breath, no music."},
    {"title": "Harbor", "file": "footage/harbor.mp4", "off": 2, "dur": 4},
    {"title": "The letter", "image": "An old letter on a wooden table, candlelight, close-up, photo", "seconds": 3, "motion": "zoom-in"}
  ],
  "music": {"prompt": "Instrumental, slow cello and piano, tense, 70 BPM, builds up at the end", "seconds": 18, "vol": 0.5, "afOut": 2},
  "audio": [{"name": "Narrator", "speech": {"text": "[calm] They were late that night.", "voice": "Narrator"}, "start": 5.5}],
  "texts": [{"content": "The Lighthouse", "start": 0.5, "dur": 3, "size": 0.12, "in": {"type": "fade", "dur": 0.5}}],
  "images": [{"file": "logo.png", "start": 12, "dur": 3, "scale": 0.3, "y": 0.35}]
}
```

- **`format`:** 16:9 (1920x1080), 9:16 (1080x1920), 1:1, 4:3, 21:9. `fps` of the film, independent of the frame rate of the clips.
- **Scenes** line up one after another on the video track. `prompt` describes the video, `first_image` and `last_image` the pictures it starts and ends with: a prompt, or an object with `prompt`, `model`, `cast`, `refs` and every other field of an image job. `first`, `last` and `file` take something finished instead. With `image` (a prompt or an image job) or a picture as `file`, the scene is a still that `motion` brings to life. A whole film of stills, speech and music needs no video model, that is the way for small cards. Stills are made at about one megapixel (1360x768 in 16:9), and the export enlarges them. `"image": {"prompt": "...", "mp": 2}` makes them as large as the film, which pays off with `zoom-in`. `seconds` is the length, `model` the video model, `params` more fields of a video job such as `{"steps": 20, "seed": 7, "enhance": true}` (names in `api.md`). `xfade` crossfades from the scene before: both overlap for that long, so the film gets shorter by it and everything after it moves forward.
- **`off`** skips that many seconds at the beginning of a finished file, `dur` limits its length. `vol`, `mute`, `speed`, `scale`, `x`, `y`, `rot`, `opacity`, `motion` (`zoom-in`, `zoom-out`, `pan-left`, `pan-right` for still images) and `look` work on every clip that can use them.
- **Positions** are fractions of the frame: `x` and `y` move away from the center (`y: 0.35` is near the bottom), `scale: 1` fills the frame, `size` is the height of the letters. **Times** are seconds.
- **`in`** and **`out`:** `{"type": "fade", "dur": 0.5}`, also `slide-left`, `slide-right`, `slide-up`, `slide-down`, `zoom`.
- **Texts:** `font` (Unbounded, Onest, JetBrains Mono, system fonts, or one the user uploaded under Fonts), `color`, `bold`, `italic`, `align`, `stroke`, `strokeW`, `shadow` 0 to 1, `bg`, `bgOp`, `spacing`.
- **Speech clips** take `voice` or `voices`, the name or ID of a voice in the library of the web interface (`GET /api/voices` lists them, `api.md` shows how to add one). Without it the voice is invented. `speed` inside `speech` (1 to 2) makes the voice faster with the same pitch. All other fields of a speech job work too.
- **Sound you already have** is an audio clip with `file`: `"audio": [{"file": "music.flac", "start": 0, "dur": 12, "afOut": 2}]`. `name`, `off`, `vol`, `pitch` and `eq` work there too.
- **Music** takes the fields of a music job besides `vol`, `start` and the fades: `model`, `lyrics` or `"instrumental": true`, `seed`, `bpm`, `key` and more (table in `api.md`, advice in `music.md`). It starts at 0 unless `start` says otherwise. Generated scenes and music rarely have exactly the length you asked for. Ask for a few seconds more music than you need, then cut it to the end of the last scene: `{"op": "update_clip", "id": MUSIC, "set": {"dur": 14.4}}`. A film lasts until its last clip ends, so music that is too long leaves a black picture at the end.
- Local paths, in the storyboard as well as in the operations below, are relative to the folder you call the script from. It uploads the files by itself.

## Cast

Characters, things, places and styles that should look the same in every scene. `kind` is `person`, `object`, `place` or `style`, the picture comes from `image` (a prompt or an image job) or from `file`.

- A start image with `"cast": ["Keeper", "Lantern"]` gets their pictures as reference images, in the order of the cast list, before its own `refs`. Address them with the placeholder of the image model: `<ref_image_0>` for `klein`, `<image1>` for `qwen` (table in `images.md`).
- The best pictures show one person alone, from the front, on a plain background in even light. Then the scene decides on light and pose.
- With cast and no `model`, an editing model is chosen. Scenes themselves only use the cast with `h3-ref`. For every other video model the cast works through the start image, and that is enough in most films.
- Changing a cast picture does not change finished scenes. Generate their start images and then the scenes again.
- **Without an editing model** there are no reference images. Then describe the thing with exactly the same words in every prompt and give all pictures the same `seed`. In a test film with `zimage-turbo` a paper boat stayed recognizable that way through four pictures. Faces need the cast.

## Changing a project

`studio.py ops ID ops.json` runs a list of operations (`-` reads from standard input). Either all of them succeed or none is saved.

```json
[
  {"op": "update_clip", "id": "c1a2b3c4", "set": {"vol": 0.4, "prompt": "New description", "seconds": 7}},
  {"op": "generate", "id": "c1a2b3c4", "slot": "main"},
  {"op": "add_clip", "type": "text", "text": {"content": "Three days later", "size": 0.07}, "start": 11, "dur": 2.5},
  {"op": "split_clip", "id": "c5d6e7f8", "at": 8.2},
  {"op": "crossfade", "id": "c9d0e1f2", "dur": 0.8}
]
```

| Operation | Fields |
| --- | --- |
| `project` | `name`, `format` or `width` and `height`, `fps`, `look` |
| `add_track`, `update_track`, `remove_track` | `kind` video or audio, `name`, `index`; `id`, `set` with `name`, `mute`, `hidden` |
| `add_clip` | `type` scene, video, image, text or audio, then the fields from the storyboard. An audio clip takes `file`, `music` or `speech`. `track` and `start` are optional |
| `update_clip` | `id`, `set` (any clip value), `file` (another picture, video or sound, see below), `files` (inputs of the job, for example `{"first": "start.png"}`), `cast` (`{"first": ["Keeper"]}`), `look` |
| `remove_clip` | `id`, `ripple: true` closes the gap |
| `split_clip`, `crossfade` | `id` and `at` (seconds in the film), `id` and `dur` (with the clip before) |
| `add_cast`, `update_cast`, `remove_cast` | `name`, `kind`, `image` or `file`; `id` or `name` with `set` |
| `generate`, `generate_all` | `id` with `slot` main, first or last, or `cast`; `only` as a list |

Tracks higher in the list lie in front. `show ID --json` prints the whole project.

**Repairing a picture** is often better than making it again. `show ID --json` names the file of every clip in `src.url` (put the address of the web interface in front). Download it, change it with `inpaint` or `edit`, and put it back:

```bash
curl -s -o boat.png "http://127.0.0.1:8189/files/o/..."
ffmpeg -f lavfi -i "color=black:s=1360x768,drawbox=x=610:y=300:w=150:h=220:color=white:t=fill" -frames:v 1 mask.png          # or select, see images.md
suprfox.py inpaint boat.png mask.png "A small lit white candle on folded white paper, its flame glows warm on the paper, calm blue-gray water behind it" --out repair
echo '[{"op": "update_clip", "id": "c1a2b3c4", "file": "repair/RESULT.png"}]' | studio.py ops ID -
```

The clip keeps its place, length and movement, a shorter video or sound shortens it. The file from before stays under "Earlier versions".

## Sound: volume, pitch, equalizer, stems

All of it is non-destructive, the files stay as they are.

- `vol` 0 to 2, `mute`, `afIn` and `afOut` (fades in seconds), `pitch` -12 to 12 semitones (the tempo stays).
- `eq`: `{"on": true, "g": [ten values in dB], "lo": 0, "hi": 0}`. The bands are 31, 63, 125, 250, 500 Hz, 1, 2, 4, 8, 16 kHz, each -18 to 18. `lo` cuts everything below, `hi` everything above that frequency in Hz.

| Sound | `g` | `lo` | `hi` |
| --- | --- | --- | --- |
| phone | 0,0,0,0,-2,4,6,2,0,0 | 400 | 3200 |
| old radio | 0,0,0,-2,2,4,3,0,0,0 | 200 | 5000 |
| megaphone | 0,0,0,0,3,8,6,0,0,0 | 500 | 4000 |
| next room | 3,3,2,0,-4,-9,-12,-14,-16,-18 | 0 | 600 |
| clearer voice | 0,0,-1,-3,-1,0,2,4,2,1 | 80 | 0 |
| warmer voice | 0,1,3,2,0,0,-1,-1,-2,-2 | 0 | 0 |
| music under a speaker | 0,0,0,0,-1,-3,-5,-4,-1,0 | 0 | 0 |

- `studio.py stems ID CLIP` splits the sound of a clip into speech, music and effects as three clips at the same place and mutes the original. Handy for removing the music that a video model invented.
- **Mix:** dialog at 1, music under it at 0.15 to 0.3, sound of the scenes at 0.3 to 0.6. You cannot hear it, so measure (`ffmpeg -i film.mp4 -af ebur128 -f null -`, about -14 LUFS for the web) and let the user listen. The export does not change the loudness. If a film is too quiet, raise `vol` where the clips allow it, or finish the file: `ffmpeg -i film.mp4 -c:v copy -af loudnorm=I=-14:TP=-1:LRA=11 -ar 48000 -c:a aac -b:a 384k -aac_pns 0 film-loud.mp4` (with less, the AAC encoder of ffmpeg clicks now and then).
- **A voice that is too quiet:** directions such as `[quiet]` or `[whispers]` can come out 15 to 20 dB below a normal voice, so measure the file of the clip on its own. `"vol": 2` adds 6 dB, all ten bands of the equalizer at 8 add another 8 to 10 dB, and a limiter in the export keeps the peaks at -1 dB. Simpler: speak the text again with a direction that is not about volume, such as `[calm]`.

## Looks: the color mood

A look belongs to the project or to single clips. It never touches texts, and it can be changed or switched off at any time.

```bash
studio.py look ID --preset amberteal                       # the whole film
studio.py look ID --clip CLIP --preset bwhard              # one clip
studio.py look ID --clip CLIP --off                        # this clip without
studio.py look ID --set grain=0.15 --set sh=-0.075,0.012,0.06 --set hi=0.06,0.015,-0.085
suprfox.py grade photo.png --look filmwarm               # any image or video, without a project
```

| Preset | Look |
| --- | --- |
| `noirred` | hard black and white, only red remains |
| `onlyred` | black and white, reds keep their own color |
| `bwhard`, `bwsoft` | black and white with hard or soft contrast |
| `oldfilm` | brownish, with grain and dark edges |
| `bleach` | half desaturated, hard contrast |
| `amberteal` | teal shadows, amber highlights |
| `filmwarm` | golden midtones, creamy highlights |
| `winter`, `cold`, `warm` | cool and muted, bluish, golden |

- `--set` changes single values, `look --list` names all of them with their ranges. `sh`, `mid` and `hi` shift the color of shadows, midtones and highlights (red, green, blue, each -0.3 to 0.3).
- **Own LUTs:** `studio.py lut --add film.cube --name "Film"`, then `--set lut=ID --set lutAmt=0.8`. For `grade` use `--lut film.cube`.
- **`--pre`** applies the look to the start image before the video model gets it. Hard black and white looks hold together better that way.

## Export

`studio.py export ID --out film.mp4`. `--scale 0.5` makes a quick draft, `--crf` sets the quality (17 is very good, 26 small). It is H.264 with AAC sound. Look at frames from every scene and from the transitions before you call a film finished.
