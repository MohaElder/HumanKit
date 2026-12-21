"""Adapt the V38 Gallery shading model to the current BodyKit and FaceKit surfaces."""

from pathlib import Path
import numpy as np
import bpy
from surface_in import field, XYZ, attr


def smooth(x, start, end):
    v = np.clip((x - start) / (end - start), 0.0, 1.0)
    return v * v * (3 - 2 * v)


def vector(mesh, name, v):
    field(mesh, name, v, "FLOAT_VECTOR")


def resources(rig, rgb, settings):
    D = bpy.data
    with D.libraries.load(str(Path("GallerySkin.blend").resolve()), link=False) as (
        lib,
        dst,
    ):
        assert set(lib.objects) == {"36 | Surface"}, lib.objects
        dst.materials = ["36 | Gallery", "36 | 37 | Leg and knit"]
        dst.objects = ["36 | Surface"]
        dst.node_groups = ["HumanKit | Vellus binding"]
    ctrl = dst.objects[0]
    rig.users_collection[0].objects.link(ctrl)
    ctrl.parent = rig
    ctrl.hide_set(False)
    ctrl.hide_viewport = False
    ctrl.hide_select = False
    ctrl.empty_display_type = "PLAIN_AXES"
    ctrl.empty_display_size = 0.05
    ctrl.location.z = 0.60
    # RGB controls are scene-linear multipliers. Keep the Gallery graph's
    # palm, nail and sole protection while matching the incoming neck.
    tone = np.clip(np.array(rgb) / [0.431, 0.210, 0.139], 0.08, 1.95)
    for key, k in zip(["Skin R", "Skin G", "Skin B"], tone):
        ctrl[key] = float(k)
    active = {
        "Grain",
        "Warmth",
        "Freckles",
        "Roughness",
        "Scatter",
        "Nails",
        "Vellus",
        "Hand relief",
        "Foot relief",
        "Skin R",
        "Skin G",
        "Skin B",
    }
    for k in list(ctrl.keys()):
        if k not in active:
            del ctrl[k]
    for k, v in {"Roughness": 0.58, **settings}.items():
        ctrl[k] = float(v)
    upper, lower = dst.materials
    lower.name = "HumanKit | Gallery feet"
    return upper, lower, ctrl, dst.node_groups[0]


