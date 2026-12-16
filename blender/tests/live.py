"""Blender integration test in a separate factory-startup process."""

import json
import sys
import time
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[2]
args = sys.argv[sys.argv.index("--") + 1 :]
folder = ROOT / "outputs/blender" / args[0]
folder.mkdir(parents=True, exist_ok=False)
if "source" in args:
    sys.path.insert(0, str(ROOT / "blender"))
import forma_agent as plugin  # noqa: E402

if not hasattr(bpy.types.Scene, "forma"):
    plugin.register()


def pump(task, timeout=2400):
    start = time.monotonic()
    print("START", task, flush=True)
    assert "FINISHED" in bpy.ops.forma.action(task=task)
    prev = None
    while plugin.runtime["job"]:
        assert time.monotonic() - start < timeout
        plugin.tick()
        state = plugin.runtime["message"]
        if prev != state:
            print(round(time.monotonic() - start, 1), state, flush=True)
            prev = state
            if task == "generate" or task == "resume":
                (folder / "events.jsonl").open("a", encoding="utf8").write(
                    json.dumps(
                        dict(
                            time=time.time(),
                            message=state,
                            report=plugin.runtime["report"],
                            stages=plugin.runtime["received"],
                        ),
                        ensure_ascii=False,
                    )
                    + "\n"
                )
        time.sleep(0.15)
    print("DONE", plugin.runtime["message"], flush=True)


p = bpy.context.scene.forma
p.show_material = False
pump("health", 60)
assert plugin.runtime["connection"] == "工作台已连接"
for obj in bpy.context.scene.objects:
    if obj.type == "MESH":
        obj.hide_set(True)
        obj.hide_render = True
for subject in args[1:]:
    if subject == "source":
        continue
    if subject in ("sheep", "villa"):
        p.image = str(ROOT / "outputs/quality" / subject / "view0.png")
        p.side = str(ROOT / "outputs/quality/villa/view1.png") if subject == "villa" else ""
        p.profile = "ultra" if subject == "sheep" else "quality"
        p.seed = 2026 if subject == "sheep" else 917
        p.category = "sculpture" if subject == "sheep" else "building"
        pump("generate")
    else:
        pump("history", 30)
        p.history_id = subject
        pump("resume")
    stages = plugin.runtime["received"]
    result = plugin.runtime["report"]
    record = dict(blender=bpy.app.version_string, subject=subject, stages=stages, report=result)
    print(record, flush=True)
    (folder / (subject + ".json")).write_text(
        json.dumps(record, ensure_ascii=False, indent=2), encoding="utf8"
    )
    assert result.get("status") == "generated", result
    assert [s["stage"] for s in stages][:3] == ["structure", "mesh", "v1"], record
    assert stages[2]["textures"] and all(s["faces"] > 0 for s in stages)
    if result["repair"] == "accepted":
        assert stages[-1]["stage"] == "v2"
    assert all(bpy.data.collections[s["collection"]].hide_viewport for s in stages[:-1])
    assert not bpy.data.collections[stages[-1]["collection"]].hide_viewport
    bpy.ops.wm.save_as_mainfile(
        filepath=str(folder / (subject + ".blend")), copy=True, compress=True
    )
    for s in stages:
        c = bpy.data.collections[s["collection"]]
        c.hide_viewport = True
        c.hide_render = True
    bpy.context.view_layer.update()
print("BLENDER_LIVE_OK", flush=True)
