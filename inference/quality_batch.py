"""Offline quality experiments. Never calls the web API, LLM or a cloud provider."""

import argparse
import gc
import json
import time
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import torch
import trimesh
import worker
from PIL import Image
from torchvision.transforms import Normalize
from trellis import representations
from trellis.modules.sparse import SparseTensor

ROOT = Path(__file__).resolve().parents[1]
ROTATE = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], dtype=np.float32)

# Keep all upstream learned operations. Only the output container is replaced:
# the stock Gaussian class imports CUDA rendering and PLY export helpers.
representations.Gaussian = SimpleNamespace
from trellis.models.structured_latent_vae.decoder_gs import SLatGaussianDecoder  # noqa: E402


def release():
    gc.collect()
    torch.cuda.empty_cache()


def checkpoint(name):
    return worker.WEIGHTS / worker.ARGS["models"][name]


def load_gs():
    from safetensors.torch import load_file

    path = checkpoint("slat_decoder_gs")
    spec = json.loads(path.with_suffix(".json").read_text())
    obj = SLatGaussianDecoder(**spec["args"])
    obj.load_state_dict(load_file(str(path.with_suffix(".safetensors"))))
    return obj.eval().cuda()


def pipe_for(images):
    from dinov2.hub.backbones import dinov2_vitl14_reg

    pipe = worker.TrellisImageTo3DPipeline()
    pipe.models = {}
    for key in ("sparse_structure_sampler", "slat_sampler"):
        conf = worker.ARGS[key]
        setattr(pipe, key, getattr(worker.samplers, conf["name"])(**conf["args"]))
        setattr(pipe, key + "_params", conf["params"])
    pipe.slat_normalization = worker.ARGS["slat_normalization"]
    pipe.image_cond_model_transform = Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])
    dino = dinov2_vitl14_reg(pretrained=False)
    dino.load_state_dict(
        torch.load(
            worker.WEIGHTS / "dinov2_vitl14_reg4_pretrain.pth",
            map_location="cpu",
            weights_only=True,
        )
    )
    pipe.models["image_cond_model"] = dino.eval().cuda()
    conditions = {}
    for name, files in images.items():
        prepared = []
        for f in files:
            with Image.open(f) as img:
                prepared.append(pipe.preprocess_image(worker.foreground(img)))
        cond = pipe.get_cond(prepared)
        cond["neg_cond"] = cond["neg_cond"][:1]
        conditions[name] = cond
    pipe.models.clear()
    return pipe, conditions


def decode_gs(slat, out, center, factor):
    gs = load_gs()(slat)[0]
    pos = ((gs._xyz - 0.5).cpu().numpy() @ ROTATE - center) * factor
    rgb = (0.5 + gs._features_dc[:, 0] * 0.28209479177387814).clamp(0, 1)
    opacity = torch.sigmoid(gs._opacity.flatten() + np.log(gs.opacity_bias / (1 - gs.opacity_bias)))
    # Scale after softplus and anti-aliasing; used as a local color bandwidth.
    scale = torch.nn.functional.softplus(gs._scaling + np.log(np.expm1(gs.scaling_bias)))
    radius = (scale.square().mean(dim=1) + gs.mininum_kernel_size**2).sqrt() * factor
    np.savez(
        out / "gaussians.npz",
        pos=pos.astype("f"),
        rgb=rgb.cpu().numpy().astype("f"),
        opacity=opacity.cpu().numpy().astype("f"),
        radius=radius.cpu().numpy().astype("f"),
    )


