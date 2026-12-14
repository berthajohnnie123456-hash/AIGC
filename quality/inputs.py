"""Prepare fixed photographic views and reusable foreground masks for this benchmark."""

import hashlib
import json
import os
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / os.environ.get("FORMA_QUALITY_RUN", "quality")
if OUT.resolve().parent != (ROOT / "outputs").resolve():
    raise ValueError("Quality run must be a single folder in outputs")
ORIGINAL = ROOT / "基准素材"
NAMES = {"sheep": "三羊雕塑.png", "villa": "欧式建筑.jpeg"}
SOURCES = {
    "sheep": {
        "original": "797bc1d96e5e4687a9e6f3c8e497060e",
        "tripo": "89439eae3dbe47d4a48db3c208f68b8b",
    },
    "villa": {
        "original": "5a6d5c024076499488e6eaeae712a14d",
        "tripo": "ff0ecf03f8cc4a18b59e583af9a140f6",
    },
}

# Pixel landmarks on the two panels of the supplied architecture contact sheet.
# Exclude sky, vegetation around the house and the separator at y=720.
FRONT = [
    (158, 677),
    (158, 575),
    (167, 572),
    (167, 309),
    (157, 286),
    (178, 280),
    (172, 251),
    (191, 249),
    (238, 181),
    (274, 181),
    (296, 165),
    (320, 170),
    (336, 181),
    (423, 181),
    (428, 146),
    (669, 146),
    (675, 180),
    (746, 180),
    (770, 166),
    (793, 166),
    (818, 177),
    (864, 178),
    (906, 246),
    (919, 247),
    (914, 268),
    (932, 277),
    (927, 305),
    (936, 570),
    (944, 595),
    (944, 672),
    (698, 670),
    (688, 689),
    (390, 688),
    (383, 673),
]
SIDE = [
    (144, 665),
    (174, 636),
    (182, 498),
    (174, 485),
    (184, 467),
    (181, 353),
    (179, 322),
    (209, 310),
    (227, 283),
    (225, 260),
    (241, 239),
    (261, 242),
    (307, 226),
    (326, 189),
    (494, 124),
    (525, 144),
    (551, 134),
    (575, 114),
    (600, 112),
    (621, 124),
    (702, 77),
    (754, 125),
    (796, 120),
    (914, 231),
    (905, 249),
    (900, 310),
    (934, 336),
    (930, 356),
    (930, 482),
    (938, 489),
    (928, 511),
    (944, 634),
    (928, 670),
    (747, 685),
    (558, 663),
    (191, 659),
    (176, 677),
    (105, 674),
]


def save_view(folder, index, rgb, mask):
    folder.mkdir(parents=True, exist_ok=True)
    alpha = cv2.GaussianBlur(mask, (5, 5), 0.9)
    Image.fromarray(np.dstack([rgb, alpha])).save(folder / f"view{index}.png")


def prepare():
    manifests = {}
    for name, filename in NAMES.items():
        src = ORIGINAL / filename
        baseline = json.loads((OUT / "baseline.json").read_text(encoding="utf8"))
        if (
            hashlib.sha256(src.read_bytes()).hexdigest()
            != baseline[src.relative_to(ROOT).as_posix()]
        ):
            raise ValueError("Landmarks belong to the original benchmark only")
        rgb = np.asarray(Image.open(src).convert("RGB"))
        if name == "sheep":
            # Dark studio background. Fill internal highlights/shadows without cutting the base off.
            m = (rgb.max(axis=-1) > 33).astype(np.uint8) * 255
            m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
            contours, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            m[:] = 0
            cv2.drawContours(m, [max(contours, key=cv2.contourArea)], -1, 255, -1)
            save_view(OUT / name, 0, rgb, m)
        else:
            for i, (img, points) in enumerate([(rgb[:720], FRONT), (rgb[720:], SIDE)]):
                m = np.zeros(img.shape[:2], np.uint8)
                cv2.fillPoly(m, [np.int32(points)], 255)
                save_view(OUT / name, i, img, m)
        manifests[name] = [str(p.relative_to(OUT)) for p in sorted((OUT / name).glob("view*.png"))]
    print(manifests)


if __name__ == "__main__":
    prepare()
