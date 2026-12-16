"""Assemble the two local benchmark comparisons after rendering and LPIPS."""

import hashlib
import json
import math
import shutil
import sys
from html import escape
from pathlib import Path


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def table(head, rows):
    def row(values, tag):
        return "<tr>" + "".join(f"<{tag}>{escape(str(x))}</{tag}>" for x in values) + "</tr>"

    return (
        '<div class="scroll"><table><thead>'
        + row(head, "th")
        + "</thead><tbody>"
        + "".join(row(x, "td") for x in rows)
        + "</tbody></table></div>"
    )


def picture(path, label):
    return f'<figure><img loading="lazy" src="{path}" alt="{label}"><figcaption>{label}</figcaption></figure>'


def bundle(root, key):
    folder = root / key
    filename = "Three-Sheep" if key == "sheep" else "European-Villa"
    for ext in (".blend", ".png"):
        shutil.copyfile(
            root.parent / "blender" / "extreme" / (filename + ext), folder / (filename + ext)
        )
    data = []
    for label in ("before", "after"):
        sub = folder / label
        record = read(sub / "stats.json")
        if hashlib.sha256((sub / "model.glb").read_bytes()).hexdigest() != record["sha256"]:
            raise ValueError("Model changed")
        for view, lp in zip(record["views"], read(sub / "lpips.json"), strict=True):
            if not all(math.isfinite(x) for x in (view["iou"], view["ssim"], lp)):
                raise ValueError("Missing metric")
            view.update(
                lpips=lp,
                passed=view["iou"] >= 0.75 and view["ssim"] >= 0.70 and lp <= 0.30,
                p1_metrics=view["iou"] >= 0.93 and view["ssim"] >= 0.85 and lp <= 0.10,
            )
        data.append(record)
    a, b = data
    for field in ("source_sha", "input_sha", "seed", "selected"):
        if a[field] != b[field]:
            raise ValueError("Different " + field)
    first = root.parent / "extreme-01" / key / "after" / "stats.json"
    if first.exists():
        v = read(first)
        if v["source_sha"] == a["source_sha"]:
            b["trial"] = {k: v[k] for k in ("id", "views", "generation", "physical")}
    return filename, dict(before=a, after=b, manual="pending")


