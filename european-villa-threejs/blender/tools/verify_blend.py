# -*- coding: utf-8 -*-
"""
Blender 脚本：重新打开已保存的 .blend，检查内容并用 EEVEE 实际渲染一张预览。
由 tools/build-blends.mjs 以如下方式调用：
  blender --background <file.blend> --python tools/verify_blend.py -- \
    --report <report.json> --render <preview.png> --expect-meshes 2265 --expect-materials 38 --expect-images 8 [--no-render]

注意：预览相机、灯光只存在于本脚本的内存中，用于证明该 .blend 可以实际打开并渲染；
本脚本不会再次保存 .blend，因此这些临时对象不会写回文件。
"""

import bpy
import sys
import os
import json
import time
from mathutils import Vector

argv = sys.argv
args = argv[argv.index("--") + 1:] if "--" in argv else []


def arg(name, default=None):
    if name in args:
        i = args.index(name)
        if i + 1 < len(args):
            return args[i + 1]
    return default


REPORT = os.path.abspath(arg("--report")) if arg("--report") else None
RENDER = os.path.abspath(arg("--render")) if arg("--render") else None
NO_RENDER = "--no-render" in args
EXPECT_MESHES = int(arg("--expect-meshes", "0"))
EXPECT_MATERIALS = int(arg("--expect-materials", "0"))
EXPECT_IMAGES = int(arg("--expect-images", "0"))
EXPECT_LIGHTS = int(arg("--expect-lights", "0"))
EXPECT_CAMERAS = int(arg("--expect-cameras", "0"))

report = {
    "ok": False,
    "checks": {},
    "errors": [],
    "blenderVersion": bpy.app.version_string,
    "filepath": bpy.data.filepath,
    "fileLoaded": bool(bpy.data.filepath),
}
T0 = time.time()


def fail(msg):
    report["errors"].append(msg)
    print("[blend-verify] FAIL: " + msg)


def check(name, cond, detail=""):
    report["checks"][name] = bool(cond)
    print("[blend-verify] %s: %s%s" % ("PASS" if cond else "FAIL", name, (" — " + str(detail)) if detail else ""))
    if not cond:
        fail("%s%s" % (name, (" — " + str(detail)) if detail else ""))
    return bool(cond)


