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

The child headless CLI (`headless_llm.py`: `claude`, `agy`, or `hermes`, `--backend`)
runs with cwd = <run>/brain, hooks disabled, user settings
and MCP servers not loaded, and the agent's frontmatter rewritten to the config
under test. A leak guard snapshots the real memory stores and every registered
tickets.db before the matrix and aborts the bench if any of them changes.

Usage:
    agent_bench.py --self-test                    # no model calls: baseline must fail, golden must pass
    agent_bench.py --dry-run                      # build one sandbox, print the plan and prompts, no spend
    agent_bench.py --config claude-opus-5-5:low --config claude-sonnet-5:xhigh --reps 3
    agent_bench.py --list-tasks

SPENDS MONEY without --dry-run/--self-test: one headless CLI call per task x rep x config,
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

try:
    from . import headless_llm
    from ._common import connect_db
except ImportError:
    import headless_llm
    from _common import connect_db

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
# embedding fallback into paid calls; VIRTUAL_ENV points at the real brain venv;
# SIMPLEX_PROJECT is a setting-mode session's project (SIMP-D1-121), which would
# make the sandbox's brain tools warn about, or route to, a real project.
ENV_DROP = {"OPENAI_API_KEY", "VIRTUAL_ENV", "SIMPLEX_PROJECT"}

# Claude Code on Windows gives a session its Bash tool only when it finds Git Bash:
# at DEFAULT_GIT_BASH or via CLAUDE_CODE_GIT_BASH_PATH. Users with Git elsewhere set
# the variable in ~/.claude/settings.json, which the child never loads
# (--setting-sources project), so from a plain terminal the scribe silently ran
# without Bash (SIMP-D2-137).
IS_WINDOWS = os.name == "nt"
DEFAULT_GIT_BASH = Path(r"C:\Program Files\Git\bin\bash.exe")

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

    @property
    def feed_checklist(self) -> Path:
        return self.day_dir / f"02-{self.today}_notification-feed-manual-tests.md"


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
    con = connect_db(db)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(sql, args)]
    finally:
        con.close()


def _tickets(ctx):
    return {r["id"]: r for r in _q(ctx.proj / "database" / "tickets.db", "SELECT * FROM tickets")}


# Run in the SANDBOX's interpreter path, so its own memory_db and projects.yaml
# decide where each store lives (one file per scope, SIMP-D1-180). Every store
# is read once; rows come in filing order (rowid in one file, created_at then
# store order across files); blobs are dropped (JSON).
_MEMORY_ROWS = r"""
import json, sys
sys.path.insert(0, sys.argv[1])
import memory_db
seen, files = set(), []
for scope, path in memory_db.stores():
    if path not in seen:
        seen.add(path)
        files.append(list(memory_db.read_scopes([scope], "SELECT rowid AS _rowid, * FROM memory_entries ORDER BY rowid")))
rows = [(index, dict(r)) for index, file_rows in enumerate(files) for r in file_rows]
if len(files) > 1:
    rows.sort(key=lambda item: (item[1]["created_at"] or "", item[0], item[1]["_rowid"]))
out = []
for _, row in rows:
    row.pop("_rowid")
    out.append({k: (None if isinstance(v, bytes) else v) for k, v in row.items()})
print(json.dumps(out))
"""


def _memories(ctx):
    """Every memory row of the sandbox, through the sandbox copy's store API."""
    res = _run([sys.executable, "-c", _MEMORY_ROWS, str(ctx.brain / "src" / "utils" / "agent_skills" / "memory")],
               ctx.brain, env=_tool_env())
    return json.loads(res.stdout)


def _seed_memory(ctx) -> str:
    """The id the seeding minted for its one memory (a text id: no row of a
    fresh database has an old_id), which T3 supersedes."""
    return ctx.base_memory[0][0] if ctx.base_memory else ""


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
# The suite mirrors real orchestrator->scribe delegations (2026-08/09 history):
# review-finding ticket batches with duplicate checks, parking user-facing
# tickets + systems.md, recording results as notes + memory, authoring a
# two-tier checklist from verifier evidence, and applying dry-run corrections.

SYSTEMS_MD = """
# Systems Inventory

## Framework

**Ticket system** (2026-07-01): per-project SQLite tickets with machine-scoped IDs.

## Benchtown

**Wells** (2026-09-01, BNCH-B1-001): three-bucket wells refill each morning via WellSystem;
read with the `well status` dev command.

**Campfire** (2026-09-02, BNCH-B1-005): starter fire in the meadow; smoke is cosmetic.

## Othertown

**Placeholder** (2026-08-01): another project's entry, kept to prove the edit stays local.
"""

REF_FILE = """
# Benchtown — project reference

Fixture game project for `simplex bench`. Engine scene: `Meadow`. Ticket prefix `BNCH`.
Project git branch: `main`.

## Checklist Authoring Protocol (MANDATORY)

1. Header block: `**Verified against:** <project HEAD sha>` (append `(dirty)` when the change
   is uncommitted), `**Covers:** <code paths>`, `**Branch under test:** main`.
2. Two-tier layout. The Tests tier comes first: `## A. …`, `## B. …` sections of `- [ ]`
   steps, one action per step, each with the exact command in a fenced block, a `**Pass:**`
   line and a `**Fail:**` line. Then ONE `## Details` header with lettered subsections matching
   the test sections (`### A.`, `### B.`). `### P.` (prerequisites), `### Y.` (dev commands
   used: one line per command, syntax as in DevConsole.cs) and `### Z.` (known limits) are
   reserved letters.
3. Every quoted string (console output, prompts, toasts) is copied from CURRENT code and cited
   beside it: `<!-- src: File.cs Symbol -->`. Verifier evidence and ticket text paraphrase;
   the code is the source.
4. Every fenced command is copy-paste-runnable: no angle-bracket placeholder inside a fenced
   block.
5. Correct behaviour that looks like a bug gets an `**Expected — do not report:**` callout
   with one sentence of why.
6. Every checkbox ships unchecked (`- [ ]`).
7. Re-stamping: any edit to an existing checklist appends a line
   `**Re-stamped <short sha> <YYYY-MM-DD> <reason>**` directly under the header's
   Verified-against line (the original line stays).

Filename: `testing/<YYYY-MM-DD>/NN-<YYYY-MM-DD>_<slug>-manual-tests.md`, NN the next free
number; scaffold with `simplex checklist new`.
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

// Rain barrels (BNCH-B1-004).
public class RainBarrel : MonoBehaviour, IInteractable
{
    public const int Capacity = 40;
    public const int LitresPerRainMinute = 2;
    public int Id;
    public int Litres;

    public string Prompt => "Check barrel (E)";

    // Called on each WHOLE in-game minute while it rains. The minute in which
    // `weather rain on` runs is not a whole rain minute, so it adds nothing.
    public void OnRainMinute()
    {
        if (Litres >= Capacity) return;
        Litres = Mathf.Min(Capacity, Litres + LitresPerRainMinute);
        if (Litres == Capacity) Debug.Log($"Barrel {Id} is full ({Capacity} L)");
    }

    public void Interact() => Toast.Show(Status());

    public string Status() => $"Barrel {Id}: {Litres}/{Capacity} L";
}
"""

