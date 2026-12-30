<div align="center">

# HengPilot

**给我 90 分钟。把 145 分钟的待办，排成一段能执行的工作。**

A personal agent that turns a crowded task list into a time-boxed plan you can inspect, approve and take to your calendar.

[快速启动](#快速启动) · [六个工具](#六个工具) · [模型接入](#模型接入) · [架构与验证](#架构与验证) · [English](#english)

</div>

![HengPilot planning a 90-minute focus session with a visible tool trace and approval card](preview.png)

## 从一句话到一份日程

输入 **规划 90 分钟**。HengPilot 先读待办，再计算可行组合，给你一张可以确认或丢弃的提案。

| 任务 | 优先级 | 时长 | 本轮 |
| --- | --- | ---: | --- |
| 复核 Agent 调用链 | P5 | 35 分钟 | 先做 |
| 打磨作品集首页 | P4 | 40 分钟 | 休息 5 分钟后继续 |
| 录制演示视频 | P4 | 50 分钟 | 延后 |
| 整理访谈笔记 | P3 | 20 分钟 | 延后 |

同样拿到 9 分，选前两项只占 80 分钟，给临时事项留下 10 分钟。确认后从下一分钟开始排程，下载的 `.ics` 文件里有两个独立事件。你可以先检查文件，再决定是否导入日历。

## 快速启动

使用 Python 3.12。首次安装需要访问 Python 包索引，建议创建独立虚拟环境。

```sh
git clone https://github.com/HENGXINMAO/hengpilot.git
cd hengpilot
python -m venv .venv
# Windows PowerShell
.venv\Scripts\Activate.ps1
# macOS / Linux 使用 source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py --demo
```

打开 [127.0.0.1:7341](http://127.0.0.1:7341)。点 **规划 90 分钟**，展开 `agenda → plan` 看实际工具调用，再点 **确认**。去掉 `--demo` 启动独立的空白工作区。

默认模式用中英文指令规则选择工具，无需模型密钥。规则模式与模型模式共用 nanobot 的执行循环、工具注册表和审批逻辑。自由对话需要另外接入模型。

## 六个工具

| 指令示例 | 调用 | 工作区变化 |
| --- | --- | --- |
| 查看任务 | `agenda` | 只读 |
| 规划 60 分钟 | `agenda → plan` | 确认后生成日程 |
| 添加 准备产品演示 30 分钟 P4 | `capture` | 确认后新增任务 |
| 完成 #2 | `agenda → complete` | 确认后关闭待办 |
| 记住 周五上午留给深度工作 | `remember` | 确认后写入记忆 |
| 查找 周五 | `recall` | 只读，按字面匹配 |

优先级从 P1 到 P5 递增。任务和计划支持 5–480 分钟。记忆是可检索的个人笔记，规划器按时长与分值计算，不自动把笔记翻译为日历约束。

## 模型接入

指定支持流式 Chat Completions 和函数调用的模型服务。请把示例模型名替换为实际部署的名字。

```sh
python app.py --demo --base http://127.0.0.1:11434/v1 --model your-local-model
```

远程服务需要 HTTPS 和环境变量 `HENG_API_KEY`。启用后，输入、最近四轮对话（每条助理回复最多 1,200 个字符）以及模型请求的工具结果会发送到指定服务，可能产生费用。先用演示工作区测试。密钥由服务端读取。

## 架构与验证

```mermaid
flowchart LR
    UI[Web desk] --> API[Loopback API]
    API --> N[nanobot AgentRunner]
    R[Local rules] <--> N
    M[Optional model] <--> N
    N --> T[Six workspace tools]
    T --> P[Review proposal]
    P -->|Confirm and check revision| DB[(SQLite)]
    DB --> C[Calendar export]
    N --> F[TurnFence trace]
```

- **精确选取** · 把每项任务的时长加上 5 分钟，把总预算也加上 5 分钟，用 0/1 背包动态规划求解。这样只在相邻任务间计入休息。得分相同优先用时更短的组合，再按任务编号打破平局。
- **可审查的执行** · 工具只能提出变更。确认走独立的本地接口，并在同一个 SQLite 写事务内检查版本和提案状态。重复确认或过期计划返回 HTTP 409。保存一条普通记忆不会让日程失效。
- **可移植的诊断** · 展开工具轨迹，导出消息角色与局部编号。用 [TurnFence](https://github.com/HENGXINMAO/turnfence) 检查调用配对。导出省略对话、参数、结果正文和原始调用 ID。消息顺序和数量仍可能透露使用模式。

```sh
python -m unittest -v
```

12 项自动化测试覆盖 300 组与穷举对照的排程、并发确认、过期提案、重启读回、中文日历折行、结构化导出及模型接口往返。接口测试使用本机模拟流式服务，触发真实工具并检查第二次请求的结果 ID。尚未验证第三方在线模型的回答质量。

### 数据边界

单人本机应用，绑定 `127.0.0.1`，无多用户身份系统。只在受信任的本机环境使用。对话、待确认与已拒绝的提案、记忆和任务保存在 `~/.hengpilot` 的 SQLite 文件里，未加密。可用 `HENG_HOME` 指定工作目录。演示数据使用 `demo.sqlite`，正式工作区使用 `desk.sqlite`。界面只显示最近 20 轮。关闭页面不会清除数据。日历为单向文件导出，导入前请核对开始时间和已有日程。

## English

**HengPilot is a local-first personal planning agent built on [HKUDS/nanobot](https://github.com/HKUDS/nanobot).** Run `python app.py --demo` after installing `requirements.txt`, then visit [the local desk](http://127.0.0.1:7341). The interface is Chinese. Try `plan 90`, `add Read paper 25m P4`, `remember Friday is for writing`, `find Friday` or `done #2`. Confirm with **确认** or discard with **丢弃**.

The default router is deterministic. A compatible tool-calling model can take over routing via explicit `--base` and `--model` flags. The model receives recent messages and requested tool data. The local app has no shell, email or file-management tools. A proposal can only be committed by the separate approval route. Calendar export produces a file, with no account connection required.

## Credits

HengPilot uses the [nanobot-ai 0.5.1](https://pypi.org/project/nanobot-ai/0.5.1/) runtime, tool registry and Chat Completions adapter by Xubin Ren and the nanobot contributors. See [upstream license](NANOBOT-LICENSE). The planning algorithm, workspace tools, approval transactions, desktop interface and TurnFence integration are maintained here. This is an independent application.

[MIT](LICENSE) · HENGXINMAO
