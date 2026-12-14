"""Offline LPIPS v0.1 (SqueezeNet 1.1) on aligned sRGB pairs. Run with WSL PyTorch."""

import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
import torch
from torchvision.models import squeezenet1_1

ROOT = Path(__file__).resolve().parents[1]


def verified(name, sha):
    data = (ROOT / ".tools" / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != sha:
        raise ValueError(f"Bad checksum: {name}")
    return io.BytesIO(data)


@torch.no_grad()
def run(folder: Path):
    net = squeezenet1_1(weights=None)
    net.load_state_dict(
        torch.load(
            verified(
                "squeeze.pth", "b8a52dc049b60e4b6ab68ad0df457362afab8b6304b2febdc1650a5dab4d7e7b"
            ),
            map_location="cpu",
            weights_only=True,
        )
    )
    net.eval()
    with zipfile.ZipFile(
        verified("qa/lpips.whl", "fd537af5828b69d2e6ffc0a397bd506dbc28ca183543617690844c08e102ec5e")
    ) as archive:
        coeff = torch.load(
            io.BytesIO(archive.read("lpips/weights/v0.1/squeeze.pth")),
            map_location="cpu",
            weights_only=True,
        )

    def distance(pair):
        x = torch.tensor(pair).permute(0, 3, 1, 2).float() / 127.5 - 1
        x = (x - torch.tensor([-0.030, -0.088, -0.188])[None, :, None, None]) / torch.tensor(
            [0.458, 0.448, 0.450]
        )[None, :, None, None]
        score = 0.0
        ends = (1, 4, 7, 9, 10, 11, 12)
        for i, layer in enumerate(net.features):
            x = layer(x)
            if i in ends:
                h = x / (x.square().sum(1, keepdim=True).sqrt() + 1e-10)
                weights = coeff[f"lin{ends.index(i)}.model.1.weight"]
                score += torch.nn.functional.conv2d((h[:1] - h[1:]).square(), weights).mean().item()
        return round(score, 6)

    paths = sorted(folder.glob("*/*/pair0.npy"))
    if not paths:
        raise ValueError("No aligned pairs")
    for path in paths:
        pairs = sorted(path.parent.glob("pair*.npy"))
        scores = [distance(np.load(p)) for p in pairs]
        if path == paths[0]:
            assert distance(np.repeat(np.load(path)[:1], 2, axis=0)) == 0.0
        print(path.parent, scores, flush=True)
        (path.parent / "lpips.json").write_text(json.dumps(scores, allow_nan=False))


if __name__ == "__main__":
    run(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "outputs/quality")
