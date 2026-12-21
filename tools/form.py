"""Sample a BodyKit MHR LOD0 body in a new, symmetric studio stance."""

from pathlib import Path
import numpy as np
import sys, json, os


def make_inputs(job):
    home = Path(job["palmlab"])
    sys.path.insert(0, str(home))
    os.environ["MHR_MODELS"] = job["mhr"]
    from rig import m, a, T, O, bind, state, quat, torch

    spec = job["body"]
    param = json.loads((home / "db" / spec["base"] / "Mira.json").read_text())
    if param["name"] != spec["base"]:
        raise ValueError("MHR profile mismatch")
    coeff = spec.get("identity", param["identity"])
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
    with torch.no_grad():
        st = state(u)
        j = (st[:, :, :3] @ O.T).numpy()
        rot = (O @ quat(st[:, [113]]) @ bind[[113]].transpose(1, 2) @ O.T).numpy()
        V = (m(T([coeff]), u[:, :204], None, apply_correctives=True)[0] @ O.T).numpy()
    src = np.load(Path(job["mhr"]) / "lod0.npz")
    raw = src["base_shape"]
    faces = src["faces"]
    scale = spec["height_cm"] * 0.01 / float(np.ptp(V[0, :, 2]))
    floor = V[0, :, 2].min()
    for v in [V, j]:
        v[:, :, 2] -= floor
        v *= scale
    assert V.shape == (1, len(raw), 3) and np.isfinite(V).all()
    # Additional samples define relative, reversible Blender controls.
    # Shared anatomical falloffs drive the body and refitted garment meshes.
    x, y, z = raw.T
    ax = abs(x)

    def smooth(t):
        t = np.clip(t, 0, 1)
        return t * t * (3 - 2 * t)

    def band(a, b, c, d):
        return smooth((y - a) / (b - a)) * smooth((d - y) / (d - c))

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
    vs = np.concatenate((V, V + shape))
    p = dict(param, identity=coeff, meters_per_unit=scale)
    Path("Mira.json").write_text(json.dumps(p, indent=2))
    np.savez("body.npz", v=vs, faces=faces, raw=raw)
    np.savez(
        "take.npz",
        j=j.repeat(len(vs), axis=0),
        R=rot.repeat(len(vs), axis=0),
        frames=np.arange(len(vs)),
    )
    print(
        "MHR",
        len(raw),
        "vertices",
        len(faces),
        "faces",
        scale,
        "m per unit",
        flush=True,
    )


if __name__ == "__main__":
    make_inputs(json.loads(Path("job.json").read_text()))
