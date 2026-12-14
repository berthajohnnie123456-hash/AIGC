import asyncio
import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from agent.api import create_app
from configs import Settings
from modules.builder.gateway import MODEL, Gateway, token
from modules.builder.providers import GenerationError


@pytest.fixture()
def key(tmp_path):
    file = tmp_path / "test.key"
    file.write_text("Authorization: placeholder-test-only\n", encoding="utf-8-sig")
    return file


def test_gateway_flow(tmp_path, key):
    events = []
    app = create_app(Settings(output=tmp_path))

    def reply(req):
        events.append(req.url.path)
        if req.url.host == "oss.aliyuncs.com":
            assert "authorization" not in req.headers
            return httpx.Response(200, content=(tmp_path / "demo/iter_1/model.glb").read_bytes())
        assert req.url.host == "47.120.44.134"
        assert req.headers["authorization"] == "placeholder-test-only"
        if req.url.path == "/upload":
            assert MODEL.encode() in req.content and b"\x89PNG" in req.content
            return httpx.Response(
                200, json={"success": True, "url": "https://oss.aliyuncs.com/reference.png"}
            )
        if req.url.path == "/tripo3d/generate":
            assert json.loads(req.content) == {
                "model": MODEL,
                "faceCount": 500000,
                "imageUrl": "https://oss.aliyuncs.com/reference.png",
                "enableTexture": True,
                "textureOptions": {"texRes": "2K", "removeLighting": False},
            }
            return httpx.Response(200, json={"creationsId": "id-123", "model": MODEL})
        assert req.url.path == "/tripo3d/query/id-123"
        return httpx.Response(
            200,
            json={
                "status": "success",
                "result": [
                    {
                        "intermediate_outputs": {
                            "geometry": {"glb_url": "https://oss.aliyuncs.com/white.glb"}
                        },
                        "urlResult": {
                            "textureGlb": "https://oss.aliyuncs.com/final.glb?signature=hidden"
                        },
                    }
                ],
            },
        )

    app.state.jobs.gateway = Gateway(Settings(), key, httpx.MockTransport(reply))
    with TestClient(app) as client:
        endpoint = "/api/runs?mode=gateway"
        assert client.post(endpoint, headers={"X-Forma-Cloud": "confirm-tripo"}).status_code == 403
        assert not events
        res = client.post(endpoint, headers={"X-Forma-Cloud": "confirm-gateway"})
        run = client.get("/api/runs/" + res.json()["id"]).json()
        assert run["status"] == "generated" and run["task_id"] == "id-123"
        assert events == ["/upload", "/tripo3d/generate", "/tripo3d/query/id-123", "/final.glb"]
        for data in (
            (tmp_path / "runs.sqlite3").read_bytes(),
            (tmp_path / run["id"] / "manifest.json").read_bytes(),
            json.dumps(run).encode(),
        ):
            assert b"placeholder-test-only" not in data and b"signature=hidden" not in data


def test_ambiguous_creation_is_not_retried(key, tmp_path):
    events = []

    def respond(req):
        events.append(req.url.path)
        if req.url.path == "/upload":
            return httpx.Response(200, json={"url": "https://oss.aliyuncs.com/a.png"})
        raise httpx.ReadTimeout("fixture", request=req)

    service = Gateway(Settings(), key, httpx.MockTransport(respond))
    image = tmp_path / "input.png"
    image.write_bytes(b"fixture")
    with pytest.raises(GenerationError):
        asyncio.run(service.generate(image, tmp_path / "result", events.append))
    assert events == ["/upload", "/tripo3d/generate"]


def test_resume_queries_only(key, tmp_path):
    paths = []

    def respond(req):
        paths.append(req.url.path)
        return httpx.Response(200, json={"status": "failed"})

    service = Gateway(Settings(), key, httpx.MockTransport(respond))
    with pytest.raises(GenerationError):
        asyncio.run(
            service.generate(Path("unused"), tmp_path / "result", paths.append, "previous-id")
        )
    assert paths == ["/tripo3d/query/previous-id"]


def test_key_format(key):
    assert token(key) == "placeholder-test-only"
    for bad in ("token: tsk_wrong_issuer", "value\nnext", ""):
        key.write_text(bad)
        assert token(key) == ""


def test_numeric_response_prefers_nested_texture():
    from modules.builder.gateway import completed_assets

    white = "https://tts.cos.ap-guangzhou.myqcloud.com/plain.glb"
    texture = "https://tts.cos.ap-guangzhou.myqcloud.com/color.glb"
    geo = {"glbUrl": white, "texturePaintingRsp": {"glbUrl": texture}}
    body = {"status": 1, "modelInfo": {"geometryGenerationRsp": geo, "errorCode": 0}}
    assert completed_assets(body) is None
    body["status"] = 2
    assert completed_assets(body) == [texture]
    del geo["texturePaintingRsp"]
    with pytest.raises(GenerationError):
        completed_assets(body)
