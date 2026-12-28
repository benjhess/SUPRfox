"""YuE2 for SUPRfox: excluded styles, and scores with a given tempo, key and time signature.

ComfyUI's YuE2GenerateMusic node guides the music with a counter-condition without style and lyrics (only the instruction). This node does the same,
but puts the styles that should NOT occur into the counter-condition: the guidance (cfg_scale above 1) then pushes the song away from
what is excluded instead of only from the empty condition. Without excluded styles it behaves exactly like the original.

SuprfoxYuE2ABC writes the score like YuE2GenerateABC, but dictates the score header to the model (Q: tempo, K: key, M: time signature).
YuE2 does not reliably follow tempo and key in the style text ('70 BPM, D minor' turned into 142 BPM in B flat major).
If the header is already there, however, the model continues with a matching melody and chords. The node first has the model
write only its own header, swaps in the requested lines and then lets it continue writing from that header.
"""
import re

from comfy.text_encoders.yue2 import ABC_END, ABC_START, EOD, FRAMES_PER_SECOND, INSTRUCTIONS

HEADER = ['X:1', 'T:', 'M:4/4', 'L:1/32', 'Q:1/4=100', 'V: Vocal clef=treble name="Vocal Melody" snm="Vocal"', 'V: Ins clef=treble name="Ins Melody" snm="Inst."', 'K:C']


NOTE = re.compile(r"(?:\^\^|\^|__|_|=)?[A-Ga-g][,']*(\d*(?:/\d*)?)-?")


def mute_voice(abc, voice="voc"):
    """Turns one voice of the score into rests of equal length. Even without lyrics, YuE2 often plans a vocal melody
    that the sound model then hums or sings: for an instrumental the voice stays empty, the chords remain."""
    out, cur, body = [], "", False
    for line in abc.split("\n"):
        if line.startswith("V:"):
            cur = line[2:].strip().lower()
        elif line.startswith("K:"):
            body = True
        elif body and cur.startswith(voice) and not re.match(r"^[A-Za-z]:|^%", line):
            parts = line.split('"')                              # even positions are notes, odd ones chord symbols
            line = '"'.join(NOTE.sub(lambda m: "z" + m.group(1), x) if i % 2 == 0 else x for i, x in enumerate(parts))
        out.append(line)
    return "\n".join(out)


class SuprfoxYuE2ABC:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "clip": ("CLIP",),
            "style": ("STRING", {"multiline": True, "default": ""}),
            "lyrics": ("STRING", {"multiline": True, "default": ""}),
            "seed": ("INT", {"default": 0, "min": 0, "max": 0xffffffffffffffff}),
            "mode": (["full", "melody"],),
            "max_abc_tokens": ("INT", {"default": 8192, "min": 1, "max": 20000}),
            "temperature": ("FLOAT", {"default": 0.7, "min": 0.0, "max": 5.0, "step": 0.01}),
            "top_p": ("FLOAT", {"default": 0.9, "min": 0.01, "max": 1.0, "step": 0.01}),
            "top_k": ("INT", {"default": 30, "min": 1, "max": 32768}),
            "repetition_penalty": ("FLOAT", {"default": 1.005, "min": 0.01, "max": 10.0, "step": 0.005}),
            "penalty_window": ("INT", {"default": 100, "min": 1, "max": 20000}),
            "bpm": ("INT", {"default": 0, "min": 0, "max": 300, "tooltip": "0 = the model chooses"}),
            "key": ("STRING", {"default": "", "tooltip": "Key in ABC notation, e.g. Am, D, Bb, F#m. Empty = the model chooses"}),
            "meter": ("STRING", {"default": "", "tooltip": "Time signature, e.g. 4/4, 3/4, 6/8. Empty = the model chooses"}),
        }, "optional": {
            "mute_vocal": ("BOOLEAN", {"default": False, "tooltip": "Instrumental: the score's vocal line becomes rests, chords and instrumental voice remain"}),
        }}

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("abc",)
    FUNCTION = "run"
    CATEGORY = "SUPRfox"

    def run(self, clip, style, lyrics, seed, mode, max_abc_tokens, temperature, top_p, top_k, repetition_penalty, penalty_window, bpm, key, meter, mute_vocal=False):
        out = self.compose(clip, style, lyrics, seed, mode, max_abc_tokens, temperature, top_p, top_k, repetition_penalty, penalty_window, bpm, key, meter)
        return (mute_voice(out) if mute_vocal else out,)

    def compose(self, clip, style, lyrics, seed, mode, max_abc_tokens, temperature, top_p, top_k, repetition_penalty, penalty_window, bpm, key, meter):
        def write(start, budget):
            tokens = clip.tokenize(style, lyrics=lyrics, cot=mode, seed=seed, max_tokens=budget, penalty_window=penalty_window)
            if start:
                tokens["prefix"] = tokens["prefix"] + clip.tokenizer.tokenizer.encode(start).ids
            return clip.decode(clip.generate(tokens, max_length=budget, temperature=temperature, top_p=top_p, top_k=top_k, repetition_penalty=repetition_penalty, seed=seed))

        key, meter = key.strip(), meter.strip()
        if not (bpm or key or meter):
            return write("", max_abc_tokens)
        lines = write("", 128).split("\n")                       # the header as the model writes it on its own
        end = next((i for i, l in enumerate(lines) if l.startswith("K:")), None)
        head = lines[:end + 1] if end is not None and any(l.startswith("Q:") for l in lines[:end]) and any(l.startswith("M:") for l in lines[:end]) else list(HEADER)
        for i, l in enumerate(head):
            if bpm and l.startswith("Q:"):
                unit = "3/8" if (meter or next((x[2:] for x in head if x.startswith("M:")), "")).strip() in ("6/8", "12/8", "9/8") else "1/4"
                head[i] = "Q:%s=%d" % (unit, bpm)
            elif key and l.startswith("K:"):
                head[i] = "K:" + key
            elif meter and l.startswith("M:"):
                head[i] = "M:" + meter
        start = "\n".join(head) + "\n"
        return start + write(start, max_abc_tokens)


