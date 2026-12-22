<div align="center">
  <img src="brand/humankit.svg" width="84" height="84" alt="">
  <h1>HumanKit</h1>
  <strong>Create photorealistic 3D human characters from a description or reference photos.</strong>
  <p>Fit a face, shape the body and direct the expression. Keep the result editable.</p>
  <p>
    <a href="https://mohaelder.github.io/HumanKit/">Website</a> &nbsp;·&nbsp;
    <a href="https://mohaelder.github.io/HumanKit/playground/">Open Playground</a> &nbsp;·&nbsp;
    <a href="https://github.com/MohaElder/HumanKit/releases/tag/playground-scenes-v1">Download scenes</a> &nbsp;·&nbsp;
    <a href="#architecture">Architecture</a> &nbsp;·&nbsp;
    <a href="docs/setup.md">Setup</a> &nbsp;·&nbsp;
    <a href="docs/local.zh-CN.md">中文</a>
  </p>
</div>

## Meet the cast

In the **[Playground](https://mohaelder.github.io/HumanKit/playground/)**, pick a character, orbit to a profile and open **Blender render → Compare**. Drag the divider to see the same angle in real time and in a 2K Cycles portrait. Back in the live view, try **Emotion** or **Speak**.

| Character | Brief | Editable scene |
| --- | --- | --- |
| **Elias** | Retired pilot · swept gray hair · 176 cm | [Elias.blend · 351 MB](https://github.com/MohaElder/HumanKit/releases/download/playground-scenes-v1/Elias.blend) |
| **Maya** | Botanist · short curls · 169 cm | [Maya.blend · 358 MB](https://github.com/MohaElder/HumanKit/releases/download/playground-scenes-v1/Maya.blend) |
| **Kai** | Chef · broad shoulders · 182 cm | [Kai.blend · 348 MB](https://github.com/MohaElder/HumanKit/releases/download/playground-scenes-v1/Kai.blend) |

The Playground and scene downloads are public. Open a scene in Blender 5.1.2 and press **F12** to render. The textures, strand hair, facial actions and studio lights are packed into the file.

## Create a character

With the [local runtime](docs/setup.md) configured, open this folder in your coding agent and send one message. Replace the brief or attach your own references.

```text
Read HumanKit’s README.md and follow “Read this if you are an AI agent”.
Create a fictional 45-year-old lighthouse keeper, 178 cm tall, with short
silver curls, broad shoulders, a dark green tee and charcoal trousers.
Show me the portrait and full body, then link the editable scene and review page.
```

For control over likeness, ask to approve the reference sheet first. For body fitting, include height and full-length front and side views. A generated turnaround proposes the unseen proportions. A photograph alone cannot establish someone's height.

## Architecture

HumanKit coordinates two separately provisioned model workspaces. **FaceKit** owns facial identity, expressions and hair. **BodyKit** supplies the body model, garment solver and skin library. **HumanKit** runs the fitting, joins both surfaces, checks the saved scene and produces the review and browser assets.

```mermaid
flowchart TD
  A["Brief or approved photos"] --> B["Agent · references + character spec"]
  B --> C["person.py · validate inputs"]
  C --> D["FaceKit · GNM head + hair"]
  H["Saved head + checksum"] --> E["Verified Head.blend"]
  D --> E
  C --> F["BodyKit · MHR body + clothing"]
  F --> G["HumanKit · neck bridge + scene assembly"]
  E --> G
  G --> I["Person.blend · reopen and verify"]
  I --> J["Cycles · nine views + review.html"]
  I --> K["Optional export · WebGL Playground"]
  L["Recording · LipKit"] --> M["50 Hz mouth track"]
  M --> K
  M --> N["Editable speech action in a scene copy"]
```

### How the parts connect

1. **Plan the take.** The [agent skill](.agents/skills/humankit-cast/SKILL.md) prepares face references and a [character spec](examples/). [person.py](person.py) checks the workspace, actor ID and inputs. Each build writes to a fresh directory. Optional [body fitting](tools/body_fit.py) runs first so you can test proportions with `--fit-only` before creating a new head.
2. **Resolve identity.** For a fresh cast, FaceKit fits a GNM head and adds the groom. For a refit, HumanKit verifies the saved head's checksum and six actions, then skips casting. [Extraction](tools/extract.py) samples the geometry needed for the join. Changing a waistline can reuse the same eyes, hair and expression rig.
3. **Fit the clothed body.** [Body sampling](tools/form.py) scales the MHR body to the specified height. With full-length references, the solver compares dressed cross sections to the front and side silhouettes. A supplied back view is reserved for [evaluation](tools/body_eval.py). BodyKit computes the neck bridge and fitted knit and trouser layers.
4. **Keep the face live.** [Assembly](tools/assemble.py) keeps the original head hidden. Geometry Nodes sample its deformed surface and weld it to the torso at the neck. Facial edits still drive the visible skin. The scene retains 68 facial shape keys, shoulder, waist and hip controls, and optional [throat motion](docs/body-fit.md#throat-controls).
5. **Verify the delivered file.** [Checks](tools/check.py) reopen `Person.blend` and evaluate the neck seam at rest and through the six actions, plus hair, resources and clothing contacts. [Studio](tools/studio.py) renders nine views. [Review](tools/review.py) produces a local comparison page. These checks cover construction. Judge likeness against the references.

### Two ways to view a take

| Editable scene | Browser preview |
| --- | --- |
| Full groom, materials and a standing body pose | Separate walking and close-up meshes with baked lighting |
| Blink, happy, sad, surprise, concern and wink actions | Neutral plus five expressions, automatic blinks and speech |
| Nine studio views, including the collar, nape, hands and feet | Orbit, walk, turn and compare three portrait angles |

The [browser exporter](playground/export.py) samples the verified scene from multiple views. [Packing](playground/pack.py) builds the two detail levels. The [renderer](playground/actor.js) loads the selected portrait on demand. [Footstep planning](playground/locomotion.js) and [speech timing](playground/voice.js) run in the browser. Walking is separate from the saved standing pose. [Rebuild the Playground](docs/playground.md)

**[LipKit](docs/playground.md#lipkit)** turns a recording into six mouth controls for the browser or an editable Blender action. The optional offline audio model predicts 15 visual speech classes. Typed English uses a pronunciation dictionary and the timing events available from the device voice. The demo scenes above open in a neutral pose.

## Read this if you are an AI agent

1. Work from the HumanKit directory containing `person.py`. If given just a repo link, obtain a local checkout first. Read the [local casting skill](.agents/skills/humankit-cast/SKILL.md) directly. No global skill registration is needed.
2. Use the user's brief, attachments and existing character IDs. Choose **Create**, **Refit** or **Compare**. Only ask for a brief if none was supplied. Handle paths, JSON, commands and verification yourself.
3. For a build, run `python3 -B person.py --doctor --base Leif` first. Use `Mira` for that base and add `--actor ID` only for a refit. Resolve missing dependencies using [setup](docs/setup.md) before generating images. Compare can run with Python and existing verified takes.
4. Follow the skill through delivery. Respect requested approval points, preserve inputs and use a new output folder. Check `status.json` for `verified` and `complete`. Link the actual scene and review page, and report any limitations.

## Runtime and scope

- **Building locally** requires macOS for the current fresh face workflow, a coding agent with shell access, Python, Blender and the separate FaceKit and BodyKit workspaces. A text-only starting point also needs image generation. The checkout contains integration code, examples and documentation. Model weights and production assets are supplied separately.
- **Wardrobe** supports a fitted tee and trousers with adjustable colors. Reconstruction of arbitrary garments from photos is outside the current workflow.
- **Sharing** requires care with packed portraits and source assets. Review the embedded GNM and MHR notices and permissions for your inputs before distributing a scene.

[Runtime guide](docs/setup.md) · [Photo fitting and evaluation](docs/body-fit.md) · [Example specs](examples/) · [Local manual in Chinese](docs/local.zh-CN.md)

## License

HumanKit’s original source code is available under the [Zero-Clause BSD license (0BSD)](LICENSE). You can use, modify and redistribute it commercially without attribution. If you would like to credit the project, a link to [HumanKit by MohaElder](https://github.com/MohaElder/HumanKit) is appreciated.

The software comes without warranty. See the license for the liability disclaimer.

Third-party code, model weights, recordings, character assets and rendered media have separate terms. The 0BSD license covers the original software only. Check the [Playground credits](https://mohaelder.github.io/HumanKit/playground/credits.txt), the GNM and MHR notices embedded in the downloadable scenes and the rights to your own inputs before reuse.
