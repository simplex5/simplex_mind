"""
Tool: Checklist Complete (SIMP-D2-080)
Purpose: Close a review round the way animal-town does, mechanically:
         (1) the user's annotated twin `<name>_reviewed.md` must exist;
         (2) a block is appended to that day's `00-REVIEW_SUMMARY.md` (result +
             tickets created, titles pulled from the ticket DB) — a user-facing
             digest only, never read back as state;
         (3) both files move into `testing/<date>/completed/` (git mv when the
             file is tracked, plain move otherwise), so the top level of a day
             folder is always what still needs testing plus the summary.

Ticket creation from the annotations happens BEFORE this tool runs (order is
fixed: tickets first, then summary, then move) — pass their ids in --tickets.

Usage:
    checklist_complete.py <checklist-path> --result "<one line>" [--tickets ID ...]
    simplex checklist complete <checklist-path> --result "..." [--tickets ID ...]
"""

import argparse
import getpass
import re
import shutil
import socket
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    from .tickets import ticket_db
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent / "tickets"))
    import ticket_db

SUMMARY_NAME = '00-REVIEW_SUMMARY.md'
COMPLETED = 'completed'

# Identity scrub (SIMP-D2-090): pasted evidence carries the tester's shell
# prompt and home paths; testing/ is committed on develop in a public repo, so
# both files are neutralised before they move. Placeholders are stable so a
# scrubbed file scrubs to itself.
USER_PH = '<user>'
HOST_PH = '<host>'
_BASH_PROMPT_RE = re.compile(r'^(\S+)@(\S+)( MINGW64| MSYS| CYGWIN|:~| ~)', re.M)
_PS_PROMPT_RE = re.compile(r'(PS [A-Za-z]:[\\/]Users[\\/])(?!<user>)([^\\/>\s]+)')
_WIN_HOME_RE = re.compile(r'([A-Za-z]:[\\/]{1,2}Users[\\/]{1,2})(?!<user>)([^\\/\s"`\'|>)]+)')
_POSIX_HOME_RE = re.compile(r'((?:/[a-z]/Users/|/home/|/Users/))(?!<user>)([^/\s"`\'|>)]+)')


def scrub_identity(text: str, username: str = None, hostname: str = None) -> tuple:
    """Replace shell prompts, home-directory paths and this machine's literal
    user/host names with placeholders. Returns (text, replacements)."""
    count = 0

    def sub(rx, repl, s):
        nonlocal count
        s2, n = rx.subn(repl, s)
        if s2 != s:  # already-placeholder matches are not replacements (idempotent count)
            count += n
        return s2

    text = sub(_BASH_PROMPT_RE, lambda m: f"user@host{m.group(3)}", text)
    text = sub(_PS_PROMPT_RE, lambda m: f"{m.group(1)}{USER_PH}", text)
    text = sub(_WIN_HOME_RE, lambda m: f"{m.group(1)}{USER_PH}", text)
    text = sub(_POSIX_HOME_RE, lambda m: f"{m.group(1)}{USER_PH}", text)
    username = username if username is not None else _safe(getpass.getuser)
    hostname = hostname if hostname is not None else _safe(socket.gethostname)
    for literal, ph in ((username, USER_PH), (hostname, HOST_PH)):
        if literal and len(literal) >= 3:
            text = sub(re.compile(r'(?<![A-Za-z0-9])' + re.escape(literal) + r'(?![A-Za-z0-9])'), ph, text)
    return text, count


def _safe(fn):
    try:
        return fn()
    except Exception:
        return None


def scrub_file(path: Path) -> int:
    """Scrub one file in place; returns the replacement count (0 = untouched)."""
    original = path.read_text(encoding='utf-8')
    scrubbed, n = scrub_identity(original)
    if n and scrubbed != original:
        path.write_text(scrubbed, encoding='utf-8', newline='')
    return n


def _tracked(path: Path) -> bool:
    try:
        res = subprocess.run(['git', '-C', str(path.parent), 'ls-files', '--error-unmatch', path.name],
                             capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10)
        return res.returncode == 0
    except Exception:
        return False


def _move(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if _tracked(src):
        res = subprocess.run(['git', '-C', str(src.parent), 'mv', src.name, str(dst)],
                             capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10)
        if res.returncode == 0:
            return
    shutil.move(str(src), str(dst))


def summary_block(checklist: Path, result: str, tickets: list) -> str:
    lines = [f"## {checklist.name} — {datetime.now().strftime('%Y-%m-%d %H:%M')}", "",
             f"**Result:** {result.strip()}", "", "**Tickets:**"]
    if tickets:
        for tid in tickets:
            got = ticket_db.get_ticket(tid.upper())
            title = got['ticket']['title'] if got.get('success') else '(not found in any ticket DB)'
            lines.append(f"- {tid.upper()} — {title}")
    else:
        lines.append("- (none)")
    lines.append("")
    return "\n".join(lines) + "\n"


def complete(checklist: Path, result: str, tickets: list, scrub: bool = True) -> dict:
    checklist = checklist.resolve()
    if not checklist.is_file() or not checklist.name.endswith('-manual-tests.md'):
        return {"success": False, "error": f"not a checklist: {checklist}"}
    if COMPLETED in checklist.parts:
        return {"success": False, "error": f"already completed: {checklist}"}
    reviewed = checklist.with_name(checklist.name[:-3] + '_reviewed.md')
    if not reviewed.is_file():
        return {"success": False, "error": (
            f"no reviewed twin: {reviewed.name} — the user returns the annotated copy under that "
            f"name; a round is not complete without it")}
    scrubbed = 0
    if scrub:  # identity out of the evidence BEFORE it lands in completed/ (SIMP-D2-090)
        scrubbed = scrub_file(checklist) + scrub_file(reviewed)
    day_dir = checklist.parent
    summary = day_dir / SUMMARY_NAME
    header = "" if summary.exists() else f"# Review summary — {day_dir.name}\n\nUser-facing digest of returned checklists. Not state: the queue lives in the ticket DB.\n\n"
    with summary.open('a', encoding='utf-8') as f:
        f.write(header + summary_block(checklist, result, tickets))
    dest_dir = day_dir / COMPLETED
    moved = []
    for src in (checklist, reviewed):
        dst = dest_dir / src.name
        _move(src, dst)
        moved.append(dst.as_posix())
    return {"success": True, "summary": summary.as_posix(), "moved": moved, "scrubbed": scrubbed}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Complete a review round: summary entry + move to completed/")
    ap.add_argument('checklist', help="Path of the original checklist (not the _reviewed twin)")
    ap.add_argument('--result', required=True, help="One-line outcome for the day's summary")
    ap.add_argument('--tickets', nargs='*', default=[], help="Ticket IDs created from the annotations")
    ap.add_argument('--no-scrub', action='store_true', dest='no_scrub',
                    help="Keep shell prompts / home paths / user+host names in the evidence "
                         "(default: replaced with <user>/<host> placeholders — SIMP-D2-090)")
    args = ap.parse_args(argv)
    res = complete(Path(args.checklist), args.result, args.tickets, scrub=not args.no_scrub)
    if not res.get('success'):
        print(f"ERROR {res['error']}")
        return 1
    print(f"OK scrubbed {res['scrubbed']} identity token(s) from the pair"
          if not args.no_scrub else "OK scrub skipped (--no-scrub)")
    print(f"OK summary updated: {res['summary']}")
    for m in res['moved']:
        print(f"   moved -> {m}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
