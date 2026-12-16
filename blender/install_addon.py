"""Install exactly this project's add-on with Blender's bundled Python."""

import importlib
from pathlib import Path
from zipfile import ZipFile

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parents[1]
assert bpy.app.version >= (5, 3, 0)
addons = Path(bpy.utils.user_resource("SCRIPTS", path="addons", create=True))
target = addons / "forma_agent"
if target.is_symlink():
    raise RuntimeError("Refusing to install through a link")
with ZipFile(ROOT / "outputs/blender/forma_agent.zip") as archive:
    parts = {
        n: archive.read("forma_agent/" + n) for n in ("__init__.py", "intent.py", "transport.py")
    }
if target.exists():
    if any(
        not (target / n).is_file() or (target / n).read_bytes() != data for n, data in parts.items()
    ):
        raise RuntimeError("Existing different Forma Agent installation preserved")
else:
    target.mkdir()
    for name, data in parts.items():
        with (target / name).open("xb") as f:
            f.write(data)
bpy.utils.refresh_script_paths()
importlib.invalidate_caches()
addon_utils.modules_refresh()
mod = addon_utils.enable("forma_agent", default_set=True, persistent=True)
assert mod and Path(mod.__file__).resolve().parent == target.resolve()
assert hasattr(bpy.types.Scene, "forma")
assert "FINISHED" in bpy.ops.wm.save_userpref()
print("FORMA_INSTALLED", bpy.app.version_string, target)
