"""Local contracts only: no Codex traffic or actual GPU work."""

import json
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from agent import viewsets as v
from agent.api import create_app
from agent.codex_images import VisionError, parse
from configs import Settings
from inference.view_schedule import condition_order


def test_real_views_anchor_each_stage():
    for n in range(2, 7):
        for count in range(1, n):
            poses = [{"origin": "source" if i < count else "generated"} for i in range(n)]
            for steps in (12, 25, 30, 32):
                order = condition_order(poses, steps)
                assert len(order) == steps and set(order) == set(range(n))
                assert order[0] == 0 and order[-1] < count
                assert sum(i >= count for i in order) == n - count
    assert condition_order([{"origin": "source"}] * 2, 25) == [0, 1]


LOCAL = {"X-Forma-Views": "local"}
CODEX = {"X-Forma-Views": "confirm-codex"}


def png(width=288, height=192, color="orange"):
    data = BytesIO()
    Image.new("RGB", (width, height), color).save(data, "PNG")
    return data.getvalue()


def test_panel_order_and_reuse(tmp_path, monkeypatch):
    file = tmp_path / "top.png"
    file.write_bytes(png(100, 200))
    other = tmp_path / "other.png"
    other.write_bytes(png(120, 130, "red"))
    meta = dict(
        category="building",
        identity="立面",
        uncertain="背面",
        panels=[
            dict(file=0, angle="fr", box=[0, 500, 1000, 1000]),
            dict(file=0, angle="front", box=[0, 0, 1000, 500]),
            dict(file=1, angle="right", box=[0, 0, 1000, 1000]),
            dict(file=0, angle="right", box=[0, 0, 1000, 500]),
        ],
    )

    def complete(folder, pics, codes):
        assert codes == ["back", "left", "roof"] and len(pics) == 3
        return [Image.new("RGB", (96, 96), "red") for _ in codes]

    monkeypatch.setattr(v, "synth", complete)
    v.assemble(tmp_path, [file, other], "auto", meta)
    state = json.loads((tmp_path / "state.json").read_text(encoding="utf8"))
    assert [x["angle"] for x in state["views"]] == v.ORDERS["building"].split()
    assert state["views"][1]["box"] == [0, 100, 100, 200]
    assert state["views"][2]["source"] == 1 and state["views"][-1]["warnings"]
    assert file.read_bytes() == png(100, 200)


def test_six_originals_and_invalid_crop(tmp_path, monkeypatch):
    file = tmp_path / "sheet.png"
    file.write_bytes(png(600, 100))
    meta = dict(
        category="general",
        identity="产品",
        uncertain="",
        panels=[
            dict(file=0, angle=a, box=[i * 165, 0, (i + 1) * 165, 1000])
            for i, a in enumerate(v.ORDERS["general"].split())
        ],
    )
    monkeypatch.setattr(v, "synth", lambda *args: pytest.fail("should not call generation"))
    v.assemble(tmp_path, [file], "auto", meta)
    assert len(list(tmp_path.glob("[0-5].png"))) == 6
    meta["panels"][0]["box"][0] = -1
    with pytest.raises(VisionError):
        v.split([file], meta, "auto")
    with pytest.raises(VisionError):
        parse("untrusted", True, "../")
    with pytest.raises(VisionError):
        parse("invalid", False, "")


def test_viewset_api_and_confirm(tmp_path, monkeypatch):
    app = create_app(Settings(_env_file=None, output=tmp_path))
    monkeypatch.setattr(app.state.jobs, "process", lambda run: None)
    monkeypatch.setattr(v.cli, "call", lambda *a: pytest.fail("no CLI"))
    with TestClient(app) as client:
        files = {"files": ("photo.png", png())}
        url = "/api/viewsets"
        assert client.post(url + "?mode=codex", files=files).status_code == 403
        assert (
            client.post(
                url + "?mode=codex", files=files, headers={**CODEX, "Origin": "https://bad.invalid"}
            ).status_code
            == 403
        )
        res = client.post(url + "?mode=board&category=building", files=files, headers=LOCAL)
        assert res.status_code == 201
        uid = res.json()["id"]
        base = url + "/" + uid
        assert client.get(base).json()["status"] == "ready"
        assert client.get(base + "/0.png").content.startswith(b"\x89PNG")
        assert client.get(base + "/6.png").status_code == 404
        assert client.post(base + "/build?include=012").status_code == 403
        assert client.post(url + "?mode=regen&parent=" + uid, headers=LOCAL).status_code == 403
        res = client.post(url + "?mode=replace&index=1&parent=" + uid, files=files, headers=LOCAL)
        updated = client.get(url + "/" + res.json()["id"]).json()
        assert updated["parent"] == uid and updated["views"][1]["origin"] == "replacement"
        assert client.get(base).json()["views"][1]["origin"] == "manual"
        for s in ["", "00", "7", "-1"]:
            assert (
                client.post(
                    base + "/build?include=" + s, headers={"X-Forma-Views": "confirm-build"}
                ).status_code
                == 400
            )
        res = client.post(base + "/build?include=02345", headers={"X-Forma-Views": "confirm-build"})
        assert res.json()["studio"]["selected"] == [0, 2, 3, 4, 5]


def test_generated_path_is_not_model_text(tmp_path, monkeypatch):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path))
    session = "abcd1234-abcd-1234-ffff-0123456789ab"
    folder = tmp_path / "generated_images" / session
    folder.mkdir(parents=True)
    (folder / "result.png").write_bytes(png())
    assert parse("C:/other.png", True, session).size == (288, 192)
    assert parse('json {"category":"building"}', False, session)["category"] == "building"
