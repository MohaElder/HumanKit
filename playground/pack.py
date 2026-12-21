"""Pack the three studio exports into compact browser assets, with no source paths."""

import argparse
import gzip
import json
from pathlib import Path
import shutil
import struct
import subprocess

import numpy as np

HERE = Path(__file__).resolve().parent
ACTORS = ("pilot", "botanist", "chef")
EXPRESSIONS = ("open", "round", "grin", "blink")


def mesh(source, meta):
    parts = []
    indices = []
    count = 0
    for part, code in (("Body", 0), ("Knit", 10), ("Chino", 11), ("Feet", 12)):
        f = np.load(source / (part + ".npz"))
        v, normal, tri, mat = (f[k] for k in ("v", "n", "tri", "mat"))
        if code == 0:
            # Omit the transparent corneal shell, already present in the lighting bake.
            tri = tri[mat != 8]
            tag = np.zeros(len(v), np.int32)
            tag[tri] = mat[mat != 8, None]
            x, y, z = v.T
            face = (z > 0.079) & (np.abs(x) < 0.066)
            step = np.select(
                [tag == 0, tag == 9, tag > 1, face], [0.003, 0.001, 0.0019, 0.00115], 0.0021
            )
            # Keep adjacent surfaces and independently moving features separate.
            travel = (f["open"][:, 1] + f["blink"][:, 1]) * 1000
            grid = np.column_stack(
                (np.rint(v / step[:, None]), tag, np.rint(step * 1e6), np.rint(travel))
            ).astype("i")
            _, pick, remap = np.unique(grid, axis=0, return_index=True, return_inverse=True)
            tri = remap.ravel()[tri]
            tri = tri[(tri[:, 0] != tri[:, 1]) & (tri[:, 1] != tri[:, 2]) & (tri[:, 2] != tri[:, 0])]
            used, ids = np.unique(tri, return_inverse=True)
            tri = ids.reshape(-1, 3)
            pick = pick[used]
            v, normal, tag = v[pick], normal[pick], tag[pick]
            poses = [f[k][pick] for k in EXPRESSIONS]
            if any(np.abs(p).max() < 0.001 for p in poses):
                raise ValueError("Facial shape missing in " + str(source))
        else:
            tag = np.full(len(v), code)
            poses = [np.zeros_like(v)] * 4

        # Structure of arrays in one contiguous block per channel.
        parts.append((v, normal, tag[:, None], *poses))
        indices.append(tri + count)
        count += len(v)
    arrays = [np.concatenate(a) for a in zip(*parts)]
    return arrays, np.concatenate(indices).astype("<u4")


def pack(source, dest):
    dest.mkdir(exist_ok=True, parents=True)
    src = json.loads((source / "info.json").read_text())
    info = {k: src[k] for k in ("skin", "h", "wardrobe")}
    info["joints"] = {
        i: src["joints"][i] for i in (1, 2, 3, 4, 18, 19, 20, 36, 39, 40, 75, 76, 110, 113, 122)
    }
    (v, normal, tag, *poses), tri = mesh(source, info)
    strands = np.load(source / "hair.npy")
    np.random.default_rng(18).shuffle(strands)
    print(source.name, len(v), "vertices", len(tri), "triangles", len(strands), "strands")

    def pos(points):
        return np.round(points * 14000).astype("<i2").tobytes()

    def signed(points, scale):
        return np.rint(points * scale).clip(-127, 127).astype("i1").tobytes()

    if np.max(np.abs(v)) > 2.33:
        raise ValueError("Position outside signed 16-bit range")
    stream = b"".join(
        [
            struct.pack("<4I", 1, len(v), tri.size, len(strands)),
            tri.tobytes(),
            pos(v),
            signed(normal, 127),
            tag.astype("u1").tobytes(),
            *(signed(p, 5500) for p in poses),
            pos(strands),
        ]
    )
    (dest / "mesh.bin").write_bytes(gzip.compress(stream, compresslevel=6, mtime=0))
    (dest / "rig.json").write_text(json.dumps(info, separators=(",", ":")))
    for view in ("front", "left", "right", "back", "a", "b", "blink", "vowel", "icon"):
        options = ["-q", "94" if view in ("front", "vowel") else "89"]
        if view == "icon":
            options.extend(["-resize", "192", "192"])
        file = ("front" if view == "icon" else view) + ".png"
        subprocess.run(
            ["cwebp", "-quiet", *options, str(source / file), "-o", str(dest / (view + ".webp"))],
            check=True,
        )


def client(dest, three, licenses):
    for pattern in ("*.html", "*.css", "*.js"):
        for file in HERE.glob(pattern):
            shutil.copyfile(file, dest / file.name)
    for file in ("three.module.min.js", "three.core.min.js"):
        shutil.copyfile(three / "build" / file, dest / file)
    for file in ("GNM-LICENSE.txt", "MHR-LICENSE.txt"):
        shutil.copyfile(licenses / file, dest / file)
    shutil.copyfile(three / "LICENSE", dest / "three-LICENSE.txt")
    (dest / "credits.txt").write_text(
        "HumanKit Playground\nDerived display meshes adapted from Google GNM and Meta MHR.\n"
        "See GNM-LICENSE.txt and MHR-LICENSE.txt.\nWebGL rendering by Three.js. See three-LICENSE.txt.\n"
        "Sample voices rendered offline with Kokoro-82M v1.0 (https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX).\n"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for field in ("source", "dest", "three", "licenses"):
        parser.add_argument("--" + field, type=Path, required=True)
    args = parser.parse_args()
    args.dest.mkdir(exist_ok=True, parents=True)
    client(args.dest, args.three, args.licenses)
    for name in ACTORS:
        pack(args.source / name, args.dest / name)
