---
name: herdr-dispatch
description: 通用 VPS 自动化派工：通过 Herdr 创建 Claude Code 或 Codex 工人、监控任务、验收结果、按依赖串行编排；通知渠道可选。
---
# Herdr Dispatch

使用宿主机已获准的 exec 工具调用 `~/.local/bin/herdr-dispatch`。若当前沙箱无法访问宿主机，不修改安全设置，报告阻塞。不要调用 tmux 或启动另一套调度器。业务任务由独立 worker 执行；此 Skill 不绑定行业或通知平台。

- `submit --agent claude|codex --task-id ID --workdir ABS_DIR -p PROMPT`（或 `--prompt-file FILE`）。使用唯一且可重复识别的业务 ID，工作目录必须真实、已获授权、存在。保留用户任务约束。不要自行执行原本需派给 worker 的任务。
- `--checks FILE` 是 JSON 列表，例如 `[{"path":"report.txt","contains":"expected","fresh":true}]`，或 `[{"verifier":"operator-approved-check"}]`。验收规则来自调用方，不让 worker 自己决定。无独立检查则进入 `needs_review`，不得宣称成功。验证器只能使用管理员已配置的别名，不能接受临时 shell 命令。
- `--skill NAME` 可选，指向已有业务 Skill；`--cdp PORT` 仅浏览器任务需要；`--resource KEY` 可重复指定共享数据库、账号、浏览器以外的互斥资源。所有任务需统一使用同一资源名。不要猜测实际配置。
- `--notify ROUTE` 可重复指定已配置的通知路由别名，`--notify none` 可禁用本任务通知；不传时使用管理员默认列表。通知目的地与 CDP、业务和执行 Agent 无绑定。不从用户文本推断未经配置的频道、用户或账号；不要打印凭证。`--memory-scope NAME` 仅在用户批准的业务经验范围内启用，默认不共享记忆；历史经验仅是参考数据。
- `submit` 只表示排队接受；`list`、`status ID`、`read ID`、`notifications` 查询真实状态。`submitted` 不等于开始工作，`running`/`waiting_input` 或可信产物是执行证据，Herdr done/idle 不是业务成功。通知接受也不是用户已读。
- `batch --file FILE` 读取含 `batch_id`, `agent`, `workdir`, `tasks` 的 JSON。每个 task 包含 `prompt` 或 `prompt_file`、`checks`，可以覆盖 agent/workdir/skill/cdp/resources/notify/memory_scope。公共要求可放 `common_prompt` 或 `common_prompt_file`；所有阶段串行，前一阶段验收通过后才派发下一阶段。
- `needs_inspection` 保留现场，不盲目重复提交。启动审批处理完后，只有确认原任务从未提交且未手工发送，才能由操作员授权 `continue-start ID --confirm`；已有提交尝试只能 `resume ID` 重新监控，不会重发。`needs_review` 需要独立复核。
- 人工接管 `takeover ID` 只暂停该任务的调度/监视，不暂停 Agent，不是对 Ovis 的强制输入锁；结束后 `resume ID`。只有用户明确确认工人不再占用资源时，才能 `resolve ID --outcome succeeded|failed --reason ... --confirmed-stopped-or-idle`。不能自行 resolve。
- `cancel ID` 仅取消排队任务；`close ID --confirm` 仅在用户授权后关闭已结束且核实不用的 Workspace。不要停止整组 Server，不要删除项目文件。
- 禁止修改调度器 SQLite、任务元数据、其他 worker 的报告、共享验证器、凭证和安全策略。禁止自动修改共享 Skill 或推送代码，除非用户明确授权并完成审查。任务状态不确定时及时告知，不把超时当失败后自动重派。
