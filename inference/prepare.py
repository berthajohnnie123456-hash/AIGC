"""Produce a mesh-only import tree. The upstream archives are left intact."""

import hashlib
import json
import shutil
from pathlib import Path

HOME = Path(__file__).resolve().parents[1] / ".tools" / "trellis"
UPSTREAM = HOME / "TRELLIS-main" / "trellis"
OUT = HOME / "runtime" / "trellis"


def adapt(path, old, new):
    original = path.read_text()
    if original.count(old) != 1:
        raise ValueError(f"Unexpected upstream version in {path}: {old}")
    path.write_text(original.replace(old, new))


def prepare():
    shutil.copytree(UPSTREAM, OUT, dirs_exist_ok=True)
    flex = OUT / "representations/mesh/flexicubes"
    shutil.copytree(HOME / "FlexiCubes-main", flex, dirs_exist_ok=True)
    for name, body in {
        "__init__.py": "",
        "pipelines/__init__.py": "from .trellis_image_to_3d import TrellisImageTo3DPipeline",
        "models/structured_latent_vae/__init__.py": "from .decoder_mesh import SLatMeshDecoder, ElasticSLatMeshDecoder",
        "representations/__init__.py": "from .mesh import MeshExtractResult",
    }.items():
        (OUT / name).write_text(body + "\n")
    # RGB alpha matting happens in worker.py. Keep upstream cropping and normalization.
    pipeline = OUT / "pipelines/trellis_image_to_3d.py"
    adapt(pipeline, "import rembg", "")
    adapt(
        pipeline,
        "input = input.convert('RGB')",
        "raise ValueError('Expected a foreground alpha mask')",
    )
    # Only Kaolin's dimensionality check is used by this upstream FlexiCubes revision.
    adapt(
        flex / "flexicubes.py",
        "from kaolin.utils.testing import check_tensor",
        """def check_tensor(x, shape, throw=False):
    return x.ndim == len(shape) and all(d is None or d == n for d,n in zip(shape,x.shape))""",
    )
    adapt(
        flex / "flexicubes.py",
        "vol_idx = torch.nonzero(problem_config_full[..., 0] == 0)",
        "vol_idx = self.active_coords",
    )
    adapt(
        flex / "flexicubes.py",
        "torch.zeros(list(res) + [5], device=self.device, dtype=torch.long)",
        "torch.zeros(list(res) + [5], device=self.device, dtype=torch.int16)",
    )
    adapt(flex / "flexicubes.py", "] = problem_config\n", "] = problem_config.short()\n")
    adapt(
        flex / "flexicubes.py",
        "problem_config[to_invert][..., -1])",
        "problem_config[to_invert][..., -1].long())",
    )
    decoder = OUT / "models/structured_latent_vae/decoder_mesh.py"
    adapt(
        decoder,
        "from ...representations.mesh import SparseFeatures2Mesh",
        "from compact_mesh import CompactMesh as SparseFeatures2Mesh",
    )


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(2**20), b""):
            h.update(block)
    return h.hexdigest()


if __name__ == "__main__":
    prepare()
    checks = Path(__file__).with_name("sha256.json")
    if checks.exists():
        for name, expected in json.loads(checks.read_text()).items():
            if digest(HOME / name) != expected:
                raise ValueError(f"Checksum mismatch: {name}")
        print("Verified all assets")
