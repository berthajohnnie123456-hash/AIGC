# -*- coding: utf-8 -*-
"""
Blender 脚本：把导出的 GLB 导入为干净、可直接打开的 .blend。

用法（由 tools/build-blends.mjs 调用）：
  blender --background --factory-startup --python tools/import_glb_to_blend.py -- \
    --glb <file.glb> --blend <out.blend> --variant full|compact --report <report.json>

做的事：
  1. 清空 Blender 默认场景（默认立方体/灯/相机/材质都不保留）
  2. 用内置 glTF 2.0 导入器导入 GLB
  3. 按 建筑 / 庭院 重新整理 Collection（轻量版合并为一个 Collection），保留父级层级
  4. 设置米制单位、AgX 色彩管理、深蓝暮色世界背景
  5. 把 Layout 等 3D 视口设为「材质预览」并取景到 3/4 视角（仅为视口状态，不添加对象）
  6. 写入一个 README 文本数据块、场景自定义属性
  7. 压缩保存 .blend 并写出导入报告 JSON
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


GLB = os.path.abspath(arg("--glb"))
BLEND = os.path.abspath(arg("--blend"))
VARIANT = arg("--variant", "full")
REPORT = os.path.abspath(arg("--report")) if arg("--report") else None
if not GLB or not os.path.exists(GLB):
    raise SystemExit("GLB 文件不存在: %r" % (GLB,))

T0 = time.time()
report = {
    "ok": False,
    "variant": VARIANT,
    "glb": GLB,
    "blend": BLEND,
    "blenderVersion": bpy.app.version_string,
    "steps": [],
}


def step(msg):
    report["steps"].append(msg)
    print("[blend-import] " + msg)


def clear_file():
    # 从空工厂设置开始，确保没有任何默认物体、材质或集合
    bpy.ops.wm.read_factory_settings(use_empty=True)


def ensure_collections(scene, objects, compact):
    """把导入对象重新挂到干净 Collection，保留父子关系与变换。"""
    created = []
    if compact:
        master = bpy.data.collections.new("Maison Lumière · Lightweight")
        scene.collection.children.link(master)
        created.append(master)
        targets = {o.name: master for o in objects}
        counts = {"Maison Lumière · Lightweight": len(objects)}
    else:
        arch = bpy.data.collections.new("01 · 建筑 Architecture")
        garden = bpy.data.collections.new("02 · 庭院 Garden")
        scene.collection.children.link(arch)
        scene.collection.children.link(garden)
        created.extend([arch, garden])
        targets = {}
        counts = {arch.name: 0, garden.name: 0}
        for o in objects:
            root = o
            while root.parent is not None:
                root = root.parent
            # 顶层根节点决定归属：villa → 建筑；garden 及其余（庭院、远景、路灯等）→ 庭院
            target = arch if root.name.lower().startswith("villa") else garden
            targets[o.name] = target
            counts[target.name] += 1

    for o in objects:
        target = targets[o.name]
        for col in list(o.users_collection):
            try:
                col.objects.unlink(o)
            except Exception:
                pass
        target.objects.link(o)

    # 移除导入器留下的空集合（保留场景主集合与我们刚建的集合）
    for col in list(bpy.data.collections):
        if col in created:
            continue
        if len(col.objects) == 0 and len(col.children) == 0:
            try:
                bpy.data.collections.remove(col)
            except Exception:
                pass
    return created, counts


def setup_world(scene):
    world = bpy.data.worlds.new("Lumière · Dusk World")
    try:
        world.use_nodes = True
    except Exception:
        pass
    bg = None
    if world.node_tree is not None:
        for node in world.node_tree.nodes:
            if node.type == "BACKGROUND":
                bg = node
                break
    if bg is not None:
        # 深蓝暮色背景（线性 RGB）；灯光/相机不在文件内，渲染前请自行布光
        bg.inputs[0].default_value = (0.012, 0.021, 0.040, 1.0)
        bg.inputs[1].default_value = 0.55
    scene.world = world
    return world.name


def setup_scene(scene, variant):
    scene.name = "Maison Lumière · Full" if variant == "full" else "Maison Lumière · Lightweight"
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    try:
        scene.unit_settings.length_unit = "METERS"
    except Exception:
        pass
    scene.frame_start = 1
    scene.frame_end = 1
    scene.frame_current = 1
    try:
        scene.render.engine = "BLENDER_EEVEE"
    except Exception:
        pass
    scene.render.resolution_x = 1600
    scene.render.resolution_y = 1000
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    try:
        scene.render.film_transparent = False
    except Exception:
        pass
    try:
        scene.view_settings.view_transform = "AgX"
    except Exception:
        pass
    for look in ("AgX - Medium High Contrast", "AgX - Base Contrast", "None"):
        try:
            scene.view_settings.look = look
            break
        except Exception:
            continue
    try:
        scene.view_settings.exposure = 0.0
    except Exception:
        pass


# 3/4 构图目标点与相机位置（与网页版 VIEWS.threeQuarter 一致；glTF Y-up → Blender Z-up：x, -z, y）
VIEW_TARGET = Vector((0.6, -0.2, 7.3))
VIEW_CAMERA = Vector((22.0, -26.4, 5.9))
VIEW_DISTANCE = (VIEW_CAMERA - VIEW_TARGET).length


def setup_viewports():
    """把已保存工作区里的 3D 视口设为材质预览，并取景到建筑 3/4 视角。
    这只是编辑器视图状态，不会向场景添加相机或灯光对象。"""
    touched = []
    try:
        screens = list(bpy.data.screens)
    except Exception:
        screens = []
    for screen in screens:
        try:
            areas = list(screen.areas)
        except Exception:
            continue
        for area in areas:
            if area.type != "VIEW_3D":
                continue
            try:
                space = area.spaces.active
            except Exception:
                continue
            if space is None:
                continue
            try:
                space.shading.type = "MATERIAL"
                try:
                    space.shading.use_scene_world = False
                    space.shading.use_scene_lights = False
                except Exception:
                    pass
                space.clip_start = 0.1
                space.clip_end = 600.0
                ov = space.overlay
                ov.show_floor = False
                ov.show_axis_x = False
                ov.show_axis_y = False
                ov.show_cursor = False
                ov.show_outline_selected = True
            except Exception:
                pass
            try:
                r3d = space.region_3d
                if r3d is not None:
                    r3d.view_perspective = "PERSP"
                    r3d.view_location = VIEW_TARGET
                    r3d.view_distance = VIEW_DISTANCE + 2.0
                    r3d.view_rotation = (VIEW_CAMERA - VIEW_TARGET).to_track_quat("Z", "Y")
                    touched.append(screen.name + "/" + area.type)
            except Exception:
                pass
    return touched


README_TEXT = """Maison Lumière · 法式新古典宅邸 —— Blender 文件说明
================================================================

