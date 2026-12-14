"""Round-trip geometry, visibility, cross-section and image checks for repair."""

import json
import sys

import numpy as np
import trimesh
from check import inspect_glb
from geometry import inspect_mesh
from PIL import Image
from render import BG, Model, metrics, project, raster, reference
from repair import OUT, SOURCE, source
from scipy import ndimage as nd


def save(dst, pixels):
    Image.fromarray(pixels).save(dst, quality=95, subsampling=0)


def cut(mesh, axis, at, size=800):
    # Even/odd fill of the actual plane/triangle segments. No voxel approximation.
    direction = np.eye(3)[axis]
    seg = trimesh.intersections.mesh_plane(mesh, direction, direction * at)
    xy = seg[:, :, [0, 2] if axis == 1 else [0, 1]]
    if axis == 2:
        xy[:, :, 1] -= 1
    xy = (xy * 0.465 + 0.5) * size
    x1, y1 = xy[:, 0].T
    x2, y2 = xy[:, 1].T
    mask = np.zeros((size, size), bool)
    for j in range(size):
        y = j + 0.5
        ids = (y1 > y) != (y2 > y)
        pts = x1[ids] + (y - y1[ids]) * (x2[ids] - x1[ids]) / (y2[ids] - y1[ids])
        mask[j] = np.searchsorted(np.sort(pts), np.arange(size) + 0.5) % 2
    return np.where(mask[::-1, :, None], [35, 84, 87], [235, 239, 235]).astype("uint8")


def view(m, angles, size=640):
    p, _ = project(m.v, angles, size)
    ids, w, z = raster(p, m.f, size, size)
    visible = ids >= 0
    # Split front and reverse faces. On a closed oriented surface the first
    # reverse hit measures where that viewing ray leaves the visible layer.
    a, b, c = (p[m.f[:, i]] for i in range(3))
    back = np.cross(b - a, c - a)[:, 2] > 0
    _, _, reverse = raster(p, m.f[back], size, size)
    depth = z - reverse
    good = visible & (reverse > -1e7) & (depth > 1e-6)
    thin = float(np.mean(depth[good] < 0.01))
    raw = nd.binary_fill_holes(visible) & ~visible
    holes = int(raw[: size // 3].sum())
    clay, _ = m.render(angles, size, clay=True)
    wire = np.full_like(clay, [236, 240, 238])
    wire[visible] = (clay[visible] * np.array([0.18, 0.31, 0.36])).astype("uint8")
    edges = (ids != np.roll(ids, 1, 0)) | (ids != np.roll(ids, 1, 1))
    wire[edges & visible] = [121, 186, 182]
    return clay, wire, dict(thin_fraction=round(thin, 6), upper_void_px=holes)


def contact(m):
    p, _ = project(m.v, [0, -90], 800)
    ids, _, z = raster(p, m.f, 800, 800)
    shown = ids >= 0
    return round(float(np.mean(z[shown] >= z.max() - 0.005)), 6)


def review(name, label):
    if label not in {"before", "final", "dual"}:
        raise ValueError("Unknown version")
    path = source(name) if label == "before" else OUT / name / label / "model.glb"
    dst = OUT / name / label
    dst.mkdir(exist_ok=True)
    m = Model(path)
    mesh = trimesh.load(path, force="mesh", process=False)
    mesh.merge_vertices(merge_tex=True, merge_norm=True)
    report = inspect_glb(path)
    report.update(inspect_mesh(path))
    report.update(
        genus=int(1 - mesh.euler_number // 2),
        contact=contact(m),
        volume_units=round(float(mesh.volume), 6),
    )
    print(label, name, report, flush=True)
    assert report["volume"] and report["components"] == 1 and report["supported"]
    assert (
        report["intersection_faces"]
        == report["degenerate"]
        == report["duplicates"]
        == report["boundary_loops"]
        == 0
    )
    assert report["detached"] == 0 and report["consistent"]
    for i, (axis, at) in enumerate(
        [(1, 0.08), (2, -0.21)] if name == "sheep" else [(1, 1.206), (2, 0.18)]
    ):
        save(dst / f"cut{i}.png", cut(mesh, axis, at))
    report["reference"] = []
    for i, ang in enumerate([(0, 0)] if name == "sheep" else [(0, 0), (32, 0)]):
        ref = reference(SOURCE / name / f"view{i}.png", 384)
        pred = m.render(ang, 384)
        np.save(
            dst / f"pair{i}.npy",
            np.stack([np.where(mask[:, :, None], rgb, BG) for rgb, mask in (ref, pred)]),
        )
        report["reference"].append(metrics(ref, pred))
    angles = [(0, 0)] + [(j * 45, 10) for j in range(8)] + [(0, -90), (0, 90)]
    report["poses"] = []
    for j, ang in enumerate(angles):
        clay, wire, row = view(m, ang)
        report["poses"].append(dict(angles=ang, **row))
        save(dst / f"clay{j}.jpg", clay)
        save(dst / f"wire{j}.jpg", wire)
        save(dst / f"color{j}.jpg", m.render(ang, 640, light=True)[0])
    report["thin_mean"] = round(
        float(np.mean([r["thin_fraction"] for r in report["poses"][1:9]])), 6
    )
    # Execute actual high-resolution renders before selecting two matched crops.
    details = (
        [((15, -23), (0.51, 0.81)), ((64, 4), (0.53, 0.78))]
        if name == "sheep"
        else [((0, 0), (0.69, 0.31)), ((-90, 0), (0.5, 0.38))]
    )
    for j, (ang, (u, v)) in enumerate(details):
        clay, wire, _ = view(m, ang, 1440)
        color = m.render(ang, 1440, light=True)[0]
        x, y = round(u * 1440), round(v * 1440)
        for mode, im in [("clay", clay), ("wire", wire), ("color", color)]:
            save(dst / f"{mode}-zoom{j}.jpg", im[y - 240 : y + 240, x - 285 : x + 285])
    (dst / "audit.json").write_text(json.dumps(report, indent=2, allow_nan=False))
    print(report["thin_mean"], report["poses"][0], report["reference"], flush=True)


if __name__ == "__main__":
    for label in sys.argv[2:] or ("before", "final"):
        review(sys.argv[1], label)
