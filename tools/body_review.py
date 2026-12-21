"""Compare untouched local images at the same visible height in a browser."""

import argparse
import os
from html import escape
from pathlib import Path
from urllib.parse import quote

import numpy as np
from PIL import Image, ImageOps

from body_eval import proportions
from body_refs import mask_for, observe
from review import read, verify


def panel(folder, view, record, page):
    source = folder / record["file"]
    column = record["column"]
    mask, top, bottom = mask_for(source, column, view == "profile")
    with Image.open(source) as f:
        w, h = ImageOps.exif_transpose(f).size
    offset = (
        sum(len(a) for a in np.array_split(np.arange(w), 3)[:column])
        if column is not None
        else 0
    )
    center = np.median(np.where(mask)[1]) + offset
    scale = 91 / (bottom + 1 - top)
    link = quote(os.path.relpath(source, page.parent))
    style = f"height:{scale*h:.5f}%;top:{4.5-scale*top:.5f}%;transform:translateX({-100*center/w:.5f}%)"
    # Use a clip path so adjacent figures in a sheet cannot enter this panel.
    style += f";clip-path:inset(0 {100*(w-offset-mask.shape[1])/w:.4f}% 0 {100*offset/w:.4f}%)"
    return f'<a class="photo" href="{link}" data-shot="{view}"><img alt="{view}" src="{link}" style="{style}"></a>'


def card(title, caption, folder, obs, views, page):
    data = proportions(obs)

    def metric(key):
        return f"{data[key]:.2f}" if key in data else "—"

    panels = "".join(panel(folder, v, obs["views"][v], page) for v in views)
    return f"""<article><h2>{escape(title)} <small>{escape(caption)}</small></h2>
    <div class="frame">{panels}</div><div class="metrics">
    <span>头身比 <b>{metric("visible_heads_tall")}</b></span>
    <span>肩宽 / 头宽 <b>{metric("shoulder_to_head_width")}</b></span>
    </div></article>"""


def build(refs, take, page, before=None):
    job, _ = verify(take)
    expected = read(take / "body-fit.json")["references"]
    height = job["body"]["height_cm"]
    ref = observe(refs, height)
    if ref != expected:
        raise ValueError("Body reference changed since the fit")
    views = list(ref["views"])
    cards = []

    def render(label, folder, item):
        h = item["body"]["height_cm"]
        return card(
            label,
            f"Cycles · {h:g} cm",
            folder / "views",
            observe(folder / "views", h),
            views,
            page,
        )

    if before:
        old, _ = verify(before)
        if (old["actor"], old["sha256"]) != (job["actor"], job["sha256"]):
            raise ValueError("Choose a comparison with the same validated head")
        cards.append(render("原版", before, old))
    title = {
        "generated": "生成参考",
        "render": "渲染参考",
        "photo": "实拍参考",
        "unspecified": "参考图",
    }[ref["source"]]
    cards.append(card(title, f"目标 · {height:g} cm", refs, ref, views, page))
    cards.append(render("拟合后", take, job))
    labels = {"front": "正面", "profile": "侧面", "back": "背面"}
    tabs = "".join(f'<button data-view="{v}">{labels[v]}</button>' for v in views)
    content = HTML.replace("__CARDS__", "".join(cards)).replace("__TABS__", tabs)
    with page.open("x", encoding="utf-8") as f:
        f.write(content)


HTML = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>HumanKit · 身体比例对照</title><style>
*{box-sizing:border-box}
body{margin:0 auto;max-width:1620px;background:#f5f5f1;color:#1e312e;padding:20px 26px;font:15px -apple-system,BlinkMacSystemFont,sans-serif}
header,nav,h2,.metrics{display:flex;align-items:center;justify-content:space-between;gap:10px}
h1{font-size:25px;letter-spacing:-1px;margin:0;font-weight:650}
i{font:italic 24px Georgia;color:#588071;letter-spacing:-.9px}
button{font:inherit;padding:7px 18px;border:1px solid #c6ccc2;background:transparent;color:inherit;cursor:pointer;border-radius:28px}
button[aria-pressed=true]{background:#204339;color:white;border-color:#204339}
main{display:flex;gap:14px;justify-content:center;border-top:1px solid #d4d8cf;margin-top:18px}
article{flex:1;max-width:550px}h2{margin:14px 0 10px;font-size:18px;font-weight:600}
small,footer{font-size:13px;color:#626e65;font-weight:400}
.frame{height:min(70vh,66vw);position:relative;overflow:hidden;border-radius:8px;background:#d9dedd}
.photo{display:none;position:absolute;inset:0;overflow:hidden;cursor:zoom-in}
.photo[aria-current=true]{display:block}
img{position:absolute;left:50%;width:auto;max-width:none}
.metrics{padding:12px 0;color:#445448;font-size:14px;border-bottom:1px solid #d4d8cf}
b{color:#172920;font-size:20px;font-weight:550;letter-spacing:-.5px;font-variant-numeric:tabular-nums;margin-left:5px}
footer{margin-top:12px;line-height:1.55}
@media(max-width:740px){
body{padding:14px 9px}header{flex-wrap:wrap}main{gap:5px;margin-top:12px}
nav{gap:3px}h1,i{font-size:20px}button{padding:5px 11px;font-size:13px}
h2,.metrics{align-items:start;flex-direction:column;gap:4px}h2{font-size:14px}small,.metrics{font-size:11px}b{font-size:13px;margin:0}footer{font-size:11px}}
</style><header><h1>HumanKit <i> / Body fit</i></h1><nav>__TABS__</nav></header>
<main>__CARDS__</main><footer>按发顶到脚底等高显示，点击查看原图。头身比按侧面发顶到下巴估算，肩宽取正面上臂外轮廓的分段均值。背面仅供核对。</footer>
<script>
const buttons=[...document.querySelectorAll("button")];
function show(v){
 buttons.forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.view===v)));
 document.querySelectorAll(".photo").forEach(p=>p.setAttribute("aria-current",String(p.dataset.shot===v)));
}
buttons.forEach(b=>b.onclick=()=>{show(b.dataset.view);history.replaceState(null,"","#"+b.dataset.view)});
show(buttons.find(b=>b.dataset.view===location.hash.slice(1))?.dataset.view||"front");
</script></html>"""


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("take", type=Path)
    p.add_argument("--body-refs", type=Path, required=True)
    p.add_argument("--before", type=Path)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    build(args.body_refs, args.take, args.out, args.before)
