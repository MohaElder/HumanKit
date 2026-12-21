"""Keep the editable GNM rig and its groom, and weld the evaluated skin to the MHR body."""

import bpy, sys, json, numpy as np
from pathlib import Path
from mathutils import Matrix

here = Path.cwd()
job = json.loads(Path("job.json").read_text())
sys.path.insert(0, job["palmlab"])
from nodes import graphics, mark, attr, XYZ, field
from wardrobe import fabric

sys.path.insert(0, str(Path(__file__).resolve().parent))
import skin as gallery
import mount
from mesh_helpers import colors, studio, preserve_coordinates

s = bpy.context.scene
who = job["actor"]
a = dict(np.load("joint.npz"))
cfg = job["body"]
if "head_width" in cfg or "head_length" in cfg:
    mount.adapt(a, np.load("face.npz"), cfg)
head = s.objects[who + " | Identity"]
assert not Path("Person.blend").exists()
for obj in list(s.objects):
    if obj.type in {"LIGHT", "CAMERA"}:
        bpy.data.objects.remove(obj, do_unlink=True)
collection = bpy.data.collections.new("HumanKit | Body and wardrobe")
s.collection.children.link(collection)


def make(name, mesh=None):
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    return obj


rig = make("HumanKit | Controls")
rig.empty_display_type = "CIRCLE"
rig.empty_display_size = 0.33
root = make(who + " | Head mount")
root.empty_display_size = 0.038
for obj in list(s.objects):
    if obj.type in {"MESH", "CURVES"} and not obj.parent:
        obj.parent = root
root.parent = rig
root.scale = (float(a["scale"]),) * 3
root.rotation_mode = "QUATERNION"
root.rotation_quaternion = Matrix(a["rot"][0]).to_quaternion()
root.location = a["root"][0]
root.lock_rotation = (True,) * 3
root.lock_location = (True,) * 3
root.lock_scale = (True,) * 3
assert 0.7 < a["scale"] < 1.35
me = mark(head)
saved = np.load("face.npz")
assert np.allclose(XYZ(me), saved["V"], atol=1e-7)
ring = a["upper"]
assert np.allclose(
    a["V"][0, ring],
    (saved["V"][a["hi"]] * float(a["scale"])) @ a["rot"][0].T + a["root"][0],
    atol=1e-6,
)
p = XYZ(head.data)
h = attr(head.data, "Adapter.height")


def smooth(t):
    u = np.clip(t, 0, 1)
    return u * u * (3 - 2 * u)


field(head.data, "Adapter.throat", smooth((0.024 - h) / 0.018))
field(head.data, "Adapter.edge", (abs(h) < 0.021).astype(float))
field(head.data, "Adapter.skin", p * float(a["scale"]), "FLOAT_VECTOR")
field(head.data, "HumanKit.rest", (p - p.min(0)) / np.ptp(p, axis=0), "FLOAT_VECTOR")
preserve_coordinates(head)
head.hide_render = True
head.hide_set(True)
shape_names = ("shoulders", "waist", "hips")
for label in shape_names:
    rig[label] = float(cfg[label])
    rig.id_properties_ui(label).update(
        min=-1.0,
        max=1.0,
        default=0.0,
        description="Relative body and fitted wardrobe adjustment",
    )


def surface(name, d, mat):
    mesh = bpy.data.meshes.new(name)
    obj = make(who + " | " + name, mesh)
    obj.parent = rig
    mesh.from_pydata(d["V"][0].tolist(), [], d["F"].tolist())
    mesh.update()
    mesh.polygons.foreach_set("use_smooth", np.ones(len(mesh.polygons), bool))
    mesh.materials.append(mat)
    obj.shape_key_add(name="Basis", from_mix=False)
    for name, co in zip(shape_names, d["V"][1:]):
        key = obj.shape_key_add(name=name, from_mix=False)
        key.slider_min = -1
        key.slider_max = 1
        key.data.foreach_set("co", np.ascontiguousarray(co, "f").ravel())
        driver = key.driver_add("value").driver
        driver.type = "AVERAGE"
        v = driver.variables.new()
        v.type = "SINGLE_PROP"
        v.targets[0].id = rig
        v.targets[0].data_path = '["' + name + '"]'
    return obj, mesh


