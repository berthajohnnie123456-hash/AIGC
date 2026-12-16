"""Keep source GLB attributes and texture bytes. Only the index stream may change."""

import json
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np
from auto_repair import audit, normalized, read_mesh
from patch_views import compare, open_edges, quality, selection
from PIL import Image
from render import Model

BLENDER_SCRIPT = Path(__file__).resolve().parents[1] / "blender/retopo.py"


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def write(path, data):
    path.write_text(
        json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2), encoding="utf8"
    )


def replace_indices(source, dest, before, after):
    data = source.read_bytes()
    n = struct.unpack_from("<I", data, 12)[0]
    gltf = json.loads(data[20 : 20 + n])
    (mesh,) = gltf["meshes"]
    (primitive,) = mesh["primitives"]
    acc = gltf["accessors"][primitive["indices"]]
    view = gltf["bufferViews"][acc["bufferView"]]
    binary = data[28 + n :]
    old = np.frombuffer(
        binary,
        {5121: "u1", 5123: "<u2", 5125: "<u4"}[acc["componentType"]],
        acc["count"],
        view.get("byteOffset", 0) + acc.get("byteOffset", 0),
    )
    if not np.array_equal(old, before.ravel()) or len(binary) % 4:
        raise ValueError("index order")
    raw = np.asarray(after, dtype="<u4").tobytes()
    acc.update(
        bufferView=len(gltf["bufferViews"]),
        byteOffset=0,
        componentType=5125,
        count=after.size,
        min=[int(after.min())],
        max=[int(after.max())],
    )
    gltf["bufferViews"].append(
        dict(buffer=0, byteOffset=len(binary), byteLength=len(raw), target=34963)
    )
    binary += raw
    gltf["buffers"][0]["byteLength"] = len(binary)
    meta = json.dumps(gltf, separators=(",", ":")).encode()
    meta += b" " * (-len(meta) % 4)
    dest.write_bytes(
        struct.pack("<4sIII4s", b"glTF", 2, 28 + len(meta) + len(binary), len(meta), b"JSON")
        + meta
        + struct.pack("<I4s", len(binary), b"BIN\0")
        + binary
    )


def blender(folder, exe, action):
    subprocess.run(
        [
            exe,
            "-b",
            "--factory-startup",
            "--disable-autoexec",
            "--python-exit-code",
            "1",
            "--python",
            str(BLENDER_SCRIPT),
            "--",
            str(folder),
            action,
        ],
        check=True,
        timeout=150,
    )


def inspect(folder):
    raw, count = read_mesh(folder / "model.glb")
    if count != 1 or len(raw.faces) > 600000 or not raw.visual.defined:
        raise ValueError("model")
    _, stats, _, _, _ = audit(normalized(raw, raw.bounds.mean(0), max(raw.extents)), folder, "clay")
    return stats


def differences(a, b):
    ra = {tuple(sorted(row)): i for i, row in enumerate(a)}
    rb = {tuple(sorted(row)): i for i, row in enumerate(b)}
    if len(ra) != len(a) or len(rb) != len(b):
        raise ValueError("duplicate")
    return sorted(ra[k] for k in ra.keys() - rb.keys()), sorted(
        rb[k] for k in rb.keys() - ra.keys()
    )


def verdict(old, stats, views, edit):
    prev = old["stats"]
    problems = []
    for key in (
        "boundary",
        "nonmanifold",
        "duplicate",
        "degenerate",
        "components",
        "detached",
        "intersections",
    ):
        if stats[key] is None or prev[key] is None or stats[key] > prev[key]:
            problems.append(key)
    for key in ("closed", "winding", "supported"):
        if prev[key] and not stats[key]:
            problems.append(key)
    if stats["thin"] is None or prev["thin"] is None or stats["thin"] > prev["thin"] + 0.001:
        problems.append("thin")
    for a, b in zip(old["views"], views, strict=True):
        if a["origin"] == "generated":
            continue
        u, v = a["metrics"], b["metrics"]
        if not u or not v or v["iou"] < u["iou"] - 0.001 or v["ssim"] < u["ssim"] - 0.002:
            problems.append("projection")
    if (
        stats["boundary"] >= prev["boundary"]
        and edit["quality_after"] <= edit["quality_before"] + 1e-5
    ):
        problems.append("no_gain")
    return problems


