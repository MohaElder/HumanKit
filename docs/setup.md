# HumanKit runtime

[Start here](../README.md) · [Casting workflow](../.agents/skills/humankit-cast/SKILL.md) · [中文](local.zh-CN.md)

Run commands from the repository root. Use a trusted checkout. The bundled skill can be read directly by a local coding agent. No global install, account or server is needed for the local review page.

## Check before generating images

```sh
python3 -B person.py --doctor --base Leif
```

For an existing validated head, supply its real ID, for example `python3 -B person.py --doctor --base Mira --actor TrialGarden`. The example requires that actor to exist in the selected workspace. A refit checks the saved head and its checksum instead of requiring a new face generator.

The command prints JSON with resolved paths and a list of missing dependencies grouped by setting. Exit 0 means the checked paths and Python modules are available. Exit 2 indicates a setup or usage error. The check leaves the build directories untouched. It does not launch Blender or guarantee that external binaries, model files or the host's image tools will run.

## Locate an existing installation

The integration was tested on macOS with Blender 5.1.2 and Python 3.11 or newer. New face fitting also uses Apple Vision, zsh and FaceKit's own runtimes. Source access alone does not supply the separate workspaces. Use the complete, provisioned folders from the person who maintains the runtime. An ordinary Blender install cannot recreate missing trained weights or the Gallery scene.

Place the following folders next to each other, or set paths in the agent's shell for this task.

```text
workspace/
  HumanKit/     person.py, README.md, tools/
  FaceKit/      outputs/FaceKit/gnm-cast/, work/
  BodyKit/      outputs/body38/Gallery-V38.blend, work/
```

| Setting | What it points to |
| --- | --- |
| `FACEKIT_ROOT` | Workspace containing `outputs/FaceKit/gnm-cast`. For a fresh fit it includes GNM, GLR, the calibrated template, FaceKit scripts and both Python environments. For refits the verified head is under `review/<ID>/hair-v3/` inside gnm-cast. |
| `BODYKIT_ROOT` | Workspace containing Gallery V38, `work/flow6/PalmLab` with Leif or Mira and `work/body35` with MHR 1.2.2 LOD 0. |
| `HUMANKIT_PYTHON` | Python executable for BodyKit with NumPy, SciPy, PyTorch and the MHR runtime dependencies. |
| `BLENDER` | Blender executable, including the path inside the app bundle on macOS. |

For [photo fitting](body-fit.md), the body interpreter also needs Pillow. Use `--check-inputs --body-refs "$BODY_REF"` to test image loading and silhouette extraction. The optional `--fit-only` route only uses the body interpreter, MHR and the BodyKit garment scripts.

Explicit environment settings win. The original nested FaceKit workspace and dated BodyKit layout are supported. HumanKit looks for Blender in Applications and then on PATH. For the body interpreter it tries the original Homebrew Anaconda Python and then the Python running the command.

If a path exists in the current project, use it and repeat the check. If an external kit is absent, identify the missing workspace in one short message and ask for its location or a provisioned machine. Avoid generating paid references for a blocked build. Writing a character brief, preparing a JSON spec, and reviewing complete existing takes work without those kits.

## Reproduce a build

An existing ID requires its own saved head. Run this from a configured checkout that has TrialGarden or substitute your own JSON file.

```sh
python3 -B person.py examples/botanist.json --check-inputs
python3 -B person.py examples/botanist.json --out builds/garden-01 --quality proof
```

For new heads append `--refs "$REF"` to both commands and use a fresh actor ID. Follow the [skill](../.agents/skills/humankit-cast/SKILL.md) for image format and quality review. A take directory must be unused. See `status.json` for the current stage, `checks.json` for geometry and control checks and `review.html` for the result.

The saved scene can include packed references and textures. Keep builds private unless the user asks to share and the assets are cleared for that use.
