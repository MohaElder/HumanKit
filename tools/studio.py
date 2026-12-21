"""Render the reopened native Blender scene without any retouching."""

from pathlib import Path
import sys, json, bpy


def configure(sc, proof):
    sc.cycles.device = "CPU"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for dev in ["METAL", "OPTIX", "CUDA", "HIP"]:
        try:
            prefs.compute_device_type = dev
            prefs.refresh_devices()
        except (RuntimeError, TypeError):
            continue
        if any(d.type == dev for d in prefs.devices):
            for d in prefs.devices:
                d.use = d.type == dev
            sc.cycles.device = "GPU"
            break
    sc.render.use_persistent_data = True
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 5
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.05 if proof else 0.025


def main():
    sc = bpy.context.scene
    job = json.loads(Path("job.json").read_text())
    proof = job["quality"] == "proof"
    configure(sc, proof)
    out = Path("views")
    out.mkdir(exist_ok=True)
    views = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    for shot in views or [
        "front",
        "portrait",
        "side",
        "back",
        "collar",
        "nape",
        "three-quarter",
        "hand",
        "feet",
    ]:
        sc.camera = sc.objects["View | " + shot]
        close = shot in ("portrait", "collar", "nape", "hand", "feet")
        width, height = (576, 576) if close else (512, 768)
        factor = 1 if proof else 2
        sc.render.resolution_x = width * factor
        sc.render.resolution_y = height * factor
        sc.cycles.samples = 9 if proof else (40 if close else 24)
        sc.render.filepath = str((out / (shot + ".png")).resolve())
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
