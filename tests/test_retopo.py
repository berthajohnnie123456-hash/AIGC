"""Contract checks for the local version graph and optional Codex advice."""

import shutil
from io import BytesIO
from pathlib import Path

import pytest
import trimesh
from fastapi.testclient import TestClient
from PIL import Image

from agent import retopo
from agent.api import create_app
from configs import Settings

POLY = [[0.1, 0.1], [0.3, 0.1], [0.3, 0.4], [0.1, 0.4]]
ADVICE = dict(action="rewire", strength="balanced", rounds=3, region=0, reason="保留剪影")
PLAN = dict(**ADVICE, view=0, polygon=POLY)
LOCAL = {"X-Forma-Patch": "local"}
CLOUD = {"X-Forma-Patch": "confirm-codex"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    def generate(run, folder, pending, save, url):
        pending.write_bytes(trimesh.creation.box().export(file_type="glb"))
        return {}

    def worker(dest, job):
        shutil.copyfile(job["source"], dest / "model.glb")
        return dict(
            views=[dict(origin="source", regions=[dict(polygon=POLY)])],
            accepted=True,
            stats={},
            issues=[],
            edit=None,
        )

    monkeypatch.setattr(retopo, "worker", worker)
    monkeypatch.setattr(retopo, "tools", lambda: ("node", "blender"))
    monkeypatch.setattr("agent.jobs.generate_stages", generate)
    app = create_app(Settings(output=tmp_path, _env_file=None))
    with TestClient(app) as c:
        image = BytesIO()
        Image.new("RGB", (256, 256), "blue").save(image, "PNG")
        r = c.post("/api/studio?auto_repair=false", files={"file": ("a.png", image.getvalue())})
        url = "/api/runs/" + r.json()["id"] + "/retopo/1"
        assert c.post(url, json=dict(op="prepare", revision=0), headers=LOCAL).status_code == 200
        yield c, url


def change(c, url, op, headers=LOCAL, **args):
    return c.post(
        url, json=dict(op=op, revision=c.get(url).json()["revision"], **args), headers=headers
    )


def test_version_graph(client):
    c, url = client
    assert change(c, url, "apply", plan=PLAN).status_code == 200
    assert c.get(url).json()["head"] == 3
    assert change(c, url, "restore", target=0).json()["head"] == 0
    assert c.get(url + "/3/model.glb").status_code == 200
    assert c.get(url + "/3/job.json").status_code == 404
    assert (
        c.post(url, json=dict(op="apply", revision=0, plan=PLAN), headers=LOCAL).status_code == 409
    )
    change(c, url, "apply", plan=dict(PLAN, rounds=1))
    assert c.get(url).json()["versions"][4]["parent"] == 0
    for override in (dict(rounds=4), dict(polygon=[[2, 0]] * 3), dict(view=7), dict(script="code")):
        assert change(c, url, "apply", plan=dict(PLAN, **override)).status_code == 422
    assert change(c, url, "apply", plan=PLAN, headers={}).status_code == 403


def test_chat_is_advice_only(client, monkeypatch):
    c, url = client
    calls = []

    def codex(root, pictures, prompt):
        calls.append([Path(p).name for p in pictures])
        return ADVICE

    monkeypatch.setattr(retopo.codex_images, "call", codex)
    assert change(c, url, "chat", text="窗框").status_code == 403
    assert calls == []
    poly = [[0.4, 0.4], [0.41, 0.4], [0.4, 0.5]]
    change(c, url, "chat", CLOUD, text="窗框", polygon=poly)
    state = c.get(url).json()
    assert state["head"] == 0 and state["dialog"][0]["plan"]["polygon"] == poly
    assert calls == [["0-ref.png", "0-render.png", "0-heat.png", "0-risk.png"]]
    monkeypatch.setattr(retopo.codex_images, "call", lambda *args: dict(ADVICE, script="x"))
    change(c, url, "chat", CLOUD, text="a")
    assert len(c.get(url).json()["dialog"]) == 1


def test_rejection_and_timeout(client, monkeypatch):
    c, url = client
    monkeypatch.setattr(retopo, "worker", lambda *a: dict(accepted=False, issues=["thin"]))
    change(c, url, "apply", plan=PLAN)
    assert c.get(url).json()["head"] == 0 and len(c.get(url).json()["versions"]) == 2
    assert change(c, url, "restore", target=1).status_code == 409
    assert c.get(url + "/1/model.glb").status_code == 409

    def fail(*args):
        raise TimeoutError()

    monkeypatch.setattr(retopo, "worker", fail)
    change(c, url, "apply", plan=PLAN)
    assert not c.get(url).json()["busy"]
    assert change(c, url, "restore", target=0).status_code == 200