proxy = next(
    n
    for n in head.data.materials[0].node_tree.nodes
    if n.type == "BSDF_PRINCIPLED" and n.label == "Lower neck"
)
rgb = job.get("skin_linear", list(proxy.inputs["Base Color"].default_value[:3]))
skin = bpy.data.materials.new(who + " | Skin")
skin.use_nodes = True
skin.diffuse_color = (*rgb, 1.0)
body, mesh = surface("Body", a, skin)
n = len(mesh.vertices)
idx = np.zeros(n, int)
idx[ring] = a["hi"]
sel = np.zeros(n)
sel[ring] = 1
field(mesh, "Adapter.H", idx, "INT")
field(mesh, "Adapter.selH", sel)
field(mesh, "Adapter.edge", sel)
field(mesh, "Adapter.throat", smooth((a["fac"] + 0.045) / 0.62))
field(mesh, "Adapter.skin", (a["V"][0] - a["root"][0]) @ a["rot"][0], "FLOAT_VECTOR")
raw = np.load("body.npz")["raw"]
omit = np.zeros(n)
# The covered ankle is continued by the V38 toe mesh.
omit[: len(a["raw"])] = (np.load("covered.npy") | (raw[:, 1] < 19.5))[a["raw"]]
field(mesh, "Adapter.omit", omit)
field(mesh, "HumanKit.bridge", a["fac"])
field(mesh, "BodyKit.index", np.r_[a["raw"], np.repeat(-1, n - len(a["raw"]))], "INT")
g = np.load("gallery.npz")
upper, lower, ctrl, group = gallery.resources(rig, rgb, job.get("surface", {}))
gallery.neck_shader(head, body, upper, ctrl)
gallery.regions(head, body, a, g, ctrl)
gallery.feet(job, rig, g, lower, ctrl)
graphics(body, head)
for layer in ["Knit", "Chino"]:
    d = dict(np.load(layer + ".npz"))
    color = colors(job["wardrobe"][layer.lower()])
    fabric_mat = fabric(layer, color, who)
    if layer == "Knit":
        if "shoulder_drop" in cfg:
            mount.crew_neck(d, a)
        for node in fabric_mat.node_tree.nodes:
            if (
                node.type == "MIX_RGB"
                and not node.inputs[2].is_linked
                and np.allclose(node.inputs[2].default_value[:3], [0.84, 0.31, 0.136])
            ):
                node.inputs[2].default_value = (
                    *np.minimum(np.array(color) * 1.45 + 0.006, 1),
                    1,
                )
    ob, me = surface(layer, d, fabric_mat)
    field(me, "Cut distance", d["d"], "FLOAT_VECTOR")
    field(me, "Pattern rest", d["rest"], "FLOAT_VECTOR")
    field(me, "BodyKit.index", d["ids"], "INT")
    sub = ob.modifiers.new("Smooth weave", "SUBSURF")
    sub.levels = sub.render_levels = 1
    wall = ob.modifiers.new("Fabric thickness", "SOLIDIFY")
    wall.thickness = 0.0028
    wall.offset = 0
    rim = ob.modifiers.new("Foldover", "BEVEL")
    rim.width = 0.00092
    rim.segments = 2
    rim.angle_limit = 1.04
if "larynx_mm" in cfg:
    from throat import install

    install(body, s.objects[who + " | Knit"], rig, cfg)
s.frame_set(1)
gallery.fuzz(body, rig, group, int(job["sha256"][:8], 16))
s.unit_settings.system = "METRIC"
studio(s, rig, float(cfg["height_cm"]) * 0.01, a["root"][0])
s["HumanKit.source"] = job["sha256"]
s["HumanKit.neck_samples"] = len(ring)
s["HumanKit.skin"] = list(rgb)
bpy.data.texts.new("MHR LICENSE").write(
    (Path(job["palmlab"]) / "MHR-LICENSE.txt").read_text()
)
bpy.data.texts.new("HumanKit | Inputs.json").write(
    json.dumps(
        {k: v for k, v in job.items() if k not in ["palmlab", "mhr", "head"]}, indent=2
    )
)
bpy.data.texts.new("HumanKit | Read me").write(
    f"""Local fitting. FaceKit GNM v4 and BodyKit MHR 1.2.2 LOD 0. MHR data and GNM data adapted for a custom identity, static pose, clothing, live seam and shading. See GNM LICENSE and MHR LICENSE.
Use 36 | Surface for V38 skin, hand, foot and vellus properties. Feet are fitted beneath the trousers. Use HumanKit | Controls custom properties for shoulders, waist and hips. Keep knit and chino visible. The skin coverage mask depends on the outfit.
{head.name} is deliberately hidden. The Body geometry nodes sample it, joining the live face to the torso. Keep its render visibility off. Its shape keys accept the six FaceKit actions. The body pose is static.
The file includes packed reference images. Keep local."""
)
if "larynx_mm" in cfg:
    bpy.data.texts["HumanKit | Read me"].write(
        "\nOn HumanKit | Controls, larynx_mm sets the resting prominence (0 to 6 mm). "
        "Keyframe swallow from 0 to 1 and back to 0 for one lift and release. "
        "Or select HumanKit | Swallow in the Action Editor for this control object (42 frames at 24 fps)."
    )
bpy.ops.object.select_all(action="DESELECT")
rig.select_set(True)
bpy.context.view_layer.objects.active = rig
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type == "VIEW_3D":
            space = area.spaces.active
            space.region_3d.view_perspective = "CAMERA"
            space.region_3d.view_camera_zoom = 0
            space.overlay.show_overlays = False
            space.shading.color_type = "MATERIAL"
            space.shading.type = "SOLID"
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(here / "Person.blend"), compress=True)
