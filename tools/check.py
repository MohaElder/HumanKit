"""Validate the actual evaluated mesh after reopening the saved Person.blend."""

import bpy, numpy as np, json
from pathlib import Path
from mathutils.bvhtree import BVHTree

job = json.loads(Path("job.json").read_text())
sc = bpy.context.scene
who = job["actor"]
head, body, shirt, pants = [
    sc.objects[who + " | " + x] for x in ("Identity", "Body", "Knit", "Chino")
]
rig = sc.objects["HumanKit | Controls"]
keys = head.data.shape_keys
report = {}


def need(v, msg):
    if not v:
        raise ValueError(msg)


def block(mesh, field, prop, dim=1, kind="f"):
    seq = getattr(mesh, field)
    out = np.empty((len(seq), dim), dtype=kind)
    seq.foreach_get(prop, out.ravel())
    return out


def coords(m):
    return block(m, "vertices", "co", 3)


def attr(m, name):
    return block(m.attributes[name], "data", "value")[:, 0]


def evaluated(obj):
    return obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data


def points(obj):
    v = coords(evaluated(obj))
    need(np.isfinite(v).all(), obj.name + " non-finite coordinates")
    return v


def seam(m):
    v = coords(m)
    sel = attr(m, "Adapter.selH")
    edge = block(m, "edges", "vertices", 2, "i")
    loop = block(m, "loops", "edge_index", 1, "i").ravel()
    counts = np.bincount(loop, minlength=len(edge))
    pick = sel > 0
    weld = int(pick.sum())
    band = (attr(m, "HumanKit.bridge") > 0.68) | pick
    bad = int(((counts != 2) & band[edge].any(axis=1)).sum())
    need(
        weld == sc["HumanKit.neck_samples"] and np.allclose(sel[pick], 0.5),
        "Head did not weld",
    )
    need(bad == 0, "Non-manifold edge near neck")
    bandedges = edge[band[edge].all(1)]
    dist = np.linalg.norm(v[bandedges[:, 0]] - v[bandedges[:, 1]], axis=1)
    need(dist.min() > 1.0e-7 and dist.max() < 0.02, "Degenerate or overstretched join")
    return dict(
        welded=weld,
        open_or_nonmanifold=bad,
        max_edge_mm=round(float(dist.max() * 1000), 4),
    )


def tri(m):
    return block(m, "loop_triangles", "vertices", 3, "i")


def bvh(v, f):
    ids, g = np.unique(f, return_inverse=True)
    return BVHTree.FromPolygons(
        v[ids].tolist(), g.reshape(-1, 3).tolist(), all_triangles=True
    )


def contact():
    m = evaluated(body)
    v = coords(m)
    F = tri(m)
    w = attr(m, "HumanKit.bridge")
    throat = (w[F] > 0.01).any(1)
    radius = np.linalg.norm(v[:, :2], axis=1)
    focus = (v[:, 2] > v[:, 2].max() - 0.37) & (radius < 0.178)
    local = focus[F].all(1)
    f = F[local]
    tree = bvh(v, f)
    self_pairs = [
        (i, j)
        for i, j in tree.overlap(tree)
        if i < j
        and not set(f[i]).intersection(f[j])
        and max(w[f[i]].max(), w[f[j]].max()) > 0
    ]
    seam_faces = F[throat]
    collar = bvh(v, seam_faces)
    knit = evaluated(shirt)
    shirt_tree = bvh(coords(knit), tri(knit))
    return dict(
        bridge_self_pairs=len(self_pairs),
        bridge_knit_pairs=len(collar.overlap(shirt_tree)),
    )


need(sc["HumanKit.source"] == job["sha256"], "Wrong source")
need(
    head.hide_render
    and not body.hide_render
    and all(not o.hide_render for o in (shirt, pants)),
    "Unexpected render visibility",
)
need(
    not bpy.data.libraries
    and all(
        im.packed_file for im in bpy.data.images if im.source == "FILE" and im.users
    ),
    "Unpacked resources",
)
need(
    all(x in bpy.data.texts for x in ["MHR LICENSE", "GNM LICENSE"]), "Missing license"
)
hair = [o for o in sc.objects if o.type == "CURVES" and not o.hide_render]
report["curves"] = sum(len(o.data.curves) for o in hair)
need(
    report["curves"] == job["curves"] and all(o.parent == head.parent for o in hair),
    "Hair layers lost",
)
need(
    sum(k.name.startswith("XR |") for k in keys.key_blocks) == 68, "Incomplete face rig"
)
sc.frame_set(1)
base = points(body)
report["evaluated_vertices"] = len(base)


