"""SUPRfox: MMAudio with correct frame selection.

The sampler from ComfyUI-MMAudio takes the first frames of the video for both frame sequences (8 per second for CLIP, 25 per second for
synchronization) and thus assumes a video that runs at 8 and at 25 frames per second at the same time. At 24 frames per second,
CLIP sees only the first third of the clip this way, and synchronization drifts slightly. This node selects the frames by the real frame rate
and then calls the pack's sampler.
"""
import sys

import torch


class SuprfoxMMAudioSampler:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "mmaudio_model": ("MMAUDIO_MODEL",),
            "feature_utils": ("MMAUDIO_FEATUREUTILS",),
            "images": ("IMAGE",),
            "fps": ("FLOAT", {"default": 24.0, "min": 1.0, "max": 240.0, "step": 0.001}),
            "duration": ("FLOAT", {"default": 8.0, "min": 0.5, "max": 600.0, "step": 0.01}),
            "steps": ("INT", {"default": 25, "min": 1, "max": 200}),
            "cfg": ("FLOAT", {"default": 4.5, "min": 0.0, "max": 20.0, "step": 0.1}),
            "seed": ("INT", {"default": 0, "min": 0, "max": 0xffffffffffffffff}),
            "prompt": ("STRING", {"default": "", "multiline": True}),
            "negative_prompt": ("STRING", {"default": "", "multiline": True}),
            "mask_away_clip": ("BOOLEAN", {"default": False}),
            "force_offload": ("BOOLEAN", {"default": True}),
        }}

    RETURN_TYPES = ("AUDIO",)
    RETURN_NAMES = ("audio",)
    FUNCTION = "sample"
    CATEGORY = "SUPRfox"

    def sample(self, mmaudio_model, feature_utils, images, fps, duration, steps, cfg, seed, prompt, negative_prompt, mask_away_clip, force_offload):
        import nodes
        base = nodes.NODE_CLASS_MAPPINGS.get("MMAudioSampler")
        if base is None:
            raise RuntimeError("ComfyUI-MMAudio is missing (custom_nodes/ComfyUI-MMAudio)")
        mod = sys.modules[base.__module__]
        from torchvision.transforms import v2
        n = images.shape[0]
        fps = float(fps)

        def pick(video, rate, seconds):
            count = max(1, int(rate * seconds))
            idx = torch.clamp(torch.round(torch.arange(count, dtype=torch.float64) * fps / rate).long(), max=n - 1)
            return video[idx.to(video.device)]

        def process(video, seconds):
            seconds = min(float(seconds), n / fps)
            clip_t = v2.Compose([v2.Resize((384, 384), interpolation=v2.InterpolationMode.BICUBIC), v2.ToPILImage(), v2.ToTensor(),
                                 v2.ConvertImageDtype(torch.float32)])
            sync_t = v2.Compose([v2.Resize(224, interpolation=v2.InterpolationMode.BICUBIC), v2.CenterCrop(224), v2.ToPILImage(), v2.ToTensor(),
                                 v2.ConvertImageDtype(torch.float32), v2.Normalize(mean=[0.5, 0.5, 0.5], std=[0.5, 0.5, 0.5])])
            clip = torch.stack([clip_t(f) for f in pick(video, 8.0, seconds).permute(0, 3, 1, 2)])
            sync = torch.stack([sync_t(f) for f in pick(video, 25.0, seconds).permute(0, 3, 1, 2)])
            return clip, sync, seconds

        original = mod.process_video_tensor
        mod.process_video_tensor = process
        try:
            return base().sample(mmaudio_model, seed, feature_utils, duration, steps, cfg, prompt, negative_prompt, mask_away_clip, force_offload, images=images)
        finally:
            mod.process_video_tensor = original


NODE_CLASS_MAPPINGS = {"SuprfoxMMAudioSampler": SuprfoxMMAudioSampler}
NODE_DISPLAY_NAME_MAPPINGS = {"SuprfoxMMAudioSampler": "Sound effects for video, MMAudio (SUPRfox)"}
