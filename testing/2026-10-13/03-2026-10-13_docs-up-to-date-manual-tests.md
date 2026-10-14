# Documents up to date with the code

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `03-2026-10-13_docs-up-to-date-manual-tests_reviewed.md`. Ticket SIMP-D1-082 closes only on your marks.

**Verified against:** d9aef96fcaeaf43dacda10b6e838fceacce93d8d
**Covers:** CLAUDE.md, AGENTS.md, AGENT_PROTOCOL.md, README.md, HUMAN_INSTRUCTIONS.md, SETUP.md, SETUP-WINDOWS.md, PRIVACY.md, database/ARCHITECTURE.md, database/memory/systems.md, src/utils/agent_skills/manifest.md
**Branch under test:** develop. This check is only valid on a checkout that carries commit
`d9aef96` (a different branch carries different documents).

## What changed

Eleven documents were brought up to date with the brain's code (your word of 2026-10-13:
"switch to develop for simplex_mind and work on 082"). Three read-only audits held every claim
of the eleven documents against the code at `13f981e`, a scribe applied their items, and a
reviewer read the result. The review found one serious gap, which two fix rounds closed: the
documents asked you to run `simplex history ingest --force` once, but only three of them said
that it brings back sessions you removed with `simplex history purge`. Now all ten that ask
for it say so. Commit `d9aef96`: 11 files, 280 lines added, 115 removed.

The new things the documents now describe: the delegated-work protocol and where it lives,
the agent guard, the scratch folder `~/.simplex-work`, the agent launch log, the token measure
(`simplex cost`, `simplex agents`), ticket findings and merge, the `consideration` type, the
statusline, doctor's 19 checks and its third warning. `PRIVACY.md` now names every place data
is kept, including the launch log, the scratch folder and the statusline's call to
api.anthropic.com with your OAuth token.

## How this round works

One plain terminal in the repo. Every step is a command to paste there, or a passage to read.
About 15 minutes. Spend: none. Nothing is written, committed or pushed.

Section A proves the commit and the suite. Section B holds what the documents say against the
running system. Section C is for reading: does the new text read clearly to you. Section D
asks you to confirm six choices I made without asking you.

## Prerequisites

- [ ] **P1. A terminal in the repo with the venv active** (prompt starts with `(venv)`):
      ```
      cd /home/simplex/projects/simplex_mind
      source venv/bin/activate
      ```
      Inside a Claude session the venv is not active: use `! venv/bin/simplex ...` instead
      of `! simplex ...`, and `venv/bin/python` instead of `python`.
- [ ] **P2.** `git branch --show-current` prints `develop`.
- [ ] **P3.** `git pull` prints `Already up to date.` or fast-forwards to `d9aef96` or later.

---

## A. The commit and the suite

- [ ] **A1. The change is the eleven documents and nothing else.**
      ```
      git diff --shortstat 13f981e d9aef96
      ```
      Pass: ` 11 files changed, 280 insertions(+), 115 deletions(-)`
      Fail: any other count. Paste the line.

- [ ] **A2. The test suite passes on this checkout** (some tests read these documents).
      ```
      python -m pytest
      ```
      Pass: the last line starts `836 passed, 1 skipped in` (the time varies).
      Fail: any `failed` or `error` in the last line. Paste the last 20 lines.

---

## B. What the documents say, held against the running system

- [ ] **B1. Doctor runs 19 checks, and the documents now say 19** (they said 16).
      ```
      simplex doctor | grep -c '^\[\( OK \|WARN\|FAIL\)\]'
      grep -c '19 health checks' SETUP.md database/memory/systems.md
      ```
      <!-- src: doctor.py LABELS, CHECKS -->
      Pass: `19`, then `SETUP.md:1` and `database/memory/systems.md:1` (grep may print the files in any order).
      Fail: a first number other than 19, or a `:0`. Paste the output.