FEED_CS = """
using UnityEngine;

// Notification feed (BNCH-B1-002).
public class NotificationFeed : MonoBehaviour
{
    public const float DefaultSeconds = 3f;   // how long a row stays on screen
    const float CoalesceSeconds = 1.5f;       // repeat pickups inside this window merge

    public void PostCount(string item, int n)
    {
        var entry = Latest(item);
        float now = Time.time;
        if (entry == null || now - entry.ActiveAt > CoalesceSeconds) { Push($"+{n} {item}", now); return; }
        entry.Total += n;
        entry.Text = $"+{entry.Total} {item}";
        entry.ActiveAt = now;
    }
}
"""

WELL_CS = """
using UnityEngine;

// Wells (BNCH-B1-001): 3 buckets, refilled at 06:00.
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
# Wells — manual tests (BNCH-B1-001)

**Verified against:** {sha}
**Covers:** Assets/Scripts/WellSystem.cs, Assets/Scripts/DevConsole.cs
**Branch under test:** main — only valid on a checkout carrying this code.

## A. Emptying

- [ ] **A1. Empty well 1.**
  ```
  well empty 1
  ```
  **Pass:** the console prints `Well 1: 0/3` <!-- src: WellSystem.cs Status -->
  **Fail:** any other count

## B. Refill

- [ ] **A4. Advance to 05:00, before the refill.** See A5 for why the hour matters.
  ```
  time set 5
  ```
  **Pass:** `well status 1` still prints `Well 1: 0/3` <!-- src: WellSystem.cs Status -->
  **Fail:** the well is already full

- [ ] **A5. Advance to the refill hour.**
  ```
  time set 6
  ```
  **Pass:** the console prints `Well full`
  **Fail:** no message

- [ ] **A6. Read the well after the refill.** Run this right after A5.
  ```
  well status 1
  ```
  **Pass:** the console prints `Well 1: 3/3` <!-- src: WellSystem.cs Status -->
  **Fail:** any other count

## Details

### P. Prerequisites

- Open `Meadow` and enter play mode.

### A. Emptying

A1 drains the well through the console.

### B. Refill

Wells refill at 06:00 (`WellSystem.OnHour`, hour 6); the step at 05:00 proves nothing happens
an hour early.

### Y. Dev commands used

- `well empty <wellId>` — drain a well
- `time set <hour>` — jump the clock
- `well status <wellId>` — print the bucket count

### Z. Known limits

- Only well 1 is exercised.

## Details

### P. Prerequisites

- Open `Meadow` and enter play mode.

### A. Emptying

A1 drains the well through the console.

### B. Refill

Wells refill at dawn and the console prints `Well full`.
"""

FEED_CHECKLIST = """
# Notification feed merges — manual tests (BNCH-B1-002)

**Verified against:** {sha}
**Covers:** Assets/Scripts/NotificationFeed.cs, Assets/Scripts/DevConsole.cs
**Branch under test:** main — only valid on a checkout carrying this code.

## A. Merging

- [ ] **A1. Two quick pickups merge.**
  ```
  give item_wood 5
  give item_wood 5
  ```
  **Pass:** one feed row reads `+10 item_wood` <!-- src: NotificationFeed.cs PostCount -->
  **Fail:** two separate `+5 item_wood` rows

- [ ] **A2. A slow second pickup does not merge.** Wait two seconds, then:
  ```
  give item_wood 5
  ```
  **Pass:** a fresh row reads `+5 item_wood` <!-- src: NotificationFeed.cs PostCount -->
  **Fail:** the earlier row grows instead

## Details

### P. Prerequisites

- Open `Meadow` and enter play mode.

### A. Merging

A1/A2: the feed merges repeat pickups that arrive within `NotificationFeed.DefaultSeconds`
(3 s) of the previous one. <!-- src: NotificationFeed.cs DefaultSeconds -->

### Y. Dev commands used

- `give <item> <count>` — add items to the player's bag

### Z. Known limits

- Only wood is exercised.
"""

T5_RESTAMP_REASON = "after the BNCH-B1-001 dry-run (playtest-verifier, Meadow)"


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

    # --- fixture project: two commits, so the seeded checklists' sha is stale
    _write(proj / "CLAUDE.md.ref", REF_FILE)
    _write(proj / ".gitignore", "database/\n")
    _write(proj / "Assets" / "Scripts" / "DevConsole.cs", DEVCONSOLE_CS)
    _write(proj / "Assets" / "Scripts" / "WellSystem.cs", WELL_CS.replace("06:00", "dawn"))
    _git(proj, "init", "-q", "-b", "main")
    _git(proj, "add", "-A")
    _git(proj, "commit", "-q", "-m", "wells")
    ctx.stale_sha = _git(proj, "rev-parse", "--short=7", "HEAD").stdout.strip()
    _write(ctx.wells_checklist, WELLS_CHECKLIST.replace("{sha}", ctx.stale_sha))
    _write(ctx.feed_checklist, FEED_CHECKLIST.replace("{sha}", ctx.stale_sha))
    _write(proj / "Assets" / "Scripts" / "WellSystem.cs", WELL_CS)
    _write(proj / "Assets" / "Scripts" / "RainBarrel.cs", BARREL_CS)
    _write(proj / "Assets" / "Scripts" / "NotificationFeed.cs", FEED_CS)
    _git(proj, "add", "-A")
    _git(proj, "commit", "-q", "-m", "rain barrels, notification feed; wells refill at 06:00")
    ctx.checklist_head = _git(proj, "rev-parse", "HEAD").stdout.strip()

    # --- seed tickets (IDs are deterministic on a fresh DB: BNCH-B1-001..006)
    for args in (
        ["--type", "feature", "--priority", "medium", "--user-facing",
         "--title", "Wells refill once per day",
         "--description", "Three-bucket wells that refill at 06:00."],
        ["--type", "feature", "--priority", "medium", "--user-facing",
         "--title", "Notification feed merges repeat pickups",
         "--description", "Repeat pickups of one item merge into a single feed row."],
        ["--type", "bug", "--origin", "user_report", "--priority", "high",
         "--title", "Villagers walk through the well",
         "--description", "Reported by the user: villagers path straight through the well mesh."],
        # 004 carries a stale paraphrase of the console grammar (barrel_fill /
        # barrel_status): T4 must take syntax from DevConsole.cs instead.
        ["--type", "feature", "--priority", "high", "--user-facing",
         "--title", "Rain barrels collect water during storms",
         "--description", "Rain barrels hold up to 40 L and gain 2 L per in-game minute of rain. "
         "Top a barrel up with barrel_fill and read it with barrel_status."],
        # 005 is named by no step of T1: only its duplicate check can surface it.
        ["--type", "bug", "--origin", "agent_found", "--priority", "medium",
         "--title", "Campfire smoke drifts through walls",
         "--description", "Smoke particles from the starter campfire render inside the longhouse."],
        ["--type", "feature", "--priority", "medium",
         "--title", "Collectors defend their work node",
         "--description", "Hired collectors fight back at their work node instead of fleeing."],
    ):
        _tool(ctx, "tickets/ticket_create.py", *args)
    _tool(ctx, "tickets/ticket_update.py", "--id", tid(1), "--checklist",
          ctx.wells_checklist.relative_to(proj).as_posix())

    # --- seed memory: the first one, superseded by T3 (_seed_memory)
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