def inspect():
    scene = bpy.context.scene
    data_objects = list(bpy.data.objects)
    scene_objects = list(scene.objects)
    meshes = [o for o in scene_objects if o.type == "MESH"]
    cameras = [o for o in scene_objects if o.type == "CAMERA"]
    lights = [o for o in scene_objects if o.type == "LIGHT"]

    # 仅统计场景里的网格
    triangles = 0
    empty_meshes = []
    for o in meshes:
        me = o.data
        if me is None or len(me.polygons) == 0:
            empty_meshes.append(o.name)
            continue
        try:
            me.calc_loop_triangles()
            triangles += len(me.loop_triangles)
        except Exception:
            triangles += sum(max(1, len(p.vertices) - 2) for p in me.polygons)

    used_mats = set()
    for o in meshes:
        for slot in getattr(o, "material_slots", []):
            if slot.material is not None:
                used_mats.add(slot.material.name)
    images = [im for im in bpy.data.images if im.type == "IMAGE" and im.name not in ("Render Result", "Viewer Node")]
    unpacked = [im.name for im in images if im.packed_file is None]

    # 视口状态
    vp = {}
    try:
        scr = bpy.data.screens.get("Layout") or (bpy.data.screens[0] if len(bpy.data.screens) else None)
        if scr is not None:
            for area in scr.areas:
                if area.type == "VIEW_3D" and area.spaces.active is not None:
                    sp = area.spaces.active
                    r3d = sp.region_3d
                    vp = {
                        "screen": scr.name,
                        "shading": sp.shading.type,
                        "clipEnd": sp.clip_end,
                        "perspective": r3d.view_perspective if r3d else None,
                        "viewDistance": round(r3d.view_distance, 3) if r3d else None,
                        "viewLocation": [round(v, 3) for v in r3d.view_location] if r3d else None,
                        "viewRotation": [round(v, 4) for v in r3d.view_rotation] if r3d else None,
                    }
                    break
    except Exception as e:
        vp = {"error": str(e)}

    materials = []
    for m in bpy.data.materials:
        if m.name in used_mats:
            info = {"name": m.name, "useNodes": bool(m.use_nodes)}
            try:
                nodes = m.node_tree.nodes if m.node_tree else []
                info["nodeTypes"] = sorted(set(n.type for n in nodes))
                info["hasEmission"] = any(n.type == "BSDF_PRINCIPLED" for n in nodes)
            except Exception:
                pass
            materials.append(info)

    report.update({
        "sceneName": scene.name,
        "objects": len(scene_objects),
        "dataObjects": len(data_objects),
        "meshes": len(meshes),
        "empties": sum(1 for o in scene_objects if o.type == "EMPTY"),
        "triangles": int(triangles),
        "emptyMeshes": empty_meshes[:10],
        "numEmptyMeshes": len(empty_meshes),
        "materialsUsed": len(used_mats),
        "materialNames": sorted(used_mats),
        "materialNodeSummary": materials,
        "images": len(images),
        "imagesInfo": [{"name": im.name, "size": list(im.size), "packed": im.packed_file is not None} for im in images],
        "unpackedImages": unpacked,
        "cameras": len(cameras),
        "lights": len(lights),
        "actions": len(bpy.data.actions),
        "libraries": len(bpy.data.libraries),
        "texts": [t.name for t in bpy.data.texts],
        "collections": [(c.name, len(c.all_objects)) for c in bpy.data.collections],
        "unitSystem": scene.unit_settings.system,
        "scaleLength": scene.unit_settings.scale_length,
        "engine": scene.render.engine,
        "resolution": [scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage],
        "viewTransform": scene.view_settings.view_transform,
        "world": scene.world.name if scene.world else None,
        "viewport": vp,
        "fileBytes": os.path.getsize(bpy.data.filepath) if bpy.data.filepath and os.path.exists(bpy.data.filepath) else 0,
    })

    check("文件已实际加载", report["fileLoaded"], bpy.data.filepath)
    if EXPECT_MESHES:
        check("网格对象数量", len(meshes) == EXPECT_MESHES, "%d / 期望 %d" % (len(meshes), EXPECT_MESHES))
    if EXPECT_MATERIALS:
        check("材质数量", len(used_mats) == EXPECT_MATERIALS, "%d / 期望 %d" % (len(used_mats), EXPECT_MATERIALS))
    if EXPECT_IMAGES:
        check("内嵌贴图数量", len(images) == EXPECT_IMAGES, "%d / 期望 %d" % (len(images), EXPECT_IMAGES))
    check("贴图全部打包", len(unpacked) == 0, "未打包: %s" % unpacked if unpacked else "8 张均 packed")
    check("无空网格", len(empty_meshes) == 0, "空网格: %s" % empty_meshes[:5] if empty_meshes else "")
    check("无相机对象", len(cameras) == EXPECT_CAMERAS, len(cameras))
    check("无灯光对象", len(lights) == EXPECT_LIGHTS, len(lights))
    check("无动画动作", len(bpy.data.actions) == 0, len(bpy.data.actions))
    check("无外部链接库", len(bpy.data.libraries) == 0, len(bpy.data.libraries))
    check("包含 README 文本说明", any("README" in t.name for t in bpy.data.texts), [t.name for t in bpy.data.texts])
    check("米制单位", scene.unit_settings.system == "METRIC" and abs(scene.unit_settings.scale_length - 1.0) < 1e-6, "%s / %s" % (scene.unit_settings.system, scene.unit_settings.scale_length))
    check("Layout 视口为材质预览且已取景", vp.get("shading") == "MATERIAL" and vp.get("perspective") == "PERSP" and vp.get("viewDistance") is not None and abs(vp.get("viewDistance", 0) - 36.0) < 1.5, json.dumps(vp, ensure_ascii=False))
    check("三角形数量正常", triangles > 300000, triangles)


