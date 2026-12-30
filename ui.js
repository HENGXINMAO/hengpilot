const $ = (s) => document.querySelector(s);
const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
};
let busy = false;
const fmt = (t) =>
  new Date(t).toLocaleTimeString("zh-CN", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
$("#date").textContent = new Date().toLocaleDateString("zh-CN", {
  month: "long",
  day: "numeric",
  weekday: "long",
});
for (let n = -9; n <= 9; n++) {
  const d = document.createElementNS("http://www.w3.org/2000/svg", "ellipse");
  d.setAttribute("rx", (92 * Math.abs(n)) / 10);
  d.setAttribute("ry", 92);
  d.setAttribute("stroke", "#194d42");
  d.setAttribute("opacity", ".54");
  d.setAttribute("transform", "rotate(" + n * 4 + ")");
  $("#meridians").append(d);
}
function action(label, cls, fn) {
  const b = el("button", cls, label);
  b.type = "button";
  b.onclick = fn;
  return b;
}
function preset(text) {
  $("textarea").value = text;
  $("textarea").focus();
}
function draw(state) {
  const rules = state.mode === "rules";
  $("#mode").textContent = rules ? "本地指令模式" : "模型已启用";
  $("#hint").textContent = rules
    ? "本地规则路由 · 对话保存在本机 · Enter 发送"
    : "模型模式 · 提问、近期对话和相关工具数据会发送到已配置的模型";
  $("#heroNote").textContent =
    state.tasks.length +
    " 项待办　/　预计 " +
    state.tasks.reduce((s, t) => s + t.minutes, 0) +
    " 分钟";
  $("#count").textContent = state.tasks.length;
  const log = $("#log");
  log.replaceChildren();
  if (!state.turns.length)
    log.append(
      el(
        "p",
        "welcome",
        "现在有多少空闲时间？我可以按优先级排一份专注计划，等你确认后再保存。",
      ),
    );
  for (const row of state.turns) {
    log.append(el("div", "you", row.question));
    const response = el("div", "answer", row.answer);
    if (row.trace.tools.length) {
      const detail = el("details", "trace");
      detail.append(
        el("summary", "", row.trace.tools.map((t) => t.tool).join("  →  ")),
      );
      for (const t of row.trace.tools)
        detail.append(el("div", "", t.tool + " · " + t.ms + " ms"));
      detail.append(
        action("导出调用结构 · TurnFence ↗", "download", () => {
          const link = document.createElement("a");
          link.href = URL.createObjectURL(
            new Blob([JSON.stringify(row.trace.structure, null, 2)], {
              type: "application/json",
            }),
          );
          link.download = "hengpilot-turn-" + row.id + ".json";
          link.click();
          setTimeout(() => URL.revokeObjectURL(link.href), 1000);
        }),
      );
      response.append(detail);
    }
    if (row.decision === "approved" || row.decision === "rejected") {
      response.append(
        el(
          "small",
          "fine decision",
          row.decision === "approved" ? "✓ 已确认" : "已丢弃",
        ),
      );
    }
    log.append(response);
  }
  log.scrollTop = log.scrollHeight;
  const drafts = $("#drafts");
  drafts.replaceChildren();
  for (const item of state.drafts) {
    const data = item.data;
    const box = el("div", "draft");
    const heading = {
      task: "新增任务",
      complete: "完成任务",
      note: "保存记忆",
      plan: "专注计划",
    }[data.kind];
    box.append(
      el(
        "strong",
        "",
        item.stale ? "已过期 · 请重新生成" : "待确认 · " + heading,
      ),
    );
    if (data.kind === "plan") {
      for (const block of data.blocks) {
        const row = el("div", "block");
        row.append(
          el("span", "", block.title),
          el("small", "", block.minutes + " 分钟"),
        );
        box.append(row);
      }
      box.append(
        el(
          "p",
          "fine",
          "优先级合计 " +
            data.score +
            "　·　使用 " +
            data.used +
            "/" +
            data.minutes +
            " 分钟　·　未安排 " +
            data.deferred.length +
            " 项",
        ),
      );
    } else
      box.append(
        el(
          "p",
          "",
          data.title +
            (data.minutes
              ? " · " + data.minutes + " 分钟 · P" + data.priority
              : ""),
        ),
      );
    const decide = (accept) => request("/api/decide", { id: item.id, accept });
    if (!item.stale) box.append(action("确认", "yes", () => decide(true)));
    box.append(action("丢弃", "discard", () => decide(false)));
    drafts.append(box);
  }
  const tasks = $("#tasks");
  tasks.replaceChildren();
  if (!state.tasks.length)
    tasks.append(el("p", "empty", "还没有待办，点右上角添加。"));
  for (const t of state.tasks) {
    const row = el("div", "task");
    const tick = action("", "tick", () => ask("完成 #" + t.id));
    tick.setAttribute("aria-label", "完成 " + t.title);
    const info = el("div", "info", t.title);
    info.append(el("small", "", "#" + t.id + "  ·  " + t.minutes + " 分钟"));
    row.append(
      tick,
      info,
      el("b", "priority p" + t.priority, "P" + t.priority),
    );
    tasks.append(row);
  }
  const notes = $("#notes");
  notes.replaceChildren();
  for (const n of state.notes.slice(0, 5))
    notes.append(el("div", "memory", n.title));
  if (!state.notes.length)
    notes.append(el("p", "empty", "输入「记住」和希望留存的内容。"));
  if (state.notes.length > 5)
    notes.append(el("p", "fine", "显示最近 5 条，可按关键词查找。"));
  const schedule = $("#schedule");
  schedule.replaceChildren();
  schedule.hidden = !state.plan;
  if (state.plan) {
    const p = state.plan;
    schedule.append(
      el("h2", "", p.outdated ? "上次计划 · 待办已变更" : "已确认的安排"),
    );
    for (const b of p.blocks) {
      const start = Date.parse(p.start) + b.offset * 60000;
      const row = el("div", "block");
      row.append(
        el("small", "", fmt(start) + " – " + fmt(start + 60000 * b.minutes)),
        el("span", "", b.title),
      );
      schedule.append(row);
    }
    if (!p.outdated) {
      const link = el("a", "download", "下载日历文件 ↗");
      link.href = "/calendar/" + p.id;
      link.download = "hengpilot.ics";
      schedule.append(link);
    }
  }
}
async function request(path, data) {
  if (busy) return;
  busy = true;
  $("#status").textContent = data ? "正在处理…" : "";
  $("form button").disabled = true;
  try {
    const r = await fetch(
      path,
      data
        ? {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "X-HengPilot": "desk",
            },
            body: JSON.stringify(data),
          }
        : {},
    );
    const result = await r.json();
    if (!r.ok) {
      if (r.status === 409) draw(await (await fetch("/api/state")).json());
      throw Error(result.error || "请求失败。");
    }
    draw(result);
    $("#status").textContent = "";
    if (path === "/api/ask" && $("textarea").value.trim() === data.text)
      $("textarea").value = "";
  } catch (err) {
    $("#status").textContent = err.message;
  } finally {
    busy = false;
    $("form button").disabled = false;
  }
}
const ask = (text) => request("/api/ask", { text });
$("form").onsubmit = (e) => {
  e.preventDefault();
  const t = $("textarea").value.trim();
  if (t) ask(t);
};
$("textarea").onkeydown = (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    $("form").requestSubmit();
  }
};
for (const b of document.querySelectorAll("[data-do]"))
  b.onclick = () => ask(b.dataset.do);
$("#add").onclick = () => preset("添加 ");
$("#remember").onclick = () => preset("记住 ");
$("#help").onclick = () => $("dialog").showModal();
$("#close").onclick = () => $("dialog").close();
for (const text of [
  "规划 90 分钟",
  "添加 排练产品演示 30 分钟 P4",
  "记住 周五留给深度工作",
  "查找 周五",
  "完成 #2",
  "plan 60",
  "add Read paper 25m P3",
]) {
  $("#examples").append(
    action(text, "example", () => {
      $("dialog").close();
      preset(text);
    }),
  );
}
request("/api/state");
