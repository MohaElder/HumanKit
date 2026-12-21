"""Fit the HumanKit MHR body against full-length, dressed reference silhouettes."""

import argparse
import copy
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from scipy.optimize import least_squares

if __package__:
    from .body_refs import observe
    from .form import sample
    from .proportions import HEAD, LIMITS
else:
    from body_refs import observe
    from form import sample
    from proportions import HEAD, LIMITS

SLIDERS = ("shoulders", "waist", "hips")
PC_COUNT = 12


def dressed(job, variations=(), adjustments=()):
    """Use the production garment solver, not the hidden skin under a shirt."""
    profile, skin, _, _ = sample(job, variations, adjustments)
    with TemporaryDirectory(dir=Path.cwd()) as d:
        d = Path(d)
        (d / "Mira.json").write_text(json.dumps(profile))
        np.savez(d / "body.npz", **skin)
        subprocess.run(
            [sys.executable, "-B", str(Path(job["palmlab"]) / "dress.py")],
            cwd=d,
            check=True,
        )
        meshes = {}
        for piece in ("Knit", "Chino"):
            with np.load(d / (piece + ".npz")) as source:
                meshes[piece] = (source["V"], source["F"])
                if piece == "Knit":
                    # Separate short sleeves from the trunk even when they
                    # intersect a high sample plane on only one of the views.
                    v, f = meshes[piece]
                    center = np.abs(skin["raw"][source["ids"], 0]) < 22
                    meshes["trunk"] = (v, f[center[f].all(1)])
        # Restrict the skin slice to the exposed arms. The shirt and trousers
        # supply the trunk edges even where hands overlap them in projection.
        raw = skin["raw"]
        keep = (np.abs(raw[:, 0]) > 26) & (raw[:, 1] > 88)
        faces = skin["faces"]
        meshes["arm"] = (skin["v"], faces[keep[faces].all(1)])
    return meshes


def measure(meshes, spec, obs, index=None):
    # Intersect mesh edges with horizontal planes. This stays subpixel even
    # at the widest point of a calf. Garment thickness is applied by Blender.
    h = spec["height_cm"] * 0.01
    sections = {}
    planes = {}
    for name, (v, f) in meshes.items():
        if index is None:
            points = v[0] + np.einsum(
                "i,ijk->jk", [spec[k] for k in SLIDERS], v[1:4] - v[0]
            )
        else:
            points = v[index]
        points = points / h
        a, b, c = f.T
        pairs = np.stack([np.r_[a, b, c], np.r_[b, c, a]], axis=1)
        p, q = points[pairs].transpose(1, 0, 2)
        planes[name] = (
            p,
            q,
            np.minimum(p[:, 2], q[:, 2]),
            np.maximum(p[:, 2], q[:, 2]),
        )

    def cut(name, z):
        if (name, z) not in sections:
            p, q, lo, hi = planes[name]
            ids = (lo <= z) & (hi > z)
            a, b = p[ids], q[ids]
            delta = b - a
            sections[name, z] = (
                a[:, :2] + delta[:, :2] * ((z - a[:, 2]) / delta[:, 2])[:, None]
            )
        return sections[name, z]

    def span(band, z, side):
        if band == "leg_level":
            p, q, _, _ = planes["Chino"]
            ids = (p[:, 0] <= 0) & (q[:, 0] > 0)
            a, b = p[ids], q[ids]
            return (
                np.min(a[:, 2] - (b[:, 2] - a[:, 2]) * a[:, 0] / (b[:, 0] - a[:, 0]))
                - 0.0014 / h
            )
        if band == "shoulder_level":
            p, q, _, _ = planes["Knit"]

            def top(x):
                ids = (p[:, 0] <= x) & (q[:, 0] > x)
                a, b = p[ids], q[ids]
                return np.max(
                    a[:, 2] + (b[:, 2] - a[:, 2]) * (x - a[:, 0]) / (b[:, 0] - a[:, 0])
                )

            return (top(z) + top(-z)) * 0.5 + 0.0014 / h
        if band == "midline":

            def at(height):
                y = np.concatenate(
                    [cut(piece, height)[:, 1] for piece in ("Knit", "Chino", "arm")]
                )
                return (y.max() + y.min()) * 0.5

            return at(z) - np.median([at(t) for t in np.linspace(0.50, 0.54, 11)])
        if band in ("forearm", "arm_offset", "leg_offset"):
            x = cut("Chino" if band == "leg_offset" else "arm", z)[:, 0]
            if not (np.any(x < 0) and np.any(x > 0)):
                raise ValueError("No separate limbs at the requested section")
            if band != "forearm":
                return 0.25 * (x.max() + x[x > 0].min() - x.min() - x[x < 0].max())
            return 0.5 * (np.ptp(x[x < 0]) + np.ptp(x[x > 0]))
        if band in ("calf", "thigh", "hips"):
            points = cut("Chino", z)
            if band == "hips":
                points = np.concatenate([points, cut("Knit", z)])
        else:
            points = cut("trunk" if band == "torso" and not side else "Knit", z)
            if band == "waist":
                points = np.concatenate([points, cut("Chino", z)])
        if side:
            if band in ("torso", "waist", "hips", "chest"):
                points = np.concatenate([points, cut("arm", z)])
            return np.ptp(points[:, 1]) + 0.0028 / h
        x = points[:, 0]
        if band in ("thigh", "calf"):
            return 0.5 * (np.ptp(x[x < 0]) + np.ptp(x[x > 0])) + 0.0028 / h
        return np.ptp(x) + 0.0028 / h

    return {
        (view, k): np.array([span(k, z, view == "profile") for z, _ in rows]) * h * 1000
        for view, record in obs["views"].items()
        for k, rows in (record["bands"] | record["landmarks"]).items()
    }


