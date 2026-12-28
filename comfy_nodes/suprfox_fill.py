"""Two helpers for redrawing an area with a model that does not see the picture itself: a ground with the colors around the area to paint on,
and a correction afterwards that takes away a difference in light and color along the rim."""
import torch
import torch.nn.functional as F


def fill(image, keep):
    """image (B, C, H, W), keep (B, 1, H, W) with 1 where the picture counts. Halves the picture until no hole is left and carries the colors back up,
    so they run in from the rim, and the deeper the hole, the smoother they get."""
    h, w = image.shape[-2:]
    if max(h, w) == 1 or bool((keep > 0).all()):
        return image * keep
    size = {"kernel_size": 2, "stride": 2, "ceil_mode": True, "count_include_pad": False}
    seen = F.avg_pool2d(keep, **size)
    small = fill(F.avg_pool2d(image * keep, **size) / seen.clamp(min=1e-6), (seen > 0).to(image.dtype))
    return image * keep + F.interpolate(small, (h, w), mode="bilinear", align_corners=False) * (1 - keep)


class SuprfoxFillArea:
    """Takes away what is in the marked area and lets the surroundings run into it."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"image": ("IMAGE",), "mask": ("MASK",)}}

    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "run"
    CATEGORY = "SUPRfox"
    DESCRIPTION = "Fills the marked area with the colors around it. A base for inpainting with models that cannot see the picture."

    def run(self, image, mask):
        x = image[..., :3].movedim(-1, 1).float()
        m = mask if mask.ndim == 3 else mask.reshape(-1, *mask.shape[-2:])
        m = F.interpolate(m[:, None].to(x), x.shape[-2:], mode="bilinear", align_corners=False)
        keep = (m <= 0.01).to(x.dtype).expand(x.shape[0], -1, -1, -1)
        if not bool((keep > 0).any()):                    # everything is marked: there are no surroundings to take colors from
            return (image,)
        return (fill(x, keep).movedim(1, -1).clamp(0, 1),)


def blur(x, sigma):
    r = max(1, round(3 * sigma))
    k = torch.exp(-torch.arange(-r, r + 1).to(x) ** 2 / (2 * sigma * sigma))
    k, c = k / k.sum(), x.shape[1]
    x = F.conv2d(F.pad(x, (r, r, 0, 0), mode="replicate"), k.view(1, 1, 1, -1).expand(c, 1, 1, -1), groups=c)
    return F.conv2d(F.pad(x, (0, 0, r, r), mode="replicate"), k.view(1, 1, -1, 1).expand(c, 1, -1, 1), groups=c)


def widen(m, r):
    return F.max_pool2d(F.max_pool2d(m, (2 * r + 1, 1), 1, (r, 0)), (1, 2 * r + 1), 1, (0, r))


def spread(value, weight):
    """Carries values that are known along a line only (value is already multiplied by weight) into everything beside it. Every halving of the picture doubles
    the weight, because a line gets half as dense."""
    h, w = value.shape[-2:]
    here = value / weight.clamp(min=1e-6)
    if max(h, w) == 1:
        return here
    size = {"kernel_size": 2, "stride": 2, "ceil_mode": True, "count_include_pad": False}
    known = weight.clamp(max=1)
    low = spread(F.avg_pool2d(value, **size) * 2, F.avg_pool2d(weight, **size) * 2)
    return here * known + F.interpolate(low, (h, w), mode="bilinear", align_corners=False) * (1 - known)


def match_tone(new, old, area):
    """new, old (B, C, H, W): the picture with the redrawn area and the original, area (B, 1, H, W): 1 where it was redrawn. Compares the tone in a strip right
    inside the rim with the tone right outside. The strip is as wide as the mask was grown, so it still shows the surroundings when a mask follows a thing
    closely. It counts where the original goes on across the rim, so the new content should too, and where the difference is small enough to be light and not
    another thing. What was found there runs smoothly over the whole area. Returns the picture and how much of the rim counted."""
    u = (new.shape[-1] * new.shape[-2] / 1048576) ** 0.5             # all distances are pixels at one megapixel
    px = lambda v: max(1, round(v * u))
    out, strip = 1 - area, (1 - widen(1 - area, px(4))) * widen(1 - area, px(12))
    if not bool((out > 0).any()) or not bool((strip > 0).any()):
        return new, 0.0
    tone = lambda x, m: blur(x * m, 5 * u) / blur(m, 5 * u).clamp(min=1e-3)
    around, before, drawn = tone(old, out), tone(old, strip), tone(new, strip)
    size = lambda d: d.pow(2).mean(1, keepdim=True)
    rim = ((widen(area, px(2)) - (1 - widen(1 - area, px(4)))) > 0.5) & (blur(out, 5 * u) > 0.1) & (blur(strip, 5 * u) > 0.05)
    trust = rim * torch.exp(-size(around - drawn) / 0.12 ** 2 - size(around - before) / 0.08 ** 2)
    share = (trust.sum((1, 2, 3), keepdim=True) / rim.sum((1, 2, 3), keepdim=True).clamp(min=1))
    trust = trust * (trust > 0.1)
    shift = spread((around - drawn) * trust, trust) * (share / 0.2).clamp(max=1) * blur(area, 4 * u)
    return new + shift, float(share.mean())


class SuprfoxMatchTone:
    """Takes away a difference in light and color between a redrawn area and the picture around it."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"image": ("IMAGE",), "original": ("IMAGE",), "mask": ("MASK",)}}

    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "run"
    CATEGORY = "SUPRfox"
    DESCRIPTION = "Compares the redrawn area with the picture along its rim and evens out the difference in light and color, smoothly over the whole area."

    def run(self, image, original, mask):
        new = image[..., :3].movedim(-1, 1).float()
        fit = lambda x: F.interpolate(x.to(new), new.shape[-2:], mode="bilinear", align_corners=False)
        m = mask if mask.ndim == 3 else mask.reshape(-1, *mask.shape[-2:])
        old = fit(original[..., :3].movedim(-1, 1)).expand(new.shape[0], -1, -1, -1)
        return (match_tone(new, old, (fit(m[:, None]) > 0.5).to(new).expand(new.shape[0], -1, -1, -1))[0].movedim(1, -1).clamp(0, 1),)


NODE_CLASS_MAPPINGS = {"SuprfoxFillArea": SuprfoxFillArea, "SuprfoxMatchTone": SuprfoxMatchTone}
NODE_DISPLAY_NAME_MAPPINGS = {"SuprfoxFillArea": "Fill area with its surroundings (SUPRfox)", "SuprfoxMatchTone": "Match tone of a redrawn area (SUPRfox)"}