def render_preview():
    scene = bpy.context.scene
    # 临时预览相机（不保存）
    cam_data = bpy.data.cameras.new("PreviewRig_Camera")
    cam = bpy.data.objects.new("PreviewRig_Camera", cam_data)
    scene.collection.objects.link(cam)
    cam.location = (22.0, -26.4, 5.9)
    target = Vector((0.6, -0.2, 7.3))
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam_data.sensor_fit = "HORIZONTAL"
    cam_data.sensor_width = 36.0
    cam_data.lens = 30.9  # 垂直视场约 40°
    cam_data.clip_start = 0.1
    cam_data.clip_end = 1000.0
    scene.camera = cam

    # 临时灯光（不保存）：暖色主光 + 冷色补光
    def add_sun(name, pos, energy, color):
        direction = (Vector((0.0, 0.0, 5.5)) - Vector(pos)).normalized()
        ld = bpy.data.lights.new(name, "SUN")
        ld.energy = energy
        ld.color = color
        ld.angle = 0.04  # 较硬的半影，减少 EEVEE 软阴影采样噪点
        ob = bpy.data.objects.new(name, ld)
        scene.collection.objects.link(ob)
        ob.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        return ob

    add_sun("PreviewRig_Key", (-27.0, -30.0, 17.0), 3.6, (1.0, 0.79, 0.62))
    add_sun("PreviewRig_Fill", (24.0, 22.0, 16.0), 0.9, (0.58, 0.70, 1.0))

    # 预览背景（同样是临时修改 World 节点值，不保存）
    world = scene.world
    if world is not None and world.node_tree is not None:
        for node in world.node_tree.nodes:
            if node.type == "BACKGROUND":
                node.inputs[0].default_value = (0.012, 0.021, 0.040, 1.0)
                node.inputs[1].default_value = 0.55
                break

    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1600
    scene.render.resolution_y = 1000
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.filepath = RENDER
    try:
        scene.eevee.taa_render_samples = 128
    except Exception:
        pass
    try:
        scene.view_settings.view_transform = "AgX"
    except Exception:
        pass
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass

    os.makedirs(os.path.dirname(RENDER), exist_ok=True)
    t0 = time.time()
    result = bpy.ops.render.render(write_still=True)
    secs = round(time.time() - t0, 2)
    ok = ("FINISHED" in result) and os.path.exists(RENDER) and os.path.getsize(RENDER) > 10000
    report["render"] = {
        "ok": bool(ok),
        "seconds": secs,
        "path": RENDER,
        "bytes": os.path.getsize(RENDER) if os.path.exists(RENDER) else 0,
        "resolution": [scene.render.resolution_x, scene.render.resolution_y],
        "engine": scene.render.engine,
        "note": "临时预览相机/灯光只存在于本脚本内存，不写回 .blend",
    }
    check("EEVEE 实际渲染预览（从已打开的 .blend）", ok, "%s，%.2f 秒，%d 字节" % (os.path.basename(RENDER), secs, report["render"]["bytes"]))


try:
    inspect()
    if RENDER and not NO_RENDER:
        render_preview()
    report["seconds"] = round(time.time() - T0, 2)
    report["ok"] = len(report["errors"]) == 0
except Exception as e:
    import traceback
    traceback.print_exc()
    report["errors"].append("%s: %s" % (type(e).__name__, e))
    report["ok"] = False
finally:
    if REPORT:
        os.makedirs(os.path.dirname(REPORT), exist_ok=True)
        with open(REPORT, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print("[blend-verify] 报告: " + REPORT)

print("[blend-verify] RESULT: " + ("PASS" if report.get("ok") else "FAIL"))
if not report.get("ok"):
    raise SystemExit(1)