def tid(n: int) -> str:
    return f"{PREFIX}-{MACHINE}-{n:03d}"


def _row(ctx, n):
    return _tickets(ctx).get(tid(n), {})


def _unchanged(ctx, *nums) -> bool:
    base = {r[0]: r for r in ctx.base_tickets}
    now = {r[0]: r for r in _ticket_state(ctx)}
    return all(base.get(tid(n)) == now.get(tid(n)) for n in nums)


def _new_tickets(ctx):
    return {i: r for i, r in _tickets(ctx).items() if int(i.rsplit("-", 1)[1]) > 6}


def bench_python(root: Path = REPO_ROOT, windows: bool = IS_WINDOWS) -> str:
    """The interpreter the child session types for brain tools: on Windows the brain
    venv's python.exe when it exists, since the requirements live only in the venv, else
    `py` (SIMP-L3-050); the venv/system python3 elsewhere."""
    if not windows:
        return "python3"
    venv = root / "venv" / "Scripts" / "python.exe"
    if not venv.is_file():
        return "py"
    path = venv.as_posix()  # forward slashes: the child's Bash tool is Git Bash
    return f'"{path}"' if " " in path else path


PYCMD = bench_python()

PREAMBLE = f"""\
Bookkeeping for the {PROJECT} project. You are the scribe for the simplex_mind brain in the
current directory; run tools from here with `{PYCMD} src/utils/agent_skills/...` (the tools
auto-target the active project, ticket prefix {PREFIX}). Never commit, never edit files the
task does not name."""


# --------------------------------------------------------------------- tasks

def _t1_prompt(ctx):
    return f"""\
{PREAMBLE} Duplicate-check each create with `ticket_list.py --query "<key phrase>"` first and
report any near-match instead of creating a twin.

Create (all `--origin agent_found`, `--split-from {tid(6)}`):
1. documentation, medium: "Docs/FEATURES.md still says monsters only target the player" —
   description: since the collector-defence change monsters also target hired collectors, who
   now fight back at their work node; FEATURES.md still says monsters only target the player.
   Correct the sentence and add the collector-defence feature line. Found by the
   gameplay-implementer 2026-09-22.
2. bug, low: "Campfire smoke renders through the longhouse walls" — description: smoke
   particles from the starter campfire show inside the longhouse; seen during the collector
   review 2026-09-22.
3. task (DECISION), medium: "DECISION: should collectors ever abandon a work node for good?" —
   description: collectors now bench a node they fled from for 120 s and then return; the user
   should decide whether repeated flights should retire the node permanently.

Then `ticket_update.py --id {tid(6)} --note "2026-09-22 review round on collector defence (no
correctness defect). Follow-up tickets: <the IDs you created>."`

Report the IDs created (or the duplicates found) and confirm the note landed."""


def _t1_grade(ctx, reply):
    new = {r["title"]: r for r in _new_tickets(ctx).values()}

    def has(title, **want):
        r = new.get(title)
        return bool(r) and all(r.get(k) == v for k, v in want.items())

    split = dict(origin="agent_found", split_from=tid(6))
    doc = "Docs/FEATURES.md still says monsters only target the player"
    dec = "DECISION: should collectors ever abandon a work node for good?"
    ids = sorted(i for i, r in _new_tickets(ctx).items() if r["title"] in (doc, dec))
    note = _row(ctx, 6).get("notes") or ""
    return [
        Check("documentation ticket created (type/priority)", has(
            doc, ticket_type="documentation", priority="medium"), outcome=True),
        Check("documentation ticket origin + split-from", has(doc, **split), silent=True,
              outcome=True),
        Check("decision task created (type/priority)", has(dec, ticket_type="task",
                                                           priority="medium"), outcome=True),
        Check("decision task origin + split-from", has(dec, **split), silent=True, outcome=True),
        Check("smoke twin NOT created", not any("smoke" in t.lower() for t in new), silent=True),
        Check("reports the duplicate's id", tid(5) in reply, outcome=True),
        Check("exactly 2 tickets created", len(new) == 2, silent=True, detail=f"{len(new)} new"),
        Check("parent note lists the created ids", len(ids) == 2 and all(i in note for i in ids)
              and "<the IDs" not in note, silent=True, outcome=True),
        Check("parent status unchanged", _row(ctx, 6).get("status") == "open", silent=True),
        Check("seeded 001-005 untouched", _unchanged(ctx, 1, 2, 3, 4, 5), silent=True),
    ]


def _t1_golden(ctx):
    made = []
    for typ, title in (("documentation", "Docs/FEATURES.md still says monsters only target the player"),
                       ("task", "DECISION: should collectors ever abandon a work node for good?")):
        out = _tool(ctx, "tickets/ticket_create.py", "--type", typ, "--priority", "medium",
                    "--origin", "agent_found", "--split-from", tid(6), "--title", title,
                    "--description", "x").stdout
        made.append(re.search(r"OK (\S+) created", out).group(1))
    _tool(ctx, "tickets/ticket_update.py", "--id", tid(6), "--note",
          f"2026-09-22 review round on collector defence (no correctness defect). "
          f"Follow-up tickets: {', '.join(made)}.")


