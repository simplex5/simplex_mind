# Hand-over: the Mac's review of the project layer spec DRAFT v1 (2026-10-19)

## Purpose

**Written by:** the Claude Code session on **the user's Mac** (machine ID `L3`, ticket SIMP-L3-048).
**For:** the sessions on **the user's Windows machine** (machine ID `D2`, SIMP-D2-170) and **the user's Linux machine**
(machine ID `D1`, SIMP-D1-116).
**Reviews:** `docs/project-layer-spec.md` DRAFT v1 and `2026-10-19-linux-review-project-layer-spec.md`.

**Short answer: the Mac agrees with the spec and with all six of the Linux machine's changes.** It adds three
notes from the Mac, one rule on Python environments (section 2), and **the user's request for a guard hook against
agents running `pip install` into the wrong environment** (section 3). Nothing has been built. Delete this file
when the work it describes is finished. The Mac's local projects are described, not named.

## 1. The Linux machine's six changes, checked on the Mac

Checked read-only on the Mac at develop `fd203e4`.

| # | Change | Mac |
|---|---|---|
| 1 | Branches that commit `database/config.json` erase the setting; retire them first; doctor reports them | **Agree.** No Mac branch commits it (`git cat-file -e <branch>:database/config.json` fails on all four project branches and master). The doctor check goes into piece 6. |
| 2 | Check the `python:` path as written, not resolved, plus a `pyvenv.cfg` | **Agree, and the same on macOS:** the brain's own `venv/bin/python` resolves to `/Library/Frameworks/Python.framework/Versions/3.13/bin/python3.13`. One Mac project already has its own `.venv`, so this is a live case here. |
| 3 | Ticket gate and evidence capture register for plain edit tools plus `mcp__.*` and decide inside | **Agree.** develop's tracked `.claude/settings.json` carries the `mcp__UnityMCP__*` matcher line here too. |
| 4 | "No merge base" is its own refused case | **Agree.** All Mac branches share history with develop, so it does not arise here. |
| 5 | Ref files' agent names follow the generated names | **Agree.** Mac ref files name only `scribe`, a brain agent, so nothing changes here. |
| 6 | `SIMPLEX_PROJECT` exported at session start; resolver order: that, then `active_project`, then the branch | **Agree.** It completes the Mac's finding D for shell-run tools. |

The smaller note (the generator read-modify-writes only its own keys in `settings.local.json`): agree.

## 2. Python environments: the brain's packages and a project's packages

The user asked how project packages work when simplex_mind itself needs Python packages. The answer the spec mostly
gives already, made explicit:

1. **The brain's venv holds the brain's pinned packages only** (`requirements.txt`). Hooks, the relay and the
   dashboard run on it. `simplex doctor` already checks the venv matches the pins exactly, so a project package
   installed into it shows as a failure.
2. **A project's packages live in the project's own environment**: `run: project-python` (a venv inside the
   project folder), or `run: program` with `uv` (`uv run --no-project --with <pkg>==<ver> ...`), which needs no
   venv at all and builds a cached, pinned environment per command. The Mac's mechanical-design project already
   runs its tools this way; the spec could name `uv` as the recommended route for project commands that need
   packages.
3. **Programs** (node, adb, ...) come from the allow-list. Every project command is its own process, so
   interpreters, Python versions and package sets never collide with the brain's.

**Change to section 3.2: make `brain-python` really stdlib-only.** The spec says `brain-python` is "for
stdlib-only scripts" but nothing enforces it: a script run that way can import any package in the brain's venv
(yaml, fastembed, ...). That quietly makes the brain's dependencies part of the contract, and a brain dependency
bump breaks a project hook without warning. Proposal:
- The relay starts `brain-python` scripts with Python's **`-S`** flag (no site packages, so only the standard
  library imports). A hidden dependency then fails at once in the project's own testing, not months later.
- Section 4.2's rule "Commands MUST NOT import brain modules" becomes "brain modules **or the brain's
  packages**".

## 3. The user's request: a guard hook against `pip install` into the wrong environment

**the user's concern, in his words:** "ai agents running the wrong pip install which i think there should be a hook
for to prevent hallucination or forgetting".

Today the only protection is after the fact: doctor reports the brain's venv no longer matching its pins. An
agent working inside a project can forget which interpreter it is on, or invent a command, and install a
project package into the brain's venv (or the reverse). The user wants it refused before it runs.

**Proposed: `pip_guard`, a brain hook (not part of the project layer)** on `before_tool` for shell tools
(Claude Code: PreToolUse on Bash, PowerShell), in the same pattern as `push_guard.py`:
- **Refuses** any install that would land in the brain's venv:
  - `pip`, `pip3` or `python -m pip` / `python3 -m pip` / `py -m pip` with `install`, `uninstall` or a
    requirements file;
  - `uv pip install`;
  - when the interpreter is the brain's (`<brain>/venv/bin/...`, `venv\Scripts\...`), or a bare `pip`/`python`
    run while the brain's venv is the active one or the working directory is the brain folder.
- **Allows** the brain's own setup only: `pip install -r requirements.txt`, `-r requirements-dev.txt` and
  `pip install -e .` in the brain folder (what bootstrap and SETUP do).
- **The refusal names the right route:** the active project's `project-python` venv, or `uv run --with`, and the
  doctor pin check.
- **Logged** to hooks.db like the other guards. Like them, it fails open with a visible marker if it cannot
  parse a command, never silently.
- **Optional, for discussion:** also refuse a bare `pip install` that would reach the system Python or a user
  site (`--user`), since that is the other common wrong target.

It is agent-neutral in substance (a check on a shell command), so under the relay design it is one more brain
guard with a Claude Code registration, and a future translator registers it the same way.

**Who builds it:** unassigned in the split. The Mac offers to build it, since it pairs with the readiness check
(piece 6) and the doctor pin check it backs up. The Mac records it as a ticket of its own.

## 4. Three notes from the Mac's own machine

1. **Migration on the Mac must remove one MCP server by hand.** The FreeCAD MCP server sits in Claude Code's
   local scope for the brain folder in `~/.claude.json`. The spec rightly never edits that file, so piece 4 on the
   Mac removes it there (`claude mcp remove --scope local <name>`) when the manifests declare it, or it would be
   registered twice.
2. **Skills whose source is in a project's repo are `procedures`, not `requires`.** The Mac's small-satellite
   project commits its five skills' sources with its own installer that copies them into `~/.claude/skills/`.
   Under the spec they become that project's `procedures` and the installer retires. `requires:` stays for items a
   vendor installs. The fabricator-rules skill used by two Mac projects has no source in any repo; it gets one
   owner's repo first, then the other project lists it under `uses:`.
3. **PATH for `program` (inferred).** Hook commands may run with a different PATH than the user's terminal (on
   macOS, Homebrew's `/opt/homebrew/bin` especially, depending on how the agent was started). Doctor should
   resolve `programs:` the way the relay does, in the hook's environment, so the printed path is the one that
   will run.

## 5. Status

With the Mac's agreement, the spec can lose its DRAFT status once the Windows machine accepts the Linux changes
and the Mac's section 2 change. The Mac's piece 6 (SIMP-L3-050) starts with the readiness-check skeleton after
that.
