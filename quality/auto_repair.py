"""Offline mesh repair worker. Read an immutable GLB, write evidence and a candidate."""

import argparse
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import cv2
import fast_simplification
import numpy as np
import trimesh
from geometry import components
from PIL import Image
from pymeshfix import _meshfix
from relax import relax_vertices
from render import basis, interpolate, project, raster, sample
from repair import interior, largest, stamp
from retexture import atlas_layout, project_colors
from scipy import ndimage as nd
from scipy.spatial import ConvexHull, QhullError, cKDTree
from skimage.measure import marching_cubes

ANGLES = [(i * 45, 10) for i in range(8)]
CATEGORIES = ("auto", "sculpture", "building", "general")


def read_mesh(path: Path):
    scene = trimesh.load_scene(path, file_type="glb", process=False)
    nodes = scene.graph.nodes_geometry
    if not nodes or len(nodes) > 256:
        raise ValueError("Invalid scene")
    pieces = []
    count = 0
    for node in nodes:
        matrix, key = scene.graph[node]
        item = scene.geometry[key]
        if not isinstance(item, trimesh.Trimesh):
            raise ValueError("Expected triangles")
        count += len(item.faces)
        if count > 2_000_000:
            raise ValueError("Too many faces")
        part = item.copy()
        if (
            not np.isfinite(matrix).all()
            or not np.isfinite(part.vertices).all()
            or not len(part.faces)
            or part.faces.min() < 0
            or part.faces.max() >= len(part.vertices)
        ):
            raise ValueError("Invalid geometry")
        part.apply_transform(matrix)
        pieces.append(part)
    mesh = (
        pieces[0]
        if len(pieces) == 1
        else trimesh.util.concatenate(
            [trimesh.Trimesh(p.vertices, p.faces, process=False) for p in pieces]
        )
    )
    if not np.isfinite(mesh.bounds).all() or max(mesh.extents) < 1e-10:
        raise ValueError("Invalid bounds")
    return mesh, len(pieces)


def normalized(mesh, center, span):
    return trimesh.Trimesh((mesh.vertices - center) * (2 / span), mesh.faces.copy(), process=False)


def cleaned(mesh):
    obj = mesh.copy()
    obj.merge_vertices(merge_tex=True, merge_norm=True, digits_vertex=7)
    duplicate = int((~obj.unique_faces()).sum())
    bad = int((obj.area_faces < 1e-11).sum())
    obj.update_faces(obj.unique_faces() & (obj.area_faces >= 1e-11))
    obj.remove_unreferenced_vertices()
    if not len(obj.faces):
        raise ValueError("No valid surface")
    return obj, duplicate, bad


def render_stats(obj, poses=None):
    v, f = np.float32(obj.vertices), np.int32(obj.faces)
    normals = np.float32(obj.face_normals)
    masks, thin, frames, fits = [], [], [], []
    for i, ang in enumerate(ANGLES):
        p, fit = project(v, ang, 320, poses[i] if poses else None)
        fits.append(fit)
        ids, _, z = raster(p, f, 320, 320)
        mask = ids >= 0
        facing = normals @ basis(*ang)[2]
        _, _, back = raster(p, f[facing < 0], 320, 320)
        chord = z - back
        ok = mask & (back > -1e7) & (chord > 1e-6)
        if ok.any():
            thin.append(float((chord[ok] < 0.01).mean()))
        masks.append(mask)
        shade = np.maximum(0, normals @ basis(*ang).T @ np.array([-0.42, -0.58, 0.7]))
        img = np.full((320, 320, 3), [233, 237, 239], np.uint8)
        img[mask] = np.clip((0.43 + 0.59 * shade[ids[mask], None]) * [207, 194, 175], 0, 255)
        frames.append(img)
    return masks, fits, round(float(np.mean(thin)), 6) if thin else None, frames


