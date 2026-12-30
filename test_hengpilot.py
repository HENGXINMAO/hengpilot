"""Run with python -m unittest -v. The model endpoint is an in-process fixture."""

import asyncio
import itertools
import json
import random
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from starlette.testclient import TestClient

from app import application
from desk import BREAK, Conflict, Desk, calendar_bytes, select_tasks
from pilot import TOOLS, Rules, ask, configured_provider, route


class Planning(unittest.TestCase):
    def test_compare_all_subsets(self):
        rng = random.Random(830)
        for _ in range(300):
            tasks = [
                {"id": i, "minutes": rng.randint(5, 85), "priority": rng.randint(1, 5)}
                for i in range(rng.randrange(1, 9))
            ]
            budget = rng.randint(5, 180)
            scores = []
            for mask in itertools.product((True, False), repeat=len(tasks)):
                subset = list(itertools.compress(tasks, mask))
                total = sum(t["minutes"] for t in subset) + BREAK * max(
                    0, len(subset) - 1
                )
                if total <= budget:
                    scores.append((sum(t["priority"] for t in subset), -total))
            plan = select_tasks(tasks, budget)
            self.assertEqual((plan["score"], -plan["used"]), max(scores))
            self.assertEqual(len(plan["blocks"]) + len(plan["deferred"]), len(tasks))

    def test_non_greedy_and_breaks(self):
        tasks = [
            {"id": i, "minutes": m, "priority": p}
            for i, (m, p) in enumerate([(55, 5), (25, 4), (25, 4)])
        ]
        p = select_tasks(tasks, 55)
        self.assertEqual([t["offset"] for t in p["blocks"]], [0, 30])
        self.assertEqual(p["score"], 8)
        self.assertEqual(select_tasks(tasks, 54)["score"], 4)
        self.assertFalse(select_tasks(tasks, 5)["blocks"])
        for invalid in (True, 0, 4, 481, 10.5):
            with self.assertRaises(ValueError):
                select_tasks(tasks, invalid)

    def test_icalendar_unicode_and_escape(self):
        data = calendar_bytes(
            {
                "id": "snapshot",
                "start": "2026-01-01T23:58:00+00:00",
                "blocks": [
                    {
                        "id": 1,
                        "offset": 0,
                        "minutes": 10,
                        "title": "展示" * 24 + ",;\nEND:VEVENT",
                    }
                ],
            }
        )
        self.assertTrue(all(len(line) <= 75 for line in data.split(b"\r\n")))
        text = data.decode().replace("\r\n ", "")
        self.assertIn("DTEND:20260102T000800Z", text)
        self.assertIn(r"\,\;\nEND:VEVENT", text)
        self.assertEqual(text.count("\r\nEND:VEVENT"), 1)

    def test_parser_and_configuration(self):
        self.assertEqual(
            route("add Read paper 25m P4")[1],
            dict(title="Read paper", minutes=25, priority=4),
        )
        self.assertEqual(route("规划 2 小时")[1]["minutes"], 120)
        self.assertEqual(route("remember focus time")[0], "remember")
        for url in (
            "http://example.org",
            "file:///tmp",
            "https://user:key@example.org",
        ):
            with self.assertRaises(ValueError):
                configured_provider(url, "model", "demo")


class AgentTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "pilot.sqlite"
        self.db = Desk(self.file, True)

    def send(self, text):
        return asyncio.run(ask(self.db, text, Rules()))

    def newest(self):
        return self.db.snapshot()["drafts"][0]["id"]

    def test_runner_tool_roundtrip(self):
        out = self.send("规划 90 分钟")
        self.assertEqual(out.tools_used, ["agenda", "plan"])
        self.assertEqual(
            [m["role"] for m in out.messages][-5:],
            ["assistant", "tool", "assistant", "tool", "assistant"],
        )
        self.assertIsNone(self.db.snapshot()["plan"])
        self.db.decide(self.newest(), True)
        plan = Desk(self.file).snapshot()["plan"]
        self.assertEqual((plan["used"], plan["score"]), (80, 9))

    def test_memory_recall_and_rejection(self):
        self.send("记住 影像项目周三验收")
        self.assertNotIn("周三", self.send("查找 影像").final_content)
        self.db.decide(self.newest(), True)
        self.assertIn("周三", self.send("查找 影像").final_content)
        self.send("完成 #2")
        self.db.decide(self.newest(), False)
        self.assertEqual(len(self.db.snapshot()["tasks"]), 4)

    def test_invalid_input_never_creates_proposal(self):
        for prompt in ("plan 4", "完成 #999", "规划 999 分钟", "help"):
            self.send(prompt)
        self.assertFalse(self.db.snapshot()["drafts"])

    def test_competing_approvals_and_stale_plan(self):
        self.send("规划 60 分钟")
        plan = self.newest()
        self.send("添加 合并评审 15 分钟 P4")
        ident = self.newest()

        def approve(_):
            try:
                self.db.decide(ident, True)
                return True
            except Conflict:
                return False

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(approve, [1, 2])), 1)
        self.assertEqual(len(self.db.snapshot()["tasks"]), 5)
        with self.assertRaises(Conflict):
            self.db.decide(plan, True)
        self.db.decide(plan, False)
        self.assertIsNone(self.db.snapshot()["plan"])

    def test_independent_note_keeps_approved_calendar_valid(self):
        self.send("记住 访谈记录")
        note = self.newest()
        self.send("plan 90")
        self.db.decide(self.newest(), True)
        self.db.decide(note, True)
        after = self.db.snapshot()
        self.assertFalse(after["plan"]["outdated"])
        self.assertEqual(
            [row["decision"] for row in after["turns"]], ["approved", "approved"]
        )
        self.assertEqual(len(after["notes"]), 2)

    def test_structure_export_does_not_expose_notes_or_original_ids(self):
        out = self.send("规划 90 分钟")
        history = self.db.snapshot()["turns"][-1]["trace"]["structure"]
        encoded = json.dumps(history, ensure_ascii=False)
        self.assertNotIn("规划", encoded)
        self.assertNotIn("复核", encoded)
        self.assertNotIn("agenda", encoded)
        ids = [m["tool_call_id"] for m in out.messages if m["role"] == "tool"]
        self.assertEqual(len(ids), 2)
        for ident in ids:
            self.assertNotIn(ident, encoded)
        messages = history["messages"]
        self.assertEqual(
            [m["tool_call_id"] for m in messages if m["role"] == "tool"],
            ["call_1", "call_2"],
        )

    def test_http_and_calendar(self):
        app = application(self.db, Rules())
        with TestClient(app, base_url="http://127.0.0.1:7341") as c:
            c.headers["X-HengPilot"] = "desk"
            self.assertEqual(c.get("/").status_code, 200)
            self.assertEqual(c.get("/desk.py").status_code, 404)
            self.assertEqual(
                c.post(
                    "/api/ask", json={}, headers={"origin": "https://example.org"}
                ).status_code,
                403,
            )
            self.assertEqual(c.post("/api/ask", json={"text": ""}).status_code, 400)
            state = c.post("/api/ask", json={"text": "plan 90"}).json()
            proposal = {"id": state["drafts"][0]["id"], "accept": True}
            result = c.post("/api/decide", json=proposal)
            self.assertEqual(result.status_code, 200)
            self.assertEqual(c.post("/api/decide", json=proposal).status_code, 409)
            url = "/calendar/" + proposal["id"]
            self.assertEqual(c.get(url).text.count("BEGIN:VEVENT"), 2)
            self.send("完成 #1")
            self.db.decide(self.newest(), True)
            self.assertEqual(c.get(url).status_code, 409)

    def test_real_provider_adapter_with_local_chat_endpoint(self):
        requests = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append((self.path, data))
                first = len(requests) == 1
                msg = {
                    "role": "assistant",
                    "content": None if first else "Agenda reviewed.",
                }
                if first:
                    msg["tool_calls"] = [
                        {
                            "id": "batch1",
                            "index": 0,
                            "type": "function",
                            "function": {"name": "agenda", "arguments": "{}"},
                        }
                    ]
                body = json.dumps(
                    {
                        "id": "local-1",
                        "model": "test",
                        "created": 1234,
                        "object": "chat.completion.chunk",
                        "choices": [
                            {
                                "index": 0,
                                "delta": msg,
                                "finish_reason": "tool_calls" if first else "stop",
                            }
                        ],
                    }
                ).encode()
                body = b"data: " + body + b"\n\ndata: [DONE]\n\n"
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()

            async def invoke():
                provider = configured_provider(
                    f"http://127.0.0.1:{server.server_port}/v1", "test", None
                )
                try:
                    return await ask(self.db, "What's on my plate?", provider)
                finally:
                    await provider.aclose()

            try:
                result = asyncio.run(invoke())
            finally:
                server.shutdown()
                thread.join()
        self.assertEqual(len(requests), 2)
        self.assertEqual(requests[0][0], "/v1/chat/completions")
        self.assertEqual(
            {t["function"]["name"] for t in requests[0][1]["tools"]}, set(TOOLS)
        )
        self.assertEqual(requests[1][1]["messages"][-1]["tool_call_id"], "batch1")
        self.assertEqual(result.final_content, "Agenda reviewed.")
        self.assertEqual(result.tools_used, ["agenda"])
