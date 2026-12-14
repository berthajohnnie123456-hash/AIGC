import logging
import sqlite3
from contextlib import asynccontextmanager, closing
from datetime import UTC, datetime
from io import BytesIO
from uuid import uuid4

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps

from agent.graph import Adapters, pipeline
from agent.jobs import Jobs
from agent.state import Provider, Run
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

    def execute(
        data: bytes,
        name: str,
        run_id: str,
        mode: Provider = "mock",
        background: BackgroundTasks | None = None,
    ) -> Run:
        folder = output / run_id
        source = folder / "input.png"
        try:
            with Image.open(BytesIO(data), formats=["PNG", "JPEG"]) as img:
                if img.width * img.height > 20_000_000:
                    raise HTTPException(413, "图片不能超过 2000 万像素")
                pixels = ImageOps.exif_transpose(img).convert(
                    "RGBA"
                    if mode != "mock" and ("A" in img.getbands() or "transparency" in img.info)
                    else "RGB"
                )
        except (OSError, ValueError, Image.DecompressionBombError, SyntaxError) as exc:
            raise HTTPException(400, "请选择有效的 JPG 或 PNG 图片") from exc
        folder.mkdir(exist_ok=True)
        pixels.info.clear()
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
                max_rounds=1,
            )
            schedule(run, background)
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

    def schedule(run: Run, background: BackgroundTasks):
        try:
            jobs.start(run)
        except GenerationError as exc:
            raise HTTPException(409, str(exc)) from exc
        background.add_task(jobs.process, run.model_copy(deep=True))

    @app.get("/api/health")
    def health():
        return {
            "mode": "trellis",
            "max_mb": cfg.max_mb,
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
        return Run.model_validate_json(row[0])

    def confirm_cloud(mode: Provider, confirmation: str | None):
        if mode not in ("gateway", "tripo"):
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
        x_forma_cloud: str | None = Header(None),
    ) -> Run:
        confirm_cloud(mode, x_forma_cloud)
        if mode == "trellis" and not jobs.local.ready():
            raise HTTPException(503, "请先运行 start-trellis.cmd，等待本地推理服务启动")
        if file is None:
            return execute(
                (output / "camera.png").read_bytes(), "复古相机.png", uuid4().hex, mode, background
            )
        limit = cfg.max_mb * 1024 * 1024
        data = file.file.read(limit + 1)
        if len(data) > limit:
            raise HTTPException(413, f"图片不能超过 {cfg.max_mb} MB")
        name = (file.filename or "image").replace(chr(92), "/").split("/")[-1][:128]
        return execute(data, name, uuid4().hex, mode, background)

    @app.post("/api/runs/{run_id}/resume")
    def resume(
        run_id: str, background: BackgroundTasks, x_forma_cloud: str | None = Header(None)
    ) -> Run:
        run = lookup(run_id)
        confirm_cloud(run.mode, x_forma_cloud)
        if run.mode not in ("gateway", "tripo") or run.status != "failed" or not run.task_id:
            raise HTTPException(409, "没有可继续查询的 Tripo 任务")
        schedule(run, background)
        return run

    @app.get("/api/runs/{run_id}/input.png")
    def input_image(run_id: str):
        run = lookup(run_id)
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

    dist = ROOT / "web" / "dist"
    if (dist / "index.html").is_file():
        app.mount("/", StaticFiles(directory=dist, html=True))
    return app


app = create_app()
