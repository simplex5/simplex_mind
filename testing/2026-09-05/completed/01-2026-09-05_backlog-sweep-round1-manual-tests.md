# What I need from you after the 2026-09-05 backlog sweep

This is a one-off report for you to read and act on. It is not something I will re-read
for state; the state lives in the ticket database. Everything below is safe to run.
Nothing here deletes data, pushes anything, or changes a file you care about.

**Before you start: the `simplex` command lives inside the repo's venv, not on your PATH.**
That is why a bare `simplex` in Git Bash says `command not found`. Activate the venv once per
terminal window, then every `simplex ...` line below works as written:

```
cd /h/projects/simplex_mind
source venv/Scripts/activate        # Git Bash (MINGW64)
```
In PowerShell the equivalent is `venv\Scripts\Activate.ps1`. You will see `(venv)` at the
start of the prompt when it worked. The `py ...` commands need no activation.

If you would rather run a command inside this Claude session with the `!` prefix, the venv is
not active there either, so spell out the path: `! venv/Scripts/simplex.exe digest`.

## Review round 1 — responses to your annotations (2026-09-05 evening)

**Item 1 (digest count) — your `Open: 50` is expected, and my instructions were wrong.**
Switching to the animal-town branch also switches the CODE that runs: the digest fix exists only
on `develop` so far, and the animal-town branch still carries the old digest. Your screenshot
proves it: no `Pending checklists:` line and no `[ref-file: ...]` block either, both of which
are develop-only. Your `211 of 211 ticket(s) shown` output confirms the real total. Nothing to
do now; this check moves to right after the develop -> master -> animal-town merge (item 4),
where `simplex digest` on animal-town must say `Open: 211` (or the count on that day).
SIMP-D2-058 stays at pending_user_verification until then.

**Item 2 (commit tool) — both steps passed.** Screenshot 3 shows `'.claude/agents/'` and
`'.claude/skills/'` in the list. Screenshot 4 shows the new line
`[git_commit] NOT staged (untracked ...): probe_050.txt`, which is the fix working. The
confusing part is the `Commit failed: ... nothing added to commit but untracked files present`
line after it: git words the clean-tree message differently when untracked files exist, and the
tool only recognised the other wording. Cosmetic, filed as SIMP-D2-081. If you agree it passed,
say so and I close SIMP-D2-050.

**Item 3 (distiller) — the failure was real and is now fixed; retest after 10pm.** Two causes,
both measured: `--bare` mode skips the login state, so every headless call said `Not logged in`;
and tonight your account is at its session limit (`resets 10pm America/New_York`), which is why
even a logged-in call returns `api_error`. Fixed on develop (SIMP-D2-082): no more `--bare`, and
the real error message is printed instead of a JSON fragment. Steps 3.3 and 3.4 behaved
correctly given nothing was queued. **Redo item 3 from step 2 after 10pm.**

**Item 3, step 5 (where the session id comes from) — clearer version.** The `DISTILLED` line
from step 2 starts with the session id, for example `DISTILLED be8692a6-ce7 [develop] ...`.
The first 8 characters (`be8692a6`) are enough. Run:
```
py src/utils/agent_skills/conversation/conversation_read.py --action get-session --session-id be8692a6
```
replacing `be8692a6` with the characters from your own DISTILLED line. **Pass:** the top block
contains a line `Summary (distiller):` followed by a paragraph, then `## Outline — N user
prompt(s) ...`. **Fail:** no `Summary` line, or `Session not found`.

---

There are four items. The first two take about two minutes each. The third spends a small
amount of model tokens and needs you watching. The fourth is for later.

---

## 1. Confirm the digest ticket count is right (SIMP-D2-058)

**What this is.** The session digest used to say `Open: 50` for animal-town when the real
count was over 200, because it counted the rows it printed instead of asking the database
for the total. I fixed it, but the ticket is a bug you reported, so only you can close it.

