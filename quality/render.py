"""Headless CPU triangle rasterization for repeatable image/shape comparisons."""

import json
import os

os.environ["OPENBLAS_NUM_THREADS"] = "1"
import math
from pathlib import Path

import cv2
import numpy as np
import trimesh
from numba import njit
from PIL import Image
from skimage.metrics import structural_similarity

cv2.setNumThreads(2)
BG = np.array([232, 234, 236], dtype="uint8")


@njit(cache=True)
def raster(p, faces, W, H):
    ids = np.full((H, W), -1, np.int32)
    depth = np.full((H, W), -1e8, np.float32)
    weights = np.zeros((H, W, 2), np.float32)
    for i in range(len(faces)):
        a, b, c = faces[i]
        x, y, z = p[a]
        x1, y1, z1 = p[b]
        x2, y2, z2 = p[c]
        u = x1 - x
        v = x2 - x
        s = y1 - y
        t = y2 - y
        det = u * t - v * s
        if abs(det) < 1e-10:
            continue
        for j in range(max(0, math.ceil(min(y, y1, y2))), min(H, 1 + math.floor(max(y, y1, y2)))):
            for k in range(
                max(0, math.ceil(min(x, x1, x2))), min(W, 1 + math.floor(max(x, x1, x2)))
            ):
                m = ((k - x) * t - (j - y) * v) / det
                n = ((j - y) * u - (k - x) * s) / det
                if min(m, n, 1 - m - n) < -1.0e-5:
                    continue
                d = z + (z1 - z) * m + (z2 - z) * n
                if d > depth[j, k]:
                    ids[j, k] = i
                    depth[j, k] = d
                    weights[j, k, 0] = m
                    weights[j, k, 1] = n
    return ids, weights, depth


def interpolate(data, tri, mn):
    a = data[tri[:, 0]]
    return a + (data[tri[:, 1]] - a) * mn[:, 0:1] + (data[tri[:, 2]] - a) * mn[:, 1:2]


def sample(img, xy):
    x = np.clip(np.rint(xy[:, 0]).astype(int), 0, img.shape[1] - 1)
    y = np.clip(np.rint(xy[:, 1]).astype(int), 0, img.shape[0] - 1)
    return img[y, x]


def basis(yaw, pitch):
    a, e = np.radians([yaw, pitch])
    sa, ca, se, ce = np.sin(a), np.cos(a), np.sin(e), np.cos(e)
    return np.float32([[ca, 0, -sa], [sa * se, -ce, ca * se], [sa * ce, se, ca * ce]])


def project(v, angles, size, fit=None):
    p = v @ basis(*angles).T
    if fit is None:
        lo, hi = p[:, :2].min(0), p[:, :2].max(0)
        fit = ((lo + hi) * 0.5, size * 0.88 / max(hi - lo))
    center, scale = fit
    p[:, :2] = (p[:, :2] - center) * scale + (size - 1) * 0.5
    return p, fit


def reference(path, size):
    rgba = np.asarray(Image.open(path).convert("RGBA"))
    mask = rgba[:, :, 3] > 128
    y, x = np.where(mask)
    if len(x) == 0 or min(np.ptp(x), np.ptp(y)) < 2:
        raise ValueError("Invalid foreground mask")
    scale = size * 0.88 / max(np.ptp(x), np.ptp(y))
    center = np.array([x.min() + x.max(), y.min() + y.max()]) * 0.5
    matrix = np.column_stack([np.eye(2) * scale, (size - 1) * 0.5 - scale * center])
    rgb = cv2.warpAffine(rgba, matrix, (size, size), flags=cv2.INTER_LINEAR)
    return rgb[:, :, :3].copy(), rgb[:, :, 3] > 128


def smooth_normals(v, f):
    n = np.zeros_like(v, dtype="f")
    r = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    for i in range(3):
        np.add.at(n, f[:, i], r)
    return n / np.maximum(1.0e-10, np.linalg.norm(n, axis=1, keepdims=True))


class Model:
    def __init__(self, path):
        scene = trimesh.load_scene(path, process=False)
        if len(scene.geometry) != 1:
            raise ValueError("Expected single mesh")
        m = next(iter(scene.geometry.values()))
        self.v = np.float32(m.vertices)
        self.f = np.int32(m.faces)
        self.normal = (
            np.float32(m.vertex_normals)
            if "vertex_normals" in m._cache
            else smooth_normals(self.v, self.f)
        )
        self.v = (self.v - np.mean(m.bounds, axis=0).astype("f")) * (2 / max(m.extents))
        self.texture = None
        if m.visual.kind == "texture":
            self.texture = np.array(m.visual.material.baseColorTexture.convert("RGB"))
            self.uv = np.float32(m.visual.uv).copy()
            self.uv[:, 1] = 1 - self.uv[:, 1]
            self.uv *= np.float32([self.texture.shape[1] - 1, self.texture.shape[0] - 1])
            self.color = sample(self.texture, self.uv).astype("f")
        else:
            self.color = m.visual.vertex_colors[:, :3].astype("f")

    def render(self, angles, size=384, light=False, clay=False):
        v, fit = project(self.v, angles, size)
        ids, w, z = raster(v, self.f, size, size)
        mask = ids >= 0
        tri = self.f[ids[mask]]
        mn = w[mask]
        if self.texture is not None:
            rgb = sample(self.texture, interpolate(self.uv, tri, mn)).astype("f")
        else:
            rgb = interpolate(self.color, tri, mn)
        if light or clay:
            n = interpolate(self.normal, tri, mn) @ basis(*angles).T
            key = np.clip(n @ np.float32([-0.42, -0.58, 0.7]), 0, 1)
            if clay:
                rgb = np.array([205, 195, 174])[None, :] * (0.43 + 0.6 * key[:, None])
            else:
                rgb *= 0.76 + 0.34 * key[:, None]
        frame = np.full((size, size, 3), BG, dtype="uint8")
        frame[mask] = np.clip(rgb, 0, 255).astype("uint8")
        return frame, mask


