"""Explicit capabilities with per-turn data boundaries."""

import asyncio
import json
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from nanobot.agent.hook import AgentHook
from nanobot.agent.tools.registry import ToolRegistry

BUILTINS = {"chat", "brief", "write", "team", "web", "mcp"}


def home():
    return Path(os.environ.get("HENG_HOME", Path.home() / ".hengpilot"))


def skills():
    """Only trust prompts installed by the operator. Never load from user documents."""
    root = home() / "skills"
    result = {}
    for path in sorted(root.glob("*/SKILL.md")):
        name = path.parent.name
        if (
            name in BUILTINS
            or not re.fullmatch(r"[\w-]{1,40}", name)
            or path.is_symlink()
            or path.parent.is_symlink()
        ):
            continue
        try:
            if path.stat().st_size <= 16000:
                content = path.read_text(encoding="utf-8-sig").strip()
                if content:
                    result[name] = content[:4000]
        except (OSError, UnicodeError):
            continue
    return result


def has_mcp():
    return bool(os.environ.get("HENG_MCP_CONFIG"))


@asynccontextmanager
async def mcp_tools():
    """Explicit trusted stdio allowlists only. Do not mix external tools with the desk."""
    from nanobot.agent.tools.mcp import connect_mcp_servers
    from nanobot.config.schema import MCPServerConfig

    raw = json.loads(
        Path(os.environ["HENG_MCP_CONFIG"]).read_text(encoding="utf-8-sig")
    )
    servers = {}
    for name, data in raw.items():
        names = data.get("enabled_tools")
        if (
            not re.fullmatch(r"[A-Za-z0-9_-]{1,30}", name)
            or not isinstance(names, list)
            or not names
            or any(not isinstance(n, str) or not n or "*" in n for n in names)
            or not Path(data["command"]).is_absolute()
            or set(data) - {"command", "args", "enabled_tools"}
        ):
            raise ValueError(
                "Use an absolute stdio command with an explicit tool list."
            )
        servers[name] = MCPServerConfig(
            type="stdio",
            command=data["command"],
            args=data.get("args", []),
            enabled_tools=names,
            tool_timeout=20,
        )
    registry = ToolRegistry()
    sessions = await connect_mcp_servers(servers, registry)
    try:
        if not registry.tool_names:
            raise RuntimeError("No tools connected")
        yield registry
    finally:
        await asyncio.gather(
            *(s.aclose() for s in sessions.values()), return_exceptions=True
        )


async def research(query):
    from nanobot.agent.tools.web import WebFetchTool, WebSearchTool
    from nanobot.agent.tools.web_config import WebFetchConfig

    if "://" in query:
        url = urlsplit(query)
        if (
            url.scheme != "https"
            or not url.hostname
            or url.username
            or url.password
            or url.port not in (443, None)
            or any(c.isspace() for c in query)
        ):
            raise ValueError("Expected a public HTTPS URL.")
        result = await WebFetchTool(
            config=WebFetchConfig(use_jina_reader=False), max_chars=7500
        ).execute(query)
    else:
        if len(query) > 300:
            raise ValueError()
        result = await WebSearchTool().execute(query, count=5)
    if (
        not isinstance(result, str)
        or not result.strip()
        or getattr(result, "is_error", False)
    ):
        raise RuntimeError("Cannot read public sources")
    return result[:7500]


async def reviewers(provider, question):
    """Two independent, stateless, tool-free calls. No inbox or transcript access."""

    async def consult(role):
        response = await provider.chat(
            messages=[
                {
                    "role": "system",
                    "content": role
                    + " Respond in the same language as the request. Use at most 150 words.",
                },
                {"role": "user", "content": question},
            ],
            model=provider.get_default_model(),
            max_tokens=1000,
            temperature=0.4,
        )
        if response.finish_reason == "error" or not response.content:
            raise RuntimeError("Reviewer did not answer")
        return response.content[:2000]

    async with asyncio.TaskGroup() as group:
        tasks = [
            group.create_task(consult(role))
            for role in (
                "Design an actionable plan. Describe the first concrete deliverable.",
                "Review the request for risks, hidden assumptions and an alternative approach.",
            )
        ]
    return [t.result() for t in tasks]


class Stream(AgentHook):
    def __init__(self, emit):
        super().__init__()
        self.emit = emit

    def wants_streaming(self):
        return True

    async def on_stream(self, context, delta):
        if delta:
            self.emit(delta=delta)

    async def before_execute_tools(self, context):
        self.emit(progress="正在调用 " + " · ".join(c.name for c in context.tool_calls))
