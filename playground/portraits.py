"""Render the Playground's static reference portraits from a finished take.

Run with Blender in background mode. Only the rendered PNGs are written.
"""

import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.studio import configure


def main():
    folder, target, *angles = sys.argv[sys.argv.index("--") + 1 :]
    source = Path(bpy.data.filepath).parent
    out = Path(target).resolve()
    out.mkdir(exist_ok=True, parents=True)
    status = json.loads((source / "status.json").read_text())
    checks = json.loads((source / "checks.json").read_text())
    if (status["status"], status["stage"], checks["passed"]) != (
        "verified",
        "complete",
        True,
    ):
        raise ValueError("Use a verified HumanKit scene")
    actor = json.loads((source / "job.json").read_text())["actor"]
    meta = json.loads((Path(folder) / "info.json").read_text())
    scene = bpy.context.scene
    scene.frame_set(1)
    keys = scene.objects[actor + " | Identity"].data.shape_keys
    for key in keys.key_blocks:
        if key.name.startswith("XR | "):
            key.value = 0
    bpy.context.view_layer.update()
    if abs(meta["h"] - checks["bare_scalp_height_cm"] / 100) > 0.005:
        raise ValueError("Capture height and scene disagree")
    scene.render.engine = "CYCLES"
    configure(scene, proof=False)
    scene.cycles.samples = 128
    scene.cycles.adaptive_threshold = 0.009
    scene.cycles.adaptive_min_samples = 24
    scene.cycles.max_bounces = 8
    scene.cycles.transparent_max_bounces = 16
    scene.render.use_simplify = False
    scene.render.resolution_x = scene.render.resolution_y = 2048
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.film_transparent = False
    scene.objects["Studio | floor"].hide_render = True
    # Lighten the visible backdrop without changing the environment light.
    for node in scene.world.node_tree.nodes:
        if node.type == "MIX_RGB" and node.inputs[0].is_linked:
            node.inputs[2].default_value = (0.79, 0.825, 0.88, 1)

    camera = scene.objects["View | portrait"]
    scene.camera = camera
    camera.data.type = "PERSP"
    camera.data.sensor_fit = "HORIZONTAL"
    camera.data.sensor_width = 36
    camera.data.lens = 90
    # Same eye-relative target as the viewer in the Blender comparison.
    center = Vector((0, -0.026, meta["eye"] - 0.042))
    print(actor, scene.cycles.device, center, flush=True)
    for angle in map(int, angles or (0, 45, 90)):
        yaw = math.radians(angle)
        camera.location = center + Vector((math.sin(yaw), -math.cos(yaw), 0))
        camera.rotation_euler = (
            (center - camera.location).to_track_quat("-Z", "Y").to_euler()
        )
        scene.render.filepath = str(out / f"blender-{angle}.png")
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