class SuprfoxABCMute:
    """Turns the vocal line of a finished score into rests (for instrumentals with models whose score node cannot do this itself)."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"abc": ("STRING", {"forceInput": True})}}

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("abc",)
    FUNCTION = "run"
    CATEGORY = "SUPRfox"

    def run(self, abc):
        return (mute_voice(abc),)


class SuprfoxAcePlan:
    """Sets tempo, key and time signature in the plan that ACE Music Flash wrote itself (YAML: bpm, keyscale, timesignature).
    The rest of the plan (description, language) stays. Score and music are then created with this plan."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "plan": ("STRING", {"forceInput": True}),
            "bpm": ("INT", {"default": 0, "min": 0, "max": 300, "tooltip": "0 = as in the plan"}),
            "keyscale": ("STRING", {"default": "", "tooltip": "e.g. A minor, D major. Empty = as in the plan"}),
            "timesignature": ("STRING", {"default": "", "tooltip": "Numerator of the time signature, e.g. 4, 3, 6. Empty = as in the plan"}),
        }}

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("plan",)
    FUNCTION = "run"
    CATEGORY = "SUPRfox"

    def run(self, plan, bpm, keyscale, timesignature):
        plan = plan.replace("<think>", "").replace("</think>", "").strip()
        for key, value in (("bpm", bpm or ""), ("keyscale", keyscale.strip()), ("timesignature", timesignature.strip())):
            if not value:
                continue
            line = "%s: %s" % (key, value)
            plan = re.sub(r"(?m)^%s:.*$" % key, line, plan) if re.search(r"(?m)^%s:" % key, plan) else plan + "\n" + line
        return (plan,)


class SuprfoxYuE2Music:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "clip": ("CLIP",),
            "style": ("STRING", {"multiline": True, "default": ""}),
            "lyrics": ("STRING", {"multiline": True, "default": ""}),
            "exclude": ("STRING", {"multiline": True, "default": "", "tooltip": "Styles that should not occur. Only has an effect with cfg_scale above 1."}),
            "abc": ("STRING", {"multiline": True, "default": ""}),
            "seed": ("INT", {"default": 0, "min": 0, "max": 0xffffffffffffffff}),
            "mode": (["full", "melody"],),
            "max_duration": ("FLOAT", {"default": 360.0, "min": 0.04, "max": 900.0, "step": 0.04}),
            "temperature": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 5.0, "step": 0.01}),
            "top_p": ("FLOAT", {"default": 0.95, "min": 0.01, "max": 1.0, "step": 0.01}),
            "top_k": ("INT", {"default": 100, "min": 1, "max": 32768}),
            "repetition_penalty": ("FLOAT", {"default": 1.2, "min": 0.01, "max": 10.0, "step": 0.01}),
            "cfg_scale": ("FLOAT", {"default": 1.5, "min": 0.0, "max": 100.0, "step": 0.01}),
        }}

    RETURN_TYPES = ("CONDITIONING", "FLOAT")
    RETURN_NAMES = ("conditioning", "seconds")
    FUNCTION = "run"
    CATEGORY = "SUPRfox"

    def run(self, clip, style, lyrics, exclude, abc, seed, mode, max_duration, temperature, top_p, top_k, repetition_penalty, cfg_scale):
        if not abc.strip():
            mode = "off"
        tokens = clip.tokenize(style, lyrics=lyrics, cot=mode, seed=seed, abc=abc, max_tokens=max(1, round(max_duration * FRAMES_PER_SECOND)),
                               temperature=temperature, top_p=top_p, top_k=top_k, repetition_penalty=repetition_penalty, cfg_scale=cfg_scale)
        exclude = exclude.strip()
        if exclude:
            # same form as the actual prompt, with the excluded styles and empty lyrics
            ids = clip.tokenizer.tokenizer.encode(f"{INSTRUCTIONS[mode]}\n[Tags]\n{exclude}\n[Lyrics]\n\n").ids
            # without a score, ComfyUI only appends the music start to the counter-condition: replicate the prompt's empty score brackets here
            tokens["negative"] = [EOD] + ids + ([ABC_START, ABC_END] if mode == "off" else [])
        conditioning = clip.encode_from_tokens_scheduled(tokens)
        return (conditioning, conditioning[0][1]["yue2_frames"] / FRAMES_PER_SECOND)


NODE_CLASS_MAPPINGS = {"SuprfoxYuE2Music": SuprfoxYuE2Music, "SuprfoxYuE2ABC": SuprfoxYuE2ABC, "SuprfoxABCMute": SuprfoxABCMute, "SuprfoxAcePlan": SuprfoxAcePlan}
NODE_DISPLAY_NAME_MAPPINGS = {"SuprfoxYuE2Music": "YuE2 music with excluded styles (SUPRfox)", "SuprfoxYuE2ABC": "YuE2 score with tempo, key and time signature (SUPRfox)",
                              "SuprfoxABCMute": "Score: mute vocal line (SUPRfox)", "SuprfoxAcePlan": "ACE Music plan: tempo, key, time signature (SUPRfox)"}
