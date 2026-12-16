"""Bake a 2K atlas from TRELLIS Gaussian colors and depth-tested observations."""

import json
import sys
import time

import cv2
import numpy as np
import trimesh
from inputs import OUT
from PIL import Image
from render import Model, basis, interpolate, project, raster, reference, sample, smooth_normals
from scipy.spatial import cKDTree


def bake(subject, winner, texture_size=2048, staged=False):
    start = time.monotonic()
    folder = OUT / subject / winner
    atlas = np.load(folder / "clean.npz")
    m = Model(folder / "raw.glb")
    v, f, original, uv = [atlas[name] for name in ("v", "f", "source", "uv")]
    angles = atlas["angles"].tolist()
    calibrate = bool(atlas["calibrated"])
    # Re-weld UV seams for continuous exported normals.
    unique, inv = np.unique(v, axis=0, return_inverse=True)
    normal = smooth_normals(unique, inv[f])[inv]
    gs = np.load(folder / "gaussians.npz")
    active = gs["opacity"] > 0.09
    pos, colors, opacity, radius = [gs[k][active] for k in ("pos", "rgb", "opacity", "radius")]
    # Raw GLBs are centered on the ground; the evaluation mesh is centered at its midpoint.
    pos[:, 1] -= np.ptp(m.v[:, 1]) / 2
    tree = cKDTree(pos)
    source = cKDTree(m.v)
    w = texture_size
    xy = (uv * np.float32([1, -1]) + np.float32([0, 1])) * (w - 1)
    ids, bary, _ = raster(np.column_stack([xy, np.ones(len(xy), "f")]), f, w, w)
    canvas = np.zeros((w, w, 3), np.uint8)
    valid = ids >= 0
    if valid.mean() < 0.2:
        raise ValueError("UV atlas too sparse")
    # Visibility is from rendered geometry. No projection through a hidden surface.
    views = []
    hints = folder.parent / "poses.json"
    poses = json.loads(hints.read_text()) if hints.is_file() else []
    size = 1024
    cameras = list(angles)
    if staged and poses:
        cameras.extend(
            [[p["angle"][0] - poses[0]["angle"][0], p["angle"][1]] for p in poses[len(angles) :]]
        )
    for i, pose in enumerate(cameras):
        rgb, mask = reference(OUT / subject / f"view{i}.png", size)
        if staged and i == 0:
            tone = np.median(rgb[mask], axis=0).astype("f")
        if staged and i >= len(angles):
            # Generated views may suggest a broad colour, never a sharp edge or face.
            rgb = cv2.GaussianBlur(rgb, (0, 0), 10)
        pr, fit = project(v, pose, size)
        _, _, z = raster(pr, f, size, size)
        edge = cv2.distanceTransform(mask.astype("uint8"), cv2.DIST_L2, 5)
        views.append((rgb, edge, pose, fit, z, basis(*pose)[2]))
    print("atlas coverage", valid.mean(), "poses", angles, flush=True)
    coverage = 0
    for off in range(0, w, 48):
        take = np.s_[off : off + 48, :]
        hit = valid[take]
        tri = f[ids[take][hit]]
        mn = bary[take][hit]
        if not len(tri):
            continue
        points = interpolate(v, tri, mn)
        normals = interpolate(normal, tri, mn)
        srcpoints = interpolate(original, tri, mn)
        _, nearest = source.query(srcpoints, workers=3)
        vertex = m.color[nearest]
        dist, idx = tree.query(srcpoints, k=6, workers=3)
        r = np.maximum(radius[idx], 0.002)
        weights = opacity[idx] * np.exp(-np.square(dist / (r * 2.0)))
        strength = weights.sum(1, keepdims=True)
        color = (weights[:, :, None] * colors[idx]).sum(1) * 255 / np.maximum(strength, 1.0e-8)
        gauss = np.clip(strength * 0.4, 0, 0.76)
        base = gauss * color + (1 - gauss) * vertex
        # Avoid crushing the shaded side in diffuse previews.
        base = np.clip(base * 1.04 + 5, 0, 255)
        if staged:
            # Very low radiance on unseen regions is not a reliable albedo measurement.
            shade = np.clip(1 - base.mean(1, keepdims=True) / max(1.0, 0.38 * tone.mean()), 0, 1)
            base += shade * tone * 0.37
        if subject == "sheep" and calibrate:
            bronze = np.array([155.0, 117.0, 80.0])
            shadow = np.clip((115 - base.mean(1, keepdims=True)) / 100, 0.10, 1.0)
            base = base * (1 - 0.64 * shadow) + bronze * (0.64 * shadow)
        total = np.zeros((len(points), 1), "f")
        rgb_sum = np.zeros_like(base)
        hint_sum = np.zeros_like(base)
        hint_w = np.zeros_like(total)
        for view, (photo, edge, pose, fit, depth, direction) in enumerate(views):
            projected, _ = project(points, pose, size, fit)
            front = np.clip((normals @ direction - 0.06) / 0.48, 0, 1)
            proximity = np.abs(sample(depth, projected) - projected[:, 2])
            vis = np.clip(1 - proximity / 0.018, 0, 1) * front
            vis *= np.clip(sample(edge, projected) / 10, 0, 1)
            obs = sample(photo, projected).astype("f")
            # The front elevation is the anchor; use side evidence mostly on side-facing surfaces.
            if view:
                vis *= np.clip(1 - (normals @ views[0][-1]) * 1.25, 0.01, 0.7)
            if poses and poses[view]["origin"] == "generated":
                if staged and view >= len(angles):
                    hint_w += vis[:, None]
                    hint_sum += obs * vis[:, None]
                    continue
                vis *= 0.4
            vis = vis[:, None]
            total += vis
            rgb_sum += obs * vis
        weight = np.minimum(total * 0.9, 0.84)
        if staged:
            confidence = (
                np.minimum(hint_w, 0.85) * (0.12 + 0.36 * shade) * np.clip(1 - total * 2, 0, 1)
            )
            base = base * (1 - confidence) + hint_sum / np.maximum(hint_w, 1e-6) * confidence
        coverage += int((weight > 0.2).sum())
        out = base * (1 - weight) + rgb_sum / np.maximum(total, 1.0e-6) * weight
        canvas[take][hit] = np.clip(out, 0, 255).astype("uint8")
    # Nearest-neighbor padding prevents black fringes across chart seams.
    from scipy.ndimage import distance_transform_edt

    back = distance_transform_edt(~valid, return_distances=False, return_indices=True)
    canvas = canvas[tuple(back)]
    tex = Image.fromarray(canvas)
    tex.save(folder / "basecolor.png")
    metal, rough = (0.35, 0.45) if subject == "sheep" else (0, 0.78)
    material = trimesh.visual.material.PBRMaterial(
        baseColorTexture=tex,
        baseColorFactor=[255] * 4,
        metallicFactor=metal,
        roughnessFactor=rough,
        doubleSided=False,
    )
    mesh = trimesh.Trimesh(
        vertices=v,
        faces=f,
        vertex_normals=normal,
        process=False,
        visual=trimesh.visual.TextureVisuals(uv=uv, material=material),
    )
    mesh.remove_unreferenced_vertices()
    mesh.apply_translation(-mesh.bounds.mean(0))
    mesh.apply_scale(2 / max(mesh.extents))
    mesh.apply_translation([0, -mesh.bounds[0, 1], 0])
    dest = folder if staged else OUT / subject
    mesh.export(dest / "final.glb", include_normals=True)
    summary = dict(
        winner=winner,
        angles=angles,
        calibrated=calibrate,
        uv_coverage=round(float(valid.mean()), 4),
        photo_texel_fraction=round(float(coverage / valid.sum()), 4),
        seconds=round(time.monotonic() - start, 2),
        faces=len(f),
    )
    (dest / "bake.json").write_text(json.dumps(summary, indent=2))
    print(summary)


if __name__ == "__main__":
    bake(sys.argv[1], sys.argv[2])
