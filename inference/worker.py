"""Isolated CUDA worker for the Microsoft TRELLIS image-large mesh path."""

import gc
import json
import os
import time
from pathlib import Path
from threading import Lock

import numpy as np
import torch
import trimesh
from fastapi import FastAPI, HTTPException, Request, Response
from PIL import Image
from torchvision.transforms import Normalize
from trellis import models
from trellis.pipelines import TrellisImageTo3DPipeline, samplers

HOME = Path(os.environ["FORMA_HOME"])
WEIGHTS = HOME / "weights"
ARGS = json.loads((WEIGHTS / "pipeline.json").read_text())["args"]
app = FastAPI(title="Forma TRELLIS", docs_url=None, redoc_url=None)
GPU = Lock()


def foreground(image):
    """Keep user alpha when present. Otherwise run U²-Net locally on CPU."""
    if image.mode == "RGBA" and image.getchannel("A").getextrema()[0] < 255:
        result = image
    else:
        import onnxruntime as ort

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 4
        session = ort.InferenceSession(
            str(WEIGHTS / "u2net.onnx"), sess_options=opts, providers=["CPUExecutionProvider"]
        )
        image = image.convert("RGB")
        small = np.asarray(image.resize((320, 320), Image.Resampling.LANCZOS), dtype=np.float32)
        small /= max(1.0, float(small.max()))
        small -= np.array([0.485, 0.456, 0.406], dtype=np.float32)
        small /= np.array([0.229, 0.224, 0.225], dtype=np.float32)
        raw = session.run(None, {session.get_inputs()[0].name: small.transpose(2, 0, 1)[None]})[0][
            0, 0
        ]
        alpha = (raw - raw.min()) / max(float(np.ptp(raw)), 1e-6)
        result = image.copy()
        result.putalpha(
            Image.fromarray((255 * alpha).astype(np.uint8)).resize(
                image.size, Image.Resampling.LANCZOS
            )
        )
    mask = np.argwhere(np.asarray(result.getchannel("A")) > 204)
    if not len(mask) or min(np.ptp(mask, axis=0)) < 4:
        raise ValueError("No foreground detected. Try a cut-out PNG.")
    return result


def clear(pipe, stage):
    pipe.models.clear()
    gc.collect()
    torch.cuda.empty_cache()
    print(stage, "peak MiB", int(torch.cuda.max_memory_allocated() / 2**20), flush=True)


def load(name):
    path = WEIGHTS / ARGS["models"][name]
    if not path.with_suffix(".safetensors").is_file():
        raise FileNotFoundError(name)
    return models.from_pretrained(str(path)).eval().cuda()


@torch.no_grad()
def infer(image, steps=12, seed=42):
    from dinov2.hub.backbones import dinov2_vitl14_reg

    torch.cuda.reset_peak_memory_stats()
    torch.manual_seed(seed)
    pipe = TrellisImageTo3DPipeline()
    pipe.models = {}
    for key in ("sparse_structure_sampler", "slat_sampler"):
        conf = ARGS[key]
        setattr(pipe, key, getattr(samplers, conf["name"])(**conf["args"]))
        setattr(pipe, key + "_params", conf["params"])
    pipe.slat_normalization = ARGS["slat_normalization"]
    original = foreground(image)
    input_image = pipe.preprocess_image(original)
    pipe.image_cond_model_transform = Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])
    dino = dinov2_vitl14_reg(pretrained=False)
    dino.load_state_dict(
        torch.load(
            WEIGHTS / "dinov2_vitl14_reg4_pretrain.pth", map_location="cpu", weights_only=True
        )
    )
    pipe.models["image_cond_model"] = dino.eval().cuda()
    del dino
    cond = pipe.get_cond([input_image])
    clear(pipe, "DINOv2")
    for key in ("sparse_structure_flow_model", "sparse_structure_decoder"):
        pipe.models[key] = load(key)
    coords = pipe.sample_sparse_structure(cond, sampler_params={"steps": steps})
    clear(pipe, "Structure")
    print("occupied", len(coords), flush=True)
    if not len(coords):
        raise ValueError("Empty sparse structure")
    pipe.models["slat_flow_model"] = load("slat_flow_model")
    latent = pipe.sample_slat(cond, coords, sampler_params={"steps": steps})
    clear(pipe, "SLAT")
    pipe.models["slat_decoder_mesh"] = load("slat_decoder_mesh")
    result = pipe.decode_slat(latent, formats=["mesh"])["mesh"][0]
    clear(pipe, "Mesh")
    if not result.success:
        raise ValueError("Empty mesh")
    vertices = result.vertices.cpu().numpy() @ np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]])
    colors = np.clip(result.vertex_attrs[:, :3].cpu().numpy() * 255, 0, 255).astype(np.uint8)
    mesh = trimesh.Trimesh(
        vertices=vertices, faces=result.faces.cpu().numpy(), vertex_colors=colors, process=False
    )
    if not np.isfinite(vertices).all() or max(mesh.extents) < 1e-6:
        raise ValueError("Invalid mesh")
    mesh.apply_translation(-mesh.bounds.mean(axis=0))
    mesh.apply_scale(2 / max(mesh.extents))
    mesh.apply_translation([0, -mesh.bounds[0, 1], 0])
    print("mesh vertices/faces", len(vertices), len(mesh.faces), flush=True)
    return mesh.export(file_type="glb", include_normals=True)