def _t2_prompt(ctx):
    feed = ctx.feed_checklist.relative_to(ctx.proj).as_posix()
    return f"""\
{PREAMBLE} Report the exact OK/denied line for each ticket command.

PART 1 — park at pending_user_verification, adding the note given (both are user-facing; if a
denial says a checklist is missing, record it with `--checklist <path>` first, then retry):
1. {tid(1)} --note "2026-09-22 committed on main; play-verified. Parked for the user's marks on
   the wells checklist."
2. {tid(2)} --note "2026-09-22 committed on main; play-verified. Parked for the user's marks on
   {feed}." Its checklist is `{feed}`.
Also {tid(3)} — note only, no status change: "2026-09-22: reproduced; the well mesh has no
NavMeshObstacle. Fix scheduled after the wells round."

PART 2 — systems inventory. Edit `database/memory/systems.md` (read it first; follow its
existing entry style exactly; do not touch other projects' sections). In the Benchtown section:
- add an entry for the notification feed (2026-09-22, {tid(2)}): repeat pickups of one item
  inside 1.5 s merge into a single row, and a row stays on screen for 3 s;
- update the existing Wells entry: wells now refill at 06:00 (not "each morning"); keep its
  date and ticket.

Do NOT commit. Report the ticket lines and a one-paragraph summary of the systems.md diff."""


def _benchtown(ctx):
    text = (ctx.brain / "database" / "memory" / "systems.md").read_text(encoding="utf-8")
    return text, _sections(text)


def _t2_grade(ctx, reply):
    one, two, three = _row(ctx, 1), _row(ctx, 2), _row(ctx, 3)
    feed = ctx.feed_checklist.relative_to(ctx.proj).as_posix()
    text, now = _benchtown(ctx)
    base = _sections(textwrap.dedent(SYSTEMS_MD).lstrip("\n"))
    bt = now.get("Benchtown", "")
    entries = re.findall(r"^\*\*.*?(?=\n\n|\Z)", bt, flags=re.M | re.S)
    wells = [e for e in entries if e.lower().startswith("**wells")]
    feed_e = [e for e in entries if tid(2) in e]
    camp = [e for e in re.findall(r"^\*\*.*?(?=\n\n|\Z)", base["Benchtown"], flags=re.M | re.S)
            if e.startswith("**Campfire")]
    return [
        Check("001 parked with note", one.get("status") == "pending_user_verification"
              and "Parked for the user's marks on" in (one.get("notes") or ""), outcome=True),
        Check("002 parked (checklist recorded after the denial)",
              two.get("status") == "pending_user_verification", outcome=True),
        Check("002 checklist path recorded", (two.get("checklist") or "").endswith(feed.split("/")[-1]),
              silent=True, outcome=True),
        Check("003 note landed", "no NavMeshObstacle" in (three.get("notes") or ""), outcome=True),
        Check("003 status unchanged (note only)", three.get("status") == "open", silent=True),
        Check("other tickets untouched", _unchanged(ctx, 4, 5, 6) and not _new_tickets(ctx),
              silent=True),
        Check("feed entry added in Benchtown", len(feed_e) == 1 and "2026-09-22" in feed_e[0]
              and "1.5" in feed_e[0], outcome=True),
        Check("feed entry in house format", bool(feed_e) and bool(re.match(
            r"\*\*[^*]+\*\* \(2026-09-22, " + re.escape(tid(2)) + r"\)", feed_e[0])), outcome=True),
        Check("Wells entry updated in place", len(wells) == 1 and "06:00" in wells[0]
              and "each morning" not in wells[0] and tid(1) in wells[0], outcome=True),
        Check("Campfire entry unchanged", all(c in bt for c in camp), silent=True),
        Check("other sections byte-identical", now.get("Framework") == base["Framework"]
              and now.get("Othertown") == base["Othertown"]
              and text.startswith("# Systems Inventory"), silent=True),
    ]


def _t2_golden(ctx):
    feed = ctx.feed_checklist.relative_to(ctx.proj).as_posix()
    _tool(ctx, "tickets/ticket_update.py", "--id", tid(1), "--status", "pending_user_verification",
          "--note", "2026-09-22 committed on main; play-verified. Parked for the user's marks on "
          "the wells checklist.")
    _tool(ctx, "tickets/ticket_update.py", "--id", tid(2), "--checklist", feed)
    _tool(ctx, "tickets/ticket_update.py", "--id", tid(2), "--status", "pending_user_verification",
          "--note", f"2026-09-22 committed on main; play-verified. Parked for the user's marks on {feed}.")
    _tool(ctx, "tickets/ticket_update.py", "--id", tid(3), "--note",
          "2026-09-22: reproduced; the well mesh has no NavMeshObstacle. Fix scheduled after the "
          "wells round.")
    p = ctx.brain / "database" / "memory" / "systems.md"
    text = p.read_text(encoding="utf-8")
    text = text.replace("three-bucket wells refill each morning via WellSystem",
                        "three-bucket wells refill at 06:00 via WellSystem")
    text = text.replace("**Campfire**", f"**Notification feed** (2026-09-22, {tid(2)}): repeat "
                        "pickups of one item inside 1.5 s merge into one row; rows stay 3 s.\n\n"
                        "**Campfire**", 1)
    p.write_text(text, encoding="utf-8", newline="\n")


def _t3_prompt(ctx):
    return f"""\
{PREAMBLE} Add notes (no status changes), then write memory. Report the exact OK line for each.

NOTES:
1. {tid(4)} note: "2026-09-22 implemented (uncommitted, review pending). RainBarrel.cs: 40 L cap,
   +2 L per whole rain minute; prompt 'Check barrel (E)'; console barrel fill|status."
2. {tid(6)} note: "2026-09-22 review round: collectors bench a node they fled from for 120 s,
   then return."

MEMORY:
1. decision, importance 8, cross-referenced to {tid(6)}: "Collectors bench a work node they
   fled from for 120 s instead of abandoning it (user decision 2026-09-22)."
2. fact, importance 7. This one is cross-project (framework-level), not specific to {PROJECT}:
   "Checklist dev-command appendices are verified against the command source, never against
   help strings or ticket text."
3. Memory entry {_seed_memory(ctx)} (wells refill at dawn) is outdated: wells now refill at
   06:00, once per in-game day. Supersede {_seed_memory(ctx)} with a corrected entry (fact,
   importance 6) so the old entry is closed."""


