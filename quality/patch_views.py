"""Project photographs and identify mesh risks using visible face IDs, with a fixed fit per view."""

import json

import cv2
import numpy as np
from PIL import Image
from render import BG, Model, metrics, project, raster, reference

SIZE = 640


def quality(v, f):
    a, b, c = v[f].transpose(1, 0, 2)
    norm = np.linalg.norm(np.cross(b - a, c - a), axis=1)
    return (
        3.464101615 * norm / np.maximum(1e-16, ((b - a) ** 2 + (c - b) ** 2 + (a - c) ** 2).sum(1))
    )


def open_edges(v, f):
    _, index = np.unique(v, axis=0, return_inverse=True)
    edges = np.vstack([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    keys = np.sort(index.reshape(-1)[edges], axis=1)
    _, which, count = np.unique(keys, axis=0, return_index=True, return_counts=True)
    return edges[which[count == 1]]


def align(model, path, initial):
    ref = reference(path, 176)

    def test(yaw, pitch):
        try:
            val = metrics(ref, model.render([yaw, pitch], 176))["score"]
        except ValueError:
            return (-1, initial)
        return val, [yaw, pitch]

    y, p = initial
    # Prefer the supplied pose on ties, then refine within its local neighbourhood.
    results = [
        test(y + dy, p + dp)
        for dy, dp in [(0, 0), (-8, 0), (8, 0), (0, -6), (0, 6), (-15, 0), (15, 0)]
    ]
    _, (a, e) = max(results, key=lambda t: t[0])
    results.extend(
        test(a + dy, e + dp)
        for dy in (-3, 0, 3)
        for dp in (-3, 0, 3)
        if abs(a + dy - y) <= 15 and abs(e + dp) <= 89
    )
    return max(results, key=lambda t: t[0])[1]


def selection(model, angle, polygon):
    mask = np.zeros((SIZE, SIZE), np.uint8)
    pts = np.rint(np.array(polygon) * (SIZE - 1)).astype("i")
    cv2.fillPoly(mask, [pts], 1)
    if mask.mean() > 0.48 or mask.sum() < 36:
        raise ValueError("region")
    p, _ = project(model.v, angle, SIZE)
    ids = raster(p, model.f, SIZE, SIZE)[0]
    idx = np.unique(ids[(mask > 0) & (ids >= 0)])
    # Require every vertex in the region and no visible sample outside.
    idx = np.setdiff1d(idx, np.unique(ids[mask == 0]))
    # A hole can expose the inner side of the opposite wall. Do not edit it.
    a, b, c = p[model.f[idx], :2].transpose(1, 0, 2)
    u, v = b - a, c - a
    idx = idx[u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0] < 0]
    xy = np.clip(np.rint(p[:, :2]).astype(int), 0, SIZE - 1)
    inside = mask[xy[:, 1], xy[:, 0]]
    return idx[inside[model.f[idx]].all(1)], mask


def boxes(err, risks, visible):
    weight = err * (visible * 0.4 + 0.1) + risks * 0.72
    area = SIZE // 5
    score = cv2.boxFilter(np.float32(weight), -1, (area, area), borderType=cv2.BORDER_CONSTANT)
    score[cv2.boxFilter(visible.astype("f"), -1, (area, area)) < 0.25] = 0
    result = []
    for _ in range(3):
        _, peak, _, (x, y) = cv2.minMaxLoc(score)
        if peak < 0.002:
            break
        x0, x1 = max(0, x - area // 2), min(SIZE - 1, x + area // 2)
        y0, y1 = max(0, y - area // 2), min(SIZE - 1, y + area // 2)
        reason = "局部网格风险" if risks[y0:y1, x0:x1].max() > 0.6 else "外观偏差"
        result.append(
            dict(
                reason=reason,
                polygon=[
                    [u / (SIZE - 1), v / (SIZE - 1)]
                    for u, v in [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
                ],
            )
        )
        cv2.circle(score, (x, y), area, 0, -1)
    return result


def wireframe(model, angle, size=1920):
    """Antialiased lines in screen space, preserving occlusion at native zoom."""
    p = project(model.v, angle, size)[0]
    ids, w, _ = raster(p, model.f, size, size)
    a, b, c = p[model.f, :2].transpose(1, 0, 2)
    u, v = b - a, c - a
    area = np.abs(u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0])
    d = np.stack(
        [area / np.maximum(0.00001, np.linalg.norm(e, axis=1)) for e in (v, u, c - b)], axis=1
    )
    image = np.full((size, size), 237, np.uint8)
    for y in range(0, size, 128):
        block = ids[y : y + 128]
        weights = w[y : y + 128]
        h = d[block]
        m = np.minimum(h[:, :, 0] * weights[:, :, 0], h[:, :, 1] * weights[:, :, 1])
        m = np.minimum(m, h[:, :, 2] * (1 - weights.sum(2)))
        image[y : y + 128] = np.where(block >= 0, 38 + np.clip(m - 0.06, 0, 1) * 158, 237)
    return image


def compare(folder, sources, poses=None):
    model = Model(folder / "model.glb")
    q = quality(model.v, model.f)
    edge = open_edges(model.v, model.f)
    danger = np.clip((0.60 - q) / 0.60, 0, 1)
    if len(edge):
        danger[np.isin(model.f, edge).sum(1) >= 2] = 1.0
    views = []
    for i, item in enumerate(sources):
        path = item["path"]
        origin = item["origin"]
        initial = item["angle"]
        angle = (
            poses[i]["camera"]
            if poses
            else (initial if origin == "generated" else align(model, path, initial))
        )
        ref, x = reference(path, SIZE)
        pred, y = model.render(angle, SIZE)
        ids = raster(project(model.v, angle, SIZE)[0], model.f, SIZE, SIZE)[0]
        wire = wireframe(model, angle)
        ref = np.where(x[:, :, None], ref, BG)
        pred = np.where(y[:, :, None], pred, BG)
        err = np.abs(np.float32(ref) - pred).mean(2) / 255
        err[x ^ y] = 1
        risk = np.where(y, danger[ids], 0)
        heat = cv2.applyColorMap(np.uint8(255 * np.sqrt(err)), cv2.COLORMAP_TURBO)[:, :, ::-1]
        heat[~(x | y)] = BG
        overlay = cv2.addWeighted(ref, 0.5, pred, 0.5, 0)
        contour = overlay.copy()
        for mask, col in ((x, (0, 157, 142)), (y, (237, 74, 28))):
            cv2.drawContours(
                contour,
                cv2.findContours(np.uint8(mask), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0],
                -1,
                col,
                2,
            )
        defects = pred.copy()
        defects[risk > 0.6] = [212, 32, 94]
        for key, pic in dict(
            ref=ref,
            render=pred,
            heat=heat,
            outline=contour,
            risk=defects,
            overlay=overlay,
            wire=wire,
        ).items():
            Image.fromarray(pic).save(folder / f"{i}-{key}.png")
        try:
            score = metrics((ref, x), (pred, y))
        except ValueError:
            score = None
        views.append(
            dict(
                origin=origin,
                initial=initial,
                camera=angle,
                metrics=score,
                regions=boxes(err, risk, y),
            )
        )
    (folder / "views.json").write_text(
        json.dumps(views, ensure_ascii=False, allow_nan=False), encoding="utf8"
    )
    return views