- [ ] **B2. Doctor's warning about a newer Claude Code is now explained where a new user meets it.**
      ```
      simplex doctor | grep '^\[WARN\] claude code'
      grep -c 'claude code: verified against <version>, installed <newer>' SETUP.md SETUP-WINDOWS.md HUMAN_INSTRUCTIONS.md
      ```
      <!-- src: doctor.py check_claude_code_version; _common.py CLAUDE_CODE_VERIFIED_VERSION -->
      Pass: a line that starts `[WARN] claude code: verified against 2.1.291, installed`, then
      `SETUP.md:1`, `SETUP-WINDOWS.md:1` and `HUMAN_INSTRUCTIONS.md:1`, in any order.
      Fail: a `:0`. Paste the output.

      > **Expected, do not report:** `simplex doctor` on this machine ends
      > `RESULT: HEALTHY with 3 warning(s)`, and they are not the three the setup documents
      > list. This machine is not a fresh install: one warning is `closure-guard` (project
      > ticket databases not yet migrated), one is `subconscious audit: never run`, one is the
      > Claude Code version. The documents describe a new machine.

- [ ] **B3. The agent types allowed without a definition file are the same in the code and in four documents.**
      ```
      grep -n '^ALLOW_WITHOUT_FILE' src/utils/agent_skills/agent_guard.py
      grep -c '`Explore`, `Plan` and `claude-code-guide`' CLAUDE.md README.md SETUP.md HUMAN_INSTRUCTIONS.md
      ```
      <!-- src: agent_guard.py ALLOW_WITHOUT_FILE -->
      Pass: `74:ALLOW_WITHOUT_FILE = ("Explore", "Plan", "claude-code-guide")   # user decision 2026-10-13`,
      then `CLAUDE.md:1`, `README.md:1`, `SETUP.md:1`, `HUMAN_INSTRUCTIONS.md:1`, in any order.
      Fail: a `:0`, or a different tuple. Paste the output.

- [ ] **B4. Every document that asks you to run the forced re-ingest also warns that it brings purged sessions back.**
      ```
      n=0; for f in CLAUDE.md AGENTS.md AGENT_PROTOCOL.md README.md SETUP.md SETUP-WINDOWS.md PRIVACY.md database/ARCHITECTURE.md database/memory/systems.md src/utils/agent_skills/manifest.md; do if grep -q 'ingest.*--force\|`--force` re-ingests' "$f"; then n=$((n+1)); grep -q 'JSONL files\? \(was\|were\) deleted\|JSONL file still exists' "$f" || echo "NO CAUTION: $f"; fi; done; echo "files with the instruction: $n"
      ```
      Pass: no `NO CAUTION` line, and the last line is `files with the instruction: 10`.
      Fail: any `NO CAUTION: <file>` line, or a number other than 10. Paste the output.
      (The same loop over the documents as they stood after the first edit, before the review,
      printed seven `NO CAUTION` lines; that is the gap the review found.)

