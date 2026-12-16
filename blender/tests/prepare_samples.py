"""Extract independent, packed demo scenes from live.py in a disposable background process."""

import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector

root = Path(__file__).resolve().parents[2] / "outputs" / "blender"
folder = root / sys.argv[sys.argv.index("--") + 1]
multi = "--views" in sys.argv


def validate(names):
    assert len(bpy.data.collections) == len(names) and len(names) in (3, 4)
    for name in names:
        group = bpy.data.collections[name]
        assert group.hide_viewport == group.hide_render == (name != names[-1])
        if name in names[2:]:
            assert any(
                n.type == "TEX_IMAGE"
                and n.image
                and n.image.packed_file
                and tuple(n.image.size) == (2048, 2048)
                for obj in group.objects
                if obj.type == "MESH"
                for mat in obj.data.materials
                if mat and mat.node_tree
                for n in mat.node_tree.nodes
            )


def prepare(key, title):
    assert bpy.app.background
    output = (
        root / "extreme"
        if "--extreme" in sys.argv
        else root
        / ("reviewed" if "--weighted" in sys.argv else "view-samples" if multi else "samples")
    )
    output.mkdir(exist_ok=True)
    target = output / (title + ".blend")
    preview = output / (title + ".png")
    if target.exists() or preview.exists():
        raise FileExistsError(target)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if multi and not hasattr(bpy.types.Scene, "forma"):
        import addon_utils

        assert addon_utils.enable("forma_agent")
    scene = bpy.context.scene
    source = folder
    if multi:
        source = root / sys.argv[sys.argv.index("--") + 1 + int(key == "villa")]
    record = json.loads(
        (source / ("report.json" if multi else key + ".json")).read_text(encoding="utf8")
    )
    names = [item["collection"] for item in record["stages"]]
    with bpy.data.libraries.load(
        str(source / ("model.blend" if multi else key + ".blend")), link=False
    ) as (_, dst):
        dst.collections = names.copy()
    for group in dst.collections:
        scene.collection.children.link(group)
        group.hide_viewport = group.hide_render = group.name != names[-1]
    bpy.context.view_layer.update()
    active = [o for o in bpy.data.collections[names[-1]].objects if o.type == "MESH"]
    for o in active:
        o.select_set(True)
    bpy.context.view_layer.objects.active = active[0]
    pts = [o.matrix_world @ Vector(c) for o in active for c in o.bound_box]
    lo, hi = [Vector([op(v[i] for v in pts) for i in range(3)]) for op in (min, max)]
    center = (lo + hi) * 0.5
    direction = Vector((0.14, -1, 0.14 if key == "sheep" else 0.23)).normalized()
    rot = direction.to_track_quat("Z", "Y")
    extent = max(abs(a) for pt in pts for a in (rot.inverted() @ (pt - center))[:2]) * 2.15
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                space = area.spaces.active
                space.overlay.show_overlays = False
                space.shading.type = "SOLID"
                space.shading.light = "FLAT"
                space.shading.color_type = "TEXTURE"
                space.region_3d.view_perspective = "ORTHO"
                space.region_3d.view_rotation = rot
                space.region_3d.view_location = center
                space.region_3d.view_distance = extent * 1.48
    cam = bpy.data.objects.new("Preview", bpy.data.cameras.new("Preview"))
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.location = center + direction * extent * 2
    cam.rotation_euler = rot.to_euler()
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = extent
    scene.world = bpy.data.worlds.new("Studio")
    scene.world.use_nodes = True
    background = next(n for n in scene.world.node_tree.nodes if n.type == "BACKGROUND")
    background.inputs["Color"].default_value = (0.63, 0.69, 0.77, 1)
    background.inputs["Strength"].default_value = 1.0
    for name, offset, watts, width in [
        ("Key", (-3, -4, 4), 900, 4),
        ("Fill", (3, -3, 1), 350, 4),
        ("Edge", (1, 2, 3), 650, 3),
    ]:
        light = bpy.data.objects.new(name, bpy.data.lights.new(name, "AREA"))
        scene.collection.objects.link(light)
        light.location = center + Vector(offset)
        light.rotation_euler = Vector(offset).to_track_quat("Z", "Y").to_euler()
        light.data.energy = watts
        light.data.size = width
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 8
    scene.cycles.use_denoising = True
    scene.render.resolution_x = scene.render.resolution_y = 768
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = "//renders/" + title + "-"
    if multi and hasattr(scene, "forma"):
        run = json.loads(
            (root.parent / record["report"]["id"] / "manifest.json").read_text(encoding="utf8")
        )
        scene.forma.view_id = run["studio"]["viewset"]
        scene.forma.saved_group = scene.forma.view_id
        scene.forma.seed = run["studio"]["seed"]
        scene.forma.profile = run["studio"]["profile"]
        scene.forma.category = run["studio"]["category"]
        scene.forma.include = [i in run["studio"]["selected"] for i in range(6)]
    validate(names)
    bpy.ops.wm.save_as_mainfile(filepath=str(target), compress=True)
    bpy.ops.wm.open_mainfile(filepath=str(target), load_ui=False, use_scripts=False)
    validate(names)
    print("SAMPLE_OK", title, center, extent, flush=True)
    bpy.context.scene.render.filepath = str(preview)
    bpy.ops.render.render(write_still=True)


for key, title in (("sheep", "Three-Sheep"), ("villa", "European-Villa")):
    if not ({"--sheep", "--villa"} & set(sys.argv)) or "--" + key in sys.argv:
        prepare(key, title)
