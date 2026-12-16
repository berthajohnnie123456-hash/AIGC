"""Bounded image-to-code pipeline. Only checked-in compilers are executed."""

import json
import math
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from agent.code_plan import design
from agent.codex_images import VisionError
from agent.mesh import PYTHON
from configs import ROOT
from modules.builder.providers import GenerationError, validate_glb

KINDS = {"arch", "box", "round", "roof", "drum", "ball", "ring", "rod", "taper", "curl", "curlR"}
STYLES = {"stone", "metal", "wood", "paint", "fabric", "glass"}
ARTIFACTS = {
    "model.mjs",
    "model.blend",
    "geometry.json",
    "audit.json",
    "preview.png",
    "program.json",
}


def number(n, lo, hi):
    return type(n) in (int, float) and lo <= n <= hi and math.isfinite(n)


def vector(row, lo=-100, hi=100):
    return isinstance(row, list) and len(row) == 3 and all(number(v, lo, hi) for v in row)


def validate_plan(doc: dict):
    def require(condition):
        if not condition:
            raise ValueError("invalid solid program")

    require(isinstance(doc, dict) and set(doc) == {"title", "assumptions", "materials", "parts"})
    require(all(isinstance(doc[k], str) and len(doc[k]) <= 1000 for k in ("title", "assumptions")))
    mats = doc["materials"]
    require(isinstance(mats, dict) and 1 <= len(mats) <= 24)
    for key, spec in mats.items():
        require(
            re.fullmatch(r"[\w-]{1,32}", key)
            and key not in ("__proto__", "constructor", "prototype")
        )
        require(
            isinstance(spec, list) and len(spec) == 4 and re.fullmatch("#[a-fA-F0-9]{6}", spec[0])
        )
        require(number(spec[1], 0, 1) and number(spec[2], 0, 1) and spec[3] in STYLES)
    require(isinstance(doc["parts"], list) and 1 <= len(doc["parts"]) <= 180)
    total = 0
    for row in doc["parts"]:
        require(isinstance(row, list) and len(row) in (6, 7))
        kind, name, mat, c, s, d = row[:6]
        require(
            kind in KINDS
            and isinstance(name, str)
            and 0 < len(name) <= 80
            and mat in mats
            and vector(c)
        )
        if kind == "rod":
            require(vector(s) and math.dist(c, s) > 0.0001 and number(d, 0.0001, 100))
        else:
            require(vector(s, 0.0001, 100) and vector(d, -3600, 3600))
        copies = row[6] if len(row) == 7 else [1, 0, 0, 0]
        require(
            isinstance(copies, list)
            and len(copies) == 4
            and type(copies[0]) is int
            and 1 <= copies[0] <= 36
            and vector(copies[1:])
        )
        require(copies[0] == 1 or any(copies[1:]))
        total += copies[0]
    require(total <= 540)
    return doc


def binary(name, paths):
    for item in [*paths, shutil.which(name)]:
        if item and Path(item).is_absolute() and Path(item).is_file():
            return str(item)
    raise GenerationError("未找到 " + name + "，请检查本机代码建模环境")


def tools():
    node = binary(
        "node.exe",
        [
            os.getenv("FORMA_NODE"),
            Path.home()
            / ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe",
        ],
    )
    blender = binary(
        "blender.exe",
        [
            os.getenv("FORMA_BLENDER"),
            "F:/SteamLibrary/steamapps/common/Blender/blender.exe",
            Path(os.getenv("ProgramFiles", "C:/Program Files"))
            / "Blender Foundation/Blender 5.3/blender.exe",
        ],
    )
    if not PYTHON.is_file() or not (ROOT / "web/node_modules/three/package.json").is_file():
        raise GenerationError("需要工作台 Three.js 与本地 QA 环境，请先运行 setup.ps1")
    return node, blender


