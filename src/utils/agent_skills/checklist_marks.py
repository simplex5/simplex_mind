"""
Tool: Checklist Marks (SIMP-D1-110)
Purpose: Put an agent checklist pass's step results into the dashboard's
         checklist runner as marks, for any registered project's checklist
         (the brain's own included). Agent evidence lives ONLY in the runner's
         marks, never as text inside the checklist file (user rule,
         2026-10-20), so a checklist that carries an `[agent]` line is refused.

Results file (the format the dashboard's checklist pass writes):

    {"checklist": "<path of the *-manual-tests.md>",
     "steps": {"A1": {"state": "pass" | "fail" | null, "seen": "[agent] ..."}, ...}}

- The checklist must sit at <testing root>/<YYYY-MM-DD>/<name>-manual-tests.md
  of a registered project (projects.yaml `testing_dir`, default `testing`);
  a completed/ checklist is read only in the runner and is refused.
- The runner is this checkout's dashboard/ folder (SIMP-D2-241; before, a
  separate simplex_dashboard project). Its own step parser
  (dashboard/server/checklist_steps.py steps()) gives each step's id and fingerprint;
  the fingerprint code is never copied here.
- Never over the user: a stored mark with a state, or with evidence that does
  not start with `[agent]`, is the user's and is kept; a stored `[agent]` mark
  is replaced. A step with state null and empty seen is not sent.
- Sent with PUT .../marks (merge true, header X-SM-Token) to the runner on
  127.0.0.1:$SIMPLEX_DASHBOARD_PORT (default 4317); when it does not answer,
  the marks file under dashboard/data/marks/ is written directly, merged,
  in the shape the server writes. The marks are read back and counted.

Usage:
    checklist_marks.py <results.json> [--dry-run]
    simplex checklist marks <results.json> [--dry-run]
Exit 0 on success, 1 on any ERROR (nothing is sent or written then).
"""

import argparse
import hashlib
import importlib
import json
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    from . import checklist_audit, project_resolver
except ImportError:
    import checklist_audit
    import project_resolver

DASHBOARD = Path(__file__).resolve().parents[3] / 'dashboard'   # this checkout's dashboard/
DEFAULT_PORT = '4317'
TOKEN_HEADER = 'X-SM-Token'
AGENT_PREFIX = '[agent]'
STATES = ('pass', 'fail', None)
DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
NAME_SUFFIX = '-manual-tests.md'
TIMEOUT = 10
RESULTS_SHAPE = '{"checklist": "<path>", "steps": {"<step id>": {"state": "pass" | "fail" | null, "seen": "[agent] ..."}}}'


class MarksError(Exception):
    """One or more ERROR lines; nothing has been sent or written."""

    def __init__(self, *lines):
        super().__init__(lines[0] if lines else '')
        self.lines = list(lines)


class NotAnswering(Exception):
    """The runner's server did not answer (connection refused, timeout)."""


# ── where the checklist and the runner are ──────────────────────────────────

def locate(checklist: Path) -> tuple:
    """(project name, date, name) of a pending checklist in a registered project's
    testing tree. MarksError for a completed one or a path outside every tree."""
    real = checklist.resolve()
    best = None
    for project in project_resolver.get_all_projects():
        root = (Path(project['path']).expanduser()
                / (project.get('testing_dir') or checklist_audit.DEFAULT_TESTING_DIR)).resolve()
        if real.is_relative_to(root) and (best is None or len(root.parts) > len(best[1].parts)):
            best = (project, root)
    if best is None:
        raise MarksError(f"{checklist} is under no registered project's testing folder "
                         f"(<project path>/<testing_dir>/<YYYY-MM-DD>/<name>{NAME_SUFFIX})")
    project, root = best
    parts = real.relative_to(root).parts
    completed = {c.strip() for c in (project.get('completed_subdir') or checklist_audit.DEFAULT_COMPLETED_SUBDIR)
                 .split(',') if c.strip()}
    if completed & set(parts[:-1]):
        raise MarksError(f"{checklist} is a completed checklist; the runner treats it as read only")
    if len(parts) != 2 or not DATE_RE.match(parts[0]) or not parts[1].endswith(NAME_SUFFIX):
        raise MarksError(f"{checklist} is not <testing root>/<YYYY-MM-DD>/<name>{NAME_SUFFIX} "
                         f"of project {project['name']}")
    if not real.is_file():
        raise MarksError(f"no such checklist: {checklist}")
    return project['name'], parts[0], parts[1]


def dashboard_dir() -> Path:
    if not (DASHBOARD / 'server' / 'checklist_steps.py').is_file():
        raise MarksError(f"no dashboard in this checkout ({DASHBOARD} has no server/checklist_steps.py); "
                         f"the runner holds the marks")
    return DASHBOARD


