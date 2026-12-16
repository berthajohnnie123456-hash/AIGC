"""Headless conversion and audit, run only with Blender --background --factory-startup."""

import json
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector


def texture(name, spec, index):
    color, metal, rough, style = spec
    rgb = np.array(list(bytes.fromhex(color[1:]))) / 255
    base = np.where(rgb < 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    n = 1024
    y, x = np.mgrid[:n, :n] * (2 * np.pi / n)
    noise = np.random.default_rng(index + 12).normal(0, 1, (n, n))
    wave = np.sin(6 * x + 2 * y + np.sin(y * 3)) + np.cos(11 * y - 5 * x + 2 * np.sin(x))
    grain = {
        "stone": 0.04 * wave + 0.075 * noise,
        "paint": 0.015 * noise,
        "metal": 0.04 * noise + 0.035 * wave,
        "wood": 0.14 * np.sin(52 * x + 3 * wave) + 0.04 * noise,
        "glass": 0.014 * wave,
        "fabric": 0.065 * (np.sin(250 * x) + np.cos(260 * y)) + 0.035 * noise,
    }[style]
    pixels = np.ones((n, n, 4), np.float32)
    pixels[:, :, :3] = np.clip(base * (1 + grain[:, :, None]), 0, 1)
    image = bpy.data.images.new("Forma_" + name, n, n, alpha=False)
    # Blender stores float pixels in scene-linear space.
    image.pixels.foreach_set(pixels.ravel())
    image.update()
    image.pack()
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.diffuse_color = (*base, 1.0)
    mat.metallic = metal
    mat.roughness = rough
    tree = mat.node_tree
    bsdf = next(node for node in tree.nodes if node.type == "BSDF_PRINCIPLED")
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = image
    tex.location = (-520, 260)
    tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    return mat


def overlaps(uv):
    # Separating-axis test on both sets of edges. Mere seam contact is not overlap.
    lo, hi = uv.min(1), uv.max(1)
    count = 0
    for i, a in enumerate(uv):
        js = np.flatnonzero(((hi > lo[i]) & (lo < hi[i])).all(1))
        b = uv[js[js > i]]
        if not len(b):
            continue

        def penetrates(p, q):
            d = np.roll(p, -1, axis=1) - p
            axes = np.stack((-d[:, :, 1], d[:, :, 0]), axis=2)
            u = p @ axes.transpose(0, 2, 1)
            v = q @ axes.transpose(0, 2, 1)
            return (np.minimum(u.max(1), v.max(1)) - np.maximum(u.min(1), v.min(1)) > 1e-11).all(1)

        count += int((penetrates(a[None], b) & penetrates(b, a[None])).sum())
    return count


def inspect(mesh):
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bad = sum(not e.is_manifold or not e.is_contiguous for e in bm.edges)
    badverts = sum(not v.is_manifold for v in bm.verts)
    flat = sum(p.calc_area() <= 1e-13 for p in bm.faces)
    positive = bm.calc_volume(signed=True) > 0
    bm.free()
    layer = mesh.uv_layers.active
    if layer is None or not all(len(f.vertices) == 3 for f in mesh.polygons):
        raise ValueError("Missing UVs or modified topology")
    uv = np.array([c.uv[:] for c in layer.data], dtype=np.float64).reshape(-1, 3, 2)
    a, b = uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]
    areas = np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) * 0.5
    overlap = overlaps(uv)
    valid = bool(
        np.isfinite(uv).all() and uv.min() >= -1e-6 and uv.max() <= 1.000001 and areas.min() > 1e-12
    )
    return dict(
        faces=len(mesh.polygons),
        invalid_edges=bad,
        invalid_vertices=badverts,
        degenerate=flat,
        positive_volume=positive,
        uv_in_bounds_and_nonzero=valid,
        uv_coverage=round(float(areas.sum()), 4),
        uv_overlaps=overlap,
        passed=bool(valid and positive and not (flat or bad or badverts or overlap)),
    )


