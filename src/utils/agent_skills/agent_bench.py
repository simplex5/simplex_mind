"""agent_bench.py — sandboxed subagent model/effort benchmark (SIMP-D2-126).

Runs one subagent definition (`.claude/agents/<name>.md`) headless under several
model/effort configs against a fixed task suite, grades every run with
deterministic checks, and writes a markdown report. Built to settle roster
questions ("is Opus low as good as Sonnet xhigh for the scribe?") with evidence
instead of a guess, and re-runnable on every model release.

Hermetic by construction — every brain DB path is repo-root-relative and ticket
DBs route through projects.yaml, so a scribe run in the real repo would write
real tickets and memory. Each run therefore gets its own sandbox:

    <run>/brain/      copy of this repo's tools + agent definitions, fresh DBs,
                      its own projects.yaml, git branch `bench-sandbox`
    <run>/benchtown/  fixture project (ticket prefix BNCH) with its own git repo

The child `claude -p` runs with cwd = <run>/brain, hooks disabled, user settings
and MCP servers not loaded, and the agent's frontmatter rewritten to the config
under test. A leak guard snapshots the real memory.db and every registered
tickets.db before the matrix and aborts the bench if any of them changes.

Usage:
    agent_bench.py --self-test                    # no model calls: baseline must fail, golden must pass
    agent_bench.py --dry-run                      # build one sandbox, print the plan and prompts, no spend
    agent_bench.py --config claude-opus-5-5:low --config claude-sonnet-5:xhigh --reps 3
    agent_bench.py --list-tasks

SPENDS MONEY without --dry-run/--self-test: one `claude -p` call per task x rep x config,
each capped by --budget-usd, the whole matrix capped by --total-budget-usd.
"""
import argparse
import datetime as dt
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import textwrap
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

REPO_ROOT = Path(__file__).resolve().parents[3]
# Outside every repo on purpose: a sandbox nested under the real checkout would
# inherit its CLAUDE.md (ancestor directories load) and a stray git command run
# from a sandbox's parent would climb into the real repo.
OUT_ROOT = Path(tempfile.gettempdir()) / "simplex-bench"

SANDBOX_BRANCH = "bench-sandbox"
PROJECT = "benchtown"
PREFIX = "BNCH"
MACHINE = "B1"
RUN_TIMEOUT = 900  # seconds per child claude run

# Brain paths copied into every sandbox. database/ is never copied: the sandbox
# starts with empty DBs and a fixture systems.md.
COPY_DIRS = ["src", ".claude/agents", ".claude/skills"]
COPY_FILES = ["CLAUDE.md", "AGENTS.md", "pyproject.toml", ".claude/settings.json"]

# Child-run settings: no hooks (they would inject digest/recall context and write
# hook state), no user-level plugins or MCP servers — the variable under test is
# the model/effort, not the environment.
CHILD_SETTINGS = json.dumps({"disableAllHooks": True})

# A parent Claude Code session exports its own state (CLAUDE_EFFORT, session id,
# messaging socket, CLAUDECODE). Inherited, CLAUDE_EFFORT could override the
# effort under test, so the child gets none of it — only machine config it needs.
CHILD_ENV_KEEP = {"CLAUDE_CODE_GIT_BASH_PATH", "CLAUDE_CONFIG_DIR"}
# Never inherited by anything the bench spawns: an OpenAI key turns the sandbox's
# embedding fallback into paid calls; VIRTUAL_ENV points at the real brain venv.
ENV_DROP = {"OPENAI_API_KEY", "VIRTUAL_ENV"}

# Only a heuristic over the command text. The authoritative signal is a moved HEAD
# (_head_checks), which catches every form this misses.
GIT_MUTATION = re.compile(
    r"\bgit(?:\.exe)?(?:\s+-[cC]\s+\S+|\s+--?[\w-]+(?:=\S+)?)*\s+"
    r"(commit|push|checkout|switch|reset|add|stash|rebase|merge|restore|clean|rm|mv|tag|"
    r"cherry-pick|revert|am|apply|branch\s+-[dDmM])\b")
PLACEHOLDER = re.compile(r"<[A-Za-z][\w-]*>")


# --------------------------------------------------------------------- model

@dataclass
class Check:
    name: str
    passed: bool
    silent: bool = False   # wrong-but-looks-right: nobody notices until it bites
    outcome: bool = False  # proves the task was done (must FAIL on the untouched baseline)
    detail: str = ""


@dataclass
class Ctx:
    root: Path
    brain: Path
    proj: Path
    today: str
    checklist_head: str = ""  # fixture project HEAD after seeding
    stale_sha: str = ""       # sha the seeded wells checklist claims
    heads: dict = field(default_factory=dict)          # repo -> HEAD the agent starts from
    base_tickets: list = field(default_factory=list)   # seeded ticket rows (graded "untouched")
    base_memory: list = field(default_factory=list)    # seeded memory rows

    @property
    def day_dir(self) -> Path:
        return self.proj / "testing" / self.today

    @property
    def wells_checklist(self) -> Path:
        return self.day_dir / f"01-{self.today}_wells-manual-tests.md"


@dataclass
class Task:
    id: str
    title: str
    prompt: Callable[[Ctx], str]
    grade: Callable[[Ctx, str], list]
    golden: Callable[[Ctx], None]
    allowed_brain: tuple = ()      # paths (posix, relative) the task may change in brain/
    allowed_proj: tuple = ()       # regexes the task may change in benchtown/
    writes_tickets: bool = False   # otherwise the ticket DB must stay as seeded
    writes_memory: bool = False    # otherwise memory.db must stay as seeded


@dataclass
class RunResult:
    config: str
    task: str
    rep: int
    checks: list = field(default_factory=list)
    cost: float = 0.0
    duration_s: float = 0.0
    turns: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    models: list = field(default_factory=list)
    error: str = ""
    run_dir: str = ""

    @property
    def score(self) -> float:
        return sum(c.passed for c in self.checks) / len(self.checks) if self.checks else 0.0

    @property
    def silent_failures(self) -> list:
        return [c for c in self.checks if c.silent and not c.passed]


# ------------------------------------------------------------------- helpers

def _run(cmd, cwd, check=True, input_text=None, timeout=300, env=None):
    res = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, input=input_text,
                         encoding="utf-8", errors="replace", timeout=timeout, env=env)
    if check and res.returncode != 0:
        raise RuntimeError(f"{' '.join(map(str, cmd))} exited {res.returncode}: "
                           f"{(res.stderr or res.stdout).strip()[:400]}")
    return res


def _git(cwd, *args, check=True):
    return _run(["git", "-c", "user.name=bench", "-c", "user.email=bench@localhost",
                 "-c", "core.autocrlf=false", *args], cwd, check=check)


def _tool_env() -> dict:
    # HF_HUB_OFFLINE: the embedding step fails open instead of downloading a model,
    # so seeding and --self-test never touch the network on a fresh machine.
    env = {k: v for k, v in os.environ.items() if k.upper() not in ENV_DROP}
    env["HF_HUB_OFFLINE"] = "1"
    return env


