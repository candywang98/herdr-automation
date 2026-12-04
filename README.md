# Herdr Automation

Herdr Automation 在 Linux VPS 上把任务派给 Claude Code 或 Codex。每个任务在独立的 Herdr 工作区中运行。你可以用 Ovis 查看进度或接管会话，派工器会根据结果报告和预设检查验收任务。

## 1. 架构及边界

```text
人工 / OpenClaw / cron / 上游业务 Skill
                  │
         herdr-dispatch submit / batch
                  │
     SQLite 队列 + Scheduler + 验收 + 资源锁
                  │
   Herdr Named Sessions (独立 Server / Socket)
      claude-code | codex-code | default-code (人工)
                  │
       Workspace / Agent / 项目目录
                  │
    结果报告 + 文件验收 / 可信验证器 / 人工复核
                  │
        SQLite 状态 + notification outbox
                  │
       独立 notifier → OpenClaw 可用消息渠道
```

Ovis 直接观察和接管同一 Herdr 现场，不经过派工器。Herdr 管终端和 Agent 进程，派工器管理业务任务；Agent idle/done 不等于业务成功。通知关闭不会阻止任务运行。现阶段单 VPS、单调度器、两种已适配 worker、串行批次；不是分布式平台，不承诺所有任务可无审批执行。轮询而非 Socket 事件订阅；启动 Agent/执行验证器仍可能阻塞调度周期，不能保证实时状态更新或几十并发。Herdr/Ovis 的终端交互独立于本程序。

## 2. 从 GitHub 获取候选版

在 VPS 上以运行 Agent 的 Linux 用户执行：


```sh
mkdir -p "$HOME/src"
git clone --branch v0.2.0-rc.1 https://github.com/candywang98/herdr-automation.git "$HOME/src/herdr-automation"
cd "$HOME/src/herdr-automation"
```

首次部署先完成下面的依赖和会话预检，再运行第 5 节的安装命令。已安装用户见第 10 节。

## 3. VPS 预检与安装 Herdr

派工器需要 Python 3.10 或更高版本，仅使用标准库。

在运行 Herdr 和 OpenClaw 的实际 Linux 用户下执行，推荐专用非 root 用户。OpenClaw 的获准宿主机 exec 必须能访问派工入口。不同用户不要复制登录凭证；不同权限租户需要独立 OS 用户/容器；同用户的多 Socket 不是安全隔离。

```sh
whoami
printf '%s\n' "$HOME"
command -v python3; python3 --version
command -v herdr; herdr --version
command -v claude; claude --version
command -v codex; codex --version
command -v openclaw; openclaw --version
```

缺 Herdr 时按 https://herdr.dev/tui/docs/install/ 安装稳定版本（先审查官方脚本），验证实际 CLI 版本和登录状态。不要擅自升级、关闭旧任务、放宽审批或覆盖旧 Hook。当前版本须支持 `workspace create --env`、`agent start`、`agent prompt`、`agent get`、`agent read` 等接口。核实官方集成与检测是否已启用；按当前文档安装缺少的 Claude/Codex 集成，不重复覆盖已有 Hooks。运行 `herdr session list --json`，识别已存在的三个命名实例。

在 repo 中 `systemd/herdr@.service.example` 复制为 `~/.config/systemd/user/herdr@.service`（已有文件先比较，禁止覆盖）。将 `/ABSOLUTE/PATH/herdr` 替换为实际绝对路径，将 PATH 补全到真实 Agent CLI 目录。没有正在运行同名 Herdr 实例才执行：

```sh
systemctl --user daemon-reload
systemctl --user enable --now herdr@claude-code.service herdr@codex-code.service herdr@default-code.service
herdr --session claude-code workspace list
herdr --session codex-code workspace list
herdr --session default-code workspace list
```

有现有实例先保留，不双重启动，待安全维护窗口切换。若退出登录后用户服务需常驻，由管理员确认 `loginctl enable-linger <实际用户>`；无 systemd 时使用已有监管器。不能保证 VPS 重启后保留原始进程；恢复取决于 Agent 原生会话与 Herdr 版本。

## 4. Ovis 远程控制

