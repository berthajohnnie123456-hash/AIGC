"""Run in a factory Blender. Only the selected visible triangles enter BMesh."""

import json
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np

root = Path(sys.argv[sys.argv.index("--") + 1])


def quality(a, b, c):
    area = (b - a).cross(c - a).length
    return (
        3.464101615
        * area
        / max(1e-16, (b - a).length_squared + (c - b).length_squared + (a - c).length_squared)
    )


def edit():
    with np.load(root / "patch.npz", allow_pickle=False) as data:
        v, f, uv, boundary = [data[k] for k in ("v", "f", "uv", "boundary")]
        gain, angle = data["limits"]
    bm = bmesh.new()
    verts = {int(i): bm.verts.new(v[i]) for i in np.unique(f)}
    for row in f:
        bm.faces.new([verts[int(i)] for i in row])
    bm.normal_update()
    ids = {val: k for k, val in verts.items()}

    def valid_uv(a, b, c, d):
        if not len(uv):
            return True
        p, q, r, s = (uv[ids[t]] for t in (a, b, c, d))

        def area(x, y, z):
            u, w = y - x, z - x
            return u[0] * w[1] - u[1] * w[0]

        return area(p, q, r) * area(p, q, s) < -1e-17 and area(r, s, p) * area(r, s, q) < -1e-17

    # UV islands use independent vertex IDs. Never rotate through a split seam.
    options = []
    for edge in bm.edges:
        if not edge.is_contiguous or edge.calc_face_angle() > angle:
            continue
        a, b = edge.verts
        left, right = edge.link_faces
        c = next(pt for pt in left.verts if pt not in edge.verts)
        d = next(pt for pt in right.verts if pt not in edge.verts)
        if c == d or bm.edges.get((c, d)) or not valid_uv(a, b, c, d):
            continue
        x, y, z, w = (p.co for p in (a, b, c, d))
        old = min(quality(x, y, z), quality(x, y, w))
        new = min(quality(z, w, x), quality(z, w, y))
        if new - old < gain:
            continue
        n = left.normal + right.normal
        first = (w - z).cross(x - z)
        second = (w - z).cross(y - z)
        if (
            first.dot(n) * second.dot(n) >= 0
            or min(abs(t.normalized().dot(n.normalized())) for t in (first, second)) < 0.98
        ):
            continue
        options.append((new - old, edge, (a, b, c, d)))
    touched = set()
    flips = 0
    for _, edge, points in sorted(options, key=lambda entry: -entry[0]):
        if touched.intersection(points) or not edge.is_valid:
            continue
        if bmesh.utils.edge_rotate(edge, False):
            touched.update(points)
            flips += 1
    # Limit filling to small complete physical boundary loops wholly in this patch.
    remaining = {bm.edges.get((verts[int(i)], verts[int(j)])) for i, j in boundary}
    remaining.discard(None)
    filled = 0
    while remaining:
        todo = [remaining.pop()]
        loop = set(todo)
        while todo:
            for vert in todo.pop().verts:
                for e in vert.link_edges:
                    if e in remaining:
                        remaining.remove(e)
                        loop.add(e)
                        todo.append(e)
        points = {p for e in loop for p in e.verts}
        if not 3 <= len(loop) <= 12 or any(not e.is_boundary for e in loop):
            continue
        if any(sum(e in loop for e in p.link_edges) != 2 for p in points):
            continue
        if sum(e.calc_length() for e in loop) > 0.22:
            continue
        made = bmesh.ops.holes_fill(bm, edges=list(loop), sides=12)["faces"]
        if made:
            bmesh.ops.triangulate(bm, faces=made)
            filled += 1
    bm.normal_update()
    out = np.array([[ids[vert] for vert in face.verts] for face in bm.faces], dtype=np.int32)
    bm.free()
    np.save(root / "faces.npy", out)
    (root / "edit.json").write_text(
        json.dumps(dict(flips=flips, filled=filled, blender=bpy.app.version_string))
    )


def pack():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(
        filepath=str(root / "model.glb"), import_pack_images=True, import_scene_extras=False
    )

    def check():
        (obj,) = [o for o in bpy.context.scene.objects if o.type == "MESH"]
        if not len(obj.data.polygons) or obj.data.validate(verbose=False):
            raise ValueError("Invalid edit")
        images = [im for im in bpy.data.images if im.source == "FILE" and im.type == "IMAGE"]
        if any(not im.packed_file for im in images) or (images and not obj.data.uv_layers):
            raise ValueError("Missing texture or UV")
        return obj, len(images)

    obj, count = check()
    obj["forma_run"] = root.parents[3].name
    obj["forma_iteration"] = int(root.parents[1].name)
    obj["forma_patch"] = root.name
    path = str(root / "model.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path, compress=True)
    bpy.ops.wm.open_mainfile(filepath=path, load_ui=False, use_scripts=False)
    saved, n = check()
    if n != count:
        raise ValueError("Missing packed images")
    (root / "packed.json").write_text(
        json.dumps(dict(faces=len(saved.data.polygons), images=n, uv=len(saved.data.uv_layers)))
    )


if sys.argv[-1] == "edit":
    edit()
else:
    pack()
