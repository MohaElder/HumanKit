"""Object-space camera weights and strand lighting for the nine Cycles plates."""

import numpy as np
from numba import njit
from PIL import Image

RING = ("front", "fr", "right", "br", "back", "bl", "left", "fl")
SIZE = 0.35


@njit(cache=True)
def depth_test(points, triangles, resolution):
    """Orthographic z test, in metres. Compare with the original unsimplified mesh."""
    depth = np.full((resolution, resolution), -1.0, np.float32)
    for a, b, c in triangles:
        x, y, z = points[a]
        x1, y1, z1 = points[b]
        x2, y2, z2 = points[c]
        u, v = x1 - x, y1 - y
        r, s = x2 - x, y2 - y
        det = u * s - r * v
        if abs(det) < 1.0e-7:
            continue
        for j in range(
            max(0, int(np.ceil(min(y, y1, y2)))),
            min(resolution, int(max(y, y1, y2)) + 1),
        ):
            for i in range(
                max(0, int(np.ceil(min(x, x1, x2)))),
                min(resolution, int(max(x, x1, x2)) + 1),
            ):
                q = ((i - x) * s - (j - y) * r) / det
                t = ((j - y) * u - (i - x) * v) / det
                if q >= 0 and t >= 0 and q + t <= 1:
                    depth[j, i] = max(depth[j, i], z + (z1 - z) * q + (z2 - z) * t)
    visible = np.zeros(len(points), np.float32)
    for i in range(len(points)):
        x, y, z = points[i]
        ix, iy = round(x), round(y)
        if 0 <= ix < resolution and 0 <= iy < resolution:
            gap = depth[iy, ix] - z
            visible[i] = min(1.0, max(0.0, (0.002 - gap) / 0.0015))
    return visible


def directions():
    for k, name in enumerate(RING):
        theta = k * np.pi / 4
        v = np.array([np.sin(theta), 0, np.cos(theta)], "f")
        yield name, v, np.array([[v[2], 0, -v[0]], [0, 1, 0], v], "f")
    yield "crown", np.array([0, 1, 0], "f"), np.array(
        [[1, 0, 0], [0, 0, -1], [0, 1, 0]], "f"
    )


def weights(v, n, tri, tag, center):
    # Keep a frontal preference in the eyes. Elsewhere test both occlusion
    # and angle of incidence so the far cheek cannot sample a nose or an ear.
    p = v - np.asarray(center, "f")
    head = (p[:, 1] > -0.175) & (np.abs(p[:, 0]) < 0.16)
    faces = tri[np.any(head[tri], axis=1)]
    score = np.zeros((len(v), 8), "f")
    for k, (_, d, basis) in enumerate(directions()):
        if k == 8:
            break
        projected = p @ basis.T
        projected[:, :2] = (projected[:, :2] / SIZE + 0.5) * 2048 - 0.5
        vis = depth_test(projected, faces, 2048)
        cosine = np.clip(n @ d, 0, 1)
        score[:, k] = vis * cosine**6 * head
        if k == 0:
            central = np.clip((0.073 - abs(p[:, 0])) / 0.018, 0, 1) * np.clip(
                (p[:, 2] - 0.046) / 0.024, 0, 1
            )
            score[:, k] += vis * central * (0.45 + 1.5 * cosine**2)
    score[tag == 9] = [1, 0, 0, 0, 0, 0, 0, 0]
    score /= np.maximum(score.sum(1, keepdims=True), 1.0e-6)
    score[score < 0.018] = 0
    return np.rint(255 * score).astype("u1")


def groom_color(source, strands, center):
    """Sample Cycles color along every 3D curve, including the crown and tips."""
    p = strands.reshape(-1, 3) - np.asarray(center, "f")
    radial = p - np.array([0, 0.034, -0.017], "f")
    radial /= np.maximum(np.linalg.norm(radial, axis=1, keepdims=True), 1e-6)
    colors = np.zeros_like(p)
    total = np.zeros(len(p), "f")
    for name, d, basis in directions():
        a = radial @ d
        ii = np.where(a > 0.42)[0]
        image = np.asarray(Image.open(source / (name + ".png")).convert("RGBA"))
        if np.mean(image[:, :, 3] > 128) < 0.10:
            raise ValueError("Empty or misframed Cycles plate: " + name)
        uv = p[ii] @ basis[:2].T / SIZE
        xy = np.clip((uv * [1, -1] + 0.5) * len(image), 0, len(image) - 1).astype(int)
        pix = image[xy[:, 1], xy[:, 0]]
        w = a[ii] ** 9 * (pix[:, 3] / 255.0) ** 2
        colors[ii] += pix[:, :3] * w[:, None]
        total[ii] += w
    colors /= np.maximum(0.0001, total)[:, None]
    ok = total > 0.001
    if ok.mean() < 0.7:
        raise ValueError("Groom does not align with the capture frame")
    # Outer flyaways miss opaque pixels. Use the nearby groom's middle range
    # there, rather than sampling the transparent canvas or face highlights.
    mid = np.median(colors[ok], axis=0)
    colors[~ok] = mid
    colors = colors.reshape(strands.shape)
    hue = np.minimum(colors, mid * 1.68 + 12)
    tint = np.random.default_rng(96).normal(1.0, 0.115, (len(strands), 1, 1))
    ramp = np.linspace(0.83, 1.12, strands.shape[1])[None, :, None]
    return np.clip(
        (0.65 * hue + 0.35 * hue.mean(1, keepdims=True)) * tint * ramp, 0, 255
    ).astype("u1")