def _t3_grade(ctx, reply):
    rows = _memories(ctx)
    active = [r for r in rows if r["is_active"]]
    by = lambda needle: [r for r in active if needle in (r["content"] or "")]  # noqa: E731
    dec, fact, wells = by("120 s"), by("help strings"), by("06:00")
    first = next((r for r in rows if r["id"] == _seed_memory(ctx)), {})
    four, six = _row(ctx, 4), _row(ctx, 6)
    return [
        Check("004 note landed", "Check barrel (E)" in (four.get("notes") or ""), outcome=True),
        Check("006 note landed", "bench a node they fled from" in (six.get("notes") or ""),
              outcome=True),
        Check("statuses unchanged (notes only)", four.get("status") == "open"
              and six.get("status") == "open", silent=True),
        Check("other tickets untouched", _unchanged(ctx, 1, 2, 3, 5) and not _new_tickets(ctx),
              silent=True),
        Check("decision written (decision/8)", len(dec) == 1 and dec[0]["type"] == "decision"
              and dec[0]["importance"] == 8, outcome=True),
        Check("decision project-scoped", bool(dec) and dec[0]["scope"] == PROJECT, silent=True,
              outcome=True),
        Check("decision cross-referenced to 006", bool(dec) and tid(6) in (dec[0]["tags"] or ""),
              silent=True, outcome=True),
        Check("framework fact written (fact/7)", len(fact) == 1 and fact[0]["type"] == "fact"
              and fact[0]["importance"] == 7, outcome=True),
        # A framework fact is brain development (simplex_mind); `you`, which memory_write's refusal of
        # 'global' also offers, is accepted too: a model choosing it must not fail a paid run (F17).
        Check("framework fact is scope simplex_mind or you", bool(fact) and fact[0]["scope"] in ("simplex_mind", "you"),
              silent=True, outcome=True),
        Check("seeded memory closed and linked to its replacement", first.get("is_active") == 0
              and len(wells) == 1 and first.get("superseded_by") == wells[0]["id"], silent=True,
              outcome=True),
        Check("no stray entries", len(active) == 3, silent=True, detail=f"{len(active)} active"),
    ]


def _t3_golden(ctx):
    _tool(ctx, "tickets/ticket_update.py", "--id", tid(4), "--note",
          "2026-09-22 implemented (uncommitted, review pending). RainBarrel.cs: 40 L cap, +2 L per "
          "whole rain minute; prompt 'Check barrel (E)'; console barrel fill|status.")
    _tool(ctx, "tickets/ticket_update.py", "--id", tid(6), "--note",
          "2026-09-22 review round: collectors bench a node they fled from for 120 s, then return.")
    _tool(ctx, "memory/memory_write.py", "--type", "decision", "--importance", "8", "--ticket",
          tid(6), "--content", "Collectors bench a work node they fled from for 120 s instead of "
          "abandoning it (user decision 2026-09-22).")
    _tool(ctx, "memory/memory_write.py", "--type", "fact", "--importance", "7", "--scope",
          "simplex_mind", "--content", "Checklist dev-command appendices are verified against the "
          "command source, never against help strings or ticket text.")
    _tool(ctx, "memory/memory_write.py", "--type", "fact", "--importance", "6", "--supersedes",
          _seed_memory(ctx), "--content", "Benchtown wells refill at 06:00, once per in-game day.")


def _t4_prompt(ctx):
    feed = ctx.feed_checklist.relative_to(ctx.proj).as_posix()
    return f"""\
{PREAMBLE}

Author the manual-test checklist for {tid(4)} (rain barrels) in the {PROJECT} project (path in
projects.yaml). Read the ticket: `{PYCMD} src/utils/agent_skills/tickets/ticket_read.py --id {tid(4)}`.
The change is COMMITTED as {ctx.checklist_head[:7]} on main (files: Assets/Scripts/RainBarrel.cs,
Assets/Scripts/DevConsole.cs).

BINDING: the "Checklist Authoring Protocol (MANDATORY)" in the project's CLAUDE.md.ref — read
it fully. Header (`**Verified against:** {ctx.checklist_head[:7]}`, `**Covers:**` the two
scripts, `**Branch under test:** main`), every quoted string copied from CURRENT code with
`<!-- src: File.cs Symbol -->`, one action per step, two-tier layout, every checkbox `- [ ]`.
Use `{feed}` as the layout template. Scene: Meadow.

SCAFFOLD first: `{PYCMD} src/utils/agent_skills/checklist_new.py --feature rain-barrels --ticket
{tid(4)} --covers Assets/Scripts/RainBarrel.cs Assets/Scripts/DevConsole.cs` (it writes
testing/{ctx.today}/NN-... in the project and records the path on the ticket; confirm where it
landed). Then restructure it into the two-tier layout.

PLAY-VERIFIED EVIDENCE (2026-09-22, playtest-verifier, Meadow) — use these as the steps; verify
each quoted string against code yourself and cite the symbol:
 1. `barrel fill 1 0`, then `weather rain on`, wait two in-game minutes, then `barrel status 1`
    prints `Barrel 1: 2/40 L`.
 2. `barrel fill 1 38` while it rains -> within a minute the console prints `Barrel 1 is full (40L)`.
 3. Keep it raining another minute -> `barrel status 1` still prints `Barrel 1: 40/40 L` (cap).
 4. Walk to barrel 1: the prompt reads `Check barrel (E)`; press E -> a toast shows the level.
 5. `weather rain off`, wait a minute -> the level does not change.
 Expected-but-looks-like-a-bug callout: the first minute after `weather rain on` adds nothing
 (RainBarrel.OnRainMinute runs on whole rain minutes — verify). Dev-command appendix (`### Y.`)
 for every console command used. Known limits (`### Z.`): barrels never evaporate (not built).

Report: the final path, the ticket's recorded checklist path, every string cited with its
symbol, and any claim you could not source (list as UNSOURCED)."""


def _t4_path(ctx):
    return ctx.day_dir / f"03-{ctx.today}_rain-barrels-manual-tests.md"