@app.get("/health")
def health():
    return {
        "model": "microsoft/TRELLIS-image-large",
        "cuda": torch.cuda.is_available(),
        "busy": GPU.locked(),
        "studio": True,
    }


@app.post("/studio/{run_id}")
def studio(run_id: str):
    """Use the same GPU lock as /generate. Accept only an existing local job ID."""
    import re
    import subprocess
    import sys

    if not re.fullmatch("[0-9a-f]{32}", run_id):
        raise HTTPException(400, "Invalid job")
    root = Path(__file__).resolve().parents[1]
    job = root / "outputs" / run_id
    plan = job / "plan.json"
    if job.resolve() != job or not plan.is_file() or not (job / "input.png").is_file():
        raise HTTPException(404, "Missing local job")
    if not GPU.acquire(False):
        raise HTTPException(409, "GPU busy")
    try:
        with (job / "studio-gpu.log").open("xb") as log:
            result = subprocess.run(
                [
                    sys.executable,
                    "-u",
                    "inference/quality_batch.py",
                    str(plan),
                    "--root",
                    str(job),
                    "--live",
                ],
                cwd=root,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=900,
            )
        if result.returncode:
            raise HTTPException(500, "Stage failed")
        return {"ok": True}
    except FileExistsError as exc:
        raise HTTPException(409, "Job already started") from exc
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(504, "GPU timeout") from exc
    finally:
        GPU.release()


@app.post("/generate")
async def generate(request: Request, steps: int = 12, seed: int = 42):
    import io

    from fastapi.concurrency import run_in_threadpool

    if request.headers.get("content-type") != "image/png" or not 1 <= steps <= 50:
        raise HTTPException(400, "Expected PNG and 1..50 steps")
    if not GPU.acquire(False):
        raise HTTPException(409, "GPU busy")
    start = time.monotonic()
    try:
        data = bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data) > 90 * 1024 * 1024:
                raise HTTPException(413, "Image too large")
        with Image.open(io.BytesIO(data), formats=["PNG"]) as image:
            if image.width * image.height > 20_000_000:
                raise HTTPException(413, "Image too large")
            glb = await run_in_threadpool(infer, image, steps, seed)
        return Response(
            glb,
            media_type="model/gltf-binary",
            headers={
                "X-Peak-MiB": str(int(torch.cuda.max_memory_allocated() / 2**20)),
                "X-Inference-Seconds": f"{time.monotonic() - start:.2f}",
            },
        )
    except torch.cuda.OutOfMemoryError as exc:
        raise HTTPException(507, "Insufficient VRAM") from exc
    except ValueError as exc:
        raise HTTPException(422, "No valid foreground or mesh") from exc
    finally:
        gc.collect()
        torch.cuda.empty_cache()
        GPU.release()


if __name__ == "__main__":
    import sys

    with Image.open(sys.argv[1]) as sample:
        Path(sys.argv[2]).write_bytes(infer(sample, int(sys.argv[3])))