**Why you have to switch branches.** The digest counts tickets for whichever project is
active, and the active project is chosen by the simplex_mind git branch. Animal-town is the
only project with more than 50 open tickets, so the bug can only be seen there.

### Steps

1. Switch to the animal-town branch:
   ```
   simplex project use animal-town
   ```
   Success looks like: `OK active project: animal-town (branch animal-town)`.
   Failure looks like a git error about local changes. If that happens, stop and tell me.

2. Run the digest:
   ```
   simplex digest
   ```
   Look at the line starting with `Open:` near the top.
   - **Pass:** it shows a number over 200 (it was 211 when I checked). You will also see a
     `Pending checklists:` line and, at the very bottom, a large block starting with
     `[ref-file: H:/projects/PROJECT_ANIMAL_TOWN/CLAUDE.md.ref injected` followed by the
     whole ref file. Both are new and expected.
   - **Fail:** it shows `Open: 50` or `Open: UNAVAILABLE`.

3. Optional cross-check that the number is the real total:
   ```
   simplex ticket list --status open --limit 0 --target animal-town
   ```
   The last line says `N of N ticket(s) shown`. N should match the digest's `Open:` number.

4. Switch back:
   ```
   git checkout develop
   ```

5. Tell me the result in your own words, for example "digest shows 211 on animal-town".
   I will close SIMP-D2-058 quoting exactly what you said. If it failed, tell me what the
   line said instead and I will reopen the fix.

---

## 2. Confirm the commit tool fix (SIMP-D2-050)

**What this is.** The brain's own commit tool, `git_commit.py`, only stages files under a
fixed list of framework paths. `.claude/agents/` was missing from that list, so agent
definition edits were refused, and untracked files were never mentioned, so a commit
message could claim content the commit did not contain. Both are fixed. The closure guard
parked this ticket for your confirmation because it is a bug with no recorded origin, which
the guard treats as user-reported.

### Steps (no commit is created)

1. Check that the allowlist now contains the agents and skills folders:
   ```
   py -c "import sys; sys.path.insert(0,'src/utils/agent_skills'); import git_commit; print(git_commit.FRAMEWORK_DIRS)"
   ```
   **Pass:** the printed list contains `'.claude/agents/'` and `'.claude/skills/'`.

2. Check that untracked files are now announced before a commit. Create a throwaway file and
   run the commit tool. Nothing else is modified, so the tool will find nothing to commit:
   ```
   echo probe > probe_050.txt
   py src/utils/agent_skills/git_commit.py commit -m "probe"
   ```
   **Pass:** the output contains
   `[git_commit] NOT staged (untracked — add a framework path or use --paths):` followed by
   `probe_050.txt`, and then `Nothing to commit — working tree clean`.
   **Fail:** `probe_050.txt` is not mentioned at all.

3. Remove the throwaway file:
   ```
   del probe_050.txt
   ```
   (In Git Bash or the `!` prompt use `rm probe_050.txt`.)

4. Tell me the result, for example "git_commit lists untracked files and has .claude/agents".
   I will close SIMP-D2-050 with your words.

---

## 3. First real run of the memory distiller (SIMP-D2-046)

**What this is.** `simplex distill` reads one finished conversation from the history
database, sends it to a headless Claude run, and gets back two things: a short prose summary
of the session, and a list of memory *candidates*. The summary is saved onto the session so
future `get-session` calls show it at the top instead of the whole transcript. The
candidates go into a waiting list. **Nothing is written to memory.db until you approve each
candidate.** It never runs on its own; only when you run it.

**What it costs.** One model call per session, using `claude-sonnet-5` by default. A typical
session is 10k to 60k characters of transcript, roughly 3k to 15k input tokens plus a short
reply. Start with one session.

### Steps

1. See what it would pick, without calling the model:
   ```
   simplex distill --dry-run --limit 2
   ```
   **Pass:** two lines starting `DRY RUN <session id> [branch] ...: N transcript chars,
   model claude-sonnet-5 — nothing called`. If it says `No undistilled sessions match`, every
   quiet session is already done; skip to step 5.

