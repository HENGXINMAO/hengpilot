# HengPilot

**把对话变成一份可以确认的日程、一篇可编辑的文档，或一条到点提醒。**

A personal workspace for conversations, focus plans, reminders and writing. Built with TypeScript, Preact, Python and [nanobot](https://github.com/HKUDS/nanobot).

[连接模型](#连接云端模型) · [工作流](#从问题到行动) · [技能](#技能和外部工具) · [部署](#云端运行) · [English](#english)

![HengPilot 对话、计划确认与待办列表的布局示意](workspace.svg)

*新版界面设计示意，使用虚构对话。仓库中的 preview.png 仅记录第一版设计。*

## 从问题到行动

周五早上，离下次会议还有 90 分钟，清单上却有 145 分钟的工作。输入 **规划 90 分钟**，展开消息里的 `agenda → plan`，就能看到助手读取了哪些工具。排程器用 0/1 背包动态规划最大化优先级总和，在相邻任务之间留 5 分钟。示例里选中 35 分钟和 40 分钟的两项任务，开会前还剩 10 分钟。

确认后，可以下载包含两个独立事件的日历文件。待办变化后，旧日程会标记为待更新。重复确认、过期计划和冲突的文档版本会被拒绝。

| 想做的事 | 在工作台里的操作 |
| --- | --- |
| 分开不同话题 | 左侧新建、置顶或归档对话。按 Ctrl K 搜索标题，点击对话标题可导出 Markdown |
| 保存工作偏好 | 输入「记住 周五上午留给写作」。提问时用「查找 周五」召回。个人笔记不会自动变成日历约束 |
| 提醒自己 | 输入「提醒 30 分钟后 休息」或在提醒页设置每天、每周和工作日重复 |
| 写会议纪要 | 用回形针导入 TXT、MD 或 CSV，预览确认后从文档中选择「交给助手」。支持 32 KB 内且不超过 8000 字的纯文本 |
| 权衡两种方案 | 选「双人评审」，同一模型独立给出执行与审阅意见，再合并为一份建议 |
| 诊断工具调用 | 展开工具记录，导出只保留角色与调用配对编号的 [TurnFence](https://github.com/HENGXINMAO/turnfence) 轨迹 |

每个对话拥有独立历史。待办、已确认的日程、提醒、记忆与文档由所有对话共享。工作区变更先提交提案，点击「确认」后才写入业务数据。对话与提案本身会在发出时存档。

## 连接云端模型

在可信实例的 **偏好设置 → DeepSeek Flash** 输入自己的 API Key。该模式使用 [DeepSeek Chat Completions](https://api-docs.deepseek.com/) 和[工具调用](https://api-docs.deepseek.com/guides/tool_calls/)。密钥只保留在页面内存中，刷新或断开后清除。每次发送时，HengPilot 服务端会收到密钥并转发请求。请勿在别人的实例中输入密钥，或将它写进对话、源代码、镜像和日志。

也可用平台的环境变量或密钥管理配置支持流式 Chat Completions 与函数调用的服务。以下三项需一起提供。

| 环境变量 | 用途 |
| --- | --- |
| `HENG_BASE` | 模型 API 根地址，例如 `https://api.deepseek.com` |
| `HENG_MODEL` | 模型名，例如 `deepseek-flash` |
| `HENG_API_KEY` | 服务端密钥，仅通过密钥管理注入 |

没有密钥时，可以用指令模式管理清单、记忆、日程和提醒。自由对话和技能需要模型。普通云端对话会发送当前输入、最多五轮近期对话的截取内容、本地时间和按需读取的工具结果。历史查找可检索更早的当前对话。模型调用、外部服务可能产生费用。停止生成不会撤销已经发出的请求或已产生的费用。

## 技能和外部工具

技能只影响下一条消息。

- **今日简报** 只提供读取待办、提醒和记忆的工具。**起草文档** 让模型提出 Markdown 草稿，用户确认后保存。覆盖已有文档前，助手要先读取当前版本。
- **双人评审** 给两个独立请求相同的题目，不传入工作区工具和聊天历史。相对普通回答多两次模型请求。
- **联网查阅** 将输入的公开 HTTPS 地址交给 nanobot WebFetch，或使用默认搜索服务查关键词。网页文本会发给模型。这轮不提供工作区和外部工具，网页无法直接修改工作区。不要输入带凭证的地址或私密搜索词。
- **自定义技能** 放入 `$HENG_HOME/skills/<名称>/SKILL.md`。限可信管理员维护的 UTF-8 提示词，每份读取前 4000 字，单文件最大 16000 字节。这里不执行技能附带的脚本。
- **可选 MCP** 用 `HENG_MCP_CONFIG` 指向容器内只读挂载的 JSON 文件。只开放显式列出的 stdio 工具，不接受通配符。安装并信任对应服务后再启用。以下仅为配置格式。

```json
{
  "catalog": {
    "command": "/opt/tools/catalog-server",
    "args": [],
    "enabled_tools": ["search_catalog"]
  }
}
```

MCP 仅在选择该技能时连接。外部工具可能有副作用，可直接执行且不经过工作区审批。请只允许可信的只读工具，单独限制进程权限。该模式不附带聊天历史、工作区工具或本页模型密钥作为工具参数。外部进程仍可能访问宿主授予的资源。

## 云端运行

仓库内有 [Dockerfile](Dockerfile)，前端已打包，运行时不需要 Node.js 或本地模型。选择支持持久卷的单实例容器平台。仅对受信任的个人使用者开放。

1. 从本仓库构建容器，为 UID 10001 挂载可写持久卷到 `/data`。单进程、单副本运行。
2. 使用 HTTPS 反向代理，保留 Host 和 Authorization，关闭流式响应缓冲，不对公网暴露容器的明文端口。设置 `HENG_PUBLIC_ORIGIN` 为完整的 HTTPS 来源，不带路径。通过平台密钥配置 `HENG_PASSWORD` 为至少 20 字符的随机密码。用户名为 `hengpilot`。
3. 平台通过 `PORT` 指定内部端口，默认 7341。若不设置公开来源，应用仅绑定回环地址。首次登录使用浏览器的 HTTP Basic 对话框。
4. 在服务端设置上面的三个模型变量，或登录后在页面上连接 DeepSeek。

数据目录由 `HENG_HOME` 指定。默认使用单机 SQLite，文件为 `desk.sqlite`，演示模式使用 `demo.sqlite`。旧版数据首次打开会自动补充会话字段，升级前请备份整个卷。数据库未加密。服务端不提供多租户隔离，请在平台层限制访问并保护卷和备份。

提醒依靠打开的页面定期检查，离线期间的提醒下次打开时显示。重复提醒在确认后推进到下一次，使用创建时的固定时区偏移。它不提供全天候系统推送、日历双向同步、任意 Shell 或即时通讯网关。

## 代码结构

| 模块 | 职责 |
| --- | --- |
| [desk-ui.tsx](desk-ui.tsx) · [style.css](style.css) | Preact、TypeScript、Lucide 图标和响应式布局。输入法组合、亮暗主题、流式渲染、取消、导入与导出 |
| [app.py](app.py) | Starlette、NDJSON 响应、请求取消和模型选择 |
| [pilot.py](pilot.py) | nanobot AgentRunner、工具注册、指令路由和受限对话上下文 |
| [abilities.py](abilities.py) | 技能、联网查阅、双人评审、MCP 连接生命周期 |
| [desk.py](desk.py) | SQLite 事务、会话、文档版本、重复提醒、排程和 iCalendar 导出 |

修改前端后，在仓库目录执行 `pnpm install --frozen-lockfile` 和 `pnpm run build`，一并提交生成的 `ui.js`。Python 依赖见 [requirements.txt](requirements.txt)。此版未经运行测试，云端模型、容器部署、迁移和浏览器流程尚未实测。

## English

HengPilot is a single-user personal agent with a Chinese UI. It keeps conversations separate while sharing tasks, reminders, notes and versioned documents. The planner proposes a feasible schedule and exports it to iCalendar after approval. Choose a cloud model for streaming chat, document drafting, web research or independent planning and review. The deterministic command mode works without a model key.

This is an independent application built on [HKUDS/nanobot](https://github.com/HKUDS/nanobot), using its agent runner, provider adapter and selected integrations. It does not replicate the full upstream gateway. See [nanobot license](NANOBOT-LICENSE), [frontend notices](THIRD_PARTY_NOTICES.txt) and [MIT license](LICENSE).

Interaction design references include [NextChat](https://github.com/ChatGPTNextWeb/NextChat/blob/main/app/components/sidebar.tsx), [Open WebUI](https://github.com/open-webui/open-webui/blob/main/src/lib/components/chat/MessageInput.svelte) and [assistant-ui](https://www.assistant-ui.com/docs/concepts/threads).

