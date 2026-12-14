"""V9-4 image-to-3D gateway. Credentials and transport are independent of Tripo SDK."""

import asyncio
import re
import time
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from configs import ROOT, Settings
from modules.builder.providers import GenerationError, validate_glb

GATEWAY = "http://47.120.44.134"
MODEL = "v3.1-20260211"
TOKEN_FILE = ROOT / "tripo_api.txt"
ID = re.compile(r"[a-zA-Z0-9_-]{1,128}")
TERMINAL = {
    "success",
    "succeeded",
    "complete",
    "completed",
    "finished",
    "done",
    "finish",
    "successful",
    "generated",
}
FAILED = {
    "error",
    "fail",
    "failed",
    "cancelled",
    "canceled",
    "rejected",
    "expired",
    "timeout",
    "failure",
}


def token(path: Path) -> str:
    try:
        txt = path.read_text(encoding="utf-8-sig").strip()
    except (OSError, UnicodeError):
        return ""
    txt = re.sub(
        r"(?i)^(?:authorization|token|api[_ -]?key|tripo[_ -]?api[_ -]?key)\s*[:=]\s*", "", txt
    ).strip()
    if txt[:1] in ('"', "'") and txt.endswith(txt[0]):
        txt = txt[1:-1]
    if txt.startswith("tsk_") or not re.fullmatch(r"[!-~]{8,512}", txt):
        return ""
    return txt


def resource(url: str) -> bool:
    try:
        parts = urlsplit(url)
        return (
            parts.scheme == "https"
            and parts.port in (None, 443)
            and not parts.username
            and not parts.password
            and (parts.hostname or "").endswith(
                (
                    ".myqcloud.com",
                    ".aliyuncs.com",
                    ".tripo3d.ai",
                    ".tripo3d.com",
                    ".tripo.ai",
                    ".tripo3d.com.cn",
                )
            )
        )
    except (ValueError, TypeError):
        return False


def candidates(payload: dict):
    """Rank textured output over geometry previews. Do not persist signed URLs."""
    found = []

    def walk(value, keys):
        if isinstance(value, dict):
            for key, obj in value.items():
                walk(obj, keys + [str(key).lower()])
        elif isinstance(value, list):
            for obj in value:
                walk(obj, keys)
        elif isinstance(value, str) and resource(value):
            path = "/".join(keys)
            asset = urlsplit(value).path.lower()
            if not (
                asset.endswith(".glb")
                or ("glb" in keys[-1] and not asset.endswith((".png", ".jpg", ".obj", ".fbx")))
            ):
                return
            if "geometry" in path and "texture" not in path:
                return
            if any(
                k in path
                for k in [
                    "white",
                    "untexture",
                    "base_model",
                    "basemodel",
                    "input",
                    "originalimage",
                    "preview",
                ]
            ):
                return
            score = (
                5 * any(k in path + asset for k in ["texture", "pbr", "material", "color"])
                + 2 * ("urlresult" in path)
                + ("glb" in path)
            )
            found.append((score, value))

    walk(payload, [])
    return list(
        dict.fromkeys(url for _, url in sorted(found, key=lambda pair: pair[0], reverse=True))
    )


def completed_assets(body: dict) -> list[str] | None:
    """Both the documented result list and the gateway's modelInfo envelope occur."""
    entries = body.get("result") or []
    detail = (
        entries[0] if isinstance(entries, list) and entries and isinstance(entries[0], dict) else {}
    )
    info = body.get("modelInfo") or {}
    if not isinstance(info, dict):
        info = {}
    states = {str(x.get("status", "")).lower() for x in (body, detail)}
    if states & FAILED or info.get("errorCode") not in (None, 0, "0"):
        raise GenerationError("网关报告原任务失败，不会重新提交")
    if "1" in states or "processing" in states:
        return None
    urls = candidates(body)
    if states & TERMINAL or ("2" in states and info):
        if not urls:
            raise GenerationError("任务已结束，未识别带纹理 GLB，可继续查询原任务")
        return urls
    return None