def studio(scene):
    camera = bpy.data.objects.new("Studio Camera", bpy.data.cameras.new("Studio"))
    scene.collection.objects.link(camera)
    scene.camera = camera
    points = [
        o.matrix_world @ Vector(p) for o in scene.objects if o.type == "MESH" for p in o.bound_box
    ]
    center = Vector((0, 0, max(p.z for p in points) / 2))
    direction = Vector((0.20, -1, 0.135)).normalized()
    rot = direction.to_track_quat("Z", "Y")
    extent = max(abs(v) for p in points for v in (rot.inverted() @ (p - center))[:2]) * 2.26
    camera.location = center + direction * 6
    camera.rotation_euler = rot.to_euler()
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = extent
    scene.world = bpy.data.worlds.new("Soft studio")
    scene.world.use_nodes = True
    bg = next(n for n in scene.world.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs["Color"].default_value = (0.33, 0.38, 0.45, 1)
    for name, offset, power, width in [
        ("Key", (-3, -4, 4), 640, 4),
        ("Fill", (3, -3, 1), 210, 4),
        ("Rim", (1, 2, 3), 620, 3),
    ]:
        light = bpy.data.objects.new(name, bpy.data.lights.new(name, "AREA"))
        scene.collection.objects.link(light)
        light.location = center + Vector(offset)
        light.rotation_euler = Vector(offset).to_track_quat("Z", "Y").to_euler()
        light.data.energy = power
        light.data.size = width
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                s = area.spaces.active
                s.overlay.show_overlays = False
                s.shading.color_type = "TEXTURE"
                s.region_3d.view_perspective = "ORTHO"
                s.region_3d.view_rotation = rot
                s.region_3d.view_location = center
                s.region_3d.view_distance = extent * 1.5
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 8
    scene.cycles.use_denoising = True
    scene.render.resolution_x = scene.render.resolution_y = 900
    scene.render.resolution_percentage = 100
    scene.render.filepath = "//renders/model-"


def convert(root):
    if not bpy.app.background or not json.loads((root / "geometry.json").read_text())["passed"]:
        raise ValueError("Geometry not approved")
    data = json.loads((root / "meshes.json").read_text(encoding="utf8"))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    meshes = {}
    for kind, record in data["geometry"].items():
        mesh = bpy.data.meshes.new(kind)
        mesh.from_pydata(record["vertices"], [], record["faces"])
        mesh.update()
        if mesh.validate():
            raise ValueError("Unexpected geometry repair")
        uv = mesh.uv_layers.new(name="UVMap")
        uv.data.foreach_set("uv", np.float32(record["uvs"]).ravel())
        if kind not in ("box", "roof", "arch"):
            for face in mesh.polygons:
                face.use_smooth = kind not in ("taper", "rod", "drum") or abs(face.normal.y) < 0.99
        meshes[kind] = mesh
    mats = {
        name: texture(name, spec, i) for i, (name, spec) in enumerate(data["materials"].items())
    }
    collection = bpy.data.collections.new("Forma · Codex")
    scene.collection.children.link(collection)
    basis = Matrix.Rotation(np.pi / 2, 4, "X")
    for part in data["parts"]:
        mesh = meshes[part["shape"]]
        obj = bpy.data.objects.new(part["name"], mesh)
        collection.objects.link(obj)
        obj.matrix_world = basis @ Matrix(np.array(part["matrix"]).reshape(4, 4).T)
        surface = mats[part["material"]]
        if not mesh.materials:
            mesh.materials.append(surface)
        obj.material_slots[0].link = "OBJECT"
        obj.material_slots[0].material = surface
    bpy.context.view_layer.update()
    studio(scene)
    stage = root / "model.blend"
    if stage.exists():
        raise FileExistsError(stage)
    bpy.ops.wm.save_as_mainfile(filepath=str(stage), compress=True)
    bpy.ops.wm.open_mainfile(filepath=str(stage), load_ui=False, use_scripts=False)
    scene = bpy.context.scene
    solids = [o for o in scene.objects if o.type == "MESH"]
    checks = {m.name: inspect(m) for m in bpy.data.meshes}
    textures = {}
    for mat in {o.material_slots[0].material for o in solids}:
        shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        img = shader.inputs["Base Color"].links[0].from_node.image
        textures[mat.name] = dict(
            packed=bool(img.packed_file and img.packed_file.size > 0),
            size=list(img.size),
            image=img.name,
        )
    matches = len(solids) == len(data["parts"]) and all(
        obj.data.name == part["shape"]
        and obj.material_slots[0].material == mats_after
        and np.allclose(
            np.array(obj.matrix_world),
            np.array(basis) @ np.array(part["matrix"]).reshape(4, 4).T,
            atol=1e-5,
        )
        for obj, part, mats_after in zip(
            bpy.data.collections["Forma · Codex"].objects,
            data["parts"],
            [bpy.data.materials[part["material"]] for part in data["parts"]],
            strict=True,
        )
    )
    report = dict(
        blender=bpy.app.version_string,
        objects=len(solids),
        triangles=sum(len(o.data.polygons) for o in solids),
        meshes=checks,
        textures=textures,
        transforms_and_materials=matches,
        uv_scope="per shared mesh, tiling materials; not a scene-wide lightmap",
        passed=bool(
            matches
            and checks
            and textures
            and all(o["passed"] for o in checks.values())
            and all(t["packed"] and min(t["size"]) >= 1024 for t in textures.values())
        ),
    )
    (root / "audit.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    if not report["passed"]:
        raise ValueError("Blend validation failed")
    bpy.ops.object.select_all(action="DESELECT")
    for obj in solids:
        obj.select_set(True)
    result = bpy.ops.export_scene.gltf(
        filepath=str(root / "preview.glb"),
        export_format="GLB",
        use_selection=True,
        export_animations=False,
        export_cameras=False,
        export_lights=False,
    )
    if "FINISHED" not in result:
        raise ValueError("Preview export failed")
    scene.render.filepath = str(root / "preview.png")
    bpy.ops.render.render(write_still=True)
    print("CODE_MODEL_OK", len(solids))


if __name__ == "__main__":
    convert(Path(sys.argv[sys.argv.index("--") + 1]))
