"""Export only the materials, control ranges and anatomical data from Gallery V38."""

from pathlib import Path
import bpy, numpy as np

D = bpy.data


def attr(m, key):
    x = m.attributes[key]
    vec = x.data_type == "FLOAT_VECTOR"
    v = np.empty(
        (len(x.data), 3 if vec else 1), dtype="i" if x.data_type == "INT" else "f"
    )
    x.data.foreach_get("vector" if vec else "value", v.ravel())
    return v if vec else v[:, 0]


ctrl = D.objects["36 | Surface"]
m = D.objects["35 | Neck topology"].data
ids = attr(m, "35a")
good = attr(m, "35w") == 0
upper = D.objects["35 | Body"].data
assert len(upper.vertices) == 34959 and len(np.unique(ids[good])) == good.sum()
rest = attr(upper, "skin_rest")
assert np.allclose(rest[ids[good]], attr(m, "skin_rest")[good])
data = {"upper_ids": ids[good], "upper_rest": rest}
for k in ["tone", "sheen", "trace", "fine", "palm"]:
    data[k] = attr(m, "36." + k)[good]
    print(k, data[k].min(0), data[k].max(0))
leg = D.objects["37 | Lower"].data
data["lower_rest"] = attr(leg, "skin_rest")
data["lower_tri"] = np.asarray([f.vertices[:] for f in leg.loop_triangles], int)
for k in ["toes", "patella", "flush", "emboss"]:
    data[k] = attr(leg, "36." + k)
    print(k, data[k].min(0), data[k].max(0))
print("fields", len(ids[good]), len(rest), len(data["lower_rest"]))
np.savez("gallery.npz", **data)
mat = D.materials["36 | Gallery"]
lower = D.materials["36 | 37 | Leg and knit"]
# Isolate skin from the original head and garment branches. Keep every
# connected shading node, including driven RGB and nail masks.
for m, name in [(mat, "36 | Epidermis"), (lower, "Principled BSDF")]:
    t = m.node_tree
    output = t.nodes["Material Output"]
    t.links.new(t.nodes[name].outputs[0], output.inputs[0])
    keep = set()

    def visit(n):
        if n in keep:
            return
        keep.add(n)
        for s in n.inputs:
            for link in s.links:
                visit(link.from_node)

    visit(output)
    for d in list(t.animation_data.drivers):
        if not any(d.data_path.startswith(n.path_from_id() + ".") for n in keep):
            t.driver_remove(d.data_path)
    for node in list(t.nodes):
        if node not in keep:
            t.nodes.remove(node)
    print("material", m.name, len(t.nodes), set(n.type for n in t.nodes))
hair = D.objects["36 | Vellus · Arms and torso"]
group = next(md.node_group for md in hair.modifiers if md.type == "NODES")
for n in group.nodes:
    if n.type == "OBJECT_INFO":
        n.inputs["Object"].default_value = None
        print("hair input", n.name)
    if n.type == "INPUT_ATTRIBUTE" or n.bl_idname == "GeometryNodeInputNamedAttribute":
        print("reads", n.inputs["Name"].default_value)
group.name = "HumanKit | Vellus binding"
print(
    "hair",
    group.name,
    len(group.nodes),
    [(n.bl_idname, n.label) for n in group.nodes if "Object" in n.bl_idname],
)
print("control", ctrl.parent, ctrl.animation_data, ctrl.keys())
for n in group.nodes:
    if n.bl_idname == "GeometryNodeObjectInfo":
        n.inputs["Object"].default_value = None
assert ctrl.parent is None and not ctrl.animation_data
bpy.data.libraries.write(
    str(Path("GallerySkin.blend").resolve()),
    {mat, lower, ctrl, group},
    fake_user=True,
    compress=True,
)
