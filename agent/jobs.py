import asyncio
import logging
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path
from threading import Lock

from agent.code_model import generate_code
from agent.mesh import run_worker
from agent.state import Repair, Round, Run
from agent.studio import generate_stages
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
            if run.repair and run.rounds:
                self.retain(run, "工作台重启，修复中断")
            else:
                run.status = "failed"
                run.reason = "工作台重启，任务中断。未自动重新提交。"
            self.save(run)

    def start(self, run: Run):
        if not self.lock.acquire(blocking=False):
            raise GenerationError("已有真实生成任务正在执行，请稍后再试")
        try:
            run.status = "running"
            run.reason = {"trellis": "正在本地推理", "repair": "正在检测原始网格"}.get(
                run.mode, "正在等待 Tripo"
            )
            self.save(run)
        except Exception:
            self.lock.release()
            raise

    @staticmethod
    def retain(run: Run, reason: str):
        run.status = "generated"
        run.reason = reason + "，已保留原版"
        run.repair = Repair(
            state="failed",
            category=run.repair.category if run.repair else "auto",
            reason=run.reason,
        )

    def repair_model(self, run: Run):
        folder = self.output / run.id
        run.reason = "正在检测原始网格"
        try:
            self.save(run)
            report = run_worker(run, folder)
            if report.state == "accepted":
                target = folder / "iter_2"
                target.mkdir()
                shutil.copyfile(folder / "inspection/candidate.glb", target / "model.glb")
                validate_glb(target / "model.glb")
                item = Round(
                    iteration=2,
                    model_path="iter_2/model.glb",
                    compare_report=None,
                    passed=None,
                    revision_action=report.action,
                    lens_scale=None,
                )
                (target / "round.json").write_text(item.model_dump_json(indent=2), encoding="utf8")
                run.rounds.append(item)
            run.repair = report
            run.reason = report.reason
            run.status = "generated"
        except GenerationError as exc:
            self.retain(run, str(exc))
        except Exception as exc:
            log.error("repair=%s error=%s", run.id, type(exc).__name__)
            self.retain(run, "本地修复异常")

    def process(self, run: Run, code_program=None):
        folder = self.output / run.id
        image = folder / run.image_path
        pending = folder / "download.part"

        def remember(task_id):
            run.task_id = task_id
            self.save(run)

        try:
            if run.mode == "repair":
                self.repair_model(run)
                return
            if run.mode == "codex":
                run.generation = generate_code(
                    run, folder, pending, self.save, program=code_program
                )
            elif run.mode == "trellis" and run.studio:
                run.generation = generate_stages(run, folder, pending, self.save, self.local.url)
            elif run.mode == "trellis":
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
            try:
                pending.replace(model)
            except PermissionError:
                # Some Windows folders block cross-directory renaming.
                with pending.open("rb") as src, model.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
                validate_glb(model)
                try:
                    pending.unlink()
                except PermissionError:
                    log.warning("run=%s temporary download retained", run.id)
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
            if run.mode == "trellis" and run.repair:
                self.repair_model(run)
                return
            run.status = "generated"
            run.reason = (
                "已生成 .blend，实体、UV、贴图和拓扑检查通过，外观待复核"
                if run.mode == "codex"
                else "已生成 GLB，尚未执行质量评估"
            )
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
