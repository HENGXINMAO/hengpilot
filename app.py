"""HengPilot local web service. Start with python app.py --demo."""

import argparse
import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from starlette.applications import Starlette
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Route

from desk import Conflict, Desk, calendar_bytes
from pilot import Rules, ask, configured_provider

ROOT = Path(__file__).parent


def application(desk, provider, port=7341):
    origin = f"http://127.0.0.1:{port}"
    lock = asyncio.Lock()

    @asynccontextmanager
    async def lifespan(app):
        yield
        if hasattr(provider, "aclose"):
            await provider.aclose()

    def state():
        return JSONResponse(
            {
                **desk.snapshot(),
                "mode": "rules" if isinstance(provider, Rules) else "model",
            }
        )

    async def page(request):
        asset = request.url.path.strip("/") or "index.html"
        if asset not in {"index.html", "style.css", "ui.js"}:
            return Response(status_code=404)
        return FileResponse(ROOT / asset)

    async def view(request):
        return state()

    async def calendar(request):
        plan = desk.snapshot()["plan"]
        if not plan or plan["outdated"] or plan["id"] != request.path_params["plan_id"]:
            return Response(status_code=409)
        return Response(
            calendar_bytes(plan),
            media_type="text/calendar",
            headers={"Content-Disposition": 'attachment; filename="hengpilot.ics"'},
        )

    async def update(request: Request):
        try:
            body = bytearray()
            async for chunk in request.stream():
                body.extend(chunk)
                if len(body) > 8192:
                    return JSONResponse({"error": "输入太长。"}, 413)
            import json

            data = json.loads(body)
            if not isinstance(data, dict):
                raise ValueError
            if request.url.path == "/api/ask":
                text = data.get("text")
                if not isinstance(text, str) or not text.strip() or len(text) > 1000:
                    raise ValueError
                if lock.locked():
                    raise Conflict("上一轮仍在执行，请稍后再试。")
                async with lock:
                    try:
                        await ask(desk, text.strip(), provider)
                    except Conflict:
                        raise
                    except Exception:
                        return JSONResponse(
                            {
                                "error": "本轮未完成。请检查输入、模型连接和工具调用支持。"
                            },
                            502,
                        )
            else:
                ident, accept = data.get("id"), data.get("accept")
                if not isinstance(ident, str) or type(accept) is not bool:
                    raise ValueError
                desk.decide(ident, accept)
        except Conflict as e:
            return JSONResponse({"error": str(e)}, 409)
        except (ValueError, TypeError, RecursionError):
            return JSONResponse({"error": "输入格式有误。"}, 400)
        return state()

    app = Starlette(
        lifespan=lifespan,
        routes=[
            Route("/", page),
            Route("/api/state", view),
            Route("/api/ask", update, methods=["POST"]),
            Route("/api/decide", update, methods=["POST"]),
            Route("/calendar/{plan_id}", calendar),
            Route("/{asset}", page),
        ],
    )

    async def local_only(request, call_next):
        h = request.headers
        if (
            h.get("host") != origin[7:]
            or h.get("origin", origin) != origin
            or h.get("sec-fetch-site") == "cross-site"
        ):
            return Response(status_code=403)
        if request.method == "POST" and (
            h.get("x-hengpilot") != "desk"
            or h.get("content-type", "").split(";")[0] != "application/json"
        ):
            return Response(status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
        )
        return response

    app.add_middleware(BaseHTTPMiddleware, dispatch=local_only)
    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="HengPilot · personal planning agent")
    parser.add_argument("--port", type=int, default=7341)
    parser.add_argument(
        "--demo", action="store_true", help="Use a separate workspace with sample tasks"
    )
    parser.add_argument(
        "--model", help="Opt into a tool-capable Chat Completions model"
    )
    parser.add_argument("--base", help="Explicit API base, including /v1")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Port must be 1–65535.")
    provider = configured_provider(
        args.base, args.model, os.environ.get("HENG_API_KEY")
    )
    home = Path(os.environ.get("HENG_HOME", Path.home() / ".hengpilot"))
    home.mkdir(parents=True, exist_ok=True)
    db = Desk(home / ("demo.sqlite" if args.demo else "desk.sqlite"), args.demo)
    print("HengPilot ·", "Model enabled" if args.model else "Local rules", "·", home)
    uvicorn.run(
        application(db, provider, args.port),
        host="127.0.0.1",
        port=args.port,
        access_log=False,
    )
