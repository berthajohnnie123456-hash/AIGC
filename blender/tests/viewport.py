"""Run in a separate, disposable Blender GUI session. Replay actual job data using native timers."""

import json
import sys
import time
import traceback
from pathlib import Path

import bpy
import forma_agent as addon

ROOT = Path(__file__).resolve().parents[2]
name, uid = sys.argv[sys.argv.index("--") + 1 :]
output = ROOT / "outputs/blender" / name
output.mkdir(parents=True, exist_ok=False)
start = time.monotonic()
phase = 0
seen = 0


def record(text):
    with (output / "viewport.log").open("a", encoding="utf8") as f:
        print(round(time.monotonic() - start, 2), text, file=f)


def observe():
    global phase, seen
    try:
        if time.monotonic() - start > 210:
            raise TimeoutError("Blender UI preview timed out")
        window = bpy.context.window_manager.windows[0]
        area = next(a for a in window.screen.areas if a.type == "VIEW_3D")
        region = next(r for r in area.regions if r.type == "WINDOW")
        with bpy.context.temp_override(window=window, area=area, region=region):
            scene = bpy.context.scene
            settings = scene.forma
            space = area.spaces.active
            if phase == 0:
                assert bpy.data.filepath == ""
                for obj in scene.objects:
                    obj.hide_set(True)
                    obj.hide_render = True
                space.show_region_ui = True
                space.overlay.show_overlays = False
                settings.show_material = False
                settings.frame = True
                scene.render.resolution_x = 900
                scene.render.resolution_y = 780
                scene.render.resolution_percentage = 100
                scene.render.image_settings.file_format = "PNG"
                scene.render.film_transparent = False
                space.shading.type = "SOLID"
                space.shading.light = "STUDIO"
                space.shading.color_type = "TEXTURE"
                assert "FINISHED" in bpy.ops.forma.action(task="history")
                phase = 1
                return 0.75
            if phase == 1:
                if addon.runtime["job"]:
                    return 0.25
                try:
                    next(
                        r for r in area.regions if r.type == "UI"
                    ).active_panel_category = "Forma Agent"
                except Exception as err:
                    record(str(err))
                settings.history_id = uid
                assert settings.version == "live" and settings.history_id == uid
                assert "FINISHED" in bpy.ops.forma.action(task="resume")
                record("history OK")
                phase = 2
                return 0.1
            stages = addon.runtime["received"]
            if len(stages) > seen:
                item = stages[seen]
                assert not bpy.data.collections[item["collection"]].hide_viewport
                space.shading.color_type = "TEXTURE" if item["textures"] else "MATERIAL"
                scene.render.filepath = str(output / (item["stage"] + ".png"))
                space.region_3d.view_distance = 4.2
                assert "FINISHED" in bpy.ops.render.opengl(write_still=True, view_context=True)
                seen += 1
                record(json.dumps(item, ensure_ascii=False))
            if addon.runtime["job"]:
                return 0.08
            record(addon.runtime["message"])
            assert seen >= 3 and stages[2]["textures"] > 0
            settings.show_material = True
            record("VIEWPORT_OK")
            return None
    except Exception:
        record(traceback.format_exc())
        return None


bpy.app.timers.register(observe, first_interval=2.0)
