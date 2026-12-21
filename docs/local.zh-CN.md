# HumanKit · 本机操作手册

[返回项目入口](../README.md)

[打开 HumanKit Playground](https://humankit-playground.silky-rook-5783.chatgpt.site)（私有 GPT Site）。拖动旋转视角，滚轮或双指缩放。点选人物后按 Speak 播放台词。旁边的菜单可以输入自定义台词。[本地构建说明](playground.md)

此页中的素材链接指向原始制作环境。新克隆的仓库只包含代码、配置和文档，配置方法见 [Setup](setup.md)。

把 FaceKit 的可编辑头模接到 BodyKit 的全身模型，保留表情、发丝和 Gallery V38 身体材质。每次构建都保存一份独立的 Blender 场景，重新打开做检查，再用 Cycles 渲染九个机位。

**本机入口**　[角色对照](../builds/index.html) · [Agent Skill](../.agents/skills/humankit-cast/SKILL.md) · [BodyKit 原始交接](../../../../2026-12-19/he/outputs/BodyKit-Handoff/START_HERE.md)

### 身体照片拟合

给出身高和全身正面照，最好再提供同一站姿的侧面和背面。也可以用生成的全身三视图作为造型目标。把身体参考和脸部参考分目录存放，给构建命令追加 `--body-refs "$BODY_REF"`。用 `--fit-only` 可先试算身材参数。正面和侧面用于拟合，背面留作检查。报告中的轮廓宽度包含衣物，生成图只表达造型意图。[说明与验收方法](body-fit.md)

### 首次集成验证

| 本机 Blender 场景 | 输入 | 头皮到足底 | 颈部焊接点 | 本次用时 |
| --- | --- | --- | --- | --- |
| [TrialGarden](../builds/botanist/Person.blend) | 已验证头模 + Mira | 169.0 cm | 524 | 62 秒 |
| [HumanKitPilot](../builds/pilot/Person.blend) | [虚构飞行员四视图](../../work/cast-inputs/TrialPilot/sheet.png) 重新建头 + Leif | 176.1 cm | 512 | 344 秒 |
| [TrialChef](../builds/chef/Person.blend) | 已验证头模 + Leif | 182.2 cm | 534 | 137 秒 |

以上为单次运行的各阶段计时总和，包含 studio 九机位渲染，未含生成参考图的时间。三人均在中性姿态和六种表情峰值通过颈部检查。飞行员的灰发比参考更整齐，颈部的年龄细纹也比脸部弱。可在 [侧面近景](../builds/compare-collar.png) 和 [手部近景](../builds/compare-hand.png) 查看差异。

## 给下一个 agent

在这个仓库或上一级 FaceKit 工作区开启会话，可以直接说

> 用 $humankit-cast 做一个 40 岁左右的虚构成年灯塔管理员，短卷发，身高 178 cm，宽肩。先给我看造型四视图，确认后再做全身。给我 Blender 文件和颈部、手部近景。

已有头模时可以给出更短的指令

> 用 $humankit-cast 保留 TrialGarden 的头发、五官和表情，接到 169 cm 的 Mira 身体，墨绿上衣、深灰长裤。给我正侧面对照。

从文字开始时，agent 用 ImageGen 准备参考图并按需要确认造型。脚本从磁盘读取参考图，建模、检查和渲染在本机完成。为每个新角色留存原图、英文描述和生成提示词。身高与体型由角色设定指定，单张肖像无法提供这些测量值。

## 在本机运行

```sh
cd /Users/mohaelder/Documents/Codex/2026-12-18/yo/HumanKit
PY=/opt/homebrew/anaconda3/bin/python
"$PY" -B person.py examples/botanist.json --check-inputs
"$PY" -B person.py examples/botanist.json --quality proof --out builds/garden-01
"$PY" -B person.py examples/chef.json --quality studio --out builds/chef-01
"$PY" -B tools/review.py builds/garden-01 builds/chef-01 --out builds/comparison.html
```

输出目录必须是新路径。省略 `--quality` 使用 studio。proof 的全身图为 512 × 768，近景为 576 × 576。studio 分别为 1024 × 1536 和 1152 × 1152。两档都保留同一个层级的模型、面部绑定和发丝。

### 从新图片开始

准备一个输入目录，内含英文 `brief.txt`。只使用下列一种视图格式。

- 一张正方形的 `sheet.png`。四格等大，无边框和文字。左上正面、右上严格朝画面左方的侧面、左下朝左 45°、右下正面露齿微笑。前三格保持闭唇中性表情。保留完整头顶和下巴。
- 单独的正方形 `front.png` 和朝左的 `profile.png`。可以附加 `oblique.png` 和 `smile.png`。主要拟合使用正面和侧面。斜面帮助评估相机，微笑用作表情对照。

将自定义 JSON 放在本地 `builds/` 下，使用此前没有出现过的 actor ID。下面复用本机的虚构飞行员参考图，每次用新 ID 从头拟合。

```sh
mkdir -p builds
ID="Flight$(date +%Y%m%d%H%M%S)"
REF=../work/cast-inputs/TrialPilot
SPEC="builds/$ID.json"
sed "s/HumanKitPilot/$ID/g" examples/pilot.json > "$SPEC"
"$PY" -B person.py "$SPEC" --refs "$REF" --check-inputs
"$PY" -B person.py "$SPEC" --refs "$REF" --out "builds/$ID"
```

`--check-inputs` 检查本地路径和图片头信息，或核验已保存头模的 ID、版本、哈希和六个动作。实际解码、面部检测、几何拟合和视觉检查在之后进行。一旦角色头模生成成功，换身体或颜色时沿用该 ID，去掉 `--refs`，指定新的输出路径。如需单独选择发型，可先用 [FaceKit 技能](../../.agents/skills/facekit-cast/SKILL.md) 生成验证过的头模。

### 角色参数

参考 [botanist](../examples/botanist.json)、[chef](../examples/chef.json) 和 [pilot](../examples/pilot.json)。只需要 `actor`、`body.base` 和 `body.height_cm`。

| 参数 | 可用值及语义 |
| --- | --- |
| actor | 字母开头，最多 37 位 ASCII 字母、数字或下划线 |
| body.base | Leif 或 Mira，选择 MHR 体型和骨架起点 |
| body.height_cm | 145–205，目标身高。以合并后头皮最高点到足底的报告值为准 |
| body.shoulders / waist / hips | 各为 −1 到 1 的相对调整，默认 0。也可在场景中修改 |
| body.identity | 可选的 45 个 MHR 系数，每项 −3 到 3。留空时沿用所选体型 |
| wardrobe.knit / chino | 上衣和长裤的 #RRGGBB 色值 |
| skin_linear | 可选线性 RGB，每项 0.005 到 0.95。默认从头模颈部取色，再换算为 V38 的受限色彩倍率 |
| surface | V38 控件。Grain、Freckles、Warmth 为 0–1.6，Scatter、Nails 为 0–1，Vellus 为 0–1.55，Roughness 为 0.32–0.7，Hand relief、Foot relief 为 0–1.7 |

## 场景里有什么

- **头与表情**　FaceKit GNM v4 和 Hair Kit 3。保留原始头模的 UV、眼睛、毛发和 68 个 XR 形态键。隐藏的 `<actor> | Identity` 提供实时面部几何。可见的 `<actor> | Body` 用几何节点采样并焊接头颈，保持 Identity 的渲染开关关闭。六个动作在 Identity 的形态键数据上使用，名称为 `FaceKit | blink`、`happy`、`sad`、`wink`、`surprise` 和 `concern`，均带同一前缀。
- **身体**　MHR 1.2.2 LOD 0，固定站姿。在 `HumanKit | Controls` 的自定义属性中修改 shoulders、waist 和 hips，衣服随形。此版没有全身动画绑定，也没有把个人 Gallery 场景的 11 个体型控件移入通用模型。
- **皮肤**　从原版 Gallery V38 提取有效的上身、足部和绒毛节点，按 MHR 索引重建 `skin_rest` 和分区属性。下颈和躯干共用同一个着色节点组，保留 FaceKit 的面部细节。在 `36 | Surface` 上修改肤色、细纹、指甲、绒毛和手脚起伏。
- **衣服**　Knit 和 Chino 是可独立选中的临时试衣网格。当前遮挡区域及裤脚内的足踝衔接依赖它们。替换衣版需重建覆盖遮罩并复查脚踝。尚未实现从服装照片重建衣版、布料仿真和鞋履。

## 验收与复现

新建的输出目录含 `review.html`、`Person.blend`、`views/`、`job.json`、`status.json`、`checks.json` 和各阶段日志。新建头模时 FaceKit 还会记录 `outputs/FaceKit/gnm-cast/new/<ID>/case.json`。对照页通过相对路径读取本地文件，移动时保留目录结构。它会核验场景和九张图片的哈希。

`verified` 表示重开场景后的技术检查和渲染均成功。检查包括头发曲线、贴图打包、着色器驱动、脚底高度、颈部边、六种表情的峰值和复位、三项体型改动与衣服联动。相交检查覆盖中性姿态的颈部自身、颈部与领口、脚踝与裤脚。对照原参考图检查肖像、发际线、色差和身体比例，极端体型需单独确认。任意姿态、所有表情中间帧和整套衣服的无碰撞没有得到保证。

失败时查看 `status.json` 内的 stage 和同名日志。若停在 cast，另查 FaceKit 的 `new/<ID>/build.json`。保留现场，修正原因后使用新目录。运行 `"$PY" -B -m unittest discover -s tests` 可执行不依赖 Blender 的入口测试。

## 仓库边界

此仓库跟踪集成代码、技能、测试和示例参数。构建依赖下列已安装的工作区，单独克隆仓库需要另行配置。使用本机 Blender 5.1.2、Python 3.11+、NumPy、SciPy、PyTorch 以及 FaceKit 自带运行环境。

| 环境变量 | 本机默认值和所需内容 |
| --- | --- |
| FACEKIT_ROOT | 仓库上一级 `yo`，含 `outputs/FaceKit/gnm-cast`、其工作模型和 Python 环境 |
| BODYKIT_ROOT | `/Users/mohaelder/Documents/Codex/2026-12-19/he`，含 `work/flow6/PalmLab`、`work/body35` 和 `outputs/body38/Gallery-V38.blend` |
| HUMANKIT_PYTHON | `/opt/homebrew/anaconda3/bin/python`，供 MHR、网格拟合与试衣程序使用 |
| BLENDER | `/Applications/Blender.app/Contents/MacOS/Blender` |

照片、权重、生成的场景、原始工具包和缓存留在本机。场景保留 GNM 和 MHR 许可文本及可能含个人素材的打包资源。对外分享前查看 [FaceKit 素材与许可清单](../../outputs/FaceKit/gnm-cast/PUBLISHING.md)，并检查身体资产及输入图的授权。
