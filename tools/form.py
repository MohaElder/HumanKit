"""Sample a BodyKit MHR LOD0 body in a new, symmetric studio stance."""

from pathlib import Path
import numpy as np
import sys, json, os


def sample(job, variations=(), adjustments=()):
    """Sample the same posed MHR surface for production and photo fitting.

    Additional identity rows are normalized independently to the locked height.
    The skeleton and the editable controls always refer to the first row.
    """
    home = Path(job["palmlab"])
    sys.path.insert(0, str(home))
    os.environ["MHR_MODELS"] = job["mhr"]
    from rig import m, a, T, O, bind, state, quat, torch

    spec = job["body"]
    param = json.loads((home / "db" / spec["base"] / "Mira.json").read_text())
    if param["name"] != spec["base"]:
        raise ValueError("MHR profile mismatch")
    coeff = spec.get("identity", param["identity"])
    for key, control in [
        ("shoulder_scale", "scale_shoulder_width"),
        ("neck_scale", "scale_neck_length"),
    ]:
        if key in spec:
            param["skeleton"][control] = spec[key]
    u = torch.zeros((1, 321))
    for key, val in param["skeleton"].items():
        u[0, a["parameter_names"].tolist().index(key)] = val
    # Arms clear the waist. The mirrored finger curl and knee bend keep
    # the neutral cast independent of any stored performance.
    for i in [33, 43]:
        u[0, i : i + 7] = T([0.8, -0.35, -0.29, -0.205, -0.74, -0.085, -0.08])
    for i in [68, 95]:
        u[0, i : i + 7] = T([0, 0.09, 0.12, 0, 0.135, 0.10, 0.085])
        u[0, i + 11 : i + 23] = T(
            [0.14, 0.28, 0.16, 0.17, 0.32, 0.17, 0.205, 0.36, 0.19, 0.25, 0.40, 0.23]
        )
    for i in [50, 59]:
        u[0, i : i + 6] = T([0.03, 0.067, -0.06, 0.085, 0, -0.05])

    # Keep arms vertical when changing the clavicle angle and adjust spread
    # independently. Vary identical poses for PC derivatives, then just one
    # posture component at a time for the remaining derivatives.
    poses = [spec] * (1 + len(variations)) + list(adjustments)
    u = u.repeat(len(poses), 1)
    for i, pose in enumerate(poses):
        drop = pose.get("clavicle", 0.0)
        u[i, [31, 41]] += drop
        u[i, [34, 44]] += pose.get("arm_spread", 0.0) - drop
        u[i, [51, 60]] += pose.get("leg_spread", 0.0)
        for key, control in [
            ("shoulder_scale", "scale_shoulder_width"),
            ("neck_scale", "scale_neck_length"),
        ]:
            if key in pose:
                u[i, a["parameter_names"].tolist().index(control)] = pose[key]
    with torch.no_grad():
        st = state(u[:1])
        j = (st[:, :, :3] @ O.T).numpy()
        rot = (O @ quat(st[:, [113]]) @ bind[[113]].transpose(1, 2) @ O.T).numpy()
        rows = T([coeff, *variations, *([coeff] * len(adjustments))])
        V = torch.cat(
            [
                m(block, pose[:, :204], None, apply_correctives=True)[0] @ O.T
                for block, pose in zip(torch.split(rows, 4), torch.split(u, 4))
            ]
        ).numpy()
    src = np.load(Path(job["mhr"]) / "lod0.npz")
    raw = src["base_shape"]
    faces = src["faces"]
    scale = spec["height_cm"] * 0.01 / float(np.ptp(V[0, :, 2]))
    floor = V[:, :, 2].min(axis=1)
    j[:, :, 2] -= floor[0]
    j *= scale
    size = np.ptp(V[:, :, 2], axis=1)
    V[:, :, 2] -= floor[:, None]
    V *= (spec["height_cm"] * 0.01 / size)[:, None, None]
    assert V.shape == (len(poses), len(raw), 3) and np.isfinite(V).all()
    # Additional samples define relative, reversible Blender controls.
    # Shared anatomical falloffs drive the body and refitted garment meshes.
    x, y, z = raw.T
    ax = abs(x)

    def smooth(t):
        t = np.clip(t, 0, 1)
        return t * t * (3 - 2 * t)

    def band(a, b, c, d):
        return smooth((y - a) / (b - a)) * smooth((d - y) / (d - c))

    # The same section depth can sit too far forward. Translate both edges
    # together, leaving the pelvis, arms and existing head attachment alone.
    for vertices, pose in zip(V, poses):
        h = spec["height_cm"] * 0.01
        if pose.get("pelvis_offset", 0):
            # Redistribute length between the inseam and the trunk. Keep the
            # soles, cuffs, arms and shoulder attachment at their old levels.
            level = vertices[:, 2] / h
            weight = (
                smooth((level - 0.135) / 0.305)
                * smooth((0.78 - level) / 0.185)
                * smooth((27 - ax) / 6)
            )
            vertices[:, 2] += h * pose["pelvis_offset"] * weight
        if pose.get("shoulder_drop", 0):
            # Lower or raise the shoulder girdle and its sleeve together.
            # Use rest coordinates to keep the upper neck and pelvis fixed.
            weight = smooth((y - 104) / 32) * smooth((157 - y) / 9)
            vertices[:, 2] -= h * pose["shoulder_drop"] * weight
        if pose.get("midriff", 0):
            t = (vertices[:, 2] / h - 0.663) / 0.103
            fade = np.maximum(0, 1 - t * t) ** 2 * smooth((25 - ax) / 7)
            vertices[:, 1] += pose["midriff"] * h * fade
    waist = band(84, 100, 106, 128) * smooth((27 - ax) / 7)
    hip = band(55, 82, 90, 106) * smooth((26 - ax) / 6)
    shoulder = smooth((ax - 6) / 12) * smooth((y - 113) / 19)
    arms = smooth((ax - 19) / 9) * smooth((y - 47) / 44)
    shoulder = np.maximum(shoulder, arms) * smooth((154 - y) / 12)
    base = V[0]
    shape = np.zeros((3, *base.shape), "f")
    shape[0, :, 0] = 0.022 * shoulder * np.sign(x)
    shape[1, :, 0] = 0.132 * base[:, 0] * waist
    shape[1, :, 1] = 0.18 * (base[:, 1] - 0.021) * waist
    shape[2, :, 0] = 0.102 * base[:, 0] * hip
    shape[2, :, 1] = 0.093 * (base[:, 1] - 0.018) * hip
    vs = np.concatenate((V[:1], V[:1] + shape, V[1:]))
    p = dict(param, identity=coeff, meters_per_unit=scale)
    return p, dict(v=vs, faces=faces, raw=raw), j, rot


def make_inputs(job):
    p, body, j, rot = sample(job)
    vs = body["v"]
    Path("Mira.json").write_text(json.dumps(p, indent=2))
    np.savez("body.npz", **body)
    np.savez(
        "take.npz",
        j=j.repeat(len(vs), axis=0),
        R=rot.repeat(len(vs), axis=0),
        frames=np.arange(len(vs)),
    )
    print(
        "MHR",
        len(body["raw"]),
        "vertices",
        len(body["faces"]),
        "faces",
        p["meters_per_unit"],
        "m per unit",
        flush=True,
    )


if __name__ == "__main__":
    make_inputs(json.loads(Path("job.json").read_text()))
