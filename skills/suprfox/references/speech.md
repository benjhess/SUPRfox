# Speech, cloned voices, dialogs, stems

`suprfox.py` stands for `python3 scripts/suprfox.py` with the path to this skill. Speech runs on Fish Audio Drama 3 (pack `speech`): NVIDIA cards only, 83 languages, 44.1 kHz, up to 16 speakers. Times were measured on an RTX 5090.

**License:** Fish Audio Community License. Commercial use below USD 500,000 a year, not as a hosted voice service for others. Products and services that contain the model show the notice "Built with Fish Audio", finished recordings do not need it. Voices of recognizable people only with their consent.

- [Speaking a text](#speaking-a-text)
- [Stage directions](#stage-directions)
- [Pace](#pace)
- [Voices](#voices)
- [Dialogs](#dialogs)
- [Getting it lively](#getting-it-lively)
- [Speed and memory](#speed-and-memory)
- [Stems: speech, music and effects apart](#stems-speech-music-and-effects-apart)

## Speaking a text

```bash
suprfox.py speech "Welcome back. Tonight we look at the stars." --voice narrator.wav --voice-text "What the sample says, word for word"
suprfox.py speech --text-file script.txt --voice narrator.wav --language en --title "Intro" --format mp3
```

Without `--voice` the model invents a voice, a different one for every seed. For more than one take with the same voice, clone it: use a good result as the sample for the next ones.

## Stage directions

- **Sounds and pauses** in square brackets: `[laughs]`, `[sighs]`, `[pause]`, `[long pause]`, `[whispering]`, `[clears throat]`. Pauses are cut to 0.75 s, so `[long pause]` needs `--keep-pauses`: then it lasts about 1.5 s.
- **Directions** at the start of a line, in free words: `[tired, almost to himself] It has been a long day.`
- **Parts of a sentence:** `<whisper>nobody knows</whisper>`, also `<emphasis>`, `<soft>`, `<fast>`, `<slow>`.
- **Long form** per line:

```text
Direction: warm and amused, small pause before the last word
Line: And that, my friends, is how you make coffee.
```

- Round brackets are read aloud. Never put directions into them.
- Direction plus text of one line should stay below about 270 bytes, otherwise split it.
- Write names and foreign words the way they sound if they come out wrong.

## Pace

```bash
suprfox.py speech "And now, quickly, the news of the day." --speed 1.25        # new speech, faster
suprfox.py speech --file intro.flac --speed 1.2                                # a finished recording, takes a second
```

- **`--speed` makes speech faster, from 1 (as spoken) to 2 (twice as fast), and the pitch of the voice stays.** It is worked in after speaking, so the same seed gives the same take, only shorter.
- **Up to about 1.5 the voice stays clean.** Measured on seven recordings, 1% of the voiced moments become clearly rougher at 1.15, 2% at 1.3, 3% at 1.5, 6% at 1.75 and 10% at 2. In two blind tests with six speeds each, judged by a model that can hear, nothing was noticed up to 1.5. From 1.75 on the speech felt rushed and single consonants blurred. Speech recognition reads the same words at every speed.
- **Listen first, then decide:** `--file` with `--speed` makes a faster copy of a finished recording and generates nothing. In the web interface every finished recording has the same slider. Take the first recording for it, not one that already is faster.
- **Slower is not offered**, stretched speech loses quality. For slow speech clone a slow sample: **a cloned voice speaks at the pace of its sample.** A sample played at 0.8 times its speed (`ffmpeg -i sample.wav -af atempo=0.8 slow.wav`) gave speech at 0.81 times.
- Directions change the pace only a little: `<slow>` or `[speaking very slowly]` make a sentence 8 to 9% longer, `<fast>` or `[speaking very fast]` 4 to 6% shorter.
- In the Studio `speed` is a field of `speech`, see `studio.md`. The speed of the clip itself comes on top.

## Voices

- A sample needs **10 to 30 seconds of clean speech** of one person, without music and echo. The model takes over timbre and also the way of speaking, so a lively sample gives a lively voice.
- `--voice-text` is its exact wording. Without it Qwen3-ASR transcribes the sample. `--voice-length` (default 20 s) limits it.
- `voice clip.mp3` prepares a sample: it cuts at a pause, transcribes and prints `VOICE {"transcript": ...}`. Keep the file and the transcript and pass both next time.
- Music under the sample: remove it first with `stems clip.mp3 --keep speech`.
- The web interface keeps a library of named voices. Over HTTP it is `/api/voices`, see `api.md`.
- Do not clone the voices of the operating system, they stay robotic.

## Dialogs

```bash
suprfox.py speech "Mia: Did you hear that?
Tom: [nervous] Hear what?" --voice mia.wav --voice-name Mia --voice tom.wav --voice-name Tom
```

- Speakers are written as `1:`, `2:` or as names given with `--voice-name`, in the order of the `--voice` options. `--voice -` leaves one speaker without a sample.
- `--speakers line` (default) speaks every line on its own, the voices stay cleanly apart. `context` lets each line hear the one before, which sounds more like a conversation. `speaker` does all lines of one person in one go. `together` does everything at once, right for people who talk over each other.
- With `context` and `together` add `--voice-guidance 1.0` so the voices do not mix. That doubles the time.
- To cut a dialog later, generate every line as its own file.

## Getting it lively

- Give every line its own direction, and a sample in the matching mood: a calm one for the narrator part, an excited one for the joke.
- Make three or four seeds per line and choose. `--temperature` above 1 is livelier, below 1 flatter.
- **Whispering:** `[whispering]` at the start of a line turned a normal voice into a real whisper in our tests, about 20 dB quieter than its speech, so raise it in the mix. If a voice keeps its tone, give it a sample that is whispered itself.
- **Long held vowels:** write them in groups of about five letters with hyphens in between: "GOOOOO-OOOOOAL".
- In advertising avoid `[laughs]`. "cheeky", "playful" or "amused" as a direction sounds more natural.
- Drama 3 speaks. It does not sing, for songs see `music.md`.

## Speed and memory

- 15 s of speech take 5 s, 74 s take 32 s. The first run takes about 40 s more. `--lines-at-once 4` is a quarter faster for long scripts but changes the takes of a seed.
- The model keeps 24.6 GB of experts. On cards with 30 GB or more they are in VRAM. On smaller ones they wait in RAM, locked if the computer has 40 GB of RAM or more, which is the quick way. With 32 GB of RAM they stay unlocked: it works, but ten seconds of speech take one to two minutes and the computer is busy, so close other programs. Two environment variables overrule the decision: `SUPRFOX_DRAMA3_PIN` (`1` locks, `0` does not) and `SUPRFOX_DRAMA3_EXPERTS` (`in VRAM` or `in RAM`). For the web interface they have to be set when it starts.
- Speech twenty times slower than expected: the CUDA kernels could not be built. SUPRfox's node `suprfox_env` sets `CUDA_HOME` for it, so check in `manage.py logs comfyui` whether it was loaded.

## Stems: speech, music and effects apart

```bash
suprfox.py stems film.mp4                                   # three files
suprfox.py stems film.mp4 --mix speech,effects              # plus a mix without music, for a video also a video with it
suprfox.py stems interview.mp3 --keep speech --format mp3
```

Bandit v2 was trained on film sound. It separates **speech, music and sound effects**, not the voice, drums or bass of a song. 18 s took 14 s including loading, 63 s on the CPU. Speech comes out cleanest, music is the weakest track.
