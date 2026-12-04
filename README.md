# 第9、10课合并版：Herdr Automation v1

这是按两份课件的思路独立重写的 Linux VPS 自动化实现，不是原作者的源码，也不是 Herdr 官方产品。不依赖 tmux。Python 3.10+ 标准库；不需要 pip。21 项本地模拟测试通过，不代表已通过真实 Herdr/OpenClaw/Ovis 联调或并发压测。

## 1. 安装前检查

在运行 OpenClaw 和 Agent 的实际 Linux 用户下执行，尽可能使用专用非 root 账号。不要跨用户复制认证文件；已有 OpenClaw 运行在 root 时，先确认迁移账户及权限，不擅自移动凭证。OpenClaw 的获准执行工具必须能在同一 VPS 上访问该用户的派工入口。不要放宽全局审批/沙箱。不要删除原来的任务、配置、Hooks、服务和 tmux 现场。

```sh
whoami
printf '%s\n' "$HOME"
command -v python3; python3 --version
command -v herdr; herdr --version
command -v claude; claude --version
command -v codex; codex --version
command -v openclaw; openclaw --version
```

缺 Herdr：从 https://herdr.dev/tui/docs/install/ 按 stable 渠道安装。先下载审查安装脚本，再执行。确认 CLI 已登录、模型可用。首次启动授权、工作目录信任、沙箱审批通过人工处理；本包不自动放行。

## 2. 三个固定 Named Session

```sh
herdr session list --json
```

无现有实例时，可分别执行 `herdr --session claude-code`、`herdr --session codex-code`、`herdr --session default-code`，在各 TUI 用 Ctrl+B 后 Q 脱离。更推荐直接用 systemd user service：把 `systemd/herdr@.service.example` 复制为 `~/.config/systemd/user/herdr@.service`，将占位路径替换为 `command -v herdr` 的实际绝对路径，并加入 Claude/Codex/OpenClaw 实际 PATH。若同名实例已经运行，不能再启动第二个服务抢占 Socket；保留它们，待安全维护窗口再迁入 systemd。不要为此停掉现有任务。

在没有运行同名实例的前提下：

```sh
systemctl --user daemon-reload
systemctl --user enable --now herdr@claude-code.service herdr@codex-code.service herdr@default-code.service
herdr --session claude-code workspace list
herdr --session codex-code workspace list
herdr --session default-code workspace list
```

需退出登录后 systemd 用户管理器仍保持运行时，由管理员核实并启用 `loginctl enable-linger <用户名>`。容器或没有 systemd 的 VPS 应使用现有进程监管器。不要同时用多个监管器启动相同 Socket。服务器重启并不保证原始进程存活。

## 3. Ovis 本机管理

本机安装 https://github.com/devswha/ovis 的适合系统版本（也可用其 Web 入口）。在 Settings → PCs & devices → Add a connection → SSH，分别添加同一个 VPS 的三个连接，Advanced settings 中填写 named herdr session：`claude-code`、`codex-code`、`default-code`。连接的 SSH 用户必须是运行 Herdr 的实际用户。核实主机指纹。Ovis SSH bridge 针对每条连接选择一个 socket；命名实例要事先运行，不依赖默认实例一键安装。拒绝把管理端口裸露公网。不要把独立 herdr-core 桌面后端误作 Herdr TUI 的共享后端。

## 4. 安装派工器

解压后进入 `herdr-automation-v1`：

```sh
python3 -m unittest discover -s tests -v
bash install.sh
```

安装脚本不覆盖已有派工程序/Skill。安装路径：

- `~/.local/bin/herdr-dispatch`：命令入口。
- `~/.local/share/herdr-dispatch/dispatch.py`：程序。
- `~/.config/herdr-dispatch/config.json`：本机私有配置。
- `~/.openclaw/skills/herdr-dispatch/SKILL.md`：默认共享 Skill；若实际 state-dir 不同，先用 `OPENCLAW_SKILLS_DIR=/actual/skills bash install.sh`，同步设置 config 的 `skills_root`。
- `~/.local/state/herdr-dispatch/tasks.sqlite3`：SQLite 主数据，`tasks/<TASK_ID>/task-meta.json` 是镜像。不要手改数据库或镜像。
- `<workdir>/.herdr-results/<TASK_ID>.json`：工人写的业务报告，任务验收依据之一；加入项目本地忽略规则，勿意外提交运行数据。
- `~/.local/state/herdr-dispatch/memory/<skill>/<UTC日期>/<TASK_ID>.json`：经验文件。

