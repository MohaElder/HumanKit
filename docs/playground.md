# The Playground

Select Elias, Maya or Kai to bring a face into view. In the group, drag to orbit, scroll or pinch to zoom, and use the pause control to freeze the walk. Shift-drag moves the camera target vertically. The number keys 1–3 select a person and 0 returns to everyone.

**Blender render** opens the selected person's neutral Cycles portrait. Choose **Front**, **45°** or **Profile**. Tap the image to zoom, drag to pan and use the wheel or pinch for finer control. **Compare** shows a matching neutral WebGL frame on the left and the Blender still on the right. Drag the divider or focus it and use the arrow keys. Escape returns to the live model with the same orbit and emotion. Opening the viewer stops speech.

**Download .blend** below the render thumbnail saves the selected person's editable scene (348–358 MB). Small screens may show a download arrow. Sign in to GitHub with read access to [HumanKit](https://github.com/MohaElder/HumanKit) first. Open the file in Blender 5.1.2 and press F12 to render. Each scene includes the clothed character, packed textures, hair, facial actions and studio lighting. Walking and turning run in the browser.

**Emotion** opens a row of faces. On phones, tap the face icon beside **Speak**. Choose Neutral, Happy, Sad, Surprised, Concerned or Wink. Changes apply to the selected person. Return to **All** to see the cast together with their individual choices intact. Choosing an emotion in this view applies it to everyone. **All → Emotion → Neutral** clears the cast. Choices last until you reload.

**Speak** plays one of two English lines per person. The menu beside it opens a text field. Custom lines use a local English browser voice when available and show a caption even without one. The site does not use a microphone, chat model or remote speech API.

## How the preview works

The [exporter](../playground/export.py) opens the finished scenes in Blender. It evaluates the five expression actions on the welded face, samples blink and speech shapes and captures the resting head from eight directions plus the crown. With a throat-enabled build, two intermediate fields animate an occasional swallow. This motion is independent of speech.

[Camera weighting](../playground/visibility.py) checks projected depth against the full head before blending captures, so hidden surfaces cannot borrow the colour of the nearest cheek or nose. Each expression also has a frontal capture for changes around the eyes and lips. The shader bounds the mouth shadow around the incisor arch in all three dimensions. When changing this mask, check the rear hairline in addition to the open mouth.

The [reference renderer](../playground/portraits.py) reopens the original verified scene, keeps its full groom, lights and materials, and renders 2048 × 2048 PNGs with a 90 mm perspective lens. [Compare](../playground/reference.js) temporarily uses that camera and rest pose on the browser mesh. The viewer loads a small preview on selection and the full WebP on demand. It follows the three available camera angles on the rendered side. The other side uses the front preview to avoid mirroring facial details.

[Packing](../playground/pack.py) produces a walking mesh and a separate portrait for each person. Selecting a person loads their full facial geometry, high-resolution plates, thicker collar and about 56,000 individually lit strand curves. The other two stay at walking resolution. The viewer releases the previous portrait when switching actors. Let the portrait load before judging the hair. Use a profile and a three-quarter view as well as the front. The [WebGL renderer](../playground/actor.js) uses those shapes and the existing joint positions. It plants each foot with a two-bone leg solve. The walk runs in the browser and does not modify the source scenes.

The [six demo lines](../playground/lines.py) use [Kokoro ONNX](https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX). Each clip has a 50 Hz mouth animation sampled from the sound. Custom speech uses approximate timing from browser word events. The preview has baked lighting, a simplified groom and procedural motion. Keep the Blender scenes for production renders.

### Walking and turning

[Locomotion](../playground/locomotion.js) plans an alternating sequence of footprints for each walk or turn. A half turn has four changes of heading and a final gathering step. The head looks ahead of the chest and hips. The pelvis shifts over the supporting leg while the other foot lifts. The renderer solves each knee in 3D using the actor's rest pose and moves the foot shadow with its contact point. Selecting someone in mid-stride lets them finish the step and bring the other foot in before facing the camera.

Run `node --test tests/locomotion.test.mjs` with Node 22.18 or later to check travel, turns in both directions, stationary heel and toe positions, and interrupted walking. In the viewer, watch a turn from the side and pause mid-step to check sole contact. Resume and select a walking person, then return to **All**.

## Rebuild from finished scenes

Use a new scratch directory per export to avoid reusing cached lighting captures. Start at the repository root. Set `TAKES` to a directory with verified `pilot`, `botanist` and `chef` takes. Each needs `Person.blend`, `job.json`, `checks.json`, `status.json` and `take.npz`. To refit the bodies first, follow [Body fitting](body-fit.md) with separate references per character. Set `body.larynx_mm` in each spec to include the swallow. Supply absolute paths in the environment.

- `BLENDER` is the Blender executable. Use Python 3 with NumPy, SciPy, Numba and Pillow for packing, plus ONNX Runtime for new audio. Put `ffmpeg` and `cwebp` on PATH.
- `THREE` points to the unpacked three@0.182.0 package. `LICENSES` contains the GNM and MHR license files from PalmLab.
- `VOICES` contains `model_quantized.onnx`, `tokenizer.json`, `am_michael.bin`, `af_heart.bin` and `am_fenrir.bin` from the linked Kokoro model. These files are only needed to regenerate speech.

```sh
set -eu
repo="$PWD"
work="$(mktemp -d "$repo/builds/playground.XXXXXX")"
cd "$work"
for actor in pilot botanist chef
do
  "$BLENDER" -b --factory-startup --disable-autoexec "$TAKES/$actor/Person.blend" \
    --python-exit-code 1 -P "$repo/playground/export.py" -- "$actor"
  "$BLENDER" -b --factory-startup --disable-autoexec "$TAKES/$actor/Person.blend" \
    --python-exit-code 1 -P "$repo/playground/portraits.py" -- "$actor" "$actor"
done
python3 "$repo/playground/pack.py" --source . --dest dist --three "$THREE" --licenses "$LICENSES"
python3 "$repo/playground/lines.py" "$VOICES" dist
python3 -m http.server 8726 --bind 127.0.0.1 --directory dist
```

Open [the local preview](http://127.0.0.1:8726/) in a WebGL 2 browser. For UI changes, copy the HTML, CSS and JS files from `playground/` into the prepared `dist/` and reload. Only the contents of `dist/` belong in the hosted static directory. Keep the inputs, model weights and working files outside Git.

## Prepare scene downloads

Use [download.py](../playground/download.py) on each verified take. It creates a new file, checks for packed textures and embedded licenses, and clears local source paths. The shaders use packed portrait images, so review those images and the scene before sharing.

```sh
"$BLENDER" -b --factory-startup --disable-autoexec "$TAKES/pilot/Person.blend" \
  --python-exit-code 1 -P "$repo/playground/download.py" -- "$work/Elias.blend"
```

Repeat with `botanist` for Maya and `chef` for Kai. Reopen the copies in Blender and compare their checks to the original takes. The [current files](https://github.com/MohaElder/HumanKit/releases/tag/playground-scenes-v1) live in a private GitHub release. For a new release, update the tag, filenames and sizes in [reference.js](../playground/reference.js) and verify each link against the uploaded asset.
