---
name: humankit-cast
description: Build a clothed, editable full-body adult Blender character from a brief, approved reference views or a validated FaceKit head. Use for assembling a GNM portrait, Hair Kit 3, BodyKit MHR shape and Gallery V38 skin, checking the neck and expressions, and reviewing full-body Cycles renders. Supports English and Chinese.
---

# HumanKit casting

Locate the HumanKit repository containing `person.py` and `examples/`. In the FaceKit workspace it is the `HumanKit` subdirectory. Work from that repository. See [README](../../../README.md) for environment overrides, body presets and limitations.

## Select one input

- **Existing character** — use the requested ID with its own validated `review/<ID>/hair-v3/Head.blend`. Omit `--refs`. Refit this way to change body proportions, materials or colors while keeping the head.
- **New character** — use the FaceKit workspace's `facekit-cast` skill for reference preparation and likeness review. Read `$FACEKIT_ROOT/.agents/skills/facekit-cast/SKILL.md`, defaulting to the parent workspace. Choose a fresh ID matching `[A-Za-z][A-Za-z0-9_]{0,36}`. Keep the input under `work/cast-inputs/<ID>` in that workspace. Use supplied approved views when available. For text briefs use the built-in imagegen skill to make one square photographic sheet of the same fictional adult, four equal cells, no gutters or labels. Top row neutral front and strict left profile. Bottom row neutral left 45° and a frontal smile. Use diffuse light, the full crown and chin and consistent hair. Check identity, direction and framing. Honor requested approval before fitting. Save the original as `sheet.png` with `brief.txt` in English and retain the prompt. Alternatively provide square `front.png` and `profile.png`, optionally `oblique.png` and `smile.png`, without a sheet.
- The `--refs` command runs FaceKit once. For custom Hair Kit instructions run the head skill separately, then use the existing-character path.

## Fit and inspect

Copy an example to a local untracked spec. Match the ID. Choose Leif or Mira and a target height per the brief. State assumptions about body shape and height. A portrait does not measure either. Keep relative shape adjustments modest. Start with automatic skin matching. The current editable knit and trousers stand in for later garment design. Preserve any garment photos separately.

```sh
PY=${HUMANKIT_PYTHON:-/opt/homebrew/anaconda3/bin/python}
"$PY" -B person.py "$SPEC" --check-inputs
"$PY" -B person.py "$SPEC" --out "$TAKE" --quality studio
```

For a new ID add `--refs "$REF"` to both commands. Set `TAKE` to an unused directory under `builds/`. Use `proof` for a faster review. Follow the process to completion. On failure inspect `status.json` and the indicated stage log. After a successful head build, omit `--refs` for subsequent takes. Preserve prior outputs.

Require verified status and passing checks. Compare the head's final front, profile and oblique against the approved input. Inspect full body, collar and nape, hands and feet. Check seams, proportion, tone, hair and visible cloth intersections. For a set of builds run `"$PY" -B tools/review.py "$TAKE" --out builds/index.html`, adding other take folders as needed. Return the local `Person.blend`, actual Cycles views and any visible issues. Distinguish synthetic references from renders. The face retains its expression rig. The body is in a static pose. Keep sources and generated files local unless sharing is requested.
