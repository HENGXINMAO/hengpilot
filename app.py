"""HengPilot single-user web desk."""

import argparse
import asyncio
import base64
import json
import os
import secrets
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from urllib.parse import urlsplit

import uvicorn
from starlette.applications import Starlette
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response, StreamingResponse
from starlette.routing import Route

from abilities import has_mcp, home, skills
from desk import Conflict, Desk, calendar_bytes, clean, number, prepare
from pilot import Rules, ask, configured_provider

ROOT = Path(__file__).parent
DEEPSEEK = "https://api.deepseek.com"
FLASH = "deepseek-flash"


def problem(exc):
    if isinstance(exc, Conflict):
        return str(exc), 409
    if isinstance(exc, (ValueError, TypeError, OverflowError, RecursionError)):
        return "请检查输入格式、时间和长度。重名文档请从工作区编辑。", 400
    if isinstance(exc, TimeoutError):
        return "响应超时，请缩短问题或稍后重试。", 504
    return "本轮没有完成。请检查云端密钥、模型权限、联网状态或技能配置。", 502


def application(desk, provider, port=7341, *, origin=None, password=None):
    expected = f"http://127.0.0.1:{port}"
    auth = None
    if origin:
        parts = urlsplit(origin)
        if (
            parts.scheme != "https"
            or not parts.hostname
            or parts.username
            or parts.password
            or parts.query
            or parts.fragment
            or parts.path not in ("", "/")
            or not password
            or len(password) < 20
        ):
            raise ValueError(
                "Public mode requires a single HTTPS origin and a strong HENG_PASSWORD of 20+ characters."
            )
        expected = "https://" + parts.netloc
        auth = b"Basic " + base64.b64encode(("hengpilot:" + password).encode())
    lock = asyncio.Lock()

    @asynccontextmanager
    async def lifespan(app):
        yield
        if hasattr(provider, "aclose"):
            await provider.aclose()

    def state(thread=None):
        local = isinstance(provider, Rules)
        return {
            **desk.snapshot(thread),
            "mode": "rules" if local else "model",
            "model": "" if local else provider.get_default_model(),
            "skills": list(skills()),
            "mcp": has_mcp(),
        }

    async def page(request):
        asset = request.url.path.strip("/") or "index.html"
        if asset not in {"index.html", "style.css", "ui.js"}:
            return Response(status_code=404)
        return FileResponse(ROOT / asset)

    async def view(request):
        try:
            return JSONResponse(state(request.query_params.get("thread")))
        except Conflict as exc:
            return JSONResponse({"error": str(exc)}, 409)

    async def calendar(request):
        plan = desk.snapshot()["plan"]
        if not plan or plan["outdated"] or plan["id"] != request.path_params["plan_id"]:
            return Response(status_code=409)
        return Response(
            calendar_bytes(plan),
            media_type="text/calendar",
            headers={"Content-Disposition": 'attachment; filename="hengpilot.ics"'},
        )

    async def run(data, thread, emit=None):
        text = clean(data.get("text"), 4000, lines=True)
        skill = clean(data.get("skill", "chat"), 40)
        mode = data.get("mode", "server")
        client = provider
        if mode == "deepseek":
            token = clean(data.get("key"), 512)
            if len(token) < 8 or not token.isascii() or " " in token:
                raise ValueError()
            client = configured_provider(DEEPSEEK, FLASH, token)
        elif mode == "rules":
            client = Rules()
        elif mode != "server":
            raise ValueError()
        try:
            async with asyncio.timeout(255):
                await ask(
                    desk,
                    text,
                    client,
                    thread=thread,
                    skill=skill,
                    emit=emit,
                    offset=number(data.get("offset", 0), -840, 840),
                )
        finally:
            if mode == "deepseek":
                await client.aclose()

    async def stream(data, thread):
        events = asyncio.Queue()

        def emit(**event):
            events.put_nowait(event)

        async def worker():
            try:
                if lock.locked():
                    raise Conflict("请等待上一轮完成。")
                async with lock:
                    await run(data, thread, emit)
                emit(state=state(thread))
            except Exception as exc:
                emit(error=problem(exc)[0])
            finally:
                events.put_nowait(None)

        task = asyncio.create_task(worker())
        try:
            while True:
                try:
                    event = await asyncio.wait_for(events.get(), 12)
                except TimeoutError:
                    event = {}
                if event is None:
                    break
                yield json.dumps(event, ensure_ascii=False) + "\n"
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    async def update(request: Request):
        try:
            raw = bytearray()
            async for chunk in request.stream():
                raw.extend(chunk)
                if len(raw) > 65536:
                    return JSONResponse({"error": "输入太长。"}, 413)
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError()
            thread = clean(data.get("thread", "main"), 32)
            path = request.url.path
            if path == "/api/stream":
                return StreamingResponse(
                    stream(data, thread),
                    media_type="application/x-ndjson",
                    headers={"X-Accel-Buffering": "no"},
                )
            if path == "/api/ask":
                if lock.locked():
                    raise Conflict("请等待上一轮完成。")
                async with lock:
                    await run(data, thread)
            elif path == "/api/thread":
                thread = desk.edit_thread(
                    data.get("op"), clean(data.get("id", thread), 32), data.get("title")
                )
            elif path == "/api/reminder":
                desk.reminder(
                    clean(data.get("id"), 32),
                    clean(data.get("when"), 40),
                    data.get("op"),
                )
            elif path == "/api/propose":
                snapshot = desk.snapshot(thread)
                proposal = prepare(data.get("data"), snapshot)
                desk.record(
                    snapshot["version"],
                    proposal["title"],
                    "请核对下方内容，确认后生效。",
                    {"engine": "工作区", "tools": []},
                    proposal,
                    thread,
                )
            else:
                if type(data.get("accept")) is not bool:
                    raise ValueError()
                desk.decide(clean(data.get("id"), 32), data["accept"], thread)
            return JSONResponse(state(thread))
        except Exception as exc:
            msg, status = problem(exc)
            return JSONResponse({"error": msg}, status)

    app = Starlette(
        lifespan=lifespan,
        routes=[
            Route("/", page),
            Route("/api/state", view),
            *(
                Route("/api/" + key, update, methods=["POST"])
                for key in ("stream", "ask", "decide", "thread", "propose", "reminder")
            ),
            Route("/calendar/{plan_id}", calendar),
            Route("/{asset}", page),
        ],
    )

    async def guard(request, call_next):
        h = request.headers
        if (
            h.get("host") != urlsplit(expected).netloc
            or h.get("origin", expected) != expected
            or h.get("sec-fetch-site") == "cross-site"
        ):
            return Response(status_code=403)
        if auth and not secrets.compare_digest(
            h.get("authorization", "").encode(), auth
        ):
            return Response(
                status_code=401,
                headers={
                    "WWW-Authenticate": 'Basic realm="HengPilot", charset="UTF-8"'
                },
            )
        if request.method == "POST" and (
            h.get("x-hengpilot") != "desk"
            or h.get("content-type", "").split(";")[0] != "application/json"
        ):
            return Response(status_code=403)
        response = await call_next(request)
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "Referrer-Policy": "no-referrer",
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
            }
        )
        return response

    app.add_middleware(BaseHTTPMiddleware, dispatch=guard)
    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="HengPilot")
    parser.add_argument("--port", type=int, default=int(os.getenv("PORT", "7341")))
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--base", default=os.getenv("HENG_BASE"))
    parser.add_argument("--model", default=os.getenv("HENG_MODEL"))
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Port must be 1–65535.")
    key = os.environ.get("HENG_API_KEY")
    if key and not args.base and not args.model:
        parser.error("Specify HENG_BASE and HENG_MODEL together with HENG_API_KEY.")
    provider = configured_provider(args.base, args.model, key)
    root = home()
    root.mkdir(parents=True, exist_ok=True)
    db = Desk(root / ("demo.sqlite" if args.demo else "desk.sqlite"), args.demo)
    origin = os.getenv("HENG_PUBLIC_ORIGIN")
    app = application(
        db, provider, args.port, origin=origin, password=os.getenv("HENG_PASSWORD")
    )
    uvicorn.run(
        app, host="0.0.0.0" if origin else "127.0.0.1", port=args.port, access_log=False
    )