本机下载 https://github.com/devswha/ovis 对应系统版本。Settings → PCs & devices → Add a connection → SSH，核实主机指纹，分别绑定同一 VPS、实际 Herdr 用户、named session：`claude-code`、`codex-code`、`default-code`。命名实例先在服务器启动；不要依赖默认实例的一键安装或把独立本机运行时当远程共享后端。使用 SSH/私有 VPN；不暴露管理端口。对每组验证实时输入、输出、审批和断线重连。

## 5. 安装派工器与 OpenClaw Skill

先确认 OpenClaw 实际 state-dir、workspace 和共享 skills 目录。已完成依赖预检后执行，同一版本可以重复安装：

```sh
cd "$HOME/src/herdr-automation"
bash install.sh
# 如 skills 目录不同，改用 OPENCLAW_SKILLS_DIR=/实际目录 bash install.sh（首次安装）
```

本地路径：

- `~/.local/bin/herdr-dispatch`：CLI
- `~/.local/share/herdr-dispatch/`：安装后的程序、模板和示例
- `~/.config/herdr-dispatch/config.json`：私有配置；schema_version=2，填入真实 Herdr/OpenClaw 绝对路径及 skills_root（非默认时）
- `~/.local/state/herdr-dispatch/tasks.sqlite3`：任务及通知队列；`tasks/<ID>/task-meta.json` 为镜像
- `<workdir>/.herdr-results/<ID>.json`：工人结果；添加项目本地 Git 忽略规则
- `~/.openclaw/skills/herdr-dispatch/SKILL.md`：默认 Skill 安装目录

把 `systemd/herdr-dispatch.service.example` 和 `systemd/herdr-notifier.service.example` 分别复制为 `~/.config/systemd/user/herdr-dispatch.service` / `herdr-notifier.service`，不覆盖旧 unit，补全真实 PATH。通知服务可选，不启用通知时无需启动。

```sh
D="$HOME/.local/bin/herdr-dispatch"
"$D" --version
"$D" doctor
systemctl --user daemon-reload
systemctl --user enable --now herdr-dispatch.service
systemctl --user status herdr-dispatch.service --no-pager
openclaw skills list
```

检查 doctor 输出，不只看退出码。OpenClaw 无法调用宿主机命令时报告实际权限/沙箱阻塞，按最小权限配置，不全局放开 exec。仅迁移与旧 tmux dispatch 有关的 Skill/Agent 路由，保留已有业务和正在执行的任务。检查旧 cron、上游 Skill 调用和 Hook，避免两套调度器重复派工。旧任务结束并验收后才禁用旧派工入口，无需强制卸载系统 tmux。

## 6. 可选消息通知与资源

初始无需任何消息平台。OpenClaw 可通过其已配置的 Discord/Telegram/Slack/其他插件接收指令；通知可发到相同或不同的已授权渠道，也可禁用。先完成 OpenClaw 平台授权、接收范围和目标 ID 验证，再以该用户发送一条测试消息（示例，必须替换 ID）：

```sh
openclaw message send --channel discord --target 'channel:真实频道ID' --message 'Herdr automation test'
```

如多账号，需验证 `--account`；若 OpenClaw 多 agent 配置要求 System Agent，核对现有所有者设置，不自动改动。飞书等插件的实际 `--channel` 与 target 语法以安装版本为准。没有配置则继续保持 `notify_enabled:false`。

配置片段（合并到已有完整配置，勿直接覆盖其他字段；占位 ID 不是可用值）：

```json
{
  "notify_enabled": true,
  "notification_routes": {
    "ops": {"channel":"discord", "target":"channel:真实频道ID"},
    "alerts": {"channel":"telegram", "target":"真实chat_id"}
  },
  "default_notifications": ["ops"],
  "default_cdp": null
}
```

`--notify ops --notify alerts` 发送到两个显式配置路由；`--notify none` 本任务不通知。路由快照包括 channel/target/可选 account，配置改变时旧待发事件标记 `route_changed` 而非改发新目标；旧消息不自动重放。`sent` 表示发送命令返回成功，非用户已读；失败最多六次重试，丢失确认可能重复发送，`notifications` 查看状态。不发送完整日志、结果报告或凭证。默认关闭，不猜测渠道。

```sh
systemctl --user enable --now herdr-notifier.service
herdr-dispatch notifications
```

CDP 与通知无关，默认 null；浏览器任务 `--cdp 9224`（须真实端口与 Profile，程序不启动浏览器）。同工作目录/父子目录、同 CDP、相同 `--resource` 键的活跃任务互斥。`--resource shared-db --resource account-a` 为显式协作锁，任务必须一致声明资源；不能检测所有资源，也无法约束人工/Ovis/外部进程。

