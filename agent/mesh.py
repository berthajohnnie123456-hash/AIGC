"""Run the isolated, CPU-only QA worker. No provider clients or cloud credentials."""

import hashlib
import json
import os
import struct
import subprocess
from pathlib import Path

from agent.state import Repair, Run
from configs import ROOT
from modules.builder.providers import GenerationError, validate_glb

PYTHON = ROOT / ".tools/qa/Scripts/python.exe"
WORKER = ROOT / "quality/auto_repair.py"
LIMIT_MB = 128


def validate_static(path: Path) -> None:
    try:
        validate_glb(path)
        with path.open("rb") as stream:
            stream.seek(12)
            length = struct.unpack("<I", stream.read(4))[0]
            stream.seek(20)
            doc = json.loads(stream.read(length))
        if not str(doc["asset"]["version"]).startswith("2.") or not doc.get("nodes"):
            raise ValueError
        primitives = [p for mesh in doc["meshes"] for p in mesh["primitives"]]
        if not primitives or any("POSITION" not in p["attributes"] for p in primitives):
            raise ValueError
        if (
            doc.get("animations")
            or doc.get("skins")
            or doc.get("extensionsRequired")
            or any(p.get("targets") or p.get("mode", 4) != 4 for p in primitives)
        ):
            raise GenerationError(
                "请导出未压缩的静态三角网格 GLB，不支持骨骼、动画、形变或必需扩展"
            )
        if any(a.get("sparse") or not 0 < int(a["count"]) <= 6_000_000 for a in doc["accessors"]):
            raise GenerationError("不支持稀疏或超大访问器")
        if sum(int(a["count"]) for a in doc["accessors"]) > 24_000_000:
            raise GenerationError("模型过于复杂，请先简化")
        if any("uri" in b for b in doc["buffers"] + doc.get("images", [])):
            raise GenerationError("请使用内嵌二进制资源的 GLB")
    except (
        KeyError,
        ValueError,
        TypeError,
        AttributeError,
        IndexError,
        struct.error,
        RecursionError,
        OverflowError,
    ) as exc:
        raise GenerationError("GLB 结构无效") from exc


def run_worker(run: Run, folder: Path) -> Repair:
    assert run.repair
    src = folder / "iter_1/model.glb"
    validate_static(src)
    if not PYTHON.is_file():
        raise GenerationError("缺少本地修复环境，请运行 setup.ps1")
    work = folder / "inspection"
    args = [
        str(PYTHON),
        "-B",
        "-X",
        "utf8",
        str(WORKER),
        str(src),
        str(work),
        "--category",
        run.repair.category,
    ]
    if run.check_only:
        args.append("--check-only")
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in {
            "SYSTEMROOT",
            "WINDIR",
            "PATH",
            "TEMP",
            "TMP",
            "USERPROFILE",
            "LOCALAPPDATA",
            "APPDATA",
            "SYSTEMDRIVE",
        }
    }
    env.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="2", PYTHONNOUSERSITE="1")
    try:
        result = subprocess.run(
            args,
            env=env,
            cwd=ROOT,
            timeout=900,
            capture_output=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired as exc:
        raise GenerationError("修复超过 15 分钟，已停止") from exc
    if result.returncode or not (work / "report.json").is_file():
        raise GenerationError("修复程序未完成，请检查模型复杂度与本地 QA 依赖")
    report = Repair.model_validate_json((work / "report.json").read_bytes())
    if not report.before or report.source_sha != hashlib.sha256(src.read_bytes()).hexdigest():
        raise GenerationError("原版校验失败")
    if report.state == "accepted":
        if (
            run.check_only
            or not report.after
            or not report.after.closed
            or len(report.overlaps) != 8
        ):
            raise GenerationError("候选复检不完整")
        validate_glb(work / "candidate.glb")
    return report
