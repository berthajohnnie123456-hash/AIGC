"""Check delivered GLBs after re-import and verify preserved baseline hashes."""

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import trimesh
from inputs import OUT, ROOT, SOURCES
from pymeshfix import _meshfix


def digest(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def inspect_glb(path: Path) -> dict:
    mesh = trimesh.load(path, force="mesh", process=False)
    assert mesh.visual.kind == "texture" and mesh.visual.material.baseColorTexture.size == (
        2048,
        2048,
    )
    assert np.isfinite(mesh.vertices).all() and np.isfinite(mesh.visual.uv).all()
    assert np.allclose(np.linalg.norm(mesh.vertex_normals, axis=1), 1, atol=0.001)
    assert np.isclose(mesh.bounds[0, 1], 0, atol=1e-6) and np.isclose(max(mesh.extents), 2)
    assert np.all((mesh.visual.uv >= 0) & (mesh.visual.uv <= 1))
    mesh.merge_vertices(merge_tex=True, merge_norm=True)
    repair = _meshfix.PyTMesh(False)
    repair.load_array(mesh.vertices, mesh.faces.astype("i"))
    result = dict(
        sha256=digest(path),
        watertight=bool(mesh.is_watertight),
        volume=bool(mesh.is_volume),
        consistent=bool(mesh.is_winding_consistent),
        boundary_loops=repair.boundaries(),
        degenerate=int((mesh.area_faces < 1.0e-12).sum()),
        duplicates=int((~mesh.unique_faces()).sum()),
        intersection_faces=len(repair.select_intersecting_triangles()),
    )
    return result


def check():
    baseline = json.loads((OUT / "baseline.json").read_text(encoding="utf8"))
    assert len(baseline) == 15 and all(digest(ROOT / p) == sha for p, sha in baseline.items())
    for name, sha in json.loads((ROOT / "inference/sha256.json").read_text()).items():
        if "slat_dec_gs" in name:
            assert digest(ROOT / ".tools/trellis" / name) == sha
    print("Baseline and GS hashes verified", len(baseline), flush=True)
    for name in SOURCES:
        folder = OUT / name

        def read(fn, folder=folder):
            return json.loads((folder / fn).read_text())

        assert len(list(folder.glob("c*/attempt.json"))) == 5
        assert len(list(folder.glob("c*/result.json"))) == (5 if name == "sheep" else 4)
        assert read("ranking.json")[0]["candidate"] == read("bake.json")["winner"]
        audit = inspect_glb(folder / "final.glb")
        (folder / "topology.json").write_text(json.dumps(audit, indent=2))
        print(name, audit, flush=True)
        assert audit["volume"] and audit["duplicates"] == audit["degenerate"] == 0
        geo = read("final/geometry.json")
        assert audit["sha256"] == geo["sha256"] and geo["components"] == 1 and geo["supported"]
        for label in ("original", "tripo", "final"):
            assert len(list((folder / label).glob("spin*.jpg"))) == 8
            rows = read(label + "/evaluation.json")
            assert (
                len(rows) == len(read(label + "/lpips.json")) == len(list(folder.glob("view*.png")))
            )
            for i, row in enumerate(rows):
                assert np.isfinite([row[k] for k in ("ssim", "iou", "edge", "mae")]).all()
                assert (folder / label / f"clay{i}.jpg").is_file()
        for a, b in zip(
            read("original/evaluation.json"), read("final/evaluation.json"), strict=True
        ):
            assert b["iou"] > a["iou"] and b["ssim"] > a["ssim"] and b["mae"] < a["mae"]
        if audit["intersection_faces"]:
            print("Warning: intersection review required")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        check()
    else:
        if sys.argv[1] not in {"villa", "object", "sheep"}:
            raise ValueError("Unknown subject")
        folder = OUT / sys.argv[1]
        result = inspect_glb(folder / "final.glb")
        print(result)
        (folder / "topology.json").write_text(json.dumps(result, indent=2))
