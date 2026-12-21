"""Render fixed-camera Cycles views of a throat-enabled Person.blend."""

import argparse
import math
from pathlib import Path
import sys
import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from studio import configure


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--motion", action="store_true")
    p.add_argument("--proof", action="store_true")
    args = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    scene = bpy.context.scene
    rig = scene.objects["HumanKit | Controls"]
    mm = rig["larynx_mm"]
    if not mm > 0:
        raise ValueError("Select a character with a positive body.larynx_mm")
    configure(scene, args.proof)
    scene.render.image_settings.file_format = "PNG"
    scene.render.resolution_percentage = 100
    scene.cycles.samples = 12 if args.proof else (20 if args.motion else 48)
    scene.render.resolution_x = scene.render.resolution_y = 512 if args.proof else 960
    # A grazing key separates the two front planes. Use the same light and
    # camera for all passes, including the unmodified baseline.
    scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.17
    scene.objects["Studio | floor"].visible_camera = False
    key = scene.objects["Softbox | key"]
    key.location = (-1.3, -1.38, 2.49)
    key.data.energy = 55
    key.data.size = 1.2
    key.data.size_y = 1.35
    scene.objects["Softbox | fill"].data.energy = 14
    scene.objects["Softbox | rim"].data.energy = 21
    mount = next(o for o in rig.children if o.name.endswith(" | Head mount"))
    h = scene.objects["View | front"].data.ortho_scale / 1.14
    center = mount.location + Vector((0, -0.004 * h, -0.080 * h))
    key.rotation_euler = (center - key.location).to_track_quat("-Z", "Y").to_euler()
    camera = scene.objects["View | collar"]
    scene.camera = camera

    def aim(angle):
        t = math.radians(angle)
        camera.data.lens = 110
        camera.location = center + Vector((math.sin(t), -math.cos(t), 0.01)) * (
            0.435 * h
        )
        camera.rotation_euler = (
            (center - camera.location).to_track_quat("-Z", "Y").to_euler()
        )

    args.out.mkdir(parents=True, exist_ok=True)

    def render(name):
        scene.render.filepath = str((args.out / name).resolve())
        bpy.ops.render.render(write_still=True)

    if args.motion:
        aim(72)
        scene.render.resolution_x = 960
        scene.render.resolution_y = 800
        action = bpy.data.actions["HumanKit | Swallow"]
        track = rig.animation_data_create()
        track.action = action
        track.action_slot = action.slots[0]
        for f in range(1, int(action.frame_range[1]) + 1):
            scene.frame_set(f)
            print(f, rig["swallow"], flush=True)
            render(f"lift-{f:03}.png")
    else:
        for view, angle in [("side", 82), ("front", 12)]:
            aim(angle)
            for pose, depth, lift in [
                ("base", 0.0, 0.0),
                ("rest", mm, 0.0),
                ("lift", mm, 1.0),
            ]:
                rig["larynx_mm"] = depth
                rig["swallow"] = lift
                rig.update_tag()
                bpy.context.view_layer.update()
                render(view + "-" + pose + ".png")


if __name__ == "__main__":
    main()
