"""Show the installed code-model panel in a dedicated benchmark window."""

import sys
import time
from pathlib import Path

import bpy
import forma_agent as addon

uid = sys.argv[sys.argv.index("--") + 1]
folder = Path(__file__).resolve().parents[2] / "outputs" / uid
assert Path(bpy.data.filepath).resolve() == folder / "code" / "model.blend"
assert addon.bl_info["version"] >= (1, 2, 0)
phase = 0
start = time.monotonic()


def show():
    global phase
    win = bpy.context.window_manager.windows[0]
    area = next(a for a in win.screen.areas if a.type == "VIEW_3D")
    with bpy.context.temp_override(window=win, area=area):
        if not phase:
            area.spaces.active.show_region_ui = True
            area.spaces.active.region_3d.view_camera_offset = (0, 0)
            assert "FINISHED" in bpy.ops.forma.action(task="health")
            phase = 1
            return 0.75
        if phase == 1:
            next(r for r in area.regions if r.type == "UI").active_panel_category = "Forma Agent"
            area.spaces.active.region_3d.view_location.x = 0.35
            phase = 2
            return 1
        if addon.runtime["job"] and time.monotonic() - start < 15:
            return 0.3
        assert "FINISHED" in bpy.ops.screen.screenshot(filepath=str(folder / "panel.png"))
        print("CODE_PANEL_OK", addon.runtime["connection"], flush=True)
    return None


bpy.app.timers.register(show, first_interval=1.5)
