"""New offline run from isolated views. Never reuses or modifies a prior run."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def choose_delivery(dst: Path, building: bool, cpu) -> Path:
    """Keep the baked source and select a new candidate only after re-import."""
    source = dst / "final.glb"
    checks = dst / "inspection"
    try:
        cpu(
            "auto_repair",
            str(source),
            str(checks),
            "--category",
            "building" if building else "auto",
        )
        report = json.loads((checks / "report.json").read_text(encoding="utf8"))
        print(report["reason"])
        if report["state"] == "accepted" and (checks / "candidate.glb").is_file():
            return checks / "candidate.glb"
    except (OSError, subprocess.SubprocessError, ValueError, KeyError) as exc:
        print("Mesh check unavailable, keeping original:", type(exc).__name__)
    return source


def start(
    images: list[Path],
    count: int,
    building: bool = False,
    prepare_only: bool = False,
    auto_repair: bool = True,
) -> Path:
    if not 1 <= len(images) <= 2 or not 1 <= count <= 5:
        raise ValueError("Expected 1–2 images, 1–5 candidates")
    name = "villa" if building else "object"
    plans = [
        json.loads((ROOT / "quality" / key).read_text())["villa" if len(images) == 2 else "sheep"]
        for key in ("first.json", "refine.json")
    ]
    runs = [next(p[i] for p in plans if i < len(p) and p[i]) for i in range(count)]
    job = "quality-" + uuid4().hex
    folder = ROOT / "outputs" / job
    ready = []
    for path in images:
        with Image.open(path) as im:
            if im.format != "PNG" or im.width * im.height > 20_000_000:
                raise ValueError("Expected a cut-out PNG up to 20 MP")
            view = im.convert("RGBA")
            alpha = view.getchannel("A")
            if alpha.getextrema()[0] >= 128 or alpha.getextrema()[1] <= 204:
                raise ValueError("Transparent background and opaque foreground required")
            ready.append(view)
    folder.mkdir()
    dst = folder / name
    dst.mkdir()
    print(folder, flush=True)
    for i, view in enumerate(ready):
        view.save(dst / f"view{i}.png")
    (folder / "plan.json").write_text(json.dumps({name: runs}, indent=2))
    if prepare_only:
        return folder
    rel = folder.relative_to(ROOT).as_posix()
    env = dict(os.environ, FORMA_QUALITY_RUN=job, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="2")

    def run(*cmd):
        subprocess.run(cmd, cwd=ROOT, env=env, check=True, timeout=5400)

    def cpu(module, *args):
        run(sys.executable, "-B", "-X", "utf8", "quality/" + module + ".py", *args)

    run(
        "wsl.exe",
        "-d",
        "ubuntu22",
        "--exec",
        "bash",
        "inference/quality.sh",
        rel + "/plan.json",
        "--root",
        rel,
    )
    for i in range(count):
        cpu("eval_batch", name, f"c{i + 1}")
    cpu("geometry", name, "auto")
    winner = json.loads((dst / "ranking.json").read_text())[0]["candidate"]
    cpu("bake", name, winner)
    cpu("views", name, "final")
    cpu("check", name)
    selected = choose_delivery(dst, building, cpu) if auto_repair else dst / "final.glb"
    (dst / "delivery.json").write_text(
        json.dumps({"selected": selected.relative_to(dst).as_posix(), "auto_repair": auto_repair})
    )
    print(selected)
    return folder


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("views", type=Path, nargs="+")
    parser.add_argument("--count", type=int, choices=range(1, 6), default=3)
    parser.add_argument("--building", action="store_true")
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--no-repair", action="store_true")
    args = parser.parse_args()
    start(args.views, args.count, args.building, args.prepare_only, not args.no_repair)
