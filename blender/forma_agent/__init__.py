# Blender scans bl_info before importing the add-on.
# ruff: noqa: E402
bl_info = {
    "name": "Forma Agent",
    "author": "Forma",
    "version": (1, 4, 0),
    "blender": (5, 3, 0),
    "location": "3D View > Sidebar > Forma Agent",
    "description": "Local TRELLIS stages, scene tools and reversible mesh repair",
    "category": "3D View",
}

import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

import bpy
import bpy.utils.previews
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, EnumProperty, IntProperty, PointerProperty, StringProperty
from bpy_extras.io_utils import ExportHelper

from .intent import resolve
from .transport import PREVIEWS

LABELS = {"structure": "空间粗模", "mesh": "精细网格", "v1": "原版", "v2": "修复版"}
history_choices = [("none", "请刷新历史记录", "")]
versions = [("live", "跟踪全部阶段", "")]
runtime = dict(
    views=None,
    icons=None,
    cache=None,
    job=None,
    message="启动工作台后点击连接",
    report={},
    received=[],
    history=[],
    connection="未连接",
)


def stages(stage):
    return LABELS.get(stage, stage.upper())


def redraw():
    wm = bpy.context.window_manager
    if wm:
        for w in wm.windows:
            for area in w.screen.areas:
                if area.type == "VIEW_3D":
                    area.tag_redraw()


def message(text):
    runtime["message"] = text
    redraw()


def history_items(self, context):
    return history_choices


def version_items(self, context):
    return versions


def update_versions(self, context):
    versions[:] = [("live", "跟踪全部阶段", "")]
    row = next((r for r in runtime["history"] if r["id"] == self.history_id), None)
    if row:
        versions.extend((k, stages(k), "") for k in row["previews"])
        versions.extend((f"v{i}", f"V{i}", "") for i in row["versions"])
    self.version = "live"


class FORMA_Settings(bpy.types.PropertyGroup):
    view_info: BoolProperty(name="主体结构、材质与推断范围", default=False)
    saved_group: StringProperty()
    pictures: StringProperty(options={"SKIP_SAVE"})
    view_id: StringProperty(name="视图编号")
    include: bpy.props.BoolVectorProperty(size=6, default=(True,) * 6)
    image: StringProperty(name="正面", subtype="FILE_PATH")
    side: StringProperty(name="右前方（可选）", subtype="FILE_PATH")
    model: StringProperty(name="外部 GLB", subtype="FILE_PATH")
    category: EnumProperty(
        name="类型",
        items=[
            ("auto", "自动识别", ""),
            ("sculpture", "雕塑", ""),
            ("building", "建筑", ""),
            ("general", "通用", ""),
        ],
    )
    profile: EnumProperty(
        name="质量",
        items=[
            ("fast", "快速 · 12/12", ""),
            ("quality", "精细 · 25/25", ""),
            ("ultra", "高精 · 30/32", ""),
            ("extreme", "极致质量 · 多候选择优", "本地比较三组结构、最多两组精细模型，耗时较长"),
        ],
        default="quality",
    )
    seed: IntProperty(name="种子", default=42, min=0, max=2147483647)
    live: BoolProperty(name="分阶段预览", default=True)
    auto_repair: BoolProperty(name="生成后自动检测修复", default=True)
    frame: BoolProperty(name="自动聚焦", default=True)
    show_material: BoolProperty(name="完成时切换材质预览", default=True)
    command: StringProperty(name="指令", default="分析当前场景")
    planner: EnumProperty(
        name="解析",
        items=[
            ("RULES", "本地指令", ""),
            ("LOCAL", "本地模型接口（预留）", ""),
            ("CLOUD", "云端模型接口（预留）", ""),
        ],
    )
    history_id: EnumProperty(items=history_items, name="记录", update=update_versions)
    version: EnumProperty(items=version_items, name="版本")


def selected(context):
    return [o for o in context.selected_objects if o.type == "MESH"]


