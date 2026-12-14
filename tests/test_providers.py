from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from agent.api import create_app
from configs import Settings
from modules.builder.providers import GenerationError, validate_glb


@pytest.fixture()
def backend(tmp_path):
    app = create_app(Settings(output=tmp_path, tripo_api_key="tsk_offline_fixture"))
    with TestClient(app) as client:
        yield client, app.state.jobs, tmp_path


def test_local_never_falls_back(backend, monkeypatch):
    client, jobs, _ = backend
    monkeypatch.setattr(jobs.local, "ready", lambda: True)
    cloud = AsyncMock()
    monkeypatch.setattr(jobs.cloud, "generate", cloud)

    def fail(image, out):
        raise GenerationError("not enough memory")

    monkeypatch.setattr(jobs.local, "generate", fail)
    data = client.post("/api/runs?mode=trellis").json()
    assert data["status"] == "running"
    saved = client.get("/api/runs/" + data["id"]).json()
    assert saved["status"] == "failed" and saved["rounds"] == []
    cloud.assert_not_called()


def test_cloud_needs_manual_consent(backend, monkeypatch):
    client, jobs, _ = backend
    cloud = AsyncMock()
    monkeypatch.setattr(jobs.cloud, "generate", cloud)
    assert client.post("/api/runs?mode=tripo").status_code == 403
    assert client.post("/api/runs").json()["mode"] == "mock"
    assert "tsk_" not in client.get("/api/health").text
    cloud.assert_not_called()


def test_cloud_resume_without_resubmission(backend, monkeypatch):
    client, jobs, root = backend
    sdk = AsyncMock()
    sdk.__aenter__.return_value = sdk
    sdk.upload_file.return_value = {"file_token": "file_123"}
    sdk.image_to_model.return_value = "remote123"
    task = SimpleNamespace(
        status=SimpleNamespace(value="success"),
        output=SimpleNamespace(model_url="https://example.invalid/model.glb"),
    )
    sdk.wait_for_task.side_effect = [TimeoutError(), task]

    def download(url, out):
        out.write_bytes((root / "demo" / "iter_2" / "model.glb").read_bytes())

    sdk.download_file.side_effect = download
    monkeypatch.setattr(jobs.cloud, "download", sdk.download_file)
    monkeypatch.setattr(jobs.cloud, "client", lambda: sdk)
    consent = {"X-Forma-Cloud": "confirm-tripo"}
    run = client.post("/api/runs?mode=tripo", headers=consent).json()
    path = "/api/runs/" + run["id"]
    saved = client.get(path).json()
    assert saved["status"] == "failed" and saved["task_id"] == "remote123"
    assert client.post(path + "/resume").status_code == 403
    assert client.post(path + "/resume", headers=consent).status_code == 200
    saved = client.get(path).json()
    assert saved["status"] == "generated" and saved["rounds"][0]["compare_report"] is None
    assert saved["review"] == "pending" and len(saved["rounds"]) == 1
    sdk.upload_file.assert_awaited_once()
    sdk.image_to_model.assert_awaited_once()
    sdk.download_file.assert_awaited_once()
    assert sdk.wait_for_task.await_count == 2
    assert client.post(path + "/resume", headers=consent).status_code == 409


def test_reject_invalid_glb(tmp_path):
    path = tmp_path / "wrong.glb"
    path.write_bytes(b"<html>test</html>" * 4)
    with pytest.raises(GenerationError):
        validate_glb(path)


def test_official_tripo_sdk_wire_format(backend, monkeypatch):
    import httpx

    client, jobs, root = backend
    sdk = jobs.cloud.client()
    transport = AsyncMock()
    transport.upload_multipart.return_value = {"file_token": "file_abc"}
    transport.request.side_effect = [
        {"task_id": "task-1"},
        {
            "task_id": "task-1",
            "status": "success",
            "output": {"model_url": "https://asset.invalid/model.glb"},
        },
    ]
    sdk._http = transport
    monkeypatch.setattr(jobs.cloud, "client", lambda: sdk)
    real_http = httpx.AsyncClient

    def respond(request):
        assert "authorization" not in request.headers
        assert request.url.host == "asset.invalid"
        return httpx.Response(200, content=(root / "demo" / "iter_2" / "model.glb").read_bytes())

    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kw: real_http(transport=httpx.MockTransport(respond), **kw)
    )
    result = client.post("/api/runs?mode=tripo", headers={"X-Forma-Cloud": "confirm-tripo"})
    assert client.get("/api/runs/" + result.json()["id"]).json()["status"] == "generated"
    assert transport.upload_multipart.await_args.args[0] == "/v3/files"
    assert transport.request.await_args_list[0].args == ("POST", "/v3/generation/image-to-model")
    assert transport.request.await_args_list[0].kwargs["json_data"]["input"] == "file_abc"
    assert transport.request.await_args_list[1].args == ("GET", "/v3/tasks/task-1")
