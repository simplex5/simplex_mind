"""
Tool: Checklist Scaffold (SIMP-D2-080)
Purpose: Create a manual-test checklist for a user-facing change in the
         layout the brain and animal-town share, with the header block the
         staleness auditor parses and the prerequisites every round needs,
         then record the path on the ticket so the closure guard can see it.

    testing/<YYYY-MM-DD>/NN-<YYYY-MM-DD>_<slug>-manual-tests.md

Header: **Verified against:** <HEAD sha>[ (dirty)], **Covers:** <paths>,
**Branch under test:** <branch> (the 058 lesson: a checkout that does not carry
the code cannot verify it). Prerequisites: venv activation (Git Bash +
PowerShell on Windows; venv/bin on macOS/Linux), the `!`-prefix note, branch
check, git pull. Body: one template
step (command / Pass / Fail / where the value comes from), known limits, dev
command appendix. The author replaces the template; the scaffold guarantees
the shape.

Routing: the active project's testing tree (projects.yaml `testing_dir`), or
the brain's own `testing/` on master/develop. The ticket must be user-facing
(pass --mark-user-facing to set the flag in the same call).

Usage:
    checklist_new.py --feature <slug> --ticket <ID> [--covers p ...] [--title "..."]
                     [--mark-user-facing] [--target <project>]
    simplex checklist new [...]
"""

import argparse
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    from . import project_resolver
    from .tickets import ticket_db
except ImportError:
    import project_resolver
    sys.path.insert(0, str(Path(__file__).resolve().parent / "tickets"))
    import ticket_db

DEFAULT_TESTING_DIR = 'testing'
SLUG_RE = re.compile(r'^[a-z0-9]+(?:-[a-z0-9]+)*$')
SEQ_RE = re.compile(r'^(\d{2})-')

TEMPLATE = '''# {title}

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `{reviewed_name}`. Ticket {ticket} closes only on your marks.

**Verified against:** {sha}
**Covers:** {covers}
**Branch under test:** {branch} — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

## Prerequisites

{prereq_venv}
- [ ] `git branch --show-current` prints `{branch}`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `{sha_short}` or later.

---

## A. <section name>

- [ ] **A1. <what this step proves>.**
      ```
      cd {step_repo} && {activate} && D=.work/{ticket}/check
      <exact command>
      ```
      Pass: `<expected output, quoted from code — cite <!-- src: file symbol -->>`.
      Fail: `<what failure looks like>`. Paste the line under this box.
      Where the value comes from: <e.g. "the id is the first token of the DISTILLED line in A1">

<!-- Every fenced command must run as pasted: NO <placeholders> inside a command — bash reads
     <N> as a redirect (SIMP-D2-096). Every step runs alone in a fresh terminal (rule 14): its
     block's first line goes to the repo, activates the venv and sets every variable it uses;
     never set a variable once above the steps. Write rm -rf "${{D:?}}", never a bare $D. Save a
     minted value to a file in $D in the step that mints it, e.g.  N=$(simplex memory write … | sed -n 's/^OK Memory entry created with ID \\([A-Z0-9-]*\\).*/\\1/p'); echo "$N" > "$D/N"; echo "N=$N"
     and read it back in a later step's own first line: N=$(cat "$D/N"). The "write it here: ____"
     blank is the reviewer's record. -->

<!-- A Pass line must be FALSE before the action and TRUE only after it — trace both states
     (SIMP-D2-105). Never add -q to pytest: pyproject addopts already has it and a double -q
     hides the "N passed in" summary the Pass line quotes. -->

<!-- expected-but-looks-like-a-bug callouts go next to the step they affect -->

---

## Known limits

{known_limits}- <what this checklist does not cover, so it is not mistaken for covered>

## Dev command appendix

| Command | What it does |
|---|---|
| `{activate}` | Puts `simplex` on PATH for this terminal window |
| `<command used above>` | <one line; call out any spend> |

Nothing here writes anything unless a step says so.
'''


# Venv activation differs by OS (SIMP-L3-004): Windows venvs keep executables in
# venv/Scripts, macOS/Linux in venv/bin. The checklist is run on the machine that
# scaffolds it, so the scaffolding platform picks the block.
PREREQ_WINDOWS = """- [ ] Git Bash in `{repo_posix}` with the venv active (prompt starts with `(venv)`):
      ```
      cd {repo_bash}
      source venv/Scripts/activate
      ```
      PowerShell: `venv\\Scripts\\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`."""
PREREQ_POSIX = """- [ ] A terminal in `{repo_posix}` with the venv active (prompt starts with `(venv)`):
      ```
      cd {repo_posix}
      source venv/bin/activate
      ```
      Inside a Claude session the venv is not active: use `! venv/bin/simplex ...` instead
      of `! simplex ...`, and `venv/bin/python` instead of `python`."""