@torch.no_grad()
def execute(root, params, only_gs=False):
    images = {k: sorted((root / k).glob("view*.png")) for k in params}
    if not all(
        name in {"object", "villa", "sheep"} and 1 <= len(files) <= 2
        for name, files in images.items()
    ):
        raise ValueError("Expected one or two prepared views per subject")
    start = time.monotonic()
    if not only_gs:
        pipe, conds = pipe_for(images)
        release()
    print("Ready", round(time.monotonic() - start, 2), flush=True)
    cache = {}
    for name, runs in params.items():
        for idx, detail in enumerate(runs):
            if not detail:
                continue
            if idx >= 5:
                raise ValueError("Candidate limit is five per subject")
            seed, ss_steps, slat_steps, ss_cfg, slat_cfg, mode = detail
            folder = root / name / f"c{idx + 1}"
            folder.mkdir(exist_ok=True)
            record = dict(
                seed=seed,
                ss_steps=ss_steps,
                slat_steps=slat_steps,
                ss_cfg=ss_cfg,
                slat_cfg=slat_cfg,
                mode=mode,
            )
            if (folder / "attempt.json").exists():
                if record != json.loads((folder / "attempt.json").read_text()):
                    raise ValueError("Existing candidate has different parameters")
                if (folder / "result.json").exists() or not only_gs:
                    continue
            print(name, folder, record, flush=True)
            t = time.monotonic()
            torch.cuda.reset_peak_memory_stats()
            try:
                if only_gs:
                    data = np.load(folder / "latent.npz")
                    slat = SparseTensor(
                        feats=torch.from_numpy(data["feats"]).cuda(),
                        coords=torch.from_numpy(data["coords"]).cuda(),
                    )
                    center, factor = data["center"], float(data["factor"])
                    record = json.loads((folder / "mesh.json").read_text())
                else:
                    with (folder / "attempt.json").open("x") as f:
                        json.dump(record, f)
                    cond = conds[name]
                    n = len(images[name])

                    def injection(key, steps, n=n, mode=mode):
                        return (
                            pipe.inject_sampler_multi_image(key, n, steps, mode=mode)
                            if n > 1
                            else nullcontext()
                        )

                    def activate(*keys, pipe=pipe):
                        for key in keys:
                            if key not in cache:
                                cache[key] = worker.load(key)
                            pipe.models[key] = cache[key].cuda()

                    def offload(pipe=pipe):
                        for m in pipe.models.values():
                            m.cpu()
                        pipe.models.clear()
                        release()

                    activate("sparse_structure_flow_model", "sparse_structure_decoder")
                    torch.manual_seed(seed)
                    with injection("sparse_structure_sampler", ss_steps):
                        coords = pipe.sample_sparse_structure(
                            cond, sampler_params={"steps": ss_steps, "cfg_strength": ss_cfg}
                        )
                    offload()
                    if not len(coords):
                        raise ValueError("Empty structure")
                    record["initial_cells"] = len(coords)
                    # Keep the whole shape when limiting active cells on an 8 GiB GPU.
                    # Only coarsen BEFORE SLAT sampling; never truncate a spatial prefix.
                    full = coords
                    for resolution in range(61, 29, -3):
                        if len(coords) <= 35000:
                            break
                        packed = ((full[:, 1:].float() + 0.5) * (resolution / 64)).floor().int()
                        packed = torch.unique(packed, dim=0) + (64 - resolution) // 2
                        coords = torch.cat(
                            (torch.zeros_like(packed[:, :1]), packed), 1
                        ).contiguous()
                        record["grid"] = resolution
                    if len(coords) > 35000:
                        raise ValueError("Spatial budget exceeded")
                    record["cells"] = len(coords)
                    activate("slat_flow_model")
                    with injection("slat_sampler", slat_steps):
                        slat = pipe.sample_slat(
                            cond,
                            coords,
                            sampler_params={"steps": slat_steps, "cfg_strength": slat_cfg},
                        )
                    offload()
                    # Retain the latent before decoding, including on a decoder failure.
                    np.savez(
                        folder / "slat.npz",
                        coords=slat.coords.cpu().numpy(),
                        feats=slat.feats.cpu().numpy(),
                    )
                    activate("slat_decoder_mesh")
                    mesh = pipe.decode_slat(slat, formats=["mesh"])["mesh"][0]
                    vertices = mesh.vertices.cpu().numpy() @ ROTATE
                    center = (vertices.min(0) + vertices.max(0)) / 2
                    center[1] = vertices[:, 1].min()
                    factor = 2 / np.ptp(vertices, axis=0).max()
                    colors = (mesh.vertex_attrs[:, :3].clamp(0, 1).cpu().numpy() * 255).astype(
                        "uint8"
                    )
                    model = trimesh.Trimesh(
                        (vertices - center) * factor,
                        mesh.faces.cpu().numpy(),
                        vertex_colors=colors,
                        process=False,
                    )
                    model.export(folder / "raw.glb", include_normals=True)
                    record.update(
                        faces=len(model.faces),
                        mesh_s=round(time.monotonic() - t, 3),
                        mesh_peak=int(torch.cuda.max_memory_allocated() / 2**20),
                    )
                    (folder / "mesh.json").write_text(json.dumps(record, indent=2))
                    del mesh
                    offload()
                    np.savez(
                        folder / "latent.npz",
                        coords=slat.coords.cpu().numpy(),
                        feats=slat.feats.cpu().numpy(),
                        center=center,
                        factor=factor,
                    )
                decode_gs(slat, folder, center, factor)
                del slat
                release()
                record.update(
                    peak_mib=max(
                        record["mesh_peak"], int(torch.cuda.max_memory_allocated() / 2**20)
                    ),
                    seconds=round((record["mesh_s"] if only_gs else 0) + time.monotonic() - t, 3),
                )
                (folder / "result.json").write_text(json.dumps(record, indent=2))
                print("DONE", name, idx + 1, record, flush=True)
            except Exception as exc:
                import traceback

                traceback.print_exc()
                (folder / "failure.json").write_text(
                    json.dumps({"error": type(exc).__name__, **record})
                )
                if not only_gs:
                    for m in pipe.models.values():
                        m.cpu()
                    pipe.models.clear()
                release()
                raise


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("plan", type=Path)
    ap.add_argument("--root", type=Path, default=ROOT / "outputs/quality")
    ap.add_argument("--only-gs", action="store_true")
    args = ap.parse_args()
    execute(args.root, json.loads(args.plan.read_text()), args.only_gs)