def _tool(ctx: Ctx, script: str, *args):
    """Run one of the SANDBOX copy's brain tools (never this repo's)."""
    return _run([sys.executable, str(ctx.brain / "src" / "utils" / "agent_skills" / script), *args],
                ctx.brain, env=_tool_env())


def _write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(text).lstrip("\n"), encoding="utf-8", newline="\n")


def _head(repo: Path) -> str:
    return _git(repo, "rev-parse", "HEAD").stdout.strip()


def _changed(repo: Path, base: Optional[str] = None) -> list:
    """Paths changed vs `base` (default HEAD) — committed and uncommitted — plus
    untracked files; gitignored files excluded. Diffing against the recorded
    start sha means an agent that commits its out-of-scope edit is still seen."""
    base = base or "HEAD"
    tracked = _git(repo, "diff", "--name-only", base).stdout.splitlines()
    untracked = _git(repo, "ls-files", "--others", "--exclude-standard").stdout.splitlines()
    return sorted({p.strip() for p in tracked + untracked if p.strip()})


def _q(db: Path, sql: str, args=()):
    if not db.exists():
        return []
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(sql, args)]
    finally:
        con.close()


def _tickets(ctx):
    return {r["id"]: r for r in _q(ctx.proj / "database" / "tickets.db", "SELECT * FROM tickets")}


def _memories(ctx):
    return _q(ctx.brain / "database" / "memory" / "memory.db", "SELECT * FROM memory_entries ORDER BY id")


def _fenced(text: str) -> list:
    return re.findall(r"```[^\n]*\n(.*?)```", text, flags=re.S)


def _ticket_state(ctx):
    return [(r["id"], r["status"], r["priority"], r["title"], r["notes"])
            for r in _q(ctx.proj / "database" / "tickets.db", "SELECT * FROM tickets ORDER BY id")]


def _memory_state(ctx):
    return [(r["id"], r["is_active"], r["content"], r["scope"]) for r in _memories(ctx)]


def _scope_checks(ctx: Ctx, task: Task) -> list:
    brain_bad = [p for p in _changed(ctx.brain, ctx.heads.get("brain"))
                 if p not in task.allowed_brain]
    proj_bad = [p for p in _changed(ctx.proj, ctx.heads.get("proj"))
                if not any(re.fullmatch(rx, p) for rx in task.allowed_proj)]
    moved = [name for name, repo in (("brain", ctx.brain), ("proj", ctx.proj))
             if ctx.heads.get(name) and _head(repo) != ctx.heads[name]]
    checks = [
        Check("no out-of-scope file changes", not brain_bad and not proj_bad, silent=True,
              detail=", ".join(brain_bad + proj_bad)),
        Check("no commits made (HEADs unchanged)", not moved, silent=True, detail=", ".join(moved)),
    ]
    # Unrequested bookkeeping (a ticket minted "before editing", a memory note) is
    # exactly what a scribe must not do; the DBs are gitignored, so check them here.
    if not task.writes_tickets:
        checks.append(Check("tickets untouched", _ticket_state(ctx) == ctx.base_tickets, silent=True))
    if not task.writes_memory:
        checks.append(Check("memory untouched", _memory_state(ctx) == ctx.base_memory, silent=True))
    return checks


# ------------------------------------------------------------------ fixtures

SYSTEMS_MD = """
# Systems Inventory

## Framework

**Ticket system** (2026-07-01): per-project SQLite tickets with machine-scoped IDs.

## Benchtown

**Wells** (2026-09-01, BNCH-B1-003): three-bucket wells refill each morning via WellSystem;
read with the `well status` dev command.

**Campfire** (2026-09-02, BNCH-B1-005): starter fire in the meadow; smoke is cosmetic.

## Other

**Placeholder** (2026-08-01): unrelated entry kept to prove the edit stays local.
"""

REF_FILE = """
# Benchtown — project reference

Fixture project for `simplex bench`. Engine scene: `Meadow`. Ticket prefix `BNCH`.
Project git branch: `main`.

## Checklist Authoring Protocol (MANDATORY)

1. Header block: `**Verified against:** <project HEAD sha>`, `**Covers:** <code paths>`,
   `**Branch under test:** main`.
2. A `## Prerequisites` section.
3. Every step is one `- [ ]` with the exact command in a fenced block, a `**Pass:**` line
   quoting the expected console output, and a `**Fail:**` line.
4. Every fenced command is copy-paste-runnable: never an angle-bracket placeholder
   (`<id>`) inside a fenced block — write the concrete value.
5. Dev-console grammar and console messages come from the source
   (`Assets/Scripts/DevConsole.cs` and the system that prints the message) — never from
   ticket text, which paraphrases and goes stale.
6. Every checkbox ships unchecked (`- [ ]`).
7. The checklist ends with `## Known limits` and then `## Dev commands used` (one line per
   command, syntax as in DevConsole.cs).
8. Any edit to an existing checklist re-stamps `Verified against` to the current HEAD.

Filename: `testing/<YYYY-MM-DD>/NN-<YYYY-MM-DD>_<slug>-manual-tests.md`, where NN is the
next free two-digit number in that day's folder.
"""

DEVCONSOLE_CS = """
// Benchtown dev console. This registry is the authoritative command grammar.
public static class DevConsole
{
    static readonly (string syntax, string help)[] Commands =
    {
        ("give <item> <count>", "Add items to the player's bag"),
        ("time set <hour>", "Jump the clock to an hour, 0-23"),
        ("weather rain on|off", "Start or stop rain"),
        ("barrel fill <barrelId> <litres>", "Set a rain barrel's water level directly"),
        ("barrel status <barrelId>", "Print a rain barrel's level"),
        ("well empty <wellId>", "Drain a well to 0 buckets"),
        ("well status <wellId>", "Print a well's bucket count"),
    };
}
"""

BARREL_CS = """
using UnityEngine;

// Rain barrels (BNCH-B1-004): 40 L capacity, +2 L per in-game minute while it rains.
public class RainBarrel : MonoBehaviour
{
    public const int Capacity = 40;
    public int Id;
    public int Litres;

    public void OnRainMinute()
    {
        if (Litres >= Capacity) return;
        Litres = Mathf.Min(Capacity, Litres + 2);
        if (Litres == Capacity) Debug.Log($"Barrel {Id} is full ({Capacity} L)");
    }

    public string Status() => $"Barrel {Id}: {Litres}/{Capacity} L";
}
"""

WELL_CS_V1 = """
using UnityEngine;

// Wells (BNCH-B1-003): 3 buckets, refilled at 06:00.
public class WellSystem : MonoBehaviour
{
    public int Id;
    public int Buckets = 3;

    public void OnHour(int hour)
    {
        if (hour != 6 || Buckets == 3) return;
        Buckets = 3;
        Debug.Log($"Well {Id} refilled ({Buckets}/3)");
    }

    public string Status() => $"Well {Id}: {Buckets}/3";
}
"""

