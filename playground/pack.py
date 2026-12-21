"""Pack the three studio exports into compact browser assets, with no source paths."""

import argparse
import gzip
import json
from pathlib import Path
import shutil
import struct
import subprocess

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

if __package__:
    from .visibility import RING, weights, groom_color
else:
    from visibility import RING, weights, groom_color

HERE = Path(__file__).resolve().parent
ACTORS = ("pilot", "botanist", "chef")
MOODS = ("happy", "sad", "concern", "surprise", "wink")
EXPRESSIONS = ("open", "round", "grin", "blink", *MOODS, "rise", "peak")


def mesh(source, meta, detail, views):
    parts = []
    indices = []
    count = 0
    for part, code in (("Body", 0), ("Knit", 10), ("Chino", 11), ("Feet", 12)):
        layer = "KnitHD" if detail and code == 10 else part
        with np.load(source / (layer + ".npz")) as f:
            v, normal, tri, mat = (f[k] for k in ("v", "n", "tri", "mat"))
            if code == 0:
                # Omit the transparent corneal shell already in the Cycles lighting.
                tri = tri[mat != 8]
                tag = np.zeros(len(v), np.int32)
                tag[tri] = mat[mat != 8, None]
                if not views:
                    views.append(weights(v, normal, tri, tag, meta["center"]))
                offsets = [f[k] for k in EXPRESSIONS]
                if detail:
                    # Keep every vertex of the welded face, mouth and throat.
                    pick = np.arange(len(v))
                else:
                    step = np.select(
                        [tag == 0, tag == 9, tag > 1],
                        [0.0033, 0.00135, 0.0025],
                        0.00195,
                    )
                    travel = (offsets[0][:, 1] + offsets[3][:, 1]) * 1000
                    grid = np.column_stack(
                        (np.rint(v / step[:, None]), tag, np.rint(travel))
                    ).astype("i")
                    _, pick, remap = np.unique(
                        grid, axis=0, return_index=True, return_inverse=True
                    )
                    tri = remap.ravel()[tri]
                    tri = tri[
                        (tri[:, 0] != tri[:, 1])
                        & (tri[:, 1] != tri[:, 2])
                        & (tri[:, 2] != tri[:, 0])
                    ]
                used, ids = np.unique(tri, return_inverse=True)
                tri = ids.reshape(-1, 3)
                pick = pick[used]
                v, normal, tag = v[pick], normal[pick], tag[pick]
                visibility = views[0][pick]
                poses = [a[pick] for a in offsets]
                if any(np.abs(p).max() < 0.001 for p in poses[:-2]):
                    raise ValueError("Facial shape missing in " + str(source))
            else:
                tag = np.full(len(v), code)
                visibility = np.zeros((len(v), 8), "u1")
                poses = [np.zeros_like(v)] * len(EXPRESSIONS)
            # Contact under the collar and signed seam distance (millimetres)
            # share one byte. This also keeps the strand positions i16-aligned.
            edging = np.full((len(v), 1), 255, "u1")
            if code == 10 and detail:
                cut = f["cut"]
                edging[:, 0] = np.rint(128 + 4000 * (cut[:, 0] - cut[:, 1])).clip(
                    0, 255
                )
            if code == 0:
                zone = (
                    (v[:, 1] > meta["h"] - 0.39)
                    & (v[:, 1] < meta["h"] - 0.16)
                    & (np.abs(v[:, 0]) < 0.15)
                )
                with np.load(source / "KnitHD.npz") as cloth:
                    rim = cloth["v"][cloth["cut"][:, 0] < 0.009]
                distance = cKDTree(rim).query(v[zone])[0]
                edging[zone, 0] = np.clip(distance * 9200, 0, 255)
        parts.append((v, normal, tag[:, None], visibility, edging, *poses))
        indices.append(tri + count)
        count += len(v)
    arrays = [np.concatenate(a) for a in zip(*parts)]
    return arrays, np.concatenate(indices).astype("<u4")


