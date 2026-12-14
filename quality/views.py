"""Capture comparison evidence for an existing GLB. No inference."""

import hashlib
import json
import sys
from io import BytesIO

from eval_batch import available
from geometry import inspect_mesh
from inputs import OUT
from render import BG, Image, Model, metrics, np, reference


def capture(name, label):
    path = dict(available(name))[label]
    dst = OUT / name / label
    dst.mkdir(exist_ok=True)
    views = sorted((OUT / name).glob("view*.png"))
    m = Model(path)
    records = []
    if label == "final":
        poses = json.loads((OUT / name / "bake.json").read_text())["angles"]
    else:
        poses = [row["angles"] for row in json.loads((dst / "evaluation.json").read_text())]
    for i, view in enumerate(views):
        a = poses[i]
        ref = reference(view, 384)
        pred = m.render(a, 384)
        np.save(
            dst / f"pair{i}.npy",
            np.stack([np.where(mask[:, :, None], rgb, BG) for rgb, mask in (ref, pred)]),
        )
        rec = dict(angles=a, **metrics(ref, pred))
        records.append(rec)
        for key in ("color", "clay"):
            im, _ = m.render(a, 576, light=True, clay=key == "clay")
            Image.fromarray(im).save(dst / f"{key}{i}.jpg", quality=95)
        raw, msk = reference(view, 576)
        Image.fromarray(np.where(msk[:, :, None], raw, BG)).save(
            OUT / name / f"ref{i}.jpg", quality=96
        )
    (dst / "evaluation.json").write_text(json.dumps(records, indent=2))
    print(name, label, records, flush=True)
    # Use a common 10 degree pitch, relative to each model's fitted azimuth.
    for j in range(8):
        rgb, _ = m.render([poses[0][0] + 45 * j, 10], 410, light=True)
        buffer = BytesIO()
        Image.fromarray(rgb).save(buffer, format="JPEG", quality=92)
        (dst / f"spin{j}.jpg").write_bytes(buffer.getvalue())
    facts = inspect_mesh(path)
    facts["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    (dst / "geometry.json").write_text(json.dumps(facts, indent=2))
    print(facts, flush=True)
    if label == "final":
        (dst / "pose-v3").touch()


if __name__ == "__main__":
    capture(sys.argv[1], sys.argv[2])
