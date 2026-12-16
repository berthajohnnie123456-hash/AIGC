"""Surface contact check on the Three.js assembly, before creation of Blender data."""

import json
import sys
from pathlib import Path

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def contact(data):
    parts = data["parts"]
    points = []
    trees = []
    for row in parts:
        geom = data["geometry"][row["shape"]]
        mat = np.array(row["matrix"]).reshape(4, 4).T
        p = np.asarray(geom["vertices"]) @ mat[:3, :3].T + mat[:3, 3]
        points.append(p)
        trees.append(
            BVHTree.FromPolygons(p.tolist(), geom["faces"], all_triangles=True, epsilon=1e-6)
        )
    low = np.array([p.min(0) for p in points])
    high = np.array([p.max(0) for p in points])
    weights = np.prod(high - low, axis=1)
    parent = list(range(len(parts)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def inside(point, tree):
        surface, normal, _, _ = tree.find_nearest(Vector(point))
        return (Vector(point) - surface).dot(normal) < 0

    for i, lower in enumerate(low):
        possible = np.flatnonzero(((high >= lower - 1e-6) & (low <= high[i] + 1e-6)).all(1))
        for j in possible[possible < i]:
            if root(i) == root(j):
                continue
            if (
                trees[i].overlap(trees[j])
                or inside(points[i][0], trees[j])
                or inside(points[j][0], trees[i])
            ):
                parent[root(j)] = root(i)
    groups = {}
    for i in range(len(parts)):
        groups.setdefault(root(i), []).append(i)
    groups = sorted(groups.values(), key=lambda g: weights[g].sum(), reverse=True)
    offsets = {}
    skipped = []
    main = groups[0]
    for group in groups[1:]:
        best = 0.08
        shift = None
        for i in group:
            gap = np.maximum(0, np.maximum(low[i] - high[main], low[main] - high[i]))
            for idx in np.argsort(np.linalg.norm(gap, axis=1)):
                if np.linalg.norm(gap[idx]) > best:
                    break
                j = main[idx]
                # Search in both directions to cover a flat face next to a rounded part.
                for a, b, sign in ((i, j, 1), (j, i, -1)):
                    for p in points[a]:
                        q, _, _, dist = trees[b].find_nearest(Vector(p), best)
                        if q is not None and dist < best:
                            best = dist
                            shift = (np.array(q) - p) * sign
        if shift is None or weights[group].sum() > weights[main].sum() * 0.12:
            skipped.extend(parts[i]["name"] for i in group)
        else:
            for i in group:
                offsets[str(i)] = (shift * (1 + min(0.1, 0.00025 / max(best, 1e-9)))).tolist()
    return dict(
        components=len(groups), passed=len(groups) == 1, offsets=offsets, unresolved=skipped
    )


if __name__ == "__main__":
    folder = Path(sys.argv[-1])
    result = contact(json.loads((folder / "meshes.json").read_text(encoding="utf8")))
    (folder / "assembly.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8"
    )
    print(
        "CONNECTED",
        result["components"],
        "ADJUST",
        len(result["offsets"]),
        "GAPS",
        result["unresolved"][:10],
    )
