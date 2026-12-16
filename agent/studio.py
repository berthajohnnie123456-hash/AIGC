"""Staged local delivery. All notification paths are owned by the server."""

import json
import os
import shutil
import subprocess
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

from agent.mesh import PYTHON
from agent.state import Run
from configs import ROOT
from modules.builder.providers import GenerationError, validate_glb

PREVIEWS = {"structure": "粗模已就绪，正在生成局部细节", "mesh": "精细网格已就绪，正在展开 UV"}


def publish(run: Run, root: Path, save: Callable[[Run], None]) -> None:
    for name, message in PREVIEWS.items():
        if name not in run.previews and (root / f"{name}.ready").is_file():
            validate_glb(root / f"{name}.glb")
            run.previews.append(name)
            run.reason = message
            save(run)


def generate_stages(run: Run, folder: Path, pending: Path, save: Callable[[Run], None], url: str):
    options = run.studio
    assert options
    if folder.parent.resolve() != (ROOT / "outputs").resolve():
        raise GenerationError("分阶段生成需要项目默认的 outputs 目录")
    if not PYTHON.is_file():
        raise GenerationError("请先运行 setup.ps1 配置本地精修环境")
    subject = "villa" if options.category == "building" else "object"
    sub = folder / subject
    sub.mkdir()
    shutil.copyfile(folder / run.image_path, sub / "view0.png")
    count = 1 + int(options.dual)
    if options.viewset:
        from agent.viewsets import ANGLES

        src = folder.parent / "viewsets" / options.viewset
        meta = json.loads((src / "state.json").read_text(encoding="utf8"))
        poses = []
        for i, index in enumerate(options.selected):
            row = meta["views"][index]
            shutil.copyfile(src / f"{index}.png", sub / f"view{i}.png")
            poses.append(dict(angle=ANGLES[row["angle"]][1:], origin=row["origin"]))
        count = len(poses)
        (sub / "poses.json").write_text(json.dumps(poses), encoding="utf8")
    elif options.dual:
        shutil.copyfile(folder / "side.png", sub / "view1.png")
    extreme = options.profile == "extreme"
    steps = {"fast": (12, 12), "quality": (25, 25), "ultra": (30, 32), "extreme": (30, 32)}[
        options.profile
    ]
    params = [options.seed, *steps, 5.0, 5.0, "stochastic" if count > 1 else "single"]
    if extreme:
        params[-1] = "extreme"
    (folder / "plan.json").write_text(json.dumps({subject: [params] * (2 if extreme else 1)}))
    start = time.monotonic()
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
            "PROGRAMFILES",
            "PROGRAMDATA",
            "COMSPEC",
            "PATHEXT",
        }
    }
    env.update(
        OPENBLAS_NUM_THREADS="1",
        OMP_NUM_THREADS="2",
        FORMA_QUALITY_RUN=run.id,
        PYTHONNOUSERSITE="1",
    )

    def step(reason, cmd, timeout=900):
        run.reason = reason
        save(run)
        with (folder / "studio.log").open("ab") as log:
            with subprocess.Popen(
                cmd,
                cwd=ROOT,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            ) as process:
                deadline = time.monotonic() + timeout
                try:
                    while process.poll() is None:
                        publish(run, folder, save)
                        if time.monotonic() > deadline:
                            raise GenerationError("本地阶段超时，已保留完成的预览")
                        time.sleep(0.5)
                finally:
                    if process.poll() is None:
                        process.kill()
                publish(run, folder, save)
                if process.returncode:
                    raise GenerationError(f"{reason}未完成，请检查本机 studio.log")

    def cpu(reason, script, *args):
        step(
            reason, [str(PYTHON), "-B", "-X", "utf8", "-u", f"quality/{script}.py", subject, *args]
        )

    run.reason = "正在提取图像特征与采样空间结构"
    save(run)
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(
                httpx.post, url + "/studio/" + run.id, timeout=930, trust_env=False
            )
            while not future.done():
                publish(run, folder, save)
                time.sleep(0.5)
            response = future.result()
            publish(run, folder, save)
            if response.status_code == 409:
                raise GenerationError("推理服务忙，请稍后重试")
            if response.status_code == 404:
                raise GenerationError("请更新并重启 start-trellis.cmd")
            if not response.is_success:
                raise GenerationError("分阶段推理失败，请检查本机 studio-gpu.log")
    except httpx.HTTPError as exc:
        raise GenerationError("本地推理连接中断，请检查 start-trellis.cmd") from exc
    if not (sub / "c1/result.json").is_file():
        raise GenerationError("推理未完成，缺少局部特征")
    if extreme:
        cpu("正在对齐原图、精修候选并复检薄层与纹理", "extreme_rank")
        meta = json.loads((sub / "selection.json").read_text(encoding="utf8"))
        validate_glb(sub / "final.glb")
        shutil.copyfile(sub / "final.glb", pending)
        return dict(
            model="TRELLIS-image-large",
            views=count,
            seconds=round(time.monotonic() - start, 2),
            seed=options.seed,
            winner=meta["winner"],
            peak_mib=meta["peak_mib"],
            steps=meta["steps"],
        )
    cpu("正在对齐参考视角", "eval_batch", "c1")
    cpu("正在提取精细网格", "geometry", "c1", "--live")
    cpu("正在烘焙 2K 纹理", "bake", "c1")
    validate_glb(sub / "final.glb")
    shutil.copyfile(sub / "final.glb", pending)
    result = json.loads((sub / "c1/result.json").read_text())
    return {
        "model": "TRELLIS-image-large",
        "seed": options.seed,
        "views": count,
        "steps": "/".join(map(str, steps)),
        "seconds": round(time.monotonic() - start, 2),
        "peak_mib": result["peak_mib"],
    }
