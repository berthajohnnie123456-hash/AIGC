"""Package the accepted repairs with matching rendered evidence."""

import base64
import json
import shutil
from pathlib import Path

from check import digest
from PIL import Image, ImageDraw, ImageFont
from repair import OUT, SOURCE, source

SELECT = {"sheep": "final", "villa": "dual"}


def load(path):
    return json.loads(path.read_text(encoding="utf8"))


def summary():
    data = {}
    scripts = []
    for name, pick in SELECT.items():
        record = {}
        for label in ("before", pick):
            folder = OUT / name / label
            model = source(name) if label == "before" else folder / "model.glb"
            d = load(folder / "audit.json")
            assert d["sha256"] == digest(model)
            assert d["watertight"] and d["consistent"] and d["supported"] and d["components"] == 1
            assert not any(
                d[key]
                for key in (
                    "degenerate",
                    "boundary_loops",
                    "intersection_faces",
                    "duplicates",
                    "detached",
                )
            )
            assert len(d["poses"]) == 11
            for mode in ("clay", "wire", "color"):
                for n in [*range(11), "-zoom0", "-zoom1"]:
                    with Image.open(folder / f"{mode}{n}.jpg") as img:
                        img.verify()
            for j in [0, 1]:
                with Image.open(folder / f"cut{j}.png") as img:
                    img.verify()
            d["lpips"] = load(folder / "lpips.json")
            assert len(d["lpips"]) == len(d["reference"])
            record[label] = d
        assert record[pick]["thin_mean"] < record["before"]["thin_mean"]
        assert record[pick]["contact"] > record["before"]["contact"]
        if name == "villa":
            assert record[pick]["poses"][0]["upper_void_px"] == 0
        data[name] = dict(pick=pick, **record)
        delivery = OUT / name / "repaired.glb"
        shutil.copyfile(OUT / name / pick / "model.glb", delivery)
        assert digest(delivery) == record[pick]["sha256"]
        encoded = base64.b64encode(delivery.read_bytes()).decode("ascii")
        scripts.append(
            f'<script type="application/octet-stream" id="data-{name}">{encoded}</script>'
        )
    shutil.copyfile(SOURCE / "viewer.js", OUT / "viewer.js")
    shutil.copyfile(SOURCE / "THREE-LICENSE.txt", OUT / "THREE-LICENSE.txt")
    template = Path(__file__).with_name("repair_report.html").read_text(encoding="utf8")
    rendered = template.replace("<!--GLBS-->", "".join(scripts)).replace(
        "/*DATA*/", json.dumps(data, allow_nan=False)
    )
    (OUT / "index.html").write_text(rendered, encoding="utf8")
    (OUT / "summary.json").write_text(json.dumps(data, indent=2, allow_nan=False), encoding="utf8")


def overview():
    # Matched crops of our own technical renders. No retouching.
    canvas = Image.new("RGB", (1200, 1184), "#F3F4F0")
    pen = ImageDraw.Draw(canvas)

    def text(x, y, s, sz, color="#173d3f"):
        font = ImageFont.truetype("C:/Windows/Fonts/msyhbd.ttc", sz)
        pen.text((x, y), s, fill=color, font=font)

    text(22, 12, "修复前", 24)
    text(608, 12, "修复后", 24, "#00705f")
    for row, (name, title) in enumerate(
        [("villa", "01   别墅  /  屋檐与老虎窗"), ("sheep", "02   三羊  /  底座仰视")]
    ):
        y = 62 + row * 558
        text(22, y, title, 21)
        for col, label in enumerate(("before", SELECT[name])):
            im = Image.open(OUT / name / label / "clay-zoom0.jpg")
            canvas.paste(im, (22 + col * 586, y + 39))
    canvas.save(OUT / "comparison.jpg", quality=94, subsampling=0)


if __name__ == "__main__":
    summary()
    overview()
