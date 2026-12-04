#!/usr/bin/env bash
# Copy and edit before registering in cron. This is a safe, local file-only example.
set -euo pipefail
export PATH="$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin:$PATH"
DISPATCH="$HOME/.local/bin/herdr-dispatch"
DAY=$(date +%F)
ID="daily-report-$DAY"
WORKDIR="$HOME/herdr-jobs/daily-report/$DAY"
mkdir -p "$WORKDIR"
if "$DISPATCH" status "$ID" >/dev/null 2>&1; then exit 0; fi
CHECKS="$WORKDIR/checks.json"
printf '%s\n' '[{"path":"daily.txt","contains":"Herdr daily report","fresh":true}]' > "$CHECKS"
"$DISPATCH" submit --agent claude --task-id "$ID" --workdir "$WORKDIR" --checks "$CHECKS" -p '在当前目录创建 daily.txt，写入 Herdr daily report 和今天的日期。只处理这个文件。'
