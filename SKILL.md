---
name: herdr-dispatch
description: 在 VPS 上通过 Herdr 派发、查看和串行编排独立 Claude Code 或 Codex 工人，自动跟踪结果并通知。
---
# Herdr Dispatch

使用宿主机已获准的 exec 工具，调用 `~/.local/bin/herdr-dispatch`。若工具运行在沙箱且无法访问宿主机，不修改安全设置，报告阻塞。不要使用 tmux 或自行启动第二套调度器。

- 用户说派工时选择 `--agent claude` 或 `--agent codex`，为任务生成有语义的唯一 `--task-id`，选择真实已授权的项目目录 `--workdir`，用 `-p` 或 `--prompt-file` 传入业务任务，不要丢掉约束。
- 使用 `--checks` 传入 JSON 文件，例如 `[{"path":"hello.txt","contains":"Hello Herdr","fresh":true}]`。检查必须来自业务成功标准，不得让工人自行决定。没有独立条件的任务会进入 `needs_review`，不能宣称成功。
- `--skill` 传共享 Skill 的目录名；`--cdp` 传用户指定浏览器工位；不要猜测飞书目标，不要发送给配置之外的群。
- `submit` 仅代表队列接收。使用 `status TASK_ID` 和 `list` 查看真实状态；`read TASK_ID` 查看现场。`submitted` 不等于工作已开始；`running` / `waiting_input` 或可信验收结果才代表执行证据。
- `needs_inspection` 时保留现场，不自动重复提交。`needs_review` 时明确需要验收。不能将 Herdr 的 done/idle 当成业务成功。
- `batch --file FILE` 读取含 `batch_id`, `agent`, `workdir`, `tasks` 的 JSON。每个 task 至少包含 `prompt`, `checks`，允许覆盖 agent/workdir/skill/cdp；相邻阶段通过成功依赖串行执行。共同要求可放 `common_prompt`。禁止把多个阶段合成一个 Prompt。
- 人工接管先 `takeover TASK_ID`，完成后 `resume TASK_ID`；这不会暂停 Agent 进程，也不是阻止 Ovis 输入的强制锁。仅在用户明确确认当前工人不再占用资源时用 `resolve TASK_ID --outcome succeeded|failed --reason ... --confirmed-stopped-or-idle`。不要自行 resolve 或关闭现场。
- `cancel TASK_ID` 仅取消排队任务。`close TASK_ID --confirm` 仅在用户授权后关闭已结束的 Workspace；检查真实现场没有其它工作。不要停止整组 Server。
- 禁止修改调度器 SQLite、任务元数据、其他工人的报告、权限配置或绕过审批。禁止自动改共享 Skill/提交推送，除非业务明确批准。
