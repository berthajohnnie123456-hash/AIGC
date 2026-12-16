"""Check the actual Three.js buffers before Blender is allowed to start."""

import json
import sys
from pathlib import Path

import numpy as np
import trimesh
import xatlas
from pymeshfix import _meshfix


def check(data):
    raw = np.array(data["vertices"], float).reshape(-1, 3)
    if not np.isfinite(raw).all():
        raise ValueError("nonfinite vertex")
    # Three duplicates positions at normal/UV seams; preserve per-corner UVs separately.
    v, remap = np.unique(np.round(raw, 6), axis=0, return_inverse=True)
    indices = np.array(data["indices"], dtype=int).reshape(-1, 3)
    if indices.min() < 0 or indices.max() >= len(raw):
        raise ValueError("bad index")
    f = remap[indices]
    obj = trimesh.Trimesh(v, f, process=False)
    edges = np.bincount(obj.edges_unique_inverse)
    test = _meshfix.PyTMesh(False)
    test.load_array(v.copy(), f.astype("i"))
    stats = dict(
        vertices=len(v),
        triangles=len(f),
        open_edges=int((edges == 1).sum()),
        nonmanifold=int((edges > 2).sum()),
        duplicates=len(f) - len(np.unique(np.sort(f, axis=1), axis=0)),
        degenerate=int((obj.area_faces < 1e-12).sum()),
        winding=bool(obj.is_winding_consistent),
        volume=float(obj.volume),
        connected=obj.body_count == 1,
        self_intersections=len(test.select_intersecting_triangles()),
    )
    stats["passed"] = bool(
        obj.is_volume
        and stats["connected"]
        and not any(
            stats[k]
            for k in ("open_edges", "nonmanifold", "duplicates", "degenerate", "self_intersections")
        )
    )
    return (v, f), stats


def main(folder):
    scene = json.loads((folder / "scene.json").read_text(encoding="utf8"))
    meshes = {}
    report = {
        "passed": False,
        "solids": {},
        "instances": len(scene["parts"]),
        "triangles": 0,
        "scope": "Each closed solid and its affine instances. Assembly contacts are not boolean unions.",
    }
    seen = set()
    try:
        for key, shape in scene["geometry"].items():
            meshes[key], report["solids"][key] = check(shape)
        if not meshes or not all(row["passed"] for row in report["solids"].values()):
            raise ValueError("invalid solids")
        bounds = []
        for part in scene["parts"]:
            mat = np.array(part["matrix"], float).reshape(4, 4).T
            if not np.isfinite(mat).all() or np.linalg.det(mat[:3, :3]) <= 0:
                raise ValueError("invalid transform")
            key = (part["shape"], tuple(mat.round(8).flat))
            if key in seen:
                raise ValueError("duplicate instance " + part["name"])
            seen.add(key)
            v, f = meshes[part["shape"]]
            world = v @ mat[:3, :3].T + mat[:3, 3]
            if np.min(np.linalg.norm(mat[:3, :3], axis=0)) < 1e-5:
                raise ValueError("collapsed solid")
            bounds.extend([world.min(axis=0), world.max(axis=0)])
            report["triangles"] += len(f)
        if abs(np.ptp(bounds, axis=0).max() - 2) > 1e-4 or abs(np.min(bounds, axis=0)[1]) > 1e-4:
            raise ValueError("bad bounds")
        report["passed"] = True
    except Exception as exc:
        report["failure"] = str(exc)[:120]
        raise
    finally:
        (folder / "geometry.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    # Each instanced solid owns its chart; materials intentionally tile across objects.
    for key, (v, f) in meshes.items():
        atlas = xatlas.Atlas()
        atlas.add_mesh(v.astype("f"), f.astype("uint32"))
        pack = xatlas.PackOptions()
        pack.resolution = 1024
        pack.padding = 6
        pack.bilinear = True
        atlas.generate(pack_options=pack)
        mapping, tris, uv = atlas[0]
        if atlas.atlas_count != 1 or len(tris) != len(f):
            raise ValueError("UV unwrap failed")
        scene["geometry"][key] = dict(
            vertices=v.tolist(), faces=mapping[tris].tolist(), uvs=uv[tris].reshape(-1, 2).tolist()
        )
    (folder / "meshes.json").write_text(json.dumps(scene, separators=(",", ":")), encoding="utf8")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
