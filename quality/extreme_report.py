"""Render and compare archived profiles in a fixed camera, independent of candidate ranking."""

import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path

import numpy as np
from auto_repair import _meshfix, audit, cleaned, normalized, read_mesh
from PIL import Image
from render import BG, Model, metrics, reference

ROOT = Path(__file__).resolve().parents[1] / "outputs"


def load(path):
    return json.loads(path.read_text(encoding="utf8"))


def signature(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def collect(dest, key, label, uid):
    if not re.fullmatch("[a-f0-9]{32}", uid):
        raise ValueError("Invalid run")
    folder = ROOT / uid
    manifest = load(folder / "manifest.json")
    sub = folder / ("villa" if key == "villa" else "object")
    opt = manifest["studio"]
    target = dest / key
    target.mkdir(exist_ok=True, parents=True)
    poses = load(sub / "poses.json")
    sources = [
        (sub / f"view{i}.png", row["angle"])
        for i, row in enumerate(poses)
        if row["origin"] == "source"
    ]
    photos = [signature(p) for p, _ in sources]
    if not photos:
        raise ValueError("Missing photo")
    old = target / "before" / "stats.json"
    if label == "after" and photos != load(old)["source_sha"]:
        raise ValueError("Reference images differ")
    if manifest["status"] != "generated":
        raise ValueError("Unfinished run")
    out = target / label
    out.mkdir(exist_ok=True)
    path = folder / manifest["rounds"][-1]["model_path"]
    shutil.copyfile(path, out / "model.glb")
    m = Model(path)
    reports = []
    for i, (img, camera) in enumerate(sources):
        ref = reference(img, 384)
        pred = m.render(camera, 384)
        pair = np.stack([np.where(mask[:, :, None], rgb, BG) for rgb, mask in (ref, pred)])
        np.save(out / f"pair{i}.npy", pair)
        Image.fromarray(pair[0]).save(target / f"photo{i}.png")
        Image.fromarray(pair[1]).save(out / f"aligned{i}.png")
        reports.append(dict(camera=camera, **metrics(ref, pred)))
    for i in range(24):
        for clay, prefix in ((False, "spin"), (True, "solid")):
            rgb, _ = m.render([15 * i, 10], 460, light=True, clay=clay)
            Image.fromarray(rgb).save(out / f"{prefix}{i}.jpg", quality=95)
    orig, _ = read_mesh(path)
    _, geo, _, _, _ = audit(normalized(orig, orig.bounds.mean(0), max(orig.extents)), out, "clay")
    # Report actual delivered coordinates as well. Rounding after re-scaling can
    # change MeshFix's verdict near touching or almost coplanar triangles.
    clean, _, _ = cleaned(orig)
    checker = _meshfix.PyTMesh(False)
    checker.load_array(clean.vertices.copy(), clean.faces.astype("i"))
    geo["normalized_intersections"] = geo["intersections"]
    geo["intersections"] = len(checker.select_intersecting_triangles())
    stats = dict(
        id=uid,
        sha256=signature(path),
        source_sha=photos,
        input_sha=[signature(sub / f"view{i}.png") for i in range(len(poses))],
        profile=opt["profile"],
        seed=opt["seed"],
        selected=opt["selected"],
        views=reports,
        physical=geo,
        generation=manifest["generation"],
        repair=manifest["repair"],
        model_path=manifest["rounds"][-1]["model_path"],
    )
    if (sub / "selection.json").exists():
        stats.update(
            selection=load(sub / "selection.json"), structures=load(sub / "structures.json")
        )
        for row in stats["selection"]["candidates"]:
            candidate = sub / row["candidate"]
            for detail in ("bake", "relax", "depth", "result"):
                metadata = candidate / (detail + ".json")
                if metadata.is_file():
                    row[detail] = load(metadata)
            shutil.copyfile(candidate / "final.glb", out / (candidate.name + ".glb"))
            src = Model(candidate / "final.glb")
            img, _ = src.render([0, 0], 480, light=True)
            Image.fromarray(img).save(out / (candidate.name + ".jpg"), quality=94)
    (out / "stats.json").write_text(
        json.dumps(stats, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf8"
    )
    print(uid, reports, geo["intersections"], geo["thin"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("label", choices=["before", "after"])
    parser.add_argument("key", choices=["sheep", "villa"])
    parser.add_argument("uid")
    args = parser.parse_args()
    collect(args.output, args.key, args.label, args.uid)
