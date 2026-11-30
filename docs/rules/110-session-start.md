# 110 Session start: onboarding, digest, ref file, drift markers

Rule file 110 of the index in CLAUDE.md. Read it whole before the work it covers.

At the start of every new session (these steps are all of it: no memory or ticket command is
run besides, the digest and per-prompt recall carry both):

**0. Onboarding check:**
   The digest classifies the checkout (`doctor.classify_onboarding`). If `database/config.json`
   is missing or `onboarding_complete` is not `true`:
   - **Fresh clone** (digest line `ONBOARDING INCOMPLETE`): no `projects.yaml` and no recorded
     tickets or memory. Tell the user the checkout is not initialized; when they say
     **"initialize"**, run SETUP.md → *Initialize*: ask machine ID / cron, then run
     `scripts/bootstrap.sh --machine <ID>` (every OS; in Git Bash on Windows), then ask
     them to restart the agent. Create no tickets or memory until it finishes. Empty DB files
     prove nothing: the session hooks create them on first launch (SIMP-L3-002).
   - **Lost config** (digest line `CONFIG LOST`): `projects.yaml` or recorded tickets/memory
     exist. Run `python3 src/utils/agent_skills/init.py --mark-onboarded` and do NOT re-onboard.
   `python3 src/utils/agent_skills/doctor.py` performs this classification plus full health checks.

1. **Session digest** — injected automatically by the `SessionStart` hook (open tickets with
   open bugs by subject, a `## Latest tickets` section (the 5 most recently updated active tickets
   with a one-line brief each, also shown to the user in the terminal), a
   `Considerations: N (placeholder-mobs 4 · placeholder-scene 2)` line —
   open considerations are left out of `Open: N` (SIMP-D2-157) — a `FAST (unchecked): N` line
   when fast builds await hardening (SIMP-D1-208), and open findings, recent
   decisions, active systems, recent git commits; under the Branch line, a `RESUME:` line when
   a hand-over note is waiting, see Delegated Work). The hook keeps it within Claude Code's
   10,000-character limit on hook text: when lists had to be cut, it ends with
   a `(digest shortened to fit …)` line, and `simplex digest` prints all of it (SIMP-D2-176).
   Verify it is present in context; only if it is missing, run it manually:
   ```bash
   python3 src/utils/agent_skills/memory/session_digest.py
   ```

2. **Load project config:**
   The SessionStart hook resolves the active project (this session's project: the local `active_project`
   setting at a fresh start, the tab's own project after a `/clear` or a compaction (SIMP-D2-211), shown as a
   `Project:` line under the digest's Branch line; otherwise the `projects.yaml` entry whose
   `branch:` matches the current simplex_mind git branch) and injects `<path>/<ref_file>` verbatim into the
   digest under a `[ref-file: <path> injected — N lines]` marker (SIMP-D2-062). Follow those
   project-specific instructions for the remainder of the session. Claude Code passes at most
   10,000 characters of hook text, so when the ref file does not fit, the digest says
   `[ref-file: <path> — N lines, not injected: …]` near its top instead: Read that whole file at
   once, before anything else; the protocol gate repeats the demand (`[ref-file-unread: …]`) on
   every prompt until the read is recorded, and again after a compaction (SIMP-D2-176). Only if
   the marker is absent (or says MISSING), read `projects.yaml` and `<path>/<ref_file>` yourself
   and run `doctor.py`.
   The injected copy is a session-start snapshot; the protocol gate demands a re-read if the file
   changes mid-session, and prints `[branch-drift: …]` on every prompt if the checkout branch
   changes (SIMP-D2-061 — branch switches are session boundaries), or
   `[setting-drift: this tab moves to <Y> at /clear]` while `simplex project use` run in this tab waits for
   its `/clear` (SIMP-D2-211; a switch made in another tab or terminal says nothing here).
   **On `master` or `develop` with no setting:** no project is active — report that and proceed with simplex_mind brain tools only (SIMP tickets).

3. **Greet the user — the first reply of every session:**
   Open the first reply with the digest's `## Latest tickets` section in plain words, like a
   secretary at the start of the day: the 5 most recently updated active tickets, one line each on
   where it stands, how many wait on the user's confirmation, and the RESUME line when there is
   one; then which project is active (or that none is). This holds when the first message is a
   task: the greeting comes first, in two to eight lines under a **Latest:** heading, then the
   task. Name a critical ticket from the Tickets section when there is one. The terminal shows
   the same greeting at session start (the hook's visible message, SIMP-D1-217).

**Context-injection design law (prompt cache — SIMP-D2-036):** session-start context — this
file, the SessionStart digest — must stay byte-stable for the whole session; never mutate it
mid-session. Anything dynamic (protocol-gate demands, memory recall) rides per-prompt
injection instead. Mutating the stable tier mid-session invalidates the prompt cache and
silently multiplies token cost. Future features must not break this split.
