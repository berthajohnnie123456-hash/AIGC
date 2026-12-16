"""Verify real HTTP sync, archived originals and paired Blender imports."""

import sys
import time
from pathlib import Path

import bpy
import forma_agent as addon

root = Path(__file__).resolve().parents[2]
assert addon.bl_info["version"] >= (1, 4, 0)
for uid in sys.argv[sys.argv.index("--") + 1 :]:
    source = root / "outputs" / uid / "iter_1/model.glb"
    bpy.ops.import_scene.gltf(filepath=str(source), import_pack_images=True)
    (old,) = [obj for obj in bpy.context.selected_objects if obj.type == "MESH"]
    bpy.context.view_layer.objects.active = old
    old["forma_run"] = uid
    old["forma_stage"] = "v1"
    old.location.x += 1.25
    bpy.context.view_layer.update()
    assert addon.patch_target(bpy.context) == (uid, 1)
    bpy.context.scene.forma.show_material = False
    assert bpy.ops.forma.action(task="retopo") == {"FINISHED"}
    deadline = time.monotonic() + 50
    while addon.runtime["job"]:
        assert time.monotonic() < deadline
        addon.tick()
        time.sleep(0.1)
    obj = bpy.context.active_object
    print(addon.runtime["message"])
    assert obj != old and old.hide_get() and obj.matrix_world == old.matrix_world
    assert addon.patch_target(bpy.context) == (uid, 1)
    assert addon.runtime["received"][-1]["textures"] > 0
    assert obj.get("forma_patch") == "3"
    print("PATCH_SYNC_OK", uid, len(obj.data.polygons), flush=True)