def view(context, focus=True, material=False):
    for window in context.window_manager.windows:
        if window.scene != context.scene:
            continue
        for area in window.screen.areas:
            if area.type != "VIEW_3D":
                continue
            region = next((r for r in area.regions if r.type == "WINDOW"), None)
            if not region:
                continue
            with context.temp_override(window=window, area=area, region=region):
                if focus and bpy.ops.view3d.view_selected.poll():
                    bpy.ops.view3d.view_selected(use_all_regions=False)
                if material:
                    area.spaces.active.shading.type = "MATERIAL"
                area.tag_redraw()
            return


def export_selection(context, path):
    if context.mode != "OBJECT" or not selected(context):
        raise ValueError("请在物体模式选择网格")
    if any(o.type != "MESH" for o in context.selected_objects):
        raise ValueError("请仅选择网格对象")
    if path.exists():
        raise ValueError("目标已存在，请选择新文件名")
    if "FINISHED" not in bpy.ops.export_scene.gltf(
        filepath=str(path),
        export_format="GLB",
        use_selection=True,
        export_animations=False,
        export_skins=False,
        export_morph=False,
        export_cameras=False,
        export_lights=False,
        export_apply=True,
        check_existing=False,
    ):
        raise ValueError("选中模型导出失败")


def local_copy(context, task):
    objects = selected(context)
    if not objects or context.mode != "OBJECT":
        raise ValueError("请在物体模式选择网格")
    copies = []
    for obj in objects:
        new = obj.copy()
        new.data = obj.data.copy()
        new.name = "Forma · " + obj.name
        context.collection.objects.link(new)
        if task == "smooth":
            for poly in new.data.polygons:
                poly.use_smooth = True
        else:
            mat = bpy.data.materials.new("Forma · " + ("青铜" if task == "bronze" else "石材"))
            mat.use_nodes = True
            node = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
            color, metal, rough = (
                ((0.36, 0.16, 0.053, 1), 0.82, 0.34)
                if task == "bronze"
                else ((0.64, 0.55, 0.42, 1), 0.0, 0.76)
            )
            node.inputs["Base Color"].default_value = color
            node.inputs["Metallic"].default_value = metal
            node.inputs["Roughness"].default_value = rough
            mat.diffuse_color = color
            new.data.materials.clear()
            new.data.materials.append(mat)
            for poly in new.data.polygons:
                poly.material_index = 0
        copies.append(new)
    for obj in objects:
        obj.select_set(False)
        obj.hide_set(True)
        obj.hide_render = True
    for new in copies:
        new.select_set(True)
    context.view_layer.objects.active = copies[0]
    if task != "smooth":
        view(context, False, True)
    message("已建立独立副本，原件在大纲视图中保留")


def stage_label(job, stage):
    if job["task"] == "retopo":
        return "局部重拓扑 · R" + stage[1:]
    if job["task"] in ("generate", "build") and stage == "v1":
        return "2K 纹理"
    if job["task"] == "resume" and stage.startswith("v"):
        return stage.upper()
    return stages(stage)


