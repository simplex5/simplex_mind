> Marked by Claude at the user's request on 2026-11-30 ("can you do it" while away from the computer); the user closed it with "a". Every step was run by the agent; the evidence is in the checklist runner.

# File sweep — manual tests (SIMP-D2-233)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-11-30_file-sweep-manual-tests_reviewed.md`. Ticket SIMP-D2-233 closes only on your marks.

**Verified against:** 45423afad3724b9ca5fa2e9de5716cf6bf631850
**Covers:** src/utils/agent_skills/file_sweep.py, src/utils/agent_skills/git_commit.py, src/utils/agent_skills/doctor.py, src/utils/agent_skills/memory/protocol_gate.py, src/utils/agent_skills/memory/session_digest.py, src/utils/agent_skills/memory/memory_sweep.py, database/file_keep.json, docs/rules/640-file-sweep.md
**Branch under test:** feature/SIMP-D2-233-file-sweep — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

What you are checking: a scan finds the files nothing uses; such a file leaves the repo only by moving to
`H:/projects/simplex_archive` (never deleted, never git, never uploaded); a commit that adds a file nothing
uses is refused; and the weekly sweep brings unused files to you as a table to decide.

## Prerequisites

- [x] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`.
- [x] `git branch --show-current` prints `feature/SIMP-D2-233-file-sweep`.
- [x] `git pull` is not needed: this branch is only on this machine.

---

## A. The cleanup that already ran (read-only)

- [x] **A1. The archive exists outside the repo, is not a git repository, and lists AGENT_PROTOCOL.md.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      git -C /h/projects/simplex_archive status 2>&1 | head -1; grep -c "AGENT_PROTOCOL.md" /h/projects/simplex_archive/INDEX.md
      ```
      Pass: the first line starts `fatal: not a git repository`, and the count is `1` or more.
      Fail: `On branch ...` (the archive is a repository), or `0` / `No such file or directory`.

- [x] **A2. AGENT_PROTOCOL.md is gone from the repo and its copy can still be read in the archive.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      ls AGENT_PROTOCOL.md 2>&1 | head -1; head -1 /h/projects/simplex_archive/2026-11-30/AGENT_PROTOCOL.md
      ```
      Pass: `ls: cannot access 'AGENT_PROTOCOL.md': No such file or directory`, then the file's first line (a `#` heading).
      Fail: `AGENT_PROTOCOL.md` is listed, or the archive copy is missing.

- [x] **A3. The scan finds nothing unused left in the repo.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      simplex files scan
      ```
      Pass: `No candidates: every file is reached or kept.` <!-- src: file_sweep.py _print_scan -->
      Fail: any line starting with a rule name (`unreached`, `doc-only`, `test-only`, ...). Paste them.

- [x] **A4. Doctor shows the file sweep.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      simplex doctor | grep "file sweep"
      ```
      Pass: a line `[ OK ] file sweep: last run 2026-11-30: ...` (the date of the last run). <!-- src: doctor.py check_file_sweep -->
      Fail: `[WARN]` or `[FAIL]` on that line, or no line.

## B. The commit gate and the archive mover (in a throwaway copy, so nothing real changes)

- [x] **B1. A commit that adds a file nothing uses is refused.**
      ```
      D=/h/projects/simplex_sweep_check; rm -rf "${D:?}"; mkdir -p "$D" && git clone -q --branch feature/SIMP-D2-233-file-sweep /h/projects/simplex_mind "$D/brain" && cd "$D/brain" && echo "a note nothing links" > docs/sweep-note.md
      /h/projects/simplex_mind/venv/Scripts/python.exe src/utils/agent_skills/git_commit.py commit --paths docs/sweep-note.md -m "test: unlinked note"; git -C "$D/brain" log --oneline -1
      ```
      Pass: a line `REFUSED docs/sweep-note.md: unreached - ...`, then the two ways out
      (`A file the commit adds must be used or kept. Either add a keep entry ... or make something use it ...`),
      and the last line is still the branch's own top commit (`45423af fix: file sweep final review round 1 ...` or later), not `test: unlinked note`. <!-- src: git_commit.py FILE_GATE_EXITS, _file_gate_hits -->
      Fail: `Committed: ... test: unlinked note`.

- [x] **B2. The same file goes in once something uses it (a link from README).**
      ```
      D=/h/projects/simplex_sweep_check; cd "$D/brain" && echo "- [Sweep note](docs/sweep-note.md)" >> README.md
      /h/projects/simplex_mind/venv/Scripts/python.exe src/utils/agent_skills/git_commit.py commit --paths docs/sweep-note.md README.md -m "test: linked note" | grep -E "Committed|REFUSED"
      ```
      Pass: `[git_commit] Committed: [feature/SIMP-D2-233-file-sweep ...] test: linked note`.
      Fail: a `REFUSED` line.