def section(root, key, title):
    file, d = bundle(root, key)
    a, b = d["before"], d["after"]
    sel = b["selection"]
    g = b["generation"]
    heading = f"{len(b['source_sha'])} 张原图 · 共 {g['views']} 视图 · 种子 {b['seed']} · 获选 {sel['winner'].upper()}"
    s = f"""<section id="{key}"><p class="eyebrow">{heading}</p><h2>{title}</h2>
    <nav><a href="{key}/{file}.blend">Blender 工程</a><a href="{key}/after/model.glb">获选 GLB</a>
    <a href="{key}/before/model.glb">旧版 GLB</a><a href="{key}/{file}.png">Blender 渲染图</a></nav>"""
    for i, (old, new) in enumerate(zip(a["views"], b["views"], strict=True)):
        if old["camera"] != new["camera"]:
            raise ValueError("Different cameras")
        angle, pitch = new["camera"]
        status = "基础三项达标" if new["passed"] else "基础未达标"
        if i == 0:
            status += " · P1 指标达标" if new["p1_metrics"] else " · P1 指标未达标"
        s += f'<h3>固定机位　{angle}° / {pitch}°　<em>{status}</em></h3><div class="grid">'
        s += (
            picture(f"{key}/photo{i}.png", "原图 · 前景")
            + picture(f"{key}/before/aligned{i}.png", "精细 · 旧版")
            + picture(f"{key}/after/aligned{i}.png", "极致质量")
            + "</div>"
        )
        rows = []
        for name, k in [
            ("轮廓 IoU ↑", "iou"),
            ("结构 SSIM ↑", "ssim"),
            ("感知 LPIPS ↓", "lpips"),
            ("边缘 F1 ↑", "edge"),
            ("色差 MAE ↓", "mae"),
        ]:
            rows.append([name, f"{old[k]:.4f}", f"{new[k]:.4f}", f"{new[k] - old[k]:+.4f}"])
        s += table(["固定机位", "精细", "极致质量", "变化"], rows)
    s += "<aside>"
    if "trial" in b:
        trial = b["trial"]
        s += f"首轮极致质量的正面 SSIM 为 {trial['views'][0]['ssim']:.3f}。"
        if key == "villa":
            s += f"右前方 IoU 为 {trial['views'][1]['iou']:.3f}。"
    if key == "sheep":
        s += "背面补色后仍比正面暗，羊身和底座有小孔，需核对羊腿、羊角与云纹之间的连接。背面缺少真实参照。"
    else:
        s += "最终候选进深缩至原来的 80%。窗格和正立面更清楚，但两处轮廓指标均低于旧版。右前方屋顶高度、立柱和楼层透视偏差明显，薄层增加。用于正面展示时仍需检查栏杆和树木。"
    s += "</aside>"
    s += f"""<h3>24 向检查</h3><div class="turn" data-key="{key}">
    <label>方位 <input aria-label="方位" type="range" min="0" max="23" step="1" value="0"> <output>0°</output></label>
    <label><input type="checkbox"> 素模</label><div class="duo">"""
    s += (
        picture(key + "/before/spin0.jpg", "精细")
        + picture(key + "/after/spin0.jpg", "极致质量")
        + "</div></div>"
    )
    s += "<h3>几何与资源</h3>"
    rows = []
    for field, name in [
        ("faces", "三角面"),
        ("components", "连通体"),
        ("boundary", "边界边"),
        ("nonmanifold", "非流形边"),
        ("intersections", "相交三角面 · 原坐标"),
        ("normalized_intersections", "相交三角面 · 归一化"),
        ("detached", "悬离部件"),
        ("genus", "亏格"),
        ("thin", "薄层占比"),
        ("closed", "闭合"),
        ("winding", "绕序一致"),
        ("supported", "底部支撑"),
    ]:
        vals = [x["physical"][field] for x in (a, b)]
        if field == "thin":
            vals = [f"{v:.2%}" if v is not None else "无法评估" for v in vals]
        if isinstance(vals[0], bool):
            vals = ["是" if v else "否" for v in vals]
        rows.append([name, *vals])
    for k, name in [
        ("steps", "获选步数 SS / SLAT"),
        ("peak_mib", "采样峰值 MiB"),
        ("seconds", "生成用时 s"),
    ]:
        rows.append([name, a["generation"][k], g[k]])
    rows.append(["自动修复", a["repair"]["reason"], b["repair"]["reason"]])
    s += table(["项目", "精细", "极致质量"], rows)
    s += "<details open><summary>采样与候选</summary>"
    ss = b["structures"]
    s += table(
        ["结构", "种子", "步数", "引导基值", "体素数", "轮廓分", "进入精修"],
        [
            [
                x["id"],
                x["seed"],
                x["steps"],
                x["cfg"],
                x["cells"],
                round(x["score"], 5),
                "是" if x["id"] in ss["selected"] else "否",
            ]
            for x in ss["trials"]
            if "score" in x
        ],
    )
    s += table(
        ["候选", "结构", "几何异常项", "薄层", "贴图后评分", "综合评分"],
        [
            [
                c["candidate"],
                c["ss"],
                c["faults"],
                f"{c['audit']['thin']:.2%}",
                round(c["visual"], 5),
                c["score"],
            ]
            for c in sel["candidates"]
        ],
    )
    s += '<div class="duo">'
    for c in sel["candidates"]:
        p = key + "/after/" + c["candidate"]
        s += f'<a href="{p}.glb">' + picture(p + ".jpg", c["candidate"].upper() + " · GLB") + "</a>"
    s += "</div></details>"
    for lab, item in [("before", a), ("after", b)]:
        s += f'<p><a href="{key}/{lab}/stats.json">{item["profile"]} · {item["id"]}</a></p>'
    return s + "</section>", d


