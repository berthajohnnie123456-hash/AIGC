import json
import sys

from inputs import OUT, ROOT, SOURCES
from render import evaluate


def available(name):
    for typ, key in SOURCES.get(name, {}).items():
        yield typ, ROOT / "outputs" / key / "iter_1/model.glb"
    for path in sorted((OUT / name).glob("c*/raw.glb")):
        yield path.parent.name, path
    if (OUT / name / "final.glb").exists():
        yield "final", OUT / name / "final.glb"


if __name__ == "__main__":
    for name in [sys.argv[1]] if len(sys.argv) > 1 else SOURCES:
        for label, path in available(name):
            if len(sys.argv) > 2 and label != sys.argv[2]:
                continue
            dst = OUT / name / label
            report = dst / "evaluation.json"
            if report.exists() and (dst / "pose-v3").exists():
                continue
            rows = evaluate(path, sorted((OUT / name).glob("view*.png")), dst)
            report.write_text(json.dumps(rows, indent=2))
            (dst / "pose-v3").touch()
            print(name, label, rows, flush=True)
