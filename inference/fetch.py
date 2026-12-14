"""Rebuild verified TRELLIS assets, including the Gaussian color decoder."""

import concurrent.futures
import hashlib
import json
import os
import shutil
import subprocess
import zipfile
from pathlib import Path

from prepare import HOME, digest, prepare

SOURCE = {
    "trellis.zip": (
        "microsoft/TRELLIS",
        "193e0502b5cb3eb5997ec457d5340e95d09b158e",
        "TRELLIS-main",
    ),
    "flex.zip": (
        "MaxtirError/FlexiCubes",
        "815e075a2a400d06c48d94c347674344ed6ae5c5",
        "FlexiCubes-main",
    ),
    "dino.zip": (
        "facebookresearch/dinov2",
        "7764ea0f912e53c92e82eb78a2a1631e92725fc8",
        "dinov2-main",
    ),
}
HASHES = json.loads(Path(__file__).with_name("sha256.json").read_text())
TREES = Path(__file__).with_name("source-trees.json")
MIRROR = os.getenv("HF_ENDPOINT", "https://huggingface.co").rstrip("/")


def content_hash(path):
    # GitHub embeds the branch or commit name in the zip root. Pin relative files.
    h = hashlib.sha256()
    with zipfile.ZipFile(path) as archive:
        for name in sorted(archive.namelist()):
            if not name.endswith("/"):
                h.update(name.split("/", 1)[1].encode() + b"\0")
                h.update(hashlib.sha256(archive.read(name)).digest())
    return h.hexdigest()


def url(name):
    if name in SOURCE:
        repo, commit, _ = SOURCE[name]
        return f"https://codeload.github.com/{repo}/zip/{commit}"
    if name == "uv.zip":
        return "https://files.pythonhosted.org/packages/31/91/1042d0966a30e937df500daed63e1f61018714406ce4023c8a6e6d2dcf7c/uv-0.9.18-py3-none-manylinux_2_17_x86_64.manylinux2014_x86_64.whl"
    if name.endswith(".onnx"):
        return MIRROR + "/f5aiteam/rembg/resolve/main/u2net.onnx"
    if name.endswith(".pth"):
        return "https://dl.fbaipublicfiles.com/dinov2/dinov2_vitl14/dinov2_vitl14_reg4_pretrain.pth"
    return (
        MIRROR
        + "/microsoft/TRELLIS-image-large/resolve/25e0d31ffbebe4b5a97464dd851910efc3002d96/"
        + name.removeprefix("weights/")
    )


def fetch(name):
    path = HOME / name
    path.parent.mkdir(parents=True, exist_ok=True)
    target = path
    if not path.exists():
        target = path.with_suffix(path.suffix + ".part")
        subprocess.run(
            [
                "curl",
                "-fLSs",
                "--connect-timeout",
                "15",
                "--retry",
                "3",
                "--max-time",
                "3600",
                "-C",
                "-",
                url(name),
                "-o",
                str(target),
            ],
            check=True,
        )
    expected = HASHES[name]
    if name in SOURCE:
        if content_hash(target) != json.loads(TREES.read_text())[name]:
            raise ValueError("Source tree verification failed: " + name)
    elif digest(target) != expected:
        raise ValueError("SHA256 mismatch: " + name)
    if target != path:
        target.replace(path)
    print("Verified", name, flush=True)


def unpack():
    for name, (_, _, root) in SOURCE.items():
        with zipfile.ZipFile(HOME / name) as archive:
            for info in archive.infolist():
                if info.is_dir():
                    continue
                target = HOME / root / info.filename.split("/", 1)[1]
                target.parent.mkdir(parents=True, exist_ok=True)
                raw = archive.read(info)
                if not target.is_file() or target.read_bytes() != raw:
                    target.write_bytes(raw)
    with zipfile.ZipFile(HOME / "uv.zip") as archive:
        script = next(n for n in archive.namelist() if n.endswith("/scripts/uv"))
        if not (HOME / "uv").is_file() or (HOME / "uv").read_bytes() != archive.read(script):
            with archive.open(script) as src, (HOME / "uv").open("wb") as out:
                shutil.copyfileobj(src, out)
            (HOME / "uv").chmod(0o755)


if __name__ == "__main__":
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        list(pool.map(fetch, HASHES))
    unpack()
    prepare()