- [x] **B3. Archiving moves the file out and keeps a verified copy; nothing is deleted.**
      ```
      D=/h/projects/simplex_sweep_check; cd "$D/brain"
      /h/projects/simplex_mind/venv/Scripts/python.exe src/utils/agent_skills/file_sweep.py archive docs/sweep-note.md --reason "checklist test"; cat "$D"/simplex_archive/*/docs/sweep-note.md; git -C "$D/brain" status --short
      ```
      Pass: `ARCHIVED docs/sweep-note.md -> ... (1 file(s), removal staged)`, then `  still named in README.md:...`
      (the link B2 added), then the note's text `a note nothing links`, then `D  docs/sweep-note.md`. <!-- src: file_sweep.py archive_paths -->
      Fail: `ERROR ...`, or the copy is missing while the file is gone.

- [x] **B4. Clean up the throwaway copy.**
      ```
      D=/h/projects/simplex_sweep_check; cd /h/projects && rm -rf "${D:?}"; ls "$D" 2>&1 | head -1
      ```
      Pass: `ls: cannot access '/h/projects/simplex_sweep_check': No such file or directory`.

## C. The weekly sweep reaches you (live, in this checkout)

- [x] **C1. The sweep queues an old, unused scratch file.** Run this in your terminal even when the runner
      shows the agent's mark: the agent ran it in a copy, and C2 needs the file and the queue in your checkout.
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && echo "scratch" > sweep-test.txt && touch -d "20 days ago" sweep-test.txt
      simplex files sweep | grep -E "QUEUE|candidate"
      ```
      Pass: a line `QUEUE F<number> untracked-old: sweep-test.txt — untracked file, newest change ... (20 days ago)`,
      then the summary line. Write the id here: ____ <!-- src: file_sweep.py main, untracked-old rule -->
      Fail: no `QUEUE` line for `sweep-test.txt`.

- [x] **C2. A new Claude session puts it to you as a table.** In Claude Code, type `/clear`, then any short
      message (for example `hi`).
      Pass: Claude's reply shows a table titled `FILE PROPOSAL — 1 candidate (sweep 2026-11-30)` (or the day you
      ran C1; Claude writes the title, so `1 candidates` is fine too) with a row for `sweep-test.txt`, rule `untracked-old`, rec `archive`, and a `Run:` line. <!-- src: docs/rules/640-file-sweep.md, protocol_gate.py check_file_sweep -->
      Fail: no table, or the table is in prose without the `Run:` line.

- [x] **C3. Your answer moves the file to the archive.** Reply to that table with `archive it`.
      Then, in Git Bash:
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      ls sweep-test.txt 2>&1 | head -1; ls /h/projects/simplex_archive/*/sweep-test.txt
      ```
      Pass: Claude printed `ARCHIVE F<number> sweep-test.txt (untracked-old)`; here, the first line is
      `ls: cannot access 'sweep-test.txt': No such file or directory` and the second shows the file in the archive.
      Fail: the file is still in the repo, or missing from the archive.

---

## Known limits

- Accepted limit (SIMP-D2-233 F10): Screen: git_commit.py commit. Where: the file gate. When it happens: (a) commit --paths new.md while the README line linking it is left unstaged; (b) a docs-only commit removes a doc's last link. The problem: the gate reads the working tree, not the index, and adds-only; docs-only commits inherit CI, so the orphan lands with no decision in that change. Caught by the next code CI run or the weekly sweep. How sure: final review, from the code. — An orphan made by a partial --paths commit or by a docs-only commit that removes a doc's last link is caught at the next code CI run or the weekly sweep, not in that change.
- The Sunday 04:30 run of the weekly task is not checked here: C1 runs the same sweep by hand. After the merge, `simplex doctor` shows the file sweep's last-run date, which moves each Sunday.
- Not tested on macOS or Linux: the sweep through cron, and the `.DS_Store` ignore rule on the Mac. A checklist made on that machine covers them.
- Other machines lose the archived files from their checkouts on their next pull of develop; their copies are in git history and in this machine's archive only.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` on PATH for this terminal window |
| `simplex files scan` | Lists files nothing uses; writes nothing |
| `simplex files sweep` | Queues unused files for your decision (local state file only) |
| `simplex files review` / `resolve` / `archive` | Show the queue / settle it / move files to the archive (rule 640) |
| `simplex doctor` | Health check, with the file sweep line |
| `git_commit.py commit --paths ...` | The brain's commit tool, with the file gate (B uses the throwaway copy's own) |
| `file_sweep.py archive ...` | The archive mover, run on the throwaway copy |

Nothing here spends money or pushes. Section C moves one test file you made into the archive.
