"""Transfer the measured GLBs' surface colour onto repaired geometry."""

import sys

import numpy as np
import trimesh
import xatlas
from PIL import Image
from render import Model, basis, interpolate, project, raster, reference, sample, smooth_normals
from repair import OUT, SOURCE, source
from scipy import ndimage as nd


def unwrap(folder):
    folder.mkdir(exist_ok=True)
    previous = folder.parent / "r3"
    mesh = trimesh.load(previous / "shape.glb", force="mesh", process=False)
    mesh.vertices = np.load(previous / "relaxed.npy")
    assert mesh.is_volume
    v, normals, faces, uv = atlas_layout(mesh)
    np.savez(folder / "layout.npz", v=v, normals=normals, f=faces, uv=uv)


def atlas_layout(mesh: trimesh.Trimesh):
    v, f = np.float32(mesh.vertices), np.int32(mesh.faces)
    normals = smooth_normals(v, f)
    atlas = xatlas.Atlas()
    atlas.add_mesh(v, f.astype("uint32"), normals)
    opts = xatlas.ChartOptions()
    opts.max_iterations = 1
    pack = xatlas.PackOptions()
    pack.resolution = 2048
    pack.padding = 5
    pack.bilinear = True
    atlas.generate(chart_options=opts, pack_options=pack)
    remap, faces, uv = atlas[0]
    if atlas.atlas_count != 1:
        raise ValueError("Multiple atlases")
    return v[remap], normals[remap], np.int32(faces), uv


def project_colors(old, pos, normal, fallback):
    total = np.zeros(len(pos), dtype="f")
    accum = np.zeros_like(fallback)
    cameras = (
        [(a, 0) for a in range(0, 360, 45)]
        + [(a, e) for e in (-47, 48) for a in (0, 90, 180, 270)]
        + [(0, 90)]
    )
    for pose in cameras:
        side = 1536 if pose == (0, 0) else 970
        p, fit = project(old.v, pose, side)
        ids, w, depth = raster(p, old.f, side, side)
        vis = ids >= 0
        rgb = np.zeros((*ids.shape, 3), np.uint8)
        rgb[vis] = sample(old.texture, interpolate(old.uv, old.f[ids[vis]], w[vis]))
        # Depth agreement prevents the background or the reverse of a torn
        # surface being copied onto a newly exposed part of the mesh.
        cos = normal @ basis(*pose)[2]
        take = np.flatnonzero(cos > 0.06)
        coords, _ = project(pos[take], pose, side, fit)
        err = np.abs(coords[:, 2] - sample(depth, coords))
        good = err < 0.048
        take = take[good]
        weight = cos[take] ** 2 / (1 + (err[good] / 0.014) ** 4)
        if pose == (0, 0):
            weight *= 4
        accum[take] += sample(rgb, coords[good]) * weight[:, None]
        total[take] += weight
    confidence = np.clip(total * 6, 0, 1)[:, None]
    return accum / np.maximum(total[:, None], 1e-6) * confidence + fallback * (1 - confidence)