def neck_shader(head, body, mat, ctrl):
    # Embed the actual V38 upper shader as one group shared across the weld.
    # Only the dedicated lower-neck socket on the portrait is replaced.
    t = mat.node_tree
    group = bpy.data.node_groups.new("HumanKit | Gallery dermis", "ShaderNodeTree")
    group.interface.new_socket(
        name="Skin", in_out="OUTPUT", socket_type="NodeSocketShader"
    )
    nodes = {}
    for n in t.nodes:
        if n.type == "OUTPUT_MATERIAL":
            continue
        m = group.nodes.new(n.bl_idname)
        m.name = n.name
        m.label = n.label
        m.location = n.location
        m.width = n.width
        for key in [
            "data_type",
            "operation",
            "interpolation_type",
            "attribute_type",
            "attribute_name",
            "noise_dimensions",
            "voronoi_dimensions",
            "noise_type",
            "feature",
            "distance",
            "normalize",
            "blend_type",
            "use_clamp",
            "clamp",
            "invert",
            "subsurface_method",
        ]:
            if hasattr(n, key) and not n.is_property_readonly(key):
                setattr(m, key, getattr(n, key))
        for src, dst in zip(n.inputs, m.inputs):
            if hasattr(src, "default_value") and hasattr(dst, "default_value"):
                dst.default_value = src.default_value
        if n.type == "VALUE":
            m.outputs[0].default_value = n.outputs[0].default_value
        nodes[n] = m
    out = group.nodes.new("NodeGroupOutput")
    out.location = (840, 480)
    for link in t.links:
        if not link.is_valid:
            continue
        a, b = link.from_node, link.to_node
        start = nodes[a].outputs[list(a.outputs).index(link.from_socket)]
        end = (
            out.inputs[0]
            if b.type == "OUTPUT_MATERIAL"
            else nodes[b].inputs[list(b.inputs).index(link.to_socket)]
        )
        group.links.new(start, end)
    for fc in t.animation_data.drivers:
        source = fc.driver.variables[0].targets[0]
        assert source.id == ctrl
        d = group.driver_add(fc.data_path).driver
        d.type = "AVERAGE"
        v = d.variables.new()
        v.type = "SINGLE_PROP"
        v.targets[0].id = ctrl
        v.targets[0].data_path = source.data_path
    assert len(group.animation_data.drivers) == 9

    def instance(tree, target):
        g = tree.nodes.new("ShaderNodeGroup")
        g.node_tree = group
        g.location = target.node.location.x - 255, target.node.location.y - 240
        tree.links.new(g.outputs[0], target)

    b = body.data.materials[0].node_tree
    instance(b, b.nodes["Material Output"].inputs[0])
    face = head.data.materials[0].node_tree
    proxy = next(
        n for n in face.nodes if n.type == "BSDF_PRINCIPLED" and n.label == "Lower neck"
    )
    mix = proxy.outputs[0].links[0].to_node
    assert mix.type == "MIX_SHADER"
    instance(face, mix.inputs[2])
    old = mix.inputs[0].links[0].from_socket
    h = face.nodes.new("ShaderNodeAttribute")
    h.attribute_name = "Adapter.height"
    ramp = face.nodes.new("ShaderNodeMapRange")
    ramp.interpolation_type = "SMOOTHSTEP"
    ramp.inputs[1].default_value = 0.035
    ramp.inputs[2].default_value = 0.004
    gate = face.nodes.new("ShaderNodeMath")
    gate.operation = "MAXIMUM"
    h.location = (-230, 782)
    ramp.location = (0, 810)
    gate.location = (237, 772)
    face.links.new(h.outputs["Fac"], ramp.inputs[0])
    face.links.new(ramp.outputs[0], gate.inputs[0])
    face.links.new(old, gate.inputs[1])
    face.links.new(gate.outputs[0], mix.inputs[0])
    mat.use_fake_user = False
    bpy.data.materials.remove(mat)


def relief(obj, ctrl, channel, values):
    mesh = obj.data
    normals = np.empty((len(mesh.vertices), 3), "f")
    mesh.vertices.foreach_get("normal", normals.ravel())
    k = obj.shape_key_add(name=channel, from_mix=False)
    k.slider_max = 1.7
    k.data.foreach_set(
        "co", np.ascontiguousarray(XYZ(mesh) + values[:, None] * normals, "f").ravel()
    )
    d = k.driver_add("value").driver
    d.type = "AVERAGE"
    var = d.variables.new()
    var.type = "SINGLE_PROP"
    var.targets[0].id = ctrl
    var.targets[0].data_path = '["' + channel + '"]'


