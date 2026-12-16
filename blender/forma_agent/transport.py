"""Independent standard-library HTTP client. No bpy, credentials or redirects."""

import http.client
import json
import re
import struct
import sys
import time
import uuid
from pathlib import Path
from urllib.parse import urlencode

RUN_ID = re.compile(r"(?:demo|[a-f0-9]{32})")
PREVIEWS = ("structure", "mesh")


def multipart(files):
    boundary = uuid.uuid4().hex
    body = bytearray()
    for field, value in files.items() if isinstance(files, dict) else files:
        path = Path(value)
        suffix = path.suffix.lower()
        if suffix not in (".glb", ".png", ".jpg", ".jpeg"):
            raise ValueError("请选择 PNG、JPG 或 GLB")
        if path.stat().st_size > (128 if suffix == ".glb" else 10) * 1024**2:
            raise ValueError("文件超出大小限制")
        name = re.sub(r"[^\w .()-]", "_", path.name)[:120]
        body.extend(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; filename="{name}"\r\nContent-Type: application/octet-stream\r\n\r\n'.encode()
        )
        body.extend(path.read_bytes())
        body.extend(b"\r\n")
    body.extend(f"--{boundary}--\r\n".encode())
    return body, {"Content-Type": "multipart/form-data; boundary=" + boundary}


def request(path, files=None, out=None, cloud=None, views=None):
    conn = http.client.HTTPConnection("127.0.0.1", 8000, timeout=45)
    try:
        body, headers = multipart(files) if files else (None, {})
        if cloud in ("tripo", "gateway", "codex"):
            headers["X-Forma-Cloud"] = "confirm-" + cloud
        if views:
            headers["X-Forma-Views"] = views
        conn.request("POST" if files or views else "GET", "/api/" + path, body, headers)
        res = conn.getresponse()
        if res.status not in (200, 201):
            try:
                detail = json.loads(res.read(4096)).get("detail")
            except ValueError:
                detail = None
            raise ValueError(
                detail if isinstance(detail, str) else f"本地接口返回 {res.status}，请核对后端版本"
            )
        if out and out.suffix == ".blend":
            size = int(res.getheader("Content-Length", "0"))
            if not 128 < size <= 256 * 1024**2:
                raise ValueError("工程文件大小无效")
            with out.open("xb") as stream:
                while chunk := res.read(256 * 1024):
                    stream.write(chunk)
                if stream.tell() != size:
                    raise ValueError("工程下载不完整")
            return
        if out and out.suffix == ".png":
            data = res.read(12 * 1024**2 + 1)
            if len(data) > 12 * 1024**2 or not data.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError("视图文件无效")
            out.write_bytes(data)
            return
        if out is None:
            return json.loads(res.read(12 * 1024**2))
        length = int(res.getheader("Content-Length", "0"))
        if not 32 <= length <= 512 * 1024**2:
            raise ValueError("模型大小无效")
        with out.open("xb") as stream:
            header = res.read(20)
            magic, version, size, n, kind = struct.unpack("<4sIII4s", header)
            if (
                magic != b"glTF"
                or version != 2
                or size != length
                or kind != b"JSON"
                or n > min(length - 20, 32 * 1024**2)
            ):
                raise ValueError("GLB 校验失败")
            meta = res.read(n)
            doc = json.loads(meta)
            if any(
                "uri" in v for v in doc.get("images", []) + doc.get("buffers", [])
            ) or not doc.get("meshes"):
                raise ValueError("仅支持内嵌资源的 GLB")
            stream.write(header + meta)
            while chunk := res.read(1024 * 256):
                stream.write(chunk)
            if stream.tell() != size:
                raise ValueError("下载不完整")
    finally:
        conn.close()


def summary(run):
    rep = run.get("repair") or {}
    sampling = run.get("generation") or {}

    def facts(k):
        d = rep.get(k)
        if not d:
            return ""
        thin = d.get("thin")
        return "面数 {:,}  开放边 {}  相交 {}  薄层 {}".format(
            d["faces"],
            d["boundary"],
            d.get("intersections") if d.get("intersections") is not None else "未测",
            "未测" if thin is None else f"{thin:.2%}",
        )

    return dict(
        id=run["id"],
        status=run["status"],
        reason=run["reason"],
        repair=rep.get("state", ""),
        sampling=sampling if sampling.get("winner") else {},
        before=facts("before"),
        after=facts("after"),
        flags="，".join((rep.get("after") or rep.get("before") or {}).get("flags", [])),
    )


def prepare(config, folder, emit):
    mode = config["task"]
    uid = config.get("viewset", "")
    if mode in ("restore", "replace", "regen") and not re.fullmatch("[0-9a-f]{32}", uid):
        raise ValueError("请填写有效的视图编号")
    if mode != "restore":
        remote = mode in ("codex", "regen")
        if remote and config.get("approved") is not True:
            raise ValueError("尚未授权 Codex 调用")
        args = dict(mode=mode, category=config["category"])
        if mode in ("replace", "regen"):
            args.update(parent=uid, index=config["index"])
        row = request(
            "viewsets?" + urlencode(args),
            [("files", v) for v in config.get("pictures", [])],
            views="confirm-codex" if remote else "local",
        )
        uid = row["id"]
        if not re.fullmatch("[0-9a-f]{32}", uid):
            raise ValueError("视图编号无效")
        emit(dict(type="ticket", id=uid))
    base = "viewsets/" + uid
    last = None
    for _ in range(1500):
        row = request(base)
        if row["status"] == "ready":
            for i in range(6):
                request(f"{base}/{i}.png", out=folder / f"{i}.png")
            emit(dict(type="views", data=row))
            return
        if row["status"] != "running":
            raise ValueError(row["message"])
        if last != row["message"]:
            emit(dict(type="status", reason=row["message"]))
            last = row["message"]
        time.sleep(1)
    raise ValueError("处理超时，请用视图编号恢复")


