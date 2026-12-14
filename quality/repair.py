"""Rebuild the damaged shells of the two measured GLBs. Coordinates are Y up."""

import argparse
import json
import os
import time
from pathlib import Path

import cv2
import fast_simplification as fs
import numpy as np
import trimesh
from check import digest
from inputs import ROOT
from numba import njit
from render import Image, Model
from scipy import ndimage as nd
from skimage.measure import marching_cubes

SOURCE = ROOT / "outputs/quality"
OUT = ROOT / "outputs" / os.environ.get("FORMA_REPAIR_RUN", "repair")
if OUT.resolve().parent != (ROOT / "outputs").resolve() or not OUT.name.startswith("repair"):
    raise ValueError("Use a separate repair folder under outputs")
SHA = {
    "sheep": "2adc4584d024d717dd5133b06f96057363ec4156e1e75eb9b7ccf01688c9d0fc",
    "villa": "1110d42f89dc8a6f6f0a35a46eb9d87f03ad11d60eccc45f9558cdee78645760",
}


def source(name: str) -> Path:
    p = SOURCE / name / "final.glb"
    if digest(p) != SHA[name]:
        raise ValueError("Input changed. Recheck all section and repair coordinates.")
    return p


@njit(cache=True)
def stamp(grid, p, faces, u, v, w):
    # Sample the surface along three axes. Include both sides of each thin wall.
    ijk = np.zeros(3, np.int64)
    for i in range(len(faces)):
        a, b, c = faces[i]
        x, y, z = p[a, u], p[a, v], p[a, w]
        s, t = p[b, u] - x, p[c, u] - x
        h, k = p[b, v] - y, p[c, v] - y
        det = s * k - t * h
        if abs(det) < 1e-9:
            continue
        for ix in range(
            int(np.ceil(min(x, x + s, x + t))), 1 + int(np.floor(max(x, x + s, x + t)))
        ):
            for iy in range(
                int(np.ceil(min(y, y + h, y + k))), 1 + int(np.floor(max(y, y + h, y + k)))
            ):
                left = ((ix - x) * k - (iy - y) * t) / det
                r = ((iy - y) * s - (ix - x) * h) / det
                if min(left, r, 1 - left - r) < -1e-6:
                    continue
                iz = round(z + left * (p[b, w] - z) + r * (p[c, w] - z))
                ijk[u], ijk[v], ijk[w] = ix, iy, iz
                grid[ijk[0], ijk[1], ijk[2]] = True


def largest(mask):
    lab, n = nd.label(mask)
    if n < 1:
        raise ValueError("Empty volume")
    pick = np.bincount(lab.ravel())[1:].argmax() + 1
    return lab == pick


def loft(name, x, y, z, version):
    """Only add geometry inside manually bounded damaged areas."""
    a, b = np.abs(x), np.abs(z)
    if version >= 2:
        if name == "sheep":
            return (
                (y >= 0)
                & (y < 0.28)
                & (((x + 0.018) / 0.675) ** 2 + ((z + 0.07) / 0.405) ** 2 < 1.0 - 0.75 * y)
            )
        slab = (a < 0.975) & (b < 0.541) & (a + b < 1.42)
        slab |= (a < 0.34) & (b < 0.65)
        slope = np.clip((y - 1.036) / 0.25, 0.0, 1.0)
        roof = (
            (a < 0.87 - 0.10 * slope) & (b < 0.362 - 0.17 * slope) & (a + b < 1.16 - 0.22 * slope)
        )
        roof |= (a < 0.28) & (b < 0.341 - 0.07 * slope)
        return (
            ((y >= -0.012) & (y < 0.036) & slab)
            | ((y > 0.018) & (y < 1.06) & (a < 0.747) & (b < 0.311))
            | ((y >= 1.05) & (y < 1.288) & roof)
        )
    if name == "villa":
        # Stepped foundation footprint, wall core and hipped roof behind dormers.
        slab = (a < 0.962) & (b < 0.536) & (a + b < 1.41)
        slab |= (a < 0.34) & (b < 0.646)
        wings = (a < 0.89) & (b < 0.369) & (a + b < 1.21)
        inner = (a < 0.285) & (b < 0.424)
        walls = (wings | inner) & (y < 1.056)
        slope = np.clip((y - 1.038) / 0.252, 0, 1)
        roof = (
            (a < 0.889 - 0.087 * slope)
            & (b < 0.376 - 0.169 * slope)
            & (y < 1.298)
            & (a + b < 1.19 - 0.179 * slope)
        )
        roof |= (a < 0.308) & (b < 0.384 - 0.081 * slope) & (y < 1.323)
        return (y >= 0) & ((slab & (y < 0.043)) | walls | roof)
    # The source base is cut off by the reference. Build a level inset foot.
    ellipse = ((x + 0.015) / 0.877) ** 2 + ((z + 0.073) / 0.623) ** 2
    return (y >= 0) & (y < 0.52) & (ellipse < 1.0 - 0.38 * y - 0.88 * y * y)


