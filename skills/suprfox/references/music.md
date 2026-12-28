# Music: songs, instrumentals, covers

`suprfox.py` stands for `python3 scripts/suprfox.py` with the path to this skill. Times were measured on an RTX 5090.

```bash
suprfox.py music "English, warm female vocal, contemporary pop, 96 BPM, piano, electric bass, restrained drums" --lyrics-file song.txt --title "First Snow"
suprfox.py music "Instrumental, playful ukulele, light percussion, 110 BPM" --instrumental --seconds 30
suprfox.py music "Swing version, big band, male crooner" --lyrics-file song.txt --cover original.mp3
```

## Models

| `--model` | Character | Length | 80 s song | License |
| --- | --- | --- | --- | --- |
| `yue2` (default) | plans melody and chords as a score first, 48 kHz | up to 360 s, ends with the lyrics | 22 s | CC BY-NC 4.0, not commercial |
| `yue2-ftw` | larger community version | up to 360 s | 31 s | CC BY-NC-SA 4.0, not commercial |
| `ace-flash` | sounds very natural, sings the lyrics almost without mistakes | up to 600 s | 27 s | commercial use below USD 500,000 a year, products and services that use it show "[ACE Music](https://acemusic.ai)" with this link |
| `minimax-music3` | needs detailed style texts, 44.1 kHz, no score, no cover | up to 300 s | | commercial use below USD 20 million a year, name "MiniMax-Music3" must be shown |

For a song with vocals try `ace-flash` first. For an instrumental, a score or exact control over tempo and key take `yue2`.

## Style

- **`yue2`:** a line of tags: language, genre, voice, tempo, instruments, mood. "German, soft male vocal, indie folk, 84 BPM, acoustic guitar, upright bass, intimate".
- **`ace-flash`:** two or three whole sentences: "A melancholic German indie folk song with a soft, close male voice. Fingerpicked acoustic guitar and upright bass carry it, brushed drums enter in the second verse. About 84 BPM, intimate and dry." Write them yourself: in comparisons the songs came out calmer with `--rewrite`, and German lyrics got an English accent.
- **`minimax-music3`:** three paragraphs, otherwise it sounds broken:

```text
Global Metadata: genre, mood, tempo, key, length, production
Vocal Details: gender, range, tone, delivery, effects
Arrangement: what plays when, from the intro to the end
```

- For a clear sound add: "Crystal clear high fidelity studio production: bright open highs, crisp hi-hats and snare, clean transients, tight punchy low end, wide stereo image".
- For a start without an intro add: "The very first beat is a big downbeat with full drums and bass, no intro."
- `--vocal male` or `female` appends the voice. `--exclude "drums, electric guitar"` (only `yue2*`) is a tendency, not a guarantee, and doubles the time.
- Real artists as a style: describe their sound instead of the name.

## Lyrics

```text
[Verse]
Snow is falling on the quiet street
...
[Chorus]
...
[Outro]
```

- Sections `[Verse]`, `[Chorus]`, `[Bridge]`, `[Outro]`, one line per phrase. Eight lines give about 45 seconds. The song ends when the lyrics end, `--seconds` is only the upper limit.
- Even line lengths sing better. Write numbers and abbreviations as words.
- Repeat the chorus in full, not as "[Chorus] x2".

## Score, melody, covers

- `yue2` writes its plan next to the song as `.abc` (text score) and `.mid` (MIDI with voice, instrument and chords). It is the plan, not a transcript, so small differences are normal.
- `--plan melody` plans the melody only, `--plan off` generates directly. With a plan the result is usually better.
- **Change the notes:** edit the `.abc` file and pass it with `--abc`.
- `--bpm`, `--key "A minor"` and `--meter 3/4` go into the head of the score. They only bind when there is a plan. For `ace-flash` they are a strong wish.
- **Cover:** `--cover song.mp3` keeps the melody of an existing song, style and lyrics are new (pack `cover`, works with `yue2`, `yue2-ftw` and `ace-flash`). The rights in the original melody stay with its owner. Tell the user when they want to publish it.

## Fine control

| Option | Effect |
| --- | --- |
| `--quality draft`, `standard`, `high` | half, normal or one and a half times the steps |
| `--weirdness 0` to `100` | 50 is normal, lower is tamer |
| `--style-influence 0` to `100` | how closely style and lyrics are followed (`yue2*`) |
| `--variety 0` to `100` | higher repeats less |
| `--seed` | another seed is another song, the cheapest way to a better one |
| `--format mp3` | instead of FLAC |
| `--rewrite` | turns a wish in any language into the form of the model |

## Habits

- Generate three or four seeds and let the user choose. You cannot hear the result, so say what you can measure (length, level) and nothing about its beauty.
- Background music for a film: describe the course of the film in the style ("starts sparse, builds from 0:20, big finish"), generate it a little longer and fade it out in the Studio. Freely generated music sounds better there than one forced onto `--abc`.
- Voice, drums or bass as separate tracks do not exist here. `stems` separates speech, music and effects of a film sound track, not the instruments of a song.
