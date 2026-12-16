import json
import logging
import shutil
import sqlite3
from contextlib import asynccontextmanager, closing
from datetime import UTC, datetime
from io import BytesIO
from typing import Literal
from uuid import uuid4

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps

from agent.code_model import ARTIFACTS, validate_plan
from agent.graph import Adapters, pipeline
from agent.jobs import Jobs
from agent.mesh import LIMIT_MB, PYTHON, validate_static
from agent.retopo import register as register_retopo
from agent.state import Category, Provider, Repair, Round, Run, Studio
from agent.view_api import register as register_views
from configs import ROOT, Settings
from modules.builder import fixture
from modules.builder.providers import GenerationError

log = logging.getLogger("uvicorn.error")


def create_app(settings: Settings | None = None, adapters: Adapters | None = None):
    cfg = settings or Settings()
    output = ROOT / cfg.output
    graph = pipeline(cfg, adapters or Adapters())
    db = output / "runs.sqlite3"
    jobs = Jobs(cfg, output)

    def decode_image(data: bytes, mode: Provider):
        try:
            with Image.open(BytesIO(data), formats=["PNG", "JPEG"]) as img:
                if img.width * img.height > 20_000_000:
                    raise HTTPException(413, "图片不能超过 2000 万像素")
                pixels = ImageOps.exif_transpose(img).convert(
                    "RGBA"
                    if mode != "mock" and ("A" in img.getbands() or "transparency" in img.info)
                    else "RGB"
                )
                pixels.info.clear()
                return pixels
        except (OSError, ValueError, Image.DecompressionBombError, SyntaxError) as exc:
            raise HTTPException(400, "请选择有效的 JPG 或 PNG 图片") from exc

    def execute(
        data: bytes,
        name: str,
        run_id: str,
        mode: Provider = "mock",
        background: BackgroundTasks | None = None,
        auto_repair: bool = True,
        category: Category = "auto",
        studio: Studio | None = None,
        side: bytes | None = None,
        code_program: dict | None = None,
    ) -> Run:
        folder = output / run_id
        source = folder / "input.png"
        pixels = decode_image(data, mode)
        second = decode_image(side, mode) if side is not None else None
        folder.mkdir(exist_ok=True)
        if second is not None:
            second.save(folder / "side.png")
        pixels.save(source)
        base = dict(
            id=run_id,
            name=name,
            created=datetime.now(UTC),
            image_path="input.png",
            thresholds=cfg.model_dump(include={"iou", "ssim", "lpips"}),
            max_rounds=cfg.max_rounds,
        )
        if mode != "mock":
            assert background is not None
            run = Run(
                id=run_id,
                name=name,
                created=base["created"],
                mode=mode,
                image_path="input.png",
                analysis=None,
                rounds=[],
                status="running",
                reason="",
                thresholds={},
                max_rounds=2 if mode == "trellis" and auto_repair else 1,
                repair=Repair(category=category) if mode == "trellis" and auto_repair else None,
                studio=studio,
            )
            schedule(run, background, code_program)
            return run
        state = {}
        try:
            for snapshot in graph.stream(
                {"image_path": source}, stream_mode="values", config={"recursion_limit": 40}
            ):
                state = snapshot
            run = Run(
                **base,
                analysis=state["analysis"],
                rounds=state["rounds"],
                status=state["status"],
                reason=state["reason"],
            )
        except Exception:
            log.exception("Pipeline failed for run %s", run_id)
            run = Run(
                **base,
                analysis=state.get("analysis"),
                rounds=state.get("rounds", []),
                status="failed",
                reason="本地生成失败，请查看服务日志",
            )
        jobs.save(run)
        log.info("run=%s status=%s rounds=%s", run.id, run.status, len(run.rounds))
        return run

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        output.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(db)) as con, con:
            con.execute("CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, data TEXT NOT NULL)")
        jobs.recover()
        sample = output / "camera.png"
        fixture(sample)
        execute(sample.read_bytes(), "复古相机.png", "demo")
        yield

    app = FastAPI(title="Forma · 图生三维", version="0.3.0", lifespan=lifespan)
    app.state.jobs = jobs
    register_views(app, output, cfg, decode_image, execute)

    def schedule(run: Run, background: BackgroundTasks, code_program=None):
        try:
            jobs.start(run)
        except GenerationError as exc:
            raise HTTPException(409, str(exc)) from exc
        if code_program is not None:
            background.add_task(jobs.process, run.model_copy(deep=True), code_program)
        else:
            background.add_task(jobs.process, run.model_copy(deep=True))

    @app.get("/api/health")
    def health():
        return {
            "mode": "trellis",
            "max_mb": cfg.max_mb,
            "repair_ready": PYTHON.is_file(),
            "glb_mb": LIMIT_MB,
            "status": "ok",
            "trellis": jobs.local.ready(),
            "tripo": jobs.cloud.configured(),
            "gateway": jobs.gateway.configured(),
            "region": "CN" if cfg.tripo_china else "Global",
        }

    @app.get("/api/runs")
    def history() -> list[Run]:
        with closing(sqlite3.connect(db)) as con:
            rows = con.execute(
                "SELECT data FROM runs WHERE id != 'demo' ORDER BY rowid DESC LIMIT 50"
            ).fetchall()
        return [Run.model_validate_json(row[0]) for row in rows]

    @app.get("/api/runs/{run_id}")
    def lookup(run_id: str) -> Run:
        with closing(sqlite3.connect(db)) as con:
            row = con.execute("SELECT data FROM runs WHERE id=?", (run_id,)).fetchone()
        if not row:
            raise HTTPException(404, "没有这条任务记录")
        run = Run.model_validate_json(row[0])
        if run.status == "running" and run.repair and run.rounds:
            stage = output / run.id / "inspection/stage.txt"
            if stage.is_file():
                run.reason = {
                    "repair": "正在修复网格并迁移材质",
                    "verify": "正在复检候选与八向轮廓",
                }.get(stage.read_text(), run.reason)
        return run

    def confirm_cloud(mode: Provider, confirmation: str | None):
        if mode not in ("gateway", "tripo", "codex"):
            return
        if confirmation != "confirm-" + mode:
            raise HTTPException(403, "请明确确认本次云端操作与计费")
        if mode == "gateway" and not jobs.gateway.configured():
            raise HTTPException(409, "网关令牌文件缺失或无效")
        if mode == "tripo" and not jobs.cloud.configured():
            raise HTTPException(409, "未配置 Tripo 官方密钥")

    @app.post("/api/runs", status_code=201)
    def generate(
        background: BackgroundTasks,
        file: UploadFile | None = None,
        mode: Provider = "mock",
        auto_repair: bool = True,
        category: Category = "auto",
        x_forma_cloud: str | None = Header(None),
    ) -> Run:
        confirm_cloud(mode, x_forma_cloud)
        if mode == "codex" and file is None:
            raise HTTPException(400, "请先选择参考图片")
        if mode == "trellis" and not jobs.local.ready():
            raise HTTPException(503, "请先运行 start-trellis.cmd，等待本地推理服务启动")
        if file is None:
            return execute(
                (output / "camera.png").read_bytes(),
                "复古相机.png",
                uuid4().hex,
                mode,
                background,
                auto_repair,
                category,
            )
        limit = cfg.max_mb * 1024 * 1024
        data = file.file.read(limit + 1)
        if len(data) > limit:
            raise HTTPException(413, f"图片不能超过 {cfg.max_mb} MB")
        name = (file.filename or "image").replace(chr(92), "/").split("/")[-1][:128]
        return execute(data, name, uuid4().hex, mode, background, auto_repair, category)

    @app.post("/api/code/rebuild", status_code=201)
    def rebuild(
        background: BackgroundTasks,
        file: UploadFile,
        program: UploadFile,
        x_forma_code: str | None = Header(None),
    ) -> Run:
        if x_forma_code != "local":
            raise HTTPException(403, "仅支持本机重建")
        spec = program.file.read(256 * 1024 + 1)
        data = file.file.read(cfg.max_mb * 1024**2 + 1)
        if len(spec) > 256 * 1024 or len(data) > cfg.max_mb * 1024**2:
            raise HTTPException(413, "参考图或建模参数超出限制")
        try:
            plan = json.loads(spec)
            if isinstance(plan, dict):
                plan.pop("adjustments", None)
            validate_plan(plan)
        except (ValueError, TypeError, KeyError, RecursionError, OverflowError) as exc:
            raise HTTPException(400, "请输入有效的建模参数 JSON") from exc
        return execute(
            data,
            "代码复建 · " + plan["title"][:60],
            uuid4().hex,
            "codex",
            background,
            False,
            code_program=plan,
        )

    @app.get("/api/runs/{run_id}/code/{artifact}")
    def code_artifact(run_id: str, artifact: str):
        run = lookup(run_id)
        if run.mode != "codex" or artifact not in ARTIFACTS:
            raise HTTPException(404, "未找到代码建模产物")
        folder = output / run.id / "code"
        path = folder / artifact
        if artifact in ("model.blend", "preview.png") and run.status != "generated":
            raise HTTPException(409, "尚未通过 Blender 复检")
        if not path.is_file() or path.resolve().parent != folder.resolve():
            raise HTTPException(404, "产物尚未就绪")
        return FileResponse(
            path, filename=f"forma-{run.id[:8]}-{artifact}", media_type="application/octet-stream"
        )

    @app.post("/api/studio", status_code=201)
    def studio_generate(
        background: BackgroundTasks,
        file: UploadFile,
        side: UploadFile | None = None,
        category: Category = "auto",
        profile: Literal["fast", "quality", "ultra", "extreme"] = "quality",
        seed: int = Query(42, ge=0, le=2147483647),
        auto_repair: bool = True,
    ) -> Run:
        if not PYTHON.is_file():
            raise HTTPException(503, "请先配置本地精修环境")
        limit = cfg.max_mb * 1024 * 1024

        def read(upload: UploadFile):
            data = upload.file.read(limit + 1)
            if len(data) > limit:
                raise HTTPException(413, f"单张图片不能超过 {cfg.max_mb} MB")
            return data

        options = Studio(profile=profile, category=category, dual=side is not None, seed=seed)
        name = (file.filename or "image").replace(chr(92), "/").split("/")[-1][:128]
        return execute(
            read(file),
            name,
            uuid4().hex,
            "trellis",
            background,
            auto_repair,
            category,
            options,
            read(side) if side else None,
        )

    @app.get("/api/runs/{run_id}/previews/{stage}.glb")
    def preview(run_id: str, stage: Literal["structure", "mesh"]):
        run = lookup(run_id)
        path = output / run.id / (stage + ".glb")
        if stage not in run.previews or not path.is_file():
            raise HTTPException(404, "预览尚未就绪")
        return FileResponse(path, media_type="model/gltf-binary", filename=f"{stage}.glb")

    @app.post("/api/repairs", status_code=201)
    def repair(
        background: BackgroundTasks,
        file: UploadFile | None = None,
        source_id: str | None = None,
        iteration: int | None = None,
        category: Category = "auto",
        check_only: bool = False,
    ) -> Run:
        if (source_id is None) == (file is None):
            raise HTTPException(400, "选择一个历史版本或导入一个 GLB")
        if not PYTHON.is_file():
            raise HTTPException(503, "请先运行 setup.ps1 配置本地修复环境")
        src = None
        if file is not None:
            name = (file.filename or "").replace(chr(92), "/").split("/")[-1][:128]
            if not name.lower().endswith(".glb") or iteration is not None:
                raise HTTPException(400, "请选择 GLB 文件")
            if file.size is None or file.size > LIMIT_MB * 1024 * 1024:
                raise HTTPException(413, f"GLB 上限 {LIMIT_MB} MB")
        else:
            parent = lookup(source_id)
            if parent.status == "running" or not parent.rounds:
                raise HTTPException(409, "请先等待模型完成")
            if iteration is None:
                iteration = parent.rounds[-1].iteration
            item = next((r for r in parent.rounds if r.iteration == iteration), None)
            if not item:
                raise HTTPException(404, "未找到历史版本")
            src = output / parent.id / item.model_path
            if not src.is_file():
                raise HTTPException(404, "历史模型文件不存在")
            name = parent.name
        if jobs.lock.locked():
            raise HTTPException(409, "已有本地任务正在运行")
        key = uuid4().hex
        folder = output / key
        dst = folder / "iter_1/model.glb"
        dst.parent.mkdir(parents=True)
        try:
            if file is not None:
                with dst.open("xb") as stream:
                    shutil.copyfileobj(file.file, stream)
            else:
                shutil.copyfile(src, dst)
            validate_static(dst)
            first = Round(
                iteration=1,
                model_path="iter_1/model.glb",
                compare_report=None,
                passed=None,
                revision_action=None,
                lens_scale=None,
            )
            run = Run(
                id=key,
                name=name,
                mode="repair",
                created=datetime.now(UTC),
                image_path="",
                analysis=None,
                rounds=[first],
                status="running",
                reason="",
                thresholds={},
                max_rounds=2,
                parent_id=source_id,
                parent_iteration=iteration,
                repair=Repair(category=category),
                check_only=check_only,
            )
            (dst.parent / "round.json").write_text(first.model_dump_json(indent=2), encoding="utf8")
            schedule(run, background)
            return run
        except (GenerationError, HTTPException) as exc:
            # Only this newly allocated, private job directory can be discarded.
            if folder.resolve().parent == output.resolve() and folder.name == key:
                shutil.rmtree(folder, ignore_errors=True)
            if isinstance(exc, HTTPException):
                raise
            raise HTTPException(400, str(exc)) from exc

    @app.get("/api/runs/{run_id}/inspection/{side}/{angle}")
    def evidence(run_id: str, side: str, angle: int):
        run = lookup(run_id)
        if (
            side not in ("before", "after")
            or not 0 <= angle < 8
            or not run.repair
            or not getattr(run.repair, side)
        ):
            raise HTTPException(404, "未找到复核视图")
        path = output / run.id / "inspection" / f"{side}-{angle}.jpg"
        if not path.is_file():
            raise HTTPException(404, "未找到复核视图")
        return FileResponse(path, media_type="image/jpeg")

    @app.post("/api/runs/{run_id}/resume")
    def resume(
        run_id: str, background: BackgroundTasks, x_forma_cloud: str | None = Header(None)
    ) -> Run:
        run = lookup(run_id)
        if run.mode not in ("gateway", "tripo") or run.status != "failed" or not run.task_id:
            raise HTTPException(409, "没有可继续查询的 Tripo 任务")
        confirm_cloud(run.mode, x_forma_cloud)
        schedule(run, background)
        return run

    @app.get("/api/runs/{run_id}/input.png")
    def input_image(run_id: str):
        run = lookup(run_id)
        if not run.image_path:
            raise HTTPException(404, "本地修复没有参考图片")
        return FileResponse(output / run.id / run.image_path, media_type="image/png")

    @app.get("/api/runs/{run_id}/iter_{iteration}/model.glb")
    def model(run_id: str, iteration: int):
        run = lookup(run_id)
        item = next((r for r in run.rounds if r.iteration == iteration), None)
        if not item or not (output / run.id / item.model_path).is_file():
            raise HTTPException(404, "未找到模型")
        return FileResponse(
            output / run.id / item.model_path,
            media_type="model/gltf-binary",
            filename=f"forma-{run.id[:8]}-v{iteration}.glb",
        )

    register_retopo(app, output, lookup, jobs)
    dist = ROOT / "web" / "dist"
    if (dist / "index.html").is_file():
        app.mount("/", StaticFiles(directory=dist, html=True))
    return app


app = create_app()
