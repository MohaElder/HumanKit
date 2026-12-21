# Fit BodyKit from full-length views

[HumanKit](../README.md) · [Runtime](setup.md) · [Agent instructions](../.agents/skills/humankit-cast/SKILL.md)

Supply the person's height in the normal spec and choose the closest base. The solver estimates the clothed outline in the standing pose. A headshot supplies face identity only. Proportions generated from that portrait and a brief are proposed design choices. Actual height, weight and circumferences cannot be recovered from this process.

## Prepare the references

Use a separate folder from FaceKit's square sheet. Choose one layout.

* Use `front.png`, preferably with `profile.png` (or `side.png`) and optionally `back.png`. JPEG and WebP work too. With only a front view, depth relies on the regularized body prior and the neck stays on the original adapter.
* Or supply a single landscape `turnaround.png` of three equal-width columns in the order front, strict profile facing left, back. One adult per column. Keep the figure wholly inside each column. This layout needs all three views.

For each image use a clean contrasting background or transparent cutout, a waist-level distant camera, diffuse light, a standing pose with separated feet and a gap between arms and waist. Include hair and soles with a margin. Choose short sleeves, fitted tee and trousers, preferably barefoot. Use the same outfit, expression, camera height and pose. A silhouette with loose clothes measures the clothes. Seated poses, occlusions, large floor shadows, cropped views and strong perspective can fail or bias the result. Minimum panel height is 320 px. Aim for at least 1000 px.

For an authorized design from a prompt or portrait, use ImageGen with the identity reference and the supplied height and build. Request the above lineup on a single seamless contrasting background. Omit labels, rulers, dividers and floor shadows. Check consistency, retain the original and prompt separately, and mark this as generated in `body.json`. Save a selected image for replay. Regeneration can change proportions.

```json
{"source":"generated","hair_cm":2.0}
```

The optional metadata accepts `photo`, `generated`, `render` or `unspecified`. Estimate hair above the scalp in cm, default 1.5. Height sets image scale per view. Hair height and shoes affect that scale.

## Run

Use an unused output folder. Set `SPEC`, `BODY_REF`, `TAKE` and `HUMANKIT_PYTHON` to the spec, body folder, destination and configured BodyKit Python. The fitter needs Pillow, NumPy, SciPy, PyTorch and BodyKit. For an existing head run

```sh
python3 -B person.py "$SPEC" --body-refs "$BODY_REF" --check-inputs &&
python3 -B person.py "$SPEC" --body-refs "$BODY_REF" --out "$TAKE" --quality studio
```

For a new character append `--refs "$FACE_REF"` to both commands. Fitting runs before FaceKit reserves the new ID. To try a shape without Blender, the Gallery or a validated head, use `--fit-only` with `--body-refs` and omit `--refs`. That route returns a fitted spec, not a scene. Reuse `fitted.json` as the normal spec without either reference flag for an existing ID. A second fit starts from the supplied controls. Replay the original spec and stored inputs to reproduce the first solve.

## Throat controls

Add `"larynx_mm": 3.0` inside `body` on either build route. This is an artistic setting for the approximate resting relief in millimetres. A full-length image rarely resolves this detail. Leave the field out to keep the previous mesh behavior or set 0 to build the controls with a flat starting shape. The character needs a visible throat above the collar.

On **HumanKit | Controls**, adjust `larynx_mm` from 0 to 6 and `swallow` from 0 at rest to 1 at peak lift. The relief follows the front surface between the fitted jaw seam and shirt. It runs after seam smoothing, with the same skin material. During lift it travels up and slightly forward, carrying some surrounding skin. The effect scales with the prominence.

Select that control object and choose **HumanKit | Swallow** in the Action Editor to play the 42-frame study at 24 fps. It is saved unassigned so the default pose stays neutral. Alternatively animate the swallow slider from 0 to 1 and back. The motion is local to the throat. Time jaw, eyes and breathing separately for a performance.

Check `checks.json` for resting displacement and the five lift tests at maximum prominence. To render close-ups with a directional key and optional motion from a checked take, use Blender and FFmpeg. These commands leave the saved scene unchanged.

```sh
"$BLENDER" -b --factory-startup --disable-autoexec "$TAKE/Person.blend" --python-exit-code 1 -P tools/throat_study.py -- --out "$TAKE/detail"
"$BLENDER" -b --factory-startup --disable-autoexec "$TAKE/Person.blend" --python-exit-code 1 -P tools/throat_study.py -- --out "$TAKE/motion" --motion
ffmpeg -n -framerate 24 -start_number 1 -i "$TAKE/motion/lift-%03d.png" -c:v libx264 -crf 16 -pix_fmt yuv420p -movflags +faststart "$TAKE/swallow.mp4"
```

## Review

```sh
"$HUMANKIT_PYTHON" -B tools/body_review.py "$TAKE" --body-refs "$BODY_REF" --out "$TAKE/body.html"
```

Optionally add `--before "$OLD_TAKE"` to compare a previous verified build using the same head. The page uses relative links to local files. Keep the folders together. The viewer checks the renders, scene, head identity and reference observations. It shows equal visible height while preserving image proportions. On low-contrast renders inspect the original images manually if segmentation fails.

* `body-fit.json` records per-image hashes, valid rows, before/after spans, landmarks, warnings and fitted controls. The original spec is the baseline. The front and optional profile drive a bounded fit of the first 12 MHR coefficients, editable sliders, skeletal controls and smooth torso adjustments. Each trial uses the actual knit and trouser generator. Selection uses mean absolute error across measured groups including stance landmarks. The reported width error averages absolute row differences within each band and then averages bands equally. Values are approximate projected millimetres at the requested stature, measured before final Blender modifiers. They exclude head, neck and stance landmarks.
* The back view is excluded from the solve and candidate selection. Inspect its residual separately. The back can repeat frontal evidence and can share generation errors. It does not prove a subject's anatomy.
* With a visible chin, the profile supplies head height, projection, neck depth and neck inclination. The front supplies head and neck widths. An isotropic mount adjustment capped at 6% preserves the face rig. The neck correction tapers at the welded edge. Missing or ambiguous landmarks can leave native controls in place. Measure long hair and high collars with particular care.
* `body-proportions.json` compares rendered silhouettes to the references. Visible heads tall uses hair to chin in profile. The shoulder ratio uses average outer upper-arm span against apparent frontal head width. Neck spans sample the outline below the detected chin and may include the collar. Examine both the images and these estimates. `mount.json` records changes at assembly time.
* A fitted parameter file alone has status `fitted`. Require `verified` and `complete` plus passing `checks.json` for a delivered Blender scene. Review the nine camera views for identity, neck slope, fit and clipping. Contact checks cover the neck bridge, collar and ankle cuffs. Keep private images and outputs under ignored local folders.