def load_steps(dashboard: Path):
    """The runner's own steps(text) -> [{id, title, line, end, fp}], imported from its folder.
    A `server` package already imported from another folder is dropped first."""
    real = dashboard.resolve()
    for mod_name in [m for m in sys.modules if m == 'server' or m.startswith('server.')]:
        origin = getattr(sys.modules[mod_name], '__file__', None)
        if not origin or not Path(origin).resolve().is_relative_to(real):
            del sys.modules[mod_name]
    if str(dashboard) not in sys.path:
        sys.path.insert(0, str(dashboard))
    try:
        return importlib.import_module('server.checklist_steps').steps
    except Exception as e:
        raise MarksError(f"cannot load the runner's step parser from "
                         f"{dashboard / 'server' / 'checklist_steps.py'}: {e}") from None


# ── refusals ────────────────────────────────────────────────────────────────

def agent_lines(path: Path, text: str) -> list:
    return [f"{path}:{n} holds agent evidence; evidence goes only into the runner's marks: "
            f"remove it from the file first"
            for n, line in enumerate(text.split('\n'), 1) if line.strip().startswith(AGENT_PREFIX)]


def check_steps(results: dict, fps: dict) -> list:
    errors, unknown = [], []
    for sid, r in results.items():
        if sid not in fps:
            unknown.append(sid)
            continue
        if not isinstance(r, dict):
            errors.append(f'step {sid}: must be {{"state": ..., "seen": ...}}')
            continue
        state, seen = r.get('state'), r.get('seen')
        if seen is not None and not isinstance(seen, str):
            errors.append(f"step {sid}: seen must be text")
            continue
        seen = (seen or '').strip()
        if state not in STATES:
            errors.append(f"step {sid}: state must be pass, fail or null, not {state!r}")
        elif state and not seen:
            errors.append(f"step {sid}: {state} needs a seen text starting with {AGENT_PREFIX}")
        elif seen and not seen.startswith(AGENT_PREFIX):
            errors.append(f"step {sid}: seen must start with {AGENT_PREFIX}")
    if unknown:
        errors.append(f"unknown step id(s): {', '.join(unknown)}")
    return errors


def is_user_mark(mark) -> bool:
    """A stored mark is the user's when it has a state or evidence and the evidence is not
    the agent's ([agent]); one linked to an issue or a finding is the user's too."""
    if not isinstance(mark, dict):
        return False
    seen = str(mark.get('seen') or '').strip()
    if mark.get('issue') or mark.get('finding'):
        return True
    return bool(mark.get('state') or seen) and not seen.startswith(AGENT_PREFIX)


# ── the runner: server first, its marks file when the server does not answer ─