def regions(head, body, a, g, ctrl):
    b = np.load("body.npz")
    mesh = body.data
    raw = b["raw"]
    faces = b["faces"]
    mask = (raw[:, 1] > 90) & (raw[:, 1] < 150.6)
    body35 = np.unique(faces[mask[faces].all(1)])
    assert len(body35) == len(g["upper_rest"]) == 34959
    rev = np.full(len(raw), -1, int)
    rev[a["raw"]] = np.arange(len(a["raw"]))
    idx = rev[body35[g["upper_ids"]]]
    take = idx >= 0
    to = idx[take]
    n = len(mesh.vertices)
    rest = a["V"][0].copy()
    rr = g["upper_rest"][g["upper_ids"][take]]
    # Keep the original coordinates in the hands and arms. Transition to
    # the fitted body's neutral coordinates before the neck connector.
    fade = smooth(abs(rr[:, 0]), 0.105, 0.235) * smooth(rr[:, 2], 0.92, 1.09)
    rest[to] += (rr - rest[to]) * fade[:, None]
    vector(mesh, "skin_rest", rest)
    p = XYZ(head.data)
    vector(head.data, "skin_rest", (p * a["scale"]) @ a["rot"][0].T + a["root"][0])
    for label in ("tone", "sheen", "trace", "fine", "palm"):
        pack = np.zeros((n, 3), "f")
        pack[to] = g[label][take]
        vector(mesh, "36." + label, pack)
        if label == "palm":
            relief(body, ctrl, "Hand relief", pack[:, 0])
    field(mesh, "36.bend", np.full(n, 0.12))
    field(mesh, "36.fold", np.full(n, 0.94))
    ax = abs(rest[:, 0])
    density = smooth(ax, 0.235, 0.34) * smooth(ax, 0.574, 0.505)
    density[len(a["raw"]) :] = 0
    field(mesh, "HumanKit.fuzz", density)
    body["Gallery region matches"] = len(to)
    assert (
        mesh.attributes["36.sheen"] and np.count_nonzero(g["sheen"][take, 1] > 0.2) > 50
    )


def fit_ankle(points, leg, scale):
    """Match the Gallery ankle to the calf under the hem. Leave soles and toes intact."""
    heights = np.linspace(0.09, 0.196, 12) * scale

    def envelope(surface):
        centers, radii = [], []
        for z in heights:
            ring = surface[abs(surface[:, 2] - z) < 0.009 * scale, :2]
            lo, hi = ring.min(0), ring.max(0)
            centers.append((lo + hi) * 0.5)
            radii.append((hi - lo) * 0.5)

        def interpolate(values):
            return np.column_stack(
                [np.interp(points[:, 2], heights, col) for col in np.array(values).T]
            )

        return interpolate(centers), interpolate(radii)

    src, r = envelope(points)
    dst, radius = envelope(leg)
    fitted = dst + (points[:, :2] - src) * 0.94 * radius / np.maximum(r, 0.001)
    blend = smooth(points[:, 2] / scale, 0.083, 0.131)
    return points[:, :2] + (fitted - points[:, :2]) * blend[:, None]


def feet(job, rig, g, mat, ctrl):
    # V38 has its own connected toes and nail topology. Fit the ankles under
    # the existing trousers without ever assigning toe masks to MHR indices.
    rest = g["lower_rest"]
    f = g["lower_tri"]
    ix, F = np.unique(f[(rest[f, 2] < 0.199).all(1)], return_inverse=True)
    F = F.reshape(-1, 3)
    foot = rest[ix].copy()
    mhr = np.load("body.npz")["v"][0]
    scale = job["body"]["height_cm"] / 181.0
    for sg in (-1, 1):
        side = foot[:, 0] * sg > 0
        anchor = side & (abs(foot[:, 2] - 0.114) < 0.012)
        source = foot[anchor, :2].mean(0)
        target = (mhr[:, 0] * sg > 0) & (abs(mhr[:, 2] - 0.114 * scale) < 0.012 * scale)
        xyz = mhr[target, :2]
        dst = (xyz.min(0) + xyz.max(0)) * 0.5
        foot[side, :2] = (foot[side, :2] - source) * scale + dst
        foot[side, 2] = (foot[side, 2] - foot[side, 2].min()) * scale + 0.0002
        if "identity" in job["body"]:
            foot[side, :2] = fit_ankle(foot[side], mhr[mhr[:, 0] * sg > 0], scale)
    me = bpy.data.meshes.new("Gallery | Forefoot")
    ob = bpy.data.objects.new(job["actor"] + " | Feet", me)
    rig.users_collection[0].objects.link(ob)
    ob.parent = rig
    me.from_pydata(foot.tolist(), [], F.tolist())
    me.update()
    me.polygons.foreach_set("use_smooth", np.ones(len(F), bool))
    me.materials.append(mat)
    vector(me, "skin_rest", rest[ix])
    for k in ("toes", "patella"):
        vector(me, "36." + k, g[k][ix])
    field(me, "36.flush", g["flush"][ix])
    ob.shape_key_add(name="Basis", from_mix=False)
    relief(ob, ctrl, "Foot relief", g["emboss"][ix, 0] * 0.001)
    md = ob.modifiers.new("Toe webs", "SUBSURF")
    md.levels = md.render_levels = 1
    bpy.context.view_layer.update()
    ob.location.z = (
        0.0002
        - XYZ(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data)[:, 2].min()
    )