来源：Three.js 程序化场景 european-villa-threejs（经 GLB 2.0 导入）
Blender 版本：{version}
场景文件：{variant_cn}

【坐标与单位】
- 公制，1 单位 = 1 米。建筑宽约 21.6 m、进深约 12.8 m、总高约 15.3 m。
- Z 轴向上，地面在 Z = 0；建筑正面朝 -Y。按小键盘 1（正视图）即可看到正立面。
- Layout 工作区的 3D 视口已设置为「材质预览」并取景到 3/4 视角；可按小键盘 0 或鼠标中键自由环绕。

【文件里有什么】
- 完整的外观几何：建筑主体、孟莎屋顶与老虎窗、中央山花、弧形凸窗与铁艺阳台、
  右侧两层圆廊、前庭（铺地、台阶、花坛、修剪树、路灯、围栏与小门）、后花园、远景绿篱与树列。
- PBR 材质与 8 张内嵌贴图（石灰岩、蓝灰石板、铺地、覆土、草地、3 张暖光窗景）。
- 完整版保留 建筑 Architecture 与 庭院 Garden 两个集合及层级；轻量版把不透明构件按材质合并，
  放在一个集合中，适合快速查看和渲染。

【按确认范围不包含】
- 不含相机与灯光对象；渲染前请在 Blender 中自行添加相机、日光/面光与环境光。
- 不含喷泉水景：池水、水面、水柱、水线与水珠粒子均未导入，只保留石质喷泉基座与水盘（干池造型）。
- 不含动画、天空穹顶、泛光/后期与网页 UI。
- glTF 不支持 bumpMap，石材与铺地的凹凸贴图未导出；颜色贴图、粗糙度/金属度、透明与自发光保留。
- 花丛在导出时简化为低面数八面体；实例化齿饰/花丛已烘焙为普通网格。

