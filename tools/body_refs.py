"""Measure dressed silhouettes, independently normalizing each full-length view.

The locked stature sets image scale. Measurements are apparent section spans, not
circumferences. The back view never supplies observations to the optimizer.
"""

import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps
from scipy import ndimage

NAMES = ("front", "profile", "back")
EXT = (".png", ".jpg", ".jpeg", ".webp")
BANDS = {
    "shoulders": (0.742, 0.799, 7),
    "torso": (0.633, 0.686, 7),
    "waist": (0.578, 0.624, 7),
    "hips": (0.487, 0.552, 9),
    "forearm": (0.582, 0.650, 7),
    "thigh": (0.341, 0.421, 9),
    "calf": (0.166, 0.272, 11),
}
PROFILE = {**BANDS, "chest": (0.704, 0.775, 9)}
PROFILE.pop("shoulders")
PROFILE.pop("forearm")


def inputs(root):
    root = Path(root)
    if not root.is_dir():
        raise ValueError("Expected a body reference directory")
    meta = root / "body.json"
    info = json.loads(meta.read_text()) if meta.is_file() else {}
    if not isinstance(info, dict) or set(info) - {"source", "hair_cm"}:
        raise ValueError("body.json supports source and hair_cm")
    source = info.get("source", "unspecified")
    if source not in ("generated", "photo", "render", "unspecified"):
        raise ValueError("Expected generated, photo, render or unspecified")
    hair = info.get("hair_cm", 1.5)
    if type(hair) not in (float, int) or not 0 <= hair <= 12:
        raise ValueError("Expected 0–12 cm of hair above the crown")
    files = {}
    for path in sorted(root.iterdir()):
        name = path.stem.lower()
        if name == "side":
            name = "profile"
        if (
            name in (*NAMES, "turnaround")
            and path.suffix.lower() in EXT
            and path.is_file()
        ):
            if name in files:
                raise ValueError("Duplicate view: " + name)
            files[name] = path
    if "turnaround" in files:
        if len(files) != 1:
            raise ValueError(
                "Supply a single three-column turnaround or individual views"
            )
        return {v: (files["turnaround"], i) for i, v in enumerate(NAMES)}, source, hair
    if "front" not in files:
        raise ValueError("Missing full-length front image or turnaround.png")
    return {v: (files[v], None) for v in NAMES if v in files}, source, hair