def interior(slice_):
    im = np.ascontiguousarray(slice_, dtype="uint8").copy()
    cv2.floodFill(im, None, (0, 0), 2)
    return im != 2


def reinforce(closed, name, ys, step, version):
    # Vote over three sets of planar sections. A single axial view can incorrectly
    # classify the gap below a sheep's belly as an enclosed region.
    votes = np.zeros_like(closed, dtype="uint8")
    for axis in range(3):
        for plane, total in zip(closed.swapaxes(0, axis), votes.swapaxes(0, axis), strict=True):
            total += interior(plane)
    closed |= votes >= 2
    if version >= 3:
        # Flood the interior of each near-closed slice using a temporary barrier.
        # Erode only that result; the outer carved surface stays untouched.
        pad = round(step * (0.047 if name == "sheep" else 0.027))
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * pad + 1,) * 2)
        for j in range(len(ys)):
            plane = closed[:, j, :]
            swollen = cv2.dilate(plane.astype("uint8"), kernel)
            inner = cv2.erode(interior(swollen).astype("uint8"), kernel)
            plane |= inner.astype(bool)
    if name == "sheep":
        for j in np.flatnonzero((ys >= 0.03) & (ys < 0.28)):
            closed[:, j, :] = interior(closed[:, j, :])
        # Derive the missing footprint from intact horizontal sections, not a generic ellipse.
        rim = np.any(closed[:, (ys > 0.049) & (ys < 0.095), :], axis=1)
        rim = largest(interior(nd.maximum_filter(rim, size=3)))
        rim = nd.gaussian_filter(rim.astype("f"), 0.012 * step) > 0.38
        for j in np.flatnonzero(ys < 0.048):
            closed[:, j, :] = rim if ys[j] > -0.008 else False
    return closed


def patch_windows(grid, axes):
    # Trim the torn strip across the upper left window, add a recessed reveal
    # and continue the mullion rather than replacing the wall with a plane.
    x, y, z = axes
    a = np.abs(x[:, None])
    b = np.abs(z[None, :])
    for j in np.flatnonzero((y > 0.08) & (y < 1.04)):
        pane = grid[:, j, :]
        pane |= (a < 0.802) & (b < 0.245)
        if 0.68 < y[j] < 0.938:
            pane[(x[:, None] < -0.831) & (b < 0.099)] = False
            pane |= (x[:, None] < -0.78) & (x[:, None] > -0.852) & (b < 0.012)
            pane |= (a < 0.819) & (b < 0.105)


def section_img(grid, name, step, start, folder, tag):
    # Cross sections through the central body and one damaged area.
    h = (0.08, 0.31) if name == "sheep" else (0.12, 1.206)

    def plane(axis, value):
        a = np.take(grid, round((value - start[axis]) * step), axis=axis)
        return np.flipud(a.T)

    out = []
    for axis, val in [(2, -0.21 if name == "sheep" else 0.18), (1, h[0]), (1, h[1])]:
        mask = plane(axis, val)
        bg = np.full((max(grid.shape),) * 2, 238, "uint8")
        r, c = mask.shape
        bg[-r:, :c][mask] = 42
        out.append(bg)
    Image.fromarray(np.hstack(out)).save(folder / (tag + ".png"))


