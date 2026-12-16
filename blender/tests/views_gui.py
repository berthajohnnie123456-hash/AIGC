"""Check preview loading in a disposable Blender UI. Only capture this Blender window."""

import sys
import time
import traceback
from pathlib import Path

import bpy
import forma_agent as agent

uid, name = sys.argv[sys.argv.index("--") + 1 :]
output = Path(__file__).resolve().parents[2] / "outputs" / "blender" / name
output.mkdir(exist_ok=False)
start = time.monotonic()
step = 0


def inspect():
    global step
    try:
        if time.monotonic() - start > 90:
            raise TimeoutError("panel display")
        window = bpy.context.window_manager.windows[0]
        area = next(a for a in window.screen.areas if a.type == "VIEW_3D")
        region = next(r for r in area.regions if r.type == "WINDOW")
        with bpy.context.temp_override(window=window, area=area, region=region):
            p = window.scene.forma
            if step == 0:
                area.spaces.active.show_region_ui = True
                p.view_id = uid
                assert "FINISHED" in bpy.ops.forma.views(task="restore")
                step = 1
                return 1
            if agent.runtime["job"]:
                return 0.2
            if step == 1:
                next(
                    r for r in area.regions if r.type == "UI"
                ).active_panel_category = "Forma Agent"
                step = 2
                return 2
            assert agent.runtime["views"]["id"] == uid
            assert len(agent.runtime["icons"]) == 6
            assert all(i.icon_id for i in agent.runtime["icons"].values())
            assert "FINISHED" in bpy.ops.screen.screenshot(filepath=str(output / "panel.png"))
            print("VIEWS_GUI_OK", flush=True)
    except Exception:
        traceback.print_exc()
    return None


bpy.app.timers.register(inspect, first_interval=2.0)
