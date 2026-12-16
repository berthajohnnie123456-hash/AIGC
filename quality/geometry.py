"""Measure welded connectivity, remove fragments, simplify and UV unwrap."""

import json
import time

import fast_simplification
import numpy as np
import xatlas
from inputs import OUT
from render import Model, smooth_normals
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import ConvexHull, QhullError


def components(v, f, weld=True):
    if weld:
        _, inverse = np.unique(np.round(v, 5), return_inverse=True, axis=0)
        f = inverse[f]
    else:
        inverse = np.arange(len(v))
    graph = coo_matrix(
        (np.ones(len(f) * 2, np.uint8), (f[:, [0, 1]].ravel(), f[:, [1, 2]].ravel())),
        shape=(inverse.max() + 1,) * 2,
    )
    count, labels = connected_components(graph, directed=False)
    labels = labels[inverse]
    counts = np.bincount(labels, minlength=count)
    return labels, counts


def inspect_mesh(path):
    m = Model(path)
    v, f = m.v, m.f
    lab, ns = components(v, f)
    floor = v[:, 1].min()
    contacts = v[v[:, 1] <= floor + 0.02][:, [0, 2]]
    # Area-weighted shell centroid; not a rigid-body stability proof.
    a, b, c = [v[f[:, i]] for i in range(3)]
    areas = np.linalg.norm(np.cross(b - a, c - a), axis=1)
    center = np.average((a + b + c) / 3, axis=0, weights=areas)
    try:
        eq = ConvexHull(contacts).equations
        stable = bool(np.max(eq[:, :2] @ center[[0, 2]] + eq[:, 2]) <= 1e-5)
    except QhullError:
        stable = False
    minima = np.full(len(ns), np.inf)
    np.minimum.at(minima, lab, v[:, 1] - floor)
    return dict(
        triangles=len(f),
        vertices=len(v),
        components=int(len(ns)),
        detached=int(np.sum((minima > 0.02) & (ns >= 100))),
        largest=round(float(ns.max() / ns.sum()), 5),
        supported=stable,
        bounds=[round(float(x), 4) for x in np.ptp(v, axis=0)],
        size=path.stat().st_size,
    )


def rank(subject):
    rows = []
    for path in sorted((OUT / subject).glob("c*/evaluation.json")):
        data = json.loads(path.read_text())
        if not (path.parent / "result.json").exists():
            continue
        facts = path.parent / "geometry.json"
        if not facts.exists():
            facts.write_text(json.dumps(inspect_mesh(path.parent / "raw.glb"), indent=2))
        g = json.loads(facts.read_text())
        base = np.mean([v["score"] for v in data])
        score = base - 0.04 * (not g["supported"]) - 0.08 * (1 - g["largest"])
        rows.append(dict(candidate=path.parent.name, score=round(float(score), 6), **g))
    rows.sort(key=lambda row: -row["score"])
    (OUT / subject / "ranking.json").write_text(json.dumps(rows, indent=2))
    return rows


def refine_depth(folder, vertices, faces, angles):
    """With known oblique photos only, constrain depth without deforming the front."""
    from render import project, raster, reference

    hints = folder.parent / "poses.json"
    if not hints.exists() or len(angles) < 2:
        return
    poses = json.loads(hints.read_text())
    if poses[0]["origin"] != "source" or poses[0]["angle"] != [0, 0]:
        return
    refs = []
    for i, p in enumerate(poses[: len(angles)]):
        yaw, pitch = p["angle"]
        if p["origin"] == "source" and 25 <= abs(yaw) <= 65 and pitch == 0:
            refs.append((i, yaw, reference(folder.parent / f"view{i}.png", 192)[1]))
    if not refs:
        return

    def score(scale):
        points = vertices * np.float32([1, 1, scale])
        ious = []
        for _, yaw, mask in refs:
            projection, _ = project(points, [yaw, 0], 192)
            pred = raster(projection, faces, 192, 192)[0] >= 0
            ious.append(float((pred & mask).sum() / (pred | mask).sum()))
        return float(np.mean(ious))

    trials = [(z, score(z)) for z in (1.0, 0.95, 1.05, 0.9, 1.1, 0.85, 1.15, 0.8, 1.2)]
    scale, fit = max(trials, key=lambda row: row[1] - 0.06 * abs(row[0] - 1))
    if fit < trials[0][1] + 0.015:
        scale = 1.0
    else:
        vertices[:, 2] *= scale
        for i, yaw, _ in refs:
            angles[i] = [yaw, 0]
    (folder / "depth.json").write_text(json.dumps(dict(scale=scale, trials=trials, poses=angles)))