def _git(repo: Path, *args) -> str:
    try:
        res = subprocess.run(['git', '-C', str(repo), *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15)
        return res.stdout.strip() if res.returncode == 0 else ''
    except Exception:
        return ''


def resolve_project(target: str = None) -> dict:
    """Explicit target, else the active project, else the brain itself."""
    if target:
        proj = project_resolver.get_project(target)
        if not proj:
            raise ValueError(f"Unknown project target '{target}'")
        return proj
    return project_resolver.get_active_project() or project_resolver.get_project('simplex_mind')


def next_sequence(day_dir: Path) -> str:
    """Next free NN in the day folder — completed/ counts too, so a round that
    already moved out never gets its number reused the same day."""
    used = set()
    for folder in (day_dir, day_dir / 'completed'):
        if folder.is_dir():
            for p in folder.iterdir():
                m = SEQ_RE.match(p.name)
                if m:
                    used.add(int(m.group(1)))
    n = 1
    while n in used:
        n += 1
    return f"{n:02d}"


def accepted_limits(ticket: dict) -> list:
    """The ticket's findings accepted as known limits (SIMP-D2-155) — things
    the user is told about, so they open the scaffold's Known limits section."""
    lines = []
    for f in ticket.get('findings') or []:
        if f.get('state') != 'accepted_limit':
            continue
        text = ' '.join((f.get('text') or '').split())
        note = ' '.join((f.get('resolution_note') or '').split())
        lines.append(f"- Accepted limit ({ticket.get('id')} F{f.get('seq')}): {text}"
                     + (f" — {note}" if note else ""))
    return lines


def build(project: dict, feature: str, ticket_id: str, covers: list, title: str = None,
          today: date = None, platform: str = None, limits: list = None) -> tuple:
    """(absolute path, relative path posix, content). Does not write."""
    if not SLUG_RE.match(feature):
        raise ValueError("--feature must be a lowercase slug like 'digest-count' (a-z, 0-9, dashes)")
    today = today or date.today()
    day = today.isoformat()
    root = Path(project['path'])
    testing_dir = root / (project.get('testing_dir') or DEFAULT_TESTING_DIR)
    day_dir = testing_dir / day
    name = f"{next_sequence(day_dir)}-{day}_{feature}-manual-tests.md"
    path = day_dir / name
    sha = _git(root, 'rev-parse', 'HEAD') or 'no-git'
    dirty = bool(_git(root, 'status', '--porcelain'))
    branch = _git(root, 'branch', '--show-current') or '?'
    windows = (platform or sys.platform).startswith('win')
    repo_posix = root.as_posix()
    repo_bash = re.sub(r'^([A-Za-z]):', lambda m: '/' + m.group(1).lower(), repo_posix)
    activate = 'source venv/Scripts/activate' if windows else 'source venv/bin/activate'
    content = TEMPLATE.format(
        title=title or f"{feature.replace('-', ' ').capitalize()} — manual tests ({ticket_id})",
        reviewed_name=name.replace('.md', '_reviewed.md'),
        ticket=ticket_id,
        sha=f"{sha}{' (dirty)' if dirty else ''}",
        sha_short=sha[:7],
        covers=', '.join(covers) if covers else '<code paths this checklist depends on>',
        branch=branch,
        prereq_venv=(PREREQ_WINDOWS if windows else PREREQ_POSIX).format(
            repo_posix=repo_posix, repo_bash=repo_bash),
        # rule 14: each step's first line goes to the repo the prerequisites cd into
        step_repo=repo_bash if windows else repo_posix,
        activate=activate,
        known_limits=''.join(f"{line}\n" for line in (limits or [])),
    )
    rel = path.relative_to(root).as_posix()
    return path, rel, content


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Scaffold a manual-test checklist for a user-facing change")
    ap.add_argument('--feature', required=True, help="Lowercase slug, e.g. digest-count")
    ap.add_argument('--ticket', required=True, help="Ticket ID the checklist verifies")
    ap.add_argument('--covers', nargs='*', default=[], help="Code paths the claims depend on")
    ap.add_argument('--title', help="Checklist title (default derived from the slug)")
    ap.add_argument('--mark-user-facing', action='store_true', dest='mark_user_facing',
                    help="Set the ticket's user_facing flag in the same call")
    ap.add_argument('--target', help="Project (default: active project, else the brain)")
    args = ap.parse_args(argv)

    ticket_id = args.ticket.upper()
    if not project_resolver.checklists_enabled_for_ticket(ticket_id):
        proj = project_resolver.infer_project_from_prefix(ticket_id)
        print(f"ERROR checklists are off for project '{proj}' (checklists: false in projects.yaml, "
              f"SIMP-L3-025): its work closes on the user's word in chat, not on a checklist. "
              f"Nothing written.")
        return 1
    got = ticket_db.get_ticket(ticket_id)
    if not got.get('success'):
        print(f"ERROR {got.get('error')}")
        return 1
    ticket = got['ticket']
    if not ticket.get('user_facing'):
        if not args.mark_user_facing:
            print(f"ERROR {ticket_id} is not marked user-facing. Rerun with --mark-user-facing "
                  f"(or ticket_update --id {ticket_id} --user-facing) — the checklist rule only "
                  f"binds to user-facing tickets (SIMP-D2-080).")
            return 1
        res = ticket_db.update_ticket(ticket_id, user_facing=True)
        if not res.get('success'):
            print(f"ERROR {res.get('error')}")
            return 1

    try:
        project = resolve_project(args.target)
        path, rel, content = build(project, args.feature, ticket_id, args.covers, args.title,
                                   limits=accepted_limits(ticket))
    except ValueError as e:
        print(f"ERROR {e}")
        return 1
    if path.exists():
        print(f"ERROR already exists: {path}")
        return 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding='utf-8')
    res = ticket_db.update_ticket(ticket_id, checklist=rel)
    if not res.get('success'):
        print(f"ERROR checklist written to {rel} but not recorded on {ticket_id}: {res.get('error')}")
        return 1
    print(f"OK {rel} created and recorded on {ticket_id}")
    print("First the authoring rules: load the checklist-authoring skill "
          "(.claude/skills/checklist-authoring/SKILL.md in simplex_mind; with no Skill tool, Read it).")
    print("Next: replace the template step(s) from the repo's current state, then park the ticket:")
    print(f"  ticket_update.py --id {ticket_id} --status pending_user_verification")
    print("Then the agent pass: load the checklist-pass skill; results go to the runner with "
          "simplex checklist marks <results.json>, never into the file.")
    return 0


if __name__ == '__main__':
    sys.exit(main())
