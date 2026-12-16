import hashlib
import json
from unittest.mock import AsyncMock

import pytest
import trimesh
from fastapi.testclient import TestClient

from agent.api import create_app
from agent.state import Repair
from configs import Settings


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    app = create_app(Settings(output=tmp_path, _env_file=None))
    jobs = app.state.jobs
    monkeypatch.setattr(jobs.local, "ready", lambda: True)
    cloud = AsyncMock()
    monkeypatch.setattr(jobs.cloud, "generate", cloud)
    monkeypatch.setattr(jobs.gateway, "generate", cloud)
    with TestClient(app) as client:
        yield client, jobs, tmp_path
    cloud.assert_not_called()


def box(opened=False):
    mesh = trimesh.creation.box()
    if opened:
        mesh.update_faces(list(range(10)))
    return mesh.export(file_type="glb")


def get_result(client, response):
    assert response.status_code == 201, response.text
    return client.get("/api/runs/" + response.json()["id"]).json()


def test_import_and_history(ctx):
    client, jobs, root = ctx
    data = box(True)
    result = get_result(client, client.post("/api/repairs", files={"file": ("缺口.glb", data)}))
    assert result["repair"]["state"] == "accepted", result
    assert result["repair"]["before"]["boundary"] > 0
    assert result["repair"]["after"]["closed"]
    rid = result["id"]
    url = "/api/runs/" + rid
    assert client.get(url + "/iter_1/model.glb").content == data
    assert client.get(url + "/iter_2/model.glb").content != data
    assert client.get(url + "/inspection/after/7").headers["content-type"] == "image/jpeg"
    assert client.get(url + "/inspection/after/8").status_code == 404
    assert client.get(url + "/input.png").status_code == 404
    previous = (root / rid / "manifest.json").read_bytes()
    child = get_result(client, client.post("/api/repairs?source_id=" + rid + "&iteration=2"))
    assert child["parent_id"] == rid and child["parent_iteration"] == 2
    assert child["repair"]["state"] == "clean" and len(child["rounds"]) == 1
    assert (root / rid / "manifest.json").read_bytes() == previous
    assert client.get("/api/runs").json()[0]["id"] == child["id"]


def test_trellis_repair_toggle(ctx, monkeypatch):
    client, jobs, _ = ctx
    data = box(True)

    def generate(image, out):
        out.write_bytes(data)
        return {"seconds": 1}

    monkeypatch.setattr(jobs.local, "generate", generate)
    original = get_result(client, client.post("/api/runs?mode=trellis&auto_repair=false"))
    assert original["repair"] is None and len(original["rounds"]) == 1
    repaired = get_result(client, client.post("/api/runs?mode=trellis&category=general"))
    assert repaired["repair"]["state"] == "accepted" and len(repaired["rounds"]) == 2, repaired
    assert repaired["repair"]["source_sha"] == hashlib.sha256(data).hexdigest()
    assert repaired["repair"]["category"] == "general"


def test_check_only(ctx):
    client, _, _ = ctx
    run = get_result(
        client, client.post("/api/repairs?check_only=true", files={"file": ("edge.glb", box(True))})
    )
    assert run["repair"]["state"] == "checked" and len(run["rounds"]) == 1


def test_worker_failure(ctx, monkeypatch):
    client, _, _ = ctx

    def fail(*args):
        raise RuntimeError("internal error")

    monkeypatch.setattr("agent.jobs.run_worker", fail)
    r = get_result(client, client.post("/api/repairs", files={"file": ("model.glb", box())}))
    assert r["repair"]["state"] == "failed" and r["status"] == "generated" and len(r["rounds"]) == 1
    assert "internal error" not in json.dumps(r)
    monkeypatch.setattr("agent.jobs.run_worker", lambda *a: Repair(state="reverted", reason="回退"))
    r = get_result(client, client.post("/api/repairs", files={"file": ("model.glb", box())}))
    assert r["repair"]["state"] == "reverted" and len(r["rounds"]) == 1


def test_reject_inputs(ctx):
    client, jobs, _ = ctx
    for name, data in [("bad.glb", b"not a model"), ("bad.txt", box())]:
        assert client.post("/api/repairs", files={"file": (name, data)}).status_code == 400
    assert client.post("/api/repairs?source_id=demo&iteration=0").status_code == 404
    assert client.post("/api/repairs?category=bad").status_code == 422
    assert client.post("/api/runs?mode=repair").status_code == 422
    assert client.post("/api/repairs").status_code == 400
    with jobs.lock:
        assert client.post("/api/repairs?source_id=demo").status_code == 409