- [ ] **B5. PRIVACY.md has a row for each of the three new places data is kept.**
      ```
      grep -c '^| \*\*Agent launch log\*\*\|^| \*\*Delegated-work papers\*\*\|^| \*\*Statusline state\*\*' PRIVACY.md
      ls -d ~/.simplex-work
      ```
      Pass: `3`, then `/home/simplex/.simplex-work` (the scratch folder the second row names
      exists on this machine; this ticket's own papers are in it).
      Fail: a number other than 3. Paste the output.

---

## C. Read the new text (your judgment)

Each step prints one passage. Mark the box if it reads clearly and says nothing you know to be
wrong. Otherwise paste the sentence that is unclear or wrong under the box.

- [ ] **C1. SETUP.md's new subsection on what the repo's Claude Code settings do.**
      ```
      sed -n "/^### What the repo's settings change in Claude Code/,/^### Troubleshooting/p" SETUP.md
      ```
      You should see a heading and three bullets: Agent guard, Superpowers switched off,
      Scratch folder.

- [ ] **C2. PRIVACY.md's opening, and the three new rows.**
      ```
      sed -n '1,6p' PRIVACY.md
      grep '^| \*\*Agent launch log\*\*\|^| \*\*Delegated-work papers\*\*\|^| \*\*Statusline state\*\*' PRIVACY.md
      ```
      The statusline row says the statusline, once you install it, sends your Claude Code OAuth
      token to `https://api.anthropic.com/api/oauth/usage` for the usage bars and does not
      store the token. Read the Known limits below about the words "keeps in step".

- [ ] **C3. AGENT_PROTOCOL.md now says a finding is not a new ticket** (it used to tell an agent
      to open a ticket for anything met mid-task).
      ```
      sed -n '/^\*\*A finding made while resolving a ticket/,/^$/p' AGENT_PROTOCOL.md
      grep -n '^1\. An entirely new bug\|^5\. Anything unexpected' AGENT_PROTOCOL.md
      ```

- [ ] **C4. README.md's one bullet on delegated work.**
      ```
      grep '^- \*\*Delegated work\*\*' README.md
      ```

---

## D. Choices I made without asking you

Mark the box to agree. To disagree, write what you want instead under the box; that becomes a
finding on SIMP-D1-082 and is changed before the ticket closes. Each choice is recorded in
memory.db (#265, #266, #267).

- [ ] **D1. Scope.** All eleven documents were brought up to date, not only the four the
      ticket first named: findings and merge in AGENT_PROTOCOL.md and README.md, the
      consideration type in ARCHITECTURE.md, the statusline in both setup documents, and a
      claim-by-claim read of HUMAN_INSTRUCTIONS.md. (#265)
- [ ] **D2. AGENTS.md gets no delegated-work section.** That protocol is Claude Code's (other
      agents have no subagents and none of Claude Code's hooks). AGENTS.md gets `simplex
      agents`, `simplex cost` and `simplex review-package` in its command list, a paragraph on
      the two reports, and one sentence saying where the protocol lives; AGENT_PROTOCOL.md gets
      the same sentence. (#265, #266)
- [ ] **D3. SETUP.md gets one new subsection** ("What the repo's settings change in Claude
      Code", step C1) instead of rows spread over the macOS/Linux troubleshooting table, and
      SETUP-WINDOWS.md points at it in one line. (#266)
- [ ] **D4. The statusline.** Both setup documents get a short optional note on installing
      it, and PRIVACY.md says it sends your OAuth token to api.anthropic.com once installed. (#266)
- [ ] **D5. The purge warning goes wherever the forced re-ingest is asked for** (ten
      documents, step B4). The behaviour itself is not changed by this ticket: it is finding
      F45 on SIMP-D1-079, and when that is fixed in the code, the warning must come out of all
      ten in the same commit. (#266, #267)
- [ ] **D6. A project name already in AGENTS.md stays** (the checklist protocol's origin and
      the example rows of the proposal table). CLAUDE.md carries the same words, and no project
      name was added anywhere. (#266)

---

## Known limits

- Accepted limit (SIMP-D1-082 F7): PRIVACY.md's opening says `memory_sync.py` keeps MEMORY.md
  in step with memory.db. In fact it writes only when `simplex memory sync` is run, and only
  one marked block of the file. What MEMORY.md may carry, and that develop is pushed online with
  it, is the subject of SIMP-D1-084, whose fix rewrites this sentence.
- PRIVACY.md's opening still says "nothing is synced" without saying that develop and master
  are pushed to GitHub; that belongs to SIMP-D1-084 too.
- The forced re-ingest still brings purged sessions back (F45 on SIMP-D1-079). Only the
  documents changed; it is shown by reading the code, not by a run.
- Nothing was checked on Windows or macOS. SETUP-WINDOWS.md's new lines (the statusline
  under Git Bash, `%LOCALAPPDATA%\Temp`, the scratch folder under `C:\Users\<you>`) are read
  from the code only.
- The audits held the claims the recent commits touched, and every claim they list under
  "Checked and right"; each report has a "Not checked" section. Those reports are in
  `~/.simplex-work/SIMP-D1-082/` (audit-A-report.md, audit-B1-report.md, audit-B2-report.md).
- This machine's live statusline (`~/.claude/statusline.sh`) is behind the repo's copy: that
  is ticket SIMP-D1-087, not this one.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` and the venv's `python` on PATH for this terminal window |
| `git diff --shortstat 13f981e d9aef96` | Counts what the commit changed |
| `python -m pytest` | Runs the brain's test suite (about 100 seconds; no spend) |
| `simplex doctor` | Read-only health check, 19 checks |
| `grep`, `sed`, `ls` | Read the documents and the code; change nothing |

Nothing here writes anything.
