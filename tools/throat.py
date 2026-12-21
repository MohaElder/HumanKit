"""Local anterior neck relief on the joined BodyKit surface, after seam fairing."""

import numpy as np

STEPS = 4
MAX_MM = 6.0


def span(seam, collar, height):
    """Find the free central neck between the welded submental edge and crew neck."""
    # X is lateral, -Y forward, Z up. Work in metres, using the actual mounted
    # head and the dressed result instead of fixed indices or world heights.
    cut = seam[np.abs(seam[:, 0]) < 0.006 * height]
    if not len(cut):
        raise ValueError("No centreline samples at the head weld")
    mid = (seam[:, 1].min() + seam[:, 1].max()) * 0.5
    top = float(np.median(cut[cut[:, 1] < mid, 2]))
    front = collar[(np.abs(collar[:, 0]) < 0.006 * height) & (collar[:, 1] < mid)]
    if not len(front) or not np.isfinite(top):
        raise ValueError("No front neckline")
    lower = float(front[:, 2].max())
    # A very low shirt must not move the prominence down onto the chest.
    bottom = max(lower + 0.003 * height, top - 0.049 * height)
    if not 0.014 * height < top - bottom:
        raise ValueError("Not enough visible throat above the collar")
    return top, bottom, float(mid)


def ease(u):
    t = np.clip(u, 0, 1)
    return t * t * (3 - 2 * t)


def relief(points, anchors, height, lift):
    """Displacement in metres per millimetre of prominence. Lift runs from 0 to 1."""
    if not 0 <= lift <= 1:
        raise ValueError("swallow must be in [0, 1]")
    top, bottom, mid = anchors
    gap = top - bottom
    x, y, z = points.T
    out = np.zeros_like(points, dtype=np.float32)
    size = height / 1.78
    use = (z > bottom) & (z < top) & (abs(x) < 0.043 * size) & (y < mid - 0.015 * size)
    x = (x[use] / size) * 1000
    v = (z[use] - bottom) / gap
    # Keep the seam, collar, neck sides and back stationary. Fade even more
    # on short necks to avoid compressing a whole swallow into a narrow gap.
    height_mm = gap * 1000 / size
    travel = min(15.0, 0.20 * height_mm)
    fade = ease(v / 0.23) * ease((1 - v) / 0.19) * ease((43 - abs(x)) / 12)
    fade *= ease(((mid - y[use]) / size - 0.015) / 0.024) * min(1.0, height_mm / 61)
    up = (v - 0.49) * height_mm - lift * travel
    # Two gently meeting planes below a shallow notch. A long lower slope
    # blends the prominence into the throat. A sphere reads as a separate bead.
    side = np.sqrt(x * x + 3.5**2) - 3.5
    crest = up - 0.32 * side
    width = 9.7 + 2.9 * ease((up + 9) / 19)
    shield = np.exp(-side / width - 0.5 * (crest / np.where(crest > 0, 6.8, 11.8)) ** 2)
    notch = np.exp(-0.5 * ((x / 3.6) ** 2 + ((up - 8) / 4.5) ** 2))
    base = np.exp(-0.5 * ((x / 16) ** 2 + ((up + 3) / 16) ** 2))
    low = np.exp(-0.5 * ((x / 9) ** 2 + ((up + 20) / 5.4) ** 2))
    profile = 0.83 * shield - 0.14 * notch + 0.18 * base + 0.095 * low
    # A soft paired hollow keeps the plane changes legible under frontal light.
    hollow = np.exp(-0.5 * (((abs(x) - 16 - 0.14 * up) / 5.9) ** 2 + (up / 14) ** 2))
    # These oblique planes stay attached to the sides of the neck, with
    # slight tension during the lift. They do not slide up with the centre.
    plane = np.exp(-0.5 * ((abs(x) - (16 + 18 * v)) / 6.8) ** 2)
    out[use, 1] = (
        -0.001
        * fade
        * ((1 + 0.16 * lift) * profile - 0.105 * hollow + (0.14 + 0.035 * lift) * plane)
    )
    # Advect the skin around the rising cartilage as well as moving the peak.
    out[use, 2] = (
        0.00047 * lift * fade * np.exp(-0.5 * ((x / 19) ** 2 + ((up + 3) / 18) ** 2))
    )
    return out