def volume(name, folder, step, version):
    m = Model(source(name))
    v = m.v.copy()
    v[:, 1] -= v[:, 1].min()
    start = v.min(0) - 0.07
    shape = np.ceil((np.ptp(v, axis=0) + 0.14) * step).astype(int)
    grid = np.zeros(shape, bool)
    p = (v - start) * step
    for i in range(3):
        stamp(grid, p, m.f, i, (i + 1) % 3, (i + 2) % 3)
    section_img(grid, name, step, start, folder, "shell")
    print("surface", shape, grid.sum(), flush=True)
    axes = [start[k] + np.arange(shape[k], dtype="f") / step for k in range(3)]
    x = axes[0][:, None]
    z = axes[2][None, :]
    for j, y in enumerate(axes[1]):
        if name == "sheep" and y < 0.07 and version == 1:
            grid[:, j, :] &= (((x + 0.015) / 0.932) ** 2 + ((z + 0.073) / 0.681) ** 2) < 1.05
        grid[:, j, :] |= loft(name, x, y, z, version)
    # Seal short cracks without bridging the large intentional spaces.
    radius = round(step * ((0.018 if name == "sheep" else 0.021) if version == 1 else 0.013))
    dil = nd.maximum_filter(grid, size=2 * radius + 1)
    closed = nd.minimum_filter(dil, size=2 * radius - 1)
    del dil, grid
    if version >= 2:
        closed = reinforce(closed, name, axes[1], step, version)
    if version == 3:
        if name == "villa":
            patch_windows(closed, axes)
        closed = nd.maximum_filter(nd.minimum_filter(closed, 3), 3)
    solid = largest(~largest(~closed))
    del closed
    section_img(solid, name, step, start, folder, "volume")
    print("enclosed", solid.sum() / step**3, flush=True)
    field = nd.gaussian_filter(solid.astype("f"), 1.22, truncate=3.0)
    del solid
    verts, faces, _, _ = marching_cubes(
        field,
        [0, 0.501, 0.688, 0.608][version],
        allow_degenerate=False,
        gradient_direction="ascent",
    )
    del field
    verts = verts / step + start
    return verts, faces


def inspect(path: Path, folder: Path):
    m = Model(path)
    imgs = [
        m.render([a, e], 340, clay=True)[0]
        for a, e in [
            (0, 0),
            (45, 15),
            (90, 0),
            (135, 15),
            (180, 0),
            (225, 15),
            (270, 0),
            (315, 15),
            (0, -34),
            (0, -90),
            (0, 90),
            (0, 40),
        ]
    ]
    Image.fromarray(np.vstack([np.hstack(imgs[i : i + 4]) for i in range(0, len(imgs), 4)])).save(
        folder / "proof.jpg", quality=95
    )


def run(name: str, version: int, step: int):
    folder = OUT / name / f"r{version}"
    folder.mkdir(parents=True, exist_ok=False)
    start = time.monotonic()
    v, f = volume(name, folder, step, version)
    print("surface extraction", len(f), time.monotonic() - start, flush=True)
    v, f = fs.simplify(v.astype("d"), f.astype("i"), target_count=154000, agg=5)
    if version >= 3:
        from pymeshfix import _meshfix

        fix = _meshfix.PyTMesh(False)
        fix.load_array(v, f.astype("i"))
        fix.remove_smallest_components()
        fix.fill_small_boundaries()
        fix.clean(max_iters=4, inner_loops=2)
        v, f = fix.return_arrays()
    mesh = trimesh.Trimesh(v, f, process=False)
    if mesh.volume < 0:
        mesh.invert()
    np.savez(folder / "transform.npz", center=mesh.bounds.mean(0), scale=2 / max(mesh.extents))
    mesh.apply_translation(-mesh.bounds.mean(0))
    mesh.apply_scale(2 / max(mesh.extents))
    mesh.apply_translation([0, -mesh.bounds[0, 1], 0])
    path = folder / "shape.glb"
    mesh.export(path, include_normals=True)
    record = dict(
        name=name,
        version=version,
        step=step,
        seconds=round(time.monotonic() - start, 1),
        genus=1 - int(mesh.euler_number) // 2,
        volume=mesh.volume,
        closed=bool(mesh.is_volume),
        faces=len(mesh.faces),
        bounds=mesh.bounds.tolist(),
    )
    print(record, flush=True)
    (folder / "run.json").write_text(json.dumps(record, indent=2))
    inspect(path, folder)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("name", choices=SHA)
    p.add_argument("version", type=int, choices=[1, 2, 3])
    p.add_argument("--step", default=192, type=int, choices=range(128, 281))
    args = p.parse_args()
    run(args.name, args.version, args.step)
