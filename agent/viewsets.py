"""Immutable six-view revisions. Only create() / revise() with consent can call Codex."""

import json
import shutil

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from agent import codex_images as cli
from agent.codex_images import VisionError

ANGLES = {
    "front": ("正面", 0, 0),
    "fr": ("右前", 40, 0),
    "right": ("右侧", 90, 0),
    "br": ("右后", 135, 0),
    "back": ("背面", 180, 0),
    "bl": ("左后", -135, 0),
    "left": ("左侧", -90, 0),
    "fl": ("左前", -40, 0),
    "roof": ("前上方", 0, 55),
    "top": ("顶部", 0, 88),
    "bottom": ("底部", 0, -88),
}
ORDERS = {
    "sculpture": "front fr right back left fl",
    "building": "front fr right back left roof",
    "general": "front right back left top bottom",
}
NAMES = {
    "front": "straight front",
    "fr": "front-right oblique, show right side wall",
    "right": "true right profile",
    "br": "back right",
    "back": "true rear, facing away",
    "bl": "back left",
    "left": "true left profile",
    "fl": "front-left oblique",
    "roof": "55-degree elevated front roof view",
    "top": "overhead plan",
    "bottom": "underside",
}


def write(folder, **data):
    tmp = folder / "state.tmp"
    tmp.write_text(
        json.dumps(dict(id=folder.name, **data), ensure_ascii=False, indent=2), encoding="utf8"
    )
    tmp.replace(folder / "state.json")