def run(folder, cfg):
    src = Path(cfg["source"])
    if "plan" not in cfg:
        shutil.copyfile(src, folder / "model.glb")
        stats = inspect(folder)
        views = compare(folder, cfg["sources"])
        write(
            folder / "review.json",
            dict(stats=stats, views=views, accepted=True, edit=None, issues=[]),
        )
        return
    old = read(src.parent / "review.json")
    plan = cfg["plan"]
    photo = old["views"][plan["view"]]
    model = Model(src)
    idx, mask = selection(model, photo["camera"], plan["polygon"])
    if not 2 <= len(idx) <= 100000:
        write(folder / "stop.json", dict(reason="选区内可见完整三角面过少或过多，请调整范围"))
        return
    Image.fromarray(mask * 255).save(folder / "mask.png")
    patch = model.f[idx]
    boundary = open_edges(model.v, model.f) if plan["action"] == "repair" else np.empty((0, 2), int)
    boundary = boundary[np.isin(boundary, patch).all(1)]
    level = plan["strength"]
    limits = {"gentle": (0.10, 0.105), "balanced": (0.045, 0.21), "strong": (0.02, 0.30)}[level]
    np.savez(
        folder / "patch.npz",
        v=model.v,
        f=patch,
        uv=getattr(model, "uv", np.empty((0, 2))),
        boundary=boundary,
        limits=limits,
    )
    blender(folder, cfg["exe"], "edit")
    out = np.load(folder / "faces.npy", allow_pickle=False)
    removed, added = differences(patch, out)
    if not added:
        write(
            folder / "stop.json",
            dict(reason="选区内没有可安全换边的面或符合条件的小孔，保留当前版本"),
        )
        return
    if len(removed) > len(added) or not np.isin(out, patch).all():
        raise ValueError("patch escape")
    f = model.f.copy()
    f[idx[removed]] = out[added[: len(removed)]]
    f = np.vstack((f, out[added[len(removed) :]]))
    dest = folder / "model.glb"
    replace_indices(src, dest, model.f, f)
    check = Model(dest)
    unchanged = np.ones(len(model.f), bool)
    unchanged[idx] = False
    if (
        not np.array_equal(check.v, model.v)
        or not np.array_equal(check.f, f)
        or not np.array_equal(check.f[: len(model.f)][unchanged], model.f[unchanged])
        or not np.array_equal(getattr(model, "uv", None), getattr(check, "uv", None))
        or not np.array_equal(model.texture, check.texture)
    ):
        raise ValueError("attribute mismatch")
    edit = read(folder / "edit.json")
    edit.update(
        selected=len(idx),
        changed=len(added),
        protected=int(unchanged.sum()),
        outside_changes=0,
        quality_before=float(quality(model.v, patch).mean()),
        quality_after=float(quality(model.v, out).mean()),
    )
    if hasattr(model, "uv"):
        uv = np.column_stack((model.uv, np.zeros(len(model.uv))))
        if (quality(uv, out[added]) < 1e-7).any():
            raise ValueError("UV collapse")
    stats = inspect(folder)
    views = compare(folder, cfg["sources"], old["views"])
    issues = verdict(old, stats, views, edit)
    if not issues:
        blender(folder, cfg["exe"], "pack")
        edit["packed"] = read(folder / "packed.json")
        if edit["packed"]["faces"] != len(f) or (
            model.texture is not None and (not edit["packed"]["images"] or not edit["packed"]["uv"])
        ):
            raise ValueError("reopened model differs")
    write(
        folder / "review.json",
        dict(stats=stats, views=views, accepted=not issues, edit=edit, issues=issues),
    )


if __name__ == "__main__":
    job = Path(sys.argv[1])
    run(job, read(job / "job.json"))
