"""Compare matching Cycles views of verified local takes in an offline browser."""

import argparse
import hashlib
import json
import os
from html import escape
from pathlib import Path
from urllib.parse import quote

VIEWS = {
    "portrait": "肖像",
    "front": "全身",
    "three-quarter": "斜侧",
    "side": "正侧",
    "back": "背面",
    "collar": "领口",
    "nape": "后颈",
    "hand": "手部",
    "feet": "足部",
}


def read(file):
    return json.loads(file.read_text())


def verify(folder):
    job = read(folder / "job.json")
    state = read(folder / "status.json")
    checks = read(folder / "checks.json")
    if (
        state["status"] != "verified"
        or not checks["passed"]
        or set(state["views"]) != VIEWS.keys()
    ):
        raise ValueError(f"Unverified take {folder}")
    for key, sha in {**state["views"], "scene": state["scene_sha256"]}.items():
        file = (
            folder / "Person.blend"
            if key == "scene"
            else folder / "views" / (key + ".png")
        )
        with file.open("rb") as handle:
            if hashlib.file_digest(handle, "sha256").hexdigest() != sha:
                raise ValueError(
                    f"Changed file {file}. Review the modified take separately."
                )
    return job, checks


def card(folder, output, number):
    job, checks = verify(folder)
    label = escape(job["actor"])
    base = escape(job["body"]["base"])
    prefix = quote(os.path.relpath(folder, output.parent))
    return f"""<article>
  <a class="image" href="{prefix}/views/portrait.png" data-src="{prefix}/views/"><img src="{prefix}/views/portrait.png" alt="{label}"></a>
  <div class="details"><div><small>{number:02d}　/　{base}　 {checks["bare_scalp_height_cm"]:.1f} cm</small>
  <h2>{label}</h2></div>
  <a class="file" href="{prefix}/Person.blend">.blend ↗</a></div>
  <div class="meta"><span>颈部焊接 {checks["neck"]["welded"]} 点　·　{len(checks["actions"])} 个表情</span><a href="{prefix}/checks.json">检查报告</a></div>
  </article>"""


PAGE = """<!doctype html>
<html lang="zh-Hans"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>HumanKit · 角色对照</title>
<style>
*{box-sizing:border-box}
body{margin:0 auto;padding:clamp(18px,3.8vw,72px);background:#f7f7f4;color:#20231f;font:15px/1.4 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;max-width:2050px}
header,.details,.meta,nav{display:flex;align-items:center;justify-content:space-between;gap:12px}
header{align-items:baseline;border-bottom:1px solid #c9ccc7;padding-bottom:20px}
h1{letter-spacing:-.055em;font-size:clamp(32px,4.5vw,70px);font-weight:600;line-height:1;margin:0}
h1 i{font:400 .42em Georgia,serif;letter-spacing:-.035em;color:#50544e}
small,.caption{color:#59625a;font-size:12px;letter-spacing:.055em;font-variant-numeric:tabular-nums}
nav{flex-wrap:wrap;justify-content:flex-start;gap:6px;margin:24px 0}
button{background:transparent;border:1px solid #c8ccc6;color:inherit;border-radius:40px;font:inherit;cursor:pointer;padding:8px 19px}
button:hover{border-color:#222}
button[aria-pressed=true]{background:#243d35;color:white;border-color:#243d35}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(320px,100%),1fr));gap:32px clamp(14px,1.5vw,30px)}
article{min-width:0}
a{color:inherit;text-underline-offset:3px;text-decoration-thickness:1px;text-decoration-color:#a2aaa3}
a:hover{color:#087c5b}
.image{display:block;background:#d2d5d7;cursor:zoom-in}
img{width:100%;height:auto;display:block;object-fit:contain;max-height:74vh}
.details{padding:18px 0 12px}
.file{font-size:14px}
h2{letter-spacing:-.035em;font-size:clamp(21px,2vw,30px);font-weight:550;line-height:1.2;margin:5px 0 0;overflow-wrap:anywhere}
.meta{border-top:1px solid #d5d7d2;color:#59625a;padding:12px 0 0;font-size:13px}
footer{margin-top:38px;font-size:13px;color:#59625a}
@media(max-width:720px){header{flex-wrap:wrap}.caption{font-size:11px}nav{margin:18px 0;gap:5px}button{font-size:14px;padding:6px 13px}h1{font-size:35px}}
</style>
<header><h1>HumanKit <i> / Casting</i></h1><span class="caption">FACEKIT　×　BODYKIT　 /　 GALLERY V38</span></header>
<nav aria-label="同步视角">__TABS__</nav>
<main>__CARDS__</main>
<footer>Blender Cycles 原始渲染　·　点击查看原图　·　身高按脚底到头皮测量　·　静态站姿</footer>
<script>
const tabs=document.querySelectorAll("button");
function show(view){
  tabs.forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.view===view)));
  document.querySelectorAll(".image").forEach(a=>{
    a.href=a.firstElementChild.src=a.dataset.src+view+".png";
  });
}
tabs.forEach(b=>b.onclick=()=>{show(b.dataset.view);history.replaceState(null,"","#"+b.dataset.view)});
const selected=Array.from(tabs).find(b=>b.dataset.view===location.hash.slice(1));
if(selected)show(selected.dataset.view);
</script></html>"""


def write_review(takes, output):
    if output.suffix.lower() != ".html":
        raise ValueError("Expected an HTML output file")
    cards = "\n".join(card(folder, output, i) for i, folder in enumerate(takes, 1))
    tabs = "".join(
        f'<button data-view="{k}" aria-pressed="{str(k == "portrait").lower()}">{v}</button>'
        for k, v in VIEWS.items()
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(PAGE.replace("__TABS__", tabs).replace("__CARDS__", cards))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("takes", nargs="+", type=Path)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    write_review(args.takes, args.out)
    print(args.out.resolve())


if __name__ == "__main__":
    main()