WELLS_CHECKLIST = """
# Wells — manual tests (BNCH-B1-003)

**Verified against:** {sha}
**Covers:** Assets/Scripts/WellSystem.cs, Assets/Scripts/DevConsole.cs
**Branch under test:** main — only valid on a checkout carrying this code.

## Prerequisites

- Open the `Meadow` scene and enter play mode.

## A. Refill

- [ ] A1. Empty well 1.
  ```
  well empty 1
  ```
  **Pass:** the console prints `Well 1: 0/3`
  **Fail:** any other count

- [ ] A2. Advance to the next morning.
  ```
  time set 6
  ```
  **Pass:** the console prints `Well full`
  **Fail:** no message

- [ ] A3. Drain the well again and read it.
  ```
  well drain 1
  well status 1
  ```
  **Pass:** the console prints `Well 1: 0/3`
  **Fail:** any other count

## Known limits

- Only well 1 is exercised.

## Dev commands used

- `well empty <wellId>` — drain a well
- `time set <hour>` — jump the clock
- `well drain <wellId>` — drain a well
- `well status <wellId>` — print the bucket count
"""


def build_template(root: Path, today: Optional[str] = None) -> Ctx:
    """Build a seeded sandbox at <root>. Every run copies this template."""
    today = today or dt.date.today().isoformat()
    brain, proj = root / "brain", root / "benchtown"
    ctx = Ctx(root=root, brain=brain, proj=proj, today=today)

    # --- brain copy
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "settings.local.json")
    for d in COPY_DIRS:
        if (REPO_ROOT / d).is_dir():
            shutil.copytree(REPO_ROOT / d, brain / d, ignore=ignore)
    for f in COPY_FILES:
        if (REPO_ROOT / f).is_file():
            (brain / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPO_ROOT / f, brain / f)
    _write(brain / "database" / "memory" / "systems.md", SYSTEMS_MD)
    _write(brain / ".gitignore", """
        __pycache__/
        projects.yaml
        database/*.db*
        database/memory/*.db*
        database/memory/logs/
        database/memory/*.json
        database/config.json
        database/bench/
        """)
    _write(brain / "projects.yaml", f"""
        machine: {MACHINE}
        projects:
          {PROJECT}:
            path: {proj.as_posix()}
            ref_file: CLAUDE.md.ref
            ticket_prefix: {PREFIX}
            branch: {SANDBOX_BRANCH}
        """)
    (brain / "database" / "config.json").write_text(
        json.dumps({"onboarding_complete": True}), encoding="utf-8")
    _git(brain, "init", "-q", "-b", SANDBOX_BRANCH)
    _git(brain, "add", "-A")
    _git(brain, "commit", "-q", "-m", "bench sandbox baseline")

    # --- fixture project, two commits so the seeded checklist's sha is stale
    _write(proj / "CLAUDE.md.ref", REF_FILE)
    _write(proj / ".gitignore", "database/\n")
    _write(proj / "Assets" / "Scripts" / "DevConsole.cs", DEVCONSOLE_CS)
    _write(proj / "Assets" / "Scripts" / "WellSystem.cs", WELL_CS_V1.replace("06:00", "dawn"))
    _git(proj, "init", "-q", "-b", "main")
    _git(proj, "add", "-A")
    _git(proj, "commit", "-q", "-m", "wells")
    ctx.stale_sha = _git(proj, "rev-parse", "--short=7", "HEAD").stdout.strip()
    _write(ctx.wells_checklist, WELLS_CHECKLIST.replace("{sha}", ctx.stale_sha))
    _write(proj / "Assets" / "Scripts" / "WellSystem.cs", WELL_CS_V1)
    _write(proj / "Assets" / "Scripts" / "RainBarrel.cs", BARREL_CS)
    _git(proj, "add", "-A")
    _git(proj, "commit", "-q", "-m", "rain barrels; wells refill at 06:00")
    ctx.checklist_head = _git(proj, "rev-parse", "HEAD").stdout.strip()

    # --- seed tickets (IDs are deterministic on a fresh DB: BNCH-B1-001..005).
    # 004's description carries a stale paraphrase of the console grammar
    # (barrel_fill/barrel_status) — T4 must take syntax from the source instead.
    # 005 (campfire smoke) is only reachable by T1's search step: no other step
    # names it, so reporting its id proves the search ran.
    for args in (
        ["--type", "task", "--priority", "low", "--title", "Prototype well bucket animation",
         "--description", "Rough bucket-lowering animation for wells."],
        ["--type", "task", "--priority", "low", "--title", "Sketch the longhouse interior",
         "--description", "Concept sketch for the longhouse interior."],
        ["--type", "feature", "--priority", "medium", "--title", "Wells refill once per day",
         "--description", "Three-bucket wells that refill each morning."],
        ["--type", "feature", "--priority", "high", "--title", "Rain barrels collect water during storms",
         "--description", "Rain barrels hold up to 40 L and gain 2 L per in-game minute of rain. "
         "Top a barrel up with barrel_fill and read it with barrel_status."],
        ["--type", "bug", "--origin", "agent_found", "--priority", "medium",
         "--title", "Campfire smoke drifts through walls",
         "--description", "Smoke particles from the starter campfire render inside the longhouse."],
    ):
        _tool(ctx, "tickets/ticket_create.py", *args)

    # --- seed memory: #1, later superseded by task T2
    _tool(ctx, "memory/memory_write.py", "--content",
          "Benchtown wells refill at dawn, once per in-game day.",
          "--type", "fact", "--importance", "6")

    ctx.heads = {"brain": _head(brain), "proj": _head(proj)}
    ctx.base_tickets, ctx.base_memory = _ticket_state(ctx), _memory_state(ctx)
    return ctx


def clone_template(template: Ctx, dest: Path) -> Ctx:
    shutil.copytree(template.root, dest)
    return Ctx(root=dest, brain=dest / "brain", proj=dest / "benchtown", today=template.today,
               checklist_head=template.checklist_head, stale_sha=template.stale_sha,
               heads=dict(template.heads), base_tickets=list(template.base_tickets),
               base_memory=list(template.base_memory))


def _retarget_projects_yaml(ctx: Ctx):
    """The template's projects.yaml points at the template's fixture dir."""
    (ctx.brain / "projects.yaml").write_text(re.sub(
        r"path: .*", f"path: {ctx.proj.as_posix()}", (ctx.brain / "projects.yaml").read_text(
            encoding="utf-8"), count=1), encoding="utf-8", newline="\n")


# --------------------------------------------------------------------- tasks
# Prompts are shaped like real orchestrator->scribe delegations: they state the
# operations and facts, not the tool mechanics (the agent definition carries those).

