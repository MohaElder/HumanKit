"""Read a finished Person.blend in background mode. Write rest geometry, facial poses
and orthographic Cycles captures to a private scratch directory. Never saves the blend."""

import json
import math
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector

name = sys.argv[sys.argv.index("--") + 1]
out = Path.cwd() / name
out.mkdir(exist_ok=True)
src = Path(bpy.data.filepath).parent
job = json.loads((src / "job.json").read_text())
sc = bpy.context.scene
sc.frame_set(1)
dep = bpy.context.evaluated_depsgraph_get()


def obj(part):
    return sc.objects[job["actor"] + " | " + part]


def array(items, prop, n=3, dtype="f"):
    a = np.empty((len(items), n), dtype=dtype)
    items.foreach_get(prop, a.ravel())
    return a


def world(co, ob, normals=False):
    v = np.asarray(ob.matrix_world, dtype="f")
    return (co @ v[:3, :3].T + (0 if normals else v[:3, 3]))[:, [0, 2, 1]] * np.array([1, 1, -1], "f")


def body():
    ob = obj("Body").evaluated_get(dep)
    return world(array(ob.data.vertices, "co"), ob)


def dump(part, **kw):
    ob = obj(part).evaluated_get(dep)
    m = ob.data
    v = world(array(m.vertices, "co"), ob)
    print(part, len(v), v.min(0), v.max(0), flush=True)
    np.savez(
        out / (part + ".npz"),
        v=v,
        n=world(array(m.vertices, "normal"), ob, True),
        tri=array(m.loop_triangles, "vertices", 3, "i"),
        mat=array(m.loop_triangles, "material_index", 1, "i").ravel(),
        **kw
    )


keys = obj("Identity").data.shape_keys


def pose(controls):
    for k in keys.key_blocks:
        if k.name.startswith("XR | "):
            k.value = controls.get(k.name[5:], 0.0)
    bpy.context.view_layer.update()


blink = dict(eyes_closed_l=1, eyes_closed_r=1)
pose({})
base = body()
changes = {}
for label, shape in [
    ("open", dict(jaw_drop=0.48, lower_lip_depressor_l=0.15, lower_lip_depressor_r=0.15)),
    ("round", {"lip_funneler_" + x: 0.58 for x in ("lb", "lt", "rb", "rt")}),
    (
        "grin",
        dict(
            lip_corner_puller_l=0.44, lip_corner_puller_r=0.44, cheek_raiser_l=0.28, cheek_raiser_r=0.28
        ),
    ),
    ("blink", blink),
]:
    pose(shape)
    changes[label] = body() - base
    print(label, np.abs(changes[label]).max(0), flush=True)
pose({})
dump("Body", **changes)
mods = []
for part in ("Knit", "Chino", "Feet"):
    for md in obj(part).modifiers:
        if md.type in ("SUBSURF", "BEVEL", "SOLIDIFY") and md.show_viewport:
            md.show_viewport = False
            mods.append(md)
    bpy.context.view_layer.update()
    dump(part)
for md in mods:
    md.show_viewport = True
bpy.context.view_layer.update()

rng = np.random.default_rng(930)
hair = []
for ob in sc.objects:
    if ob.type != "CURVES" or not ob.name.startswith("Hair Kit | "):
        continue
    n = len(ob.data.curves)
    p = world(array(ob.data.attributes["position"].data, "vector"), ob)
    starts = np.array([c.first_point_index for c in ob.data.curves] + [len(p)])
    ids = rng.choice(n, min(n, int(n * 0.094) if n > 5000 else 380), replace=False)
    ix = np.rint(starts[ids, None] + (np.diff(starts)[ids, None] - 1) * np.linspace(0, 1, 6)).astype(
        int
    )
    hair.append(p[ix])
np.save(out / "hair.npy", np.concatenate(hair))
joints = np.load(src / "take.npz")["j"][0][:, [0, 2, 1]] * [1, 1, -1]
h = float(joints[126, 1])
meta = dict(
    h=h, skin=list(sc["HumanKit.skin"]), wardrobe=job["wardrobe"], joints=joints.round(5).tolist()
)
(out / "info.json").write_text(json.dumps(meta))

sc.cycles.device = "CPU"
prefs = bpy.context.preferences.addons["cycles"].preferences
for kind in ("METAL", "OPTIX", "CUDA", "HIP"):
    try:
        prefs.compute_device_type = kind
        prefs.refresh_devices()
    except (TypeError, RuntimeError):
        continue
    if any(d.type == kind for d in prefs.devices):
        for d in prefs.devices:
            d.use = d.type == kind
        sc.cycles.device = "GPU"
        break
sc.render.use_persistent_data = True
sc.cycles.use_denoising = True
sc.cycles.samples = 14
sc.cycles.max_bounces = 4
sc.cycles.adaptive_threshold = 0.045
sc.render.film_transparent = True
sc.render.resolution_percentage = 100
sc.render.image_settings.file_format = "PNG"
sc.render.image_settings.color_mode = "RGBA"
sc.objects["Studio | floor"].hide_render = True
cam = bpy.data.objects.new("Capture", bpy.data.cameras.new("Capture"))
sc.collection.objects.link(cam)
sc.camera = cam
cam.data.type = "ORTHO"
for label, angle, size in [
    ("front", 0, 1280),
    ("right", 90, 896),
    ("left", -90, 896),
    ("back", 180, 768),
    ("a", 0, 1536),
    ("b", 180, 1536),
    ("blink", 0, 768),
    ("vowel", 0, 1280),
]:
    path = out / (label + ".png")
    if path.exists():
        continue
    full = label in ("a", "b")
    if label == "blink":
        pose(blink)
    if label == "vowel":
        pose(dict(jaw_drop=0.48, lower_lip_depressor_l=0.15, lower_lip_depressor_r=0.15))
    mid = Vector((0, 0, h / 2)) if full else Vector((0, -0.02, h - 0.13))
    t = math.radians(angle)
    cam.data.ortho_scale = 2 if full else 0.42
    cam.location = mid + Vector((math.sin(t), -math.cos(t), 0)) * 4
    cam.rotation_euler = (mid - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.render.resolution_x = size // 2 if full else size
    sc.render.resolution_y = size
    sc.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