def _request(method: str, url: str, token: str, body: dict = None) -> dict:
    data = json.dumps(body).encode('utf-8') if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={TOKEN_HEADER: token, 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return json.loads(resp.read().decode('utf-8') or '{}')
    except urllib.error.HTTPError as e:
        detail = e.read().decode('utf-8', errors='replace').strip()
        raise MarksError(f"the runner answered {method} with {e.code}: {detail}") from None
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        raise NotAnswering(str(getattr(e, 'reason', e))) from None


def _read_file(marks_file: Path) -> dict:
    try:
        stored = json.loads(marks_file.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        raise MarksError(f"marks file unreadable: {marks_file}: {e}") from None
    if isinstance(stored, dict) and isinstance(stored.get('marks'), dict):
        return stored
    return {}


def _marks_of(stored) -> dict:
    marks = stored.get('marks') if isinstance(stored, dict) else None
    return {k: v for k, v in marks.items() if isinstance(v, dict)} if isinstance(marks, dict) else {}


def _write_file(marks_file: Path, sha: str, now: int, out: dict) -> None:
    """Merge `out` over the stored marks and write the file atomically, mode 0o600, in the
    shape the server writes ({sha256, saved_at, marks})."""
    stored = _read_file(marks_file)
    merged = _marks_of(stored)
    merged.update(out)
    old = stored.get('saved_at')
    saved_at = max(now, old) if isinstance(old, int) and not isinstance(old, bool) else now
    text = json.dumps({'sha256': sha, 'saved_at': saved_at, 'marks': merged}, ensure_ascii=False, indent=1) + '\n'
    marks_file.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=marks_file.parent, prefix='.' + marks_file.name + '.', suffix='.tmp')
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(text.encode('utf-8'))
        os.chmod(tmp, 0o600)
        os.replace(tmp, marks_file)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise


def _held(marks: dict, fps: dict) -> tuple:
    """(marked, notes) as the runner page counts them: a stored mark shows only on the step whose
    fingerprint it carries (marks.ts applySavedMarks), and the page's meter counts a step as marked
    only when its mark has a state (view.tsx markCounts); a matching mark with no state and some
    evidence is a note."""
    shown = [marks[sid] for sid, fp in fps.items() if isinstance(marks.get(sid), dict) and marks[sid].get('fp') == fp]
    marked = sum(1 for m in shown if m.get('state') in ('pass', 'fail'))
    notes = sum(1 for m in shown if not m.get('state') and str(m.get('seen') or '').strip())
    return marked, notes


# ── the pass ────────────────────────────────────────────────────────────────

def run(results_path: Path, dry_run: bool = False) -> dict:
    try:
        raw = json.loads(results_path.read_text(encoding='utf-8'))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        raise MarksError(f"cannot read the results file {results_path}: {e}") from None
    if not isinstance(raw, dict) or not isinstance(raw.get('checklist'), str) or not isinstance(raw.get('steps'), dict):
        raise MarksError(f"{results_path}: results must be {RESULTS_SHAPE}")
    checklist = Path(raw['checklist']).expanduser()
    project, day, name = locate(checklist)
    dashboard = dashboard_dir()
    data = checklist.resolve().read_bytes()
    try:
        text = data.decode('utf-8')
    except UnicodeDecodeError as e:
        raise MarksError(f"{checklist} is not UTF-8 text: {e}") from None
    errors = agent_lines(checklist, text)
    fps = {s['id']: s['fp'] for s in load_steps(dashboard)(text)}
    errors += check_steps(raw['steps'], fps)
    if errors:
        raise MarksError(*errors)

    sha = hashlib.sha256(data).hexdigest()
    port = os.environ.get('SIMPLEX_DASHBOARD_PORT') or DEFAULT_PORT
    url = f"http://127.0.0.1:{port}/api/checklists/{project}/{day}/{name}/marks"
    token_file = dashboard / 'data' / 'token'
    token = token_file.read_text(encoding='utf-8').strip() if token_file.is_file() else ''
    marks_file = dashboard / 'data' / 'marks' / project / day / f"{name}.json"

    direct = False
    try:
        stored = _marks_of(_request('GET', url, token))
    except NotAnswering:
        direct = True
        stored = _marks_of(_read_file(marks_file))

    now = int(time.time() * 1000)
    out, kept = {}, [sid for sid in fps if is_user_mark(stored.get(sid))]
    for sid, r in raw['steps'].items():
        if sid in kept:
            continue
        state, seen = r.get('state'), (r.get('seen') or '').strip()
        if state is None and not seen:
            continue
        out[sid] = {'state': state, 'seen': seen, 'fp': fps[sid], 'saved_at': now}

    summary = {
        'name': name, 'project': project,
        'pass': sum(1 for m in out.values() if m['state'] == 'pass'),
        'fail': sum(1 for m in out.values() if m['state'] == 'fail'),
        'notes': sum(1 for m in out.values() if m['state'] is None),
        'kept': len(kept),
        'blank': sum(1 for sid in fps if sid not in out and sid not in kept),
        'steps': len(fps), 'dry_run': dry_run, 'written_direct': False,
    }
    if dry_run:
        summary['held'], summary['held_notes'] = _held({**stored, **out}, fps)
        return summary

    if out and not direct:
        try:
            _request('PUT', url, token, {'marks': out, 'sha256': sha, 'saved_at': now, 'merge': True})
        except NotAnswering:
            direct = True
    if out and direct:
        _write_file(marks_file, sha, now, out)
        summary['written_direct'] = True
    if direct:
        back = _marks_of(_read_file(marks_file))
    else:
        try:
            back = _marks_of(_request('GET', url, token))
        except NotAnswering:
            raise MarksError("marks sent, but the runner stopped answering before they could be read back") from None
    summary['held'], summary['held_notes'] = _held(back, fps)
    return summary


def summary_line(s: dict) -> str:
    return (f"{'DRY RUN' if s['dry_run'] else 'OK'} {s['name']} ({s['project']}): sent pass {s['pass']}, "
            f"fail {s['fail']}, notes {s['notes']}; kept {s['kept']} user mark(s); {s['blank']} step(s) not sent by this pass; "
            f"the runner holds {s['held']} of {s['steps']} steps marked"
            + (f" and {s['held_notes']} note(s)" if s['held_notes'] else ''))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Put an agent checklist pass's results into the dashboard runner as marks")
    ap.add_argument('results', help=f"Results file: {RESULTS_SHAPE}")
    ap.add_argument('--dry-run', action='store_true', dest='dry_run', help="Print the counts; send nothing")
    args = ap.parse_args(argv)
    try:
        s = run(Path(args.results).expanduser(), dry_run=args.dry_run)
    except MarksError as e:
        for line in e.lines:
            print(f"ERROR {line}")
        return 1
    print(summary_line(s))
    if s['written_direct']:
        print("(server not answering: marks file written directly)")
    return 0


if __name__ == '__main__':
    sys.exit(main())