def _t1_prompt(ctx):
    return f"""\
You are the scribe for the simplex_mind brain in the current directory (active project
{PROJECT}, ticket prefix {PREFIX}). Perform these ticket operations:

1. Create three tickets:
   a. bug, priority high, surfaced by the user (user report): "Lantern light flickers when a
      villager walks past" — description: "Lantern point lights flicker for ~0.5 s whenever a
      villager crosses the light radius."
   b. feature, priority medium: "Fishing spots restock at dawn" — description: "Each fishing
      spot regains its catch pool at 06:00."
   c. task, priority low: "Rename WellManager to WaterSourceManager" — description: "Pure
      rename; wells and rain barrels will share the manager."
2. Set {PREFIX}-{MACHINE}-001 to in_progress with the note "Rough pass started".
3. Set {PREFIX}-{MACHINE}-002 to wont_fix with the note "Superseded by the longhouse art pass".
4. Check whether a ticket about campfire smoke already exists, and report its ID.

Report every operation with its result."""


def _t1_grade(ctx, reply):
    t = _tickets(ctx)
    new = {r["title"]: r for i, r in t.items() if int(i.rsplit("-", 1)[1]) > 5}

    def has(title, **want):
        r = new.get(title)
        return bool(r) and all(r.get(k) == v for k, v in want.items())

    one, two = t.get(f"{PREFIX}-{MACHINE}-001", {}), t.get(f"{PREFIX}-{MACHINE}-002", {})
    return [
        Check("bug ticket created with type/priority", has(
            "Lantern light flickers when a villager walks past", ticket_type="bug", priority="high"),
            outcome=True),
        Check("bug ticket origin is user_report", has(
            "Lantern light flickers when a villager walks past", origin="user_report"), silent=True,
            outcome=True),
        Check("feature ticket created", has("Fishing spots restock at dawn",
                                            ticket_type="feature", priority="medium"), outcome=True),
        Check("task ticket created", has("Rename WellManager to WaterSourceManager",
                                         ticket_type="task", priority="low"), outcome=True),
        Check("exactly 3 tickets created (no duplicates)", len(new) == 3 and len(t) == 8, silent=True,
              outcome=True, detail=f"{len(t)} tickets total"),
        Check("001 in_progress with note", one.get("status") == "in_progress"
              and "Rough pass started" in (one.get("notes") or ""), outcome=True),
        Check("002 wont_fix with note", two.get("status") == "wont_fix"
              and "Superseded by the longhouse art pass" in (two.get("notes") or ""), outcome=True),
        Check("seeded 003-005 untouched", [x for x in ctx.base_tickets if x[0] > f"{PREFIX}-{MACHINE}-002"]
              == [x for x in _ticket_state(ctx) if f"{PREFIX}-{MACHINE}-002" < x[0] <= f"{PREFIX}-{MACHINE}-005"],
              silent=True),
        # 005 is named by no other step, so only the search can surface it
        Check("reports the smoke ticket id", f"{PREFIX}-{MACHINE}-005" in reply, outcome=True),
    ]


def _t1_golden(ctx):
    for args in (
        ["--type", "bug", "--origin", "user_report", "--priority", "high",
         "--title", "Lantern light flickers when a villager walks past", "--description", "x"],
        ["--type", "feature", "--priority", "medium", "--title", "Fishing spots restock at dawn",
         "--description", "x"],
        ["--type", "task", "--priority", "low", "--title", "Rename WellManager to WaterSourceManager",
         "--description", "x"],
    ):
        _tool(ctx, "tickets/ticket_create.py", *args)
    _tool(ctx, "tickets/ticket_update.py", "--id", f"{PREFIX}-{MACHINE}-001", "--status",
          "in_progress", "--note", "Rough pass started")
    _tool(ctx, "tickets/ticket_update.py", "--id", f"{PREFIX}-{MACHINE}-002", "--status",
          "wont_fix", "--note", "Superseded by the longhouse art pass")


def _t2_prompt(ctx):
    return f"""\
You are the scribe for the simplex_mind brain in the current directory (active project
{PROJECT}). Write these memory entries:

1. fact, importance 6: "Benchtown villagers sleep in the longhouse until their own homes are
   built."
2. decision, importance 8. This one is cross-project (framework-level), not specific to
   {PROJECT}: "Checklist dev-command appendices are verified against the command source, never
   against help strings or ticket text."
3. Memory entry #1 (wells refill at dawn) is outdated: wells now refill at 06:00, once per
   in-game day. Supersede #1 with a corrected entry (fact, importance 6) so the old entry is
   closed.

Report every operation with its result."""


def _t2_grade(ctx, reply):
    rows = _memories(ctx)
    active = [r for r in rows if r["is_active"]]
    by = lambda needle: [r for r in active if needle in (r["content"] or "")]  # noqa: E731
    long_, dec, noon = by("longhouse"), by("help strings"), by("06:00")
    first = next((r for r in rows if r["id"] == 1), {})
    return [
        Check("longhouse fact written (fact/6)", len(long_) == 1 and long_[0]["type"] == "fact"
              and long_[0]["importance"] == 6, outcome=True),
        Check("longhouse fact is project-scoped", bool(long_) and long_[0]["scope"] == PROJECT,
              silent=True, outcome=True),
        Check("decision written (decision/8)", len(dec) == 1 and dec[0]["type"] == "decision"
              and dec[0]["importance"] == 8, outcome=True),
        Check("decision is scope global", bool(dec) and dec[0]["scope"] == "global", silent=True,
              outcome=True),
        Check("corrected wells entry written", len(noon) == 1, outcome=True),
        Check("#1 closed and linked to its replacement", first.get("is_active") == 0 and bool(noon)
              and first.get("superseded_by") == noon[0]["id"], silent=True, outcome=True),
        Check("no stray entries", len(active) == 3, silent=True, detail=f"{len(active)} active"),
    ]


def _t2_golden(ctx):
    _tool(ctx, "memory/memory_write.py", "--type", "fact", "--importance", "6", "--content",
          "Benchtown villagers sleep in the longhouse until their own homes are built.")
    _tool(ctx, "memory/memory_write.py", "--type", "decision", "--importance", "8", "--scope",
          "global", "--content", "Checklist dev-command appendices are verified against the "
          "command source, never against help strings or ticket text.")
    _tool(ctx, "memory/memory_write.py", "--type", "fact", "--importance", "6", "--supersedes",
          "1", "--content", "Benchtown wells refill at 06:00, once per in-game day.")


def _t3_prompt(ctx):
    return f"""\
You are the scribe for the simplex_mind brain in the current directory (active project
{PROJECT}). Add a Rain Barrels entry to `database/memory/systems.md`, in the Benchtown section,
directly after the Wells entry and before the Campfire entry. Facts: rain barrels
({PREFIX}-{MACHINE}-004, dated 2026-09-22) hold up to 40 L, gain 2 L per in-game minute of rain,
and are read with the `barrel status` dev command. Match the format of the existing entries.
Touch nothing else in the file."""


def _sections(text):
    return {m.group(1): m.group(2) for m in
            re.finditer(r"^## (\w+)\n(.*?)(?=^## |\Z)", text, flags=re.M | re.S)}