2. Distil one session for real:
   ```
   simplex distill --limit 1
   ```
   This takes 20 to 90 seconds.
   **Pass:** a line `DISTILLED <id> ...: summary N chars, K candidate(s) queued`, then one
   line per candidate showing an 8-character id, its type, importance, scope, and the text.
   Some may say `(near-duplicate of #123)`; that means memory.db already holds something
   similar, so you will probably reject those.
   **Fail:** a line starting `ERROR <id>: ...`. Common causes: the `claude` command is not on
   PATH, or the model returned no JSON. The session is left undistilled and nothing is
   saved. Paste the error to me.

3. Read the candidates:
   ```
   simplex distill --review
   ```
   Each entry shows `<id>  [type imp N scope <project>]` and the proposed fact underneath.
   Judge each one by the rule we use for memory: is it a durable, declarative fact that would
   save future steering? Reject anything that is an instruction, a status update, a commit
   reference, or already known.

4. Approve and reject by id. Both lists can go in one command:
   ```
   simplex distill --approve a1b2c3d4 --reject e5f6a7b8 c9d0e1f2
   ```
   **Pass:** one `APPROVE <id> -> memory #N` line per approval and `REJECT <id>` per
   rejection. Approved entries land in memory.db with `provenance=distiller` and the scope
   of the project the session ran on. If any id is wrong or appears in both lists, nothing
   is applied and the command tells you why.

5. Check the summary landed. Take the session id from step 2 (the first 8 characters are
   enough) and run:
   ```
   py src/utils/agent_skills/conversation/conversation_read.py --action get-session --session-id <id>
   ```
   **Pass:** the header block now includes `Summary (distiller):` followed by the prose,
   then the outline of your prompts.

6. Tell me how the candidates looked. If most were junk, I tune the prompt rules before we
   run it on more sessions. If they were good, the next decision is whether it stays manual
   or gets a weekly schedule.

The session digest and the protocol gate will remind you while candidates are waiting, with
the line `PENDING MEMORY CANDIDATES: N`.

---

## 4. Later: merging develop into master

**What this is.** All 29 commits from today sit on `develop`, which is the soak branch.
Master is what a fresh machine clones, so it only receives develop once the changes have
proven themselves in daily use. Last time we waited about a week.

### When you are ready, just say so

Tell me "merge develop to master". I will:

1. Run the test suite and doctor one more time.
2. Merge develop into master and push both branches (these are the only two branches that
   ever go online).
3. Ask you which project branches should receive the update. This question is mandatory
   and I will not merge into any project branch without your answer. Candidates today are
   `animal-town`, `gta4-debug`, `dlss5`, and `florida-property-tax`.

Nothing in the new code needs a manual migration step on other machines except one: after
pulling, run `py src/utils/agent_skills/conversation/conversation_ingest.py --rebuild-headers`
once so older sessions get their header and keyword list. I already did this on D2.

---

## Things you do not need to do anything about

- **Doctor shows one warning**: 4 degraded hook events from earlier today, before the
  ticket-gate fix landed. They age out of the 7-day window on their own.
- **New hooks are live** in this checkout: `evidence_capture` (records edits and test runs)
  and `verification_stop` (prints `[verify-gate: ...]` at the end of a response when code was
  edited and no test run passed since). Both only print; neither blocks anything.
- **Branch drift**: if you switch simplex_mind branches while a session is open, every prompt
  will now show `[branch-drift: session started on X, now on Y]` until you switch back or
  start a new session. That is intended.
- **Local config**: I added `completed_subdir: completed,complete,archive` to the animal-town
  entry in `projects.yaml` so the new checklist audit skips your old done-folders. It is your
  local file, so change it if you prefer a different layout.
- **Open tickets kept by your choice**: 018, 028, 045, 060, 064, 065, and the new
  SIMP-D2-078 (session-recall hook).
