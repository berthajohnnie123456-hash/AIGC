"""Evaluate only real references; rank independently refined and baked SLAT candidates."""

import json
import shutil
import sys
import traceback

import numpy as np
from auto_repair import audit, normalized, read_mesh
from bake import bake
from geometry import inspect_mesh, make_atlas
from inputs import OUT
from render import Model, evaluate, metrics, reference


def dump(path, data):
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf8"
    )


def assess(name, key, files):
    folder = OUT / name / key
    record = json.loads((folder / "result.json").read_text())
    rows = evaluate(folder / "raw.glb", files, folder)
    dump(folder / "evaluation.json", rows)
    raw = inspect_mesh(folder / "raw.glb")
    dump(folder / "geometry.json", raw)
    make_atlas(name, key, budget=180000, staged=True)
    bake(name, key, staged=True)
    path = folder / "final.glb"
    model = Model(path)
    mesh, _ = read_mesh(path)
    _, facts, _, _, _ = audit(
        normalized(mesh, mesh.bounds.mean(0), max(mesh.extents)), folder, "review"
    )
    angles = json.loads((folder / "bake.json").read_text())["angles"]
    views = [
        metrics(reference(f, 384), model.render(cam, 384))
        for f, cam in zip(files, angles, strict=True)
    ]
    # Soft penalty for visible thin layers and fragmented source geometry, hard faults first.
    visual = 0.6 * views[0]["score"] + 0.4 * float(np.mean([v["score"] for v in views]))
    shape = 0.6 * rows[0]["score"] + 0.4 * float(np.mean([v["score"] for v in rows]))
    faults = sum(
        [
            not facts["closed"],
            not facts["supported"],
            bool(facts["detached"]),
            facts["intersections"] != 0,
            not facts["winding"],
            bool(facts["boundary"] or facts["nonmanifold"]),
        ]
    )
    thin = facts["thin"] if facts["thin"] is not None else 1.0
    penalty = (
        0.14 * thin
        + 0.16 * (1 - raw["largest"])
        + 0.012 * min(4, raw["detached"])
        + 0.025 * min(4, faults)
    )
    score = 0.58 * visual + 0.42 * shape - penalty
    return dict(
        candidate=key,
        ss=record["ss_id"],
        seed=record["seed"],
        score=round(score, 6),
        faults=faults,
        views=views,
        raw=raw,
        audit=facts,
        visual=visual,
        shape=shape,
        penalty=penalty,
    )


def run(name):
    root = OUT / name
    hints = root / "poses.json"
    poses = json.loads(hints.read_text()) if hints.exists() else []
    files = sorted(root.glob("view*.png"))
    # Viewset submissions put original views before inferred views.
    if poses and any(p["origin"] != "generated" for p in poses):
        count = sum(p["origin"] != "generated" for p in poses)
        if any(p["origin"] == "generated" for p in poses[:count]):
            raise ValueError("Expected source views first")
        files = files[:count]
    rows = []
    errors = {}
    peak = 0
    for key in ("c1", "c2"):
        folder = root / key
        if not (folder / "result.json").exists():
            continue
        record = json.loads((folder / "result.json").read_text())
        peak = max(peak, record["peak_mib"])
        try:
            print("REFINE", key, flush=True)
            item = assess(name, key, files)
            dump(folder / "review.json", item)
            rows.append(item)
        except Exception as exc:
            errors[key] = str(exc)[:160]
            traceback.print_exc()
    if not rows:
        raise ValueError("No finished SLAT candidates")
    rows.sort(key=lambda r: (r["faults"] != 0, -r["score"]))
    winner = rows[0]["candidate"]
    best = root / winner
    rec = json.loads((best / "result.json").read_text())
    for file in ["final.glb", "bake.json"]:
        shutil.copyfile(best / file, root / file)
    shutil.copyfile(best / "mesh.glb", OUT / "mesh.glb")
    (OUT / "mesh.ready").touch()
    dump(
        root / "selection.json",
        dict(
            winner=winner,
            peak_mib=peak,
            steps=f"{rec['ss_steps']}/{rec['slat_steps']}",
            candidates=rows,
            errors=errors,
            references=[f.name for f in files],
        ),
    )
    print("WINNER", winner, flush=True)


if __name__ == "__main__":
    run(sys.argv[1])