class FORMA_OT_stage(bpy.types.Operator):
    bl_idname = "forma.commit_stage"
    bl_label = "接收 Forma 阶段"
    bl_options = {"INTERNAL", "UNDO"}

    def execute(self, context):
        job = runtime["job"]
        if not job or not job.get("next"):
            return {"CANCELLED"}
        event = job["next"]
        stage = event["stage"]
        if stage not in PREVIEWS and not (stage.startswith("v") and stage[1:].isdigit()):
            return {"CANCELLED"}
        path = job["dir"] / (stage + ".glb")
        previous = {o.as_pointer() for o in bpy.data.objects}
        props = context.scene.forma
        native = event.get("native", False)
        if native:
            with bpy.data.libraries.load(str(path.with_suffix(".blend")), link=False) as (src, dst):
                if "Forma · Codex" not in src.collections:
                    raise ValueError("未找到通过检查的模型集合")
                dst.collections = ["Forma · Codex"]
            group = dst.collections[0]
            result = {"FINISHED"}
        else:
            result = bpy.ops.import_scene.gltf(
                filepath=str(path),
                import_pack_images=True,
                import_select_created_objects=True,
                import_scene_extras=False,
                import_scene_as_collection=False,
            )
        created = [o for o in bpy.data.objects if o.as_pointer() not in previous]
        meshes = [o for o in created if o.type == "MESH"]
        if "FINISHED" not in result or not meshes:
            raise ValueError("阶段模型未能导入")
        label = "Codex 原生工程" if native else stage_label(job, stage)
        if not native:
            group = bpy.data.collections.new("Forma")
        group.name = "Forma · " + event["id"][:8] + " · " + label
        context.scene.collection.children.link(group)
        for o in created:
            if not native:
                group.objects.link(o)
            for old in list(o.users_collection):
                if old != group:
                    old.objects.unlink(o)
            o["forma_run"] = event["id"]
            o["forma_stage"] = stage
            if job["task"] == "retopo":
                o["forma_iteration"] = job["iteration"]
                o["forma_patch"] = stage[1:]
            if not o.parent and job["task"] in ("generate", "build", "cloud", "code"):
                o.location += job["offset"]
        if job.get("previous"):
            last = bpy.data.collections.get(job["previous"])
            if last and last.get("forma_ticket") == job["ticket"]:
                last.hide_viewport = True
                last.hide_render = True
        if job["task"] == "retopo":
            source = context.scene.objects.get(job["original"])
            if (
                source
                and source.session_uid == job["original_uid"]
                and source.get("forma_run") == event["id"]
            ):
                for obj in meshes:
                    obj.matrix_world = source.matrix_world.copy()
                source.hide_set(True)
                source.hide_render = True
        if job["task"] == "repair":
            for o in list(context.scene.objects):
                if o.session_uid in job["source_ids"] and o.name in context.view_layer.objects:
                    o.hide_set(True)
                    o.hide_render = True
        group["forma_ticket"] = job["ticket"]
        job["previous"] = group.name
        context.view_layer.update()
        bpy.ops.object.select_all(action="DESELECT")
        for o in meshes:
            o.select_set(True)
        context.view_layer.objects.active = meshes[0]
        view(context, props.frame, props.show_material and stage.startswith("v"))
        runtime["received"].append(
            dict(
                stage=stage,
                native=native,
                id=event["id"],
                collection=group.name,
                faces=sum(len(o.data.polygons) for o in meshes),
                materials=sum(len(o.data.materials) for o in meshes),
                textures=sum(
                    n.type == "TEX_IMAGE" and n.image is not None
                    for o in meshes
                    for mat in o.data.materials
                    if mat and mat.node_tree
                    for n in mat.node_tree.nodes
                ),
                at=time.time(),
            )
        )
        message("已显示 " + label + " · " + event["id"][:8])
        return {"FINISHED"}


def clear_views():
    if runtime["icons"] is not None:
        bpy.utils.previews.remove(runtime["icons"])
    if runtime["cache"]:
        for path in runtime["cache"]:
            path.unlink(missing_ok=True)
    runtime.update(icons=None, views=None, cache=None)


def stop():
    job = runtime["job"]
    runtime["job"] = None
    if job and job["proc"].poll() is None:
        job["proc"].terminate()
    if job:
        # The per-session directory contains only transport files created here.
        directory = job["dir"]
        if (
            directory.parent == job["base"]
            and directory.name == "forma-" + job["ticket"]
            and not directory.is_symlink()
        ):
            shutil.rmtree(directory, ignore_errors=True)


