"""SUPRfox: fill green screen.

The video shows a green area, for example a smartphone display, a TV or a poster. This node finds it
in every frame, determines its four corners and inserts another video or image into it in perspective. Whatever is in front of the area (fingers, hair)
stays in front, because only the green itself is replaced. Specular highlights on the display are kept as brightening.

Runs on the CPU with OpenCV, needs no VRAM.
"""
import json
import math

import numpy as np
import torch


def _green(frame, low, high):
    """Soft mask of the green (0 to 1): how far green is above red and blue, relative to brightness."""
    r, g, b = frame[..., 0], frame[..., 1], frame[..., 2]
    d = g - np.maximum(r, b)
    return np.clip((d - low) / max(1e-4, high - low), 0.0, 1.0)


def _color(frame, key, low, high, satgain=6.0):
    """Soft mask for a freely chosen key color: distance in hue, independent of brightness."""
    k = np.asarray(key, dtype=np.float32)
    k = k / max(1e-4, float(np.linalg.norm(k)))
    n = np.linalg.norm(frame, axis=-1, keepdims=True)
    unit = frame / np.maximum(n, 1e-4)
    cos = (unit * k).sum(-1)
    sat = frame.max(-1) - frame.min(-1)
    a = np.clip((cos - (1.0 - low)) / max(1e-4, low - high), 0.0, 1.0)      # low = distance from which nothing counts anymore, high = full
    return a * np.clip(sat * satgain, 0.0, 1.0)


def _line(pts):
    import cv2
    vx, vy, x0, y0 = cv2.fitLine(pts.astype(np.float32), cv2.DIST_HUBER, 0, 0.01, 0.01).ravel()
    return float(vx), float(vy), float(x0), float(y0)


def _cross(l1, l2):
    ax, ay, x1, y1 = l1
    bx, by, x2, y2 = l2
    det = ax * by - ay * bx
    if abs(det) < 1e-6:
        return None
    t = ((x2 - x1) * by - (y2 - y1) * bx) / det
    return [x1 + t * ax, y1 + t * ay]


def _order(q):
    """Corners clockwise, starting top left (as seen in the picture)."""
    c = q.mean(0)
    ang = np.arctan2(q[:, 1] - c[1], q[:, 0] - c[0])
    q = q[np.argsort(ang)]
    start = int(np.argmin(q[:, 0] + q[:, 1]))
    return np.roll(q, -start, axis=0)


def _grow(comp, weak):
    """Include pale green attached to the saturated area: this way the part of the display covered by a reflection counts too."""
    import cv2
    wb = ((weak > 0.5) | (comp > 0)).astype(np.uint8)
    n, lab = cv2.connectedComponents(wb, connectivity=4)
    keep = np.unique(lab[comp > 0])
    keep = keep[keep > 0]
    if not len(keep):
        return comp
    return np.isin(lab, keep).astype(np.uint8)


def _quad(mask, prev=None, weak=None):
    """Four corners of the largest green area. The sides are fitted to the edge as straight lines and intersected: this keeps the corners right
    even with rounded displays and when a finger covers a corner. With weak (pale green) the area grows to take in adjacent
    reflections, as long as the result stays a filled quadrilateral. Returns (corners, area, component mask, grown) or None."""
    import cv2
    binm = (mask > 0.5).astype(np.uint8)
    n, lab, stats, cent = cv2.connectedComponentsWithStats(binm, 8)
    if n < 2:
        return None
    h, w = mask.shape
    best, score = 0, 0.0
    for i in range(1, n):
        area = float(stats[i, cv2.CC_STAT_AREA])
        if area < h * w * 0.0008:
            continue
        s = area
        if prev is not None:      # prefer the same area as in the previous frame
            dist = float(np.linalg.norm(cent[i] - prev.mean(0)))
            s = area / (1.0 + (dist / (0.08 * math.hypot(w, h))) ** 2)
        if s > score:
            best, score = i, s
    if not best:
        return None
    comp = (lab == best).astype(np.uint8)
    if weak is not None:
        big = _grow(comp, weak)
        if int(big.sum()) > int(comp.sum()) * 1.03:
            got = _fitquad(big)
            # only accept it if the grown area fills its quadrilateral well: otherwise the green has bled into the background
            if got is not None and float(big.sum()) >= 0.82 * max(1.0, float(cv2.contourArea(got))) and float(big.sum()) < 0.6 * h * w:
                return got, float(big.sum()), big, True
    q = _fitquad(comp)
    if q is None:
        return None
    return q, float(stats[best, cv2.CC_STAT_AREA]), comp, False