def mask_for(path, column, side=False):
    with Image.open(path) as f:
        if f.width * f.height > 32_000_000:
            raise ValueError("Body reference exceeds 32 megapixels")
        im = ImageOps.exif_transpose(f).convert("RGBA")
        panel = np.asarray(im)
    if column is not None:
        panel = np.array_split(panel, 3, axis=1)[column]
    h, w = panel.shape[:2]
    if h < 320 or w < 96:
        raise ValueError("Use a full-length photo at least 320 pixels tall")
    # Alpha mattes are unambiguous. On a plain background use a robust estimate
    # of the backdrop at each scan line, allowing a studio floor gradient.
    if (panel[:, :, 3] < 32).mean() > 0.08:
        foreground = panel[:, :, 3] > 127
    else:
        a = panel[:, :, :3].astype(np.float32)
        k = max(2, w // 32)
        edge = np.concatenate([a[:, :k], a[:, -k:]], axis=1)
        bg = np.median(edge, axis=1, keepdims=True)
        spread = np.linalg.norm(edge - bg, axis=2)
        if np.percentile(spread, 85) > 32:
            raise ValueError(
                "Busy background. Use an alpha matte or a plain contrasting backdrop"
            )
        dist = np.linalg.norm(a - bg, axis=2)
        # Estimate contrast locally so a floor shadow cannot erase a light
        # shirt against a similarly bright wall in the upper half.
        threshold = np.clip(11 + np.percentile(spread, 90, axis=1) * 1.6, 13, 46)[
            :, None
        ]
        foreground = dist > threshold
        # Exclude darkened floor of the same hue, including blue-screen shadows.
        dot = (a * bg).sum(2, keepdims=True) / np.maximum(
            (bg * bg).sum(2, keepdims=True), 1
        )
        chroma = np.linalg.norm(a - dot * bg, axis=2)
        foreground &= ~(
            (dot[:, :, 0] > 0.61)
            & (dot[:, :, 0] < 1)
            & (chroma < 16)
            & (bg.std(2) > 20)
        )
        ground = np.arange(h)[:, None] > 0.84 * h
        foreground &= ~(
            ground & (dot[:, :, 0] > 0.53) & (dot[:, :, 0] < 1.18) & (chroma < 9)
        )
    foreground = ndimage.binary_closing(
        foreground, iterations=max(1, h // 800), border_value=0
    )
    labels, n = ndimage.label(foreground, structure=np.ones((3, 3)))
    sizes = np.bincount(labels.ravel())[1:]
    if not n or sizes.max() < 0.027 * h * w or np.sum(sizes > sizes.max() * 0.26) > 1:
        raise ValueError("Expected a single continuous standing silhouette per view")
    obj = labels == 1 + np.argmax(sizes)
    rows, cols = np.where(obj)
    top, bottom = int(rows.min()), int(rows.max())
    left, right = int(cols.min()), int(cols.max())
    height = bottom + 1 - top
    ratio = (right + 1 - left) / height
    if (
        min(top, h - 1 - bottom, left, w - 1 - right) < max(3, h * 0.005)
        or height < h * 0.54
        or not 0.10 < ratio < 0.55
    ):
        raise ValueError(
            "Show one upright figure, full crown to soles, with clear margins"
        )
    if side and ratio > 0.255:
        raise ValueError(
            "Profile appears turned or mislabeled. Supply a strict side view"
        )
    if not side and ratio < 0.20:
        raise ValueError("Front/back appears to be a profile")
    return obj, top, bottom


def runs(row):
    bounds = np.flatnonzero(np.diff(np.r_[False, row, False].astype(np.int8)))
    return bounds.reshape(-1, 2)


def width(row, center, h, band, side):
    parts = runs(row)
    parts = parts[np.diff(parts, axis=1).ravel() >= h * 0.008]
    if not len(parts):
        return np.nan
    lengths = parts[:, 1] - parts[:, 0]
    if side:
        if len(parts) > 1 and np.max(np.diff(parts.ravel())[1::2]) > 0.025 * h:
            return np.nan
        span = parts[-1, 1] - parts[0, 0]
        if not 0.036 * h < span < 0.245 * h:
            return np.nan
        if band == "midline":
            return (parts[-1, 1] + parts[0, 0]) / 2
        return span
    if band == "shoulders":
        span = parts[-1, 1] - parts[0, 0]
        return span if 0.16 * h < span < 0.408 * h else np.nan
    if band in ("thigh", "calf", "leg_offset"):
        ok = (lengths > 0.026 * h) & (lengths < 0.138 * h)
        if np.sum(ok) != 2:
            return np.nan
        legs = lengths[ok]
        if np.ptp(legs) > 0.37 * legs.mean():
            return np.nan
        if band == "leg_offset":
            return np.diff(parts[ok].mean(1))[0] / 2
        return legs.mean()
    mid = np.where((parts[:, 0] <= center) & (parts[:, 1] >= center))[0]
    if not len(mid):
        return np.nan
    i = mid[0]
    if band in ("forearm", "arm_offset"):
        arms = lengths[np.arange(len(parts)) != i]
        if len(arms) == 2 and np.all((arms > 0.02 * h) & (arms < 0.087 * h)):
            if band == "arm_offset":
                return (parts[-1].mean() - parts[0].mean()) / 2
            return arms.mean()
        return np.nan
    # Reject a merged arm, even if the resulting width looks plausible.
    if (
        not 0.103 * h < lengths[i] < 0.304 * h
        or abs(parts[i].mean() - center) > 0.024 * h
    ):
        return np.nan
    if len(parts) < 3 and band != "hips":
        return np.nan
    if len(parts) < 3 and lengths[i] > 0.236 * h:
        return np.nan
    return lengths[i]


def landmarks(mask, center, h, bottom, side):
    """Observe stance separately from section widths. Skip hidden landmarks."""
    data = {}
    if side:
        # Infer which way is forward from the toes relative to the ankles.
        def center_at(z):
            return width(mask[int(bottom - z * h)], center, h, "midline", True)

        def median(lo, hi):
            values = [center_at(z) for z in np.linspace(lo, hi, 11)]
            values = [v for v in values if np.isfinite(v)]
            return np.median(values) if len(values) >= 5 else np.nan

        direction = median(0.012, 0.03) - median(0.095, 0.135)
        base = median(0.5, 0.54)
        if abs(direction) > 0.012 * h and np.isfinite(base):
            rows = []
            for z in np.linspace(0.62, 0.71, 10):
                val = center_at(z)
                if np.isfinite(val):
                    rows.append(
                        [
                            round(float(z), 5),
                            float(-np.sign(direction) * (val - base) / h),
                        ]
                    )
            if len(rows) >= 5:
                data["midline"] = rows
    else:
        for key, lo, hi in [("arm_offset", 0.552, 0.611), ("leg_offset", 0.17, 0.26)]:
            rows = []
            for z in np.linspace(lo, hi, 8):
                val = width(mask[int(bottom - z * h)], center, h, key, False)
                if np.isfinite(val):
                    rows.append([round(float(z), 6), float(val / h)])
            if len(rows) >= 4:
                data[key] = rows
        levels = []
        for x in [0.067, 0.074, 0.081, 0.088]:
            ys = [np.flatnonzero(mask[:, int(center + s * x * h)]) for s in (-1, 1)]
            if all(len(y) for y in ys):
                level = (bottom - np.mean([y[0] for y in ys])) / h
                if 0.75 < level < 0.9:
                    levels.append([x, float(level)])
        if len(levels) >= 3:
            data["shoulder_level"] = levels
        # Use an uninterrupted gap below the trouser fork as a soft length
        # cue. Silhouettes with crossed or touching legs supply no constraint.
        fork = []
        for dx in (-0.003, 0, 0.003):
            column = mask[:, int(center + dx * h)]
            for start, end in runs(~column):
                if 0.36 < (bottom - start) / h < 0.50 and end > bottom - 0.26 * h:
                    fork.append((bottom - start) / h)
        if len(fork) >= 2 and np.ptp(fork) < 0.025:
            data["leg_level"] = [[0.0, float(np.median(fork))]]
    return data


def head_landmarks(mask, top, bottom, side):
    """Measure visible head proportions independently of the fitted template."""
    h = bottom + 1 - top
    rows = mask[top : top + int(0.25 * h)]
    left = rows.argmax(1)
    right = rows.shape[1] - 1 - rows[:, ::-1].argmax(1)
    if not side:
        widths = (right - left + 1) / h
        return {
            "head_width": float(
                np.percentile(widths[int(0.045 * h) : int(0.104 * h)], 92)
            )
        }
    # Locate the rapid recession below the chin, on either profile. A hidden
    # chin or ambiguous profile must not override the native head mount.
    choice = []
    for edge in (left, -right):
        e = ndimage.gaussian_filter1d(edge.astype(float), max(0.8, h * 0.002))
        k = max(2, int(0.005 * h))
        lo, hi = int(0.108 * h), int(0.174 * h)
        step = e[lo + k : hi + k] - e[lo - k : hi - k]
        index = int(np.argmax(step))
        choice.append((step[index], lo + index, e))
    strength, chin, edge = max(choice, key=lambda item: item[0])
    if strength < 0.009 * h:
        return {}
    nose = edge[int(0.068 * h) : int(0.108 * h)].min()
    shoulder = (left + right) / 2
    origin = np.median(shoulder[int(0.211 * h) : int(0.239 * h)])
    upper = np.median(shoulder[chin + int(0.005 * h) : chin + int(0.010 * h)])
    lower = np.median(shoulder[chin + int(0.022 * h) : chin + int(0.027 * h)])
    return {
        "head_length": float(chin / h),
        "nose_forward": float(abs(origin - abs(nose)) / h),
        "neck_sweep": float(np.sign(nose) * (lower - upper) / h),
    }


def observe(folder, height_cm):
    files, source, hair = inputs(folder)
    observations = {}
    upper_outlines = {}
    for view, (path, col) in files.items():
        side = view == "profile"
        try:
            mask, top, bottom = mask_for(path, col, side)
        except ValueError as e:
            raise ValueError(view + ": " + str(e)) from e
        h = (bottom - top + 1) * height_cm / (height_cm + hair)
        if view != "back":
            area = mask[top : top + int(0.22 * (bottom + 1 - top))]
            widths = mask.shape[1] - area.argmax(1) - area[:, ::-1].argmax(1)
            upper_outlines[view] = widths / h
        center = float(
            np.median(np.where(mask[int(top + 0.1 * h) : int(top + 0.8 * h)])[1])
        )
        bands = {}
        for band, (a, b, n) in (PROFILE if side else BANDS).items():
            data = []
            for z in np.linspace(a, b, n):
                row = int(round(bottom + 0.5 - z * h))
                values = [
                    width(mask[t], center, h, band, side)
                    for t in range(row - 2, row + 3)
                ]
                values = [v for v in values if np.isfinite(v)]
                if len(values) >= 3:
                    data.append([round(float(z), 6), float(np.median(values) / h)])
            if len(data) >= max(3, n // 2):
                bands[band] = data
        if (
            len(bands) < 3
            or "calf" not in bands
            or (not side and "shoulders" not in bands)
        ):
            raise ValueError(
                view
                + ": unclear body silhouette. Separate arms from waist and feet from each other"
            )
        observations[view] = dict(
            file=path.name,
            sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            column=col,
            top=top,
            bottom=bottom,
            stature_px=round(h, 3),
            bands=bands,
            landmarks=landmarks(mask, center, h, bottom, side),
            head=head_landmarks(mask, top, bottom, side) if view != "back" else {},
        )
    # Use the chin observed in profile to place the same frontal section.
    # Without a profile, avoid treating a jaw or a collar as a neck.
    chin = observations.get("profile", {}).get("head", {}).get("head_length")
    if chin and 0.108 <= chin <= 0.174:
        for view, key in (("front", "neck_width"), ("profile", "neck_depth")):
            rec = observations[view]
            visible = rec["bottom"] + 1 - rec["top"]
            samples = upper_outlines[view][
                int((chin + 0.003) * visible) : int((chin + 0.014) * visible)
            ]
            if len(samples) >= 3:
                rec["head"][key] = float(np.percentile(samples, 35))
    return dict(source=source, hair_cm=hair, height_cm=height_cm, views=observations)
