"""Build the offline benchmark dashboard from recorded runs."""

import base64
import json
from pathlib import Path

from inputs import OUT, ROOT, SOURCES

notes = {
    "sheep": dict(
        note="旧版底座偏窄，羊身和右侧小羊有大面积黑斑。历史 Tripo 的羊角卷曲、蹄部和底座浮雕层次更清楚。切到白模可见，成品的一部分细节来自贴图。",
        findings=[
            "成品保留三只羊与底座，轮廓仍低于历史 Tripo。两只小羊的脸部和底座宽度经过本样本专用校正。"
        ],
        unknown="单张照片没有背面信息。背部体积来自模型补全，按可见青铜色调整了暗部。背面的纹饰、羊腿与腹部连接仍缺少依据，色彩过渡比正面平。",
        selection="C5 的轮廓和图像综合分最高。调整小羊头部、底座与暗面后再展开 UV，保留了已观察到的高光，换光时高光不会完全跟随光源。",
    ),
    "villa": dict(
        note="历史输入把正面和右前方照片拼在一起。旧版带深色底板和重复楼层，历史 Tripo 形成上下两栋分离建筑。本轮拆成两张独立视图，重建同一栋别墅。输入不同，不能据此推断两款引擎的普遍性能。",
        findings=[
            "主体比例和中轴改善，屋檐两侧仍有缺口，阳台栏杆与窗花主要由纹理呈现。建筑高度与纵深按参考图做过人工标定。",
            "与轮廓相比，窗框、檐线和侧墙投影仍有明显偏差。照片有透视，正交相机难以同时配准两张图，融合时优先保留正立面。",
        ],
        unknown="参考图能约束前立面和部分右墙。后立面重复窗列是模型按已有线索补全，左墙、屋顶背坡和真实进深未经实测。没有室内重建。",
        selection="C2 在 49,538 个活跃格时触发原有保护。后续改成全局降采样至 35,000 格以内。C3 从 48,053 格压到 33,726 格，保留两侧结构，按双视角平均分择优。",
    ),
}


def read(path: Path):
    return json.loads(path.read_text(encoding="utf8"))


def collect(name: str) -> dict:
    folder = OUT / name
    bake = read(folder / "bake.json")
    winner = bake["winner"]
    topology = read(folder / "topology.json")
    items = []
    for label, title in [
        ("original", "上一轮本地"),
        ("tripo", "历史 Tripo"),
        (winner, "未修补 " + winner.upper()),
        ("final", "本轮成品"),
    ]:
        dst = folder / label
        views = read(dst / "evaluation.json")
        for v, lpips in zip(views, read(dst / "lpips.json"), strict=True):
            v["lpips"] = lpips
        mesh = read(dst / "geometry.json")
        if label == "final":
            assert mesh["sha256"] == topology["sha256"]
        items.append(dict(key=label, name=title, mesh=mesh, views=views, raw=label == winner))
    ranking = {r["candidate"]: r["score"] for r in read(folder / "ranking.json")}
    rows = []
    for file in sorted(folder.glob("c*/attempt.json")):
        c = file.parent.name
        r = read(file)
        row = [
            c.upper(),
            r["seed"],
            f"{r['ss_steps']} / {r['slat_steps']}",
            f"{r['ss_cfg']} / {r['slat_cfg']}",
            {"single": "单图", "stochastic": "交替", "multidiffusion": "均值"}[r["mode"]],
        ]
        if c in ranking:
            result = read(file.parent / "result.json")
            row.extend(
                [
                    result["cells"],
                    f"{ranking[c]:.4f}",
                    round(result["seconds"], 1),
                    result["peak_mib"],
                ]
            )
        else:
            row.extend([read(file.parent / "failure.json")["initial_cells"], "超限停止", "—", "—"])
        rows.append([row, c == winner])
    extra = notes[name].copy()
    extra["selection"] += (
        f" 2K 贴图中，照片混合权重超过 20% 的区域占有效纹素的 {bake['photo_texel_fraction']:.1%}，其余主要由模型颜色补全。"
    )
    return dict(items=items, runs=rows, topology=topology, **extra)


def main():
    data = {name: collect(name) for name in SOURCES}
    models = ""
    for name in SOURCES:
        encoded = base64.b64encode((OUT / name / "final.glb").read_bytes()).decode("ascii")
        models += f'<script type="application/octet-stream" id="data-{name}">{encoded}</script>'
    template = Path(__file__).with_name("compare.html").read_text(encoding="utf8")
    html = template.replace("<!--MODELS-->", models).replace(
        "/*RESULTS*/", json.dumps(data, ensure_ascii=False, allow_nan=False)
    )
    (OUT / "index.html").write_text(html, encoding="utf8")
    (OUT / "THREE-LICENSE.txt").write_bytes((ROOT / "web/node_modules/three/LICENSE").read_bytes())
    (OUT / "summary.json").write_text(
        json.dumps(data, indent=2, ensure_ascii=False), encoding="utf8"
    )


if __name__ == "__main__":
    main()