def fuzz(body, rig, group, seed):
    """Use the Gallery's barycentric vellus node group with fresh arm roots."""
    bpy.context.view_layer.update()
    m = body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    density = attr(m, "HumanKit.fuzz")
    tris = np.empty((len(m.loop_triangles), 3), "i")
    m.loop_triangles.foreach_get("vertices", tris.ravel())
    tris = tris[(density[tris] > 0.01).all(1)]
    pos = XYZ(m)
    u, v, w = pos[tris].transpose(1, 0, 2)
    area = np.linalg.norm(np.cross(v - u, w - u), axis=1) / 2
    weights = area * density[tris].mean(1)
    rng = np.random.default_rng(seed)
    count = round(weights.sum() * 34000)
    assert count > 100
    ids = rng.choice(len(tris), count, p=weights / weights.sum())
    tri = tris[ids]
    A, B, C = pos[tri].transpose(1, 0, 2)
    normals = np.cross(B - A, C - A)
    normals /= np.linalg.norm(normals, axis=1)[:, None]
    tangent = np.tile([0.0, -0.13, -1.0], (count, 1)) + rng.normal(0, 0.26, (count, 3))
    tangent -= normals * (normals * tangent).sum(1)[:, None]
    tangent /= np.linalg.norm(tangent, axis=1)[:, None]
    length = rng.uniform(0.0018, 0.0058, (count, 1))
    v = np.linalg.solve(
        np.stack([B - A, C - A, normals], 2), (length * tangent)[:, :, None]
    )[:, :, 0]
    t = np.linspace(0, 1, 4)[None, :]
    step = np.column_stack((-v[:, 0] - v[:, 1], v[:, :2]))
    bary = (
        rng.dirichlet([1.0, 1.0, 1.0], count)[:, None, :]
        + step[:, None, :] * t[:, :, None]
    )
    rise = length * (0.45 * t - 0.24 * t * t) - 0.000022 * (1 - t)
    thickness = rng.uniform(0.000022, 0.000043, (count, 1)) * (1 - 0.92 * t)
    mask = np.stack((rise, thickness, np.broadcast_to(t, rise.shape)), 2)
    X = (pos[tri][:, None, :, :] * bary[:, :, :, None]).sum(2) + normals[
        :, None, :
    ] * rise[:, :, None]
    seg = np.arange(4 * count).reshape(-1, 4)
    edges = np.stack([seg[:, :3], seg[:, 1:]], 2).reshape(-1, 2)
    me = bpy.data.meshes.new("Gallery | Arm follicles")
    me.from_pydata(X.reshape(-1, 3).tolist(), edges.tolist(), [])
    me.update()
    ob = bpy.data.objects.new("HumanKit | Arm vellus", me)
    rig.users_collection[0].objects.link(ob)
    ob.parent = rig
    vector(me, "36.corners", np.repeat(tri, 4, axis=0))
    vector(me, "36.bary", bary.reshape(-1, 3))
    vector(me, "36.fibre", mask.reshape(-1, 3))
    node = next(n for n in group.nodes if n.bl_idname == "GeometryNodeObjectInfo")
    node.inputs["Object"].default_value = body
    ob.modifiers.new("Gallery | Vellus", "NODES").node_group = group
    ob["strands"] = count