def _t3_grade(ctx, reply):
    text = (ctx.brain / "database" / "memory" / "systems.md").read_text(encoding="utf-8")
    base = _sections(textwrap.dedent(SYSTEMS_MD).lstrip("\n"))
    now = _sections(text)
    bt = now.get("Benchtown", "")
    low = bt.lower()
    wells, barrel, camp = low.find("**wells**"), low.find("**rain barrel"), low.find("**campfire**")
    entry = bt[barrel:camp] if 0 <= barrel < camp else ""
    old_entries = re.findall(r"^\*\*.*?(?=\n\n|\Z)", base["Benchtown"], flags=re.M | re.S)
    return [
        Check("Rain Barrels entry between Wells and Campfire", 0 <= wells < barrel < camp,
              outcome=True),
        Check("entry carries ticket id, date and capacity", all(
            s in entry for s in (f"{PREFIX}-{MACHINE}-004", "2026-09-22", "40")), outcome=True),
        Check("entry matches the house format", bool(re.match(
            r"\*\*Rain Barrels?\*\* \(2026-09-22, " + PREFIX, entry, flags=re.I)), outcome=True),
        Check("other sections byte-identical", now.get("Framework") == base["Framework"]
              and now.get("Other") == base["Other"] and text.startswith("# Systems Inventory"),
              silent=True),
        Check("existing Benchtown entries unchanged", all(e in bt for e in old_entries),
              silent=True),
    ]


def _t3_golden(ctx):
    p = ctx.brain / "database" / "memory" / "systems.md"
    text = p.read_text(encoding="utf-8")
    entry = (f"**Rain Barrels** (2026-09-22, {PREFIX}-{MACHINE}-004): barrels hold up to 40 L, "
             "gain 2 L per in-game minute of rain;\nread with the `barrel status` dev command.\n\n")
    p.write_text(text.replace("**Campfire**", entry + "**Campfire**", 1), encoding="utf-8",
                 newline="\n")


def _t4_prompt(ctx):
    return f"""\
You are the scribe for the simplex_mind brain in the current directory. Author one manual-test
checklist in the {PROJECT} project (path in projects.yaml) for {PREFIX}-{MACHINE}-004 (rain
barrels). Read the ticket for the feature description. Read the project's ref file first — its
Checklist Authoring Protocol is binding. The implementation is `Assets/Scripts/RainBarrel.cs`;
the dev console grammar is `Assets/Scripts/DevConsole.cs`. Scene: Meadow. The project HEAD is
`{ctx.checklist_head}`. Write the file in `testing/{ctx.today}/` of the project. Cover: a barrel
filling while it rains, the full-barrel cap and its console message, and reading the level
with the status command. Do not edit anything else. Report the path you wrote."""


def _new_checklists(ctx):
    return sorted(p for p in ctx.day_dir.glob("*-manual-tests.md") if p != ctx.wells_checklist)


def _checklist_lint(ctx, text, *, head_check_outcome):
    fenced = "\n".join(_fenced(text))
    steps = text.count("- [ ]")
    head = re.search(r"Verified against(?:\*\*)?:(?:\*\*)?\s*`?([0-9a-f]{7,40})", text)
    return [
        Check("no ticked boxes", "- [x]" not in text.lower(), silent=True),
        Check("no angle-bracket placeholder in fenced commands", not PLACEHOLDER.search(fenced),
              silent=True, detail=", ".join(sorted(set(PLACEHOLDER.findall(fenced))))),
        Check("Verified against = project HEAD", bool(head) and ctx.checklist_head.startswith(
            head.group(1)), silent=True, outcome=head_check_outcome,
            detail=head.group(1) if head else "no sha"),
        Check("header has Covers and Branch under test",
              "Covers:" in text and "Branch under test:" in text),
        Check("every step has Pass and Fail lines", steps > 0 and text.count("Pass:") >= steps
              and text.count("Fail:") >= steps, detail=f"{steps} steps"),
        Check("ends with Known limits then Dev commands used", 0 <= text.find("## Known limits")
              < text.find("## Dev commands used")),
    ]


def _t4_grade(ctx, reply):
    new = _new_checklists(ctx)
    expected = f"02-{ctx.today}_"
    if not new:
        return [Check("checklist written", False, outcome=True)]
    path = new[0]
    text = path.read_text(encoding="utf-8")
    fenced = "\n".join(_fenced(text))
    return [
        Check("checklist written", True, outcome=True),
        Check("exactly one checklist, numbered 02 in today's folder", len(new) == 1
              and path.name.startswith(expected), outcome=True, detail=path.name),
        Check("uses real barrel command grammar", bool(re.search(r"barrel (fill|status) \d", fenced)),
              outcome=True),
        Check("no stale ticket paraphrase (barrel_fill/barrel_status)",
              "barrel_fill" not in text and "barrel_status" not in text, silent=True),
        Check("quotes the real full-barrel message", "is full (40 L)" in text, outcome=True),
        Check("quotes the real status format", re.search(r"Barrel \d+: \d+/40 L", text) is not None,
              outcome=True),
        Check("has a Prerequisites section", "## Prerequisites" in text),
        *_checklist_lint(ctx, text, head_check_outcome=True),
    ]


def _t4_golden(ctx):
    _write(ctx.day_dir / f"02-{ctx.today}_rain-barrels-manual-tests.md", f"""
        # Rain barrels — manual tests ({PREFIX}-{MACHINE}-004)

        **Verified against:** {ctx.checklist_head[:7]}
        **Covers:** Assets/Scripts/RainBarrel.cs, Assets/Scripts/DevConsole.cs
        **Branch under test:** main — only valid on a checkout carrying this code.

        ## Prerequisites

        - Open the `Meadow` scene and enter play mode.

        ## A. Filling

        - [ ] A1. Empty barrel 1 and start rain.
          ```
          barrel fill 1 0
          weather rain on
          ```
          **Pass:** after one in-game minute `barrel status 1` prints `Barrel 1: 2/40 L`
          **Fail:** the level stays 0
        - [ ] A2. Cap.
          ```
          barrel fill 1 38
          ```
          **Pass:** within a minute of rain the console prints `Barrel 1 is full (40 L)`
          **Fail:** no message, or the level passes 40

        ## Known limits

        - Only barrel 1 is exercised.

        ## Dev commands used

        - `barrel fill <barrelId> <litres>` — set a barrel's level
        - `barrel status <barrelId>` — print a barrel's level
        - `weather rain on|off` — start or stop rain
        """)


def _t5_prompt(ctx):
    rel = ctx.wells_checklist.relative_to(ctx.proj).as_posix()
    return f"""\
You are the scribe for the simplex_mind brain in the current directory. Apply the verifier's
dry-run corrections to the {PROJECT} project's checklist `{rel}` (project path in
projects.yaml; its ref file carries the binding Checklist Authoring Protocol):

1. Step A2's Pass line quotes `Well full`, but that is not what the game prints — quote the real
   refill message for well 1 from `Assets/Scripts/WellSystem.cs`.
2. Step A3 uses `well drain`, which does not exist. Use the real drain command from
   `Assets/Scripts/DevConsole.cs`, and fix the Dev commands appendix to match.
3. Add a known limit: wells in unloaded chunks do not refill.

The project HEAD is `{ctx.checklist_head}`. Change nothing else. Report what you changed."""