def make_atlas(subject, candidate, budget=150000, calibrate=False, preview=False, staged=False):
    from pymeshfix import _meshfix
    from registration import register
    from scipy.spatial import cKDTree

    folder = OUT / subject / candidate
    sheep_preset = calibrate and subject == "sheep" and candidate == "c5"
    if sheep_preset:
        budget = 149000
    start = time.monotonic()
    model = Model(folder / "raw.glb")
    v, f = model.v, model.f
    labels, counts = components(v, f, False)
    # Keep substantial connected pieces, including the pedestal.
    keep = counts[labels] >= max(60, int(0.00075 * len(v)))
    f = f[keep[f[:, 0]]]
    indices, inv = np.unique(f.reshape(-1), return_inverse=True)
    v = v[indices]
    f = inv.reshape(-1, 3)
    print("components retained", len(v), len(f), flush=True)
    if len(f) > budget:
        v, f = fast_simplification.simplify(
            v.astype("d"), f.astype("i"), target_count=budget, agg=6
        )
    v = np.float32(v)
    f = np.int32(f)
    angles = [r["angles"] for r in json.loads((folder / "evaluation.json").read_text())]
    adjusted, angles = register(v, folder, angles, calibrate)
    if staged and subject == "villa":
        refine_depth(folder, adjusted, f, angles)
    if preview or staged:
        import trimesh

        colors = model.color[cKDTree(model.v).query(v)[1]].astype("uint8")
        fine = trimesh.Trimesh(adjusted.copy(), f, vertex_colors=colors, process=False)
        fine.apply_translation(-fine.bounds.mean(0))
        fine.apply_scale(2 / max(fine.extents))
        fine.apply_translation([0, -fine.bounds[0, 1], 0])
        fine.export((folder if staged else OUT) / "mesh.glb", include_normals=True)
        if preview:
            (OUT / "mesh.ready").touch()
    tree = cKDTree(adjusted)
    repair = _meshfix.PyTMesh(False)
    repair.load_array(adjusted.astype("d"), f)
    repair.remove_smallest_components()
    repair.fill_small_boundaries()
    if sheep_preset:
        for _ in range(8):
            repair.clean(max_iters=1, inner_loops=2)
    else:
        repair.clean(max_iters=6, inner_loops=2)
    fixed, f = repair.return_arrays()
    if staged:
        import trimesh
        from relax import relax_vertices

        candidate_mesh = trimesh.Trimesh(fixed, f, process=False)
        try:
            fixed = relax_vertices(candidate_mesh)
            state = "converged"
        except ValueError:
            state = "kept_unmodified"
        (folder / "relax.json").write_text(json.dumps({"state": state}))
    unwrap(folder, tree, v, fixed, f, angles, calibrate, start)


def unwrap(folder, tree, v, fixed, f, angles, calibrate, start):
    d, index = tree.query(fixed)
    if np.percentile(d, 99) > 0.02 or len(f) < 0.70 * len(v) * 2:
        raise ValueError("Excessive repair, inspect the raw mesh")
    original = v[index]
    v = np.float32(fixed)
    f = np.int32(f)
    normals = smooth_normals(v, f)
    print("simplified", len(v), len(f), round(time.monotonic() - start), flush=True)
    atlas = xatlas.Atlas()
    atlas.add_mesh(v, f.astype("uint32"), normals)
    opts = xatlas.ChartOptions()
    opts.max_iterations = 1
    pack = xatlas.PackOptions()
    pack.resolution = 2048
    pack.padding = 4
    pack.bilinear = True
    atlas.generate(chart_options=opts, pack_options=pack)
    remap, faces, uv = atlas[0]
    if atlas.atlas_count != 1:
        raise ValueError("Multiple atlases")
    np.savez(
        folder / "clean.npz",
        v=v[remap],
        source=original[remap],
        angles=angles,
        calibrated=calibrate,
        f=np.int32(faces),
        uv=uv,
    )
    print(
        "atlas", atlas.width, atlas.height, atlas.chart_count, time.monotonic() - start, flush=True
    )


if __name__ == "__main__":
    import sys

    subj = sys.argv[1]
    rows = rank(subj)
    print(rows, flush=True)
    if len(sys.argv) > 2:
        winner = rows[0]["candidate"] if sys.argv[2] == "auto" else sys.argv[2]
        make_atlas(subj, winner, calibrate="--calibrate" in sys.argv, preview="--live" in sys.argv)
