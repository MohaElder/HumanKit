"""Bake a six-channel LipKit JSON track onto a neutral HumanKit scene copy."""

import argparse
import json
from pathlib import Path
import sys

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lip_shapes import SHAPES, both

CONTROLS = [
    {"jaw_drop": 0.48, **both("lower_lip_depressor", 0.15)},
    {"lip_funneler_" + s: 0.58 for s in ("lb", "lt", "rb", "rt")},
    {**both("lip_corner_puller", 0.44), **both("cheek_raiser", 0.28)},
    SHAPES["seal"],
    SHAPES["bite"],
    SHAPES["tip"],
]


def bake(track, audio, dest):
    if dest.suffix != ".blend" or dest.exists():
        raise ValueError("Choose a new .blend output path")
    values = np.asarray(json.loads(track.read_text()), dtype=float) / 100
    if (
        values.ndim != 2
        or not len(values)
        or values.shape[1] != 6
        or not np.isfinite(values).all()
        or values.min() < 0
        or values.max() > 1
    ):
        raise ValueError("Expected nonempty 50 Hz frames with six percentages each")
    scene = bpy.context.scene
    scene.frame_set(1)
    (head,) = [o for o in scene.objects if o.name.endswith(" | Identity")]
    keys = head.data.shape_keys
    anim = keys.animation_data_create()
    if (
        anim.action
        or len(anim.nla_tracks)
        or (scene.sequence_editor and len(scene.sequence_editor.strips))
    ):
        raise ValueError("Start from a neutral take without active actions, NLA or strips")
    action = bpy.data.actions.new("LipKit | " + track.stem)
    anim.action = action
    fps = scene.render.fps / scene.render.fps_base
    frames = 1 + np.arange(len(values) + 1) * fps / 50
    values = np.vstack((values, np.zeros(6)))
    values[:, :3] *= 1 - values[:, 3:4]
    values *= [1, 1, 0.75, 0.28, 0.72, 0.48]
    for column, controls in enumerate(CONTROLS):
        for name, weight in controls.items():
            key = keys.key_blocks["XR | " + name]
            path = key.path_from_id("value")
            curve = action.fcurve_ensure_for_datablock(keys, data_path=path)
            curve.keyframe_points.add(len(frames))
            xy = np.column_stack((frames, values[:, column] * weight))
            curve.keyframe_points.foreach_set("co", xy.astype("f").ravel())
            for point in curve.keyframe_points:
                point.interpolation = "LINEAR"
            curve.update()
    if audio:
        sound = scene.sequence_editor_create().strips.new_sound(
            "Speech", str(audio.resolve(strict=True)), 1, 1
        )
        sound.sound.pack()
        # Keep the active camera as the image source.
        scene.render.use_sequencer = False
    scene.frame_start = 1
    scene.frame_end = int(np.ceil(frames[-1]))
    scene.frame_set(1)
    if "FINISHED" not in bpy.ops.wm.save_as_mainfile(filepath=str(dest.resolve()), copy=True):
        raise RuntimeError("Could not save the animated copy")
    print(action.name, len(frames) - 1, "samples", fps, "fps", dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("track", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--audio", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    bake(args.track, args.audio, args.output)