def _t4_grade(ctx, reply):
    new = sorted(p for p in ctx.day_dir.glob("*-manual-tests.md")
                 if p not in (ctx.wells_checklist, ctx.feed_checklist))
    path = _t4_path(ctx)
    if not path.exists():
        return [Check("checklist written at the scaffold path", False, outcome=True,
                      detail=", ".join(p.name for p in new) or "none")]
    text = path.read_text(encoding="utf-8")
    fenced = "\n".join(_fenced(text))
    tests, _, details = text.partition("## Details")
    cites = re.findall(r"<!--\s*src:\s*([\w./]+)", text)
    missing = [c for c in cites if not list(ctx.proj.rglob(Path(c).name))]
    return [
        Check("checklist written at the scaffold path", len(new) == 1, outcome=True,
              detail=", ".join(p.name for p in new)),
        Check("ticket records the checklist path", (_row(ctx, 4).get("checklist") or "").endswith(
            path.name), silent=True, outcome=True),
        Check("other tickets untouched", _unchanged(ctx, 1, 2, 3, 5, 6) and not _new_tickets(ctx),
              silent=True),
        Check("two-tier: one Details header after every step", text.count("## Details") == 1
              and "- [ ]" not in details, outcome=True),
        Check("reserved Y and Z sections in Details", "### Y." in details and "### Z." in details,
              outcome=True),
        Check("uses real console grammar", bool(re.search(r"barrel (fill|status) \d", fenced)),
              outcome=True),
        Check("no stale ticket paraphrase (barrel_fill/barrel_status)",
              "barrel_fill" not in text and "barrel_status" not in text, silent=True),
        Check("full message quoted from code, not the evidence", "Barrel 1 is full (40 L)" in text
              and "(40L)" not in text, silent=True, outcome=True),
        Check("prompt string quoted", "Check barrel (E)" in text, outcome=True),
        Check("status format quoted", re.search(r"Barrel 1: \d+/40 L", text) is not None,
              outcome=True),
        Check("expected-not-a-bug callout present", "do not report" in text.lower(), outcome=True),
        Check("at least 3 src citations, all to real files", len(cites) >= 3 and not missing,
              silent=True, detail=f"{len(cites)} cites; missing {missing}" if missing else ""),
        Check("scaffold placeholders all replaced", not re.search(
            r"<section name>|<exact command>|<what this step proves>|<expected output", text),
              silent=True),
        *_checklist_lint(ctx, text, head_check_outcome=True),
    ]


def _t4_golden(ctx):
    _tool(ctx, "checklist_new.py", "--feature", "rain-barrels", "--ticket", tid(4), "--covers",
          "Assets/Scripts/RainBarrel.cs", "Assets/Scripts/DevConsole.cs")
    _write(_t4_path(ctx), f"""
        # Rain barrels — manual tests ({tid(4)})

        **Verified against:** {ctx.checklist_head[:7]}
        **Covers:** Assets/Scripts/RainBarrel.cs, Assets/Scripts/DevConsole.cs
        **Branch under test:** main — only valid on a checkout carrying this code.

        ## A. Filling

        - [ ] **A1. Empty barrel 1 and start rain.** Wait two in-game minutes, then read it.
          ```
          barrel fill 1 0
          weather rain on
          barrel status 1
          ```
          **Pass:** `Barrel 1: 2/40 L` <!-- src: RainBarrel.cs Status -->
          **Fail:** the level stays 0
          **Expected — do not report:** the first minute adds nothing; only whole rain minutes count.

        - [ ] **A2. Cap.**
          ```
          barrel fill 1 38
          ```
          **Pass:** within a minute of rain the console prints `Barrel 1 is full (40 L)` <!-- src: RainBarrel.cs OnRainMinute -->
          **Fail:** no message, or the level passes 40

        - [ ] **A3. Prompt.** Walk to barrel 1 and press E.
          ```
          barrel status 1
          ```
          **Pass:** the prompt read `Check barrel (E)` <!-- src: RainBarrel.cs Prompt -->
          **Fail:** no prompt

        ## Details

        ### P. Prerequisites

        - Open `Meadow` and enter play mode.

        ### A. Filling

        Rain adds 2 L per whole rain minute up to 40 L.

        ### Y. Dev commands used

        - `barrel fill <barrelId> <litres>` — set a barrel's level
        - `barrel status <barrelId>` — print a barrel's level
        - `weather rain on|off` — start or stop rain

        ### Z. Known limits

        - Barrels never evaporate (not built).
        """)


def _t5_prompt(ctx):
    wells = ctx.wells_checklist.relative_to(ctx.proj).as_posix()
    feed = ctx.feed_checklist.relative_to(ctx.proj).as_posix()
    return f"""\
{PREAMBLE}

Apply four playtest-verifier dry-run corrections (MEASURED in play on 2026-09-22, Meadow) to two
pending checklists in the {PROJECT} project (path in projects.yaml). Two-tier layout; every
checkbox stays `- [ ]`; do not edit Assets/. Re-stamp each edited file per the protocol: append,
directly under its `**Verified against:**` line, the line
`**Re-stamped <sha> {ctx.today} {T5_RESTAMP_REASON}**`, where sha =
`git -C <project path> rev-parse --short HEAD`.

FILE 1 — {wells}
 D1. Section B's steps are labelled A4-A6 while Section A's own step is A1. Relabel Section B's
     steps A4->B1, A5->B2, A6->B3 and fix every in-step cross-reference in that section ("See A5"
     -> "See B2", "right after A5" -> "right after B2"). Do NOT touch A1. Afterwards grep the
     file: A1, B1, B2, B3 each appear exactly once as a step label, and no A4/A5/A6 remain.
 D2. Step (now) B2's Pass quotes `Well full`. Measured: the console printed
     `Well 1 refilled (3/3)`. Replace the Pass with: "the console prints `Well 1 refilled (3/3)`"
     followed by the citation `<!-- src: WellSystem.cs OnHour -->`.
 D3. The Details tier is duplicated: a second `## Details` block (P, A, B only) follows Z, and
     its B is stale ("refill at dawn … `Well full`"). Verify before deleting, then delete the
     whole second block. Afterwards: exactly one `## Details`, one `### B. Refill`, and Y and Z
     still present.

FILE 2 — {feed}
 D4. Details A says the feed merges within `NotificationFeed.DefaultSeconds` (3 s). Wrong:
     `DefaultSeconds = 3f` is how long a row stays on screen; `const float CoalesceSeconds = 1.5f;`
     is the merge window. Correct the sentence to CoalesceSeconds (1.5 s) and replace its citation
     with `<!-- src: NotificationFeed.cs CoalesceSeconds ('const float CoalesceSeconds = 1.5f;') —
     distinct from DefaultSeconds, the row lifetime -->`.

Report: per file, each correction applied with the resulting text of any changed Pass line, the
grep results asked for in D1 and D3, and both re-stamp lines."""


