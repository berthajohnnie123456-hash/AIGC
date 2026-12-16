"""Verify the Blender protocol without contacting a provider or occupying the GPU."""

import importlib.util

import numpy as np
import pytest
import trimesh
from fastapi.testclient import TestClient

from agent.api import create_app
from agent.studio import publish
from configs import ROOT, Settings
from inference.structure_preview import publish as grid_preview


def standalone(name):
    spec = importlib.util.spec_from_file_location(
        name, ROOT / "blender/forma_agent" / (name + ".py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_occupied_cells_cull_internal_faces(tmp_path):
    cells = np.int32([[0, 3, 3, 3], [0, 4, 3, 3]])
    grid_preview(cells, tmp_path, np.eye(3))
    assert (tmp_path / "structure.ready").is_file()
    mesh = trimesh.load(tmp_path / "structure.glb", force="mesh")
    assert mesh.is_volume and len(mesh.faces) == 20
    assert mesh.bounds[0, 1] == 0 and max(mesh.extents) == 2


def test_studio_lifecycle(tmp_path, monkeypatch):
    app = create_app(Settings(output=tmp_path, _env_file=None))

    def generate(run, folder, pending, save, url):
        assert run.studio.dual and (folder / "side.png").is_file()
        for stage in ("structure", "mesh"):
            (folder / (stage + ".glb")).write_bytes(trimesh.creation.box().export(file_type="glb"))
            publish(run, folder, save)
            assert stage not in run.previews
            (folder / (stage + ".ready")).touch()
            publish(run, folder, save)
            publish(run, folder, save)
        pending.write_bytes((folder / "mesh.glb").read_bytes())
        return {"seed": run.studio.seed}

    monkeypatch.setattr("agent.jobs.generate_stages", generate)
    with TestClient(app) as client:
        file = ("image.png", (tmp_path / "camera.png").read_bytes())
        res = client.post(
            "/api/studio?auto_repair=false&seed=20", files={"file": file, "side": file}
        )
        assert res.status_code == 201
        url = "/api/runs/" + res.json()["id"]
        saved = client.get(url).json()
        assert saved["previews"] == ["structure", "mesh"] and saved["generation"]["seed"] == 20
        assert saved["status"] == "generated"
        for k in saved["previews"]:
            assert client.get(url + "/previews/" + k + ".glb").content[:4] == b"glTF"
        assert client.get(url + "/previews/invalid.glb").status_code == 422
        assert (
            client.post(
                "/api/studio", files={"file": file, "side": ("bad.png", b"bad")}
            ).status_code
            == 400
        )
        assert client.post("/api/studio?profile=unknown", files={"file": file}).status_code == 422
        assert client.get("/api/runs/demo/previews/structure.glb").status_code == 404


def test_intent():
    mod = standalone("intent")
    assert mod.resolve("修复选中模型的破面") == "repair"
    assert mod.resolve("分析当前场景") == "scene"
    assert mod.resolve("检测选中模型") == "check"
    for text in ("删除模型", "不要生成", "生成并覆盖场景", "运行脚本", "检查并修复", "上传到云端"):
        with pytest.raises(ValueError):
            mod.resolve(text)
    with pytest.raises(ValueError):
        mod.resolve("分析", "CLOUD")
    mod.register_planner("LOCAL", lambda text: "delete")
    with pytest.raises(ValueError):
        mod.resolve("检查", "LOCAL")


def test_follow_order_and_rollback(tmp_path, monkeypatch):
    client = standalone("transport")
    uid = "a" * 32

    def request(path, files=None, out=None):
        if out is not None:
            assert out.parent == tmp_path
            return
        return dict(
            id=uid,
            previews=["structure", "mesh"],
            status="generated",
            reason="回退",
            rounds=[{"iteration": 1}],
            repair=dict(state="reverted"),
        )

    monkeypatch.setattr(client, "request", request)
    items = []
    client.execute(dict(task="resume", id=uid), tmp_path, items.append)
    assert [i["stage"] for i in items if i["type"] == "stage"] == ["structure", "mesh", "v1"]
    assert items[-1]["repair"] == "reverted"
    items.clear()
    client.execute(dict(task="resume", id=uid, live=False), tmp_path, items.append)
    assert [i["stage"] for i in items if i["type"] == "stage"] == ["v1"]
    with pytest.raises(ValueError):
        client.execute(dict(task="cloud", provider="tripo"), tmp_path, items.append)