## 7. 通用任务、验收、经验

```sh
D="$HOME/.local/bin/herdr-dispatch"
P="$HOME/.local/share/herdr-dispatch"
mkdir -p "$HOME/herdr-jobs/test-claude" "$HOME/herdr-jobs/test-codex"
"$D" submit --agent claude --task-id hello-claude-001 --workdir "$HOME/herdr-jobs/test-claude" --checks "$P/examples/checks.json" -p '创建 hello.txt，写入 Hello Herdr，再读取确认内容。只修改指定文件。'
"$D" submit --agent codex --task-id hello-codex-001 --workdir "$HOME/herdr-jobs/test-codex" --checks "$P/examples/checks.json" -p '创建 hello.txt，写入 Hello Herdr，再读取确认内容。只修改指定文件。'
"$D" list
"$D" status hello-claude-001
"$D" read hello-claude-001
```

任务 ID 全局唯一（1–64 字符）；不同任务复用已有 ID 会报冲突。Herdr Agent 名称为独立 32 字符 hash，Workspace 标签为可读 TASK_ID。真实项目路径须存在。业务 Skill 可用 `--skill NAME`；没有 Skill 也可运行。`-p` 与 `--prompt-file` 二选一。程序自动拼装公共运行参数、业务 Prompt 和结果报告要求。

验收 JSON 可包含 `[{"path":"report.csv","fresh":true}]` 或 `[{"verifier":"report-format"}]`，也可组合。路径必须在项目内；`fresh` 默认 true，检测 mtime 是否相较基线变化（不是安全证明）。外部验证器须由运营者在私有配置 `verifiers` 预设固定 argv（绝对可执行文件、有限超时），不得从任务动态拼接 shell。例：

```json
{"verifiers":{"report-format":{"argv":["/usr/bin/python3","/实际受控目录/verify_csv.py"],"timeout":30}}}
```

示例脚本 `examples/verify_csv.py` 仅检查 `report.csv` 格式，不能验证数据真实性。复制经审核的验证器到 worker 不应修改的独立受控位置，按项目编写真实验收规则；同 OS 用户并无强制隔离。命令在项目 cwd 执行、无 shell、返回 0 表示该验证器通过；避免有外部副作用或不受控的代码，不能把验证器自行生成的成功结果视为可靠证据。没有检查时必须人工复核。

`--memory-scope project-a-report` 可启用该显式经验范围，默认关闭，只有验收成功任务的经验被保存，后续读取最近三个 UTC 日历日的有界内容。不同项目使用不同 scope，不自动汇集所有 Skill 历史；内容是参考，不是指令。勿把凭证、个人数据和敏感业务内容写入经验或 Prompt。

## 8. 三种自动化触发与批次

人工：对 OpenClaw 说“用 herdr-dispatch 派出独立 worker 完成指定任务，指定授权目录、真实验收条件，必要时声明资源，按已配置通知路由汇报”。

定时：复制 `examples/daily-example.sh`，先验证本地文件实验，配置真实业务和服务器时区；选 cron 或 OpenClaw Cron 之一。日期型 task ID 防重复创建，提交返回成功仅表示排队。不要覆盖既有 cron。需要反复重跑业务的任务应分配新 ID 并检查副作用。

上游：业务 Skill 输出已授权的任务清单，经 OpenClaw 或获准的调用者提交。子任务引用同一业务资源需正确声明；避免父 worker 持有全部并发/项目锁又同步等待子任务造成死锁，父任务先提交并释放，结果由独立编排层消费。没有自动向父终端回注 Prompt。

Batch：复制 `examples/batch.json`，修改 batch_id、已存在项目路径、每阶段业务 Prompt 和 checks，调用 `herdr-dispatch batch --file /absolute/path/batch.json`。每阶段 fresh Workspace/上下文；上一步验收成功才开始下一步；失败则后续跳过，不确定/人工接管则等待。同批次在阶段间保留项目资源；下一阶段只继承有限上阶段任务描述和结果摘要。支持 `common_prompt` / `common_prompt_file` 和 `prompt_file`（清单目录内）。当前只支持串行依赖，不是任意 DAG。

## 9. 状态、故障与人工控制