def grid(image, count=6):
    cols, rows = {1: (1, 1), 2: (2, 1), 3: (3, 1), 4: (2, 2), 5: (3, 2), 6: (3, 2)}[count]
    w, h = image.size
    for i in range(count):
        y, x = divmod(i, cols)
        yield image.crop((w * x // cols, h * y // rows, w * (x + 1) // cols, h * (y + 1) // rows))


def normalize(image, outline=None, white=False):
    im = image.convert("RGBA")
    if min(im.size) < 40:
        raise VisionError("图像分区过小，请检查拆分结果")
    if im.getchannel("A").getextrema()[0] == 255:
        if white:
            # Only remove near-white pixels connected to an outer edge.
            mask = Image.fromarray((np.asarray(im)[:, :, :3].min(2) > 241).astype("uint8") * 255)
            pad = ImageOps.expand(mask, border=1, fill=255)
            ImageDraw.floodfill(pad, (0, 0), 128)
            im.putalpha(
                pad.crop((1, 1, im.width + 1, im.height + 1))
                .point(lambda x: 0 if x == 128 else 255)
                .filter(ImageFilter.GaussianBlur(0.6))
            )
        elif outline and 3 <= len(outline) <= 120:
            mask = Image.new("L", im.size)
            points = [
                (int(x * im.width / 1000), int(y * im.height / 1000))
                for x, y in outline
                if 0 <= x <= 1000 and 0 <= y <= 1000
            ]
            if len(points) >= 3:
                ImageDraw.Draw(mask).polygon(points, fill=255)
                im.putalpha(
                    mask.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(1))
                )
    box = im.getchannel("A").point(lambda x: 255 if x > 100 else 0).getbbox()
    if not box or min(box[2] - box[0], box[3] - box[1]) < 24:
        raise VisionError("缺少有效主体，请替换该图")
    if im.getchannel("A").getextrema()[0] == 255:
        im.thumbnail((1280, 1280), Image.Resampling.LANCZOS)
        return im
    im = im.crop(box)
    im.thumbnail((960, 960), Image.Resampling.LANCZOS)
    side = round(max(im.size) * 1.1)
    result = Image.new("RGBA", (side, side))
    result.paste(im, ((side - im.width) // 2, (side - im.height) // 2))
    return result


def split(files, analysis, category):
    kind = category if category != "auto" else analysis["category"]
    if kind not in ORDERS:
        raise VisionError("未识别主体类型")
    refs = {}
    for p in analysis["panels"][:36]:
        index = p["file"]
        angle = p["angle"]
        if angle not in ANGLES or not 0 <= index < len(files):
            continue
        with Image.open(files[index]) as im:
            left, top, right, bottom = p["box"]
            if not (0 <= left < right <= 1000 and 0 <= top < bottom <= 1000):
                raise VisionError("拆分边界超出图片")
            box = [round(z * s / 1000) for z, s in zip(p["box"], im.size * 2, strict=True)]
            crop = im.crop(box)
        if angle in refs and refs[angle][0] >= crop.width * crop.height:
            continue
        refs[angle] = (crop.width * crop.height, normalize(crop, p.get("outline")), index, box)
    if not refs:
        raise VisionError("未识别到有效视角")
    order = ORDERS[kind].split()
    codes = sorted(refs, key=lambda k: (order.index(k) if k in order else 6, -refs[k][0]))[:6]
    for a in order:
        if len(codes) < 6 and a not in codes:
            codes.append(a)
    codes.sort(key=lambda a: order.index(a) if a in order else 6)
    return kind, codes, refs


def synth(folder, pictures, codes):
    layout = {
        1: "one square image",
        2: "two columns one row",
        3: "three columns one row",
        4: "two columns two rows",
        5: "three columns two rows, bottom right BLANK",
        6: "three columns two rows",
    }[len(codes)]
    positions = ", ".join(f"{i + 1}. {NAMES[c]}" for i, c in enumerate(codes))
    prompt = f"""Only use built-in image_generation exactly once. Create ONE precise reconstruction contact sheet, {layout}, equal square cells, no lines, no text. Row-major required camera views: {positions}. Keep exactly the same single rigid subject as in the supplied reference photos. Main reference defines front. Rotate camera, never mirror. Keep identical shape, pose, counts, proportions, architecture, materials, fine details. Infer unseen regions conservatively. Entire subject fits in each cell with 10 percent white margin, consistent scale, soft diffuse neutral light, straight verticals, no background objects or shadows, opaque pure white background. Do not include the input images on the sheet unless requested. Reply with generated path only."""
    sheet = cli.call(folder, pictures, prompt, True)
    sheet.save(folder / "generated.png")
    return list(grid(sheet, len(codes)))


def create(folder, files, category, mode):
    if mode == "board":
        kind = category if category in ORDERS else "sculpture"
        codes = ORDERS[kind].split()
        inputs = (
            list(grid(Image.open(files[0]))) if len(files) == 1 else [Image.open(f) for f in files]
        )
        if len(inputs) != 6:
            raise VisionError("对话回填需要一张三列两行拼图或六个顺序文件")
        for i, img in enumerate(inputs):
            normalize(img, white=True).save(folder / f"{i}.png")
        return finish(
            folder,
            kind,
            [dict(angle=a, origin="manual") for a in codes],
            "对话回填",
            "请核对视角顺序及遮挡区域",
        )
    return assemble(folder, files, category, cli.analyze(folder, files))


def assemble(folder, files, category, analysis, returned=None):
    """Use online vision data or a reviewed, offline Codex response with indexed tiles."""
    (folder / "analysis.json").write_text(json.dumps(analysis, ensure_ascii=False), encoding="utf8")
    kind, codes, refs = split(files, analysis, category)
    records = []
    for i, a in enumerate(codes):
        row = dict(angle=a, origin="generated")
        if a in refs:
            _, im, source, box = refs[a]
            im.save(folder / f"{i}.png")
            row.update(origin="source", source=source, box=box)
        records.append(row)
    missing = [i for i, a in enumerate(codes) if a not in refs]
    if missing:
        write(
            folder,
            status="running",
            message=f"识别到 {6 - len(missing)} 个视角，正在补全 {len(missing)} 张",
        )
        pics = [folder / f"{i}.png" for i in range(6) if i not in missing]
        shots = (
            [returned[codes[i]] for i in missing]
            if returned is not None
            else synth(folder, pics, [codes[i] for i in missing])
        )
        for i, img in zip(missing, shots, strict=True):
            normalize(img, white=True).save(folder / f"{i}.png")
    return finish(
        folder, kind, records, str(analysis["identity"])[:200], str(analysis["uncertain"])[:200]
    )


def revise(folder, parent, index, mode, files):
    old = json.loads((parent / "state.json").read_text(encoding="utf8"))
    rows = old["views"]
    for i in range(6):
        if i != index:
            shutil.copyfile(parent / f"{i}.png", folder / f"{i}.png")
    if mode == "regen":
        refs = [i for i in range(6) if rows[i]["origin"] != "generated"] or [
            i for i in range(6) if i != index
        ]
        img = synth(folder, [parent / f"{i}.png" for i in refs], [rows[index]["angle"]])[0]
    else:
        img = Image.open(files[0])
    normalize(img, white=mode == "regen").save(folder / f"{index}.png")
    rows[index] = dict(
        angle=rows[index]["angle"], origin="generated" if mode == "regen" else "replacement"
    )
    return finish(folder, old["category"], rows, old["identity"], old["uncertain"], parent.name)


def finish(folder, category, rows, identity, uncertain, parent=None):
    descriptors = []
    board = Image.new("RGB", (1152, 768), "white")
    for i, row in enumerate(rows):
        with Image.open(folder / f"{i}.png") as im:
            tile = ImageOps.pad(im.convert("RGBA"), (384, 384))
            board.paste(tile, (384 * (i % 3), 384 * (i // 3)), tile)
            pixels = np.asarray(tile.resize((48, 48))).astype(float)
        mask = pixels[:, :, 3] > 128
        if not mask.any():
            raise VisionError("未识别到有效主体")
        rgb = np.mean(pixels[:, :, :3][mask], axis=0)
        flat = pixels[:, :, :3] * mask[:, :, None]
        flags = []
        for j, (prev, _, _) in enumerate(descriptors):
            # A generated near-copy of the primary photo adds little new evidence.
            distance = float(np.abs(flat - prev).mean())
            if distance < 10 or (
                distance < 23 and rows[j]["origin"] == "source" and row["origin"] == "generated"
            ):
                flags.append(f"近似第{j + 1}图")
                break
        if i:
            _, base, ratio = descriptors[0]
            if abs(mask.mean() - ratio) > 0.3:
                flags.append("轮廓面积差异大")
            if np.linalg.norm(rgb - base) > 95:
                flags.append("色调差异大")
        descriptors.append((flat, rgb, mask.mean()))
        row.update(label=ANGLES[row["angle"]][0], warnings=flags)
    board.save(folder / "board.png")
    write(
        folder,
        status="ready",
        message="六视图待确认",
        category=category,
        identity=identity,
        uncertain=uncertain,
        views=rows,
        parent=parent,
    )
