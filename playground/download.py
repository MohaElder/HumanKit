"""Make a portable copy of a verified demo character in background Blender."""

import json
from pathlib import Path
import re
import sys

import bpy


def replace_path(item, key, path):
    # Blender stores some paths in fixed-size buffers. Overwrite the old
    # bytes first so a shorter path leaves no stale directory names in the file.
    # A previous save may already have shortened an absolute source path.
    pad = b" " * 1023 if isinstance(path, bytes) else " " * 1023
    setattr(item, key, pad)
    setattr(item, key, path)


def main():
    data = bpy.data
    source = Path(data.filepath).resolve()
    dest = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    if dest == source or dest.suffix != ".blend" or dest.exists():
        raise ValueError("Choose a new .blend file for this download")
    job = json.loads((source.parent / "job.json").read_text())
    status = json.loads((source.parent / "status.json").read_text())
    checks = json.loads((source.parent / "checks.json").read_text())
    if (
        status["status"] != "verified"
        or status["stage"] != "complete"
        or not checks["passed"]
    ):
        raise ValueError("Only export a verified take")
    if (
        data.libraries
        or data.movieclips
        or data.sounds
        or data.cache_files
        or data.volumes
    ):
        raise ValueError("Check external dependencies before sharing")
    for notice in ("GNM LICENSE", "MHR LICENSE"):
        if not data.texts[notice].as_string().strip():
            raise ValueError("Missing " + notice)
    for block in data.user_map():
        # Appended materials carry a source pointer even when they are local.
        ref = block.library_weak_reference
        if ref:
            replace_path(ref, "filepath", "")
    for i, image in enumerate(data.images):
        if image.source in {"GENERATED", "VIEWER"}:
            continue
        if len(image.packed_files) != 1:
            raise ValueError("Unpacked or tiled texture " + image.name)
        packed = image.packed_files[0]
        suffix = Path(packed.filepath).suffix or ".png"
        stem = re.sub("[^a-zA-Z0-9]+", "-", image.name).strip("-")
        name = f"//Textures/{i:02}-{stem}{suffix}"
        replace_path(image, "filepath_raw", name)
        replace_path(packed, "filepath", name)
    for screen in data.screens:
        for area in screen.areas:
            for space in area.spaces:
                if space.type == "FILE_BROWSER" and space.params:
                    replace_path(space.params, "directory", b"//")
    for text in data.texts:
        if text.use_module:
            raise ValueError("Unexpected embedded script")
        replace_path(text, "filepath", "")
    readme = data.texts["HumanKit | Read me"]
    instructions = readme.as_string().replace(
        "The file includes packed reference images. Keep local.", ""
    )
    readme.clear()
    readme.write(
        f"HumanKit / Playground / {dest.stem}\n"
        "Made with HumanKit. This editable scene includes the packed textures and "
        "portrait inputs used by its shaders. Press F12 to render the active camera. "
        "The walking animation runs in the WebGL viewer.\n\n" + instructions
    )
    scene = bpy.context.scene
    scene.frame_set(1)
    scene.render.filepath = f"//{dest.stem}.png"
    if job["actor"] + " | Body" not in scene.objects:
        raise ValueError("Wrong scene for this take")
    dest.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(
        filepath=str(dest), relative_remap=False, copy=True, compress=True
    )


if __name__ == "__main__":
    main()
