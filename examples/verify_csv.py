#!/usr/bin/env python3
"""Example only: verify a local report.csv with item,value columns and >=1 finite numeric row."""
import csv, math
from pathlib import Path
try:
    path=Path('report.csv')
    if not path.is_file() or path.stat().st_size > 10_000_000:
        raise ValueError('missing or oversized report')
    with path.open(encoding='utf-8', newline='') as f:
        r=csv.DictReader(f)
        if r.fieldnames != ['item','value']:
            raise ValueError('wrong columns')
        rows=list(r)
    if not rows or any(not x['item'].strip() or not math.isfinite(float(x['value'])) for x in rows):
        raise ValueError('invalid data')
except (ValueError, OSError, TypeError, KeyError, AttributeError):
    raise SystemExit(1)
