"""
Tool: Hook Timing — how long each hook's runs took, from hooks.db (SIMP-D1-188)
Purpose: Every hook writes one 'invocation' row per run into hooks.db
         hook_events with its duration_ms (hook_state.log_event). This reads
         them, read-only, and prints per hook the count, median, p90 and
         max in milliseconds over a range of days.

Usage:
    python hook_timing.py [--hook NAME] [--since YYYY-MM-DD] [--until YYYY-MM-DD] [--db PATH]
    simplex hooks timing [--hook NAME] [--since DATE] [--until DATE] [--db PATH]

The dates are UTC and inclusive (hooks.db stores created_at in UTC); without
--since every row from the first, without --until up to the last. --db
defaults to hook_state.DB_PATH and is opened mode=ro. Rows without a
duration are left out. No rows in the range: says so, exit 0.

Exit codes: 0 done, 1 hooks.db missing or unreadable, 2 usage.
"""

import argparse
import sqlite3
import statistics
import sys
from datetime import datetime
from pathlib import Path

try:
    from . import hook_state
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import hook_state
try:
    from .._common import connect_db
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from _common import connect_db

CHECK = "invocation"


def _percentile(values: list, q: float) -> float:
    """Linear interpolation between the closest ranks (recall_eval's percentile)."""
    values = sorted(values)
    pos = (len(values) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(values) - 1)
    return values[lo] + (values[hi] - values[lo]) * (pos - lo)


def timings(db: Path, hook=None, since=None, until=None) -> list:
    """[{hook, count, median_ms, p90_ms, max_ms}] by hook name over the
    invocation rows with a duration in the inclusive UTC date range;
    hooks.db read-only. Raises sqlite3.Error when it cannot be read."""
    sql = ["SELECT hook, duration_ms FROM hook_events WHERE check_name = ? AND duration_ms IS NOT NULL"]
    params = [CHECK]
    if hook:
        sql.append("AND hook = ?")
        params.append(hook)
    if since:
        sql.append("AND created_at >= ?")
        params.append(f"{since} 00:00:00")
    if until:
        sql.append("AND created_at < date(?, '+1 day')")
        params.append(until)
    con = connect_db(f"file:{Path(db).as_posix()}?mode=ro", uri=True)
    try:
        rows = con.execute(" ".join(sql), params).fetchall()
    finally:
        con.close()
    by_hook = {}
    for name, ms in rows:
        by_hook.setdefault(name, []).append(ms)
    return [{"hook": name, "count": len(v), "median_ms": statistics.median(v), "p90_ms": _percentile(v, 0.9),
             "max_ms": max(v)} for name, v in sorted(by_hook.items())]


def _date(text: str) -> str:
    try:
        datetime.strptime(text, "%Y-%m-%d")
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not YYYY-MM-DD")
    return text


def _range(since, until) -> str:
    return f"{since or 'the first row'} to {until or 'the last row'} (UTC, inclusive)"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(allow_abbrev=False, description="Hook run times from hooks.db, per hook: count, median, p90, max "
                                             "(SIMP-D1-188)")
    ap.add_argument("--hook", help="one hook only (its name in hook_events, e.g. memory_recall)")
    ap.add_argument("--since", type=_date, help="from this UTC date, inclusive (YYYY-MM-DD)")
    ap.add_argument("--until", type=_date, help="up to this UTC date, inclusive (YYYY-MM-DD)")
    ap.add_argument("--db", type=Path, help="the hooks.db to read (default: this checkout's database/hooks.db)")
    args = ap.parse_args(argv)
    if args.since and args.until and args.since > args.until:
        ap.print_usage(sys.stderr)
        print(f"error: --since {args.since} is after --until {args.until}", file=sys.stderr)
        return 2
    db = Path(args.db) if args.db is not None else Path(hook_state.DB_PATH)
    if not db.is_file():
        print(f"ERROR no hooks.db at {db}")
        return 1
    try:
        rows = timings(db, args.hook, args.since, args.until)
    except sqlite3.Error as e:
        print(f"ERROR cannot read {db}: {e}")
        return 1
    what = f"hook {args.hook}" if args.hook else "any hook"
    if not rows:
        print(f"No invocation rows with a duration for {what} in {db}, {_range(args.since, args.until)}.")
        return 0
    print(f"Hook run times in {db}, {_range(args.since, args.until)}:")
    width = max(len("hook"), *(len(r["hook"]) for r in rows))
    print(f"{'hook':<{width}}  {'count':>7}  {'median ms':>10}  {'p90 ms':>10}  {'max ms':>10}")
    for r in rows:
        print(f"{r['hook']:<{width}}  {r['count']:>7}  {r['median_ms']:>10.1f}  {r['p90_ms']:>10.1f}  "
              f"{r['max_ms']:>10.1f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