def solve(job, obs):
    base = copy.deepcopy(job["body"])
    db = Path(job["palmlab"]) / "db" / base["base"] / "Mira.json"
    preset = json.loads(db.read_text())
    identity = np.array(base.get("identity", preset["identity"]), float)
    defaults = {
        key: preset["skeleton"].get(control, 0)
        for key, control in [
            ("shoulder_scale", "scale_shoulder_width"),
            ("neck_scale", "scale_neck_length"),
        ]
    }
    params = np.array([base.get(name, defaults.get(name, 0)) for name in LIMITS])
    bounds = np.array(list(LIMITS.values()))
    # Build finite differences on the actual fitted surfaces. A standardized
    # direction per identity component is enough to estimate the local response.
    k = PC_COUNT
    step = np.where(identity[:k] > 0.8, -0.8, 0.8)
    rows = identity + np.eye(k, 45) * step[:, None]
    ds = np.where(params >= 0, -0.6, 0.6) * bounds
    adjustments = [
        dict(base, **{name: x + dx}) for name, x, dx in zip(LIMITS, params, ds)
    ]
    probes = dressed(job, rows.tolist(), adjustments)
    samples = [measure(probes, base, obs, i) for i in range(4 + k + len(ds))]
    before = measure(probes, base, obs)
    target = {
        (v, b): np.array([w for _, w in rows]) * 10 * base["height_cm"]
        for v, r in obs["views"].items()
        for b, rows in (r["bands"] | r["landmarks"]).items()
    }
    train = [key for key in target if key[0] != "back"]
    deviations = np.r_[np.ones(3), step, ds]
    prior = np.array([base[key] for key in SLIDERS])
    lower = np.r_[-1 - prior, np.maximum(-3 - identity[:k], -1.75), -bounds - params]
    upper = np.r_[1 - prior, np.minimum(3 - identity[:k], 1.75), bounds - params]
    reg = np.r_[
        [0.74, 0.76, 0.69],
        np.linspace(0.87, 0.32, k),
        0.105,
        0.105,
        0.09,
        0.059,
        0.039,
        0.009,
        0.013,
        0.021,
    ]
    if "profile" not in obs["views"]:
        reg[3:] *= 0.48

    def error(model):
        return np.concatenate([model[key] - target[key] for key in train])

    def score(model):
        return np.mean([np.mean(np.abs(model[key] - target[key])) for key in train])

    def specimen(delta):
        spec = copy.deepcopy(base)
        spec.update(
            {label: round(float(x), 6) for label, x in zip(SLIDERS, prior + delta[:3])}
        )
        coeff = identity.copy()
        coeff[:k] += delta[3 : 3 + k]
        spec["identity"] = coeff.round(6).tolist()
        spec.update(
            {
                name: round(float(x), 6)
                for name, x in zip(LIMITS, params + delta[3 + k :])
            }
        )
        return spec

    # Correlated rows within each section count as one observation. Leave the
    # rear view out of every step, including the nonlinear accept/reject pass.
    jac = np.column_stack(
        [(error(s) - error(samples[0])) / dx for s, dx in zip(samples[1:], deviations)]
    )
    # The trouser fork depends on the cut of the garment. Do not let this
    # single length cue steer the character's entire identity.
    leg_rows = np.concatenate(
        [np.full(len(target[key]), key[1] == "leg_level") for key in train]
    )
    pelvis = 3 + k + list(LIMITS).index("pelvis_offset")

    def constrain_length():
        jac[leg_rows] = 0
        jac[leg_rows, pelvis] = 10 * base["height_cm"]

    constrain_length()
    sigma = {
        "shoulders": 7,
        "forearm": 5,
        "chest": 8,
        "torso": 7,
        "waist": 7,
        "hips": 8,
        "thigh": 5,
        "calf": 5,
    }
    sigma.update(shoulder_level=8, arm_offset=6, leg_offset=6, midline=6, leg_level=6)
    weights = np.concatenate(
        [
            np.full(len(target[key]), 1 / (sigma[key[1]] * np.sqrt(len(target[key]))))
            for key in train
        ]
    )
    history = [float(score(before))]
    best, best_pred = np.zeros(len(deviations)), before
    for _ in range(3):
        residual = error(best_pred)

        def cost(delta):
            return np.r_[(residual + jac @ (delta - best)) * weights, delta / reg]

        delta = least_squares(
            cost, best, bounds=(lower, upper), loss="soft_l1", f_scale=1.8
        ).x
        if np.linalg.norm(delta - best) < 0.01:
            break
        candidate = specimen(delta)
        actual = measure(dressed(dict(job, body=candidate)), candidate, obs)
        # Re-evaluate the production geometry before accepting a parameter set.
        step_taken = delta - best
        jac += np.outer(error(actual) - residual - jac @ step_taken, step_taken) / (
            step_taken @ step_taken
        )
        constrain_length()
        history.append(float(score(actual)))
        if score(actual) < score(best_pred):
            best, best_pred = delta, actual
        else:
            break
    fit = specimen(best)
    result = report(obs, target, before, best_pred, history)
    for view in ("front", "profile"):
        for key, value in obs["views"].get(view, {}).get("head", {}).items():
            lo, hi = HEAD[key]
            if lo <= value <= hi:
                fit[key] = round(value, 6)
            else:
                result["warnings"].append("Unclear head outline. Skipped " + key)
    saturated = [
        key
        for key, limit in (LIMITS | dict.fromkeys(SLIDERS, 1)).items()
        if abs(fit[key]) >= limit - 0.00001
    ]
    if saturated:
        result["warnings"].append("At control limit: " + ", ".join(saturated))
    return fit, result


