"""Code-modelling contracts. Never submit images to the account during CI."""

import json
from io import BytesIO
from types import SimpleNamespace

import pytest
import trimesh
from fastapi.testclient import TestClient
from PIL import Image

from agent import code_model
from agent.api import create_app
from configs import Settings
from modules.builder.providers import GenerationError


def plan():
    return {
        "title": "Demo",
        "assumptions": "Back inferred",
        "materials": {"oak": ["#a28159", 0, 0.6, "wood"]},
        "parts": [["box", "Body", "oak", [0, 1, 0], [1, 2, 1], [0, 0, 0]]],
    }


def test_validate_program():
    assert code_model.validate_plan(plan()) == plan()
    for key, value in [
        (0, "eval"),
        (2, "unknown"),
        (3, [0, 0, float("nan")]),
        (4, [1, 0, 1]),
        (5, [0, 0, 4000]),
    ]:
        doc = plan()
        doc["parts"][0][key] = value
        with pytest.raises(ValueError):
            code_model.validate_plan(doc)
    for repeat in ([37, 1, 0, 0], [4, 0, 0, 0], [False, 1, 2, 3]):
        doc = plan()
        doc["parts"][0].append(repeat)
        with pytest.raises(ValueError):
            code_model.validate_plan(doc)
    with pytest.raises(ValueError):
        code_model.validate_plan(dict(plan(), script="untrusted"))


def test_bad_geometry_never_converts(tmp_path, monkeypatch):
    monkeypatch.setattr(code_model, "tools", lambda: ("node", "blender"))
    calls = []

    def stage(cmd, **kwargs):
        calls.append(cmd)
        if len(calls) == 2:
            (tmp_path / "code/geometry.json").write_text('{"passed": false}')
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(code_model.subprocess, "run", stage)
    with pytest.raises(GenerationError, match="禁止转译"):
        code_model.generate_code(
            SimpleNamespace(), tmp_path, tmp_path / "model.glb", lambda _: None, plan()
        )
    assert len(calls) == 2 and not (tmp_path / "code/model.blend").exists()


def test_api_consent_and_replay(tmp_path, monkeypatch):
    app = create_app(Settings(output=tmp_path, _env_file=None))
    submitted = []

    def compile_code(run, folder, pending, save, program=None):
        submitted.append(program)
        out = folder / "code"
        out.mkdir()
        (out / "model.mjs").write_text("sample")
        (out / "model.blend").write_bytes(b"test")
        if program is None:
            raise GenerationError("UV 检查未通过")
        pending.write_bytes(trimesh.creation.box().export(file_type="glb"))
        return dict(model="test")

    monkeypatch.setattr("agent.jobs.generate_code", compile_code)
    with TestClient(app) as client:
        buf = BytesIO()
        Image.new("RGB", (80, 80), "green").save(buf, "PNG")
        files = {"file": ("image.png", buf.getvalue())}
        url = "/api/runs?mode=codex"
        headers = {"X-Forma-Cloud": "confirm-codex"}
        assert client.post(url, files=files).status_code == 403
        assert client.post(url, headers=headers).status_code == 400
        assert not submitted
        r = client.post(url, files=files, headers=headers)
        base = "/api/runs/" + r.json()["id"]
        assert client.get(base).json()["status"] == "failed"
        assert client.get(base + "/code/model.blend").status_code == 409
        assert client.get(base + "/code/model.mjs").status_code == 200
        assert client.get(base + "/code/build.log").status_code == 404
        files["program"] = ("p.json", json.dumps(plan()))
        headers = {"X-Forma-Code": "local"}
        assert client.post("/api/code/rebuild", files=files).status_code == 403
        r = client.post("/api/code/rebuild", files=files, headers=headers)
        base = "/api/runs/" + r.json()["id"]
        assert client.get(base).json()["status"] == "generated"
        assert client.get(base + "/code/model.blend").content == b"test"
        assert submitted == [None, plan()]
        files["program"] = ("p.json", "{}")
        assert client.post("/api/code/rebuild", files=files, headers=headers).status_code == 400
