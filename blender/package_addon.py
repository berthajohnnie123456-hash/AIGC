"""Build a deterministic legacy add-on ZIP without caches, jobs or keys."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
ADDON = ROOT / "blender/forma_agent"
DEST = ROOT / "outputs/blender/forma_agent.zip"
FILES = ("__init__.py", "transport.py", "intent.py")


def build():
    DEST.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(DEST, "w") as z:
        for name in FILES:
            info = ZipInfo("forma_agent/" + name)
            info.compress_type = ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, (ADDON / name).read_bytes())
    with ZipFile(DEST) as z:
        assert z.testzip() is None
    print(DEST)


if __name__ == "__main__":
    build()
