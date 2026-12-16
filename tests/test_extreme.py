"""Verify the extreme sampler logic without GPU, network or credentials."""

from io import BytesIO

import numpy as np
import pytest
import trimesh
from fastapi.testclient import TestClient
from PIL import Image

from agent.api import create_app
from configs import Settings
from inference.extreme import evidence, fit_grid, guided, schedule, score_grid
from inference.view_schedule import condition_order


def test_views_and_condition_gain():
    poses = [{"origin": v} for v in ["source", "source", "generated", "generated"]]
    assert evidence(poses, 4) == ([0, 1], [2, 3])
    assert evidence(poses[2:], 2) == ([0, 1], [])
    with pytest.raises(ValueError):
        evidence(poses, 3)
    anchor = schedule(poses, 4, 32, 0, "slat", 4)
    assert [r[0] for r in anchor] == [0, 1] * 16
    assert all(r[1] is None for r in anchor)
    ss = schedule(poses, 4, 34, 1, "ss", 5.5)
    slat = schedule(poses, 4, 36, 1, "slat", 5.5)
    for rows, weight in [(ss, 0.15), (slat, 0.10)]:
        assert all(r[0] in [0, 1] for r in rows)
        assert [r[1] for r in rows if r[1] is not None] == [2, 3]
        assert max(r[2] for r in rows) == weight
        assert rows[0][-1] > rows[14][-1] > rows[-1][-1] == 0
    assert set(condition_order(poses, 25)) == {0, 1, 2, 3}


def test_guidance_is_scoped():
    class Sampler:
        def _inference_model(self, model, x_t, t, cond, neg_cond, cfg_strength, cfg_interval):
            return cond * cfg_strength

    sampler = Sampler()
    original = sampler._inference_model
    with guided(sampler, [[0, 1, 0.1, 4]]):
        out = sampler._inference_model(None, None, 1, np.array([1.0, 3.0]), 0, 2, (0, 1))
        assert out[0] == pytest.approx(4.8)
    assert sampler._inference_model == original
    with pytest.raises(ValueError), guided(sampler, [[0, None, 0, 1]]):
        pass
    assert sampler._inference_model == original


def test_grid_and_silhouette():
    def coords(shape):
        data = np.indices(shape).reshape(3, -1).T
        return np.column_stack([np.zeros(len(data), int), data])

    cells = coords((64, 64, 12))
    compact, res = fit_grid(cells)
    assert res < 64 and len(compact) <= 33000
    assert np.ptp(compact[:, 1]) >= res - 1
    ref = np.zeros((64, 64), bool)
    ref[2:62, 2:62] = True
    a = score_grid(coords((16, 16, 16)), [ref], [0])
    b = score_grid(coords((16, 16, 4)), [ref], [0])
    assert a["score"] > b["score"]
    with pytest.raises(ValueError):
        score_grid(coords((16, 16, 1)), [ref], [0])
    with pytest.raises(ValueError):
        fit_grid(np.empty((0, 4)))


def test_extreme_profile_for_studio_and_viewsets(tmp_path, monkeypatch):
    seen = []

    def mock_generate(run, folder, pending, save, url):
        seen.append((run.studio.profile, run.studio.selected))
        pending.write_bytes(trimesh.creation.box().export(file_type="glb"))
        return dict(winner="c2", steps="34/36", peak_mib=5000)

    monkeypatch.setattr("agent.jobs.generate_stages", mock_generate)
    app = create_app(Settings(output=tmp_path, _env_file=None))
    with TestClient(app) as client:
        image = BytesIO()
        Image.new("RGB", (300, 200), "red").save(image, format="PNG")
        data = ("views.png", image.getvalue())
        for profile in ("quality", "fast", "ultra", "extreme"):
            r = client.post(
                "/api/studio?auto_repair=false&profile=" + profile, files={"file": data}
            )
            assert r.status_code == 201 and seen[-1] == (profile, [])
        uid = client.post(
            "/api/viewsets?mode=board", files={"files": data}, headers={"X-Forma-Views": "local"}
        ).json()["id"]
        r = client.post(
            "/api/viewsets/" + uid + "/build?include=034&profile=extreme&auto_repair=false",
            headers={"X-Forma-Views": "confirm-build"},
        )
        assert r.status_code == 201 and seen[-1] == ("extreme", [0, 3, 4])
        assert client.get("/api/runs/" + r.json()["id"]).json()["generation"]["winner"] == "c2"
