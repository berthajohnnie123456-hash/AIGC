import asyncio
import logging
import sqlite3
from contextlib import closing
from pathlib import Path
from threading import Lock

from agent.state import Round, Run
from configs import Settings
from modules.builder.gateway import Gateway
from modules.builder.providers import GenerationError, Trellis, Tripo, validate_glb

log = logging.getLogger("uvicorn.error")


class Jobs:
    """Single-process local service. Commit provider task IDs before polling."""

    def __init__(self, cfg: Settings, output: Path):
        self.output = output
        self.db = output / "runs.sqlite3"
        self.local = Trellis(cfg)
        self.cloud = Tripo(cfg)
        self.gateway = Gateway(cfg)
        self.lock = Lock()

    def save(self, run: Run):
        folder = self.output / run.id
        temp = folder / "manifest.json.tmp"
        temp.write_text(run.model_dump_json(indent=2), encoding="utf-8")
        temp.replace(folder / "manifest.json")
        with closing(sqlite3.connect(self.db)) as con, con:
            con.execute(
                "INSERT INTO runs VALUES (?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data",
                (run.id, run.model_dump_json()),
            )

    def recover(self):
        with closing(sqlite3.connect(self.db)) as con:
            rows = con.execute(
                "SELECT data FROM runs WHERE json_extract(data,'$.status')='running'"
            ).fetchall()
        for row in rows:
            run = Run.model_validate_json(row[0])
            run.status = "failed"
            run.reason = "工作台重启，任务中断。未自动重新提交。"
            self.save(run)

    def start(self, run: Run):
        if not self.lock.acquire(blocking=False):
            raise GenerationError("已有真实生成任务正在执行，请稍后再试")
        try:
            run.status = "running"
            run.reason = "正在本地推理" if run.mode == "trellis" else "正在等待 Tripo"
            self.save(run)
        except Exception:
            self.lock.release()
            raise

    def process(self, run: Run):
        folder = self.output / run.id
        image = folder / run.image_path
        pending = folder / "download.part"

        def remember(task_id):
            run.task_id = task_id
            self.save(run)

        try:
            if run.mode == "trellis":
                run.generation = self.local.generate(image, pending)
            elif run.mode in ("tripo", "gateway"):
                provider = self.gateway if run.mode == "gateway" else self.cloud
                run.generation = asyncio.run(
                    provider.generate(image, pending, remember, run.task_id)
                )
            else:
                raise GenerationError("不支持的生成模式")
            validate_glb(pending)
            model = folder / "iter_1" / "model.glb"
            model.parent.mkdir(exist_ok=True)
            pending.replace(model)
            item = Round(
                iteration=1,
                model_path="iter_1/model.glb",
                compare_report=None,
                passed=None,
                revision_action=None,
                lens_scale=None,
            )
            (model.parent / "round.json").write_text(
                item.model_dump_json(indent=2), encoding="utf-8"
            )
            run.rounds = [item]
            run.status = "generated"
            run.reason = "已生成 GLB，尚未执行质量评估"
        except GenerationError as exc:
            run.status = "failed"
            run.reason = str(exc)
        except Exception as exc:
            log.error("run=%s error=%s", run.id, type(exc).__name__)
            run.status = "failed"
            run.reason = "生成或保存失败，请检查日志"
        finally:
            try:
                self.save(run)
                log.info("run=%s provider=%s status=%s", run.id, run.mode, run.status)
            finally:
                self.lock.release()