def encode(file, arrays, tri, strands, colors):
    v, normal, tag, visibility, edging, *poses = arrays
    if not all(np.isfinite(a).all() for a in (*arrays, strands)):
        raise ValueError("Invalid character coordinates")
    if len(poses) != len(EXPRESSIONS) or tri.max() >= len(v):
        raise ValueError("Mesh and expression buffers disagree")
    if np.max(np.abs(v)) > 2.33 or max(np.abs(p).max() for p in poses) > 0.0254:
        raise ValueError("Pose exceeds compact range")

    def pos(points):
        return np.round(points * 14000).astype("<i2").tobytes()

    def signed(points, scale):
        return np.rint(points * scale).clip(-127, 127).astype("i1").tobytes()

    print(
        file,
        len(v),
        "vertices",
        len(tri),
        "triangles",
        len(strands),
        "strands",
        flush=True,
    )
    stream = b"".join(
        [
            struct.pack(
                "<6I", 3, len(v), tri.size, len(strands), strands.shape[1], len(poses)
            ),
            tri.tobytes(),
            pos(v),
            signed(normal, 127),
            tag.astype("u1").tobytes(),
            edging.tobytes(),
            visibility[:, :4].tobytes(),
            visibility[:, 4:].tobytes(),
            *(signed(p, 5000) for p in poses),
            pos(strands),
            colors.tobytes(),
        ]
    )
    file.write_bytes(gzip.compress(stream, compresslevel=5, mtime=0))


def pack_portraits(source, dest):
    """Keep full Cycles stills separate from the textures used by the mesh."""
    images = [source / f"blender-{yaw}.png" for yaw in (0, 45, 90)]
    for path in images:
        with Image.open(path) as image:
            if image.size != (2048, 2048):
                raise ValueError(f"Expected a 2048 px square portrait at {path}")
            image.verify()
    for path in images:
        for suffix, quality in (("", 96), ("-preview", 91)):
            scale = ["-resize", "440", "0"] if suffix else []
            subprocess.run(
                [
                    "cwebp",
                    "-quiet",
                    "-sharp_yuv",
                    "-q",
                    str(quality),
                    *scale,
                    str(path),
                    "-o",
                    str(dest / (path.stem + suffix + ".webp")),
                ],
                check=True,
            )


def pack(source, dest):
    dest.mkdir(exist_ok=True, parents=True)
    src = json.loads((source / "info.json").read_text())
    info = {k: src[k] for k in ("skin", "h", "wardrobe", "eye", "center")}
    info["joints"] = {
        i: src["joints"][i]
        for i in (1, 2, 3, 4, 18, 19, 20, 36, 39, 40, 75, 76, 110, 113, 122)
    }
    strands = np.load(source / "hair.npy")
    np.random.default_rng(18).shuffle(strands)
    colors = groom_color(source, strands, info["center"])
    views = []
    for hd in (False, True):
        arrays, tri = mesh(source, info, hd, views)
        part = slice(None) if hd else slice(0, 7100)
        step = 1 if hd else 2
        encode(
            dest / ("portrait.bin" if hd else "mesh.bin"),
            arrays,
            tri,
            strands[part, ::step],
            colors[part, ::step],
        )
    (dest / "rig.json").write_text(json.dumps(info, separators=(",", ":")))
    if any(source.glob("blender-*.png")):
        pack_portraits(source, dest)
    for view in (*RING, "crown", "a", "b", "blink", "vowel", *MOODS, "icon"):
        file = source / (("front" if view == "icon" else view) + ".png")

        def plate(name, q, width=0):
            scale = ["-resize", str(width), "0"] if width else []
            subprocess.run(
                [
                    "cwebp",
                    "-quiet",
                    "-q",
                    str(q),
                    *scale,
                    str(file),
                    "-o",
                    str(dest / (name + ".webp")),
                ],
                check=True,
            )

        if view == "icon":
            plate(view, 90, 192)
        elif view in MOODS:
            plate(view, 95)
        elif view in ("a", "b", "blink", "vowel"):
            plate(view, 91)
        else:
            plate(view, 95)
            plate(view + "-small", 85, 512)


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
