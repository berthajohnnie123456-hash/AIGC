"""Create a local visual report from the two recorded retopology branches."""

import json
import re
import shutil
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

OUT = Path(__file__).resolve().parents[1] / "outputs"
HEAD = """<!doctype html><html lang="zh-CN"><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Forma · 原图与局部重拓扑对照</title>
<style>
body{margin:auto;max-width:1100px;padding:4vw;color:#203437;background:#f6f7f5;font:16px/1.7 system-ui,sans-serif}
h1{font-size:clamp(26px,4vw,54px);letter-spacing:-.04em;margin:6px 0 18px}section{padding:22px 0;border-top:1px solid #bccbc8;margin:30px 0}a{color:#00675c;font-weight:600}
strong{color:#00675c}nav{display:flex;gap:18px;flex-wrap:wrap}figure{margin:0;text-align:center}img{width:100%;display:block}
.pair,.grid{display:grid;gap:12px;grid-template-columns:repeat(2,1fr)}.grid{grid-template-columns:repeat(3,1fr)}
.crop{overflow:hidden;aspect-ratio:1}.crop img{width:100%;height:100%}
.cards{background:white;border-radius:14px;padding:20px;margin-top:18px}
.scroll{overflow:auto}table{border-collapse:collapse;white-space:nowrap;width:100%;font-variant-numeric:tabular-nums}
td,th{text-align:right;border-bottom:1px solid #d4dedb;padding:8px}th:first-child,td:first-child{text-align:left}
.over{display:grid}.over img{grid-area:1/1}input{width:100%;accent-color:#00675c}
small{overflow-wrap:anywhere}figcaption{padding:6px;font-size:14px}
@media(max-width:650px){.grid,.pair{grid-template-columns:1fr}}
</style><strong>FORMA　/　BLENDER 5.3　/　LOCAL REVIEW</strong><h1>原图与局部重拓扑对照</h1>
<p>两组模型从极致质量成品开始，各运行三轮。三羊采用自动建议框，别墅使用手工多边形。每轮固定相机复检，R0 为原件，R3 为交付版。两组均保留了原有顶点、UV 和贴图。</p>
<nav><a href="#sheep">三羊雕塑</a><a href="#villa">欧式别墅</a><a href="#method">判定方法</a><a href="summary.json">复检数据</a></nav>"""