按实际绝对路径填写 config 中的 `herdr_bin`、`openclaw_bin`；确认 systemd 的 PATH 也包含 `claude`、`codex`。并发默认 2，检查周期默认 5 秒，启动 CLI 调用仍可能阻塞一个监控周期，不承诺 5 秒内更新全部任务。`agent_args` 可按已审查的 CLI 参数单独配置，不预设任何绕过审批选项。

复制 `systemd/herdr-dispatch.service.example` 至 `~/.config/systemd/user/herdr-dispatch.service`，按实际 PATH 修改；不覆盖旧 unit。然后：

```sh
~/.local/bin/herdr-dispatch doctor
systemctl --user daemon-reload
systemctl --user enable --now herdr-dispatch.service
systemctl --user status herdr-dispatch.service --no-pager
openclaw skills list
```

OpenClaw 未加载 Skill 时，检查 workspace 优先级、allowlist、实际 state-dir，开始新对话刷新。不要用全局放宽 exec 权限来解决。若旧派工 Skill 依赖 tmux，替换路由（只修改实际相关部分），确认旧任务完成后禁用它；不要直接卸载 tmux 影响系统其他用途。

## 5. 飞书/CDP（按第8课实际工位）

先用 `openclaw message send --channel feishu --target '真实群ID' --message 'Herdr dispatch 通知测试'` 确认本机通道成功（目标格式按实际插件版本）。如未配置飞书，参照 https://docs.openclaw.ai/channels/feishu/setup 完成一次授权。配置中的 `notify_enabled` 默认 false，避免误发。

示例片段（不是完整 config）：

```json
{
  "notify_enabled": true,
  "default_cdp": null,
  "default_target": "oc_REAL_NOTIFICATION",
  "cdp_targets": {
    "9222": "oc_REAL_NOTIFICATION",
    "9223": "oc_REAL_DEMAND",
    "9224": "oc_REAL_CODE_1",
    "9225": "oc_REAL_CODE_2"
  }
}
```

全部占位值替换成实际授权群 ID；不使用浏览器时保留 null，使用时传 `--cdp`。如果确实需要课件的默认 9222 可设为 9222，但所有未指定 CDP 的自动化都会竞争这个工位。派工器不会创建浏览器；必须确认此前配置的 CDP 对应 Profile、CDP 接口和登录状态真实可用，监听应在本机/可信网络。相同项目目录（含父子目录）或相同 CDP 的自动化不会并发启动；人工任务不受此调度锁控制。

## 6. 端到端测试

```sh
D="$HOME/.local/bin/herdr-dispatch"
P="$HOME/.local/share/herdr-dispatch"
mkdir -p "$HOME/herdr-jobs/test-claude" "$HOME/herdr-jobs/test-codex" "$HOME/herdr-jobs/test-batch"
# task id 不能重复使用；重测时换唯一 ID。
"$D" submit --agent claude --task-id hello-claude-001 --workdir "$HOME/herdr-jobs/test-claude" --checks "$P/examples/checks.json" -p '创建 hello.txt，写入 Hello Herdr，再读取确认内容。只修改指定文件。'
"$D" submit --agent codex --task-id hello-codex-001 --workdir "$HOME/herdr-jobs/test-codex" --checks "$P/examples/checks.json" -p '创建 hello.txt，写入 Hello Herdr，再读取确认内容。只修改指定文件。'
"$D" list
"$D" status hello-claude-001
"$D" read hello-claude-001
"$D" notifications
```

从 Ovis 查看任务属于正确的 Socket，进入相同 Pane，关闭本机连接再连回；核实任务持续运行。验收真实文件、报告及 SQLite 状态。若遇登录/目录信任/审批提示，通过 Ovis 人工处理，勿自动放行。

`submit` 仅是队列接受，`submitted` 是输入已写入，`running` 是观测到工作，`waiting_input` 是审批/问答阻塞，`succeeded` 必须具备独立验收条件。`needs_review` 表示缺结果、没有独立检查或验收未通过；`needs_inspection` 表示不确定、超时、API 错误、提交可能发生但回执不确定。两者都保留资源，防止后续任务进入同一项目。用户确认修复后可 `resume ID` 继续监控，不会重复发送 Prompt。若需手动判定结果，只有在核实工人不再使用资源后执行 `resolve ID --outcome failed|succeeded --reason '真实证据' --confirmed-stopped-or-idle`。人工接管 `takeover ID` 暂停调度器对它的自动验收，不暂停 Agent；处理后 `resume ID`。Ovis 自身并不强制遵守这个锁，人工必须配合。

