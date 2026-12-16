"""Load native models from real history without replacing users' scene or cameras."""

import sys
import time

import bpy
import forma_agent as agent

assert agent.bl_info["version"] >= (1, 2, 0)
assert hasattr(bpy.ops.forma, "code")
initial = {o.as_pointer() for o in bpy.context.scene.objects}
p = bpy.context.scene.forma
p.show_material = False


def run(task):
    assert "FINISHED" in bpy.ops.forma.action(task=task)
    start = time.monotonic()
    while agent.runtime["job"]:
        assert time.monotonic() - start < 100
        agent.tick()
        time.sleep(0.1)
    print(agent.runtime["message"], flush=True)


run("history")
for uid in sys.argv[sys.argv.index("--") + 1 :]:
    p.history_id = uid
    assert p.history_id == uid
    run("resume")
    assert len(agent.runtime["received"]) == 1
    record = agent.runtime["received"][0]
    assert record["native"] and record["id"] == uid
    collection = bpy.data.collections[record["collection"]]
    assert len(collection.objects) > 0
    for obj in collection.objects:
        assert obj.type == "MESH" and obj.data.uv_layers.active and obj.library is None
        assert any(
            node.type == "TEX_IMAGE" and node.image.packed_file
            for node in obj.material_slots[0].material.node_tree.nodes
        )
    assert initial.issubset({o.as_pointer() for o in bpy.context.scene.objects})
    print("NATIVE_OK", uid, len(collection.objects), record["faces"], flush=True)
