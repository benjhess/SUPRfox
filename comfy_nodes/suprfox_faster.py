"""SUPRfox: faster speech.

Speeds up a recording while the pitch of the voice stays (atempo, the filter of ffmpeg that ComfyUI brings along in PyAV). This happens in the graph and not
afterwards on the computer that sent the job: that way the web UI, an agent and ComfyUI itself all get the same finished file. As the recording comes out of
ComfyUI's cache, another speed for the same seed takes a second.

Compared with rubberband and two other methods on recordings of Drama 3, atempo left the voices cleanest. Runs on the CPU.
"""
from fractions import Fraction

import av
import torch

BLOCK = 65536


def faster(sound, rate, speed):
    """sound: [channels, samples] as float32. The result is shorter by the factor speed."""
    layout = "mono" if sound.shape[0] == 1 else "stereo"
    graph = av.filter.Graph()
    start = graph.add_abuffer(sample_rate=rate, format="fltp", layout=layout, time_base=Fraction(1, rate))
    end = graph.add("abuffersink")
    graph.link_nodes(start, graph.add("atempo", "%.4f" % speed), graph.add("aformat", "sample_fmts=fltp"), end).configure()
    data, out = sound.contiguous().numpy(), []

    def collect():
        while True:
            try:
                out.append(torch.from_numpy(end.pull().to_ndarray().copy()))
            except (av.error.BlockingIOError, av.error.EOFError):
                return

    for at in range(0, data.shape[1], BLOCK):
        frame = av.AudioFrame.from_ndarray(data[:, at:at + BLOCK].copy(), format="fltp", layout=layout)
        frame.sample_rate, frame.pts, frame.time_base = rate, at, Fraction(1, rate)
        start.push(frame)
        collect()
    start.push(None)
    collect()
    return torch.cat(out, 1) if out else sound


class SuprfoxFaster:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"audio": ("AUDIO",),
                             "speed": ("FLOAT", {"default": 1.2, "min": 1.0, "max": 2.0, "step": 0.01, "tooltip": "1 leaves the recording as it is, 2 is twice as fast. The pitch stays."})}}

    RETURN_TYPES = ("AUDIO",)
    FUNCTION = "run"
    CATEGORY = "SUPRfox"
    DESCRIPTION = "Makes speech faster without changing the pitch of the voice."

    def run(self, audio, speed):
        sound = audio["waveform"]
        if speed <= 1.0 or not sound.shape[-1]:
            return (audio,)
        sound = sound.detach().float().cpu()
        if sound.shape[1] > 2:          # speech has one or two channels, more would drift apart
            sound = sound.mean(1, keepdim=True)
        parts = [faster(s, int(audio["sample_rate"]), speed) for s in sound]
        n = max(p.shape[1] for p in parts)
        return (dict(audio, waveform=torch.stack([torch.nn.functional.pad(p, (0, n - p.shape[1])) for p in parts])),)


NODE_CLASS_MAPPINGS = {"SuprfoxFaster": SuprfoxFaster}
NODE_DISPLAY_NAME_MAPPINGS = {"SuprfoxFaster": "Faster speech (SUPRfox)"}
