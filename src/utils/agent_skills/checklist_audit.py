"""
Tool: Checklist Audit (SIMP-D2-032)
Purpose: Staleness audit of a project's PENDING manual-test checklists — the
         ones still sitting at the top level of the testing tree, i.e. not yet
         reviewed and moved into the completed/ subdirectory.

Two drift classes it surfaces (origin: ANML-D2-324 audit, F6/F7):
1. A pending checklist cites a ticket that is already done/wont_fix — a WARN
   with the citing line, never a verdict: pending checklists legitimately
   cite closed tickets (the fix shipped, the manual test is what is pending).
2. Code moved under the checklist since it was written: the header's
   `**Verified against:** <sha>` and `**Covers:** <paths>` are re-checked with
   `git log <sha>..HEAD -- <paths>` in the project repo. Without a Covers list
   the whole-repo commit count is reported, labelled (unscoped) — an unscoped
   number on an active repo alarms every session and trains ignoring.

It also WARNs about agent evidence written into the file (SIMP-D1-110): a line
starting `[agent]` belongs in the runner's marks (simplex checklist marks).

Layout is configured per project in projects.yaml, never hardcoded:
    testing_dir: testing          # default
    completed_subdir: completed   # default; comma-separated list allowed for
                                  # projects with legacy done-dirs (completed,complete,archive)

On master/develop (no active project) the brain's own `testing/` tree is
audited — the brain runs the same review-round workflow (SIMP-D2-080).

Only this machine's checklists are counted and listed (SIMP-D2-218, user decision 2026-11-17):
testing/ is committed on develop, so every machine's checklists reach every machine, while each
machine's tickets stay in its own tickets.db. A checklist belongs to the machines named by the
ticket ids of its `# Title` line and its "closes only on your marks" sentence (SIMP-D2-… is D2),
the rule the dashboard's runner uses for a checklist's own tickets; one naming no ticket is
counted everywhere. The others are summed on one line; --all-machines lists them too.

Standalone work-state tool — NOT a doctor check (doctor is brain health with
exit-1 semantics; work-state staleness must never fail doctor). Exit 0 whenever
an audit ran; 1 only when no project could be resolved. session_digest shows a
single conditional line via digest_line().

Usage:
    checklist_audit.py                     # active project
    checklist_audit.py --target <project>  # any registered project
    checklist_audit.py --json
    checklist_audit.py --all-machines      # also the checklists of other machines' tickets
    simplex checklist audit [...]
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    from . import project_resolver
except ImportError:
    import project_resolver
try:
    from ._common import connect_db
except ImportError:
    from _common import connect_db

TICKET_RE = re.compile(r'\b[A-Z]{2,}-[A-Z0-9]+-[0-9]+\b')
VERIFIED_RE = re.compile(r'\*\*Verified against:\*\*\s*([0-9a-fA-F]{7,40})')
COVERS_RE = re.compile(r'\*\*Covers:\*\*\s*(.+)')
CLOSED_STATUSES = {'done', 'wont_fix'}
DEFAULT_TESTING_DIR = 'testing'
DEFAULT_COMPLETED_SUBDIR = 'completed'
SUMMARY_PREFIX = '00-'   # per-day review summaries are outputs, not checklists
CHECKLIST_GLOB = '*-manual-tests.md'   # the CLAUDE.md naming convention; reports, notes and
                                       # *_reviewed.md annotations are not checklists
AGENT_EVIDENCE_TAG = '[agent]'         # agent evidence goes to the runner's marks (SIMP-D1-110)
AGENT_LINES_SHOWN = 10
CLOSES_RE = re.compile(r'\bcloses? only on your marks?\b', re.I)   # the scaffold's sentence since 2026-09-27
FENCE_PREFIX = '```'


def pending_checklists(project: dict) -> list:
    """*-manual-tests.md files in the testing tree that are not under a
    completed/ subdirectory and are not the 00- review summary."""
    testing_dir = Path(project['path']) / (project.get('testing_dir') or DEFAULT_TESTING_DIR)
    completed = {c.strip() for c in (project.get('completed_subdir') or DEFAULT_COMPLETED_SUBDIR).split(',')
                 if c.strip()}
    if not testing_dir.is_dir():
        return []
    out = []
    for p in sorted(testing_dir.rglob(CHECKLIST_GLOB)):
        parts = p.relative_to(testing_dir).parts
        if completed & set(parts[:-1]) or p.name.startswith(SUMMARY_PREFIX):
            continue
        out.append(p)
    return out


def parse_header(text: str):
    """(sha or None, [covers paths])."""
    sha = None
    m = VERIFIED_RE.search(text)
    if m:
        sha = m.group(1)
    covers = []
    m = COVERS_RE.search(text)
    if m:
        for tok in re.split(r'[,\s]+', m.group(1).strip()):
            tok = tok.strip('`*()[]<>;:').rstrip('.')
            if tok and ('/' in tok or '.' in tok):
                covers.append(tok)
    return sha, covers


def ticket_refs(text: str) -> list:
    """[(ticket_id, line_no, line)] — first occurrence of each id."""
    seen, refs = set(), []
    for n, line in enumerate(text.splitlines(), 1):
        for tid in TICKET_RE.findall(line):
            if tid in seen:
                continue
            seen.add(tid)
            refs.append((tid, n, line.strip()))
    return refs


def own_ticket_ids(text: str) -> list:
    """The ticket ids a checklist names as its own, in order, each once: those of its last
    column-0 `# ` line outside code fences (its title) and of each sentence that ends in
    "close(s) only on your mark(s)" (from the previous '. ', full stop at a line end or blank
    line). The dashboard's server/rounds.py named_ids applies the same rule to the runner's view."""
    title, fenced = '', False
    for line in text.splitlines():
        if line.lstrip().startswith(FENCE_PREFIX):
            fenced = not fenced
        elif not fenced and line.startswith('# '):
            title = line[2:]
    parts = [title]
    for m in CLOSES_RE.finditer(text):
        start = max(text.rfind('. ', 0, m.start()), text.rfind('.\n', 0, m.start()),
                    text.rfind('\n\n', 0, m.start()))
        parts.append(text[start + 2 if start >= 0 else 0:m.start()])
    out = []
    for part in parts:
        out += [tid for tid in TICKET_RE.findall(part) if tid not in out]
    return out


def machine_of(ticket_id: str):
    """The machine segment of a ticket id (`SIMP-D2-214` -> `D2`), None for any other shape."""
    parts = ticket_id.split('-')
    return parts[1].upper() if len(parts) == 3 else None


def owner_machines(text: str) -> list:
    """The machines whose tickets the checklist names as its own, sorted; [] when it names none."""
    return sorted({m for m in (machine_of(t) for t in own_ticket_ids(text)) if m})


def is_this_machines(machines: list, machine) -> bool:
    """True when the checklist counts on `machine`: it names no machine, the machine is unknown
    (projects.yaml has no `machine:`), or one of its own tickets is that machine's."""
    return not machines or not machine or machine in machines