def apply_event(event, job):
    typ = event["type"]
    if typ == "ticket":
        bpy.context.scene.forma.view_id = event["id"]
        if job["task"] in ("regen", "replace"):
            job["prior"] = runtime["views"]["id"]
    elif typ == "views":
        p = bpy.context.scene.forma
        data = event["data"]
        old = runtime["views"]
        restore = p.saved_group == data["id"]
        keep = (
            list(p.include) if restore or (old and old["id"] == data.get("parent")) else [True] * 6
        )
        clear_views()
        runtime["icons"] = bpy.utils.previews.new()
        runtime["cache"] = []
        for i, row in enumerate(data["views"]):
            path = job["base"] / ("forma-preview-" + job["ticket"] + f"-{i}.png")
            (job["dir"] / f"{i}.png").replace(path)
            runtime["cache"].append(path)
            runtime["icons"].load(str(i), str(path), "IMAGE")
            if not restore and row["warnings"] and row["origin"] == "generated":
                keep[i] = False
        runtime["views"] = data
        p.view_id = data["id"]
        p.saved_group = data["id"]
        p.include = keep
        runtime["connection"] = "工作台已连接"
        p.category = data["category"]
        message("请复核并勾选参与建模的视图")
        stop()
    elif typ == "stage":
        if bpy.context.mode != "OBJECT":
            message("请返回物体模式以继续导入")
            return False
        job["next"] = event
        if "FINISHED" not in bpy.ops.forma.commit_stage():
            raise ValueError("阶段导入失败")
        job["next"] = None
    elif typ == "history":
        runtime["history"] = event["rows"]
        history_choices[:] = [
            (r["id"], r["name"][:35] + " · " + r["id"][:6], r["status"]) for r in event["rows"]
        ] or [("none", "暂无记录", "")]
        props = bpy.context.scene.forma
        props.history_id = history_choices[0][0]
        message(f"已同步 {len(event['rows'])} 条本机记录")
        stop()
    elif typ == "health":
        runtime["connection"] = "工作台已连接" if event["qa"] else "缺少精修环境"
        message("GPU 服务已就绪" if event["gpu"] else "请启动 start-trellis.cmd")
        stop()
    elif typ == "status":
        runtime["report"] = event
        message(event["reason"])
    elif typ in ("result", "error"):
        if typ == "error" and job.get("prior"):
            bpy.context.scene.forma.view_id = job["prior"]
        if typ == "result":
            runtime["report"] = event
        elif job["task"] == "health":
            runtime["connection"] = "未连接"
        message(event["reason"])
        stop()
    return True


def tick():
    job = runtime["job"]
    if not job:
        return None
    try:
        if bpy.context.scene.session_uid != job["scene"]:
            raise ValueError("场景已切换，停止跟踪。可从历史恢复")
        events = job["dir"] / "events.jsonl"
        if events.is_file():
            with events.open("rb") as f:
                f.seek(job["pos"])
                line = f.readline()
            if line.endswith(b"\n"):
                if apply_event(json.loads(line), job):
                    job["pos"] += len(line)
                return 0.35 if runtime["job"] else None
        if job["proc"].poll() is not None:
            if events.is_file() and events.stat().st_size > job["pos"]:
                return 0.2
            raise ValueError("本地通信进程结束，请检查服务或从历史恢复")
    except Exception as exc:
        message(str(exc)[:160])
        stop()
        return None
    return 0.25


def patch_target(context):
    obj = context.active_object
    if obj is None or obj.type != "MESH":
        return None
    uid = obj.get("forma_run", "")
    stage = str(obj.get("forma_stage", ""))
    iteration = obj.get("forma_iteration") or (
        int(stage[1:]) if re.fullmatch(r"v[12]", stage) else 0
    )
    if isinstance(uid, str) and re.fullmatch("[0-9a-f]{32}", uid) and iteration in (1, 2):
        return uid, int(iteration)
    return None


