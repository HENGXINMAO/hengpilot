import { render, type ComponentChildren } from "preact";
import { useEffect, useRef, useState } from "preact/hooks";
import {
  ArrowUp,
  ArrowUpRight,
  ArrowDown,
  Archive,
  ArchiveRestore,
  Bell,
  BookOpen,
  CalendarDays,
  Check,
  ChevronDown,
  ChevronRight,
  ChevronsUpDown,
  Circle,
  ClipboardList,
  Clock,
  Cloud,
  Copy,
  Download,
  FileText,
  FolderOpen,
  Globe,
  Inbox,
  KeyRound,
  ListChecks,
  Menu,
  MessageSquare,
  Minus,
  Moon,
  MoreHorizontal,
  PanelLeft,
  PanelRight,
  Paperclip,
  PenLine,
  Pin,
  Plus,
  Search,
  Settings2,
  Square,
  SquarePen,
  Sun,
  Users,
  X,
  Zap,
} from "lucide-preact";

type Item = {
  id: number;
  title: string;
  minutes: number;
  priority: number;
  offset: number;
};
type DraftData = {
  kind: string;
  title: string;
  blocks: Item[];
  minutes: number;
  used: number;
  priority: number;
  when: string;
  repeat: string;
  body: string;
  start: string;
  outdated: boolean;
  id: string;
};
type Thread = {
  id: string;
  title: string;
  archived: number;
  pinned: number;
  stamp: string;
};
type Turn = {
  id: number;
  question: string;
  answer: string;
  decision: string;
  stamp: string;
  trace: {
    tools: { tool: string; ms: number }[];
    engine?: string;
    structure: object;
    skill?: string;
    reviews?: string[];
  };
};
type Draft = { id: string; stale: boolean; data: DraftData };
type FileNote = { title: string; body: string; revision: number };
type Reminder = { id: string; title: string; when: string; repeat: string };
type State = {
  thread: string;
  threads: Thread[];
  tasks: Item[];
  notes: Item[];
  drafts: Draft[];
  turns: Turn[];
  plan?: DraftData;
  files: FileNote[];
  reminders: Reminder[];
  mode: string;
  model: string;
  skills: string[];
  mcp: boolean;
  demo: boolean;
};
type Mode = "rules" | "server" | "deepseek";
const modes = {
  chat: "助手",
  brief: "今日简报",
  team: "双人评审",
  write: "起草文档",
  web: "联网查阅",
  mcp: "MCP 工具",
};
const labels: Record<string, string> = {
  task: "新增待办",
  note: "保存记忆",
  complete: "完成待办",
  plan: "专注计划",
  file: "保存文档",
  reminder: "设置提醒",
};
const repeatText: Record<string, string> = {
  once: "仅一次",
  daily: "每天",
  weekdays: "工作日",
  weekly: "每周",
};
const skills: Record<string, string> = {
  brief: "结合待办和提醒，整理今天值得优先做的事。",
  team: "给出目标，让策划和审阅两个角色独立提出意见。",
  write: "描述要写的内容，确认后存到文档。",
  web: "仅输入公开的 HTTPS 地址或搜索关键词。将发起外部请求。",
  mcp: "此轮只使用已配置的外部工具，可能直接执行操作。",
};
const fmt = (date: string | number, full = false) =>
  new Date(date).toLocaleString("zh-CN", {
    ...(full ? { month: "numeric", day: "numeric" } : {}),
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
const save = (name: string, txt: string) => {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(
    new Blob([txt], { type: "text/plain;charset=utf-8" }),
  );
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 2000);
};
const dateInput = (d: Date) =>
  new Date(+d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
const headers = { "X-HengPilot": "desk", "Content-Type": "application/json" };
async function api(path: string, data?: object) {
  const res = await fetch(
    "/api/" + path,
    data
      ? { method: "POST", headers, body: JSON.stringify(data) }
      : { cache: "no-store" },
  );
  if (!res.ok)
    throw Error(
      (await res.json().catch(() => ({}))).error ||
        "无法完成请求，请稍后重试。",
    );
  return res;
}
function Brand() {
  return (
    <svg class="logo" viewBox="0 0 34 34" aria-hidden="true">
      <rect x="1" y="1" width="32" height="32" rx="10" fill="currentColor" />
      <path
        d="M7 24 12 10H16L14 15H21L23 10H27L22 24H18L20 18H13L11 24Z"
        fill="white"
      />
    </svg>
  );
}
function Icon({
  label,
  click,
  children,
  active = false,
  disabled = false,
}: {
  label: string;
  click: () => void;
  children: ComponentChildren;
  active?: boolean;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      class={"icon" + (active ? " active" : "")}
      title={label}
      aria-label={label}
      disabled={disabled}
      onClick={click}
    >
      {children}
    </button>
  );
}
function CopyButton({ text }: { text: string }) {
  const [ok, set] = useState(false);
  return (
    <Icon
      label={ok ? "已复制" : "复制"}
      click={async () => {
        try {
          await navigator.clipboard.writeText(text);
          set(true);
          setTimeout(() => set(false), 1600);
        } catch {
          window.prompt("复制以下内容", text);
        }
      }}
    >
      {ok ? <Check /> : <Copy />}
    </Icon>
  );
}
function Row({
  label,
  icon,
  click,
  aside,
}: {
  label: string;
  icon: ComponentChildren;
  click: () => void;
  aside?: ComponentChildren;
}) {
  return (
    <button class="row" type="button" onClick={click}>
      {icon}
      <span>{label}</span>
      {aside}
    </button>
  );
}
function Modal({
  title,
  close,
  children,
}: {
  title: string;
  close: () => void;
  children: ComponentChildren;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
    return () => ref.current?.close();
  }, []);
  return (
    <dialog
      ref={ref}
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
      aria-label={title}
    >
      <div class="sheet">
        <div class="line">
          <h2>{title}</h2>
          <Icon label="关闭" click={close}>
            <X />
          </Icon>
        </div>
        {children}
      </div>
    </dialog>
  );
}
// Render a small, deliberately non-HTML subset. Never attach model-generated HTML.
function Rich({ text }: { text: string }) {
  const inline = (s: string) =>
    s
      .split(/(\*\*[^*]+\*\*|\x60[^\x60]+\x60)/g)
      .map((x, i) =>
        x.startsWith("**") ? (
          <strong key={i}>{x.slice(2, -2)}</strong>
        ) : x.startsWith("\x60") ? (
          <code key={i}>{x.slice(1, -1)}</code>
        ) : (
          x
        ),
      );
  return (
    <div class="rich">
      {text.split(/\x60{3}/g).map((part, i) => {
        if (i % 2) {
          let code = part.replace(/^[\w+#.-]*\n/, "");
          return (
            <div class="code" key={i}>
              <CopyButton text={code} />
              <pre>{code}</pre>
            </div>
          );
        }
        return part
          .trim()
          .split("\n")
          .map((s, j) =>
            /^#{1,4} /.test(s) ? (
              <h3>{inline(s.replace(/^#+ /, ""))}</h3>
            ) : /^[-*] /.test(s) ? (
              <div class="point">{inline(s.slice(2))}</div>
            ) : (
              <div>{s ? inline(s) : <br />}</div>
            ),
          );
      })}
    </div>
  );
}
function Message({ row, reuse }: { row: Turn; reuse: (v: string) => void }) {
  return (
    <article>
      <div class="mine">
        {row.question}
        <Icon label="编辑并重新发送" click={() => reuse(row.question)}>
          <PenLine />
        </Icon>
      </div>
      <div class="author">
        <Brand />
        HengPilot{" "}
        <small>
          {row.trace.engine} · {fmt(row.stamp)}
        </small>
      </div>
      {row.trace.tools.length > 0 && (
        <details>
          <summary>{row.trace.tools.map((t) => t.tool).join(" → ")}</summary>
          {row.trace.tools.map((t) => (
            <div>
              {t.tool} · {t.ms} ms
            </div>
          ))}
          <button
            class="link"
            onClick={() =>
              save(
                "trace-" + row.id + ".json",
                JSON.stringify(row.trace.structure, null, 2),
              )
            }
          >
            下载 TurnFence 轨迹
          </button>
        </details>
      )}
      {row.trace.reviews?.map((v, i) => (
        <details>
          <summary>{i ? "审阅意见" : "执行方案"}</summary>
          <Rich text={v} />
        </details>
      ))}
      <Rich text={row.answer} />
      <div class="actions">
        <CopyButton text={row.answer} />
        <Icon
          label="下载 Markdown"
          click={() => save("reply-" + row.id + ".md", row.answer)}
        >
          <Download />
        </Icon>
        {row.decision && (
          <small>
            {
              (
                {
                  approved: "已确认",
                  rejected: "已丢弃",
                  pending: "待确认",
                } as Record<string, string>
              )[row.decision]
            }
          </small>
        )}
      </div>
    </article>
  );
}
function Blocks({ data: d }: { data: DraftData }) {
  return (
    <div class="blocks">
      {d.blocks.map((b) => (
        <div class="line">
          <span>
            {d.start && (
              <time>{fmt(Date.parse(d.start) + b.offset * 60000)}　</time>
            )}
            {b.title}
          </span>
          <small>{b.minutes} 分钟</small>
        </div>
      ))}
      <small>
        已安排 {d.used} 分钟 · 还剩 {d.minutes - d.used} 分钟
      </small>
    </div>
  );
}
function Approval({
  draft,
  decide,
}: {
  draft: Draft;
  decide: (accept: boolean) => void;
}) {
  const d = draft.data;
  return (
    <section class="proposal">
      <strong>
        {draft.stale ? "内容已更新，请丢弃旧版本后重试" : labels[d.kind]}
      </strong>
      {d.kind === "plan" ? (
        <Blocks data={d} />
      ) : (
        <p>
          {d.title}
          {d.kind === "task"
            ? " · " + d.minutes + " 分钟 · P" + d.priority
            : ""}
          {d.when
            ? " · " + fmt(d.when, true) + " · " + repeatText[d.repeat]
            : ""}
        </p>
      )}
      {d.kind === "file" && (
        <div class="review">
          <Rich text={d.body} />
        </div>
      )}
      <div class="buttons">
        <button onClick={() => decide(false)}>丢弃</button>
        {!draft.stale && (
          <button class="solid" onClick={() => decide(true)}>
            确认
          </button>
        )}
      </div>
    </section>
  );
}
function Illustration() {
  return (
    <svg class="still" viewBox="0 0 205 107" aria-hidden="true">
      <g
        fill="none"
        stroke="currentColor"
        stroke-linejoin="round"
        stroke-linecap="round"
        stroke-width="1.7"
      >
        <path d="M7 95Q63 93 198 95M33 101H98M149 101H181" opacity=".24" />
        <path
          fill="var(--paper)"
          d="M20 83L82 75 103 84 103 93H26Q17 93 20 83Z"
        />
        <path d="M20 84H103M24 88H97" opacity=".7" />
        <path fill="var(--wash)" d="M32 80L51 72H103L95 84H33Z" />
        <path d="M34 80H94L102 72M94 80V83" />
        <path d="M69 69L42 43 74 14M73 70 49 43 78 18M61 72Q70 65 81 72" />
        <circle cx="45" cy="43" r="4" fill="var(--paper)" />
        <path
          fill="var(--inkblue)"
          d="M72 18Q71 7 83 11L92 19Q102 19 112 35L80 49Q71 36 78 26Z"
        />
        <path d="M81 48L111 35M92 45Q99 54 105 40" fill="#f2be67" />
        <path
          stroke="var(--inkblue)"
          d="M101 55L103 61M112 49L119 54M117 41L126 42"
        />
        <path
          d="M129 69Q113 66 119 79Q123 84 133 83M129 64Q128 88 136 94H155Q163 85 162 64Z"
          fill="var(--wash)"
        />
        <ellipse cx="145.5" cy="64" rx="16.5" ry="3" fill="var(--paper)" />
        <path d="M139 57Q134 52 139 46M149 54Q154 48 150 41" opacity=".55" />
        <path
          d="M171 77Q177 70 180 51M179 64Q163 62 168 52Q177 53 179 64M180 58Q179 40 190 42Q192 52 180 58M178 72Q183 58 195 62Q191 72 178 72"
          fill="var(--wash)"
        />
        <path
          fill="var(--paper)"
          d="M164 75H188L185 94H168ZM163 75H189V79H163Z"
        />
        <path d="M172 83L173 90M178 83V90" />
      </g>
    </svg>
  );
}

function App() {
  const [s, set] = useState<State | null>(null),
    [error, fail] = useState(""),
    [modal, open] = useState(""),
    [pending, wait] = useState(false);
  const [thin, resize] = useState(innerWidth < 1020),
    [nav, showNav] = useState(innerWidth >= 1020),
    [rail, showRail] = useState(innerWidth >= 1150),
    [tab, select] = useState(0);
  const [text, edit] = useState(""),
    [q, search] = useState(""),
    [skill, choose] = useState("chat"),
    [key, auth] = useState(""),
    [mode, switchMode] = useState<Mode>("rules");
  const [view, show] = useState<FileNote | null>(null),
    [live, stream] = useState(""),
    [prompt, echo] = useState(""),
    [phase, status] = useState(""),
    [dark, theme] = useState(
      localStorage.getItem("hp.scheme")
        ? localStorage.getItem("hp.scheme") === "dark"
        : matchMedia("(prefers-color-scheme: dark)").matches,
    );
  const [now, tick] = useState(Date.now()),
    [below, scrollBtn] = useState(false);
  const box = useRef<HTMLTextAreaElement>(null),
    feed = useRef<HTMLDivElement>(null),
    up = useRef<HTMLInputElement>(null),
    abort = useRef<AbortController | null>(null),
    follow = useRef(true),
    lock = useRef(false),
    buffers = useRef(new Map<string, string>()),
    notified = useRef(new Set<string>());
  const close = () => open(""),
    narrow = () => {
      if (thin) {
        showNav(false);
        showRail(false);
      }
    };
  const focus = (v: string) => {
    close();
    narrow();
    edit(v);
    box.current?.focus();
  };
  const goBottom = () => {
    follow.current = true;
    if (feed.current) feed.current.scrollTop = feed.current.scrollHeight;
  };
  const active = s?.threads.find((t) => t.id === s.thread),
    threads = s?.threads || [],
    due = s?.reminders.filter((r) => Date.parse(r.when) <= now) || [];
  const model =
    mode === "server"
      ? s?.model
      : mode === "deepseek"
        ? "DeepSeek Flash"
        : "指令模式";
  const engine = mode !== "rules";
  const busy = (v: boolean) => {
    lock.current = v;
    wait(v);
  };
  function update(next: State) {
    if (s && next.thread !== s.thread) {
      buffers.current.set(s.thread, text);
      edit(buffers.current.get(next.thread) || "");
      choose("chat");
      follow.current = true;
    }
    set(next);
  }
  async function mutate(path: string, data?: object) {
    if (lock.current) return;
    busy(true);
    fail("");
    try {
      const res = await api(path, data);
      const next: State = await res.json();
      if (!s) switchMode(next.mode === "rules" ? "rules" : "server");
      update(next);
      close();
      if (next.thread !== s?.thread) {
        narrow();
        search("");
      }
      if (path === "propose") {
        narrow();
        follow.current = true;
      }
      return true;
    } catch (e) {
      fail((e as Error).message);
      close();
      if (s)
        try {
          set(await (await api("state?thread=" + s.thread)).json());
        } catch {}
    } finally {
      busy(false);
    }
  }
  const thread = (op: string, id = s?.thread, title?: string) =>
    mutate("thread", { thread: s?.thread, op, id, title });
  const propose = (data: object) =>
    mutate("propose", { thread: s?.thread, data });
  async function send(value = text) {
    if (!s || lock.current || !value.trim()) return;
    const question = value.trim();
    const ctrl = new AbortController();
    abort.current = ctrl;
    follow.current = true;
    busy(true);
    fail("");
    echo(question);
    stream("");
    status(engine ? "等待模型响应…" : "正在处理…");
    narrow();
    try {
      const response = await fetch("/api/stream", {
        method: "POST",
        headers,
        body: JSON.stringify({
          text: question,
          thread: s.thread,
          mode,
          skill,
          key: mode === "deepseek" ? key : undefined,
          offset: -new Date().getTimezoneOffset(),
        }),
        signal: ctrl.signal,
      });
      if (!response.ok)
        throw Error(
          (await response.json().catch(() => ({}))).error || "请求失败",
        );
      const reader = response.body!.getReader(),
        decoder = new TextDecoder();
      let buf = "",
        finished = false;
      for (;;) {
        const { done, value: chunk } = await reader.read();
        if (done) break;
        buf += decoder.decode(chunk, { stream: true });
        const lines = buf.split("\n");
        buf = lines.pop() || "";
        for (const line of lines) {
          if (!line) continue;
          const item = JSON.parse(line);
          if (item.error) throw Error(item.error);
          if (item.delta) {
            stream((old) => old + item.delta);
            status("");
          }
          if (item.progress) status(item.progress);
          if (item.state) {
            update(item.state);
            finished = true;
            choose("chat");
            edit((prev) => (prev === value ? "" : prev));
            buffers.current.delete(s.thread);
          }
        }
      }
      if (!finished) throw Error("连接已中断，请重新发送。");
    } catch (e) {
      fail(ctrl.signal.aborted ? "已停止生成。" : (e as Error).message);
    } finally {
      busy(false);
      abort.current = null;
      echo("");
      stream("");
      status("");
    }
  }
  useEffect(() => {
    mutate("state");
    const interval = setInterval(() => tick(Date.now()), 15000);
    const keydown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        if (innerWidth < 1020) {
          showNav(false);
          showRail(false);
        }
        return;
      }
      if (
        (e.ctrlKey || e.metaKey) &&
        e.key.toLowerCase() === "k" &&
        !document.querySelector("dialog[open]")
      ) {
        e.preventDefault();
        showNav(true);
        if (innerWidth < 1020) showRail(false);
        setTimeout(() => document.getElementById("find")?.focus(), 1);
      }
    };
    let previousWidth = thin;
    const adjust = () => {
      const v = innerWidth < 1020;
      if (v !== previousWidth) {
        previousWidth = v;
        showRail(false);
        showNav(!v);
        resize(v);
      }
    };
    window.addEventListener("resize", adjust);
    document.addEventListener("keydown", keydown);
    return () => {
      clearInterval(interval);
      window.removeEventListener("resize", adjust);
      document.removeEventListener("keydown", keydown);
    };
  }, []);
  useEffect(() => {
    if (!("Notification" in window) || Notification.permission !== "granted")
      return;
    for (const r of due) {
      const id = r.id + r.when;
      if (!notified.current.has(id)) {
        notified.current.add(id);
        try {
          new Notification("HengPilot · 到点提醒", { body: r.title, tag: id });
        } catch {}
      }
    }
  }, [now, s]);
  useEffect(() => {
    if (follow.current) goBottom();
  }, [s, prompt, live, phase]);
  useEffect(() => {
    if (box.current) {
      box.current.style.height = "auto";
      box.current.style.height = Math.min(180, box.current.scrollHeight) + "px";
    }
  }, [text, s]);
  useEffect(() => {
    document.documentElement.dataset.scheme = dark ? "night" : "day";
    localStorage.setItem("hp.scheme", dark ? "dark" : "light");
  }, [dark]);
  if (!s)
    return (
      <div class="wait">
        <Brand />
        {error || "正在打开工作台…"}
        {error && <button onClick={() => mutate("state")}>重试</button>}
      </div>
    );
  const blank = !s.turns.length && !prompt && !s.drafts.length;
  const tools = ["待办", "提醒", "记忆", "文档"];
  const tool = (n: number) => {
    select(n);
    showRail(true);
    if (thin) showNav(false);
    close();
  };
  const subtitle = new Date(now).toLocaleDateString("zh-CN", {
    month: "long",
    day: "numeric",
    weekday: "long",
  });
  const shortcuts = engine
    ? [
        "今天有哪些事值得先做？",
        "帮我安排 90 分钟的专注时间",
        "用三句话概括我最近记下的内容",
      ]
    : ["查看任务", "规划 90 分钟", "查找"];
  const sessions = threads.filter(
    (t) => !t.archived && t.title.toLowerCase().includes(q.toLowerCase()),
  );
  function form(evt: SubmitEvent) {
    evt.preventDefault();
    const f = new FormData(evt.target as HTMLFormElement),
      get = (k: string) => String(f.get(k) || "").trim(),
      title = get("title");
    if (modal === "rename") {
      thread("rename", s!.thread, title);
      return;
    }
    if (modal === "cloud") {
      const next = get("key");
      if (!next) return;
      auth(next);
      switchMode("deepseek");
      close();
      return;
    }
    if (modal === "reminder") {
      const d = new Date(get("when"));
      propose({
        kind: modal,
        title,
        when: d.toISOString(),
        repeat: get("repeat"),
        offset: -d.getTimezoneOffset(),
      });
      return;
    }
    if (modal === "file") {
      propose({
        kind: "file",
        title,
        body: get("body"),
        revision: view?.revision || 0,
      });
      return;
    }
    propose(
      modal === "task"
        ? {
            kind: "task",
            title,
            minutes: +get("minutes"),
            priority: +get("priority"),
          }
        : { kind: "note", title },
    );
  }
  async function attach(file?: File) {
    if (!file) return;
    try {
      if (file.size > 32000 || !/\.(txt|md|csv)$/i.test(file.name))
        throw Error("可导入 32 KB 以内的 TXT、Markdown 或 CSV 文件。");
      const body = await file.text();
      if (body.length > 8000 || body.includes("\0") || !body.trim())
        throw Error("请选择非空文本，最多 8000 字。");
      show({ title: file.name.slice(0, 100), body, revision: 0 });
      open("file");
    } catch (e) {
      fail((e as Error).message);
    } finally {
      if (up.current) up.current.value = "";
    }
  }
  const selectMode = (m: Mode) => {
    switchMode(m);
    choose("chat");
    close();
  };
  const list = (rows: Thread[]) =>
    rows.map((t) => (
      <div key={t.id} class={"session" + (s.thread === t.id ? " current" : "")}>
        <button
          disabled={pending}
          onClick={() => thread(t.archived ? "archive" : "select", t.id)}
        >
          {t.pinned ? <Pin /> : <MessageSquare />}
          <span>{t.title}</span>
        </button>
        {t.archived ? (
          <Icon label="恢复" click={() => thread("archive", t.id)}>
            <ArchiveRestore />
          </Icon>
        ) : (
          <Icon
            label={t.pinned ? "取消置顶" : "置顶"}
            click={() => thread("pin", t.id)}
          >
            <Pin />
          </Icon>
        )}
      </div>
    ));
  const ch = (mode: string) => {
    choose(mode);
    close();
    box.current?.focus();
  };
  return (
    <div class={"layout" + (thin ? " thin" : "")}>
      {thin && (rail || nav) && (
        <button class="veil" aria-label="收起侧栏" onClick={narrow} />
      )}
      {nav && (
        <aside class="nav">
          <div class="line brand">
            <div>
              <Brand />
              HengPilot
            </div>
            <Icon label="收起侧栏" click={() => showNav(false)}>
              <PanelLeft />
            </Icon>
          </div>
          <button class="new" disabled={pending} onClick={() => thread("new")}>
            <SquarePen />
            新建对话
            <Plus />
          </button>
          <label class="find">
            <Search />
            <input
              type="search"
              id="find"
              value={q}
              onInput={(e) => search(e.currentTarget.value)}
              placeholder="搜索对话"
              aria-label="搜索对话标题"
            />
            {!q && <kbd>Ctrl K</kbd>}
          </label>
          <div class="scroll">
            {sessions.some((t) => t.pinned === 1) && (
              <>
                <div class="section">置顶</div>
                {list(sessions.filter((t) => t.pinned === 1))}
              </>
            )}
            <div class="section">{q ? "搜索结果" : "最近对话"}</div>
            {list(sessions.filter((t) => !t.pinned))}
            {!sessions.length && <p class="muted">没有找到对话</p>}
          </div>
          <div class="bottom">
            <Row
              icon={<Archive />}
              label="已归档"
              click={() => open("archive")}
            />
            <Row
              icon={<Settings2 />}
              label="偏好设置"
              click={() => open("settings")}
              aside={<ChevronsUpDown />}
            />
          </div>
        </aside>
      )}
      <main>
        <header>
          <div class="left">
            {!nav && (
              <Icon
                label="显示对话"
                click={() => {
                  showNav(true);
                  if (thin) showRail(false);
                }}
              >
                <PanelLeft />
              </Icon>
            )}
            <button class="title" onClick={() => open("session")}>
              {active?.title || "新对话"}
              <ChevronDown />
            </button>
            {s.demo && <small class="tag">演示</small>}
          </div>
          <div class="left">
            {due.length > 0 && (
              <button class="due" onClick={() => tool(1)}>
                <Bell />
                {due.length}
              </button>
            )}
            <Icon
              label="新建对话"
              disabled={pending}
              click={() => thread("new")}
            >
              <SquarePen />
            </Icon>
            <Icon
              label={rail ? "收起工作区" : "打开工作区"}
              active={rail}
              click={() => {
                showRail(!rail);
                if (thin) showNav(false);
              }}
            >
              <PanelRight />
            </Icon>
          </div>
        </header>
        <div class={"body" + (blank ? " blank" : "")}>
          {!blank ? (
            <div
              ref={feed}
              class="feed"
              onScroll={(e) => {
                const a = e.currentTarget;
                follow.current =
                  a.scrollHeight - a.scrollTop - a.clientHeight < 90;
                scrollBtn(!follow.current);
              }}
            >
              <div class="column">
                {s.turns.map((row) => (
                  <Message key={row.id} row={row} reuse={focus} />
                ))}
                {s.drafts
                  .slice()
                  .reverse()
                  .map((d) => (
                    <Approval
                      key={d.id}
                      draft={d}
                      decide={(accept) =>
                        mutate("decide", { thread: s.thread, id: d.id, accept })
                      }
                    />
                  ))}
                {prompt && (
                  <article>
                    <div class="mine">{prompt}</div>
                    <div class="author">
                      <Brand />
                      HengPilot <small>{phase}</small>
                    </div>
                    <Rich text={live} />
                    <span class="caret" />
                  </article>
                )}
              </div>
            </div>
          ) : (
            <div class="intro column">
              <Illustration />
              <div class="eyedate">{subtitle}</div>
              <h1>
                {new Date(now).getHours() < 6
                  ? "夜深了"
                  : new Date(now).getHours() < 12
                    ? "上午好"
                    : new Date(now).getHours() < 18
                      ? "下午好"
                      : "晚上好"}
                ，从哪件事开始？
              </h1>
            </div>
          )}
          <div class="column dock">
            {!blank && below && (
              <button class="down" title="回到最新消息" onClick={goBottom}>
                <ArrowDown />
              </button>
            )}
            {error && (
              <div class="error" role="alert">
                {error}
                <Icon label="关闭" click={() => fail("")}>
                  <X />
                </Icon>
              </div>
            )}
            <form
              class="composer"
              onSubmit={(e) => {
                e.preventDefault();
                send();
              }}
            >
              {skill !== "chat" && (
                <div class="using">
                  {skills[skill] || "使用自定义技能 · " + skill}
                  <Icon label="退出技能" click={() => choose("chat")}>
                    <X />
                  </Icon>
                </div>
              )}
              <textarea
                ref={box}
                value={text}
                rows={blank ? 3 : 2}
                maxLength={4000}
                aria-label="给 HengPilot 的消息"
                placeholder={
                  skill === "web"
                    ? "输入关键词或公开网页地址"
                    : engine
                      ? "发消息，或选择一个技能…"
                      : "试试「添加 读书 30 分钟 P3」或「规划 90 分钟」"
                }
                onInput={(e) => edit(e.currentTarget.value)}
                onKeyDown={(e) => {
                  if (
                    e.key === "Enter" &&
                    !e.shiftKey &&
                    !e.isComposing &&
                    e.keyCode !== 229
                  ) {
                    e.preventDefault();
                    send();
                  }
                }}
              />
              <div class="line toolbar">
                <div class="left">
                  <Icon
                    label="导入文本到文档"
                    disabled={pending}
                    click={() => up.current?.click()}
                  >
                    <Paperclip />
                  </Icon>
                  <input
                    hidden
                    type="file"
                    accept=".txt,.md,.csv"
                    ref={up}
                    onChange={(e) => attach(e.currentTarget.files?.[0])}
                  />
                  <button
                    class="soft"
                    type="button"
                    disabled={pending}
                    onClick={() => open("skills")}
                  >
                    <Zap />
                    {skill === "chat"
                      ? "技能"
                      : modes[skill as keyof typeof modes] || skill}
                  </button>
                </div>
                <div class="left">
                  <button
                    type="button"
                    disabled={pending}
                    class="model"
                    onClick={() => open("settings")}
                  >
                    <span>{model}</span>
                    <ChevronDown />
                  </button>
                  {prompt ? (
                    <button
                      class="send"
                      type="button"
                      aria-label="停止生成"
                      onClick={() => abort.current?.abort()}
                    >
                      <Square />
                    </button>
                  ) : (
                    <button
                      class="send"
                      disabled={!text.trim() || pending}
                      aria-label="发送"
                    >
                      <ArrowUp />
                    </button>
                  )}
                </div>
              </div>
            </form>
            {blank ? (
              <div class="quick">
                {shortcuts.map((v, i) => (
                  <Row
                    icon={[<ListChecks />, <Clock />, <BookOpen />][i]}
                    label={
                      [
                        "梳理今天的待办",
                        "安排 90 分钟专注时间",
                        "回顾最近的记忆",
                      ][i]
                    }
                    click={() => send(v)}
                    aside={<ArrowUpRight />}
                  />
                ))}
                {!engine && (
                  <button class="link" onClick={() => open("settings")}>
                    <Cloud />
                    连接云端模型，开启自由对话
                  </button>
                )}
              </div>
            ) : (
              <small class="hint">
                {engine
                  ? "云端模型会收到本轮输入、近期对话和相关工具数据"
                  : "仅支持指令 · 可在设置中连接模型"}
                　·　Shift + Enter 换行
              </small>
            )}
          </div>
        </div>
      </main>

      {rail && (
        <aside class="rail">
          <div class="line railhead">
            <strong>工作区</strong>
            <Icon label="关闭工作区" click={() => showRail(false)}>
              <X />
            </Icon>
          </div>
          <div class="tabs">
            {tools.map((name, i) => (
              <button
                key={name}
                class={tab === i ? "selected" : ""}
                onClick={() => select(i)}
              >
                {name}
                {i === 1 && due.length > 0 && <i />}
              </button>
            ))}
          </div>
          <div class="scroll">
            {tab === 0 && s.plan && (
              <section class="plan">
                <strong>
                  <CalendarDays />
                  {s.plan.outdated ? "先前安排 · 待更新" : "专注计划"}
                </strong>
                <Blocks data={s.plan} />
                {!s.plan.outdated && (
                  <a
                    class="link"
                    download="HengPilot.ics"
                    href={"/calendar/" + s.plan.id}
                  >
                    下载日历 <Download />
                  </a>
                )}
              </section>
            )}
            <div class="line subgroup">
              <span>
                {
                  [
                    s.tasks.length +
                      " 项待办 · " +
                      s.tasks.reduce((n, v) => n + v.minutes, 0) +
                      " 分钟",
                    s.reminders.length + " 条提醒",
                    s.notes.length + " 条记忆",
                    s.files.length + " 篇文档",
                  ][tab]
                }
              </span>
              <Icon
                label={"新增" + tools[tab]}
                click={() => {
                  show(null);
                  open(["task", "reminder", "note", "file"][tab]);
                }}
              >
                <Plus />
              </Icon>
            </div>
            {tab === 0 && (
              <>
                {s.tasks.map((t) => (
                  <button
                    class="todo"
                    onClick={() => propose({ kind: "complete", task_id: t.id })}
                    title="提议完成"
                  >
                    <Circle />
                    <div>
                      {t.title}
                      <small>
                        {t.minutes} 分钟　
                        <span class={"p" + t.priority}>P{t.priority}</span>
                      </small>
                    </div>
                  </button>
                ))}
                {!s.tasks.length && (
                  <Quiet
                    icon={<ListChecks />}
                    label="清单还是空的"
                    btn="添加第一项待办"
                    click={() => open("task")}
                  />
                )}
                {s.tasks.length > 0 && (
                  <button class="link add" onClick={() => open("task")}>
                    <Plus />
                    添加待办
                  </button>
                )}
              </>
            )}
            {tab === 1 && (
              <>
                {s.reminders.map((r) => (
                  <div class="rem">
                    <div>
                      {r.title}
                      <small>
                        {fmt(r.when, true)} · {repeatText[r.repeat]}
                      </small>
                    </div>
                    {Date.parse(r.when) <= now ? (
                      <Icon
                        label="知道了"
                        click={() =>
                          mutate("reminder", {
                            thread: s.thread,
                            id: r.id,
                            op: "ack",
                            when: r.when,
                          })
                        }
                      >
                        <Check />
                      </Icon>
                    ) : (
                      <Icon
                        label="取消提醒"
                        click={() => {
                          if (confirm("停止这项提醒？"))
                            mutate("reminder", {
                              thread: s.thread,
                              id: r.id,
                              op: "cancel",
                              when: r.when,
                            });
                        }}
                      >
                        <X />
                      </Icon>
                    )}
                  </div>
                ))}
                {!s.reminders.length && (
                  <Quiet
                    icon={<Bell />}
                    label="还没有提醒"
                    btn="添加提醒"
                    click={() => open("reminder")}
                  />
                )}
                <p class="muted">
                  页面打开时提醒。关闭后错过的提醒会在下次打开时显示。
                </p>
                {"Notification" in window &&
                  Notification.permission === "default" && (
                    <button
                      class="link"
                      onClick={async () => {
                        await Notification.requestPermission();
                        tick(Date.now());
                      }}
                    >
                      启用浏览器通知
                    </button>
                  )}
              </>
            )}
            {tab === 2 && (
              <>
                {s.notes.map((n) => (
                  <div class="note">
                    {n.title}
                    <CopyButton text={n.title} />
                  </div>
                ))}
                {!s.notes.length && (
                  <Quiet
                    icon={<BookOpen />}
                    label="保存偏好和常用信息"
                    btn="记住一件事"
                    click={() => open("note")}
                  />
                )}
              </>
            )}
            {tab === 3 && (
              <>
                {s.files.map((f) => (
                  <Row
                    icon={<FileText />}
                    label={f.title}
                    click={() => {
                      show(f);
                      open("file");
                    }}
                    aside={<ChevronRight />}
                  />
                ))}
                {!s.files.length && (
                  <Quiet
                    icon={<FolderOpen />}
                    label="把文章或会议记录放在这里"
                    btn="新建文档"
                    click={() => {
                      show(null);
                      open("file");
                    }}
                  />
                )}
                <button class="link add" onClick={() => up.current?.click()}>
                  <Paperclip />
                  导入 TXT、MD 或 CSV
                </button>
              </>
            )}
          </div>
        </aside>
      )}
      {modal === "session" && (
        <Modal title={active?.title || "对话"} close={close}>
          <Row label="重命名" icon={<PenLine />} click={() => open("rename")} />
          <Row
            label={active?.pinned ? "取消置顶" : "置顶"}
            icon={<Pin />}
            click={() => thread("pin")}
          />
          <Row
            label="导出当前对话"
            icon={<Download />}
            click={() => {
              save(
                "HengPilot.md",
                s.turns
                  .map((t) => "## " + t.question + "\n\n" + t.answer)
                  .join("\n\n"),
              );
              close();
            }}
          />
          <Row
            label="归档对话"
            icon={<Archive />}
            click={() => thread("archive")}
          />
        </Modal>
      )}
      {modal === "archive" && (
        <Modal title="已归档" close={close}>
          {list(threads.filter((t) => t.archived))}
          {!threads.some((t) => t.archived) && (
            <p class="muted">暂无归档对话</p>
          )}
        </Modal>
      )}
      {modal === "settings" && (
        <Modal title="偏好设置" close={close}>
          <p class="muted">选择对话方式</p>
          <Row
            label="指令模式"
            icon={<ClipboardList />}
            click={() => selectMode("rules")}
            aside={mode === "rules" ? <Check /> : null}
          />
          {s.mode === "model" && (
            <Row
              label={s.model + " · 服务端配置"}
              icon={<Cloud />}
              click={() => selectMode("server")}
              aside={mode === "server" ? <Check /> : null}
            />
          )}
          <Row
            label="DeepSeek Flash"
            icon={<Cloud />}
            click={() => (key ? selectMode("deepseek") : open("cloud"))}
            aside={mode === "deepseek" ? <Check /> : <ChevronRight />}
          />
          {key && (
            <button
              class="link"
              onClick={() => {
                auth("");
                selectMode("rules");
              }}
            >
              断开并清除本页密钥
            </button>
          )}
          <p class="muted">
            云端会处理输入、近期对话和工具返回的内容，可能产生费用。各对话共享待办、提醒、记忆和文档。
          </p>
          <hr />
          <Row
            label={dark ? "切换浅色外观" : "切换深色外观"}
            icon={dark ? <Sun /> : <Moon />}
            click={() => theme(!dark)}
          />
          <Row
            label="指令与快捷键"
            icon={<BookOpen />}
            click={() => open("help")}
          />
        </Modal>
      )}
      {modal === "cloud" && (
        <Modal title="连接 DeepSeek Flash" close={close}>
          <form onSubmit={form}>
            <p>
              仅在你信任的 HengPilot
              实例上使用。密钥保留在本页内存中，每次发送时由服务端转发到
              api.deepseek.com。刷新后需要重新输入。
            </p>
            <label>
              API Key
              <input
                name="key"
                autoComplete="off"
                type="password"
                minLength={8}
                maxLength={512}
                required
              />
            </label>
            <small>保存不会发起请求。消息将使用你的 API 额度。</small>
            <button class="solid">使用此密钥</button>
          </form>
        </Modal>
      )}
      {modal === "help" && (
        <Modal title="指令与快捷键" close={close}>
          {[
            "查看任务",
            "规划 90 分钟",
            "添加 复盘 25 分钟 P4",
            "记住 周五上午留给写作",
            "查找 周五",
            "提醒 30 分钟后 休息",
            "完成 #2",
          ].map((v) => (
            <Row label={v} icon={<ArrowUpRight />} click={() => focus(v)} />
          ))}
          <p class="muted">Ctrl K 搜索对话 · Shift Enter 换行 · Esc 关闭面板</p>
        </Modal>
      )}
      {modal === "skills" && (
        <Modal title="选择技能" close={close}>
          {engine ? (
            <>
              {Object.entries(modes)
                .filter(([id]) => id !== "mcp" || s.mcp)
                .map(([id, label], i) => (
                  <Row
                    label={label}
                    icon={
                      [
                        <MessageSquare />,
                        <CalendarDays />,
                        <Users />,
                        <PenLine />,
                        <Globe />,
                        <Zap />,
                      ][i]
                    }
                    click={() => ch(id)}
                    aside={skill === id ? <Check /> : null}
                  />
                ))}
              {s.skills.map((name) => (
                <Row label={name} icon={<Zap />} click={() => ch(name)} />
              ))}
              <p class="muted">
                技能只用于下一条消息。双人评审会额外调用模型两次。联网查阅会访问指定网址或将搜索词发送给搜索服务。
              </p>
            </>
          ) : (
            <>
              <Row
                icon={<Cloud />}
                label="连接模型以使用技能"
                click={() => open("settings")}
              />
              <Row
                icon={<BookOpen />}
                label="浏览可用指令"
                click={() => open("help")}
              />
            </>
          )}
        </Modal>
      )}
      {["task", "note", "reminder", "rename", "file"].includes(modal) && (
        <Modal
          title={
            modal === "rename"
              ? "重命名对话"
              : modal === "file" && view?.revision
                ? "编辑文档"
                : labels[modal]
          }
          close={close}
        >
          <form onSubmit={form}>
            <label>
              {modal === "file" ? "文档名称" : "内容"}
              <input
                name="title"
                autoFocus
                required
                maxLength={
                  modal === "rename" ? 60 : modal === "file" ? 100 : 160
                }
                defaultValue={
                  modal === "rename"
                    ? active?.title
                    : modal === "file"
                      ? view?.title
                      : ""
                }
                readOnly={modal === "file" && !!view?.revision}
              />
            </label>
            {modal === "task" && (
              <div class="pair">
                <label>
                  预计分钟
                  <input
                    type="number"
                    name="minutes"
                    min={5}
                    max={480}
                    defaultValue="25"
                    required
                  />
                </label>
                <label>
                  优先级
                  <select name="priority" defaultValue="3">
                    {[5, 4, 3, 2, 1].map((p) => (
                      <option value={p}>P{p}</option>
                    ))}
                  </select>
                </label>
              </div>
            )}
            {modal === "file" && (
              <>
                <label>
                  正文
                  <textarea
                    rows={10}
                    required
                    name="body"
                    maxLength={8000}
                    defaultValue={view?.body || ""}
                  />
                </label>
                {!!view?.revision && (
                  <div class="buttons">
                    <button
                      type="button"
                      onClick={() => save(view.title + ".md", view.body)}
                    >
                      导出
                    </button>
                    {engine && (
                      <button
                        type="button"
                        onClick={() =>
                          focus(
                            "请读取文档「" +
                              view.title +
                              "」，提炼主要内容和下一步行动。",
                          )
                        }
                      >
                        交给助手
                      </button>
                    )}
                  </div>
                )}
              </>
            )}
            {modal === "reminder" && (
              <>
                <label>
                  首次提醒
                  <input
                    name="when"
                    type="datetime-local"
                    required
                    min={dateInput(new Date())}
                    defaultValue={dateInput(new Date(Date.now() + 1800000))}
                  />
                </label>
                <label>
                  重复
                  <select name="repeat">
                    {Object.entries(repeatText).map(([id, v]) => (
                      <option value={id}>{v}</option>
                    ))}
                  </select>
                </label>
              </>
            )}
            <button class="solid" disabled={pending}>
              {modal === "rename" ? "保存" : "预览并确认"}
            </button>
          </form>
        </Modal>
      )}
    </div>
  );
}
function Quiet({
  icon,
  label,
  btn,
  click,
}: {
  icon: ComponentChildren;
  label: string;
  btn: string;
  click: () => void;
}) {
  return (
    <div class="quiet">
      {icon}
      <div>{label}</div>
      <button class="link" onClick={click}>
        {btn}
      </button>
    </div>
  );
}
render(<App />, document.getElementById("root")!);