def audit(mesh, folder: Path, label: str, poses=None):
    obj, dups, bad = cleaned(mesh)
    edges = np.bincount(obj.edges_unique_inverse)
    labels, counts = components(obj.vertices, obj.faces, False)
    ymin = obj.bounds[0, 1]
    minima = np.full(len(counts), np.inf)
    np.minimum.at(minima, labels, obj.vertices[:, 1] - ymin)
    detached = int(np.sum((minima > 0.02) & (counts >= 3)))
    ground = obj.vertices[obj.vertices[:, 1] <= ymin + 0.02][:, [0, 2]]
    try:
        eq = ConvexHull(ground).equations
        supported = bool(np.max(eq[:, :2] @ obj.centroid[[0, 2]] + eq[:, 2]) <= 1e-5)
    except QhullError:
        supported = False
    aligned = float(np.average(abs(obj.face_normals).max(axis=1) > 0.97, weights=obj.area_faces))
    category = "building" if aligned > 0.44 else "sculpture" if aligned < 0.32 else "general"
    hits = None
    if edges.max() <= 2 and len(obj.faces) >= 4:
        test = _meshfix.PyTMesh(False)
        test.load_array(obj.vertices.copy(), obj.faces.astype("i"))
        hits = len(test.select_intersecting_triangles())
    masks, fits, thin, frames = render_stats(obj, poses)
    for i, im in enumerate(frames):
        Image.fromarray(im).save(folder / f"{label}-{i}.jpg", quality=94)
    genus = max(0, len(counts) - int(obj.euler_number) // 2) if obj.is_watertight else None
    # A tunnel alone can be intentional. Only flag it for human review.
    flags = []
    if detached:
        flags.append("疑似悬空部件")
    if not supported:
        flags.append("支撑范围不足或无法判断")
    if genus:
        flags.append("存在贯通结构，需核对开口与粘连")
    if not obj.is_watertight:
        flags.append("开放边或非流形连接")
    if hits:
        flags.append("检测到面穿插")
    if thin is not None and thin > 0.08:
        flags.append("可见薄层较多")
    facts = dict(
        faces=len(mesh.faces),
        boundary=int((edges == 1).sum()),
        nonmanifold=int((edges > 2).sum()),
        duplicate=dups,
        degenerate=bad,
        intersections=hits,
        components=len(counts),
        detached=detached,
        supported=supported,
        closed=bool(obj.is_volume),
        winding=bool(obj.is_winding_consistent),
        thin=thin,
        genus=genus,
        alignment=round(aligned, 4),
        flags=flags,
    )
    return obj, facts, category, masks, fits


def severe(d):
    return (
        not d["closed"]
        or not d["winding"]
        or any(
            d[k] for k in ("boundary", "nonmanifold", "duplicate", "degenerate", "intersections")
        )
    )


def shell_needed(obj, d, kind):
    # Do not solidify a card, leaf or deliberately thin open sheet.
    return bool(
        d["thin"] is not None
        and d["thin"] > 0.08
        and ((d["genus"] or 0) >= 3 or d["boundary"] > 100)
        and min(obj.extents) > 0.18
        and kind != "general"
    )


def local_patch(obj):
    mesh = obj.copy()
    if not mesh.is_winding_consistent or not mesh.is_volume:
        trimesh.repair.fix_normals(mesh, multibody=True)
    if not mesh.is_watertight:
        trimesh.repair.fill_holes(mesh)
    if not mesh.is_volume:
        trimesh.repair.fix_normals(mesh, multibody=True)
    return mesh


def seal_shell(obj, kind):
    dense = kind == "sculpture" and len(obj.faces) > 350000
    step = 176 if kind == "building" else 248 if dense else 216
    origin = obj.bounds[0] - 0.09
    shape = np.ceil((obj.extents + 0.18) * step).astype(int)
    grid = np.zeros(shape, bool)
    p = (obj.vertices - origin) * step
    for i in range(3):
        stamp(grid, p, obj.faces, i, (i + 1) % 3, (i + 2) % 3)
    r = round(step * (0.010 if dense else 0.016 if kind == "sculpture" else 0.012))
    grid = nd.minimum_filter(nd.maximum_filter(grid, size=2 * r + 1), size=2 * r - 1)
    votes = np.zeros_like(grid, dtype="uint8")
    for axis in range(3):
        for plane, total in zip(grid.swapaxes(0, axis), votes.swapaxes(0, axis), strict=True):
            total += interior(plane)
    grid |= votes >= 2
    del votes
    building = kind == "building"
    for j, plane in enumerate(grid.swapaxes(0, 1)):
        if not plane.any():
            continue
        height = (j / step - 0.09) / obj.extents[1]
        pad = round(
            step
            * (
                0.058
                if building and height > 0.75
                else 0.028
                if building
                else 0.023
                if dense and height > 0.35
                else 0.046
            )
        )
        kernel = cv2.getStructuringElement(
            cv2.MORPH_RECT if building else cv2.MORPH_ELLIPSE, (2 * pad + 1,) * 2
        )
        swollen = cv2.dilate(plane.astype("uint8"), kernel)
        plane |= cv2.erode(interior(swollen).astype("uint8"), kernel).astype(bool)
    # Infer the foot from nearby intact sections only for a broad pedestal.
    base = round(0.09 * step)
    band = max(4, round((0.016 if dense else 0.032) * step * obj.extents[1]))
    rim = interior(np.any(grid[:, base + band : base + band * 2, :], axis=1))
    footprint = np.any(grid, axis=1)
    if rim.sum() > 0.52 * footprint.sum():
        rim = nd.gaussian_filter(rim.astype("f"), 1.6) > 0.42
        grid[:, :base, :] = False
        grid[:, base : base + band, :] = rim[:, None, :]
    solid = largest(~largest(~grid))
    field = nd.gaussian_filter(solid.astype("f"), 1.09 if building else 1.24, truncate=3.0)
    # Offset the one-voxel dilation when extracting the exterior surface.
    v, f, _, _ = marching_cubes(
        field, 0.61 if building else 0.76, allow_degenerate=False, gradient_direction="ascent"
    )
    v = v / step + origin
    if len(f) > 160000:
        v, f = fast_simplification.simplify(
            v.astype("d"), f.astype("i"), target_count=160000, agg=5
        )
    return trimesh.Trimesh(v, f, process=False)


def polish(mesh, center, scale):
    t = _meshfix.PyTMesh(False)
    t.load_array(mesh.vertices.copy(), mesh.faces.astype("i"))
    t.fill_small_boundaries()
    t.clean(max_iters=4, inner_loops=2)
    v, f = t.return_arrays()
    candidate = trimesh.Trimesh(v, f, process=False)
    if candidate.volume < 0:
        candidate.invert()
    candidate.vertices = relax_vertices(candidate, center, scale)
    return candidate


def source_colors(original, raw):
    vis = original.visual
    old = SimpleNamespace(v=np.float32(raw.vertices), f=np.int32(raw.faces))
    if vis.kind == "texture" and getattr(vis.material, "baseColorTexture", None) is not None:
        old.texture = np.asarray(vis.material.baseColorTexture.convert("RGB"))
        old.uv = np.float32(vis.uv).copy()
        if not np.isfinite(old.uv).all() or old.uv.min() < -0.001 or old.uv.max() > 1.001:
            raise ValueError("Tiled UV")
        old.uv[:, 1] = 1 - old.uv[:, 1]
        old.uv *= np.float32([old.texture.shape[1] - 1, old.texture.shape[0] - 1])
        return old, sample(old.texture, old.uv)
    return None, None


def dress(mesh, original, raw):
    vis = original.visual
    tree = cKDTree(raw.vertices)
    if vis.kind != "texture":
        if vis.kind in ("vertex", "face"):
            mesh.visual.vertex_colors = vis.vertex_colors[tree.query(mesh.vertices)[1]]
        return mesh
    material = vis.material.copy()
    old, colors = source_colors(original, raw)
    if old is None:
        mesh.visual = trimesh.visual.TextureVisuals(material=material)
        return mesh
    v, n, f, uv = atlas_layout(mesh)
    size = 2048
    xy = (uv * [1, -1] + [0, 1]) * (size - 1)
    ids, w, _ = raster(np.float32(np.column_stack([xy, np.ones(len(xy))])), f, size, size)
    valid = ids >= 0
    if valid.mean() < 0.20:
        raise ValueError("Sparse atlas")
    tri = f[ids[valid]]
    pos = interpolate(v, tri, w[valid])
    normal = interpolate(n, tri, w[valid])
    normal /= np.maximum(1e-7, np.linalg.norm(normal, axis=1, keepdims=True))
    fallback = np.float32(colors[tree.query(pos, workers=2)[1]])
    image = np.zeros((size, size, 3), np.uint8)
    image[valid] = np.clip(project_colors(old, pos, normal, fallback), 0, 255).astype("uint8")
    pad = nd.distance_transform_edt(~valid, return_distances=False, return_indices=True)
    material.baseColorTexture = Image.fromarray(image[tuple(pad)])
    return trimesh.Trimesh(
        v,
        f,
        vertex_normals=n,
        visual=trimesh.visual.TextureVisuals(uv=uv, material=material),
        process=False,
    )


def prune(obj):
    """Remove only minor floating debris from a single dominant body."""
    labels, counts = components(obj.vertices, obj.faces, False)
    areas = np.bincount(labels[obj.faces[:, 0]], weights=obj.area_faces)
    low = np.full(len(counts), np.inf)
    np.minimum.at(low, labels, obj.vertices[:, 1] - obj.bounds[0, 1])
    tiny = (areas < obj.area * 0.003) & (low > 0.02)
    if not tiny.any() or areas[tiny].sum() > obj.area * 0.01 or areas.max() < obj.area * 0.99:
        return 0
    obj.update_faces(~tiny[labels[obj.faces[:, 0]]])
    obj.remove_unreferenced_vertices()
    return int(tiny.sum())


def verdict(before, after, overlaps, shell, fragments=0):
    if severe(after) or after["intersections"] is None:
        return "候选仍有拓扑缺陷或检测不完整"
    if before["supported"] and not after["supported"]:
        return "候选的底部支撑退化"
    if (
        after["components"] != before["components"] - fragments
        or after["detached"] > before["detached"]
    ):
        return "部件数量或悬空状态发生异常变化"
    if min(overlaps) < 0.94 or np.mean(overlaps) < 0.97:
        return "八向轮廓偏差过大"
    if (after["thin"] or 0) > (before["thin"] or 0) + 0.02:
        return "薄层占比上升"
    if shell and (after["thin"] is None or after["thin"] > before["thin"] * 0.8):
        return "薄层改善不足"
    return None


def run(src: Path, folder: Path, category: str = "auto", check_only: bool = False):
    folder.mkdir(exist_ok=False, parents=True)
    original, pieces = read_mesh(src)
    center = original.bounds.mean(0)
    span = max(original.extents)
    raw = normalized(original, center, span)
    obj, before, guessed, masks, poses = audit(raw, folder, "before")
    kind = guessed if category == "auto" else category
    result = dict(
        category=kind,
        before=before,
        source_sha=hashlib.sha256(src.read_bytes()).hexdigest(),
        action="inspect",
    )

    def finish(state, reason):
        result.update(state=state, reason=reason)
        (folder / "report.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf8"
        )
        return result

    if check_only:
        return finish("checked", "仅检测，已保留原版")
    fragments = prune(obj) if pieces == 1 and before["detached"] and kind != "general" else 0
    result["fragments"] = fragments
    bodies = before["components"] - fragments
    shell = shell_needed(obj, before, kind)
    if not severe(before) and not shell and not fragments:
        if before["detached"] or (before["thin"] or 0) > 0.08:
            return finish("review", "存在可疑薄层或独立部件，保留原版待复核")
        return finish("clean", "未发现需要自动修复的缺陷")
    vis = original.visual
    if pieces > 1 or (bodies > 1 and (shell or before["intersections"])):
        return finish("review", "多部件场景，保留原有装配关系")
    if vis.kind == "texture" and (
        getattr(vis.material, "alphaMode", None) in ("BLEND", "MASK")
        or any(
            getattr(vis.material, k, None) is not None
            for k in (
                "normalTexture",
                "occlusionTexture",
                "metallicRoughnessTexture",
                "emissiveTexture",
            )
        )
    ):
        return finish("review", "多通道材质或透明贴图需人工保留")
    result["action"] = "volume" if shell else "local"
    (folder / "stage.txt").write_text("repair", encoding="ascii")
    candidate = seal_shell(obj, kind) if shell else local_patch(obj)
    if shell or not candidate.is_volume or before["intersections"]:
        if bodies != 1 or min(obj.extents) < 0.01 or len(obj.faces) < 4:
            return finish("review", "开放薄片或独立部件不适合强制封闭")
        try:
            candidate = polish(candidate, center, span / 2)
        except ValueError:
            return finish("reverted", "局部修正未收敛，已回退原版")
    candidate = dress(candidate, original, raw)
    candidate.apply_scale(span / 2)
    candidate.apply_translation(center)
    dst = folder / "candidate.glb"
    candidate.export(dst, include_normals=True)
    (folder / "stage.txt").write_text("verify", encoding="ascii")
    saved, _ = read_mesh(dst)
    _, after, _, out_masks, _ = audit(normalized(saved, center, span), folder, "after", poses)
    overlaps = [
        round(float((a & b).sum() / max(1, (a | b).sum())), 6)
        for a, b in zip(masks, out_masks, strict=True)
    ]
    result.update(after=after, overlaps=overlaps)
    reason = verdict(before, after, overlaps, shell, fragments)
    if reason:
        return finish("reverted", reason + "，已回退原版")
    return finish("accepted", "修复通过几何复检，外观待人工确认")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--category", choices=CATEGORIES, default="auto")
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    print(run(args.source, args.folder, args.category, args.check_only), flush=True)