def begin(context, task, cloud=None, *, index=0, replacement="", approved=False):
    if runtime["job"]:
        raise ValueError("已有任务正在跟踪")
    props = context.scene.forma
    cfg = dict(
        task=task,
        category=props.category,
        profile=props.profile,
        seed=props.seed,
        auto_repair=props.auto_repair,
        live=props.live,
    )
    if task in ("codex", "board", "restore", "replace", "regen", "build"):
        cfg.update(index=index, approved=approved, viewset=props.view_id.strip())
        if task in ("codex", "board"):
            files = (
                json.loads(props.pictures)
                if props.pictures
                else [x for x in (props.image, props.side) if x]
            )
            if not 1 <= len(files) <= 6:
                raise ValueError("请选择 1 至 6 张图片")
            cfg["pictures"] = [bpy.path.abspath(x) for x in files]
        elif task in ("regen", "replace", "build"):
            if not runtime["views"] or cfg["viewset"] != runtime["views"]["id"]:
                raise ValueError("请先载入对应的六视图")
            if task == "replace":
                cfg["pictures"] = [bpy.path.abspath(replacement)]
            elif task == "build":
                cfg["include"] = "".join(str(i) for i, v in enumerate(props.include) if v)
                if not cfg["include"]:
                    raise ValueError("请至少选中一张")
    if task == "retopo":
        target = patch_target(context)
        if not target:
            raise ValueError("请选择工作台生成的 TRELLIS 成品")
        cfg.update(id=target[0], iteration=target[1])
    if task == "resume":
        if props.history_id in {"none", ""}:
            raise ValueError("请先刷新历史记录")
        cfg.update(id=props.history_id, version=props.version)
    if task in ("generate", "import", "cloud", "code"):
        file = props.model if task == "import" else props.image
        if not file or not Path(bpy.path.abspath(file)).is_file():
            raise ValueError("请先选择文件")
        cfg["file"] = bpy.path.abspath(file)
        if task == "code":
            if not approved:
                raise ValueError("请先确认图片与账户额度")
            cfg["approved"] = True
        if task == "cloud":
            if cloud not in ("tripo", "gateway"):
                raise ValueError("未确认云端渠道")
            cfg.update(provider=cloud, confirmed=True)
        if task == "generate" and props.side:
            cfg["side"] = bpy.path.abspath(props.side)
            if not Path(cfg["side"]).is_file():
                raise ValueError("右前方图片不存在")
    ticket = uuid4().hex
    base = Path(bpy.app.tempdir).resolve()
    directory = base / ("forma-" + ticket)
    directory.mkdir()
    if task in ("repair", "check"):
        path = directory / "selection.glb"
        export_selection(context, path)
        cfg["file"] = str(path)
    (directory / "job.json").write_text(json.dumps(cfg), encoding="utf8")
    python = Path(sys.prefix) / "bin" / "python.exe"
    proc = subprocess.Popen(
        [str(python), "-I", "-B", str(Path(__file__).with_name("transport.py")), str(directory)],
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    runtime["job"] = dict(
        task=task,
        proc=proc,
        dir=directory,
        base=base,
        ticket=ticket,
        pos=0,
        scene=context.scene.session_uid,
        source_ids={o.session_uid for o in selected(context)},
        offset=context.scene.cursor.location.copy(),
    )
    if task == "retopo":
        runtime["job"].update(
            original=context.active_object.name,
            original_uid=context.active_object.session_uid,
            iteration=cfg["iteration"],
        )
    if task not in ("health", "history"):
        runtime["report"] = {}
        runtime["received"] = []
    message("正在连接本机工作台…")
    if not bpy.app.timers.is_registered(tick):
        bpy.app.timers.register(tick, first_interval=0.15)


class FORMA_OT_action(bpy.types.Operator):
    bl_idname = "forma.action"
    bl_label = "Forma Agent"
    bl_options = {"UNDO"}
    task: StringProperty()

    def execute(self, context):
        props = context.scene.forma
        task = self.task
        try:
            if task == "command":
                task = resolve(props.command, props.planner)
            if task == "stop":
                stop()
                message("已停止跟踪，后端任务仍可从历史恢复")
            elif runtime["job"]:
                raise ValueError("已在跟踪任务")
            elif task == "scene":
                meshes = [o for o in context.scene.objects if o.type == "MESH"]
                message(
                    f"场景网格 {len(meshes)} · 选中 {len(selected(context))} · 共 {sum(len(o.data.polygons) for o in meshes):,} 面"
                )
            elif task in ("focus", "material"):
                view(context, task == "focus", task == "material")
            elif task in ("bronze", "stone", "smooth"):
                local_copy(context, task)
            elif task in (
                "generate",
                "health",
                "import",
                "repair",
                "check",
                "history",
                "resume",
                "retopo",
            ):
                begin(context, task)
            else:
                raise ValueError("不支持的动作")
            return {"FINISHED"}
        except Exception as exc:
            message(str(exc)[:160])
            self.report({"WARNING"}, str(exc)[:160])
            return {"CANCELLED"}


class FORMA_OT_files(bpy.types.Operator):
    bl_idname = "forma.files"
    bl_label = "选择参考图"
    files: bpy.props.CollectionProperty(
        type=bpy.types.OperatorFileListElement, options={"SKIP_SAVE"}
    )
    directory: StringProperty(subtype="DIR_PATH", options={"SKIP_SAVE"})
    filter_glob: StringProperty(default="*.png;*.jpg;*.jpeg", options={"HIDDEN"})
    index: IntProperty(default=-1, options={"SKIP_SAVE"})

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        try:
            files = sorted(str(Path(self.directory) / f.name) for f in self.files)
            if self.index >= 0:
                if len(files) != 1:
                    raise ValueError("替换时仅选择一张")
                begin(context, "replace", index=self.index, replacement=files[0])
            else:
                if not 1 <= len(files) <= 6:
                    raise ValueError("请选择 1 至 6 张")
                context.scene.forma.pictures = json.dumps(files)
            return {"FINISHED"}
        except Exception as exc:
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}


