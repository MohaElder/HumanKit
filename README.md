# HumanKit

Turn a character description or a set of portraits into an editable, clothed Blender character. Get a full-body scene, six facial expressions and a local page with nine Cycles views.

**[Open The Playground](https://humankit-playground.silky-rook-5783.chatgpt.site)** · Private GPT Site

Pick a face and open **Blender render** for a 2K portrait. Choose **Compare** to slide between Cycles and WebGL at the same angle. In the live view, use **Emotion** and **Speak** to direct a character. Drag to orbit, scroll or pinch to zoom, and select **All** to return to the cast. [Controls and local build](docs/playground.md)

Use **Download .blend** under the portrait to open the selected character in Blender. The [three demo scenes](https://github.com/MohaElder/HumanKit/releases/tag/playground-scenes-v1) require a GitHub account with read access to this private repository.

## Start with one message

Open this folder in your coding agent and paste the following. Change the character description or attach your own reference views.

```text
Read HumanKit’s README.md and follow “Read this if you are an AI agent”.
Create a fictional 45-year-old lighthouse keeper, 178 cm tall, with short
silver curls, broad shoulders, a dark green tee and charcoal trousers.
Show me the portrait and full body, then link the Blender scene and review page.
```

You can also ask to approve the reference sheet before modeling, refit a saved character or compare two takes.

If body proportions matter, include the person's height and full-length photos. With only a portrait, you can ask for a generated front, side and back lineup to guide the build. The lineup proposes the unseen body shape. [Body fitting and evaluation](docs/body-fit.md)

**What you need** — A coding agent with local shell access, Blender and the separately supplied FaceKit and BodyKit workspaces. Creating reference images from text also needs an image-capable agent. The agent checks your setup before starting. [Runtime setup](docs/setup.md) · [本机中文手册](docs/local.zh-CN.md)

## Read this if you are an AI agent

1. Work from the HumanKit directory containing `person.py`. If given just a repo link, obtain a local checkout first. Read the [casting skill](.agents/skills/humankit-cast/SKILL.md) directly. No global skill registration is needed.
2. Use the user's brief, attachments and existing character IDs. Choose **Create**, **Refit** or **Compare**. Only ask for a brief if no task was supplied. Handle paths, JSON, commands and verification yourself.
3. For a build, run `python3 -B person.py --doctor --base Leif` first. Use `Mira` for that base and add `--actor ID` only for a refit. Resolve missing dependencies using [setup](docs/setup.md) before generating images. Compare can run with just Python and existing verified takes.
4. Follow the skill through delivery. Respect requested approval points. Preserve inputs, use a new output folder and link the actual results. If a prerequisite is unavailable, state what is missing and what can still be done.

## What you can change

| Request | What happens |
| --- | --- |
| Create from a brief | Generate a four-view reference, fit a new head and assemble a body. |
| Create from approved views | Use a square four-view sheet or separate frontal and left-profile PNGs. |
| Match a build or a full-length reference | Fit the clothed silhouette and head mount at the supplied height. Compare the result with the original views and check a held-out back view. |
| Refit an existing character | Keep its verified head, hair and expression rig. Change height, shoulders, waist, hips, skin detail or garment colors. |
| Sculpt the Adam’s apple | Set the [throat controls](docs/body-fit.md#throat-controls) and preview a reusable swallow action. |
| Compare takes | Inspect matching views side by side and open each scene or check report. |

The face has 68 editable shape keys. The Blender body holds a static standing pose. The playground adds procedural walking in the browser. The fitted tee and trousers support color changes. Reconstructing garments from photos remains future work.

See the [role examples](examples/), [build command](person.py) and [checks](tools/check.py). This checkout contains the integration code. Model weights, personal images, generated scenes and the production workspaces stay outside Git.
