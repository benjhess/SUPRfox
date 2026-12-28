"""Stem splitting for SUPRfox: turns audio (including a video's audio) into speech, music and sound effects.

ComfyUI ships no local separation (only partner nodes via the cloud). This node runs Bandit v2
(folder bandit_v2, origin and licenses in bandit_v2/ORIGIN.md), a model for film audio: dialog, music, effects.
It runs as a normal job in ComfyUI's queue so that it does not share the GPU with a
running video, and needs no packages besides torch and torchaudio.

Weights: ComfyUI/models/stems/bandit_v2_multi.ckpt (checkpoint-multi.ckpt from https://zenodo.org/records/12701995, CC BY-SA 4.0).
"""
import logging
import os

import torch
import torchaudio

import comfy.model_management as mm
import comfy.utils
import folder_paths

from .bandit_v2.bandit import Bandit

# values from configs/config_dnr_bandit_v2_mus64.yaml (Music-Source-Separation-Training); fs is not listed there, the weights decide (see load)
MODELS = {
    "film": {
        "file": "bandit_v2_multi.ckpt", "rate": 48000, "chunk": 384000, "stems": ["speech", "music", "sfx"],
        "kwargs": dict(in_channels=1, stems=["speech", "music", "sfx"], band_type="musical", n_bands=64, normalize_channel_independently=False,
                       treat_channel_as_feature=True, n_sqm_modules=8, emb_dim=128, rnn_dim=256, bidirectional=True, rnn_type="GRU", mlp_dim=512,
                       hidden_activation="Tanh", hidden_activation_kwargs=None, complex_mask=True, use_freq_weights=True, n_fft=2048, win_length=2048,
                       hop_length=512, window_fn="hann_window", wkwargs=None, power=None, center=True, normalized=True, pad_mode="reflect", onesided=True),
    },
}
CACHE = {}


def model_path(key):
    return os.path.join(folder_paths.models_dir, "stems", MODELS[key]["file"])


def load(key):
    """Loads the model onto the CPU and keeps it there (about 250 MB) so that the next separation starts immediately."""
    if key in CACHE:
        return CACHE[key]
    m, path = MODELS[key], model_path(key)
    if not os.path.isfile(path):
        raise FileNotFoundError("The separation model is missing: %s" % path)
    sd = torch.load(path, map_location="cpu", weights_only=True)       # weights_only: no code from the file is executed
    sd = sd.get("state_dict", sd)
    sd = {k[6:]: v for k, v in sd.items() if k.startswith("model.")} or sd
    err = None
    for fs in (m["rate"], 44100):       # the band limits depend on fs: the weights only fit the value they were trained with
        net = Bandit(fs=fs, **m["kwargs"])
        try:
            net.load_state_dict(sd, strict=True)
        except RuntimeError as e:
            err = e
            continue
        logging.info("SUPRfox Stems: %s loaded (bands for %d Hz)", m["file"], fs)
        CACHE[key] = net.float().eval()      # a few buffers are float64, which Apple chips do not have
        return CACHE[key]
    raise RuntimeError("The weights do not match the model: %s" % str(err)[:400])


def separate(net, wav, chunk, device, batch=4, on_step=None):
    """wav: (channels, length) at the model's sample rate. Processes overlapping chunks and crossfades them.
    Returns (stems, channels, length)."""
    chans, total = wav.shape
    step, fade = chunk // 2, chunk // 10
    border = chunk - step
    pad = border if total > 2 * border else 0
    if pad:
        wav = torch.nn.functional.pad(wav[None], (pad, pad), mode="reflect")[0]
    length = wav.shape[-1]
    starts = list(range(0, max(1, length - border), step)) if length > chunk else [0]
    out, weight, n = None, torch.zeros(length), 0
    ramp_in, ramp_out = torch.linspace(0, 1, fade), torch.linspace(1, 0, fade)
    for b in range(0, len(starts), batch):
        mm.throw_exception_if_processing_interrupted()
        parts, sizes = [], []
        for s in starts[b:b + batch]:
            part = wav[:, s:s + chunk]
            sizes.append(part.shape[-1])
            if part.shape[-1] < chunk:
                part = torch.nn.functional.pad(part[None], (0, chunk - part.shape[-1]), mode="reflect" if part.shape[-1] > chunk // 2 + 1 else "constant")[0]
            parts.append(part)
        with torch.inference_mode():
            est = net(torch.stack(parts).to(device)).float().cpu()       # (chunks, stems, channels, chunk)
        if out is None:
            out = torch.zeros(est.shape[1], chans, length)
        for i, s in enumerate(starts[b:b + batch]):
            size, win = sizes[i], torch.ones(chunk)
            if s > 0:
                win[:fade] = ramp_in
            if s + chunk < length:
                win[-fade:] = ramp_out
            out[..., s:s + size] += est[i][..., :size] * win[:size]
            weight[s:s + size] += win[:size]
            n += 1
            if on_step:
                on_step(n, len(starts))
    out = out / weight.clamp(min=1e-4)
    return out[..., pad:pad + total] if pad else out


class SuprfoxSplitStems:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "audio": ("AUDIO",),
            "model": ([k for k in MODELS if os.path.isfile(model_path(k))], {"tooltip": "film: speech, music and sound effects (Bandit v2)"}),
        }}

    RETURN_TYPES = ("AUDIO", "AUDIO", "AUDIO")
    RETURN_NAMES = ("speech", "music", "effects")
    FUNCTION = "split"
    CATEGORY = "SUPRfox"
    DESCRIPTION = "Splits audio into speech, music and sound effects (Bandit v2). The three stems are as long as the source and add up to almost the original again."

    def split(self, audio, model):
        m = MODELS[model]
        wav, rate = audio["waveform"][0].float(), int(audio["sample_rate"])       # (channels, length)
        if wav.shape[0] > 2:
            wav = wav[:2]
        if wav.shape[-1] < rate // 10:
            raise ValueError("The audio is too short to split (less than a tenth of a second).")
        if rate != m["rate"]:
            wav = torchaudio.functional.resample(wav, rate, m["rate"])
        net, device = load(model), mm.get_torch_device()
        mm.free_memory(4 * 1024 ** 3, device)       # ComfyUI evicts its own models from VRAM when needed
        bar = comfy.utils.ProgressBar(1)

        def step(done, total):
            bar.update_absolute(done, total)
        try:
            net.to(device)
            est = separate(net, wav, m["chunk"], device, on_step=step)
        finally:
            net.to("cpu")
            mm.soft_empty_cache()
        return tuple({"waveform": est[i][None].contiguous(), "sample_rate": m["rate"]} for i in range(len(m["stems"])))


NODE_CLASS_MAPPINGS = {"SuprfoxSplitStems": SuprfoxSplitStems}
NODE_DISPLAY_NAME_MAPPINGS = {"SuprfoxSplitStems": "Split stems (SUPRfox)"}