class FORMA_OT_views(bpy.types.Operator):
    bl_idname = "forma.views"
    bl_label = "六视图"
    task: StringProperty()
    index: IntProperty(default=0)
    approved: BoolProperty(name="同意发送所列参考图给 Codex 并使用账户额度", options={"SKIP_SAVE"})

    def invoke(self, context, event):
        self.approved = False
        if self.task in ("codex", "regen", "build"):
            return context.window_manager.invoke_props_dialog(self, width=490)
        return self.execute(context)

    def draw(self, context):
        p = context.scene.forma
        if self.task == "build":
            self.layout.label(text=f"确认用勾选的 {sum(p.include)} 张图进行本地 TRELLIS 重建？")
            return
        if self.task == "codex":
            for f in json.loads(p.pictures) if p.pictures else [p.image, p.side]:
                if f:
                    self.layout.label(text=Path(f).name)
        elif runtime["views"]:
            rows = runtime["views"]["views"]
            refs = [r["label"] for r in rows if r["origin"] != "generated"] or [
                r["label"] for i, r in enumerate(rows) if i != self.index
            ]
            self.layout.label(
                text="重生成 " + rows[self.index]["label"] + "，参考 " + "、".join(refs)
            )
        self.layout.prop(self, "approved")

    def execute(self, context):
        try:
            if self.task == "previous":
                context.scene.forma.view_id = runtime["views"]["parent"]
                begin(context, "restore")
            elif self.task == "clear":
                context.scene.forma.pictures = ""
            else:
                if self.task in ("codex", "regen") and not self.approved:
                    raise ValueError("尚未授权 Codex")
                begin(context, self.task, index=self.index, approved=self.approved)
            return {"FINISHED"}
        except Exception as exc:
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}


def draw_views(body, p):
    box = body.box()
    box.label(text="Codex · 六视图", icon="IMAGE_DATA")
    data = runtime["views"]
    if data and data["id"] == p.view_id:
        review_views(box, p, data)
    row = box.row(align=True)
    row.operator("forma.files", text="多选图片 / 拼图").index = -1
    if p.pictures:
        row.operator("forma.views", text="清除").task = "clear"
        for path in json.loads(p.pictures):
            box.label(text=Path(path).name)
    else:
        box.label(text="未多选时沿用正面和右前方")
    box.operator("forma.views", text="识别、拆分并补全 · Codex").task = "codex"
    box.operator("forma.views", text="本地回填 · 3×2 拼图或六张").task = "board"
    row = box.row(align=True)
    row.prop(p, "view_id", text="")
    row.operator("forma.views", text="载入").task = "restore"
    if not data:
        return
    if data["id"] != p.view_id:
        box.label(text="上组编号 " + data["id"][:8] + "，请重新载入")


def review_views(box, p, data):
    if data.get("parent"):
        box.operator("forma.views", text="载入上一组").task = "previous"
    box.prop(p, "view_info", icon="TRIA_DOWN" if p.view_info else "TRIA_RIGHT", emboss=False)
    if p.view_info:
        lines(box, data["identity"])
        lines(box, data["uncertain"])
    for pair in range(3):
        row = box.row()
        for i in (pair * 2, pair * 2 + 1):
            r = data["views"][i]
            col = row.column(align=True)
            label = {
                "source": "原图",
                "generated": "推断",
                "manual": "回填",
                "replacement": "替换",
            }[r["origin"]]
            col.prop(p, "include", index=i, text=f"{i + 1} {r['label']} · {label}")
            col.template_icon(icon_value=runtime["icons"][str(i)].icon_id, scale=4)
            for flag in r["warnings"]:
                col.label(text=flag, icon="ERROR")
            bar = col.row(align=True)
            bar.operator("forma.files", text="替换").index = i
            op = bar.operator("forma.views", text="重生成")
            op.task = "regen"
            op.index = i
    box.operator("forma.views", text=f"确认建模 · {sum(p.include)} 张", icon="PLAY").task = "build"