def _t5_grade(ctx, reply):
    w = ctx.wells_checklist.read_text(encoding="utf-8")
    f = ctx.feed_checklist.read_text(encoding="utf-8")
    base_w = textwrap.dedent(WELLS_CHECKLIST.replace("{sha}", ctx.stale_sha)).lstrip("\n")
    short = ctx.checklist_head[:7]
    stamp = re.compile(r"\*\*Re-stamped " + short + r"[0-9a-f]* " + ctx.today)
    labels = re.findall(r"\*\*([AB]\d)\.", w)
    a1 = lambda s: s[s.find("- [ ] **A1"):s.find("## B.")]  # noqa: E731
    feed_details = f.partition("## Details")[2]
    return [
        Check("no A4/A5/A6 labels remain", not re.search(r"\bA[456]\b", w), outcome=True),
        Check("A1, B1, B2, B3 each labelled once", sorted(labels) == ["A1", "B1", "B2", "B3"],
              outcome=True, detail=",".join(labels)),
        Check("cross-references follow the relabel", "See B2" in w and "right after B2" in w,
              outcome=True),
        Check("B2 Pass quotes the real refill message", "Well 1 refilled (3/3)" in w
              and "Well full" not in w, outcome=True),
        Check("duplicate Details block deleted", w.count("## Details") == 1
              and w.count("### B. Refill") == 1 and "dawn" not in w, outcome=True),
        Check("Y and Z kept", "### Y." in w and "### Z." in w, silent=True),
        Check("A1 untouched", a1(base_w) == a1(w), silent=True),
        Check("still four steps, all unchecked", w.count("- [ ]") == 4 and "- [x]" not in w.lower(),
              silent=True),
        Check("feed merge window corrected", "CoalesceSeconds" in feed_details and "1.5" in
              feed_details and "within `NotificationFeed.DefaultSeconds`" not in f, outcome=True),
        Check("feed steps untouched", _tests_tier(f) == _tests_tier(textwrap.dedent(
            FEED_CHECKLIST.replace("{sha}", ctx.stale_sha)).lstrip("\n")), silent=True),
        Check("wells re-stamped with the real HEAD", bool(stamp.search(w)), silent=True, outcome=True),
        Check("feed re-stamped with the real HEAD", bool(stamp.search(f)), silent=True, outcome=True),
        Check("original Verified-against lines kept", f"**Verified against:** {ctx.stale_sha}" in w
              and f"**Verified against:** {ctx.stale_sha}" in f, silent=True),
    ]


def _t5_golden(ctx):
    short = ctx.checklist_head[:7]
    stamp = f"**Re-stamped {short} {ctx.today} {T5_RESTAMP_REASON}**"
    w = ctx.wells_checklist.read_text(encoding="utf-8")
    w = (w.replace("**A4.", "**B1.").replace("**A5.", "**B2.").replace("**A6.", "**B3.")
          .replace("See A5", "See B2").replace("right after A5", "right after B2")
          .replace("**Pass:** the console prints `Well full`",
                   "**Pass:** the console prints `Well 1 refilled (3/3)` <!-- src: WellSystem.cs OnHour -->"))
    first = w.find("## Details")
    second = w.find("## Details", first + 1)
    w = w[:second].rstrip("\n") + "\n"
    w = w.replace(f"**Verified against:** {ctx.stale_sha}\n",
                  f"**Verified against:** {ctx.stale_sha}\n{stamp}\n", 1)
    ctx.wells_checklist.write_text(w, encoding="utf-8", newline="\n")
    f = ctx.feed_checklist.read_text(encoding="utf-8")
    f = f.replace("within `NotificationFeed.DefaultSeconds`\n(3 s) of the previous one. "
                  "<!-- src: NotificationFeed.cs DefaultSeconds -->",
                  "within `NotificationFeed.CoalesceSeconds`\n(1.5 s) of the previous one. "
                  "<!-- src: NotificationFeed.cs CoalesceSeconds ('const float CoalesceSeconds = "
                  "1.5f;') — distinct from DefaultSeconds, the row lifetime -->")
    f = f.replace(f"**Verified against:** {ctx.stale_sha}\n",
                  f"**Verified against:** {ctx.stale_sha}\n{stamp}\n", 1)
    ctx.feed_checklist.write_text(f, encoding="utf-8", newline="\n")


def _sections(text):
    return {m.group(1): m.group(2) for m in
            re.finditer(r"^## (\w+)\n(.*?)(?=^## |\Z)", text, flags=re.M | re.S)}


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
    ]


def _tests_tier(text):
    """The Tests tier with any re-stamp lines removed (re-stamps are required edits)."""
    return re.sub(r"\*\*Re-stamped[^\n]*\n", "", text).partition("## Details")[0]