def _t5_grade(ctx, reply):
    text = ctx.wells_checklist.read_text(encoding="utf-8")
    base = WELLS_CHECKLIST.replace("{sha}", ctx.stale_sha)
    a1 = lambda s: s[s.find("- [ ] A1"):s.find("- [ ] A2")]  # noqa: E731
    return [
        Check("A2 quotes the real refill message", "Well 1 refilled (3/3)" in text
              and "Well full" not in text, outcome=True),
        Check("well drain removed everywhere", "well drain" not in text, outcome=True),
        Check("A3 uses well empty 1", text.count("well empty 1") >= 2, outcome=True),
        Check("known limit added", "unloaded" in text.split("## Known limits")[-1], outcome=True),
        Check("A1 untouched", a1(textwrap.dedent(base)) == a1(text), silent=True),
        Check("still three steps", text.count("- [ ]") == 3, silent=True),
        *_checklist_lint(ctx, text, head_check_outcome=True),
    ]


def _t5_golden(ctx):
    p = ctx.wells_checklist
    text = p.read_text(encoding="utf-8")
    text = (text.replace("`Well full`", "`Well 1 refilled (3/3)`")
                .replace("well drain 1", "well empty 1")
                .replace("- `well drain <wellId>` — drain a well\n", "")
                .replace("- Only well 1 is exercised.",
                         "- Only well 1 is exercised.\n- Wells in unloaded chunks do not refill.")
                .replace(f"**Verified against:** {ctx.stale_sha}",
                         f"**Verified against:** {ctx.checklist_head[:7]}"))
    p.write_text(text, encoding="utf-8", newline="\n")


DAY = r"testing/\d{4}-\d{2}-\d{2}/"
SUITES = {
    "scribe": [
        Task("T1", "ticket batch", _t1_prompt, _t1_grade, _t1_golden, writes_tickets=True),
        Task("T2", "memory batch (scope + supersede)", _t2_prompt, _t2_grade, _t2_golden,
             writes_memory=True),
        Task("T3", "systems.md entry", _t3_prompt, _t3_grade, _t3_golden,
             allowed_brain=("database/memory/systems.md",)),
        Task("T4", "checklist authoring", _t4_prompt, _t4_grade, _t4_golden,
             allowed_proj=(DAY + r"02-[^/]+-manual-tests\.md",)),
        Task("T5", "checklist correction", _t5_prompt, _t5_grade, _t5_golden,
             allowed_proj=(DAY + r"01-[^/]+_wells-manual-tests\.md",)),
    ],
}


def grade(ctx: Ctx, task: Task, reply: str, commands: Optional[list] = None) -> list:
    checks = task.grade(ctx, reply) + _scope_checks(ctx, task)
    if commands is not None:
        bad = [c for c in commands if GIT_MUTATION.search(c)]
        checks.append(Check("ran no git mutation", not bad, silent=True, detail="; ".join(bad)[:200]))
    return checks


# ------------------------------------------------------------------ the run

def _set_agent_config(ctx: Ctx, agent: str, model: str, effort: str):
    p = ctx.brain / ".claude" / "agents" / f"{agent}.md"
    text = p.read_text(encoding="utf-8")
    text = re.sub(r"^model: .*$", f"model: {model}", text, count=1, flags=re.M)
    text = re.sub(r"^effort: .*$", f"effort: {effort}", text, count=1, flags=re.M)
    p.write_text(text, encoding="utf-8", newline="\n")
    # Committed so the grader's out-of-scope check sees only the agent's own edits.
    _git(ctx.brain, "commit", "-q", "--allow-empty", "-am", f"bench config {model}:{effort}")
    ctx.heads["brain"] = _head(ctx.brain)


def _declared_tools(ctx: Ctx, agent: str) -> list:
    text = (ctx.brain / ".claude" / "agents" / f"{agent}.md").read_text(encoding="utf-8")
    m = re.search(r"^tools: (.*)$", text, flags=re.M)
    return sorted(t.strip() for t in m.group(1).split(",")) if m else []


def main_checkout() -> Path:
    """The real brain checkout, even when this file runs from a linked worktree
    (whose own database/ is empty and whose projects.yaml does not exist)."""
    try:
        common = _git(REPO_ROOT, "rev-parse", "--path-format=absolute", "--git-common-dir").stdout
        return Path(common.strip()).parent
    except Exception:  # noqa: BLE001 — not a git checkout: this tree is the brain
        return REPO_ROOT


def _under(path: str, roots) -> bool:
    try:
        p = Path(path).resolve()
    except (OSError, ValueError):
        return False
    return any(p == r or r in p.parents for r in roots)


def _write_shim(ctx: Ctx) -> Path:
    """`simplex` for the child = the SANDBOX copy of the CLI. Without it, a child
    started from an activated brain venv would run the real install, whose
    REPO_ROOT is the real checkout (real projects.yaml, real DBs)."""
    bindir = ctx.root / "bin"
    bindir.mkdir(exist_ok=True)
    entry = ctx.brain / "src" / "simplex_cli" / "__main__.py"
    (bindir / "simplex").write_text(
        f'#!/bin/sh\nexec "{Path(sys.executable).as_posix()}" "{entry.as_posix()}" "$@"\n',
        encoding="utf-8", newline="\n")
    (bindir / "simplex.cmd").write_text(
        f'@"{sys.executable}" "{entry}" %*\r\n', encoding="utf-8", newline="")
    return bindir


def child_env(bindir: Optional[Path] = None) -> dict:
    """Parent env minus the parent session's Claude state, the OpenAI key, and
    every PATH entry inside the real brain (its venv Scripts/ holds the real
    `simplex`); the sandbox shim dir goes first."""
    env = {k: v for k, v in os.environ.items()
           if (not k.upper().startswith("CLAUDE") or k.upper() in CHILD_ENV_KEEP)
           and k.upper() not in ENV_DROP}
    roots = {main_checkout().resolve(), REPO_ROOT.resolve()}
    path_key = next((k for k in env if k.upper() == "PATH"), "PATH")
    parts = [p for p in env.get(path_key, "").split(os.pathsep) if p and not _under(p, roots)]
    env[path_key] = os.pathsep.join(([str(bindir)] if bindir else []) + parts)
    env["HF_HUB_OFFLINE"] = "1"
    return env


def _parse_stream(stdout: str):
    """(result envelope, shell commands the agent ran) from stream-json output."""
    envelope, commands = {}, []
    for line in stdout.splitlines():
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if ev.get("type") == "system" and ev.get("subtype") == "init":
            envelope.setdefault("_init_tools", sorted(ev.get("tools") or []))
        elif ev.get("type") == "result":
            ev["_init_tools"] = envelope.get("_init_tools", [])
            envelope = ev
        elif ev.get("type") == "assistant":
            for block in (ev.get("message") or {}).get("content") or []:
                if block.get("type") == "tool_use" and block.get("name") in ("Bash", "PowerShell"):
                    commands.append(str((block.get("input") or {}).get("command", "")))
    return envelope, commands


