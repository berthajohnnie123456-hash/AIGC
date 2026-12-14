from io import BytesIO

import pytest
import trimesh
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import ValidationError

from agent.api import create_app
from agent.graph import Adapters, pipeline
from agent.state import Analysis, Report
from configs import Settings


def png():
    out = BytesIO()
    Image.new("RGB", (32, 24), "orange").save(out, format="PNG")
    return out.getvalue()


def test_local_flow(tmp_path):
    app = create_app(Settings(output=tmp_path, max_mb=1))
    with TestClient(app) as client:
        assert client.get("/api/health").json()["mode"] == "trellis"
        assert client.get("/api/runs").json() == []
        assert client.get("/api/runs/demo").json()["status"] == "passed"
        for data, code in [(b"not an image", 400), (b"A" * 1048577, 413)]:
            assert client.post("/api/runs", files={"file": ("bad.jpg", data)}).status_code == code
        response = client.post("/api/runs", files={"file": ("test.png", png())})
        assert response.status_code == 201
        run = response.json()
        path = "/api/runs/" + run["id"]
        assert run["review"] == "pending" and run["status"] == "passed"
        assert [x["passed"] for x in run["rounds"]] == [False, True]
        assert run["rounds"][1]["revision_action"]
        assert client.get(path + "/input.png").content.startswith(b"\x89PNG")
        models = []
        for item in run["rounds"]:
            glb = client.get(path + "/" + item["model_path"]).content
            models.append(glb)
            scene = trimesh.load_scene(BytesIO(glb), file_type="glb", process=False)
            assert max(scene.extents) == pytest.approx(2)
            assert scene.bounds[0, 1] == pytest.approx(0)
        assert models[0] != models[1]
        assert client.get(path + "/iter_9/model.glb").status_code == 404
        assert client.get("/api/runs/unknown").status_code == 404
        assert (tmp_path / run["id"] / "manifest.json").exists()
    with TestClient(app) as client:
        assert client.get("/api/runs").json() == [run]


@pytest.mark.parametrize(
    ("rounds", "manual", "score", "expected", "count"),
    [
        (1, "", 0.75, "passed", 1),
        (1, "", 0.74, "limit", 1),
        (5, "", 0.5, "stalled", 3),
        (5, "reviewed", 0.5, "manual", 1),
    ],
)
def test_routes(tmp_path, rounds, manual, score, expected, count):
    image = tmp_path / "input.png"
    image.write_bytes(png())

    def compare(*args):
        return Report(iou=score, ssim=0.70, lpips=0.30, physics="mock_pass")

    flow = pipeline(
        Settings(max_rounds=rounds), Adapters(build=lambda *args: None, compare=compare)
    )
    result = flow.invoke({"image_path": image, "manual_reason": manual})
    assert result["status"] == expected
    assert result["iteration"] == count


def test_failed(tmp_path):
    def fail(*args):
        raise TimeoutError()

    with TestClient(create_app(Settings(output=tmp_path), Adapters(build=fail))) as client:
        assert client.post("/api/runs").json()["status"] == "failed"


def test_contract():
    with pytest.raises(ValidationError):
        Analysis.model_validate({})
    with pytest.raises(ValidationError):
        Report(iou=float("nan"), ssim=1, lpips=0, physics="mock_pass")