@njit(cache=True)
def points(p, colors, size):
    img = np.zeros((size, size, 3), np.uint8)
    z = np.full((size, size), -1.0e8, np.float32)
    for i in range(len(p)):
        x, y, d = p[i]
        a, b = int(x + 0.5), int(y + 0.5)
        if 0 <= a < size and 0 <= b < size and d > z[b, a]:
            z[b, a] = d
            for j in range(3):
                img[b, a, j] = colors[i, j]
    return img, (z > -1.0e7)


def metrics(ref, pred):
    a, x = ref
    b, y = pred
    if not np.any(x & y):
        raise ValueError("No overlapping foreground")
    iou = np.sum(x & y) / np.sum(x | y)
    r = np.where(x[:, :, None], a, BG)
    t = np.where(y[:, :, None], b, BG)
    ga = cv2.cvtColor(r, cv2.COLOR_RGB2GRAY)
    gb = cv2.cvtColor(t, cv2.COLOR_RGB2GRAY)
    _, ss = structural_similarity(ga, gb, data_range=255, full=True)
    mae = np.abs(a.astype("f") - b)[x & y].mean() / 255

    def edges(g, m):
        mask = cv2.erode(np.uint8(m), np.ones((7, 7), np.uint8)).astype(bool)
        return (cv2.Canny(cv2.GaussianBlur(g, (3, 3), 0.65), 42, 94) > 0) & mask

    e1, e2 = edges(ga, x), edges(gb, y)

    def hit(a, b):
        return np.sum(a & (cv2.dilate(b.astype("uint8"), np.ones((5, 5), np.uint8)) > 0)) / max(
            1, a.sum()
        )

    u, v = hit(e1, e2), hit(e2, e1)
    ef = 2 * u * v / max(1e-8, u + v)
    ssim = float(ss[x | y].mean())
    return {
        k: round(float(v), 5)
        for k, v in dict(
            iou=iou,
            ssim=ssim,
            edge=ef,
            mae=mae,
            score=0.45 * iou + 0.25 * ssim + 0.20 * ef + 0.1 * (1 - mae),
        ).items()
    }


def align(m, refpath, front=None, target=None):
    # Initial rigid search uses a point z-buffer; refine on triangles. No shape warping.
    N = 96
    a, x = reference(refpath, N)
    gray = cv2.cvtColor(a, cv2.COLOR_RGB2GRAY)
    idx = np.random.default_rng(9).choice(len(m.v), min(100000, len(m.v)), replace=False)
    v = m.v[idx]
    color = m.color[idx].astype(np.uint8)

    def estimate(az, el):
        p, _ = project(v, [az, el], N)
        b, y = points(p, color, N)
        y = cv2.morphologyEx(y.astype("uint8"), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)) > 0
        iou = (x & y).sum() / max(1, (x | y).sum())
        g = cv2.cvtColor(b, cv2.COLOR_RGB2GRAY)
        overlap = x & y & (g > 0)
        if not overlap.any():
            return 0.70 * iou
        a1 = gray[overlap].astype("f")
        b1 = g[overlap].astype("f")
        a1 -= a1.mean()
        b1 -= b1.mean()
        corr = (a1 @ b1) / max(1, np.linalg.norm(a1) * np.linalg.norm(b1))
        return 0.70 * iou + 0.30 * corr

    yawset = range(-180, 180, 15) if front is None else [front[0] + i for i in [22, 30, 38, 46, 54]]
    building = Path(refpath).parent.name == "villa"
    # A level camera avoids fitting the underside or the roof to the facade.
    elevations = (0,) if building else (0, 8, 16, 24)
    if target is not None:
        yaw, pitch = target
        yawset = range(yaw - 16, yaw + 17, 8)
        elevations = (pitch,)
    coarse = sorted([(estimate(a, e), a, e) for a in yawset for e in elevations], reverse=True)
    refined = set()
    for _, a, e in coarse[:3]:
        for u in range(a - 8, a + 9, 4):
            for t in range(e - 6, e + 7, 3):
                if (
                    target is not None
                    or not building
                    or (t == 0 and (front is None or 25 <= u - front[0] <= 52))
                ):
                    refined.add((u, t))
    best = sorted([(estimate(a, e), a, e) for a, e in refined], reverse=True)
    ref = reference(refpath, 256)
    trials = [(s[1], s[2]) for s in best[:4]]
    trials.extend([(a, e) for _, a, e in coarse[:2]])
    return max(trials, key=lambda pair: metrics(ref, m.render(pair, 256))["score"])


def evaluate(path, views, out):
    out.mkdir(parents=True, exist_ok=True)
    m = Model(path)
    rows = []
    hints = Path(path).parent.parent / "poses.json"
    poses = json.loads(hints.read_text()) if hints.is_file() else []
    for i, view in enumerate(views):
        target = None
        if poses and i:
            yaw, pitch = poses[i]["angle"]
            target = (rows[0]["angles"][0] + yaw - poses[0]["angle"][0], pitch)
        pose = align(m, view, rows[0]["angles"] if rows else None, target)
        ref = reference(view, 384)
        pred = m.render(pose, 384)
        row = dict(angles=[int(x) for x in pose], **metrics(ref, pred))
        rows.append(row)
        for mode in ["color", "clay"]:
            rgb, _ = m.render(pose, 576, light=True, clay=mode == "clay")
            Image.fromarray(rgb).save(out / f"{mode}{i}.jpg", quality=94)
    return rows