def section(dest, key, uid):
    folder = OUT / uid / "retopo/1"
    state = json.loads((folder / "state.json").read_text(encoding="utf8"))
    rows = state["versions"][:4]
    if len(rows) != 4 or any(
        not r["accepted"] or r["number"] != n or (n and r["parent"] != n - 1)
        for n, r in enumerate(rows)
    ):
        raise ValueError("Expected original and three verified rounds")
    target = dest / key
    target.mkdir(parents=True, exist_ok=True)
    for n in (0, 3):
        src = folder / "versions" / str(n)
        for p in src.iterdir():
            if p.name in ("model.glb", "model.blend") or re.fullmatch(
                "[0-5]-(ref|render|heat|outline|wire|risk).png|clay-[0-7].jpg", p.name
            ):
                shutil.copyfile(p, target / f"r{n}-{p.name}")
    title = "三羊雕塑 · 右侧羊头" if key == "sheep" else "欧式别墅 · 左侧拱窗与立柱"
    note = (
        "羊头附近的布线更均匀。底座贯通孔和背面色差未处理。"
        if key == "sheep"
        else "左侧窗框周围的三角形更均匀。斜视图的透视偏差仍然明显。"
    )
    total = sum(row["edit"]["flips"] for row in rows[1:])
    s = f"""<section id="{key}"><h2>{title}</h2><p><strong>{total} 次换边 · 0 处补孔 · 0 个选区外面变化</strong>　{note}</p>
    <nav><a href="{key}/r3-model.blend">R3 Blender</a><a href="{key}/r3-model.glb">R3 GLB</a>
    <a href="{key}/r0-model.glb">原件 GLB</a><a href="http://127.0.0.1:8000/?retopo={uid}&amp;iteration=1">本机对照台</a></nav>
    <div class="cards"><h3>局部布线</h3><div class="pair">"""
    poly = rows[-1]["plan"]["polygon"]
    x, y = [
        min(1, max(0, (sum(col) / len(col) * 2.5 - 0.5) / 1.5)) * 100
        for col in zip(*poly, strict=True)
    ]
    for n in (0, 3):
        s += f'<figure><div class="crop"><img src="{key}/r{n}-0-wire.png" style="transform:scale(2.5);transform-origin:{x}% {y}%" alt="R{n} 布线"></div><figcaption>R{n} · 2.5 倍局部</figcaption></figure>'
    s += '</div><div class="scroll"><table><tr><th>版本</th><th>选中面</th><th>换边</th><th>局部质量 ↑</th><th>相交面</th><th>开放边</th><th>薄层</th></tr>'
    for row in rows:
        e, t = row["edit"], row["stats"]
        change = f"{e['quality_before']:.4f} → {e['quality_after']:.4f}" if e else "原件"
        s += f"<tr><td>R{row['number']}</td><td>{e['selected'] if e else '—'}</td><td>{e['flips'] if e else '—'}</td><td>{change}</td><td>{t['intersections']}</td><td>{t['boundary']}</td><td>{t['thin']:.3%}</td></tr>"
    s += "</table></div></div>"
    for i, view in enumerate(rows[0]["views"]):
        if view["origin"] == "generated":
            continue
        a, b = view["metrics"], rows[-1]["views"][i]["metrics"]
        yaw, pitch = view["camera"]
        s += f"""<div class="cards"><h3>原图对照 · {yaw}° / {pitch}°</h3>
        <p>轮廓 IoU　{a["iou"]:.5f} → {b["iou"]:.5f}　　SSIM　{a["ssim"]:.5f} → {b["ssim"]:.5f}</p>
        <div class="grid"><figure><div class="over"><img src="{key}/r3-{i}-render.png" alt="模型"><img style="opacity:.5" src="{key}/r3-{i}-ref.png" alt="参考图"></div>
        <figcaption>原图透明叠加<input type="range" value="50" aria-label="参考图比例" oninput="this.closest('figure').querySelector('img:last-child').style.opacity=this.value/100"></figcaption></figure>
        <figure><img src="{key}/r3-{i}-outline.png" alt="轮廓"><figcaption>青色为原图，橙色为模型</figcaption></figure>
        <figure><img src="{key}/r3-{i}-heat.png" alt="误差"><figcaption>越接近红色偏差越大</figcaption></figure></div></div>"""
    s += '<details><summary>查看 R3 八向素模</summary><div class="grid">'
    for i in range(8):
        s += f'<figure><img loading="lazy" src="{key}/r3-clay-{i}.jpg" alt="素模"><figcaption>{i * 45}°</figcaption></figure>'
    s += f"</div></details><small>任务 {uid} · 人工验收待定</small></section>"
    return s, dict(id=uid, versions=rows, manual="pending")


def main(sheep, villa):
    dest = OUT / "retopo-review"
    dest.mkdir(exist_ok=True)
    html = HEAD
    data = {}
    for key, uid in (("sheep", sheep), ("villa", villa)):
        part, data[key] = section(dest, key, uid)
        html += part
    html += """<section id="method"><h2>判定方法</h2>
    <p>正交投影，640 × 640。自动局部配准后锁定各机位，原图和渲染共用背景。只对原图进行外观判定，推断视图供观察。这里的 SSIM 与旧版 384 像素基准不宜直接比较。</p>
    <p>局部质量是可见选区内三角形的 4√3 × 面积 / 三边长度平方和的均值，正三角形为 1。每轮重新计算可见面，选中数量会略变。换边保持顶点位置，外观变化很小。闭合网格仍可能保留设计孔洞或推断错误。</p>
    <p>每轮检查选区外索引、UV、顶点、贴图、闭合性、支撑、薄层、自相交和原图投影。两组均用当前对话分析后在本机执行。云端对话接口用模拟响应验证。独立缺面网格实测补回一处小孔，基准模型没有开放边。未进行全模型四边面重建或未见区域的实物验收。</p></section></html>"""
    (dest / "index.html").write_text(html, encoding="utf8")
    (dest / "summary.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8"
    )
    for url in re.findall('(?:src|href)="([^"]+)"', html):
        if not url.startswith(("#", "http")) and not (dest / url).is_file():
            raise ValueError(url)
    archive = OUT / "Forma-Retopo.zip"
    with ZipFile(archive, "w", compression=ZIP_DEFLATED, compresslevel=2) as z:
        for path in dest.rglob("*"):
            if path.is_file() and path.suffix in {
                ".html",
                ".json",
                ".jpg",
                ".png",
                ".glb",
                ".blend",
            }:
                z.write(path, path.relative_to(dest))
        z.write(OUT / "blender/forma_agent.zip", "forma_agent.zip")
    with ZipFile(archive) as z:
        assert not z.testzip()
        print("REPORT_OK", len(z.namelist()), archive.stat().st_size)


if __name__ == "__main__":
    main(*sys.argv[1:])