def generate_code(run, folder, pending, save, program=None):
    start = time.monotonic()
    node, blender = tools()
    out = folder / "code"
    out.mkdir()
    temp = out / "temp"
    temp.mkdir()

    def status(text):
        run.reason = text
        save(run)

    def step(cmd, label, timeout=240):
        env = {
            k: v
            for k, v in os.environ.items()
            if k.upper()
            in {
                "USERPROFILE",
                "APPDATA",
                "LOCALAPPDATA",
                "PATH",
                "SYSTEMROOT",
                "WINDIR",
                "SYSTEMDRIVE",
                "PROGRAMDATA",
                "PROGRAMFILES",
                "PATHEXT",
                "COMSPEC",
            }
        }
        env.update(
            TEMP=str(temp),
            TMP=str(temp),
            PYTHONNOUSERSITE="1",
            OPENBLAS_NUM_THREADS="1",
            OMP_NUM_THREADS="2",
        )
        with (out / "build.log").open("ab") as log:
            try:
                result = subprocess.run(
                    list(map(str, cmd)),
                    cwd=ROOT,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    timeout=timeout,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise GenerationError(label + "启动失败或超时") from exc
        if result.returncode:
            raise GenerationError(label + "未通过，已停止交付，请查看 code/build.log 和检查报告")

    try:
        if program is None:
            status("Codex 正在根据参考图编写 Three.js 建模程序")
            program = design(folder.parent, folder / run.image_path, folder)
        doc = validate_plan(program)
    except VisionError as exc:
        raise GenerationError(str(exc)) from exc
    except (TypeError, ValueError, KeyError, IndexError) as exc:
        raise GenerationError("Codex 建模指令不符合实体约束，已停止，未执行返回的代码") from exc
    doc = dict(doc, adjustments=[])
    for attempt in range(3):
        (out / "program.json").write_text(
            json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf8"
        )
        status(
            "正在复检微调后的装配" if attempt else "正在运行 Three.js 并检查实体闭合、法线与自相交"
        )
        step([node, ROOT / "web/scripts/build-solid.mjs", out], "Three.js 编译")
        step([PYTHON, "-B", "-X", "utf8", ROOT / "quality/code_geometry.py", out], "几何完整性检查")
        geom = json.loads((out / "geometry.json").read_text(encoding="utf8"))
        if geom.get("passed") is not True:
            raise GenerationError("实体检查失败，禁止转译")
        step(
            [
                blender,
                "--background",
                "--factory-startup",
                "--disable-autoexec",
                "--python-exit-code",
                "1",
                "--python",
                ROOT / "blender/assembly.py",
                "--",
                out,
            ],
            "装配接触检查",
        )
        assembly = json.loads((out / "assembly.json").read_text(encoding="utf8"))
        geom.update(assembly=assembly, passed=assembly["passed"], adjustments=doc["adjustments"])
        (out / "geometry.json").write_text(
            json.dumps(geom, ensure_ascii=False, indent=2), encoding="utf8"
        )
        if assembly["passed"]:
            break
        if assembly["unresolved"] or attempt == 2:
            raise GenerationError("检测到未连接的部件，已停止转译。请检查几何报告")
        doc["adjustments"].append(assembly["offsets"])
    status("几何检查通过，正在转译并回读 .blend 检查 UV、贴图与拓扑")
    step(
        [
            blender,
            "--background",
            "--factory-startup",
            "--disable-autoexec",
            "--python-exit-code",
            "1",
            "--python",
            ROOT / "blender/code_model.py",
            "--",
            out,
        ],
        "Blender 转译或复检",
        480,
    )
    audit = json.loads((out / "audit.json").read_text(encoding="utf8"))
    if (
        audit.get("passed") is not True
        or audit["triangles"] != geom["triangles"]
        or not (out / "model.blend").is_file()
    ):
        raise GenerationError("保存后的工程与几何记录不一致，已停止交付")
    validate_glb(out / "preview.glb")
    shutil.copyfile(out / "preview.glb", pending)
    return dict(
        model="Codex · Three.js → Blender",
        objects=audit["objects"],
        triangles=audit["triangles"],
        textures=len(audit["textures"]),
        seconds=round(time.monotonic() - start, 1),
        assumptions=doc["assumptions"],
    )