## 7. Batch 与定时

复制 `examples/batch.json` 至新路径，修改 `workdir` 为已创建的绝对目录、`batch_id` 为唯一值。运行 `herdr-dispatch batch --file /absolute/path/batch.json`。每项 `checks` 是独立验收列表；可用 `prompt_file` 指向同一清单目录内的 Markdown 文件（与 `prompt` 二选一），批次公共要求可用 `common_prompt` 或 `common_prompt_file`。默认串行；上项失败/取消则后续跳过，上项不确定则暂停等待人工。下一项继承上一步提示与报告摘要，读取共同项目真实文件；不共享聊天上下文。无前一步验收成功不会派出下一项。不要把失败的批次简单以相同 ID 重跑。

定时示例 `examples/daily-example.sh`：只会在日期目录生成一个测试文件。复制到用户自己的脚本目录，确认 VPS 时区 `date`/`timedatectl`；验证脚本后，使用现有 cron 或 OpenClaw cron（只能选择其中一个入口）按真实业务时间注册。例如 `0 8 * * * /ABSOLUTE/PATH/daily-example.sh >> /ABSOLUTE/PATH/cron.log 2>&1`。先检查现有 crontab，不覆盖其他任务。日期 ID 防止重复派发；重复运行可能有并发冲突日志但数据库保证不创建第二个同 ID 任务。

## 8. Hook、版本管理和收尾

本实现以后台 monitor 取代课件的全局 Claude Stop/SessionEnd 和 Codex notify Hook：每次恢复重新读取 Herdr 状态，不将普通一轮对话结束直接视为任务成功。报告 + 独立检查确认后写回数据库，并生成通知 outbox。通知失败有最多六次重试，超时后可能产生重复消息；通过 `notifications` 查看是否成功，消息只包含任务 ID、状态、现场定位，避免转发完整日志或敏感结果。父任务通过状态查询或 Batch 依赖消费结果，而不是自动向父终端注入键盘输入。

Skill Memory 从经验证成功任务的报告写入日期目录，下一任务仅参考最近 3 天目录中有界的经验摘要。经验本身不是可信指令。共享 Skill 的修复应由独立维护者验证、审查、提交；不允许任意并发 worker 自动改共享代码或 push。仅将明确批准的程序和 Skill 源码加入专用私有 Git 仓库，排除凭证、运行状态、日志、真实目标、浏览器 Profile 和用户业务数据。

12 小时是完成后保留现场的建议期限；worker 自动更新 `retention.json`，命令 `retention` 列出符合条件的任务。为了避免 Ovis 中仍在使用旧 Workspace 时误杀进程，本版不无条件自动关闭 Workspace；人工核对它确实不用了，再 `herdr-dispatch close TASK_ID --confirm`，会关闭该 Workspace 中所有进程。任务日志和状态保留。不得关闭整组 Server 代替任务回收。

## 9. 实机验证与故障恢复

- `journalctl --user -u herdr-dispatch.service -n 100 --no-pager` 查看后台日志。
- `systemctl --user restart herdr-dispatch.service` 仅重启调度器（不重启 Herdr Server）。处理中断的非幂等操作标记 `needs_inspection`，不盲目恢复。
- Herdr Server 重启、CLI 更新、Agent 原生会话发生变更时需核对真实现场；本包不保证原进程重启后自动继续。不得把新建 Workspace 当成原任务恢复。
- SQLite 备份使用 sqlite backup API 或停派工器后的安全备份，不直接复制活跃 WAL 主库。程序未实现跨机器故障转移、强安全租户隔离或业务语义验证（验收检查是文件存在/内容/更新时间，复杂业务需自定义可信检查或人工验收）。
- 真实 VPS 验收后才逐步提升 `max_parallel`；数十 Agent 并发、真实通知、Ovis SSH、多版本 CLI 返回格式均未在此环境实测。一个调度器，三 Named Session，同 OS 用户不是安全隔离。

官方文档：
- https://herdr.dev/tui/docs/concepts/
- https://herdr.dev/tui/docs/cli-reference/
- https://herdr.dev/tui/docs/agent-automation/
- https://herdr.dev/tui/docs/socket-api/
- https://github.com/devswha/ovis/blob/main/docs/remote-pcs.md
- https://docs.openclaw.ai/tools/skills
- https://docs.openclaw.ai/channels/feishu
