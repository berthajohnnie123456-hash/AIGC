"""Offline fixture checks with a real Blender and the same local QA interpreter."""

import sys
from pathlib import Path

import numpy as np
import trimesh
from local_retopo import read, run, verdict
from patch_views import selection
from PIL import Image
from render import Model


def test(work, exe):
    work = work / ("0" * 32) / "retopo" / "1" / "versions"
    work.mkdir(parents=True)
    mesh = trimesh.creation.box(extents=[2, 2, 1])
    for _ in range(6):
        mesh = mesh.subdivide()
    index = np.argmin(np.linalg.norm(mesh.triangles_center - [0.035, 0.035, 0.5], axis=1))
    mesh.update_faces(np.arange(len(mesh.faces)) != index)
    mesh.visual.vertex_colors = [140, 120, 100, 255]
    mesh.export(work / "input.glb")
    im = Image.new("RGBA", (320, 320), (140, 120, 100, 255))
    im.save(work / "input.png")
    sources = [dict(path=str(work / "input.png"), origin="source", angle=[0, 0])]
    base = work / "0"
    base.mkdir()
    run(base, dict(source=work / "input.glb", sources=sources))
    before = read(base / "review.json")
    assert before["stats"]["boundary"] == 3
    poly = [[0.35, 0.35], [0.65, 0.35], [0.65, 0.65], [0.35, 0.65]]
    model = Model(base / "model.glb")
    indices, _ = selection(model, [0, 0], poly)
    assert len(indices) > 10 and (model.v[model.f[indices], 2] > 0).all()
    dest = work / "1"
    dest.mkdir()
    run(
        dest,
        dict(
            source=base / "model.glb",
            sources=sources,
            exe=exe,
            plan=dict(action="repair", strength="balanced", view=0, polygon=poly),
        ),
    )
    result = read(dest / "review.json")
    print(result["edit"], result["issues"])
    assert result["edit"]["filled"] == 1 and result["stats"]["boundary"] == 0
    assert result["edit"]["outside_changes"] == 0 and result["accepted"]
    assert "intersections" in verdict(
        before, dict(result["stats"], intersections=2), result["views"], result["edit"]
    )
    assert "projection" in verdict(
        before, result["stats"], [dict(origin="source", metrics=None)], result["edit"]
    )
    print("HOLE_OK REJECTION_OK VISIBLE_ONLY_OK")


if __name__ == "__main__":
    test(Path(sys.argv[1]), sys.argv[2])