def report(obs, target, before, after, history):
    def stats(keys):
        def metric(state):
            return round(
                float(np.mean([np.abs(state[k] - target[k]).mean() for k in keys])), 2
            )

        return {"before_mm": metric(before), "after_mm": metric(after)}

    widths = [k for k in target if k[1] in obs["views"][k[0]]["bands"]]
    out = {
        "references": obs,
        "train": stats([k for k in widths if k[0] != "back"]),
        "trial_mae_including_landmarks_mm": [round(x, 2) for x in history],
        "views": {},
    }
    for v in obs["views"]:
        keys = [k for k in target if k[0] == v]
        spans = {}
        for key in keys:
            spans[key[1]] = {
                name: round(float(values[key].mean()), 2)
                for name, values in (
                    ("reference_mm", target),
                    ("before_mm", before),
                    ("after_mm", after),
                )
            }
        landmarks = {key[1]: spans.pop(key[1]) for key in keys if key not in widths}
        out["views"][v] = dict(
            **stats([key for key in keys if key in widths]),
            held_out=v == "back",
            spans=spans,
            landmarks=landmarks
        )
    out["warnings"] = []
    if "profile" not in obs["views"]:
        out["warnings"].append(
            "No profile. Depth is based on the regularized model prior."
        )
    if obs["source"] == "generated":
        out["warnings"].append(
            "Synthetic reference. Agreement describes the design, not measured anatomy."
        )
    if out["train"]["after_mm"] > 15:
        out["warnings"].append(
            "Large residual. Check camera, segmentation, pose and garment fit."
        )
    if "back" in out["views"]:
        back = out["views"]["back"]
        if back["after_mm"] > max(15, back["before_mm"] + 3):
            out["warnings"].append(
                "Check the back view for mismatched pose or proportions."
            )
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("refs", type=Path)
    parser.add_argument("--height", required=True, type=float)
    parser.add_argument("--inspect", action="store_true")
    args = parser.parse_args()
    obs = observe(args.refs, args.height)
    if args.inspect:
        print(json.dumps(obs))
        return
    job = json.loads(Path("fit-input.json").read_text())
    if args.height != job["body"]["height_cm"]:
        raise ValueError("Height mismatch")
    fitted, data = solve(job, obs)
    data["original_body"] = job["body"]
    data["body"] = fitted
    spec = {k: v for k, v in job.items() if k not in ("palmlab", "mhr")}
    spec["body"] = fitted
    for name, obj in (("fitted.json", spec), ("body-fit.json", data)):
        Path(name).write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n")
    print(data["train"], data["warnings"])


if __name__ == "__main__":
    main()