def execute(config, folder, emit):
    task = config["task"]
    if task == "retopo":
        uid = config["id"]
        iteration = config["iteration"]
        if not re.fullmatch("[a-f0-9]{32}", uid) or iteration not in (1, 2):
            raise ValueError("无效的模型版本")
        base = f"runs/{uid}/retopo/{iteration}"
        branch = request(base)
        number = branch["head"]
        if branch["busy"] or not branch["versions"]:
            raise ValueError("请先在对照台完成复检")
        if (
            type(number) is not int
            or not 0 <= number < len(branch["versions"])
            or not branch["versions"][number]["accepted"]
        ):
            raise ValueError("版本尚未通过复检")
        stage = f"v{number}"
        request(f"{base}/{number}/model.glb", out=folder / (stage + ".glb"))
        emit(dict(type="stage", stage=stage, id=uid, native=False))
        emit(
            dict(
                type="result",
                id=uid,
                status="generated",
                reason=f"已同步局部版本 R{number}，原件已隐藏",
            )
        )
        return
    if task in ("codex", "board", "regen", "replace", "restore"):
        prepare(config, folder, emit)
        return
    if task == "history":
        rows = request("runs")
        emit(
            dict(
                type="history",
                rows=[
                    dict(
                        id=r["id"],
                        name=r["name"],
                        status=r["status"],
                        mode=r["mode"],
                        versions=[x["iteration"] for x in r["rounds"]],
                        previews=r.get("previews", []),
                    )
                    for r in rows
                    if RUN_ID.fullmatch(r["id"])
                ],
            )
        )
        return
    if task == "health":
        h = request("health")
        emit(dict(type="health", qa=h.get("repair_ready", False), gpu=h.get("trellis", False)))
        return
    if task == "build":
        uid = config["viewset"]
        if not re.fullmatch("[0-9a-f]{32}", uid) or not config.get("include"):
            raise ValueError("请选择有效视图")
        args = {k: config[k] for k in ("include", "seed", "profile", "auto_repair")}
        run = request(f"viewsets/{uid}/build?" + urlencode(args), views="confirm-build")
    elif task == "code" and config.get("approved") is True:
        run = request("runs?mode=codex", {"file": config["file"]}, cloud="codex")
    elif task == "generate":
        args = {k: config[k] for k in ("profile", "seed", "category", "auto_repair")}
        files = {"file": config["file"]}
        if config.get("side"):
            files["side"] = config["side"]
        run = request("studio?" + urlencode(args), files)
    elif (
        task == "cloud"
        and config.get("confirmed") is True
        and config.get("provider") in ("tripo", "gateway")
    ):
        provider = config["provider"]
        run = request("runs?mode=" + provider, {"file": config["file"]}, cloud=provider)
    elif task in ("repair", "check", "import"):
        args = dict(category=config["category"], check_only=task == "check")
        run = request("repairs?" + urlencode(args), {"file": config["file"]})
    elif task == "resume" and RUN_ID.fullmatch(config["id"]):
        run = request("runs/" + config["id"])
    else:
        raise ValueError("未知操作")
    uid = run["id"]
    if not RUN_ID.fullmatch(uid):
        raise ValueError("任务编号无效")
    base = "runs/" + uid
    sent = set()
    last = None
    deadline = time.monotonic() + 5400
    while True:
        if run["id"] != uid:
            raise ValueError("任务标识不匹配")
        status = summary(run)
        if status != last:
            emit(dict(type="status", **status))
            last = status
        done = run["status"] != "running"
        versions = []
        if task != "check":
            for preview in PREVIEWS:
                if preview in run.get("previews", []):
                    versions.append((preview, f"previews/{preview}.glb"))
            for item in run["rounds"]:
                i = int(item["iteration"])
                if task == "repair" and i == 1:
                    continue
                versions.append((f"v{i}", f"iter_{i}/model.glb"))
        choice = config.get("version", "live")
        if choice == "live" and not config.get("live", True):
            versions = versions[-1:] if done else []
        elif choice != "live":
            versions = [v for v in versions if v[0] == choice]
            if not versions:
                raise ValueError("版本不可用")
            done = True
        for stage, path in versions:
            if stage in sent:
                continue
            native = run.get("mode") == "codex" and stage == "v1"
            if native:
                path = "code/model.blend"
            dest = folder / (stage + (".blend" if native else ".glb"))
            request(base + "/" + path, out=dest)
            emit(dict(type="stage", stage=stage, id=uid, native=native))
            sent.add(stage)
        if done:
            emit(dict(type="result", **status))
            return
        if time.monotonic() > deadline:
            raise ValueError("等待超时，可从历史记录继续跟踪")
        time.sleep(1)
        run = request(base)


if __name__ == "__main__":
    folder = Path(sys.argv[1])

    def emit(event):
        with (folder / "events.jsonl").open("a", encoding="utf8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")

    try:
        execute(json.loads((folder / "job.json").read_text(encoding="utf8")), folder, emit)
    except OSError:
        emit(dict(type="error", reason="连接或文件读写失败，请检查工作台及文件路径"))
    except Exception as exc:
        emit(
            dict(
                type="error",
                reason=str(exc)[:200]
                if isinstance(exc, ValueError)
                else "本地操作失败，请检查历史记录",
            )
        )
