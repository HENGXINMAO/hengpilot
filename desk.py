"""Deterministic task selection, SQLite state and local calendar export."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from uuid import uuid4

BREAK = 5


class Conflict(Exception):
    pass


def clock():
    return datetime.now(UTC).replace(microsecond=0)


def select_tasks(tasks, minutes):
    """Exact 0/1 knapsack. A virtual final break cancels the first surcharge."""
    if type(minutes) is not int or not 5 <= minutes <= 480:
        raise ValueError("Time budget must be 5–480 minutes")
    cap = minutes + BREAK
    # At equal value prefer fewer occupied minutes, then earlier task IDs.
    best = [(0, 0, ())] * (cap + 1)
    for t in sorted(tasks, key=lambda r: r["id"]):
        cost = t["minutes"] + BREAK
        for b in range(cap, cost - 1, -1):
            score, negative_cost, ids = best[b - cost]
            choice = (score + t["priority"], negative_cost - cost, ids + (-t["id"],))
            best[b] = max(best[b], choice)
    value, _, selected = best[-1]
    picked = {-n for n in selected}
    chosen = sorted(
        (t for t in tasks if t["id"] in picked), key=lambda t: (-t["priority"], t["id"])
    )
    blocks = []
    used = 0
    for t in chosen:
        if blocks:
            used += BREAK
        blocks.append({**t, "offset": used})
        used += t["minutes"]
    return {
        "minutes": minutes,
        "used": used,
        "score": value,
        "blocks": blocks,
        "deferred": [t["id"] for t in tasks if t["id"] not in picked],
    }


class Desk:
    def __init__(self, path, demo=False):
        self.path = path
        with self.session() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS meta (version INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS items (
              id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, title TEXT,
              minutes INTEGER, priority INTEGER, done INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS drafts (
              id TEXT PRIMARY KEY, version INTEGER, data TEXT, status TEXT, stamp TEXT);
            CREATE TABLE IF NOT EXISTS turns (
              id INTEGER PRIMARY KEY, question TEXT, answer TEXT, trace TEXT, stamp TEXT,
              draft_id TEXT REFERENCES drafts(id));
            """)
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM meta").fetchone():
                db.execute("INSERT INTO meta VALUES(0)")
                if demo:
                    db.executemany(
                        "INSERT INTO items(kind,title,minutes,priority) VALUES(?,?,?,?)",
                        [
                            ("task", "复核 Agent 调用链", 35, 5),
                            ("task", "打磨作品集首页", 40, 4),
                            ("task", "整理访谈笔记", 20, 3),
                            ("task", "录制演示视频", 50, 4),
                            ("note", "演示偏好：先放工作流，再展示实现细节。", 0, 0),
                        ],
                    )

    @contextmanager
    def session(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def snapshot(self):
        with self.session() as db:
            db.execute("BEGIN")
            version = db.execute("SELECT version FROM meta").fetchone()[0]
            tasks = [
                dict(r)
                for r in db.execute(
                    "SELECT * FROM items WHERE kind='task' AND done=0 ORDER BY priority DESC,id"
                )
            ]
            notes = [
                dict(r)
                for r in db.execute(
                    "SELECT * FROM items WHERE kind='note' ORDER BY id DESC"
                )
            ]
            drafts = []
            plan = None
            for r in db.execute(
                "SELECT * FROM drafts WHERE status IN ('pending','approved') ORDER BY rowid DESC"
            ):
                if r["status"] == "pending":
                    data = json.loads(r["data"])
                    drafts.append(
                        {
                            "id": r["id"],
                            "stale": data["kind"] in {"complete", "plan"}
                            and r["version"] != version,
                            "data": data,
                        }
                    )
                elif plan is None:
                    data = json.loads(r["data"])
                    if data["kind"] == "plan":
                        plan = {
                            **data,
                            "id": r["id"],
                            "outdated": r["version"] + 1 != version,
                        }
            turns = [
                dict(r) | {"trace": json.loads(r["trace"])}
                for r in db.execute(
                    "SELECT t.*, d.status AS decision FROM turns t "
                    "LEFT JOIN drafts d ON d.id=t.draft_id ORDER BY t.id DESC LIMIT 20"
                )
            ]
            return dict(
                version=version,
                tasks=tasks,
                notes=notes,
                drafts=drafts,
                plan=plan,
                turns=turns[::-1],
            )

    def record(self, version, question, answer, trace, proposal):
        with self.session() as db:
            db.execute("BEGIN IMMEDIATE")
            draft_id = None
            if proposal:
                draft_id = uuid4().hex
                if (
                    proposal["kind"] in {"plan", "complete"}
                    and db.execute("SELECT version FROM meta").fetchone()[0] != version
                ):
                    raise Conflict("任务已更新，请重新计算。")
                db.execute(
                    "INSERT INTO drafts VALUES(?,?,?,?,?)",
                    (
                        draft_id,
                        version,
                        json.dumps(proposal, ensure_ascii=False),
                        "pending",
                        clock().isoformat(),
                    ),
                )
            db.execute(
                "INSERT INTO turns(question, answer, trace, stamp, draft_id) VALUES(?,?,?,?,?)",
                (question, answer, json.dumps(trace), clock().isoformat(), draft_id),
            )

    def decide(self, ident, accept):
        with self.session() as db:
            db.execute("BEGIN IMMEDIATE")
            r = db.execute(
                "SELECT * FROM drafts WHERE id=? AND status='pending'", (ident,)
            ).fetchone()
            if not r:
                raise Conflict("该提案已经处理或不存在。")
            data = json.loads(r["data"])
            if accept:
                if (
                    data["kind"] in {"plan", "complete"}
                    and db.execute("SELECT version FROM meta").fetchone()[0]
                    != r["version"]
                ):
                    raise Conflict("工作区已更新，请丢弃旧提案并重新生成。")
                if data["kind"] in ("note", "task"):
                    db.execute(
                        "INSERT INTO items(kind,title,minutes,priority) VALUES(?,?,?,?)",
                        (
                            data["kind"],
                            data["title"],
                            data.get("minutes", 0),
                            data.get("priority", 0),
                        ),
                    )
                elif data["kind"] == "complete":
                    if (
                        db.execute(
                            "UPDATE items SET done=1 WHERE kind='task' AND done=0 AND id=?",
                            (data["task_id"],),
                        ).rowcount
                        != 1
                    ):
                        raise Conflict("任务已发生变化。")
                elif data["kind"] == "plan":
                    data["start"] = (
                        clock().replace(second=0) + timedelta(minutes=1)
                    ).isoformat()
                else:
                    raise ValueError("Unknown operation")
                if data["kind"] != "note":
                    db.execute("UPDATE meta SET version=version+1")
            db.execute(
                "UPDATE drafts SET status=?,data=? WHERE id=?",
                (
                    "approved" if accept else "rejected",
                    json.dumps(data, ensure_ascii=False),
                    ident,
                ),
            )


def calendar_bytes(plan):
    def stamp(d):
        return d.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")

    def escape(text):
        return (
            text.replace("\\", "\\\\")
            .replace("\r", "")
            .replace("\n", "\\n")
            .replace(";", "\\;")
            .replace(",", "\\,")
        )

    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//HengPilot//Focus Blocks//EN"]
    base = datetime.fromisoformat(plan["start"])
    for t in plan["blocks"]:
        start = base + timedelta(minutes=t["offset"])
        end = start + timedelta(minutes=t["minutes"])
        lines += [
            "BEGIN:VEVENT",
            f"UID:{plan['id']}-{t['id']}@hengpilot.local",
            "DTSTAMP:" + stamp(base),
            "DTSTART:" + stamp(start),
            "DTEND:" + stamp(end),
            "SUMMARY:" + escape(t["title"]),
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    # Fold physical lines at 75 octets without splitting UTF-8 code points.
    out = []
    for line in lines:
        part = ""
        for ch in line:
            if len((part + ch).encode()) > 75:
                out.append(part)
                part = " "
            part += ch
        out.append(part)
    return ("\r\n".join(out) + "\r\n").encode()
