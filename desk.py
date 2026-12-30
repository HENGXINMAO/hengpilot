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
        self.demo = demo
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
            CREATE TABLE IF NOT EXISTS threads(
              id TEXT PRIMARY KEY,title TEXT,stamp TEXT,pinned INTEGER DEFAULT 0,
              archived INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS docs(
              title TEXT PRIMARY KEY,body TEXT NOT NULL,revision INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS reminders(
              id TEXT PRIMARY KEY,title TEXT,due TEXT,repeat TEXT,offset INTEGER);
            """)
            db.execute("BEGIN IMMEDIATE")
            if "thread" not in {
                r["name"] for r in db.execute("PRAGMA table_info(turns)")
            }:
                db.execute(
                    "ALTER TABLE turns ADD COLUMN thread TEXT NOT NULL DEFAULT 'main'"
                )
            db.execute("CREATE INDEX IF NOT EXISTS thread_turns ON turns(thread,id)")
            db.execute("CREATE INDEX IF NOT EXISTS draft_turn ON turns(draft_id)")
            db.execute(
                "INSERT OR IGNORE INTO threads(id,title,stamp) VALUES('main','默认对话',?)",
                (clock().isoformat(),),
            )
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

    def edit_thread(self, op, ident, title=None):
        with self.session() as db:
            db.execute("BEGIN IMMEDIATE")
            if op != "new":
                target = db.execute(
                    "SELECT * FROM threads WHERE id=?", (ident,)
                ).fetchone()
                if not target:
                    raise Conflict("对话不存在。")
            if op == "rename":
                db.execute(
                    "UPDATE threads SET title=? WHERE id=?", (clean(title, 60), ident)
                )
            elif op == "pin":
                db.execute("UPDATE threads SET pinned=1-pinned WHERE id=?", (ident,))
            elif op == "archive":
                db.execute(
                    "UPDATE threads SET archived=1-archived WHERE id=?", (ident,)
                )
                if not target["archived"]:
                    other = db.execute(
                        "SELECT id FROM threads WHERE archived=0 ORDER BY stamp DESC,rowid DESC LIMIT 1"
                    ).fetchone()
                    if other:
                        return other[0]
                    op = "new"
            elif op == "select":
                if target["archived"]:
                    raise Conflict("请先恢复会话。")
            elif op != "new":
                raise ValueError()
            if op == "new":
                ident = uuid4().hex
                db.execute(
                    "INSERT INTO threads(id,title,stamp) VALUES(?,'新对话',?)",
                    (ident, clock().isoformat()),
                )
            return ident

    def reminder(self, ident, when, op):
        with self.session() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT * FROM reminders WHERE id=? AND due=?", (ident, when)
            ).fetchone()
            if not row:
                raise Conflict("提醒已更新。")
            due = datetime.fromisoformat(when)
            if op == "cancel":
                db.execute("DELETE FROM reminders WHERE id=?", (ident,))
                return
            if op != "ack" or due > clock():
                raise ValueError()
            if row["repeat"] == "once":
                db.execute("DELETE FROM reminders WHERE id=?", (ident,))
                return
            step = timedelta(days=7 if row["repeat"] == "weekly" else 1)
            now = clock()
            # Coalesce missed occurrences. Keep the original wall-clock time.
            due += step * ((now - due) // step + 1)
            if row["repeat"] == "weekdays":
                while (due + timedelta(minutes=row["offset"])).weekday() >= 5:
                    due += timedelta(days=1)
            db.execute(
                "UPDATE reminders SET due=? WHERE id=?", (due.isoformat(), ident)
            )

    def snapshot(self, thread=None):
        with self.session() as db:
            db.execute("BEGIN")
            threads = [
                dict(r)
                for r in db.execute(
                    "SELECT * FROM threads ORDER BY pinned DESC,stamp DESC,rowid DESC"
                )
            ]
            if thread is None:
                thread = next(r["id"] for r in threads if not r["archived"])
            if not any(t["id"] == thread and not t["archived"] for t in threads):
                raise Conflict("此对话已归档或不存在，请重新打开工作台。")
            files = [
                dict(r) for r in db.execute("SELECT * FROM docs ORDER BY rowid DESC")
            ]
            reminders = [
                dict(r)
                for r in db.execute(
                    'SELECT id,title,due AS "when",repeat FROM reminders ORDER BY due'
                )
            ]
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
                "SELECT d.* FROM drafts d JOIN turns t ON d.id=t.draft_id "
                "WHERE (d.status='pending' AND t.thread=?) OR (d.status='approved' AND json_extract(d.data,'$.kind')='plan') ORDER BY d.rowid DESC",
                (thread,),
            ):
                if r["status"] == "pending":
                    data = json.loads(r["data"])
                    drafts.append(
                        {
                            "id": r["id"],
                            "stale": (
                                data["kind"] in {"complete", "plan"}
                                and r["version"] != version
                            )
                            or (
                                data["kind"] == "file"
                                and revision(db, data["title"]) != data["revision"]
                            ),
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
                    "LEFT JOIN drafts d ON d.id=t.draft_id WHERE t.thread=? ORDER BY t.id DESC",
                    (thread,),
                )
            ]
            return dict(
                version=version,
                tasks=tasks,
                notes=notes,
                drafts=drafts,
                plan=plan,
                turns=turns[::-1],
                thread=thread,
                threads=threads,
                files=files,
                reminders=reminders,
                demo=self.demo,
            )

    def record(self, version, question, answer, trace, proposal, thread="main"):
        with self.session() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT title FROM threads WHERE id=? AND archived=0", (thread,)
            ).fetchone()
            if not row:
                raise Conflict("对话已归档。")
            name = row["title"]
            if (
                name in ("新对话", "默认对话")
                and not db.execute(
                    "SELECT 1 FROM turns WHERE thread=? LIMIT 1", (thread,)
                ).fetchone()
            ):
                name = " ".join(question.split())[:30]
            db.execute(
                "UPDATE threads SET title=?,stamp=? WHERE id=?",
                (name, clock().isoformat(), thread),
            )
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
                "INSERT INTO turns(question, answer, trace, stamp, draft_id, thread) VALUES(?,?,?,?,?,?)",
                (
                    question,
                    answer,
                    json.dumps(trace),
                    clock().isoformat(),
                    draft_id,
                    thread,
                ),
            )

    def decide(self, ident, accept, thread="main"):
        with self.session() as db:
            db.execute("BEGIN IMMEDIATE")
            r = db.execute(
                "SELECT d.* FROM drafts d JOIN turns t ON d.id=t.draft_id WHERE d.id=? AND d.status='pending' AND t.thread=?",
                (ident, thread),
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
                elif data["kind"] == "file":
                    if revision(db, data["title"]) != data["revision"]:
                        raise Conflict("文档已修改。请先丢弃旧提案。")
                    db.execute(
                        "INSERT INTO docs VALUES(?,?,?) ON CONFLICT(title) DO UPDATE SET body=excluded.body,revision=excluded.revision",
                        (data["title"], data["body"], data["revision"] + 1),
                    )
                elif data["kind"] == "reminder":
                    if datetime.fromisoformat(data["when"]) <= clock():
                        raise Conflict("提醒时间已过，请重新创建。")
                    db.execute(
                        "INSERT INTO reminders VALUES(?,?,?,?,?)",
                        (
                            ident,
                            data["title"],
                            data["when"],
                            data["repeat"],
                            data["offset"],
                        ),
                    )
                else:
                    raise ValueError("Unknown operation")
                if data["kind"] in ("task", "complete", "plan"):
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


def clean(v, limit, *, lines=False):
    if not isinstance(v, str) or "\0" in v:
        raise ValueError()
    v = v.strip() if lines else " ".join(v.split())
    if not 0 < len(v) <= limit:
        raise ValueError()
    v.encode("utf-8")
    return v


def number(v, lo, hi):
    if type(v) is not int or not lo <= v <= hi:
        raise ValueError()
    return v


def revision(db, title):
    row = db.execute("SELECT revision FROM docs WHERE title=?", (title,)).fetchone()
    return row[0] if row else 0


def prepare(data, state):
    """Normalize both UI and model proposals before they reach the approval queue."""
    if not isinstance(data, dict):
        raise ValueError()
    kind = data.get("kind")
    if kind == "complete":
        ident = number(data.get("task_id"), 1, 2**63 - 1)
        task = next((t for t in state["tasks"] if t["id"] == ident), None)
        if not task:
            raise Conflict("该待办不存在或已经完成。")
        return dict(kind=kind, title=task["title"], task_id=ident)
    title = clean(data.get("title"), 100 if kind == "file" else 160)
    draft = dict(kind=kind, title=title)
    if kind == "task":
        draft.update(
            minutes=number(data.get("minutes"), 5, 480),
            priority=number(data.get("priority"), 1, 5),
        )
    elif kind == "file":
        version = number(data.get("revision"), 0, 2**53 - 1)
        if (
            next((f["revision"] for f in state["files"] if f["title"] == title), 0)
            != version
        ):
            raise Conflict("同名文档已存在或版本已更新。请打开最新版本再编辑。")
        draft.update(body=clean(data.get("body"), 8000, lines=True), revision=version)
    elif kind == "reminder":
        offset = number(data.get("offset", 0), -840, 840)
        due = datetime.fromisoformat(clean(data.get("when"), 40))
        if not due.tzinfo:
            due = (due - timedelta(minutes=offset)).replace(tzinfo=UTC)
        due = due.astimezone(UTC).replace(microsecond=0)
        repeat = data.get("repeat", "once")
        if repeat not in (
            "once",
            "daily",
            "weekdays",
            "weekly",
        ) or not clock() < due < clock() + timedelta(days=3653):
            raise ValueError("Invalid reminder")
        if repeat == "weekdays":
            while (due + timedelta(minutes=offset)).weekday() >= 5:
                due += timedelta(days=1)
        draft.update(when=due.isoformat(), offset=offset, repeat=repeat)
    elif kind != "note":
        raise ValueError()
    return draft