def transfer(name, folder, size=2048, dual=False):
    old = Model(source(name))
    layout = np.load(folder / "layout.npz")
    v, f, uv, normals = [layout[k] for k in ("v", "f", "uv", "normals")]
    convert = np.load(folder.parent / "r3/transform.npz")
    raw = (v - (v.min(0) + v.max(0)) * 0.5) / convert["scale"] + np.float32(convert["center"])
    raw[:, 1] -= np.ptp(old.v[:, 1]) * 0.5
    xy = (uv * np.float32([1, -1]) + np.float32([0, 1])) * (size - 1)
    ids, bary, _ = raster(np.column_stack([xy, np.ones(len(xy), "f")]), f, size, size)
    valid = ids >= 0
    if valid.mean() < 0.2:
        raise ValueError("Sparse UV atlas")
    tri = f[ids[valid]]
    mn = bary[valid]
    pos = interpolate(raw, tri, mn)
    normal = interpolate(normals, tri, mn)
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-7)
    h = interpolate(v, tri, mn)[:, 1]
    del ids, bary, mn, tri
    # Estimate colour in newly filled areas; prefer actual texels when observed.
    if name == "sheep":
        fallback = np.tile(np.float32([119, 87, 57]), (len(h), 1))
    else:
        fallback = np.tile(np.float32([168, 158, 144]), (len(h), 1))
        fallback[h > 1.07] = [80, 73, 81]
        fallback[h > 1.294] = [157, 150, 141]
    color = project_colors(old, pos, normal, fallback)
    # Re-register observed front details after the base height changes. Do not
    # project onto the reverse or through a nearer surface.
    side = 1280
    view = (0, 0)
    photo, mask = reference(SOURCE / name / "view0.png", side)
    projected, fit = project(v, view, side)
    _, _, depth = raster(projected, f, side, side)
    pos_new = (
        pos + np.float32([0, np.ptp(old.v[:, 1]) * 0.5, 0]) - np.float32(convert["center"])
    ) * np.float32(convert["scale"]) + (v.min(0) + v.max(0)) * 0.5
    pix, _ = project(pos_new, view, side, fit)
    dz = np.abs(sample(depth, pix) - pix[:, 2])
    face = np.clip((normal[:, 2] - 0.06) / 0.44, 0, 1)
    border = nd.distance_transform_edt(mask)
    blend = 0.83 * np.clip(sample(border, pix) / 9, 0, 1) * face * np.clip(1.0 - dz / 0.016, 0, 1)
    color = color * (1 - blend[:, None]) + sample(photo, pix) * blend[:, None]
    if dual:
        view = (32, 0)
        photo, mask = reference(SOURCE / name / "view1.png", side)
        projected, fit = project(v, view, side)
        _, _, depth = raster(projected, f, side, side)
        pix, _ = project(pos_new, view, side, fit)
        dz = np.abs(sample(depth, pix) - pix[:, 2])
        edge = np.clip(sample(nd.distance_transform_edt(mask), pix) / 12, 0, 1)
        facing = np.clip((normal @ basis(*view)[2] - 0.05) / 0.45, 0, 1)
        # Keep frontal evidence on directly visible parts of the facade.
        cover = np.clip(1 - blend * 1.32, 0, 1)
        reveal = np.clip((pos_new[:, 0] - 0.67) / 0.14, 0, 1)
        strength = np.maximum(cover, reveal * np.clip((normal[:, 0] - 0.12) * 2.0, 0, 1))
        side_mix = 0.90 * strength * edge * facing * np.clip(1.0 - dz / 0.017, 0, 1)
        color = color * (1 - side_mix[:, None]) + sample(photo, pix) * side_mix[:, None]
        folder = folder.parent / "dual"
        folder.mkdir(exist_ok=True)
    # The underside and contact strip have no usable source appearance.
    bottom = np.clip((0.03 - h) / 0.014, 0, 1)[:, None]
    color = color * (1 - bottom) + fallback * bottom * 0.85
    canvas = np.zeros((size, size, 3), np.uint8)
    canvas[valid] = np.clip(color, 0, 255).astype("uint8")
    pad = nd.distance_transform_edt(~valid, return_distances=False, return_indices=True)
    texture = Image.fromarray(canvas[tuple(pad)])
    texture.save(folder / "albedo.png")
    metal, rough = (0.35, 0.45) if name == "sheep" else (0, 0.78)
    material = trimesh.visual.material.PBRMaterial(
        baseColorTexture=texture,
        baseColorFactor=[255] * 4,
        metallicFactor=metal,
        roughnessFactor=rough,
        doubleSided=False,
    )
    mesh = trimesh.Trimesh(
        vertices=v,
        faces=f,
        vertex_normals=normals,
        process=False,
        visual=trimesh.visual.TextureVisuals(uv=uv, material=material),
    )
    mesh.export(folder / "model.glb", include_normals=True)
    print("valid UV ratio", valid.mean(), flush=True)


if __name__ == "__main__":
    name, mode = sys.argv[1:]
    folder = OUT / name / "final"
    if mode == "unwrap":
        unwrap(folder)
    elif mode == "transfer":
        transfer(name, folder)
    elif mode == "dual" and name == "villa":
        transfer(name, folder, dual=True)
    else:
        raise ValueError("Expected unwrap or transfer")