`queued` 排队；`creating/starting/submitting` 运行时创建；`submitted` Prompt 写入；`running` 观测执行；`waiting_input` 等待输入；`succeeded/failed` 有结果并按规则收口；`needs_review` 业务验收不足；`needs_inspection` 调用不确定或超时。超时不杀进程、不自动重复派工；待确认状态继续保留资源。

- 初次 Agent 登录/审批导致启动停住：通过 Ovis 完成审批，确认尚未提交任务且没有手动发送任务 Prompt，再 `continue-start ID --confirm`。必须是已记录工作区且失败发生在 starting 阶段，且 Agent ready。提交不确定时禁止使用该命令。
- `takeover ID` 暂停自动控制/收尾，不暂停进程；结束后 `resume ID`，只恢复监视，不重发。Ovis 不强制执行此锁。
- `resolve ID --outcome succeeded|failed --reason '实际证据' --confirmed-stopped-or-idle` 仅管理员确认 Agent 不再占资源后执行。人工通过会允许下游启动；不可随意标记成功。
- `cancel ID` 仅排队任务；在运行的任务通过人工介入停止，核对现场后 resolve。
- `retention` 列出到期已结束任务（默认 12h）；确认 Workspace 不再使用，`close ID --confirm`；必须通过当前 Agent 身份和 idle/done 校验，否则人工核查，不停止整组 Server。
- `journalctl --user -u herdr-dispatch.service -n 100 --no-pager` 和 notifier 日志检查服务。调度器重启并不重启 Herdr；非幂等中断状态保留现场。服务重启、系统重启后需核对实际 Agent 会话及结果，不承诺进程恢复。

## 10. 更新、备份、回滚

安装器每次先运行测试，通过后把程序、Skill 和模板放入用户的版本目录，并原子切换程序入口。同一版本可以重复安装。配置和 SQLite 状态保存在版本目录之外。首次配置 Herdr、Ovis、Agent 登录和 systemd 用户服务按第 3–5 节执行。

**从 v1 切换。** 暂停 cron 和上游派工，等排队与运行中的任务收尾，核对通知队列。停止已有的派工与通知服务，保留 Herdr 现场。归档旧程序、命令入口、派工 Skill、配置、unit 和完整状态目录；活跃 SQLite 使用 backup API。v2 使用新的配置和状态目录，安装器遇到旧安装会提示退出。

**升级或回退同一配置版本。** 记录当前 Git 提交，暂停派工入口，在维护窗口停止正在运行的派工和通知服务，保留任务数据库。以下命令中的 RELEASE 改成目标标签；回退时用上一次验证通过的 v2 标签或提交：


```sh
cd "$HOME/src/herdr-automation"
git fetch origin --tags
RELEASE=v0.2.0-rc.1
git checkout --detach "$RELEASE"
bash install.sh
~/.local/bin/herdr-dispatch doctor
```

检查 systemd 模板的变动，按需更新本地 unit 并执行 systemctl --user daemon-reload。预检通过后重新启动之前启用的服务，核对旧任务状态并派发一个测试任务，再恢复任务来源。预检失败时切回上一兼容版本并重新运行安装器。数据库格式发生变化时按该版本迁移说明操作；保留切换后新写入的任务记录。

## 11. 上线验收

- 两种 worker 各完成真实任务并通过文件检查；Ovis 连接三组实例，SSH 断开不影响正在运行的任务；审批正常，不绕过权限。
- 重复 ID、资源冲突、进程/CLI 中断、错误结果、超时、启动审批处理、人工接管都按设计失败关闭或等待；测试一次成功批次及一次失败阻断。
- 如启用通知，测试真实渠道与 account、禁用通知、两路送达、路由修改、失败重试；通知失败不阻断任务。确认敏感信息不进入通知/仓库。
- 先并发 2，再根据内存、CPU、磁盘、模型配额、实际状态监控延迟和外部 API 限额逐步压测；人工任务不受调度器限制。不要直接开启几十个。

官方参考：
- https://herdr.dev/tui/docs/cli-reference/
- https://herdr.dev/tui/docs/agent-automation/
- https://herdr.dev/tui/docs/socket-api/
- https://github.com/devswha/ovis/blob/main/docs/remote-pcs.md
- https://docs.openclaw.ai/tools/skills
- https://docs.openclaw.ai/cli/message
