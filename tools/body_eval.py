"""Remeasure head/shoulder proportions in the actual Cycles images."""

import json
from pathlib import Path
from statistics import mean

if __package__:
    from .body_refs import observe
else:
    from body_refs import observe


def proportions(observations):
    views = observations["views"]
    front = views["front"]
    width = front.get("head", {}).get("head_width")
    length = views.get("profile", {}).get("head", {}).get("head_length")
    stature = front["bottom"] + 1 - front["top"]
    factor = front["stature_px"] / stature
    metrics = {}
    if width and 0.073 <= width <= 0.132:
        shoulders = mean(r[1] for r in front["bands"]["shoulders"])
        metrics["shoulder_to_head_width"] = round(shoulders * factor / width, 3)
    if length and 0.108 <= length <= 0.174:
        metrics["visible_heads_tall"] = round(1 / length, 3)
        for view, key in (("front", "neck_width"), ("profile", "neck_depth")):
            value = views[view]["head"].get(key)
            if value:
                metrics[key + "_mm"] = round(value * observations["height_cm"] * 10, 1)
        levels = front["landmarks"].get("shoulder_level")
        if levels:
            metrics["chin_to_shoulder_pct"] = round(
                100 * (1 - length - factor * mean(r[1] for r in levels)), 2
            )
    fork = front["landmarks"].get("leg_level")
    if fork:
        metrics["visible_inseam_pct"] = round(fork[0][1] * factor * 100, 2)
    return metrics


def rendered(take):
    job = json.loads((take / "job.json").read_text())
    try:
        result = observe(take / "views", job["body"]["height_cm"])
        return proportions(result)
    except ValueError as e:
        # A background with too little contrast should warn, not invalidate
        # a verified Blender scene.
        return {"warning": str(e)}


if __name__ == "__main__":
    take = Path.cwd()
    data = json.loads((take / "body-fit.json").read_text())
    out = {"reference": proportions(data["references"]), "cycles": rendered(take)}
    if (take / "mount.json").exists():
        out["mount"] = json.loads((take / "mount.json").read_text())
    Path("body-proportions.json").write_text(json.dumps(out, indent=2) + "\n")
    print(out)