def foot_coords():
    # Foot relief can shift the lowest point. Include the final grounding offset.
    obj = sc.objects[who + " | Feet"]
    matrix = np.array(obj.matrix_world)
    return points(obj) @ matrix[:3, :3].T + matrix[:3, 3]


feet = foot_coords()
report["bare_scalp_height_cm"] = round(
    float((base[:, 2].max() - feet[:, 2].min()) * 100), 3
)
report["floor_mm"] = round(float(feet[:, 2].min() * 1000), 3)
need(
    abs(report["floor_mm"]) < 1
    and abs(report["bare_scalp_height_cm"] - job["body"]["height_cm"]) < 5,
    "Proportion/ground mismatch",
)
report["neck"] = seam(evaluated(body))
report["contacts"] = contact()
print(report, flush=True)
# Check the joined surface, its controls, and the live fibre data.
ctrl = sc.objects["36 | Surface"]
g = bpy.data.node_groups["HumanKit | Gallery dermis"]
for ob in [head, body]:
    need(
        any(
            n.type == "GROUP" and n.node_tree == g
            for n in ob.data.materials[0].node_tree.nodes
        ),
        "Split neck shader",
    )
need(
    len(g.animation_data.drivers) == 9
    and all(d.is_valid for d in g.animation_data.drivers),
    "Broken Gallery drivers",
)
skin_before = ctrl["Grain"]
ctrl["Grain"] = 0.358
ctrl.update_tag()
bpy.context.view_layer.update()
need(
    abs(g.nodes["Grain"].outputs[0].default_value - 0.358) < 1e-5,
    "Skin driver not live",
)
ctrl["Grain"] = skin_before
ctrl.update_tag()
bpy.context.view_layer.update()
vellus = sc.objects["HumanKit | Arm vellus"]
hv = points(vellus)
need(
    len(hv) == vellus["strands"] * 12 and float(np.max(abs(hv))) < 3,
    "Bad fibre geometry",
)
report["material"] = dict(
    upper_vertices=body["Gallery region matches"],
    arm_hairs=vellus["strands"],
    shader_nodes=len(g.nodes),
    skin_drivers=len(g.animation_data.drivers),
)


def limb_contact():
    feet = sc.objects[who + " | Feet"]
    t = bvh(foot_coords(), tri(evaluated(feet)))
    pant = bvh(points(pants), tri(evaluated(pants)))
    return len(t.overlap(pant))


report["contacts"]["ankle_trouser_pairs"] = limb_contact()
print("Gallery", report["material"], report["contacts"], flush=True)


def check_throat():
    """Exercise the saved drivers on the evaluated, welded surface."""
    original = float(job["body"]["larynx_mm"])
    need(
        abs(rig["larynx_mm"] - original) < 1e-5 and rig["swallow"] == 0,
        "Wrong throat defaults",
    )

    def pose(mm, lift):
        rig["larynx_mm"], rig["swallow"] = float(mm), float(lift)
        rig.update_tag()
        bpy.context.view_layer.update()
        return points(body)

    flat = pose(0, 0)
    m = evaluated(body)
    seam_mask = attr(m, "Adapter.selH") > 0
    triangles = tri(m)
    garment = bvh(points(shirt), tri(evaluated(shirt)))
    log = []
    for lift in (0.0, 0.25, 0.5, 0.75, 1.0):
        v = pose(6.0, lift)
        delta = v - flat
        changed = np.max(np.abs(delta), axis=1) > 1e-6
        need(not np.any(changed[seam_mask]), "Throat moved seam")
        need(
            changed.sum() > 20 and abs(flat[changed, 0]).max() < 0.055,
            "Throat region invalid",
        )
        forward = np.maximum(-delta[:, 1], 0.0)
        need(0.001 < forward.max() < 0.008, "Throat displacement invalid")
        local = triangles[changed[triangles].any(1)]
        need(not bvh(v, local).overlap(garment), "Throat intersects knit")
        old, new = flat[local], v[local]

        def normals(p):
            return np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])

        need(
            np.all((normals(old) * normals(new)).sum(1) > 0), "Throat triangle flipped"
        )
        # A weighted centre is less sensitive to individual rows than argmax.
        center = float(np.average(v[:, 2], weights=forward**3))
        log.append(
            dict(
                swallow=lift,
                forward_mm=round(1000 * float(forward.max()), 3),
                center_mm=round(center * 1000, 3),
            )
        )
    need(
        all(a["center_mm"] < b["center_mm"] for a, b in zip(log, log[1:])),
        "Swallow did not rise",
    )
    rest = pose(original, 0)
    need(np.max(abs(rest - base)) < 1.0e-6, "Swallow reset failed")
    action = bpy.data.actions["HumanKit | Swallow"]
    track = rig.animation_data_create()
    need(track.action is None, "Swallow should be unassigned on load")
    track.action = action
    track.action_slot = action.slots[0]
    for frame, expected in [(1, 0.0), (17, 1.0), (42, 0.0)]:
        sc.frame_set(frame)
        need(abs(rig["swallow"] - expected) < 1.0e-5, "Invalid swallow action")
        if frame == 17 and original > 0.1:
            need(
                np.max(abs(points(body) - base)) > 0.00001,
                "Action failed to move throat",
            )
    track.action = None
    sc.frame_set(1)
    need(np.max(abs(points(body) - base)) < 1.0e-6, "Action did not release throat")
    return dict(
        rest_peak_mm=round(float((flat - rest)[:, 1].max()) * 1000, 3), limit_test=log
    )


