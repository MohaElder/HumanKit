---
name: humankit-cast
description: Create a clothed adult Blender character from a brief or reference photos, fit BodyKit proportions from full-length views or a generated turnaround, refit a saved FaceKit head or compare existing HumanKit takes. Use for editable GNM faces, Hair Kit 3, MHR proportions, Gallery V38 skin and Cycles review. Supports English and Chinese.
---

# HumanKit casting

Use the checkout containing `person.py` and `examples/` as the working directory. If starting in FaceKit, enter its `HumanKit` subdirectory. Use Python 3.11+. Handle setup and files for the user. For comparison alone go directly to **Compare**.

## Prepare

1. Choose the Leif or Mira body base and target height per the brief. Use reasonable defaults for unspecified design choices and state the assumptions. A portrait cannot measure height. Keep relative shoulder, waist and hip changes modest. Start with automatic skin matching.
2. Run `python3 -B person.py --doctor --base Leif` with the selected base. Add `--actor ID` only for a refit. Use the returned workspace paths. Resolve missing components using [setup](../../../docs/setup.md) before spending time on images. If blocked, give the smallest actionable request for missing inputs.
3. Create a local JSON spec under `builds/` using [the examples](../../../examples/). Use a separate, unused take directory under `builds/`. Only the fitted knit and trousers support color changes. Save garment photos separately for future work. The body is static and the face retains its expression rig.

## Body references for Create and Refit

When asked to match body proportions, prefer full-length photos of the same person in a consistent stance. For a design brief or a portrait with authorization to generate unseen proportions, use the host image generation skill to produce the separate body turnaround described in [Body fitting](../../../docs/body-fit.md). Record the prompt, label generated references, preserve the source and honor any approval request. Use the supplied height. State any assumed height or inferred build. Never present generated proportions as real measurements.

Set `BODY_REF` to the body folder. Append `--body-refs "$BODY_REF"` to both input check and build commands in the chosen route. Keep the square face reference folder separate. For a quick parameter trial add `--fit-only` and omit `--refs`; this produces a spec and report only. For an exact repeat pass the saved `fitted.json` as the spec without `--body-refs`.

After a full build review `body-fit.json` and `body-proportions.json`. Inspect head size, shoulder slope, visible neck width and depth, garment fit and any control limits. Check the held-out back when present. Create the local equal-height comparison using the guide, and state any visible mismatch. Keep these outputs local unless asked to share.

## Create

Choose a fresh ASCII actor ID matching `[A-Za-z][A-Za-z0-9_]{0,36}`. See the FaceKit workspace's `.agents/skills/facekit-cast/SKILL.md` for additional hair and reference guidance when available. Keep the approved input under a separate folder. Include an English `brief.txt` with hair description and retain any image prompt.

Use approved square `front.png` and left-facing `profile.png` when supplied, optionally `oblique.png` and `smile.png`. Alternatively use a single square `sheet.png` with four equal cells and no borders, margins or text. For new briefs use the host image generation skill for this sheet. If given a single portrait, use it as a reference for the missing angles with the user's permission. Distinguish generated views from photographs. Never send private images to an outside service without authorization.

Use the same adult, level chin, full crown and chin, consistent hair, diffuse light and a plain background. Top left neutral front, top right strict 90° profile facing screen left. Bottom left neutral 45° facing left, bottom right frontal smile. Inspect consistency and framing. If the user asked for look approval, show the image and wait for confirmation before fitting. Otherwise continue.

Set `SPEC`, `REF` and `TAKE` to the actual local paths. The build runs FaceKit once.

```sh
python3 -B person.py "$SPEC" --refs "$REF" --check-inputs &&
python3 -B person.py "$SPEC" --refs "$REF" --out "$TAKE" --quality studio
```

## Refit

Keep the exact validated ID. When available, copy the prior take's actor, body, wardrobe, surface and optional skin_linear into a fresh spec. Exclude runtime metadata from job.json. Change only requested fields. Reuse the head unchanged.

```sh
python3 -B person.py "$SPEC" --check-inputs &&
python3 -B person.py "$SPEC" --out "$TAKE" --quality studio
```

## Throat detail

When asked for a visible Adam’s apple or a swallow, set `body.larynx_mm` in the local spec. Start with a subtle 2–4 mm, inspect both the front and profile, and disclose when the amount is an artistic choice. Set 0 for an editable flat start. Omitting it preserves the legacy shape and omits the new controls. Keep this value with the fitted proportions when refitting. Follow [throat controls](../../../docs/body-fit.md#throat-controls) to render the three stages, check the action after reopening and deliver the local comparison. The swallow is a separate action on HumanKit | Controls. The six face actions stay on the head keys.

## Review and deliver

Use `proof` for a faster preview when requested. Track the actual process. On failure inspect `status.json` and the indicated stage log. If FaceKit has already produced a verified head, retry with Refit in a new take. Preserve the previous outputs.

Require `status.json` to show verified and complete and `checks.json` to show passed. Check the final head's front, estimated profile and oblique against supplied references. Inspect the full body, collar, nape, hands and feet for proportions, seams, tone and clipping. For refinements compare the changed region against the previous take and report any regressions. A passing check does not establish likeness.

Return links to `review.html` and `Person.blend`, show the requested actual Cycles renders, and disclose visual issues or assumptions. Keep files local unless sharing is requested.

## Compare

Use existing verified take directories. If the user gives only IDs, resolve them via the available local job files. Choose matching versions or ask if ambiguous. Use a fresh HTML filename so the original gallery is preserved.

```sh
python3 -B tools/review.py "$FIRST" "$SECOND" --out "$PAGE"
```

Inspect corresponding views and report the visible differences. Link the comparison page. This command verifies the images and Blender files before generating the page. It does not require installed production workspaces.
