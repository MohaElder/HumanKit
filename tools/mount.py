"""Adapt the rigid head mount to visible, stature-normalized proportions."""

import json
from pathlib import Path

import numpy as np


def fit_neck(joint, spec, chin):
    """Fit the throat between the jaw and trapezius. Lock the welded edge."""
    h = spec["height_cm"] * 0.01

    def ease(t):
        u = np.clip(t, 0.0, 1.0)
        return u * u * (3 - 2 * u)

    # Fit independent elliptical axes below the chin. The extra room under
    # the collar is retained, so the correction never scales the entire neck.
    v = joint["V"][0]
    ring = v[(abs(v[:, 2] - chin + 0.012 * h) < 0.003 * h) & (abs(v[:, 0]) < 0.062 * h)]
    if len(ring) < 8:
        return {}
    axes = ring[:, :2].max(0) - ring[:, :2].min(0)
    target = np.array(
        [
            spec.get(name, dim / h) * h
            for name, dim in zip(("neck_width", "neck_depth"), axes)
        ]
    )
    ratio = np.clip(target / np.maximum(0.001, axes), [0.72, 0.79], [1.12, 1.12])
    ratio[0] = 1 + 0.89 * (ratio[0] - 1)
    free = 1 - ease((joint["fac"] - 0.55) / 0.45)
    center_y = (ring[:, 1].min() + ring[:, 1].max()) / 2

    def center(offset):
        band = v[
            (abs(v[:, 2] - chin + offset * h) < 0.003 * h) & (abs(v[:, 0]) < 0.055 * h),
            1,
        ]
        return 0.5 * (band.min() + band.max()) if len(band) else center_y

    slope = center(0.0245) - center(0.0075)
    correction = np.clip(
        spec.get("neck_sweep", slope / h) * h - slope, -0.008 * h, 0.008 * h
    )
    for surface in joint["V"]:
        u = (chin - surface[:, 2]) / h
        around = 1 - ease((abs(surface[:, 0]) / h - 0.052) / 0.048)
        weight = ease((u + 0.018) / 0.021) * ease((0.061 - u) / 0.035) * around * free
        surface[:, 0] *= 1 + weight * (ratio[0] - 1)
        surface[:, 1] += (surface[:, 1] - center_y) * weight * (ratio[1] - 1)
        surface[:, 1] += correction * (ease((u + 0.002) / 0.032) - 0.33) * weight
    return dict(
        reference_mm=(target * 1000).tolist(),
        initial_mm=(axes * 1000).tolist(),
        scale_xy=ratio.tolist(),
        sweep_delta_mm=float(1000 * correction),
    )


def adapt(joint, face, spec):
    h = spec["height_cm"] / 100
    rot = joint["rot"][0]
    scale = float(joint["scale"])
    local = (face["V"] @ rot.T) * scale
    crown = local[:, 2].max()
    # Ignore the old bust and the underside of the jaw. The nose and chin
    # both project forward of the neck in a neutral, level profile.
    head = local[local[:, 2] > crown - 0.20]
    width = np.ptp(head[(head[:, 2] > crown - 0.163) & (head[:, 2] < crown - 0.065), 0])
    nose = head[:, 1].min()
    jaw = local[(local[:, 1] < nose + 0.032) & (local[:, 2] > crown - 0.282)]
    length = crown - jaw[:, 2].min()
    targets = [1.0]
    weights = [0.22]
    if "head_width" in spec:
        targets.append(spec["head_width"] * h / width)
        weights.append(1.0)
    if "head_length" in spec:
        # A short groom adds a few millimetres to the visible outline.
        # Hair varies, so length alone never dictates the scale.
        targets.append((spec["head_length"] * h - 0.006) / length)
        weights.append(0.88)
    factor = float(np.clip(np.average(targets, weights=weights), 0.94, 1.06))
    anchor = joint["root"][0].copy()
    anchor[2] += crown
    delta = np.array([0.0, 0.0, h - anchor[2]])
    if "nose_forward" in spec:
        knit = np.load("Knit.npz")["V"]
        v = knit[0] + np.einsum(
            "i,ijk->jk",
            [spec[k] for k in ("shoulders", "waist", "hips")],
            knit[1:] - knit[0],
        )
        y = v[(v[:, 2] > 0.766 * h) & (v[:, 2] < 0.798 * h), 1]
        if len(y):
            origin = 0.5 * (y.min() + y.max())
            delta[1] = np.clip(
                origin - h * spec["nose_forward"] - (anchor[1] + nose * factor),
                -0.032,
                0.032,
            )
    # Apply a single similarity transform to the whole rig. Blend only along
    # the adapter, ending at exactly one on the shared welded edge.
    blend = joint["fac"]
    blend = (blend * blend * (3 - 2 * blend))[:, None]
    for surface in joint["V"]:
        surface += ((surface - anchor) * (factor - 1.0) + delta) * blend
    joint["root"] += (joint["root"] - anchor) * (factor - 1.0) + delta
    joint["scale"] = float(scale * factor)
    metrics = dict(
        scale_ratio=factor,
        offset_mm=(delta * 1000).tolist(),
        neutral_width_mm=float(width * factor * 1000),
        neutral_height_mm=float(length * factor * 1000),
    )
    if "neck_width" in spec or "neck_depth" in spec:
        metrics["neck"] = fit_neck(joint, spec, h - length * factor)
    Path("mount.json").write_text(json.dumps(metrics, indent=2))
    print("Head mount", metrics, flush=True)


def crew_neck(knit, joint):
    """Lift the low scoop along the fitted upper chest to form a crew neck."""
    from mathutils.bvhtree import BVHTree

    raw = knit["rest"]
    distance = knit["d"][:, 0]
    near = (raw[:, 1] > 1.29) & (abs(raw[:, 0]) < 0.205) & (distance < 0.105)
    frac = np.clip(1 - distance / 0.105, 0.0, 1.0)
    weight = frac * frac * (3 - 2 * frac)
    # Fair the projected rim along the original edge and protect the foldover
    # from changes in surface normal at the base of the throat.
    f = knit["F"]
    edges = np.stack([f, np.roll(f, 1, axis=1)], axis=-1).reshape(-1, 2)
    edges, count = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    rim = edges[(count == 1) & near[edges].all(1)]
    adjacent = np.concatenate([rim, rim[:, ::-1]])
    ids, counts = np.unique(adjacent[:, 0], return_counts=True)
    neighbors = adjacent[adjacent[:, 0].argsort(), 1]
    for body, shirt in zip(joint["V"], knit["V"]):
        tree = BVHTree.FromPolygons(
            body.tolist(), joint["F"].tolist(), all_triangles=True
        )
        for i in np.flatnonzero(near):
            p = shirt[i]
            t = weight[i]
            # Move the neckline tangentially, then project onto the curved
            # upper chest. Maintain a fabric allowance outside the skin.
            target = p + np.array([-0.34 * p[0], -0.19 * p[1], 0.036]) * t
            hit, normal, _, _ = tree.find_nearest(target)
            if hit is None:
                continue
            q = np.array(hit) + 0.007 * np.array(normal)
            shirt[i] += min(1.0, 3 * t) * (q - p)
        if len(ids) and np.all(counts == 2):
            for _ in range(5):
                shirt[ids] = 0.4 * shirt[ids] + 0.6 * shirt[
                    neighbors.reshape(-1, 2)
                ].mean(1)