class FORMA_OT_code(bpy.types.Operator):
    bl_idname = "forma.code"
    bl_label = "Codex · Three.js 代码建模"
    approved: BoolProperty(
        name="允许将此图发送到 Codex 并使用 ChatGPT 账户额度", options={"SKIP_SAVE"}
    )

    def invoke(self, context, event):
        self.approved = False
        return context.window_manager.invoke_props_dialog(self, width=500)

    def draw(self, context):
        box = self.layout
        box.label(text=Path(context.scene.forma.image).name or "请先选择图片")
        box.label(text="将生成 Three.js 源码和原生 .blend，仅导入模型集合。")
        box.label(text="不调用 TRELLIS、Tripo 或六视图生成。")
        box.prop(self, "approved")

    def execute(self, context):
        try:
            begin(context, "code", approved=self.approved)
            self.approved = False
        except Exception as exc:
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class FORMA_OT_cloud(bpy.types.Operator):
    bl_idname = "forma.cloud"
    bl_label = "单独提交一次 Tripo 任务"
    provider: EnumProperty(
        name="渠道",
        items=[("tripo", "Tripo 官方", ""), ("gateway", "Tripo 网关（明文 HTTP）", "")],
        options={"SKIP_SAVE"},
    )
    approved: BoolProperty(
        name="同意上传正面图并承担本次费用", default=False, options={"SKIP_SAVE"}
    )

    def invoke(self, context, event):
        self.approved = False
        return context.window_manager.invoke_props_dialog(self, width=440)

    def draw(self, context):
        self.layout.label(text=Path(context.scene.forma.image).name or "请先选择正面图")
        self.layout.prop(self, "provider")
        self.layout.label(text="通过本机后端发送到第三方，按服务商费率计费", icon="ERROR")
        if self.provider == "gateway":
            self.layout.label(text="网关会以明文传输图片和凭据，存在拦截风险")
        self.layout.prop(self, "approved")

    def execute(self, context):
        if not self.approved:
            return {"CANCELLED"}
        self.approved = False
        try:
            begin(context, "cloud", self.provider)
        except Exception as exc:
            message(str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class FORMA_OT_export(bpy.types.Operator, ExportHelper):
    bl_idname = "forma.export_glb"
    bl_label = "导出选中 GLB"
    filename_ext = ".glb"
    filter_glob: StringProperty(default="*.glb", options={"HIDDEN"})

    def execute(self, context):
        try:
            export_selection(context, Path(self.filepath))
        except Exception as exc:
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


def button(layout, task, title, icon="NONE"):
    layout.operator("forma.action", text=title, icon=icon).task = task


def lines(layout, text):
    for i in range(0, len(text), 19):
        layout.label(text=text[i : i + 19])


class FORMA_PT_panel(bpy.types.Panel):
    bl_label = "Forma Agent"
    bl_idname = "FORMA_PT_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Forma Agent"

    def draw(self, context):
        p = context.scene.forma
        ui = self.layout
        busy = bool(runtime["job"])
        row = ui.row(align=True)
        row.label(text=runtime["connection"])
        if busy:
            button(row, "stop", "停止跟踪", "PAUSE")
        else:
            button(row, "health", "连接", "FILE_REFRESH")
        progress = ui.box()
        lines(progress, runtime["message"])
        events = runtime["received"]
        if events:
            lines(progress, "已接收  " + " → ".join(stages(e["stage"]) for e in events))
        body = ui.column()
        body.enabled = not busy
        code = body.box()
        code.label(text="Codex · 代码建模", icon="SCRIPT")
        code.prop(p, "image", text="原图 / 拼图")
        code.operator("forma.code", text="Three.js → .blend", icon="MESH_CUBE")
        if events and events[-1].get("native"):
            link = "http://127.0.0.1:8000/api/runs/" + events[-1]["id"] + "/code/"
            code.label(text=f"已导入 {events[-1]['faces']:,} 面 · 复检通过")
            for caption, artifact in (
                ("下载 Blender 工程", "model.blend"),
                ("Three.js 源码", "model.mjs"),
                ("几何检查", "geometry.json"),
                ("UV · 贴图 · 拓扑复检", "audit.json"),
            ):
                code.operator("wm.url_open", text=caption).url = link + artifact
        if runtime["views"]:
            draw_views(body, p)
        box = body.box()
        box.label(text="TRELLIS  ·  本地生成", icon="MESH_CUBE")
        for key in (
            "image",
            "side",
            "category",
            "profile",
            "seed",
            "live",
            "auto_repair",
            "frame",
            "show_material",
        ):
            box.prop(p, key)
        if p.profile == "extreme":
            lines(box, "本地比较 3 组结构，最多精修 2 个模型。首个粗模仅作预览。")
        button(box, "generate", "原流程 · 直接生成", "PLAY")
        if not runtime["views"]:
            draw_views(body, p)
        box = body.box()
        box.label(text="Agent  ·  场景与指令")
        box.prop(p, "planner")
        box.prop(p, "command", text="")
        button(box, "command", "执行指令")
        row = box.row(align=True)
        button(row, "scene", "场景概况")
        button(row, "focus", "聚焦")
        row = box.row(align=True)
        button(row, "bronze", "青铜副本")
        button(row, "stone", "石材副本")
        button(row, "smooth", "平滑副本")
        box = body.box()
        box.label(text="网格检测与修复")
        row = box.row(align=True)
        button(row, "check", "检测选中项")
        button(row, "repair", "修复选中项")
        box.prop(p, "model")
        button(box, "import", "导入 GLB 并修复")
        box.operator("forma.export_glb")
        patch = body.box()
        patch.label(text="原图叠加 · 局部重拓扑", icon="MOD_TRIANGULATE")
        target = patch_target(context)
        if target:
            patch.operator(
                "wm.url_open", text="圈选区域 · Codex 对话"
            ).url = f"http://127.0.0.1:8000/?retopo={target[0]}&iteration={target[1]}"
            button(patch, "retopo", "同步工作台当前版本", "FILE_REFRESH")
            patch.label(text="基于归档模型，保留原件副本")
        else:
            patch.label(text="请选中导入的 TRELLIS 成品")
        r = runtime["report"]
        sampling = r.get("sampling")
        if sampling:
            details = ui.box()
            details.label(text="极致质量 · " + sampling["winner"].upper())
            details.label(text=f"步数 {sampling['steps']} · 峰值 {sampling['peak_mib']} MiB")
        if r.get("before"):
            report = ui.box()
            report.label(text="几何复检 · " + r["id"][:8])
            for k, t in (("before", "原版"), ("after", "候选"), ("flags", "提示")):
                if r[k]:
                    lines(report, t + " " + r[k])
        box = ui.box()
        box.enabled = not busy
        button(box, "history", "刷新本机历史", "FILE_REFRESH")
        box.prop(p, "history_id")
        box.prop(p, "version")
        button(box, "resume", "载入版本 / 继续跟踪")
        box.operator("forma.cloud", text="Tripo 云端 · 单独确认付费")
        ui.operator("wm.url_open", text="打开工作台 · 对比报告").url = "http://127.0.0.1:8000/"


@persistent
def on_load(_=None):
    stop()
    clear_views()
    runtime.update(received=[], report={}, message="场景已切换")


CLASSES = (
    FORMA_Settings,
    FORMA_OT_stage,
    FORMA_OT_action,
    FORMA_OT_files,
    FORMA_OT_views,
    FORMA_OT_code,
    FORMA_OT_cloud,
    FORMA_OT_export,
    FORMA_PT_panel,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.forma = PointerProperty(type=FORMA_Settings)
    bpy.app.handlers.load_pre.append(on_load)
    bpy.app.handlers.exit_pre.append(on_load)


def unregister():
    stop()
    clear_views()
    if bpy.app.timers.is_registered(tick):
        bpy.app.timers.unregister(tick)
    if on_load in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(on_load)
    if on_load in bpy.app.handlers.exit_pre:
        bpy.app.handlers.exit_pre.remove(on_load)
    del bpy.types.Scene.forma
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
