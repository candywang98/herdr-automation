#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else "Python 3.10+ required")'
export PYTHONDONTWRITEBYTECODE=1
python3 -m unittest discover -s tests -q
exec python3 install.py
