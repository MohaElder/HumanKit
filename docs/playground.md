# HumanKit Playground

Select Elias, Maya or Kai to bring a face into view. In the group, drag to orbit, scroll or pinch to zoom, and use the pause control to freeze the walk. Shift-drag moves the camera target vertically. The number keys 1–3 select a person and 0 returns to everyone.

**Speak** plays one of two English lines per person. The menu beside it opens a text field. Custom lines use a local English browser voice when available and show a caption even without one. The site does not use a microphone, chat model or remote speech API.

## How the preview works

The [exporter](../playground/export.py) opens the finished scenes in Blender. It samples the jaw, lips, smile and blink controls and bakes studio lighting from several angles. [Packing](../playground/pack.py) simplifies the geometry, keeps sampled hair strands and writes only the data required by the browser. The [WebGL renderer](../playground/actor.js) uses those shapes and the existing joint positions. It plants each foot with a two-bone leg solve. The walk runs in the browser and does not modify the source scenes.

The [six demo lines](../playground/lines.py) use [Kokoro ONNX](https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX). Each clip has a 50 Hz mouth animation sampled from the sound. Custom speech uses approximate timing from browser word events. The preview has baked lighting, a simplified groom and procedural motion. Keep the Blender scenes for production renders.

## Rebuild from finished scenes

Use a new scratch directory per export to avoid reusing cached lighting captures. Start at the repository root with `builds/{pilot,botanist,chef}` each containing `Person.blend`, `job.json` and `take.npz`. Supply absolute paths in the environment.

- `BLENDER` is the Blender executable. Use Python 3 with NumPy and ONNX Runtime for the other scripts. Put `ffmpeg` and `cwebp` on PATH.
- `THREE` points to the unpacked three@0.182.0 package. `LICENSES` contains the GNM and MHR license files from PalmLab.
- `VOICES` contains `model_quantized.onnx`, `tokenizer.json`, `am_michael.bin`, `af_heart.bin` and `am_fenrir.bin` from the linked Kokoro model. These files are only needed to regenerate speech.

```sh
set -eu
repo="$PWD"
work="$(mktemp -d "$repo/builds/playground.XXXXXX")"
cd "$work"
for actor in pilot botanist chef
do
  "$BLENDER" -b --factory-startup --disable-autoexec "$repo/builds/$actor/Person.blend" \
    --python-exit-code 1 -P "$repo/playground/export.py" -- "$actor"
done
python3 "$repo/playground/pack.py" --source . --dest dist --three "$THREE" --licenses "$LICENSES"
python3 "$repo/playground/lines.py" "$VOICES" dist
python3 -m http.server 8726 --bind 127.0.0.1 --directory dist
```

Open [the local preview](http://127.0.0.1:8726/) in a WebGL 2 browser. For UI changes, copy the HTML, CSS and JS files from `playground/` into the prepared `dist/` and reload. Only the contents of `dist/` belong in the hosted static directory. Keep the inputs, model weights and working files outside Git.
