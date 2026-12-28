# HTTP API

The web interface and every other program use the same API, by default at `http://127.0.0.1:8189`. It has no login. By default only this computer reaches it, with `studio_listen` set to `0.0.0.0` the whole network does. Requests and answers are JSON, errors come with status 4xx or 5xx and `{"error": "..."}`.

- [One job from start to finish](#one-job-from-start-to-finish)
- [Files and tokens](#files-and-tokens)
- [Jobs](#jobs)
- [Fields per kind of job](#fields-per-kind-of-job)
- [Selections, voices, fonts](#selections-voices-fonts)
- [Studio](#studio)
- [Everything else](#everything-else)

## One job from start to finish

```bash
B=http://127.0.0.1:8189
T=$(curl -s -F file=@photo.jpg $B/api/upload | python3 -c "import json,sys; print(json.load(sys.stdin)['token'])")
J=$(curl -s -H "Content-Type: application/json" -d "{\"mode\":\"image\",\"prompt\":\"Turn the day into a rainy night\",\"refs\":[\"$T\"]}" $B/api/jobs | python3 -c "import json,sys; print(json.load(sys.stdin)['id'])")
curl -s $B/api/jobs/$J        # until "status" is done, error or canceled
curl -s -o result.png $B/files/o/$J/NAME.png        # "url" of the entry in "files"
```

## Files and tokens

Inputs are passed as tokens, never as paths.

| Token | Points to |
| --- | --- |
| `u:NAME` | an upload: `POST /api/upload`, multipart field `file`, answers with `token`, `url`, type and size |
| `o:JOB/NAME` | a result of a job, as in `files[].token` |
| `i:NAME`, `c:NAME` | a file in ComfyUI's input or output folder |
| `v:NAME` | the sample of a voice |

`GET /files/KIND/NAME` serves the file (`/files/o/JOB/NAME`), with range requests for videos.

## Jobs

| Request | Effect |
| --- | --- |
| `POST /api/jobs` | starts a job, answers `{"id": ...}` |
| `GET /api/jobs` | the newest 80, newest first |
| `GET /api/jobs/ID` | one job |
| `GET /api/history?q=WORDS` | finished jobs of all time, searched and page by page, see [Searching](#searching) |
| `POST /api/jobs/ID/cancel` | stops it |
| `POST /api/jobs/ID/hide` | removes it from the history, the files stay |
| `POST /api/jobs/ID/delete` | removes it and **deletes its files** for good |
| `GET /api/jobs/ID/midi` | the score of a song as MIDI |
| `GET /api/events` | live updates as server-sent events |

A job has `status` (`starting`, `queued`, `running`, `done`, `error`, `canceled`), `progress` 0 to 1, `files` (each with `name`, `token`, `url`, `type`, for sound and video `dur`), `seed`, `model`, `error`, `params` (what was sent, ready to be sent again), `prompt_used` (after `rewrite`), `by` (`agent` if a program asked for it and not a browser), `before` (the original of an edit) and `ext` (more results, for example `ext.stems`).

### Searching

`studio.py history WORDS`, the search field of the web interface and `q` of `/api/history` share one syntax. Everything in a query has to apply, upper and lower case and accents do not matter.

| Query | Finds |
| --- | --- |
| `fox snow` | both words, in title, prompt, lyrics, voice, project, model, kind of job, LoRA, file name or size |
| `"red fox"` | exactly these words in a row |
| `fox\|wolf` | one of the two |
| `fox -night` | jobs without that word |
| `^fox` | only at the beginning of a word, "foxes" but not "outfox". Without `^` parts of words count too |
| `title:lanterns` | only in that field: `title`, `prompt`, `lyrics`, `negative`, `project`, `voice`, `lora`, `model`, `type`, `cmd`, `by`, `file`, `input` (names of the files that went in), `size` (`1920x1080`, also `1080p` or `4K`), `orientation` (`portrait`, `landscape`, `square`), `seed`, `date` |
| `steps:8`, `aspect:16:9` | a setting, by its name in `args` |
| `lora:` | jobs that have this at all |
| `date:2026-12-28`, `date:2026-12` | a day, a month |

The words that only the web interface shows, such as "yesterday" or the German ones, work only there. These parameters narrow the search further:

- `type`: `image`, `video`, `music`, `speech` or `stems`. `model`: its key or name. `cmd`: `image`, `edit`, `t2v`, `i2v`, `vedit`, `vedit:replace` and so on. `by`: `studio` for the web interface, `agent` for programs.
- `after`: only jobs created later (seconds since 1970). `limit`: up to 200, 60 without it. `before`: the next page, it is the `created` of the last job you have.

The answer is `{"jobs", "more", "total", "facets"}`. `facets` counts the hits per type, model, command and source. A job in it also has `type`, `model_name` and `found`, the reasons why it matches (`[["lyrics", "... paper lanterns on the river ..."]]`).

`GET /api/log?q=WORDS&src=studio,job,comfy&limit=200` searches the log the same way, without fields. It goes back several days. `src` picks the source: SUPRfox itself, the output of the jobs, ComfyUI. A line has `n`, `t` (time), `src`, `text` and mostly `job`, and `before=N` continues before line `n`.

## Fields per kind of job

`mode` picks the kind. `prompt`, `model`, `seed` and `rewrite` (true) exist almost everywhere, and without `model` the first installed one of the default order runs. The meaning of all values is the same as on the command line, see the other pages.

| `mode` | Required | Optional |
| --- | --- | --- |
| `image` | `prompt` | `refs` (tokens, the first one is edited), `aspect` or `width` and `height`, `mp`, `count`, `steps`, `cfg`, `negative`, `loras` (`[{"name", "strength"}]`), `enhance`, `ref_mode`, `via`, `strength`, `style_strength`, `ref_mp`, `snapback` |
| `inpaint` | `image`, `mask` (white is redrawn), `prompt` | `refs`, `grow`, `blur`, `mp`, `steps`, `crop` (`on` or `off`, small areas are enlarged by themselves unless `prompt` starts with "Remove"), `denoise` (below 1 refines what is there, then without `prompt`). `zimage` and `zimage-turbo` take no `refs` and want a description of the area instead of an instruction. |
| `upscale` | `image` | `scale` or `mp`, `color`, for `zimage` also `prompt`, `denoise`, `steps` |
| `video` | `prompt` | `first`, `last`, `seconds`, `aspect` or `width` and `height`, `mp`, `fps`, `loop`, `negative`, `enhance`, `turbo`, `steps`. To continue a video: `extend` (token) |
| `video`, MiniMax H3 only | `prompt` | `refs`, `ref_videos`, `ref_audios`, `ref_video_audio`, `keyframes` (`[{"pos": "4.5", "file": TOKEN}]`), `control`, `control_type`, `canny_low`, `canny_high`, `control_strength`, `control_end` |
| `vedit` | `video`, `op` | `prompt`, `engine`, `refs`, `start`, `seconds`, a selection (below), `shape`, `grow`, `blur`, `crop`, `detail` (`fast`, `normal`, `fine`) or `mp`, `audio`, `steps`, `cfg`, `lora_strength` and the fields of the edit (below) |
| `layout` | `layout_video`, `prompt`, a reference in `first`, `last` or `keyframes` | `width` and `height` or `mp`, `fps`, `start`, `seconds`, `frames`, `chunk_frames`, `overlap`, `layout_strength`, `ref_strength`, `lora_strength` |
| `music` | `prompt` (the style) | `lyrics`, `seconds`, `title`, `instrumental`, `vocal`, `cover` (token), `abc`, `plan`, `bpm`, `key` (`"Am"`), `meter`, `quality`, `weirdness`, `style_influence`, `variety`, `exclude`, `format`, `versions` (1 to 4) |
| `speech` | `prompt` (the text) | `voices` (below), `speed` (1 to 2, faster with the same pitch), `speakers`, `language`, `title`, `temperature`, `top_p`, `voice_guidance`, `lines_at_once`, `keep_pauses`, `format`, `versions` |
| `speech`, a finished one | `file` (token from the history), `speed` | `title`, `format`. Makes a faster copy and generates nothing. Text, voices and seed of the first recording stay with it. `args.speed` of the new job is the speed of both steps together |
| `stems` | `file` | `keep`, `mix` (lists of `speech`, `music`, `effects`), `title`, `format` |

- **A video with a start image** takes its shape from the picture, unless `aspect` or `width` and `height` say otherwise. With MiniMax H3 the picture always decides, except when there is an end image as well.
- **`refs` in a video** without `model` select `h3-ref`.
- **Selection in `vedit`**, the first one that is there counts: `mask` (token of a mask video or picture), `init` (painted mask) with `frame_t` (its time in seconds) and `static`, `select_text`, `select` (`subject` or `background`).
- **Fields per `op`:** `sound` (lipsync), `mix` and `volume` (foley), `aspect_to` and `position` (outpaint, `left`, `right`, `top`, `bottom` or `center`: where the video sits in the new picture), `scale` (upscale), `factor` and `slowmo` (interpolate), `deflicker` (strength), `azimuth`, `elevation`, `distance`, `azimuth_end`, `elevation_end`, `camera` (angle), `behind` (remove, for `ltx-fill`, `inpaint` and `void`: what is visible once the thing is gone), `backdrop` with `backdrop_image` or `backdrop_video` (matte), `insert`, `insert_fit`, `insert_rotate`, `insert_timing`, `insert_audio`, `insert_brightness`, `key_color`, `key_tolerance`, `gloss` (screen), `passes`, `ring` (void), `start_step`, `block_swap` (lipsync).
- **`voices`** in the order of the speakers. Each entry is the ID or name of a stored voice, `""` for an invented one, a token, or `{"file": TOKEN, "text": "wording of the sample"}`.

Examples:

```json
{"mode": "vedit", "video": "u:street.mp4", "op": "remove", "select_text": "bicycle, bicycle shadow", "seconds": 5}
{"mode": "vedit", "video": "u:street.mp4", "op": "edit", "prompt": "lass es stark schneien", "rewrite": true}
{"mode": "music", "prompt": "English, female vocal, synth pop, 118 BPM", "lyrics": "[Verse]\n...", "title": "Neon", "versions": 2}
{"mode": "speech", "prompt": "Mia: Did you hear that?\nTom: Hear what?", "voices": ["Mia", "Tom"], "speakers": "context"}
{"mode": "speech", "file": "o:3ef71384fb/intro.flac", "speed": 1.2}
```

## Selections, voices, fonts

- `POST /api/select` with `{"image": TOKEN, "what": "object", "points": [[640, 360]], "exclude": [], "text": "jacket"}` starts a job whose result is a mask for `inpaint`. `what` is `subject`, `background` or `object`.
- `POST /api/vselect` with `video` and a selection as above returns a mask video with a preview.
- `GET /api/voices`, `POST /api/voices` with `{"file": TOKEN, "name": "Mia", "length": "20 s"}`. The sample is cut and transcribed, `busy` is true until then. `POST /api/voices/ID` with `{"name", "text"}` corrects it, `POST /api/voices/ID/delete` removes it.
- `GET /api/fonts`, `POST /api/fonts` (multipart, field `file`, optional `name`), `POST /api/fonts/KEY/delete`.

## Studio

`references/studio.md` explains projects and operations, `scripts/studio.py` wraps these routes.

| Request | Effect |
| --- | --- |
| `GET /api/studio/projects`, `POST` with `{"name", "format", "fps"}` | list, create |
| `GET /api/studio/projects/ID`, `POST /api/studio/projects/ID/delete` | read, move to the folder `deleted` |
| `POST /api/studio/projects/ID/ops` with `{"ops": [...]}` | edit and generate. Answers with `results` (per operation), `started`, `failed` and `doc` |
| `POST /api/studio/projects/ID/export` with `{"scale": 1, "crf": 17}` | render, answers with a job ID |
| `POST /api/studio/projects/ID/stems` with `{"clip": ID}` | split the sound of a clip |
| `GET /api/studio/looks`, `GET /api/studio/luts`, `POST /api/studio/luts` | looks and LUTs |

## Everything else

- `GET /api/ping`: `{"app": "suprfox", "comfyui": true, "queue": 0}`.
- `GET /api/meta` (`?fresh=1` asks ComfyUI again): all models with `installed`, `missing` and the `pack` that brings them, the types of video edit with their engines, `defaults`.
- `POST /api/free`: unload the models. `POST /api/comfy/start`: start ComfyUI if it is stopped.
- ComfyUI itself has its own API, on port 8188 unless the setting `comfy_url` says otherwise. Jobs sent there show up in SUPRfox as well. Names in `extra_data.studio` (`source`, `cmd`, `prompt`, `model`) make them readable.
- Browsers: requests from other origins are refused. A page on another address needs a server in between.