if "larynx_mm" in job["body"]:
    report["throat"] = check_throat()
report["actions"] = {}
for action in ["blink", "happy", "sad", "wink", "surprise", "concern"]:
    act = bpy.data.actions["FaceKit | " + action]
    track = keys.animation_data_create()
    track.action = act
    track.action_slot = act.slots[0]
    sc.frame_set(3 if action == "blink" else 20)
    v = points(body)
    delta = np.linalg.norm(v - base, axis=1)
    moved = int(np.sum(delta > 0.0001))
    need(moved > 50 and delta.max() < 0.08, action + " does not reach the joined face")
    need(
        np.max(delta[base[:, 2] < base[:, 2].max() - 0.45]) < 1.0e-6,
        "Expression disturbs body",
    )
    need(np.max(abs(points(vellus) - hv)) < 0.0001, "Arm hairs moved with expression")
    report["actions"][action] = dict(
        moved_vertices=moved,
        peak_mm=round(float(delta.max() * 1000), 3),
        **seam(evaluated(body)),
    )
    sc.frame_set(int(act.frame_range[1]))
    need(np.max(abs(points(body) - base)) < 1.0e-5, "Action fails to return to neutral")
    track.action = None
    sc.frame_set(1)
# The final angle-dependent bevel can change the vertex count. Inspect the
# corresponding fabric surface before bevels, in this unsaved check only.
# Inspect the source body before the coverage mask removes the entire waist.
body.modifiers[-1].show_viewport = False
for garment in (shirt, pants):
    garment.modifiers["Foldover"].show_viewport = False
bpy.context.view_layer.update()
report["sliders"] = {}
base_form = points(body)
for key, cloth in [("shoulders", shirt), ("waist", shirt), ("hips", pants)]:
    old = rig[key]
    neutral = points(cloth)
    rig[key] = -0.5 if old >= 0 else 0.5
    rig.update_tag()
    bpy.context.view_layer.update()
    changes = [
        round(float(np.max(abs(points(o) - ref)) * 1000), 3)
        for o, ref in [(body, base_form), (cloth, neutral)]
    ]
    print(key, changes, flush=True)
    need(min(changes) > 0.5, "Detached control " + key)
    report["sliders"][key] = dict(body_mm=changes[0], garment_mm=changes[1])
    rig[key] = old
    rig.update_tag()
    bpy.context.view_layer.update()
    need(np.max(abs(points(body) - base_form)) < 1.0e-5, "Shape reset failed")
need(report["contacts"]["bridge_self_pairs"] == 0, "Neck intersects itself")
need(report["contacts"]["bridge_knit_pairs"] == 0, "Neck intersects knit")
need(report["contacts"]["ankle_trouser_pairs"] == 0, "Ankle intersects trouser cuff")
report["passed"] = True
Path("checks.json").write_text(json.dumps(report, indent=2))
print(json.dumps(report))
