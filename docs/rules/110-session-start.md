# 110 Session start: onboarding, digest, ref file, drift markers

Rule file 110 of the index in AGENTS.md / CLAUDE.md. Read it whole before the work it covers. The
Session Start Protocol holds the normal start; this file holds the cases that break it.

## Onboarding

The digest sorts the checkout (`doctor.classify_onboarding`) when `database/config.json` is missing or
its `onboarding_complete` is not `true`. `python3 src/utils/agent_skills/doctor.py` runs the same
check with the full health checks.

- **`ONBOARDING INCOMPLETE`** (a fresh clone: no `projects.yaml`, no recorded tickets or memory): tell
  the user the checkout is not initialized. When they say "initialize", follow SETUP.md, Initialize:
  ask the machine id and whether to install the scheduled jobs, run
  `scripts/bootstrap.sh --machine <ID>` (every OS; in Git Bash on Windows), then ask them to restart the
  agent. Create no ticket and no memory until it has finished. Empty database files prove nothing: the
  session hooks create them at first launch.
- **`CONFIG LOST`** (`projects.yaml` or recorded tickets or memories exist): run
  `python3 src/utils/agent_skills/init.py --mark-onboarded`. Do not onboard again.

## The digest

- The SessionStart hook injects it. It holds: the branch, a `RESUME:` line when a hand-over note
  waits, the active project's `Project:` line, the 5 latest tickets, open tickets and open bugs by
  subject, a `Considerations:` line (left out of `Open: N`), a `FAST (unchecked):` line, open findings,
  tickets awaiting the user, recent decisions, active systems and recent commits.
- It fits the 10,000-character hook output limit. When lists were cut it ends with
  `(digest shortened to fit …)`; `simplex digest` prints all of it.
- Missing from context: run `python3 src/utils/agent_skills/memory/session_digest.py` (`simplex digest`).

## The ref file

- The hook finds the session's project: the `active_project` setting at a fresh start, the tab's own
  project after a `/clear` or a compaction (for Antigravity CLI tabs, `agy_tab` in `database/hooks.db`
  persists the tab's active project across `/clear` and `/resume`), else the `projects.yaml` entry
  whose `branch:` matches the brain's branch. It injects `<path>/<ref_file>` whole under
  `[ref-file: <path> injected — N lines]`.
- On Antigravity CLI **root** `SessionStart`, `antigravity_hooks.py` passes `--agy-inline-ref` and
  emits two `injectSteps` entries when the formatted ref section is `<= 46,080` UTF-8 bytes: Step 1
  is the static ref file (`refContext`, placed first for prefix caching across `/clear`) and Step 2
  is the dynamic digest (`additionalContext`, shortened independently within the 9,500-unit budget
  without ever dropping the ref file). Above `46,080` UTF-8 bytes it falls back to `read_file`
  (`mode="read"`, reporting the `46,080-byte Antigravity inline limit`). Delegated Antigravity
  subagents, Claude Code, and Hermes stay on the single-step `9,500`-unit hook path.
- **`[ref-file: <path> — N lines, not injected: …]`** near the top: the file did not fit. Read that
  whole file at once, before anything else. Until the read is recorded, every prompt repeats
  `[ref-file-unread: …]`, and again after a compaction.
- **The marker is absent, or says MISSING:** read `projects.yaml` and `<path>/<ref_file>` yourself and
  run `doctor.py`.
- The injected copy is the file as it was at session start. When the file changes mid-session the
  protocol gate asks for a re-read.
- On `master` or `develop` with no setting, no project is active: say so, then use brain tools and
  SIMP tickets only.

## Drift markers

- **`[branch-drift: …]`**, on every prompt: the brain checkout changed branch mid-session. A branch
  switch is a session boundary: tell the user, and start a new session as the marker says.
- **`[setting-drift: this tab moves to <Y> at /clear]`**: `simplex project use` ran in this tab and waits
  for the tab's `/clear`. A switch made in another tab or terminal shows nothing here.

## Session-start context does not change

This file, AGENTS.md, CLAUDE.md and the digest stay byte-identical all session: changing them mid-session breaks
the prompt cache and multiplies token cost. Anything dynamic goes into per-prompt injection. A new
feature keeps this split.
