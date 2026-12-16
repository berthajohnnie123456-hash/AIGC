"""Run in a disposable Blender process. Command line: <out> <viewset> <selection or replay id>."""

import json
import sys
import time
from pathlib import Path

import bpy

root = Path(__file__).resolve().parents[2]
name, uid, choice, *options = sys.argv[sys.argv.index("--") + 1 :]
if not hasattr(bpy.types.Scene, "forma"):
    sys.path.insert(0, str(root / "blender"))
import forma_agent as addon  # noqa: E402

if not hasattr(bpy.types.Scene, "forma"):
    addon.register()
assert addon.bl_info["version"] >= (1, 1, 0)
out = root / "outputs/blender" / name
out.mkdir(exist_ok=False)
p = bpy.context.scene.forma
p.view_id = uid
p.show_material = False
p.seed = 917 if "villa" in name else 2026
p.profile = "extreme" if "--extreme" in options else "quality"
for obj in bpy.context.scene.objects:
    obj.hide_set(True)
    obj.hide_render = True


def run(task):
    if task in ("history", "resume"):
        assert "FINISHED" in bpy.ops.forma.action(task=task)
    else:
        assert "FINISHED" in bpy.ops.forma.views(task=task)
    start = time.monotonic()
    last = ""
    while addon.runtime["job"]:
        assert time.monotonic() - start < 1300
        addon.tick()
        text = addon.runtime["message"]
        if text != last:
            print(text, flush=True)
            last = text
        time.sleep(0.15)


run("restore")
assert addon.runtime["views"]["id"] == uid
assert len(addon.runtime["icons"]) == 6
print("RESTORE_OK", uid, flush=True)
if choice == "local":
    p.pictures = json.dumps([str(root / "outputs/viewsets" / uid / "board.png")])
    run("board")
    assert p.view_id != uid and addon.runtime["views"]["id"] == p.view_id
    before = p.view_id
    addon.begin(
        bpy.context, "replace", index=2, replacement=str(root / "outputs/viewsets" / uid / "2.png")
    )
    while addon.runtime["job"]:
        addon.tick()
        time.sleep(0.1)
    assert addon.runtime["views"]["parent"] == before
    assert addon.runtime["views"]["views"][2]["origin"] == "replacement"
    print("REPLACE_OK")
else:
    if len(choice) == 32:
        run("history")
        p.history_id = choice
        run("resume")
    else:
        p.include = [str(i) in choice for i in range(6)]
        run("build")
    report = addon.runtime["report"]
    stages = addon.runtime["received"]
    assert report.get("status") == "generated", report
    assert [s["stage"] for s in stages][:3] == ["structure", "mesh", "v1"]
    assert stages[-1]["textures"] > 0
    (out / "report.json").write_text(
        json.dumps(dict(report=report, stages=stages), ensure_ascii=False, indent=2),
        encoding="utf8",
    )
    bpy.ops.wm.save_as_mainfile(filepath=str(out / "model.blend"), copy=True, compress=True)
    print("VIEWS_OK", report["id"], flush=True)
addon.clear_views()