def agent_lines(text: str) -> list:
    """1-based numbers of the lines whose stripped text starts with [agent]."""
    return [n for n, line in enumerate(text.splitlines(), 1)
            if line.strip().startswith(AGENT_EVIDENCE_TAG)]


def ticket_status(ticket_id: str):
    """Status from the ticket's own project DB (prefix-routed), read-only;
    None when the prefix is unknown, the DB is missing, or the id is absent."""
    try:
        target = project_resolver.infer_project_from_prefix(ticket_id)
        if not target:
            return None
        db = Path(project_resolver.get_ticket_db_path(target))
        if not db.exists():
            return None
        con = connect_db(f"file:{db.as_posix()}?mode=ro", uri=True)
        try:
            row = con.execute("SELECT status FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
        finally:
            con.close()
        return row[0] if row else None
    except Exception:
        return None


def commits_since(repo: Path, sha: str, covers: list):
    """(commits [oneline], unscoped: bool, error: str|None)."""
    cmd = ['git', '-C', str(repo), 'log', '--oneline', '--no-decorate', f'{sha}..HEAD']
    unscoped = not covers
    if covers:
        cmd += ['--'] + covers
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
    except Exception as e:
        return [], unscoped, f"{type(e).__name__}: {e}"
    if res.returncode != 0:
        return [], unscoped, (res.stderr.strip().splitlines() or ['git log failed'])[0]
    commits = [ln.strip() for ln in res.stdout.splitlines() if ln.strip()]
    return commits, unscoped, None


def audit_checklist(project: dict, path: Path) -> dict:
    text = path.read_text(encoding='utf-8', errors='replace')
    sha, covers = parse_header(text)
    tickets = []
    for tid, line_no, line in ticket_refs(text):
        status = ticket_status(tid)
        tickets.append({'id': tid, 'status': status, 'line_no': line_no,
                        'line': line[:160], 'closed': status in CLOSED_STATUSES})
    entry = {
        'path': path.as_posix(),
        'tickets': tickets,
        'closed_refs': [t for t in tickets if t['closed']],
        'verified_against': sha,
        'covers': covers,
        'commits_since': [],
        'unscoped': False,
        'error': None,
        'agent_lines': agent_lines(text),
        'machines': owner_machines(text),
    }
    if sha:
        commits, unscoped, err = commits_since(Path(project['path']), sha, covers)
        entry.update({'commits_since': commits, 'unscoped': unscoped, 'error': err})
    else:
        entry['error'] = 'no "**Verified against:** <sha>" header'
    return entry


def audit(project: dict, all_machines: bool = False) -> dict:
    """The audit of this machine's pending checklists (all of them with all_machines); the
    checklists of other machines' tickets are only counted, per machine, in `other_machines`."""
    testing_dir = Path(project['path']) / (project.get('testing_dir') or DEFAULT_TESTING_DIR)
    machine = project_resolver.get_machine_id()
    entries, other = [], {}
    for p in pending_checklists(project):
        machines = owner_machines(p.read_text(encoding='utf-8', errors='replace'))
        if all_machines or is_this_machines(machines, machine):
            entries.append(audit_checklist(project, p))
        else:
            key = ' '.join(machines)
            other[key] = other.get(key, 0) + 1
    return {
        'project': project['name'],
        'testing_dir': testing_dir.as_posix(),
        'testing_dir_exists': testing_dir.is_dir(),
        'machine': machine,
        'all_machines': all_machines,
        'checklists': entries,
        'other_machines': dict(sorted(other.items())),
        'summary': {
            'pending': len(entries),
            'citing_closed': sum(1 for e in entries if e['closed_refs']),
            'stale': sum(1 for e in entries if e['commits_since']),
            'errors': sum(1 for e in entries if e['error']),
            'agent_evidence': sum(1 for e in entries if e['agent_lines']),
            'other_machines': sum(other.values()),
        },
    }


def other_machines_text(result: dict) -> str:
    """'17 of other machines' tickets (D1 13 · L3 4)', '' when there are none."""
    n = result['summary']['other_machines']
    if not n:
        return ''
    by = ' · '.join(f"{k} {v}" for k, v in result['other_machines'].items())
    return f"{n} of other machines' tickets ({by})"


def digest_line(project: dict) -> str:
    """One line for session_digest, '' when the project has no testing dir
    (section omitted). Failures render UNAVAILABLE, never a healthy zero."""
    try:
        result = audit(project)
    except Exception as e:
        return f"Pending checklists: UNAVAILABLE — {type(e).__name__}: {e} (checklist_audit.py)"
    if not result['testing_dir_exists']:
        return ''
    s = result['summary']
    parts = [f"Pending checklists: {s['pending']}"]
    if s['pending']:
        detail = [f"{s['citing_closed']} cite closed tickets",
                  f"{s['stale']} have commits since verification"]
        if s['errors']:
            detail.append(f"{s['errors']} unreadable header(s)")
        if s['agent_evidence']:
            detail.append(f"{s['agent_evidence']} hold agent evidence in the file")
        parts.append(' — ' + ', '.join(detail) + ' (checklist_audit.py)')
    others = other_machines_text(result)
    if others:
        parts.append(f"; not counted: {others}")
    return ''.join(parts)


def render(result: dict) -> str:
    lines = [f"Checklist audit — {result['project']} ({result['testing_dir']})"]
    if not result['testing_dir_exists']:
        lines.append("  no testing directory — nothing to audit")
        return '\n'.join(lines)
    s = result['summary']
    lines.append(f"  pending: {s['pending']}   citing closed tickets: {s['citing_closed']}   "
                 f"commits since verification: {s['stale']}   header errors: {s['errors']}   "
                 f"agent evidence: {s['agent_evidence']}")
    others = other_machines_text(result)
    if others:
        lines.append(f"  not listed: {others}; their tickets live on those machines "
                     "(--all-machines lists them)")
    elif result.get('all_machines'):
        lines.append(f"  every machine's checklists are listed (this machine: {result.get('machine') or 'unset'})")
    for e in result['checklists']:
        lines.append('')
        lines.append(f"- {e['path']}")
        if result.get('all_machines') and e['machines']:
            lines.append(f"    machine: {' '.join(e['machines'])}")
        if e['error']:
            lines.append(f"    UNAVAILABLE: {e['error']}")
        elif e['commits_since']:
            scope = '(unscoped — no Covers list)' if e['unscoped'] else f"({len(e['covers'])} covered path(s))"
            lines.append(f"    {len(e['commits_since'])} commit(s) since {e['verified_against'][:10]} {scope}:")
            for c in e['commits_since'][:10]:
                lines.append(f"      {c}")
            if len(e['commits_since']) > 10:
                lines.append(f"      … {len(e['commits_since']) - 10} more")
        else:
            lines.append(f"    no commits since {e['verified_against'][:10]}"
                         + (' (unscoped)' if e['unscoped'] else ''))
        if e['agent_lines']:
            shown = ', '.join(f"L{n}" for n in e['agent_lines'][:AGENT_LINES_SHOWN])
            more = len(e['agent_lines']) - AGENT_LINES_SHOWN
            if more > 0:
                shown += f", … {more} more"
            lines.append(f"    WARN agent evidence in the file: {shown} - move it to the runner "
                         "(simplex checklist marks) and remove it")
        for t in e['tickets']:
            tag = 'WARN closed' if t['closed'] else (t['status'] or 'unknown')
            lines.append(f"    {t['id']:<14} {tag:<12} L{t['line_no']}: {t['line'][:90]}")
    return '\n'.join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Audit pending manual-test checklists for staleness")
    ap.add_argument('--target', help='Project name (default: active project)')
    ap.add_argument('--json', action='store_true', help='Machine-readable output')
    ap.add_argument('--all-machines', action='store_true',
                    help="Also list the checklists of other machines' tickets (default: only this machine's)")
    args = ap.parse_args(argv)
    # No active project (master/develop) = audit the brain's own testing/ tree (SIMP-D2-080)
    project = (project_resolver.get_project(args.target) if args.target
               else project_resolver.get_active_project() or project_resolver.get_project('simplex_mind'))
    if not project:
        print(f"ERROR: unknown project '{args.target}'", file=sys.stderr)
        return 1
    result = audit(project, all_machines=args.all_machines)
    print(json.dumps(result, indent=2) if args.json else render(result))
    return 0


if __name__ == '__main__':
    sys.exit(main())