【渲染提示】
- 材质为 Principled BSDF：窗灯、壁灯、灯泡、部分路灯灯罩带自发光（Emission）。
- 文件使用 AgX 色彩管理；建议先添加一盏暖色主光（来自正立面左前上方）、一盏冷色补光，
  再按预览图调整曝光。当前渲染引擎设为 EEVEE，可按需改用 Cycles。

重新生成：见 blender/README.md。
"""


def main():
    clear_file()
    step("清空默认场景（空工厂设置）")
    scene = bpy.context.scene
    setup_scene(scene, VARIANT)

    # 关闭保存版本备份，避免产生 .blend1
    try:
        bpy.context.preferences.filepaths.save_version = 0
    except Exception:
        pass

    step("导入 glTF 2.0: " + os.path.basename(GLB))
    t_import = time.time()
    try:
        result = bpy.ops.import_scene.gltf(
            filepath=GLB,
            import_pack_images=True,
            merge_vertices=False,
            import_scene_as_collection=False,
        )
    except TypeError:
        # 兼容极旧/极新的参数差异
        result = bpy.ops.import_scene.gltf(filepath=GLB)
    step("导入完成: %s（%.2f 秒）" % (result, time.time() - t_import))
    if "FINISHED" not in result:
        raise RuntimeError("glTF 导入未完成: %r" % (result,))

    objects = list(bpy.data.objects)
    meshes = [o for o in objects if o.type == "MESH"]
    empties = [o for o in objects if o.type == "EMPTY"]
    others = [o for o in objects if o.type not in ("MESH", "EMPTY")]
    if not meshes:
        raise RuntimeError("导入后没有任何网格对象")
    if others:
        report["unexpectedObjects"] = [(o.name, o.type) for o in others]

    # 确保所有对象都在当前视图中（导入器已经链接到场景/活动集合）
    view_layer = bpy.context.view_layer
    for o in objects:
        if o.name not in view_layer.objects:
            try:
                scene.collection.objects.link(o)
            except Exception:
                pass

    compact = VARIANT == "compact"
    created, col_counts = ensure_collections(scene, objects, compact)
    step("整理集合: %s" % json.dumps(col_counts, ensure_ascii=False))

    # 世界、色彩与视口
    world_name = setup_world(scene)
    touched_views = setup_viewports()
    step("设置 3D 视口: %d 处 → 材质预览 / 3/4 取景" % len(touched_views))

    # 清空选择，避免文件打开时带着导入时的高亮选择
    try:
        for o in bpy.context.selected_objects:
            o.select_set(False)
        view_layer.objects.active = None
    except Exception:
        pass

    # 清除无用数据（导入器/空场景可能残留的材质、图像等）
    try:
        bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    except Exception as e:
        step("orphans_purge 跳过: %s" % e)

    # 删除默认/未使用的集合（只保留自建集合与场景主集合）
    for col in list(bpy.data.collections):
        if col not in created and len(col.objects) == 0 and len(col.children) == 0:
            try:
                bpy.data.collections.remove(col)
            except Exception:
                pass

    # 说明文本数据块
    variant_cn = "轻量版（按材质合并）" if compact else "完整可编辑版"
    txt = bpy.data.texts.new("README · 使用说明")
    txt.write(README_TEXT.format(version=bpy.app.version_string, variant_cn=variant_cn))
    try:
        txt.use_fake_user = True
    except Exception:
        pass

    # 场景自定义属性
    scene["source_project"] = "european-villa-threejs"
    scene["source_glb"] = os.path.basename(GLB)
    scene["variant"] = variant_cn
    scene["scope_note"] = "Geometry + materials only; no camera, lights, animation or fountain water features."

    # 汇总统计
    bpy.context.view_layer.update()
    tri_total = 0
    for o in meshes:
        me = o.data
        try:
            me.calc_loop_triangles()
            tri_total += len(me.loop_triangles)
        except Exception:
            tri_total += sum(max(1, len(p.vertices) - 2) for p in me.polygons)
    used_mats = set()
    for o in meshes:
        for slot in getattr(o, "material_slots", []):
            if slot.material is not None:
                used_mats.add(slot.material.name)
    images = [im for im in bpy.data.images if im.type == "IMAGE" and im.name not in ("Render Result", "Viewer Node")]
    report.update({
        "importSeconds": round(time.time() - t_import, 2),
        "counts": {
            "objects": len(objects),
            "meshes": len(meshes),
            "empties": len(empties),
            "otherObjects": len(others),
            "triangles": int(tri_total),
            "materials": len(used_mats),
            "images": len(images),
            "collections": {c.name: len(c.objects) for c in created},
            "texts": len(bpy.data.texts),
            "cameras": sum(1 for o in objects if o.type == "CAMERA"),
            "lights": sum(1 for o in objects if o.type == "LIGHT"),
            "actions": len(bpy.data.actions),
            "libraries": len(bpy.data.libraries),
        },
        "materials": sorted(used_mats),
        "images": [{"name": im.name, "size": list(im.size), "packed": im.packed_file is not None, "filepath": im.filepath} for im in images],
        "world": world_name,
        "viewportsTouched": touched_views,
        "treeRoots": [(o.name, o.type) for o in objects if o.parent is None][:20],
    })
    step("统计: %d 对象（%d 网格 / %d 空物体），%d 三角形，%d 材质，%d 贴图" % (
        len(objects), len(meshes), len(empties), tri_total, len(used_mats), len(images)))
    if any(im.packed_file is None for im in images):
        raise RuntimeError("存在未打包的贴图: %s" % [im.name for im in images if im.packed_file is None])
    if len(images) != 8:
        raise RuntimeError("期望 8 张内嵌贴图，实际 %d" % len(images))
    if report["counts"]["cameras"] or report["counts"]["lights"] or report["counts"]["actions"]:
        raise RuntimeError("场景不应包含相机/灯光/动画对象")

    # 保存
    os.makedirs(os.path.dirname(BLEND), exist_ok=True)
    for suffix in ("", "1"):
        p = BLEND + suffix
        if os.path.exists(p):
            try:
                os.remove(p)
            except Exception:
                pass
    t_save = time.time()
    bpy.ops.wm.save_as_mainfile(filepath=BLEND, compress=True, relative_remap=False)
    step("已保存 %s（%.2f MB，保存 %.2f 秒）" % (os.path.basename(BLEND), os.path.getsize(BLEND) / 1024 / 1024, time.time() - t_save))

    report["blendBytes"] = os.path.getsize(BLEND)
    report["totalSeconds"] = round(time.time() - T0, 2)
    report["ok"] = True


try:
    main()
except Exception as e:
    import traceback
    traceback.print_exc()
    report["ok"] = False
    report["error"] = "%s: %s" % (type(e).__name__, e)
finally:
    if REPORT:
        os.makedirs(os.path.dirname(REPORT), exist_ok=True)
        with open(REPORT, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print("[blend-import] 报告: " + REPORT)

if not report.get("ok"):
    raise SystemExit(1)