HEAD = """<!DOCTYPE html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Forma · TRELLIS 两阶段采样对照</title>
<style>
*{box-sizing:border-box}body{background:#f5f4ef;color:#202c34;font:16px/1.65 system-ui,sans-serif;margin:auto;max-width:1100px;padding:4vw}
h1,h2,h3{line-height:1.3}h1{font-size:clamp(30px,5vw,62px);letter-spacing:-.04em}
h2{font-size:2em;margin:6px 0 20px}h3{margin-top:36px}em,.eyebrow{font-style:normal;color:#935029;font-weight:600}
section,header{border-top:2px solid #243e44;padding:20px 0;margin-bottom:30px}
nav{display:flex;gap:18px;flex-wrap:wrap}a{color:#066861;text-underline-offset:4px;overflow-wrap:anywhere}
.grid,.duo{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}.duo{grid-template-columns:1fr 1fr}
img{width:100%;height:auto;display:block}figure{margin:0;min-width:0}figcaption{padding:7px;text-align:center;font-size:14px}
.scroll{overflow:auto;margin:16px 0}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;font-size:15px}
td,th{text-align:right;padding:8px;border-bottom:1px solid #d2d9d5;white-space:nowrap}th{background:#e2e8e5}td:first-child,th:first-child{text-align:left}
aside{padding:18px;border-left:4px solid #ad6938;background:#f6e9db}summary,label{cursor:pointer;padding:10px 0;font-weight:600}label{display:inline-block;margin-right:18px}input{vertical-align:middle;accent-color:#066861}
@media(max-width:600px){.grid{grid-template-columns:1fr}td,th{font-size:13px}}
</style><header><p class="eyebrow">FORMA　/　TRELLIS IMAGE LARGE　·　RTX 4060 8 GB</p>
<h1>两阶段采样对照</h1><p>两组模型均使用同一组参考图、视角和起始种子。旧版取自已归档的精细模式，本轮比较极致质量的最终成品。未见面及实物结构仍待人工验收。</p>
<nav><a href="#sheep">三羊雕塑</a><a href="#villa">欧式别墅</a><a href="#method">测量方法</a><a href="summary.json">完整数据</a></nav></header>"""

TAIL = """<section id="method"><h2>测量方法与局限</h2>
<p>仅以原图为验收参照。重复使用输入图进行贴图和比对，不能据此推断未见面的准确度。前景裁切、固定背景、正交投影，384 × 384。采用视图标签角度，不再搜索最佳机位。真实相机的焦距和俯仰未知。环绕图每隔 15°，仰角 10°。</p>
<p>P1 展示目标要求正面 IoU ≥ 0.93、SSIM ≥ 0.85、LPIPS ≤ 0.10。两组均未达到，且无独立留出照片。三羊仅有正面参照，别墅最差实拍机位为右前方。</p>
<p>各机位独立判定。IoU ≥ 0.75、SSIM ≥ 0.70、LPIPS ≤ 0.30 需同时满足。SSIM 取前景并集的灰度均值，LPIPS 使用 SqueezeNet v0.1 和全图，MAE 取重合区域。边缘 F1 衡量细节位置。候选评分另用拟合机位，优先选择几何无异常者，结合原始模型、贴图效果和薄层惩罚。</p>
<p>相交数为 MeshFix 标记的三角面数。旧版别墅在原坐标和归一化后结果不同，近共面判定对浮点舍入敏感。薄层为最长边归一化到 2 后，八个机位有效射线中前后表面距离小于 0.01 的平均比例。闭合网格仍可能有贯通孔、粘连或比例错误。</p>
<p>耗时覆盖采样、精修和烘焙，不含后续自动修复和 Blender 导入。峰值为 PyTorch 采样阶段的已分配显存，未计桌面、驱动与其他进程。本次同时调整采样、几何和纹理，仅说明这两组样例的端到端变化。</p></section>
<script>
document.querySelectorAll('.turn').forEach(box=>{
 const [angle,clay]=box.querySelectorAll('input');
 box.oninput=()=>{
 box.querySelector('output').value=angle.value*15+'°';
 box.querySelectorAll('img').forEach((img,i)=>{
 img.src=[box.dataset.key,i?'after':'before',(clay.checked?'solid':'spin')+angle.value+'.jpg'].join('/');
 });
 };
});
</script></html>"""


def main(root):
    html = HEAD
    results = {}
    for key, title in (("sheep", "三羊雕塑"), ("villa", "欧式别墅")):
        body, results[key] = section(root, key, title)
        html += body
    (root / "summary.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf8"
    )
    (root / "index.html").write_text(html + TAIL, encoding="utf8")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