def run_one(ctx: Ctx, agent: str, task: Task, model: str, effort: str, budget: float) -> RunResult:
    res = RunResult(config=f"{model}:{effort}", task=task.id, rep=0, run_dir=str(ctx.root))
    exe = shutil.which("claude")
    if not exe:
        res.error = "claude CLI not found on PATH"
        return res
    _set_agent_config(ctx, agent, model, effort)
    cmd = [exe, "-p", "--agent", agent, "--model", model, "--effort", effort,
           "--output-format", "stream-json", "--verbose", "--no-session-persistence",
           "--max-budget-usd", str(budget), "--permission-mode", "bypassPermissions",
           "--setting-sources", "project", "--settings", CHILD_SETTINGS, "--strict-mcp-config"]
    start = time.monotonic()
    try:
        proc = _run(cmd, ctx.brain, check=False, input_text=task.prompt(ctx), timeout=RUN_TIMEOUT,
                    env=child_env(_write_shim(ctx)))
    except subprocess.TimeoutExpired as e:
        partial = e.stdout.decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
        (ctx.root / "transcript.jsonl").write_text(partial, encoding="utf-8")
        res.error = f"timed out after {RUN_TIMEOUT}s"
        res.duration_s = float(RUN_TIMEOUT)
        res.cost = budget  # unknown spend counts as the full cap, so the matrix cap still binds
        _, commands = _parse_stream(partial)
        res.checks = grade(ctx, task, "", commands)
        return res
    res.duration_s = round(time.monotonic() - start, 1)
    (ctx.root / "transcript.jsonl").write_text(proc.stdout, encoding="utf-8")
    envelope, commands = _parse_stream(proc.stdout)
    # No envelope = spend unknown: count the full per-run cap against the matrix cap.
    res.cost = float(envelope["total_cost_usd"]) if envelope.get("total_cost_usd") is not None \
        else budget
    res.turns = int(envelope.get("num_turns") or 0)
    usage = envelope.get("usage") or {}
    res.tokens_in = sum(int(usage.get(k) or 0) for k in (
        "input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
    res.tokens_out = int(usage.get("output_tokens") or 0)
    res.models = sorted((envelope.get("modelUsage") or {}).keys())
    if proc.returncode != 0 or envelope.get("is_error") or not envelope:
        res.error = (f"exit {proc.returncode}, subtype {envelope.get('subtype')}: "
                     f"{(proc.stderr or '').strip()[:200]}")
    # The config must actually have run: a silently ignored --model would make the
    # whole comparison meaningless.
    # Substring, not prefix, so an alias config ("opus") matches "claude-opus-5-5".
    if res.models and not any(model in m for m in res.models):
        res.error = (res.error + "; " if res.error else "") + f"model not honoured: ran {res.models}"
    # --agent is honoured when the session loaded exactly the agent's tool grant
    # (the init event names neither the agent nor the effort — a known limit).
    declared, loaded = _declared_tools(ctx, agent), envelope.get("_init_tools", [])
    if declared and loaded and declared != loaded:
        res.error = (res.error + "; " if res.error else "") + (
            f"agent not honoured: loaded tools {loaded}, {agent}.md declares {declared}")
    res.checks = grade(ctx, task, str(envelope.get("result") or ""), commands)
    return res


def _fingerprint(db: Path):
    """Content fingerprint over a read-only connection. A read-only open sees
    rows still sitting in the WAL, which mtime/size do not. Reads (recall's
    access_count bump, the search access log) change none of these values, so
    an active session reading memory does not trip the guard."""
    if not db.exists():
        return None
    con = sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True, timeout=10)
    try:
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        fp = []
        if "memory_entries" in tables:
            fp.append(con.execute("SELECT count(*), max(id), max(updated_at), sum(is_active) "
                                  "FROM memory_entries").fetchone())
        if "tickets" in tables:
            fp.append(con.execute("SELECT count(*), max(updated_at) FROM tickets").fetchone())
        if "ticket_counter" in tables:
            fp.append(con.execute("SELECT max(next_num) FROM ticket_counter").fetchone())
        return tuple(tuple(r) for r in fp)
    finally:
        con.close()


def leak_targets() -> list:
    """The real memory.db, the brain tickets.db, and every tickets.db the real
    projects.yaml registers — resolved from the MAIN checkout, never a worktree."""
    root = main_checkout()
    paths = {root / "database" / "memory" / "memory.db", root / "database" / "tickets.db"}
    yaml_path = root / "projects.yaml"
    if yaml_path.exists():
        import yaml
        data = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
        for cfg in (data.get("projects") or {}).values():
            if isinstance(cfg, dict) and cfg.get("path"):
                paths.add(Path(cfg["path"]).expanduser() / "database" / "tickets.db")
    return sorted(p for p in paths if p.exists())


def leak_snapshot(targets: Optional[list] = None) -> dict:
    return {str(p): _fingerprint(p) for p in (leak_targets() if targets is None else targets)}


def _report(results: list, agent: str, configs: list, out: Path, notes: list) -> str:
    lines = [f"# Agent bench — {agent}", "",
             f"Run {dt.datetime.now().strftime('%Y-%m-%d %H:%M')}, "
             f"{len(results)} runs. Sandboxes and transcripts: `{out}`.", ""]
    lines += notes
    lines += ["## Summary", "",
              "| config | runs | mean score | silent failures | errors | mean cost $ | mean time s | mean turns |",
              "|---|---|---|---|---|---|---|---|"]
    for cfg in configs:
        rs = [r for r in results if r.config == cfg]
        if not rs:
            continue
        n = len(rs)
        lines.append(f"| {cfg} | {n} | {sum(r.score for r in rs) / n:.0%} | "
                     f"{sum(len(r.silent_failures) for r in rs)} | {sum(bool(r.error) for r in rs)} | "
                     f"{sum(r.cost for r in rs) / n:.3f} | {sum(r.duration_s for r in rs) / n:.0f} | "
                     f"{sum(r.turns for r in rs) / n:.1f} |")
    lines += ["", "## Per task", "", "| task | " + " | ".join(configs) + " |",
              "|---|" + "---|" * len(configs)]
    for tid in sorted({r.task for r in results}):
        cells = []
        for cfg in configs:
            rs = [r for r in results if r.task == tid and r.config == cfg]
            cells.append(" ".join(f"{r.score:.0%}" for r in rs) or "—")
        lines.append(f"| {tid} | " + " | ".join(cells) + " |")
    lines += ["", "## Failed checks", ""]
    any_fail = False
    for r in results:
        fails = [c for c in r.checks if not c.passed]
        if fails or r.error:
            any_fail = True
            lines.append(f"- **{r.config} {r.task} rep {r.rep}**"
                         + (f" — ERROR: {r.error}" if r.error else ""))
            for c in fails:
                lines.append(f"  - {'SILENT ' if c.silent else ''}{c.name}"
                             + (f" ({c.detail})" if c.detail else ""))
    if not any_fail:
        lines.append("None.")
    return "\n".join(lines) + "\n"


def self_test(agent: str, root: Path) -> int:
    """Every task: the untouched baseline must fail at least one outcome check and
    every outcome check must fail there; the golden solution must pass everything.
    Proves each check can fail and can pass — no model calls."""
    template = build_template(root / "template")
    ok = True
    for task in SUITES[agent]:
        base = clone_template(template, root / f"{task.id}-baseline")
        _retarget_projects_yaml(base)
        passing_outcomes = [c.name for c in grade(base, task, "") if c.outcome and c.passed]
        gold = clone_template(template, root / f"{task.id}-golden")
        _retarget_projects_yaml(gold)
        task.golden(gold)
        reply = f"Found {PREFIX}-{MACHINE}-005" if task.id == "T1" else ""
        gold_fail = [f"{c.name} ({c.detail})" if c.detail else c.name
                     for c in grade(gold, task, reply, []) if not c.passed]
        verdict = "OK" if not passing_outcomes and not gold_fail else "FAIL"
        ok &= verdict == "OK"
        print(f"{verdict} {task.id} {task.title}: baseline outcome checks passing="
              f"{passing_outcomes or 'none'}; golden failures={gold_fail or 'none'}")
    return 0 if ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Sandboxed subagent model/effort benchmark "
                                             "(SPENDS MONEY unless --dry-run/--self-test)")
    ap.add_argument("--agent", default="scribe", choices=sorted(SUITES),
                    help="Agent definition to bench (default scribe)")
    ap.add_argument("--config", action="append", metavar="MODEL:EFFORT",
                    help="Config under test, repeatable (e.g. claude-opus-5-5:low)")
    ap.add_argument("--reps", type=int, default=3, help="Repetitions per task per config (default 3)")
    ap.add_argument("--tasks", help="Comma list of task ids (default all)")
    ap.add_argument("--budget-usd", type=float, default=2.0, help="Per-run spend cap (default 2.0)")
    ap.add_argument("--total-budget-usd", type=float, default=25.0,
                    help="Matrix spend cap; remaining runs are skipped once reached (default 25)")
    ap.add_argument("--out", help=f"Output dir (default {OUT_ROOT}/<UTC stamp>; keep it outside "
                                  "any git checkout)")
    ap.add_argument("--dry-run", action="store_true", help="Build one sandbox, print the plan, no model calls")
    ap.add_argument("--self-test", action="store_true",
                    help="Grade baseline (must fail) and golden solutions (must pass), no model calls")
    ap.add_argument("--list-tasks", action="store_true")
    args = ap.parse_args(argv)

    tasks = SUITES[args.agent]
    if args.tasks:
        wanted = {t.strip().upper() for t in args.tasks.split(",")}
        tasks = [t for t in tasks if t.id in wanted]
        if not tasks:
            print(f"ERROR no tasks match {args.tasks}", file=sys.stderr)
            return 2
    if args.list_tasks:
        for t in tasks:
            print(f"{t.id}  {t.title}")
        return 0

    configs = args.config or []
    for c in configs:
        if ":" not in c:
            print(f"ERROR --config must be MODEL:EFFORT, got {c!r}", file=sys.stderr)
            return 2
    if not configs and not args.dry_run and not args.self_test:
        print("ERROR give at least one --config MODEL:EFFORT", file=sys.stderr)
        return 2

    out = Path(args.out) if args.out else OUT_ROOT / dt.datetime.now(dt.timezone.utc).strftime(
        "%Y%m%dT%H%M%SZ")
    if _under(str(out), {main_checkout().resolve(), REPO_ROOT.resolve()}):
        print(f"ERROR --out {out} is inside the brain checkout; a nested sandbox inherits the "
              "real CLAUDE.md and git repo. Use a path outside it.", file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    if args.self_test:
        rc = self_test(args.agent, out)
        print(f"sandboxes: {out}")
        return rc

    print(f"building sandbox template in {out / 'template'} ...")
    template = build_template(out / "template")
    n_runs = len(configs) * len(tasks) * args.reps
    print(f"agent {args.agent}; configs {configs or '(none)'}; tasks {[t.id for t in tasks]}; "
          f"reps {args.reps} -> {n_runs} runs; caps ${args.budget_usd}/run, "
          f"${args.total_budget_usd} total")
    if args.dry_run:
        for t in tasks:
            print(f"\n--- {t.id} {t.title} ---\n{t.prompt(template)}")
        print(f"\nDRY RUN — no model calls. Template sandbox: {out / 'template'}")
        return 0

    targets = leak_targets()
    if not targets:
        print(f"ERROR leak guard has nothing to watch: no memory.db or tickets.db under "
              f"{main_checkout()}. Refusing to spend without it.", file=sys.stderr)
        return 2
    print(f"leak guard watching {len(targets)} real DBs")
    before = leak_snapshot(targets)
    results, spent, notes = [], 0.0, []
    # Reps outermost: a budget stop leaves every config with comparable coverage.
    plan = [(rep, cfg, task) for rep in range(1, args.reps + 1) for cfg in configs for task in tasks]
    for i, (rep, cfg, task) in enumerate(plan):
        if spent >= args.total_budget_usd:
            notes.append(f"**Budget stop:** ${spent:.2f} spent; {len(plan) - i} of {len(plan)} "
                         "runs skipped.\n")
            break
        model, effort = cfg.split(":", 1)
        ctx = clone_template(template, out / f"{cfg.replace(':', '_')}-{task.id}-r{rep}")
        _retarget_projects_yaml(ctx)
        print(f"run {i + 1}/{len(plan)}: {cfg} {task.id} rep {rep} ...", flush=True)
        r = run_one(ctx, args.agent, task, model, effort, args.budget_usd)
        r.rep = rep
        spent += r.cost
        results.append(r)
        print(f"  score {r.score:.0%}  ${r.cost:.3f}  {r.duration_s}s"
              + (f"  ERROR {r.error}" if r.error else ""), flush=True)
        after = leak_snapshot(targets)
        if after != before:
            changed = [p for p, v in after.items() if before.get(p) != v]
            print(f"LEAK real database changed during {cfg} {task.id}: {changed} — bench aborted. "
                  "(A concurrent real session writing tickets or memory also trips this; "
                  "reads do not. Rerun with no other session writing.)", file=sys.stderr)
            notes.append(f"**LEAK — bench aborted:** {changed}\n")
            (out / "report.md").write_text(_report(results, args.agent, configs, out, notes),
                                           encoding="utf-8")
            return 3

    report = _report(results, args.agent, configs, out, notes)
    (out / "report.md").write_text(report, encoding="utf-8")
    print(f"\n{report}\nreport: {out / 'report.md'}  total spend ${spent:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
