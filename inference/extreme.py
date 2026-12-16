"""Low-memory structure search and phase-specific image conditioning."""

import json
import time
from contextlib import contextmanager

import numpy as np
from PIL import Image, ImageFilter


def evidence(poses, n):
    if not poses:
        return list(range(n)), []
    if len(poses) != n:
        raise ValueError("Camera metadata mismatch")
    real = [i for i, p in enumerate(poses) if p["origin"] != "generated"]
    return (real, [i for i in range(n) if i not in real]) if real else (list(range(n)), [])


def schedule(poses, n, steps, variant, stage, cfg):
    """Indices, synthetic residual and CFG multiplier for every Euler step."""
    real, extra = evidence(poses, n)
    order = real if variant == 0 else [real[0], *real]
    mix = {}
    if variant and extra:
        for i, j in enumerate(extra):
            mix[int(steps * (0.34 + 0.40 * (i + 0.5) / len(extra)))] = j
    result = []
    for step in range(steps):
        progress = step / steps
        primary = order[step % len(order)]
        secondary = mix.get(step)
        weight = 0.0 if secondary is None else (0.15 if stage == "ss" else 0.10)
        strength = cfg if progress <= 0.5 else 0.0
        if variant:
            strength = cfg * np.interp(
                progress, [0, 0.25, 0.46, 0.62, 0.75], [1.05, 1, 0.72, 0.28, 0]
            )
        result.append([primary, secondary, weight, round(float(strength), 4)])
    return result


@contextmanager
def guided(sampler, rows):
    old = sampler._inference_model
    i = 0

    def predict(model, x_t, t, cond, neg_cond, cfg_strength, cfg_interval, **kwargs):
        nonlocal i
        a, b, w, gain = rows[i]
        i += 1

        def evaluate(index):
            return old(
                model,
                x_t,
                t,
                cond[index : index + 1],
                neg_cond,
                gain,
                (0.0, 1.0) if gain else (2.0, 2.0),
                **kwargs,
            )

        main = evaluate(a)
        if b is None:
            return main
        return main * (1 - w) + evaluate(b) * w

    sampler._inference_model = predict
    try:
        yield
        if i != len(rows):
            raise ValueError("Unexpected sampler step count")
    finally:
        sampler._inference_model = old


def mask64(im):
    box = im.getbbox()
    if box is None:
        raise ValueError("Empty silhouette")
    part = im.crop(box)
    w, h = part.size
    size = tuple(max(1, round(d * 60 / max(w, h))) for d in (w, h))
    square = Image.new("L", (64, 64))
    square.paste(part.resize(size, Image.Resampling.BILINEAR), tuple((64 - d) // 2 for d in size))
    return np.asarray(square) > 127


def fit_grid(coords, limit=33000):
    if len(coords) == 0:
        raise ValueError("Empty structure")
    if len(coords) <= limit:
        return coords, 64
    for size in range(63, 29, -1):
        scaled = (
            np.unique(((coords[:, 1:] + 0.5) * size / 64).astype("i"), axis=0) + (64 - size) // 2
        )
        if len(scaled) <= limit:
            return np.column_stack([np.zeros(len(scaled), dtype="i"), scaled]), size
    raise ValueError("Spatial budget exceeded")


def score_grid(coords, refs, angles):
    points = coords[:, 1:].astype("f")
    if min(np.ptp(points, axis=0)) < 2:
        raise ValueError("Collapsed structure")
    # Project the 64^3 occupancy, searching one common azimuth across real cameras.
    x, z, y = (points - points.mean(0)).T
    best = None
    for yaw in range(-180, 180, 10):
        scores = []
        for ref, angle in zip(refs, angles, strict=True):
            a = np.deg2rad(yaw + angle - angles[0])
            u = np.cos(a) * x + np.sin(a) * z
            col = np.rint(u - u.min()).astype(int)
            row = np.rint(y.max() - y).astype(int)
            pix = np.zeros((row.max() + 1, col.max() + 1), np.uint8)
            pix[row, col] = 255
            pred = mask64(Image.fromarray(pix).filter(ImageFilter.MaxFilter(3)))
            scores.append(float((ref & pred).sum() / (ref | pred).sum()))
        grade = 0.6 * scores[0] + 0.4 * float(np.mean(scores))
        if best is None or grade > best["score"]:
            best = dict(yaw=yaw, ious=scores, score=grade)
    return best


def search(pipe, cond, files, poses, root, seed, building):
    import torch

    refs, _ = evidence(poses, len(files))
    masks = []
    for i in refs:
        with Image.open(files[i]) as im:
            masks.append(mask64(im.convert("RGBA").getchannel("A")))
    angles = [poses[i]["angle"][0] if poses else (40 if i else 0) for i in refs]
    trials = [
        (seed, 28 if building else 30, 6.0 if building else 5.0),
        (seed, 34, 5.5),
        ((seed + 137) % 2147483648, 32, 4.6),
    ]
    rows = []
    pool = []
    for idx, (s, steps, cfg) in enumerate(trials):
        start = time.monotonic()
        torch.manual_seed(s)
        curve = schedule(poses, len(files), steps, idx, "ss", cfg)
        with guided(pipe.sparse_structure_sampler, curve):
            full = pipe.sample_sparse_structure(
                cond, sampler_params=dict(steps=steps, cfg_strength=cfg)
            )
        rng = torch.get_rng_state()
        raw = full.cpu().numpy()
        np.save(root / f"ss{idx + 1}.npy", raw)
        try:
            cells, res = fit_grid(raw)
            metrics = score_grid(cells, masks, angles)
        except ValueError as err:
            rows.append(dict(id=idx + 1, error=str(err)))
            continue
        row = dict(
            id=idx + 1,
            seed=s,
            steps=steps,
            cfg=cfg,
            curve=curve,
            grid=res,
            cells=len(cells),
            initial_cells=len(raw),
            seconds=round(time.monotonic() - start, 2),
            **metrics,
        )
        rows.append(row)
        pool.append((row, cells, rng))
        print("SS", idx + 1, metrics, len(cells), flush=True)
    if not pool:
        raise ValueError("No valid structure")
    pool.sort(key=lambda r: -r[0]["score"])
    # Retain a real-photo control for the SLAT round alongside the best challenger.
    selected = pool[:2]
    if len(pool) > 2 and all(p[0]["id"] != 1 for p in selected):
        selected[1] = next(p for p in pool if p[0]["id"] == 1)
    report = dict(views=refs, trials=rows, selected=[p[0]["id"] for p in selected])
    (root / "structures.json").write_text(json.dumps(report, indent=2))
    return selected
