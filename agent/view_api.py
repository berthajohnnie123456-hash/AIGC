"""Local, opt-in Codex tasks. Viewsets are immutable after review."""

import json
import re
from threading import Lock
from typing import Literal
from uuid import uuid4

from fastapi import BackgroundTasks, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse

from agent import viewsets as vs
from agent.state import Category, Studio


def register(app, output, cfg, decode, execute):
    root = output / "viewsets"
    lock = Lock()
    active = set()

    def load(uid, ready=True):
        if not re.fullmatch("[0-9a-f]{32}", uid):
            raise HTTPException(404, "无效视图编号")
        path = root / uid / "state.json"
        if not path.is_file():
            raise HTTPException(404, "未找到视图")
        state = json.loads(path.read_text(encoding="utf8"))
        if state["status"] == "running" and uid not in active:
            state.update(status="failed", message="服务已重启，请重新发起预处理")
        if ready and state["status"] != "ready":
            raise HTTPException(409, "视图尚未就绪")
        return state

    def worker(folder, files, mode, category, parent, index):
        try:
            if parent:
                vs.revise(folder, root / parent, index, mode, files)
            else:
                vs.create(folder, files, category, mode)
        except Exception as exc:
            reason = (
                str(exc)
                if isinstance(exc, vs.VisionError)
                else "视图处理失败，请检查拼图或使用对话回填"
            )
            vs.write(folder, status="failed", message=reason)
        finally:
            active.discard(folder.name)
            lock.release()

    @app.post("/api/viewsets", status_code=201)
    def start(
        request: Request,
        background: BackgroundTasks,
        mode: Literal["codex", "board", "regen", "replace"],
        files: list[UploadFile] | None = None,
        category: Category = "auto",
        parent: str = "",
        index: int = Query(0, ge=0, le=5),
        x_forma_views: str | None = Header(None),
    ):
        remote = mode in ("codex", "regen")
        if request.headers.get("origin") or x_forma_views != (
            "confirm-codex" if remote else "local"
        ):
            raise HTTPException(403, "请在 Blender 中明确确认图像处理方式")
        files = files or []
        if (mode in ("regen", "replace")) != bool(parent):
            raise HTTPException(400, "请先选择视图组")
        if parent:
            load(parent)
        if not (
            {
                "board": len(files) in (1, 6),
                "codex": 1 <= len(files) <= 6,
                "regen": not files,
                "replace": len(files) == 1,
            }[mode]
        ):
            raise HTTPException(400, "请核对图片数目")
        if not lock.acquire(False):
            raise HTTPException(409, "已有六视图任务正在处理")
        folder = root / uuid4().hex
        try:
            folder.mkdir(parents=True)
            paths = []
            for i, file in enumerate(files):
                data = file.file.read(cfg.max_mb * 1024**2 + 1)
                if len(data) > cfg.max_mb * 1024**2:
                    raise HTTPException(413, "单图超过大小限制")
                path = folder / f"input{i}.png"
                decode(data, "trellis").save(path)
                paths.append(path)
            vs.write(folder, status="running", message="正在处理视图，请等待")
            active.add(folder.name)
            background.add_task(worker, folder, paths, mode, category, parent, index)
            return load(folder.name, False)
        except Exception:
            active.discard(folder.name)
            lock.release()
            raise

    @app.get("/api/viewsets/{uid}")
    def status(uid: str):
        return load(uid, False)

    @app.get("/api/viewsets/{uid}/{name}.png")
    def preview(uid: str, name: str):
        load(uid)
        if name not in ("0", "1", "2", "3", "4", "5", "board"):
            raise HTTPException(404, "无效视角")
        return FileResponse(root / uid / (name + ".png"), media_type="image/png")

    @app.post("/api/viewsets/{uid}/build", status_code=201)
    def build(
        uid: str,
        background: BackgroundTasks,
        include: str,
        profile: Literal["fast", "quality", "ultra", "extreme"] = "quality",
        seed: int = Query(42, ge=0, le=2147483647),
        auto_repair: bool = True,
        x_forma_views: str | None = Header(None),
    ):
        if x_forma_views != "confirm-build":
            raise HTTPException(403, "请先复核所选视图")
        state = load(uid)
        if not re.fullmatch("[0-5]{1,6}", include) or len(set(include)) != len(include):
            raise HTTPException(400, "请选择一至六个不同视角")
        selected = list(map(int, include))
        selected.sort(key=lambda i: state["views"][i]["origin"] == "generated")
        options = Studio(
            category=state["category"], profile=profile, seed=seed, viewset=uid, selected=selected
        )
        data = (root / uid / f"{selected[0]}.png").read_bytes()
        return execute(
            data,
            "六视图 · " + uid[:8],
            uuid4().hex,
            "trellis",
            background,
            auto_repair,
            state["category"],
            options,
        )