class Gateway:
    def __init__(self, cfg: Settings, path: Path = TOKEN_FILE, transport=None):
        self.cfg = cfg
        self.path = path
        self.transport = transport

    def configured(self):
        return bool(token(self.path))

    def http(self):
        return httpx.AsyncClient(
            timeout=httpx.Timeout(90, connect=12),
            trust_env=False,
            follow_redirects=False,
            transport=self.transport,
        )

    async def request(self, http, route, **kwargs):
        if route not in ("/upload", "/tripo3d/generate", "/queryTokenUsage") and not re.fullmatch(
            r"/tripo3d/query/[a-zA-Z0-9_-]{1,128}", route
        ):
            raise GenerationError("网关请求路径无效")
        auth = token(self.path)
        if not auth:
            raise GenerationError("网关令牌文件缺失或格式无效")
        try:
            method = "POST" if route in ("/upload", "/tripo3d/generate") else "GET"
            response = await http.request(
                method, GATEWAY + route, headers={"Authorization": auth}, **kwargs
            )
            if not response.is_success:
                raise GenerationError(f"网关 {response.status_code}，请核对授权和额度")
            data = response.json()
        except (ValueError, httpx.HTTPError):
            raise GenerationError("网关连接或响应异常，请核对已有任务，不要重复提交") from None
        if (
            not isinstance(data, dict)
            or data.get("success") is False
            or data.get("code") not in (None, 0, 200, "0", "200")
        ):
            raise GenerationError("网关未接受请求，请核对授权和额度")
        return data

    async def usage(self):
        async with self.http() as http:
            obj = await self.request(http, "/queryTokenUsage")
        if type(obj.get("usage_count")) is not int:
            raise GenerationError("无法确认网关用量")
        return {
            key: obj[key]
            for key in ("usage_count", "generation_limit", "remaining_count")
            if type(obj.get(key)) is int
        }

    async def submit(self, http, image):
        upload = await self.request(
            http,
            "/upload",
            files={"file": ("image.png", image.read_bytes(), "image/png")},
            data={"model": MODEL},
        )
        url = upload.get("url")
        if (
            not isinstance(url, str)
            or not url.startswith(("http://", "https://"))
            or token(self.path) in url
        ):
            raise GenerationError("网关没有返回有效的图片地址")
        response = await self.request(
            http,
            "/tripo3d/generate",
            json={
                "model": MODEL,
                "imageUrl": url,
                "faceCount": 500000,
                "enableTexture": True,
                "textureOptions": {"texRes": "2K", "removeLighting": False},
            },
        )
        task_id = response.get("creationsId")
        if not isinstance(task_id, str) or not ID.fullmatch(task_id) or token(self.path) in task_id:
            raise GenerationError("未收到有效 creationsId，请核对计费记录，不要重复提交")
        return task_id

    async def download(self, url, out):
        # Separate, unauthenticated transport for signed object-storage URLs.
        async with self.http() as http:
            for _ in range(4):
                if not resource(url) or token(self.path) in url:
                    raise GenerationError("结果地址未通过域名或协议校验")
                async with http.stream("GET", url) as response:
                    if response.is_redirect and response.next_request:
                        url = str(response.next_request.url)
                        continue
                    response.raise_for_status()
                    with out.open("wb") as dest:
                        async for block in response.aiter_bytes():
                            if dest.tell() + len(block) > 512 * 1024 * 1024:
                                raise GenerationError("模型超过 512 MiB")
                            dest.write(block)
                    validate_glb(out)
                    return
        raise GenerationError("模型地址重定向异常")

    async def generate(
        self, image: Path, out: Path, remember: Callable[[str], None], task_id: str | None = None
    ):
        started = time.monotonic()
        try:
            async with asyncio.timeout(self.cfg.timeout_s), self.http() as http:
                if task_id is None:
                    task_id = await self.submit(http, image)
                    remember(task_id)
                if not ID.fullmatch(task_id):
                    raise GenerationError("网关任务编号无效")
                transient = 0
                while True:
                    try:
                        body = await self.request(http, "/tripo3d/query/" + task_id)
                        transient = 0
                    except GenerationError:
                        transient += 1
                        if transient >= 4:
                            raise
                        await asyncio.sleep(6)
                        continue
                    urls = completed_assets(body)
                    if urls:
                        for url in urls:
                            try:
                                await self.download(url, out)
                            except (httpx.HTTPError, GenerationError):
                                continue
                            return {
                                "model": MODEL,
                                "faceCount": 500000,
                                "texRes": "2K",
                                "duration_s": round(time.monotonic() - started, 2),
                            }
                        raise GenerationError("原任务已完成，模型下载或校验失败，请继续查询原任务")
                    await asyncio.sleep(10)
        except TimeoutError:
            raise GenerationError("网关超时，请核对已有记录，不要重复创建任务") from None
