"""Test the installed add-on on a generated open cube in a new background process."""

import json
import time
from pathlib import Path
from uuid import uuid4

import bpy
import forma_agent as plugin

assert plugin.__file__ and hasattr(bpy.types.Scene, "forma")
output = Path(__file__).resolve().parents[2] / "outputs/blender" / ("selection-" + uuid4().hex[:8])
output.mkdir()
p = bpy.context.scene.forma
p.show_material = False


def command(text):
    p.command = text
    assert "FINISHED" in bpy.ops.forma.action(task="command"), plugin.runtime["message"]
    limit = time.monotonic() + 120
    while plugin.runtime["job"]:
        assert time.monotonic() < limit
        plugin.tick()
        time.sleep(0.12)
    print(text, plugin.runtime["message"], flush=True)
    return plugin.runtime["report"]


mesh = bpy.data.meshes.new("QA opening")
mesh.from_pydata(
    [(x, y, z) for z in (0, 1) for y in (0, 1) for x in (0, 1)],
    [],
    [(0, 2, 3, 1), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)],
)
mesh.update()
item = bpy.data.objects.new("QA open cube", mesh)
bpy.context.scene.collection.objects.link(item)
item.location = (2, 0, 0)
bpy.ops.object.select_all(action="DESELECT")
item.select_set(True)
bpy.context.view_layer.objects.active = item
p.category = "general"
command("分析当前场景")
report = command("检测选中模型")
assert report.get("repair") == "checked", report
assert not item.hide_get()
report = command("修复选中模型的破面")
assert report.get("repair") == "accepted", report
assert len(item.data.polygons) == 5 and item.hide_get()
result = bpy.context.active_object
assert result != item and len(result.data.polygons) == 12
assert abs((result.matrix_world @ result.data.vertices[0].co).x - 2.5) < 0.52
command("使用青铜材质")
assert bpy.context.active_object != result and result.hide_get()
path = output / "copy.glb"
assert "FINISHED" in bpy.ops.forma.export_glb(filepath=str(path)) and path.is_file()
(output / "verified.json").write_text(json.dumps(report, ensure_ascii=False), encoding="utf8")
print("SELECTION_OK", output)
