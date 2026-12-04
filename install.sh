#!/usr/bin/env bash
set -euo pipefail
umask 077
SRC=$(cd "$(dirname "$0")" && pwd)
DEST="$HOME/.local/share/herdr-dispatch"
BIN="$HOME/.local/bin/herdr-dispatch"
CONF="$HOME/.config/herdr-dispatch/config.json"
SKILLS=${OPENCLAW_SKILLS_DIR:-"$HOME/.openclaw/skills"}
for x in "$DEST" "$BIN" "$SKILLS/herdr-dispatch"; do
  if [[ -e "$x" || -L "$x" ]]; then echo "Refusing to overwrite: $x" >&2; exit 1; fi
done
command -v python3 >/dev/null
python3 -c 'import sys; assert sys.version_info >= (3,10)'
(cd "$SRC" && python3 -m unittest discover -s tests -v)
mkdir -p "$DEST" "$(dirname "$BIN")" "$(dirname "$CONF")" "$SKILLS/herdr-dispatch"
cp "$SRC/dispatch.py" "$DEST/dispatch.py"
cp "$SRC/README.md" "$DEST/README.md"
cp -r "$SRC/examples" "$DEST/"
cp "$SRC/SKILL.md" "$SKILLS/herdr-dispatch/SKILL.md"
if [[ ! -e "$CONF" ]]; then cp "$SRC/config.example.json" "$CONF"; fi
cat > "$BIN" <<'WRAPPER'
#!/bin/sh
exec python3 "$HOME/.local/share/herdr-dispatch/dispatch.py" "$@"
WRAPPER
chmod 700 "$BIN"; chmod 600 "$CONF"
echo "Installed. Configure $CONF, then install user systemd units per README."