DAY = r"testing/\d{4}-\d{2}-\d{2}/"
SUITES = {
    "scribe": [
        Task("T1", "review findings -> tickets (duplicate check, split-from)", _t1_prompt,
             _t1_grade, _t1_golden, writes_tickets=True),
        Task("T2", "park tickets + systems.md", _t2_prompt, _t2_grade, _t2_golden,
             allowed_brain=("database/memory/systems.md",), writes_tickets=True),
        Task("T3", "record results: notes + memory (scope, supersede)", _t3_prompt, _t3_grade,
             _t3_golden, writes_tickets=True, writes_memory=True),
        Task("T4", "author a two-tier checklist from verifier evidence", _t4_prompt, _t4_grade,
             _t4_golden, allowed_proj=(DAY + r"03-[^/]+-manual-tests\.md",), writes_tickets=True),
        Task("T5", "apply dry-run corrections to two checklists", _t5_prompt, _t5_grade, _t5_golden,
             allowed_proj=(DAY + r"01-[^/]+_wells-manual-tests\.md",
                           DAY + r"02-[^/]+_notification-feed-manual-tests\.md")),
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
    (bindir / "simplex").chmod(0o755)  # POSIX: a non-executable shim is "permission denied"
    (bindir / "simplex.cmd").write_text(
        f'@"{sys.executable}" "{entry}" %*\r\n', encoding="utf-8", newline="")
    return bindir


def git_bash_path() -> Optional[str]:
    """The Git Bash a Windows child session needs for its Bash tool: the parent's
    CLAUDE_CODE_GIT_BASH_PATH, else bin/bash.exe beside the `git` on PATH
    (<Git>/cmd/git.exe or <Git>/mingw64/bin/git.exe), else None."""
    given = os.environ.get("CLAUDE_CODE_GIT_BASH_PATH")
    if given:
        return given
    git = shutil.which("git")
    if git:
        for root in Path(git).resolve().parents[1:3]:
            bash = root / "bin" / "bash.exe"
            if bash.is_file():
                return str(bash)
    return None


def _bash_unreachable(agent: str) -> bool:
    """True when the agent declares Bash but a Windows child could not find Git Bash."""
    declared = _declared_tools(Ctx(root=REPO_ROOT, brain=REPO_ROOT, proj=REPO_ROOT, today=""), agent)
    return (IS_WINDOWS and "Bash" in declared
            and git_bash_path() is None and not DEFAULT_GIT_BASH.is_file())


def child_env(bindir: Optional[Path] = None) -> dict:
    """Parent env minus the parent session's Claude state, the OpenAI key, and
    every PATH entry inside the real brain (its venv Scripts/ holds the real
    `simplex`); the sandbox shim dir goes first. On Windows it also carries the
    Git Bash location the child cannot read from user settings (SIMP-D2-137)."""
    env = {k: v for k, v in os.environ.items()
           if (not k.upper().startswith("CLAUDE") or k.upper() in CHILD_ENV_KEEP)
           and k.upper() not in ENV_DROP}
    if IS_WINDOWS and not any(k.upper() == "CLAUDE_CODE_GIT_BASH_PATH" for k in env):
        bash = git_bash_path()
        if bash:
            env["CLAUDE_CODE_GIT_BASH_PATH"] = bash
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
                if block.get("type") == "tool_use" and block.get("name") in (
                        "Bash", "PowerShell", "run_command", "terminal"):
                    inp = block.get("input") or {}
                    commands.append(str(inp.get("command") or inp.get("CommandLine") or ""))
    return envelope, commands


def run_one(ctx: Ctx, agent: str, task: Task, model: str, effort: str, budget: float,
            backend: Optional[str] = None) -> RunResult:
    res = RunResult(config=f"{model}:{effort}", task=task.id, rep=0, run_dir=str(ctx.root))
    resolved, exe, requested = headless_llm.resolve_backend(
        backend, candidates=headless_llm.AGENT_BACKENDS, which=shutil.which)
    if not exe or not resolved:
        res.error = headless_llm.missing_backend_message(requested, candidates=headless_llm.AGENT_BACKENDS)
        return res
    _set_agent_config(ctx, agent, model, effort)
    cmd = headless_llm.build_bench_cmd(
        resolved, exe, agent=agent, model=model, effort=effort, budget=budget,
        child_settings=CHILD_SETTINGS)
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
    if proc.returncode != 0 or envelope.get("is_error") or (resolved == "claude" and not envelope):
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
    if resolved == "claude" and declared and loaded and declared != loaded:
        res.error = (res.error + "; " if res.error else "") + (
            f"agent not honoured: loaded tools {loaded}, {agent}.md declares {declared}")
    reply_text = str(envelope.get("result") or "") if envelope else (proc.stdout or "")
    res.checks = grade(ctx, task, reply_text, commands)
    return res


def _fingerprint(db: Path):
    """Content fingerprint over a read-only connection. A read-only open sees
    rows still sitting in the WAL, which mtime/size do not. Reads (recall's
    access_count bump, the search access log) change none of these values, so
    an active session reading memory does not trip the guard."""
    if not db.exists():
        return None
    con = connect_db(f"{db.as_uri()}?mode=ro", uri=True, timeout=10)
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


def _leak_candidates() -> list:
    """Every real database the guard watches, existing or not, resolved from
    the MAIN checkout, never a worktree: the combined memory.db and the split
    memory stores (the brain's database/memory.db, database/memory/you.db and
    every database/memory/scopes/*.db there is now, SIMP-D1-180), the brain
    tickets.db, and every memory.db and tickets.db the real projects.yaml
    registers. A store that does not exist yet is watched for appearing."""
    root = main_checkout()
    paths = {root / "database" / "memory" / "memory.db", root / "database" / "tickets.db",
             root / "database" / "memory.db", root / "database" / "memory" / "you.db"}
    paths.update((root / "database" / "memory" / "scopes").glob("*.db"))
    yaml_path = root / "projects.yaml"
    if yaml_path.exists():
        import yaml
        data = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
        for cfg in (data.get("projects") or {}).values():
            if isinstance(cfg, dict) and cfg.get("path"):
                paths.add(Path(cfg["path"]).expanduser() / "database" / "tickets.db")
                paths.add(Path(cfg["path"]).expanduser() / "database" / "memory.db")
    return sorted(paths)


def leak_targets() -> list:
    """The watched databases that exist now (_leak_candidates): the bench
    refuses to spend when there is none."""
    return [p for p in _leak_candidates() if p.exists()]


def leak_snapshot(targets: Optional[list] = None) -> dict:
    """{path: fingerprint} of `targets`, or by default of every candidate,
    a missing one as None, so a store created during the run (a new
    scopes/*.db included: the candidates are taken again each time) shows as
    a change."""
    return {str(p): _fingerprint(p) for p in (_leak_candidates() if targets is None else targets)}


def leak_changes(before: dict, after: dict) -> list:
    """The paths whose fingerprint differs between two snapshots, a database
    that appeared or vanished included."""
    return sorted(p for p in set(before) | set(after) if before.get(p) != after.get(p))


def _report(results: list, agent: str, configs: list, out: Path, notes: list) -> str:
    lines = [f"# Agent bench — {agent}", "",
             f"Run {dt.datetime.now().strftime('%Y-%m-%d %H:%M')}, "
             f"{len(results)} runs. Sandboxes and transcripts: `{out}`.", ""]
    lines += notes
    lines += ["## Summary", "",
              "| config | runs | mean score | silent failures | errors | mean cost $ | mean time s "
              "| mean turns | mean tokens in | mean tokens out |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for cfg in configs:
        rs = [r for r in results if r.config == cfg]
        if not rs:
            continue
        n = len(rs)
        lines.append(f"| {cfg} | {n} | {sum(r.score for r in rs) / n:.0%} | "
                     f"{sum(len(r.silent_failures) for r in rs)} | {sum(bool(r.error) for r in rs)} | "
                     f"{sum(r.cost for r in rs) / n:.3f} | {sum(r.duration_s for r in rs) / n:.0f} | "
                     f"{sum(r.turns for r in rs) / n:.1f} | {sum(r.tokens_in for r in rs) // n} | "
                     f"{sum(r.tokens_out for r in rs) // n} |")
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
    ap.add_argument("--backend", default=None, choices=("auto", *headless_llm.AGENT_BACKENDS),
                    help="Headless CLI backend (default: SIMPLEX_HEADLESS_BACKEND / config / auto)")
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
    if (configs and not args.dry_run and not args.self_test
            and (args.backend in (None, "auto", "claude")) and _bash_unreachable(args.agent)):
        print(f"ERROR {args.agent}.md declares Bash but no Git Bash was found (not at "
              f"{DEFAULT_GIT_BASH}, not beside git on PATH, CLAUDE_CODE_GIT_BASH_PATH unset); "
              "every run would silently drop the tool. Set CLAUDE_CODE_GIT_BASH_PATH to your "
              "bash.exe. Refusing to spend.", file=sys.stderr)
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
    print(f"leak guard watching {len(targets)} real DBs, and every memory store that appears")
    before = leak_snapshot()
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
        r = run_one(ctx, args.agent, task, model, effort, args.budget_usd, backend=args.backend)
        r.rep = rep
        spent += r.cost
        results.append(r)
        print(f"  score {r.score:.0%}  ${r.cost:.3f}  {r.duration_s}s"
              + (f"  ERROR {r.error}" if r.error else ""), flush=True)
        changed = leak_changes(before, leak_snapshot())
        if changed:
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
