"""One explicit request per generation. No automatic failover or paid resubmission."""

import asyncio
import json
import os
import struct
from collections.abc import Callable
from pathlib import Path

import httpx

from configs import Settings


class GenerationError(Exception):
    """Only user-safe messages belong here."""


def validate_glb(path: Path):
    if not path.is_file() or not 32 <= path.stat().st_size <= 512 * 1024 * 1024:
        raise GenerationError("模型文件缺失或大小异常")
    with path.open("rb") as stream:
        magic, version, size, length, kind = struct.unpack("<4sIII4s", stream.read(20))
        if (
            magic != b"glTF"
            or version != 2
            or size != path.stat().st_size
            or kind != b"JSON"
            or length > min(size - 20, 32 * 1024 * 1024)
        ):
            raise GenerationError("返回文件不是有效的 GLB 2.0")
        try:
            data = json.loads(stream.read(length))
        except ValueError as exc:
            raise GenerationError("GLB 描述不可解析") from exc
        if not data.get("meshes") or not data.get("buffers"):
            raise GenerationError("返回模型没有可用网格")
        for item in data.get("images", []) + data["buffers"]:
            if item.get("uri") and not item["uri"].startswith("data:"):
                raise GenerationError("模型包含外部资源，请使用自包含 GLB")


class Trellis:
    def __init__(self, cfg: Settings):
        self.cfg = cfg
        self.url = f"http://127.0.0.1:{cfg.trellis_port}"

    def ready(self):
        try:
            with httpx.Client(timeout=2, trust_env=False) as client:
                result = client.get(self.url + "/health")
                obj = result.json()
                return (
                    result.is_success
                    and obj.get("model") == "microsoft/TRELLIS-image-large"
                    and obj.get("cuda") is True
                )
        except (httpx.HTTPError, ValueError, AttributeError):
            return False

    def generate(self, image: Path, out: Path):
        params = {"steps": self.cfg.trellis_steps, "seed": self.cfg.trellis_seed}
        try:
            with httpx.Client(
                trust_env=False, timeout=httpx.Timeout(self.cfg.timeout_s, connect=4)
            ) as client:
                res = client.post(
                    self.url + "/generate",
                    params=params,
                    content=image.read_bytes(),
                    headers={"Content-Type": "image/png"},
                )
                if not res.is_success:
                    errors = {
                        409: "GPU 正忙，请等待上一任务结束",
                        507: "显存不足，请释放 GPU 资源后重试",
                        422: "前景或网格为空，请尝试透明背景 PNG",
                    }
                    raise GenerationError(
                        errors.get(res.status_code, "本地推理失败，请检查 TRELLIS 日志")
                    )
                out.write_bytes(res.content)
                return dict(
                    **params,
                    model="microsoft/TRELLIS-image-large",
                    peak_mib=int(res.headers["X-Peak-MiB"]),
                    seconds=float(res.headers["X-Inference-Seconds"]),
                )
        except httpx.TimeoutException as exc:
            raise GenerationError("TRELLIS 等待超时，请检查推理进程") from exc
        except httpx.HTTPError as exc:
            raise GenerationError("无法连接 TRELLIS，请先运行 start-trellis.cmd") from exc


class Tripo:
    def __init__(self, cfg: Settings):
        self.cfg = cfg

    def configured(self):
        return self.cfg.tripo_api_key.get_secret_value().strip().startswith("tsk_")

    def client(self):
        # The SDK otherwise probes location on import. Select the API region explicitly.
        os.environ["TRIPO_DISABLE_GEO_DETECTION"] = "1"
        from tripo3d import TripoClient

        return TripoClient(
            api_key=self.cfg.tripo_api_key.get_secret_value().strip(),
            IS_GLOBAL=not self.cfg.tripo_china,
        )

    async def download(self, url: str, out: Path):
        # Download signed assets without the API token. Never retry with TLS verification off.
        async with httpx.AsyncClient(timeout=90, verify=True) as http:
            for _ in range(4):
                if httpx.URL(url).scheme != "https":
                    raise GenerationError("模型地址必须使用 HTTPS")
                async with http.stream("GET", url) as response:
                    if response.is_redirect and response.next_request:
                        url = str(response.next_request.url)
                        continue
                    response.raise_for_status()
                    total = 0
                    with out.open("wb") as stream:
                        async for chunk in response.aiter_bytes():
                            total += len(chunk)
                            if total > 512 * 1024 * 1024:
                                raise GenerationError("Tripo 结果超过 512 MiB")
                            stream.write(chunk)
                    return
            raise GenerationError("Tripo 下载重定向过多")

    async def generate(
        self, image: Path, out: Path, remember: Callable[[str], None], task_id: str | None = None
    ):
        if not self.configured():
            raise GenerationError("请在服务端 .env 填写 FORMA_TRIPO_API_KEY 并重启工作台")
        try:
            async with asyncio.timeout(self.cfg.timeout_s), self.client() as client:
                if not task_id:
                    token = (await client.upload_file(image))["file_token"]
                    task_id = await client.image_to_model(
                        image=token,
                        model_version=self.cfg.tripo_model,
                        texture=True,
                        pbr=True,
                        compress=False,
                    )
                    remember(task_id)
                task = await client.wait_for_task(
                    task_id, timeout=self.cfg.timeout_s, polling_interval=2
                )
                if task.status.value != "success":
                    raise GenerationError("Tripo 任务未成功，状态为 " + task.status.value)
                url = task.output.model_url if task.output else None
                if not url or not url.startswith("https://"):
                    raise GenerationError("Tripo 未返回可下载的模型")
                await self.download(url, out)
                return {
                    "model": self.cfg.tripo_model,
                    "region": "CN" if self.cfg.tripo_china else "Global",
                }
        except TimeoutError as exc:
            raise GenerationError("等待 Tripo 超时，请查询原任务，避免重复计费") from exc
        except GenerationError:
            raise
        except Exception as exc:
            # SDK exceptions may include signed download URLs or remote payloads.
            code = getattr(exc, "status_code", None)
            raise GenerationError(
                "Tripo 请求失败，请核对密钥、区域、额度和任务记录"
                + (f"（HTTP {code}）" if isinstance(code, int) else "")
            ) from None