def install(body, shirt, rig, spec):
    """Sample the smoothed mesh once and store offsets on its source vertices."""
    import bpy
    from surface_in import XYZ, attr, field

    mesh = body.data
    height = spec["height_cm"] * 0.01
    lookup = "HumanKit.throat_source"
    field(mesh, lookup, np.arange(1, len(mesh.vertices) + 1), "INT")
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    joined = body.evaluated_get(graph).data
    xyz = XYZ(joined)
    welded = attr(joined, "Adapter.selH") > 0
    anchors = span(xyz[welded], XYZ(shirt.evaluated_get(graph).data), height)
    ids = np.empty(len(xyz), dtype=np.int32)
    joined.attributes[lookup].data.foreach_get("value", ids)
    valid = (ids > 0) & ~welded
    source = ids[valid] - 1
    if len(np.unique(source)) != len(source):
        raise ValueError("Ambiguous throat vertex correspondence")
    mesh.attributes.remove(mesh.attributes[lookup])
    for name, value, limit, label in [
        (
            "larynx_mm",
            spec["larynx_mm"],
            MAX_MM,
            "Resting laryngeal prominence in millimetres",
        ),
        (
            "swallow",
            0.0,
            1.0,
            "Larynx lift. Animate 0 to 1 and back to 0 for a swallow",
        ),
    ]:
        rig[name] = float(value)
        rig.id_properties_ui(name).update(
            min=0.0, max=limit, default=float(value), description=label
        )
    # Integrate in the assembly graph, after its blur. No external handlers,
    # runtime scripts or extra mesh shells are needed when reopening the file.
    g = body.modifiers[-1].node_group
    sink = next(n for n in g.nodes if n.type == "GROUP_OUTPUT" and n.is_active_output)
    incoming = sink.inputs[0].links[0].from_socket

    def node(kind, x, y):
        n = g.nodes.new(kind)
        n.location = (x, y)
        return n

    total = None
    for i in range(STEPS + 1):
        key = "HumanKit.throat_" + str(i)
        data = np.zeros((len(mesh.vertices), 3), "f")
        data[source] = relief(xyz[valid], anchors, height, i / STEPS)
        if data[:, 1].min() > -0.00025:
            raise ValueError("Insufficient anterior neck samples")
        field(mesh, key, data, "FLOAT_VECTOR")
        read = node("GeometryNodeInputNamedAttribute", 1470, -80 - 225 * i)
        read.data_type = "FLOAT_VECTOR"
        read.inputs["Name"].default_value = key
        term = node("ShaderNodeVectorMath", 1710, -80 - 225 * i)
        term.operation = "SCALE"
        g.links.new(read.outputs["Attribute"], term.inputs[0])
        driver = term.inputs["Scale"].driver_add("default_value").driver
        driver.type = "SCRIPTED"
        for name in ("larynx_mm", "swallow"):
            var = driver.variables.new()
            var.type = "SINGLE_PROP"
            var.name = name
            var.targets[0].id = rig
            var.targets[0].data_path = '["' + name + '"]'
        driver.expression = f"min({MAX_MM},max(0,larynx_mm))*max(0,1-abs(min(1,max(0,swallow))*{STEPS}-{i}))"
        if total is None:
            total = term.outputs[0]
        else:
            add = node("ShaderNodeVectorMath", 1820 + 190 * i, -50 - 140 * i)
            add.operation = "ADD"
            g.links.new(total, add.inputs[0])
            g.links.new(term.outputs[0], add.inputs[1])
            total = add.outputs[0]
    move = node("GeometryNodeSetPosition", 2850, 350)
    move.label = "Throat • prominence and lift"
    sink.location = (3090, 350)
    g.links.new(incoming, move.inputs["Geometry"])
    g.links.new(total, move.inputs["Offset"])
    g.links.new(move.outputs[0], sink.inputs[0])
    # A reusable study take. Leave the cast neutral and its timeline free.
    for frame, value in [
        (1, 0.0),
        (6, 0.0),
        (9, 0.12),
        (14, 0.91),
        (17, 1.0),
        (20, 0.94),
        (25, 0.46),
        (31, 0.065),
        (36, 0.0),
        (42, 0.0),
    ]:
        rig["swallow"] = value
        rig.keyframe_insert(data_path='["swallow"]', frame=frame)
    action = rig.animation_data.action
    action.name = "HumanKit | Swallow"
    action.use_fake_user = True
    rig.animation_data.action = None
    rig["swallow"] = 0.0
    rig.update_tag()
    print("Throat anchors", anchors, flush=True)
