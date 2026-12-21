"""A consistent full-length studio with cameras for proportions and the collar."""

import bpy
import math
import numpy as np
from mathutils import Vector


def colors(hexcode):
    rgb = [x / 255 for x in bytes.fromhex(hexcode[1:])]
    return [((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in rgb]


def studio(sc, rig, height, center):
    d = bpy.data
    coll = d.collections.new("HumanKit | Studio")
    sc.collection.children.link(coll)

    def place(name, data, location, focus=None):
        o = d.objects.new(name, data)
        coll.objects.link(o)
        o.location = location
        if focus is not None:
            o.rotation_euler = (
                (Vector(focus) - o.location).to_track_quat("-Z", "Y").to_euler()
            )
        return o

    def camera(name, aim, angle, span, lens=None):
        c = d.cameras.new(name)
        if lens:
            c.type = "PERSP"
            c.lens = lens
            radius = span * lens / 36
        else:
            c.type = "ORTHO"
            c.ortho_scale = span
            radius = 4
        theta = math.radians(angle)
        pos = Vector(aim) + Vector(
            (radius * math.sin(theta), -radius * math.cos(theta), 0)
        )
        if lens:
            pos.z += 0.065
        else:
            pos.z += 0.33
        return place("View | " + name, c, pos, aim)

    for name, angle in [
        ("front", 0),
        ("side", 90),
        ("back", 180),
        ("three-quarter", 32),
    ]:
        cam = camera(name, (0, -0.017, height * 0.518), angle, height * 1.14)
        if name == "front":
            sc.camera = cam
    for name, angle in [("portrait", 25), ("collar", 76), ("nape", 156)]:
        camera(
            name,
            (0, center[1] - 0.008, center[2] - 0.062),
            angle,
            0.483 if name == "portrait" else 0.422,
            96,
        )
    j = np.load("take.npz")["j"][0]
    camera("hand", j[42] + np.array([0.004, -0.013, -0.055]), -68, 0.318, 96)
    camera("feet", (0, -0.02, 0.094), -25, 0.59, 80)

    def lamp(key, loc, energy, width, tint, target, depth):
        data = d.lights.new(key, "AREA")
        data.energy = energy
        data.shape = "RECTANGLE"
        data.size = width
        data.size_y = depth
        data.color = tint
        place(key, data, loc, target)

    lamp(
        "Softbox | key",
        (-1.42, -2.12, 2.62),
        68,
        1.68,
        (1, 0.953, 0.921),
        (0, 0, 1.26),
        2.0,
    )
    lamp(
        "Softbox | fill", (1.65, -1.9, 1.54), 40, 1.82, (0.82, 0.91, 1), (0, 0, 1.1), 2
    )
    lamp(
        "Softbox | rim",
        (1.25, 0.9, 2.38),
        24,
        1.20,
        (1, 0.96, 0.92),
        (0, 0, 1.42),
        1.85,
    )
    lamp("Softbox | catch", (-0.35, -1.2, 1.99), 2, 0.48, (1, 1, 1), (0, 0, 1.66), 0.24)
    world = d.worlds.new("Pale studio")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = (0.74, 0.79, 0.87, 1)
    bg.inputs[1].default_value = 0.36
    sc.world = world
    floor = d.meshes.new("Floor")
    floor.from_pydata(
        [
            (-50, -50, -0.0004),
            (50, -50, -0.0004),
            (50, 50, -0.0004),
            (-50, 50, -0.0004),
        ],
        [],
        [(0, 1, 2, 3)],
    )
    mat = d.materials.new("Studio | matte white")
    mat.use_nodes = True
    surf = mat.node_tree.nodes["Principled BSDF"]
    surf.inputs["Base Color"].default_value = (0.37, 0.39, 0.42, 1)
    surf.inputs["Roughness"].default_value = 0.94
    # Fade the distant studio floor into the camera background without a horizon.
    t = mat.node_tree
    geo = t.nodes.new("ShaderNodeNewGeometry")
    length = t.nodes.new("ShaderNodeVectorMath")
    length.operation = "LENGTH"
    t.links.new(geo.outputs["Position"], length.inputs[0])
    fade = t.nodes.new("ShaderNodeMapRange")
    fade.interpolation_type = "SMOOTHSTEP"
    fade.inputs[1].default_value = 0.5
    fade.inputs[2].default_value = 4.6
    t.links.new(length.outputs["Value"], fade.inputs[0])
    view = t.nodes.new("ShaderNodeLightPath")
    weight = t.nodes.new("ShaderNodeMath")
    weight.operation = "MULTIPLY"
    t.links.new(view.outputs["Is Camera Ray"], weight.inputs[0])
    t.links.new(fade.outputs[0], weight.inputs[1])
    back = t.nodes.new("ShaderNodeEmission")
    back.inputs[0].default_value = (0.489, 0.524, 0.556, 1)
    blend = t.nodes.new("ShaderNodeMixShader")
    t.links.new(weight.outputs[0], blend.inputs[0])
    t.links.new(surf.outputs[0], blend.inputs[1])
    t.links.new(back.outputs[0], blend.inputs[2])
    t.links.new(blend.outputs[0], t.nodes["Material Output"].inputs[0])
    floor.materials.append(mat)
    place("Studio | floor", floor, (0, 0, 0))
    # Camera rays see a consistent light grey. The world light stays independent.
    bg.inputs[0].default_value = (0.73, 0.78, 0.86, 1)
    nt = world.node_tree
    path = nt.nodes.new("ShaderNodeLightPath")
    mix = nt.nodes.new("ShaderNodeMixRGB")
    mix.inputs[1].default_value = (0.18, 0.20, 0.23, 1)
    mix.inputs[2].default_value = (0.489, 0.524, 0.556, 1)
    nt.links.new(path.outputs["Is Camera Ray"], mix.inputs[0])
    nt.links.new(mix.outputs[0], bg.inputs[0])
    bg.inputs[1].default_value = 1
    sc.use_nodes = False
    sc.render.use_compositing = False
    sc.render.film_transparent = False
    sc.render.resolution_percentage = 100
    sc.render.resolution_x = 960
    sc.render.resolution_y = 1440
    sc.render.filepath = "//full.png"
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 64
    sc.cycles.use_denoising = True
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    sc.view_settings.exposure = 0
    sc.view_settings.gamma = 1.0


def preserve_coordinates(head):
    """GN join drops the active UV flag and changes the generated bounding box."""
    visited = set()

    def freeze(tree):
        if tree in visited:
            return
        visited.add(tree)
        for node in list(tree.nodes):
            if node.type == "GROUP" and node.node_tree:
                freeze(node.node_tree)
            if node.type != "TEX_COORD":
                continue
            for channel, uvname in [
                ("UV", "Portrait"),
                ("Object", None),
                ("Generated", "Generated"),
            ]:
                links = list(node.outputs[channel].links)
                if not links:
                    continue
                if channel == "UV":
                    n = tree.nodes.new("ShaderNodeUVMap")
                    n.uv_map = uvname
                else:
                    n = tree.nodes.new("ShaderNodeAttribute")
                    n.attribute_name = (
                        "Adapter.local" if channel == "Object" else "HumanKit.rest"
                    )
                n.location = (node.location.x - 210, node.location.y - 285)
                for link in links:
                    tree.links.new(n.outputs[0], link.to_socket)

    freeze(head.data.materials[0].node_tree)
