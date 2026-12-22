"""Add three speech shapes from the verified FaceKit rig to the two web meshes.

Run with Blender in background mode on the matching Person.blend. The mesh
payload keeps its v3 prefix. Legacy meshes without the extension are readable.
"""

import gzip
import struct
import sys
from pathlib import Path

import bpy
import numpy as np


def both(label, amount):
    return {label + "_" + side: amount for side in ("l", "r")}


SHAPES = {
    "seal": {"lips_toward": 0.40, **both("lip_pressor", 0.23)},
    "bite": {
        "lip_suck_lb": 0.38,
        "lip_suck_rb": 0.38,
        **both("upper_lip_raiser", 0.16),
        "chin_raiser_b": 0.16,
    },
    "tip": {"tongue_up": 0.40, "tongue_out": 0.09},
}


def generate():
    sc = bpy.context.scene
    sc.frame_set(1)
    heads = [o for o in sc.objects if o.name.endswith(" | Identity")]
    (head,) = heads
    body = sc.objects[head.name.removesuffix("Identity") + "Body"]
    keys = head.data.shape_keys.key_blocks

    def evaluated(weights):
        for k in keys:
            if k.name.startswith("XR | "):
                k.value = weights.get(k.name[5:], 0.0)
        bpy.context.view_layer.update()
        ob = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
        pts = np.empty((len(ob.data.vertices), 3), "f")
        ob.data.vertices.foreach_get("co", pts.ravel())
        w = np.asarray(ob.matrix_world, dtype="f")
        return (pts @ w[:3, :3].T + w[:3, 3])[:, [0, 2, 1]] * np.array([1, 1, -1], "f")

    base = evaluated({})
    shifts = []
    for name, weights in SHAPES.items():
        for channel in weights:
            if "XR | " + channel not in keys:
                raise ValueError("Unknown shape " + channel)
        d = evaluated(weights) - base
        peak = np.abs(d).max()
        if not 0.0001 < peak < 0.0254:
            raise ValueError(f"{name} outside range: {peak}")
        print(name, round(peak * 1000, 2), "mm")
        shifts.append(np.rint(d * 5000).astype("i1"))
    cells = np.rint(base * 14000).astype("<i2")
    return cells, shifts


def extend(path, cells, shifts):
    raw = gzip.decompress(path.read_bytes())
    version, n, idx, hair, steps, poses = struct.unpack_from("<6I", raw)
    if version != 3 or poses != 11:
        raise ValueError("Unexpected mesh layout")
    offset = 24 + 4 * idx
    end = offset + (19 + poses * 3) * n + hair * steps * 9
    if len(raw) != end and not (len(raw) == end + 4 + 9 * n and raw[end : end + 4] == b"LIP1"):
        raise ValueError("Unknown mesh extension")
    xyz = np.frombuffer(raw, "<i2", 3 * n, offset).reshape(n, 3)
    # Quantized rest positions are identical across the geometry export and
    # Blender. Resolve overlaps deterministically using the first moving vertex.
    moving = np.any(np.stack(shifts) != 0, axis=(0, 2))
    lookup = {cells[i].tobytes(): i for i in np.flatnonzero(moving)}
    ids = np.array([lookup.get(p.tobytes(), -1) for p in xyz])
    fields = []
    for shift in shifts:
        a = shift[ids]
        a[ids < 0] = 0
        if np.count_nonzero(a) < 12 or np.max(abs(a)) < 0.6 * np.max(abs(shift)):
            raise ValueError(f"Speech shapes do not match {path}")
        fields.append(a.tobytes())
    return gzip.compress(raw[:end] + b"LIP1" + b"".join(fields), compresslevel=5, mtime=0)


if __name__ == "__main__":
    folder = Path(sys.argv[sys.argv.index("--") + 1])
    mesh = generate()
    copies = {f: extend(f, *mesh) for f in [folder / "mesh.bin", folder / "portrait.bin"]}
    for path, payload in copies.items():
        temp = path.with_suffix(".building")
        temp.write_bytes(payload)
        temp.replace(path)
        print("Updated", path)