def _fitquad(comp):
    import cv2
    h, w = comp.shape
    cs, _ = cv2.findContours(comp, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    cnt = max(cs, key=cv2.contourArea)
    hull = cv2.convexHull(cnt)
    if len(hull) < 4:
        return None
    q = cv2.boxPoints(cv2.minAreaRect(hull)).astype(np.float32)
    per = cv2.arcLength(hull, True)
    for eps in (0.02, 0.035, 0.05, 0.08):          # true quadrilateral if the hull yields one (perspective)
        ap = cv2.approxPolyDP(hull, eps * per, True)
        if len(ap) == 4:
            q = ap.reshape(4, 2).astype(np.float32)
            break
    q = _order(q)
    pts = hull.reshape(-1, 2).astype(np.float32)
    dense = cnt.reshape(-1, 2).astype(np.float32)
    # only edge points that also lie on the hull: indentations (fingers in front of the display) do not count toward the side
    solid = np.zeros((h, w), dtype=np.uint8)
    cv2.fillConvexPoly(solid, hull.reshape(-1, 2), 1)
    deep = cv2.erode(solid, np.ones((3, 3), np.uint8), iterations=2)
    xy = np.clip(np.round(dense).astype(np.int32), 0, [w - 1, h - 1])
    edge = dense[deep[xy[:, 1], xy[:, 0]] == 0]
    edge = edge[:: max(1, len(edge) // 2000)]
    if len(edge) < 16:
        edge = pts
    for _ in range(2):
        lines = []
        for i in range(4):
            a, b = q[i], q[(i + 1) % 4]
            ab = b - a
            ln = float(np.linalg.norm(ab))
            if ln < 4:
                return None
            t = ((edge - a) @ ab) / (ln * ln)
            d = np.abs((edge[:, 0] - a[0]) * ab[1] - (edge[:, 1] - a[1]) * ab[0]) / ln
            sel = edge[(t > 0.15) & (t < 0.85) & (d < max(3.0, 0.06 * ln))]
            lines.append(_line(sel) if len(sel) >= 6 else (ab[0] / ln, ab[1] / ln, float(a[0]), float(a[1])))
        new = []
        for i in range(4):
            p = _cross(lines[i - 1], lines[i])
            if p is None or not (-0.5 * w < p[0] < 1.5 * w and -0.5 * h < p[1] < 1.5 * h):
                p = q[i].tolist()
            new.append(p)
        q = np.asarray(new, dtype=np.float32)
    return q


def _match(q, prev):
    """Align the corner order with the previous frame so that the inserted picture does not rotate."""
    if prev is None:
        return q
    best = min(range(4), key=lambda s: float(np.linalg.norm(np.roll(q, -s, axis=0) - prev)))
    return np.roll(q, -best, axis=0)


def _smooth(quads, sigma):
    """Smooth corners over time (Gaussian), fill gaps of a few frames."""
    n = len(quads)
    ok = np.array([q is not None for q in quads])
    if not ok.any():
        return quads
    arr = np.zeros((n, 4, 2), dtype=np.float32)
    idx = np.flatnonzero(ok)
    for i in idx:
        arr[i] = quads[i]
    for i in range(n):                              # fill short gaps (up to 4 frames) linearly
        if ok[i]:
            continue
        before, after = idx[idx < i], idx[idx > i]
        if len(before) and len(after) and after[0] - before[-1] <= 5:
            t = (i - before[-1]) / float(after[0] - before[-1])
            arr[i] = arr[before[-1]] * (1 - t) + arr[after[0]] * t
            ok[i] = True
    if sigma > 0.05:
        r = max(1, int(math.ceil(sigma * 3)))
        out = arr.copy()
        for i in np.flatnonzero(ok):
            acc, wsum = np.zeros((4, 2), dtype=np.float32), 0.0
            for j in range(max(0, i - r), min(n, i + r + 1)):
                if not ok[j] or float(np.abs(arr[j] - arr[i]).max()) > 60:      # cut or jump: do not average across it
                    continue
                wgt = math.exp(-0.5 * ((j - i) / sigma) ** 2)
                acc += arr[j] * wgt
                wsum += wgt
            out[i] = acc / wsum
        arr = out
    return [arr[i] if ok[i] else None for i in range(n)]


def _fit(img, aspect, fit):
    """Bring the inserted picture to the area's aspect ratio: cover crops, contain adds black bars, stretch distorts."""
    h, w = img.shape[:2]
    if fit == "stretch" or aspect <= 0:
        return img
    cur = w / h
    if fit == "contain":
        if cur > aspect:
            nh = int(round(w / aspect))
            pad = (nh - h) // 2
            out = np.zeros((nh, w, 3), dtype=img.dtype)
            out[pad:pad + h] = img
        else:
            nw = int(round(h * aspect))
            pad = (nw - w) // 2
            out = np.zeros((h, nw, 3), dtype=img.dtype)
            out[:, pad:pad + w] = img
        return out
    if cur > aspect:
        nw = max(2, int(round(h * aspect)))
        x = (w - nw) // 2
        return img[:, x:x + nw]
    nh = max(2, int(round(w / aspect)))
    y = (h - nh) // 2
    return img[y:y + nh]


class SuprfoxScreenFill:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "images": ("IMAGE",),
            "insert": ("IMAGE",),
            "fit": (["cover", "contain", "stretch"], {"default": "cover"}),
            "rotate": ([0, 90, 180, 270], {"default": 0}),
            "timing": (["loop", "hold", "stretch"], {"default": "loop"}),
            "key_color": ("STRING", {"default": "auto"}),
            "tolerance": ("FLOAT", {"default": 0.5, "min": 0.0, "max": 1.0, "step": 0.01}),
            "gloss": ("FLOAT", {"default": 0.5, "min": 0.0, "max": 1.0, "step": 0.01}),
            "brightness": ("FLOAT", {"default": 1.0, "min": 0.2, "max": 2.0, "step": 0.01}),
            "smooth": ("FLOAT", {"default": 0.8, "min": 0.0, "max": 4.0, "step": 0.05}),
            "aspect": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 20.0, "step": 0.001}),
        }, "optional": {"mask": ("MASK",)}}

    RETURN_TYPES = ("IMAGE", "MASK", "STRING")
    RETURN_NAMES = ("images", "mask", "report")
    FUNCTION = "fill"
    CATEGORY = "SUPRfox"
    OUTPUT_NODE = True

    def fill(self, images, insert, fit, rotate, timing, key_color, tolerance, gloss, brightness, smooth, aspect=0.0, mask=None):
        import cv2
        src = images.cpu().numpy().astype(np.float32)[..., :3]
        ins = insert.cpu().numpy().astype(np.float32)[..., :3]
        n, h, w = src.shape[:3]
        m = len(ins)
        key = None
        kc = (key_color or "auto").strip().lstrip("#")
        if len(kc) == 6:
            try:
                key = [int(kc[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
            except ValueError:
                key = None
        # tolerance 0 = only saturated green, 1 = also pale, dark or yellowish green
        low, high = 0.20 - 0.17 * tolerance, 0.34 - 0.22 * tolerance
        clow, chigh = 0.02 + 0.06 * tolerance, 0.004 + 0.016 * tolerance
        user = None
        if mask is not None:
            user = mask.cpu().numpy().astype(np.float32)
            if user.ndim == 2:
                user = user[None]
            if user.shape[1:] != (h, w):
                user = np.stack([cv2.resize(x, (w, h), interpolation=cv2.INTER_LINEAR) for x in user])

        def matte(i):
            if user is not None:
                return user[min(i, len(user) - 1)]
            return _color(src[i], key, clow, chigh) if key else _green(src[i], low, high)

        # pale green: the part of the display covered by a reflection. Counts only if it is attached to saturated green
        wlow = max(0.015, 0.2 * low)

        def pale(i):
            if user is not None:
                return None
            if key:
                return _color(src[i], key, clow * 2.5, chigh * 2.5, 20.0)
            return _green(src[i], wlow, wlow + 0.03)

        quads, grown, prev, found = [], [], None, 0
        for i in range(n):
            a = matte(i)
            got = _quad(a, prev, pale(i))
            if got is None:
                quads.append(None)
                grown.append(False)
                continue
            q = _match(got[0], prev)
            prev = q
            quads.append(q)
            grown.append(got[3])
            found += 1
        quads = _smooth(quads, smooth)
        sizes = [(np.linalg.norm(q[1] - q[0]) + np.linalg.norm(q[2] - q[3]), np.linalg.norm(q[3] - q[0]) + np.linalg.norm(q[2] - q[1])) for q in quads if q is not None]
        if aspect <= 0:        # 0 = determine from the video. A fixed value keeps the crop the same across several segments
            aspect = float(np.median([a / max(1e-3, b) for a, b in sizes])) if sizes else 1.0
        big = float(np.median([max(a, b) / 2 for a, b in sizes])) if sizes else 256.0
        k = {0: 0, 90: 3, 180: 2, 270: 1}[int(rotate)]
        # prepare the inserted material once: rotate, crop, bring to the required size (prevents flicker when downscaling)
        prepared = {}

        def source(i):
            if m == 1:
                j = 0
            elif timing == "hold":
                j = min(i, m - 1)
            elif timing == "stretch":
                j = min(m - 1, int(round(i * (m - 1) / max(1, n - 1))))
            else:
                j = i % m
            if j not in prepared:
                im = ins[j]
                if k:
                    im = np.ascontiguousarray(np.rot90(im, k))
                im = _fit(im, aspect, fit)
                target = max(64, int(big * 1.6))
                if max(im.shape[:2]) > target:
                    s = target / max(im.shape[:2])
                    im = cv2.resize(im, (max(2, int(im.shape[1] * s)), max(2, int(im.shape[0] * s))), interpolation=cv2.INTER_AREA)
                if len(prepared) > 600:
                    prepared.clear()
                prepared[j] = np.clip(im * brightness, 0.0, 1.0)
            return prepared[j]

        out = src.copy()
        alpha_all = np.zeros((n, h, w), dtype=np.float32)
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
        for i in range(n):
            q = quads[i]
            if q is None:
                continue
            frame = src[i]
            a = matte(i)
            poly = np.zeros((h, w), dtype=np.uint8)
            cv2.fillConvexPoly(poly, np.round(q).astype(np.int32), 1)
            region = cv2.dilate(poly, kernel, iterations=2)
            a = a * region
            strong = a
            if user is None:
                wk = pale(i) * region
                a = np.maximum(a, wk * _grow((a > 0.5).astype(np.uint8), wk))
                if grown[i]:
                    # Strong reflection: in places the green is washed out completely (whitish, in blocks due to video compression).
                    # Whatever lies inside the quadrilateral, is at least as bright as the display and not reddish (skin) belongs to the reflection.
                    ref = strong > 0.9
                    if ref.any() and not key:
                        lum0 = frame.max(-1)
                        d0 = frame[..., 1] - np.maximum(frame[..., 0], frame[..., 2])
                        glare = (poly > 0) & (d0 > -0.03) & (lum0 > float(np.median(lum0[ref])) - 0.08)
                        a = np.maximum(a, glare.astype(np.float32))
                    a = cv2.morphologyEx(a, cv2.MORPH_CLOSE, close) * region
                # Holes in the green: if they lie entirely within the display, they are reflections and get filled too. If they reach the edge,
                # something is in front (fingers) and stays.
                inner = cv2.erode(poly, kernel, iterations=2)
                holes = ((a < 0.5) & (inner > 0)).astype(np.uint8)
                if holes.any():
                    cnt, lab, stats, _ = cv2.connectedComponentsWithStats(holes, 8)
                    border = cv2.dilate(1 - inner, kernel, iterations=1)
                    touch = np.unique(lab[(border > 0) & (holes > 0)])
                    limit = 0.12 * float(poly.sum())
                    for c in range(1, cnt):
                        if c in touch or stats[c, cv2.CC_STAT_AREA] > limit:
                            continue
                        a = np.where(lab == c, 1.0, a)
            a = cv2.GaussianBlur(a, (0, 0), 0.7)
            pic = source(i)
            ph, pw = pic.shape[:2]
            M = cv2.getPerspectiveTransform(np.float32([[0, 0], [pw, 0], [pw, ph], [0, ph]]), q.astype(np.float32))
            warped = cv2.warpPerspective(pic, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            if gloss > 0:
                # Gloss: where the display is brighter than its average, there is a reflection on it. It is laid over the new picture.
                lum = frame.max(-1)
                inside = (a > 0.9)
                if inside.any():
                    base = float(np.median(lum[inside]))
                    shine = np.clip((lum - base - 0.04) * 2.0, 0.0, 1.0)
                    if user is None and not key:
                        # a reflection on green mainly raises red and blue (the green turns whitish): measured on the clean part of the display
                        rb = np.minimum(frame[..., 0], frame[..., 2])
                        ref = strong > 0.9
                        clean = float(np.percentile(rb[ref if ref.any() else inside], 25))
                        shine = np.maximum(shine, np.clip((rb - clean - 0.05) / max(0.05, 1.0 - clean), 0.0, 1.0))
                    shine = shine * gloss
                    shine = cv2.GaussianBlur(shine, (0, 0), 1.2)
                    warped = 1.0 - (1.0 - warped) * (1.0 - shine[..., None])
            # remove green spill on the foreground edges
            fg = frame.copy()
            spill = (a > 0.02) | (cv2.dilate((a > 0.5).astype(np.uint8), kernel, iterations=2) > 0)
            lim = np.maximum(fg[..., 0], fg[..., 2])
            fg[..., 1] = np.where(spill, np.minimum(fg[..., 1], lim), fg[..., 1])
            a3 = a[..., None]
            out[i] = fg * (1.0 - a3) + warped * a3
            # leave the original unchanged outside the edge zone
            far = ~(spill | (a > 0))
            out[i][far] = frame[far]
            alpha_all[i] = a
        report = {"frames": n, "found": found, "filled": int(sum(q is not None for q in quads)), "grown": int(sum(grown)), "aspect": round(aspect, 3),
                  "share": round(float(alpha_all.mean()), 4)}
        text = json.dumps(report)
        return {"ui": {"text": [text]}, "result": (torch.from_numpy(out), torch.from_numpy(alpha_all), text)}


NODE_CLASS_MAPPINGS = {"SuprfoxScreenFill": SuprfoxScreenFill}
NODE_DISPLAY_NAME_MAPPINGS = {"SuprfoxScreenFill": "Fill green screen (SUPRfox)"}
