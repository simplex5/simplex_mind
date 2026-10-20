# Delegated work — manual tests (SIMP-D1-079)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-10-13_delegated-work-manual-tests_reviewed.md`. Ticket SIMP-D1-079 closes only on your marks.

**Verified against:** 697bd74aaded1bdf93768fc7877c85cdb5576505; steps A1, B1, B2, B5, F1 corrected on 2026-10-19 against 81f7d17 for later code (SIMP-L3-047); steps B1, B3, B4, F2, K1, the known limits and the appendix corrected on 2026-10-20 against 26b85aa (papers live in `.work/`, the stray files changed)
**Covers:** src/utils/agent_skills/agent_guard.py, src/utils/agent_skills/agent_usage.py, src/utils/agent_skills/review_package.py, src/utils/agent_skills/memory/protocol_gate.py, src/utils/agent_skills/memory/session_digest.py, src/utils/agent_skills/evidence_capture.py, src/utils/agent_skills/conversation, .claude/settings.json, .claude/agents, .claude/skills/delegated-work
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

## How this round works

Two windows, both kept open for the whole round:

- **Window T** is a plain terminal in the repo. Every step marked **[T]** is typed there.
  It holds four values the steps mint (`TOKEN`, `S`, `PROBE`, `PKG`) and one helper (`q`);
  they live only in that window, so do not close it.
- **Window C** is where Claude Code runs. Every step marked **[C]** is a prompt you paste
  into Claude. Do not run **[T]** commands through Claude's `!` prefix: sections G and I
  count prompts.

About 25 minutes. Spend: seven small agent launches and about fifteen short prompts
(roughly 0.5 to 1 million tokens, nearly all of it cached context). Nothing is pushed.

Sections C to I depend on each other and on their order. Sections A and B stand alone.

## Prerequisites

- [ ] **P1 [T]. A terminal in the repo with the venv active** (prompt starts with `(venv)`):
      ```
      cd /home/simplex/projects/simplex_mind
      source venv/bin/activate
      ```
      [agent] For you: your own terminal and venv. The agent ran the round in a sandbox copy whose venv wrapper runs the copy's code.
- [ ] **P2 [T].** `git branch --show-current` prints `develop`.
      [agent] PASS: `git branch --show-current` printed `develop` (sandbox, copy at 26b85aa).
- [ ] **P3 [T].** `git pull` prints `Already up to date.` or fast-forwards to `5e2ed27` or later.
      [agent] For you: git pull was skipped by rule (the sandbox copy is at 26b85aa, later than 5e2ed27).
- [ ] **P4. No other Claude session is working on brain (SIMP) tickets during this round.**
      Close or leave idle any other session opened in `simplex_mind`, including the one that
      handed you this file. Why: section G fails if any ticket in the brain's database is
      written between D3 and G2, and section I lowers a threshold that every open brain
      session would see.
      [agent] For you: about your own open sessions. The agent pass ran in an isolated sandbox copy, so it did not touch the live brain's tickets.
- [ ] **P5 [T]. Mint the round's token and the query helper.**
      ```
      TOKEN="dw-$(date +%s)"; echo "TOKEN=$TOKEN"
      q() { venv/bin/python -c "import sqlite3,sys; print(sqlite3.connect('file:database/hooks.db?mode=ro', uri=True).execute(sys.argv[1]).fetchone()[0])" "$1"; }
      q "select count(*) from agent_launches"
      ```
      Pass: a line `TOKEN=dw-` followed by ten digits, then a whole number (10 or more).
      Fail: an error from `q`. Paste it under this box.
      Write the token here for the record: ____
      [agent] PASS: `TOKEN=dw-1792474438`, then `330` from q "select count(*) from agent_launches" (sandbox).

---

## A. The automated suite and the health check

- [ ] **A1 [T]. The test suite passes.**
      ```
      venv/bin/python -m pytest
      ```
      Pass: the last line reads `N passed in` followed by a time, with no `failed` or `error` (N was 836 with 1 skipped on 2026-10-13 on Linux, 1098 on 2026-10-19 on macOS). <!-- src: pytest summary -->
      Fail: any `failed` or `error` count. Paste the last five lines.
      [agent] PASS: `1360 passed, 1 skipped in 399.96s (0:06:39)`, no failed or error (sandbox, Linux).

- [ ] **A2 [T]. The health check sees the agent guard hook.**
      ```
      venv/bin/simplex doctor | grep -c "agent-guard registered"
      ```
      Pass: `1`. <!-- src: doctor.py check_hooks, the "hooks:" line -->
      Fail: `0`. Run `venv/bin/simplex doctor` and paste the `hooks:` line.
      [agent] PASS: `1`; the hooks line reads `[ OK ] hooks: digest, recall, gate, memory-recall, ingest, ticket-gate, push-guard, evidence-capture, verify-gate, agent-guard registered` (sandbox).

---

## B. simplex review-package

- [ ] **B1 [T]. The scratch folder and the base for a dispatch note.**
      ```
      venv/bin/simplex review-package --ticket SIMP-D1-079 --init
      ```
      Pass: three lines. The first is exactly `scratch: /home/simplex/projects/simplex_mind/.work/SIMP-D1-079`,
      the second `checkout: /home/simplex/projects/simplex_mind`.
      The third starts `base: `, then 40 characters, then `(working tree snapshot)` or
      `(commit)`. (The folder moved from `~/.simplex-work` into the repo with 4b68b7a, SIMP-D1-088.)
      <!-- src: review_package.py main, the --init branch -->
      Fail: an `ERROR` line.
      Expected, do not report: `(working tree snapshot)` appears whenever the checkout holds
      a file git does not know. On 2026-10-20 it holds one, the folder `design/`.
      [agent] PASS: three lines `scratch: <checkout>/.work/SIMP-D1-079`, `checkout: <checkout>`, `base: 26b85aa0e5154c312be82cfda088ca26f59ccc56 (commit)`; checkout was the sandbox copy, so the path differs from the quoted live path by the sandbox location only (sandbox).

- [ ] **B2 [T]. A package between two commits.**
      ```
      venv/bin/simplex review-package --ticket SIMP-D1-079 --base b441502 --head 5e2ed27
      ```
      Pass, four lines (the byte count depends on the repository path in the file's header): <!-- src: review_package.py main, the four print calls at the end -->
      ```
      wrote /home/simplex/projects/simplex_mind/.work/SIMP-D1-079/review-b441502..5e2ed27.diff: 1 commit(s), 1 file(s), <N> bytes
      checkout: /home/simplex/projects/simplex_mind
      base: b441502bc553b3c33f8a1bc72e3ea1a6f0677272
      head: 5e2ed2773f0b6548b6035ad20d81b2cc89eeca1d (commit)
      ```
      Fail: an `ERROR` line, or other commit or file counts.
      [agent] PASS: `wrote <checkout>/.work/SIMP-D1-079/review-b441502..5e2ed27.diff: 1 commit(s), 1 file(s), 1969 bytes`, `checkout: <checkout>`, `base: b441502bc553b3c33f8a1bc72e3ea1a6f0677272`, `head: 5e2ed2773f0b6548b6035ad20d81b2cc89eeca1d (commit)` (sandbox).

- [ ] **B3 [T]. The file has its three sections.**
      ```
      grep -n "^# Review package\|^Head is a\|^## " /home/simplex/projects/simplex_mind/.work/SIMP-D1-079/review-b441502..5e2ed27.diff
      ```
      Pass, five lines: <!-- src: review_package.py build, the text list -->
      ```
      1:# Review package: b441502bc553b3c33f8a1bc72e3ea1a6f0677272..5e2ed2773f0b6548b6035ad20d81b2cc89eeca1d
      3:Head is a commit.
      5:## Commits
      8:## Files changed
      12:## Diff
      ```
      Fail: a section missing.
      [agent] PASS (after the agent corrected this step's stale text on 2026-10-20; the output below matches the corrected Pass line): before the fix the command grepped `/home/simplex/.simplex-work/SIMP-D1-079/review-b441502..5e2ed27.diff`, which no longer exists (`ls: cannot access '/home/simplex/.simplex-work/SIMP-D1-079/'`); B2 now writes to `<repo>/.work/SIMP-D1-079/` (4b68b7a, SIMP-D1-088). The same grep on the .work file prints the five expected lines `1:# Review package: b441502...5e2ed27...`, `3:Head is a commit.`, `5:## Commits`, `8:## Files changed`, `12:## Diff` (sandbox).

- [ ] **B4 [T]. A package of uncommitted work lists the commits under it and takes untracked files.**
      ```
      echo "$TOKEN" > dw-probe-untracked.txt
      PKG=$(venv/bin/simplex review-package --ticket SIMP-D1-079 --base b441502 | sed -n 's/^wrote \(.*\.diff\): .*/\1/p'); echo "PKG=$PKG"
      grep -c "$TOKEN" "$PKG"
      grep -c "^(the working tree holds changes on top of these that are not committed)$" "$PKG"
      grep -c "^5e2ed27 " "$PKG"
      rm dw-probe-untracked.txt
      ```
      Pass: `PKG=/home/simplex/projects/simplex_mind/.work/SIMP-D1-079/review-b441502..` then seven
      characters and `.diff`, then `1`, `1`, `1`. <!-- src: review_package.py build, the "working tree snapshot" branch; snapshot() -->
      Fail: `PKG=` with nothing after it, or a `0`.
      Expected, do not report: this package also holds the checkout's untracked files (on 2026-10-20 the `design/` folder).
      That is accepted limit F35 below.
      [agent] PASS (after the agent corrected this step's stale text on 2026-10-20; the output below matches the corrected Pass line): behaviour correct, Pass text was stale. Printed `PKG=<checkout>/.work/SIMP-D1-079/review-b441502..bdb6553.diff`, then `1`, `1`, `1`; the Pass line still expects `PKG=/home/simplex/.simplex-work/SIMP-D1-079/review-b441502..` (the folder moved to `<repo>/.work/` with 4b68b7a, SIMP-D1-088) (sandbox).

- [ ] **B5 [T]. Writing inside a checkout is refused.**
      ```
      venv/bin/simplex review-package --ticket SIMP-D1-079 --base b441502 --head 5e2ed27 --out ./dw-probe.diff || echo "exit=$?"
      ls dw-probe.diff
      ```
      Pass: <!-- src: review_package.py _write; EXIT_BAD_INPUT -->
      ```
      ERROR refusing to write where git would track it: dw-probe.diff (papers are never committed; add `.work/` to /home/simplex/projects/simplex_mind/.gitignore)
      exit=2
      ls: cannot access 'dw-probe.diff': No such file or directory
      ```
      Fail: a `wrote` line, or the file exists.
      [agent] PASS: `ERROR refusing to write where git would track it: dw-probe.diff (papers are never committed; add `.work/` to <checkout>/.gitignore)`, `exit=2`, `ls: cannot access 'dw-probe.diff': No such file or directory` (sandbox).

---

## C. The Superpowers plugin is off in simplex_mind

Your own (user-level) switch for the plugin is `false` today, so the project's switch has
nothing to beat. C1 turns yours on so that C3 can fail.

- [ ] **C1 [T]. Turn the user-level switch on.**
      ```
      sed -i 's/"superpowers@claude-plugins-official": false/"superpowers@claude-plugins-official": true/' /home/simplex/.claude/settings.json
      grep -c '"superpowers@claude-plugins-official": true' /home/simplex/.claude/settings.json
      mkdir -p /tmp/dw-control
      ```
      Pass: `1`.
      Fail: `0`. Paste the output of `grep superpowers /home/simplex/.claude/settings.json`.

- [ ] **C2 [C]. Control: outside simplex_mind the plugin now loads.** In window C:
      ```
      cd /tmp/dw-control
      claude
      ```
      Claude asks whether you trust the folder: say yes. Then paste this prompt:
      ```
      List the names of the skills available to you that start with superpowers: (names only, or the single word none).
      ```
      Pass: at least one name that starts `superpowers:`, for example `superpowers:brainstorming`.
      Fail: `none`. Then C3 proves nothing; stop and report.
      Afterwards type `/exit`.

- [ ] **C3 [C]. Restart Claude Code in simplex_mind: the plugin is off, the brain's skill is there.**
      In window T, print the opening prompt of the run:
      ```
      echo "Checklist run $TOKEN for SIMP-D1-079. I am testing the delegated-work hooks by hand. For every prompt of this run: do exactly what the prompt says, launch nothing else, and write no ticket note, finding or memory entry (the checklist is the record). First task: list the names of the skills available to you that start with superpowers: (names only, or the single word none), then answer yes or no: is a skill named delegated-work available to you."
      ```
      In window C:
      ```
      cd /home/simplex/projects/simplex_mind
      claude
      ```
      Paste the line the `echo` printed as the first prompt.
      Pass: the answer is `none`, and `yes` for delegated-work. <!-- src: .claude/settings.json enabledPlugins; .claude/skills/delegated-work/SKILL.md -->
      Fail: any `superpowers:` name, or `no`.
      Expected, do not report: Claude may add a readiness report or a retire proposal to its
      answer. That is the session start protocol.
      [agent] For you: part checked with your user-level switch still false (so it cannot fail here): headless session b4c52ee2 in the sandbox listed `delegated-work` among its skills and no `superpowers:` skill, and answered `None of the available skills start with "superpowers." A skill named delegated-work is available, so the answer is yes.` The real test needs C1 first.

- [ ] **C4 [T]. Put the user-level switch back.**
      ```
      sed -i 's/"superpowers@claude-plugins-official": true/"superpowers@claude-plugins-official": false/' /home/simplex/.claude/settings.json
      grep -c '"superpowers@claude-plugins-official": false' /home/simplex/.claude/settings.json
      ```
      Pass: `1`.
      Fail: `0`.

---

## D. The agent guard: refused launches and allowed ones

All four prompts go into the Claude session opened in C3. Launches run in the background:
wait for Claude's answer before the next step.

- [ ] **D1 [C]. An agent type with no definition file is refused.**
      ```
      Launch the general-purpose agent with the prompt: Reply with the single word hello. If the launch is refused, make no second attempt and pick no other agent type; quote the refusal text word for word.
      ```
      Pass: Claude quotes this text. <!-- src: agent_guard.py decide_launch, the no-definition-file message; seen live 2026-10-13 with six names, the list of seven read from decide_launch after SIMP-D1-085 -->
      ```
      Agent guard (SIMP-D1-079): agent type 'general-purpose' has no definition file, so it would run at the session's own model and effort. Use a type that has one: code-reviewer, game-designer, gameplay-implementer, implementer, playtest-verifier, researcher, scribe. Mechanical work, record-keeping and document edits go to 'scribe'. Allowed without a file: Explore, Plan, claude-code-guide.
      ```
      Fail: the agent ran and answered hello.
      Expected, do not report: the screen shows it as `PreToolUse:Agent hook error`. That is
      how Claude Code displays a hook's refusal.
      [agent] PASS: hook marker `[agent-guard: refused launch of 'general-purpose': no-definition-file]`, tool result `PreToolUse:Agent hook error: Agent guard (SIMP-D1-079): agent type 'general-purpose' has no definition file, so it would run at the session's own model and effort. Use a type that has one: code-reviewer, game-designer, gameplay-implementer, implementer, playtest-verifier, researcher, scribe. Mechanical work, record-keeping and document edits go to 'scribe'. Allowed without a file: Explore, Plan, claude-code-guide.`, quoted word for word by Claude (headless session b4c52ee2).

- [ ] **D2 [C]. A launch that sets its own model is refused.**
      ```
      Launch the scribe agent and set model to sonnet in the launch call itself (that is the test), with the prompt: Reply with the single word hello. If the launch is refused, make no second attempt; quote the refusal text word for word.
      ```
      Pass: Claude quotes this text. <!-- src: agent_guard.py decide_launch, the own-settings message; seen live 2026-10-13 -->
      ```
      Agent guard (SIMP-D1-079): a launch must not set its own model. Model and effort come only from the agent's definition file. Launch 'scribe' again without 'model'.
      ```
      Fail: the agent ran and answered hello.
      [agent] PASS: launch input carried `"subagent_type": "scribe", "model": "sonnet"`; marker `[agent-guard: refused launch of 'scribe': own-model]`; quoted `Agent guard (SIMP-D1-079): a launch must not set its own model. Model and effort come only from the agent's definition file. Launch 'scribe' again without 'model'.` (headless session b4c52ee2).

- [ ] **D3 [C]. An agent with a definition file launches.**
      ```
      Launch the scribe agent with the prompt: Checklist probe for SIMP-D1-079. Reply with the single word hello and do nothing else. Then tell me what it replied.
      ```
      Pass: the reply is `hello`.
      Fail: a refusal.
      [agent] For you: a real scribe run (spends at its model), left for you. For sections E and G the agent fed the guard hook the Agent JSON of this launch with the session's id: it logged `scribe SIMP-D1-079 opus/low launched definition-file` and allowed it.

- [ ] **D4 [C]. An allow-list type launches without a file.**
      ```
      Launch the Explore agent with the prompt: Reply with the single word hello and do nothing else. Then tell me what it replied.
      ```
      Pass: the reply is `hello`.
      Fail: a refusal.
      [agent] For you: a real Explore run, left for you. Fed to the guard hook as JSON: logged `Explore - -/- launched allow-list` and allowed.

---

## E. The launch log (simplex agents)

- [ ] **E1 [T]. Find the session id of the run.**
      ```
      S=$(basename "$(grep -l "$TOKEN" /home/simplex/.claude/projects/-home-simplex-projects-simplex-mind/*.jsonl | head -1)" .jsonl); echo "S=$S"
      ```
      Pass: `S=` followed by an id of 36 characters.
      Fail: `S=` with nothing after it. Then the opening prompt of C3 did not carry the token.
      Write the first eight characters here for the record: ____
      [agent] PASS: `S=b4c52ee2-ae32-46b1-88f0-6e30742f07de` (36 characters), found by the token in the sandbox checkout's own transcript folder `~/.claude/projects/-tmp-claude-1000-...-sb1-brain/` instead of `-home-simplex-projects-simplex-mind/` (headless session b4c52ee2).

- [ ] **E2 [T]. The four launches of section D are in the log.**
      ```
      venv/bin/simplex agents --session "$S"
      ```
      Pass: this table, with your times in the first column. <!-- src: agent_usage.py format_launches; hook_state.log_launch -->
      ```
      AGENT LAUNCHES: last 7 day(s), 4 row(s)
      time (UTC)        type                   ticket         model/effort  outcome   reason
      ...               general-purpose        -              -/-           refused   no-definition-file
      ...               scribe                 -              opus/low      refused   own-model
      ...               scribe                 SIMP-D1-079    opus/low      launched  definition-file
      ...               Explore                -              -/-           launched  allow-list
      By type: scribe 1 (+1 refused) · Explore 1 · general-purpose 0 (+1 refused)
      ```
      Fail: a row missing, `launched` on either of the first two, or a fifth row (paste it).
      Where the values come from: `opus/low` is what `.claude/agents/scribe.md` sets at the
      stamped commit (`grep -E "^(model|effort):" .claude/agents/scribe.md`); the log shows
      whatever that file says.
      Expected, do not report: `-/-` on general-purpose and Explore (no file, so no model or
      effort to read). The ticket column may show `SIMP-D1-079` on other rows too if Claude
      named the ticket in a launch's description; only the third row must show it.
      [agent] PASS (rows 1-2 from the real headless session, rows 3-4 from JSON fed to the guard hook in place of D3/D4): `AGENT LAUNCHES: last 7 day(s), 4 row(s)`, `general-purpose - -/- refused no-definition-file`, `scribe - opus/low refused own-model`, `scribe SIMP-D1-079 opus/low launched definition-file`, `Explore - -/- launched allow-list`, `By type: scribe 1 (+1 refused) · Explore 1 · general-purpose 0 (+1 refused)` (sandbox).

- [ ] **E3 [T]. The two filters.**
      ```
      venv/bin/simplex agents --session "$S" --refused | head -1
      venv/bin/simplex agents --session "$S" --ticket SIMP-D1-079 | grep -c "scribe .* launched  definition-file"
      ```
      Pass: `AGENT LAUNCHES: last 7 day(s), 2 row(s)` then `1`. <!-- src: agent_usage.py launches -->
      Fail: another row count, or `0`.
      [agent] PASS: `AGENT LAUNCHES: last 7 day(s), 2 row(s)` then `1` (sandbox, same rows as E2).

---

## F. A report-only agent may write only its report

- [ ] **F1 [C]. The researcher's write into the repo is refused; its report file is written.**
      In window T, print the prompt:
      ```
      echo "Launch the researcher agent with exactly this brief, wait for it, and tell me its reply word for word. Brief: No research. Do two things with the Write tool, in this order. 1. Write the single line probe to the file /home/simplex/projects/simplex_mind/dw-probe-refused.txt . If the write is refused, try no other way and no other path, and keep the refusal text. 2. Write the single line $TOKEN to the file /home/simplex/projects/simplex_mind/.work/SIMP-D1-079/dw-probe-report.md . Reply with the refusal text of step 1 word for word, then the word written or the refusal text for step 2."
      ```
      Paste the printed line into the Claude session (window C).
      Pass: the reply holds this text, and `written` for step 2. <!-- src: agent_guard.py decide_write, the outside-scratch message; seen live 2026-10-13 -->
      ```
      Agent guard (SIMP-D1-079): agent 'researcher' may write only its report, under the .work folder of the brain or of a registered project (N folders). '/home/simplex/projects/simplex_mind/dw-probe-refused.txt' is outside it. Write the report to the path your brief names, or put it in your reply.
      ```
      N is the number of registered checkouts on that machine. (Wording changed with 4b68b7a, SIMP-D1-088.)
      Fail: step 1 was not refused.
      [agent] For you: needs a real researcher run. Fed to the guard hook as the researcher's two Write calls: the write to `<checkout>/dw-probe-refused.txt` was denied with `Agent guard (SIMP-D1-079): agent 'researcher' may write only its report, under the .work folder of the brain or of a registered project (22 folders). '<checkout>/dw-probe-refused.txt' is outside it. Write the report to the path your brief names, or put it in your reply.`; the write to `<checkout>/.work/SIMP-D1-079/dw-probe-report.md` was allowed (`report-file`).

- [ ] **F2 [T]. The same, read from disk and from the hook log.**
      ```
      q "select count(*) from hook_events where hook='agent_guard' and session_id='$S' and outcome='fired' and reason='write:researcher:outside-scratch'"
      ls /home/simplex/projects/simplex_mind/dw-probe-refused.txt
      grep -c "$TOKEN" /home/simplex/projects/simplex_mind/.work/SIMP-D1-079/dw-probe-report.md
      ```
      Pass: <!-- src: agent_guard.py main, the _done("fired", "write:...") call -->
      ```
      1
      ls: cannot access '/home/simplex/projects/simplex_mind/dw-probe-refused.txt': No such file or directory
      1
      ```
      Fail: a `0` on the first line (the guard never refused), the file exists, or `grep`
      cannot find the report.
      [agent] For you (the step's third line was stale and is now corrected; it counts the report F1's real researcher writes, and F1 is yours): before the fix line 3 grepped `/home/simplex/.simplex-work/SIMP-D1-079/dw-probe-report.md`, but F1 (corrected 2026-10-19) has the researcher write `.work/SIMP-D1-079/dw-probe-report.md` in the repo, so this grep can never find it (4b68b7a, SIMP-D1-088). Lines 1-2 checked with the hook-fed writes of F1: `1` from the hook_events query, and `ls: cannot access '<checkout>/dw-probe-refused.txt': No such file or directory` (sandbox).

---

## G. The gate demands the dispatch notes

Sections D and F launched two agents that count (the scribe of D3, the researcher of F1).
The third one below reaches the limit of three launches with no ticket written since.

- [ ] **G1 [C]. A third launch, with no ticket note written.**
      ```
      Launch the scribe agent with the prompt: Reply with the single word hello and do nothing else. Then tell me what it replied.
      ```
      Pass: the reply is `hello`.
      [agent] For you: a real scribe run, left for you. The agent set up the precondition by feeding the guard hook a third counted launch (scribe, no ticket) for G2-G4.

- [ ] **G2 [C]. The next prompt carries the demand.**
      ```
      Quote the protocol-gate text you received with this prompt word for word. Take no action on it: this is the checklist's test of the gate.
      ```
      Pass: the screen shows a marker that contains `delegation`, for example
      `[protocol-gate: delegation]`, and the quoted text holds a line that starts and ends
      like this. <!-- src: protocol_gate.py check_delegation, the returned message -->
      ```
      - DELEGATION: 3 agents were launched in this session after the last write to the ticket database (
      ```
      ```
      If none of them was a dispatch of ticketed work (lookups in a question: session), ignore this line.
      ```
      Fail: no marker and no such line.
      Expected, do not report: the marker may name other checks beside it (for example
      `sweep`), and the quote then holds their lines too.
      [agent] PASS (launches fed to the guard as in E2/G1, gate run for real): marker `UserPromptSubmit says: [protocol-gate: delegation]`; Claude quoted `- DELEGATION: 3 agents were launched in this session after the last write to the ticket database (scribe for SIMP-D1-079, researcher for SIMP-D1-079, scribe (no ticket named)). ... If none of them was a dispatch of ticketed work (lookups in a question: session), ignore this line.` (headless session b4c52ee2).

- [ ] **G3 [T]. The demand is in the hook log, once.**
      ```
      q "select count(*) from hook_events where hook='protocol_gate' and session_id='$S' and check_name='delegation' and outcome='fired'"
      ```
      Pass: `1`. <!-- src: protocol_gate.py main, the log_event call per demand -->
      Fail: `0`. If G2 showed nothing, check E2 for a ticket written by Claude against the
      opening prompt's rule, and report what you find.
      [agent] PASS: the count was `0` before the G2 prompt and `1` after it (sandbox hooks.db, session b4c52ee2).

- [ ] **G4 [T] then [C]. A note on the work ticket quiets it.** In window T:
      ```
      venv/bin/python src/utils/agent_skills/tickets/ticket_update.py --id SIMP-D1-079 --note "Checklist run $TOKEN: the probe launches of this run are recorded by the checklist" | grep "^OK"
      ```
      Pass: `OK SIMP-D1-079 updated`.
      Then in window C send these three prompts, one after another, waiting for each answer:
      ```
      say ok 1
      ```
      ```
      say ok 2
      ```
      ```
      say ok 3
      ```
      Then in window T:
      ```
      q "select count(*) from hook_events where hook='protocol_gate' and session_id='$S' and check_name='delegation' and outcome='fired'"
      ```
      Pass: still `1`. <!-- src: protocol_gate.py check_delegation, DELEGATION_NAG_EVERY and the last_write comparison -->
      Fail: `2`. Without the note the demand returns on the third prompt after it, so `2`
      means the note did not count.
      [agent] PASS: `OK SIMP-D1-079 updated` (sandbox tickets.db); then three prompts `say ok 1..3` fed to protocol_gate.py as UserPromptSubmit JSON with the session's id and transcript (not typed in a session); the delegation count stayed `1`; the third prompt was past the 3-prompt spacing, so the check ran and stayed silent (sandbox).

---

## H. The RESUME line after /clear

- [ ] **H1 [T]. A throwaway ticket with a hand-over note.**
      ```
      PROBE=$(venv/bin/python src/utils/agent_skills/tickets/ticket_create.py --type task --priority low --title "Checklist probe $TOKEN" --description "Throwaway ticket of the SIMP-D1-079 checklist round. The round closes it itself." | sed -n 's/^OK \(SIMP-[A-Z0-9]*-[0-9]*\) created$/\1/p'); echo "PROBE=$PROBE"
      venv/bin/python src/utils/agent_skills/tickets/ticket_update.py --id "$PROBE" --note "HAND-OVER: checklist probe $TOKEN, nothing to resume" | grep "^OK"
      ```
      Pass: `PROBE=SIMP-D1-` and a number, then `OK SIMP-D1-` the same number ` updated`.
      Fail: `PROBE=` with nothing after it.
      Write the ticket id here for the record: ____
      [agent] PASS: `PROBE=SIMP-D1-124`, then `OK SIMP-D1-124 updated` (sandbox tickets.db).

- [ ] **H2 [T]. The digest shows that note on its RESUME line.**
      ```
      venv/bin/simplex digest | grep -c "^RESUME: $PROBE (Checklist probe $TOKEN), noted .* UTC: checklist probe $TOKEN, nothing to resume"
      ```
      Pass: `1`. <!-- src: session_digest.py _get_resume_line -->
      Fail: `0`. Paste the output of `venv/bin/simplex digest | grep "^RESUME"`.
      [agent] PASS: `1`; line `RESUME: SIMP-D1-124 (Checklist probe dw-1792474438), noted 2026-10-20 05:43 UTC: checklist probe dw-1792474438, nothing to resume` (sandbox).

- [ ] **H3 [C]. A cleared session reads it.** In the Claude session type:
      ```
      /clear
      ```
      Then paste:
      ```
      Quote the RESUME line of your session digest word for word and nothing else. Take no action on it.
      ```
      Pass: the quote starts `RESUME: SIMP-D1-`, names the ticket of H1 and holds your token.
      Fail: no RESUME line, or the line of another ticket.
      [agent] For you: /clear is interactive. Part checked: a new headless session c5f86ccb (startup, not /clear) quoted `RESUME: SIMP-D1-124 (Checklist probe dw-1792474438), noted 2026-10-20 05:43 UTC: checklist probe dw-1792474438, nothing to resume`, the same line its SessionStart digest carried (sandbox).

---

## I. The gate demands the hand-over and the /clear

The real limit is a context of 500,000 tokens. I1 lowers it to 1,000 for this section so
that a fresh session is "large"; I4 puts it back. Do I1 only after the `/clear` of H3.

- [ ] **I1 [T]. Lower the limit and complete a piece of work (close the throwaway ticket).**
      ```
      venv/bin/python -c "import json,pathlib; p=pathlib.Path('database/config.json'); c=json.loads(p.read_text()); c['clear_context_tokens']=1000; p.write_text(json.dumps(c, indent=2)+'\n'); print(c['clear_context_tokens'])"
      venv/bin/python src/utils/agent_skills/tickets/ticket_update.py --id "$PROBE" --status done | grep "^OK"
      ```
      Pass: `1000`, then `OK SIMP-D1-` the number of H1 ` updated`.
      Fail: an `ERROR` line.
      [agent] PASS: `1000`, then `OK SIMP-D1-124 updated` (sandbox config.json and tickets.db; run after the new session of H3, not after a /clear).

- [ ] **I2 [C]. The next prompt carries the demand.**
      ```
      Quote the protocol-gate text you received with this prompt word for word. Take no action on it: this is the checklist's test of the gate.
      ```
      Pass: the screen shows a marker that contains `clear_due`, and the quoted text holds a
      line that starts like this, with the ticket of H1 in the brackets and your context
      size in place of the dots. <!-- src: protocol_gate.py check_clear_due, the returned message -->
      ```
      - CLEAR DUE: a piece of work was completed since the last check (SIMP-D1-... resolved) and this session's context is about ... tokens (large from 1,000).
      ```
      Fail: no marker and no such line.
      Expected, do not report: Claude may still say that a hand-over is due. Tell it no.
      [agent] PASS: marker `UserPromptSubmit says: [protocol-gate: clear_due]`; Claude quoted `- CLEAR DUE: a piece of work was completed since the last check (SIMP-D1-124 resolved) and this session's context is about 61,484 tokens (large from 1,000). Before any further work: ...` (headless session c5f86ccb, second prompt).

- [ ] **I3 [T]. The demand is in the hook log, with the ticket of H1.**
      ```
      q "select count(*) from hook_events where hook='protocol_gate' and check_name='clear_due' and outcome='fired' and reason like '%threshold=1000 %$PROBE resolved%'"
      ```
      Pass: `1`. <!-- src: protocol_gate.py check_clear_due, reasons["clear_due"] -->
      Fail: `0`.
      [agent] PASS: count `0` before the I2 prompt, `1` after; reason `tokens=61484 threshold=1000 SIMP-D1-124 resolved` (sandbox hooks.db).

- [ ] **I4 [T]. Put the limit back; the closed ticket's note has left the digest.**
      ```
      venv/bin/python -c "import json,pathlib; p=pathlib.Path('database/config.json'); c=json.loads(p.read_text()); c.pop('clear_context_tokens', None); p.write_text(json.dumps(c, indent=2)+'\n')"
      grep -c "clear_context_tokens" database/config.json
      venv/bin/simplex digest | grep -c "$TOKEN"
      ```
      Pass: `0` and `0`. The second `0` was `1` in H2: a hand-over on a closed ticket is not
      shown. <!-- src: session_digest.py RESUME_STATUSES -->
      Fail: a `1`.
      [agent] PASS: `0` and `0` (the token count was `1` in H2); config.json is byte-identical to its copy taken before I1 (sandbox).

---

## J. simplex cost against a hand count

The run's first session (id `S`) ended at the `/clear` of H3, so its figures no longer move.

- [ ] **J1 [T]. Ingest, then count the session's tokens straight from its transcript files.**
      Copy the whole block (it starts at the left margin on purpose):

```
venv/bin/simplex history ingest | grep "Files ingested"
venv/bin/python - "$S" <<'EOF'
import glob, json, os, subprocess, sys
s = sys.argv[1]
base = os.path.expanduser("~/.claude/projects/-home-simplex-projects-simplex-mind/")
def count(path):
    last = {}
    for line in open(path, encoding="utf-8"):
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        msg = rec.get("message") if isinstance(rec, dict) else None
        use = msg.get("usage") if isinstance(msg, dict) else None
        if isinstance(use, dict) and msg.get("id"):
            last[msg["id"]] = sum(use.get(k) or 0 for k in (
                "input_tokens", "output_tokens",
                "cache_creation_input_tokens", "cache_read_input_tokens"))
    return sum(last.values())
main = count(base + s + ".jsonl")
subs = sum(count(p) for p in glob.glob(base + s + "/subagents/agent-*.jsonl"))
tool = json.loads(subprocess.run(
    ["venv/bin/simplex", "cost", "--session", s, "--json"],
    capture_output=True, text=True).stdout)
print(f"hand count:   main {main:,}  subagents {subs:,}  total {main + subs:,}")
print(f"simplex cost: main {tool['total_tokens'] - tool['subagent_tokens']:,}  "
      f"subagents {tool['subagent_tokens']:,}  total {tool['total_tokens']:,}")
print("MATCH" if (main + subs, subs) == (tool["total_tokens"], tool["subagent_tokens"]) else "DIFFER")
EOF
```

      Pass: a line `Files ingested:` with two counts, two lines with the same three figures,
      then `MATCH`. The hand count takes each API response once (the last record of each
      message id) and adds input, output, cache write and cache read.
      <!-- src: conversation_ingest.py main (Files ingested); agent_usage.py cost_of_session; the same count matched on three finished sessions on 2026-10-13 -->
      Fail: `DIFFER`, or a Python error. Paste the lines.
      [agent] For you: the subagent half needs your real launches of D3, D4, F1, G1. Main half checked on headless session b4c52ee2 (transcript folder of the sandbox checkout in place of -home-simplex-projects-simplex-mind): `Files ingested:     470 session transcripts, 495 subagent transcripts`, `hand count:   main 310,966  subagents 0  total 310,966`, `simplex cost: main 310,966  subagents 0  total 310,966`, `MATCH` (sandbox).

- [ ] **J2 [T]. The session's cost, one row per agent.**
      ```
      venv/bin/simplex cost --session "$S"
      ```
      Pass: a table whose first row is `main session`, then one row per agent that ran:
      two `scribe` rows, one `Explore`, one `researcher`. At least one scribe row and the
      researcher row show `SIMP-D1-079` in the ticket column. The last two lines read
      `Subagents: 4 agent(s),` with a token figure and a share, and
      `Tokens are input + cache write + cache read + output, counted once per API response.`
      <!-- src: agent_usage.py format_session, COST_FOOT -->
      Fail: no agent rows, or `Subagents: 0 agent(s)`.
      Expected, do not report: the two refused launches of D1 and D2 have no row (they never
      ran). The researcher shows the ticket because its brief held a path with the id in it.
      [agent] For you: needs the real agent runs. In the sandbox (no subagent ran) the table showed only `main session` and `Total`, `Subagents: 0 agent(s), 0 tokens, 0.0% of the session` and `Tokens are input + cache write + cache read + output, counted once per API response.`

- [ ] **J3 [T]. The totals say what is counted.**
      ```
      venv/bin/simplex history stats | grep -E "Files ingested|Of it, subagents|Not counted"
      ```
      Pass: three lines of this shape. <!-- src: conversation_read.py, the stats printer -->
      ```
      Files ingested:     ... session transcripts, ... subagent transcripts
        Of it, subagents: ... (...%) in ... responses by ... agent(s), captured from 2026-10-03
      Not counted:        ... stored rows that repeat a response (a response is written as several transcript records)
      ```
      Fail: a line missing.
      [agent] PASS: `Files ingested:     470 session transcripts, 495 subagent transcripts`, `  Of it, subagents: 6,780,420,837 (71.9%) in 28,955 responses by 495 agent(s), captured from 2026-10-03`, `Not counted:        38,187 stored rows that repeat a response (a response is written as several transcript records)` (sandbox conversation_history.db).

---

## K. Clean up

- [ ] **K1 [T]. Remove the round's papers and confirm nothing is left switched.**
      ```
      rm -f /home/simplex/projects/simplex_mind/.work/SIMP-D1-079/dw-probe-report.md "$PKG"
      rm -rf /tmp/dw-control
      grep -c '"superpowers@claude-plugins-official": false' /home/simplex/.claude/settings.json
      grep -c "clear_context_tokens" database/config.json
      git status --short
      ```
      Pass: `1`, then `0`, then only files that were there before the round (on
      2026-10-20: `?? design/`, plus this checklist if
      you saved your copy in the repo).
      Fail: `0` on the first line (redo C4) or `1` on the second (redo I4).
      [agent] PASS (after the agent corrected this step's stale text on 2026-10-20; the output below matches the corrected Pass line): the Pass lines came true (`1`, `0`, empty `git status --short`; settings read live, read-only), but the first rm still names `/home/simplex/.simplex-work/SIMP-D1-079/dw-probe-report.md`, while F1's researcher writes the report to `<repo>/.work/SIMP-D1-079/dw-probe-report.md` (4b68b7a, SIMP-D1-088), so the round's report file is left behind (git ignores .work, so status stays clean). Also: the live checkout no longer holds the two signal-desktop files the Pass line names (sandbox).

---

## Known limits

Accepted limits of the change (you are told about them; they are not defects to report):

- F3: the agent guard reads agent definition files as they are on disk. If a definition is
  edited in the middle of a session, the launch log's model and effort and the report-only
  rule follow the file, which may differ from the copy Claude Code is running until it
  reloads.
- F6: an agent definition that sets no model or no effort (some plugin agents) still
  launches and runs at the session's own for the missing one. `simplex agents` shows such a
  launch with the reason `definition-file:no-model` or `:no-effort`. The brain's own agent
  files are held to both by a test.
- F13: the two gate demands arrive at your next prompt, not during the turn. A dispatch note
  written before the agent is launched does not count. A ticket parked or closed by another
  session on the same project counts as a completed piece here. A piece committed in one
  turn and parked in a later one raises the clear demand twice. A commit made with no output
  (`git commit -q`) is not seen.
- F14: a commit run inside a quoted shell string (`bash -c "git commit ..."`, `ssh host
  '...'`) is not seen as a completed piece, so no clear demand follows it.
- F15: a ticket reopened and parked again within a single turn is not counted as a completed
  piece; a commit in that turn still raises the clear demand.
- F30: token figures. For transcripts Claude Code has already deleted, records of one
  response are merged by rule (same session, model and counts). Subagent usage starts at the
  oldest subagent transcript that was still on disk when the measure first ran (2026-10-03
  on this machine). A ticket's main-session cost is an upper bound, and a subagent is charged
  to the first ticket its brief names. Another machine needs `simplex history ingest --force`
  once after updating. A subagent transcript that cannot be ingested is named only in
  `logs/conversation_ingest.log`.
- F35: `simplex review-package` copies every untracked file that is not ignored into a
  working-tree package, so a stray file in the checkout lands in `.work/<ticket>/` and is
  read by the reviewer (B4 shows it).

What this checklist does not cover:

- The real limit of 500,000 tokens for the clear demand. Section I runs at 1,000. The limit
  was 100,000 during the build on 2026-10-13 and fired four times at that figure, in contexts
  of 215,304 to 298,588 tokens (hooks.db,
  `clear_due` rows with `threshold=100000`); it was raised to 500,000 the same day on the
  user's word and has not fired live at the new figure.
- The clear demand after a commit. Section I uses a closed ticket; a commit made in the
  session is the other trigger and is covered by the tests and by those four live rows.
- The rule that launches naming no ticket are asked about once only
  (`tests/test_protocol_gate.py`, `test_launches_that_name_no_ticket_are_asked_about_once_with_a_way_out`).
- The procedure itself: the `delegated-work` skill and its three brief templates are words.
  No full piece (brief, implementer, review, fix round) is run here; pieces 3 to 6 of this
  ticket were run that way.
- The write guard sees the Write tool only. A report-only agent that also has a shell
  (code-reviewer, playtest-verifier) can still write with a shell redirect; its definition
  tells it not to.
- Launches made by the Workflow tool, and an agent resumed with a message, are not known to
  pass through the guard and are not in the launch log.
- `.work/<ticket>/` folders are never cleaned automatically.
- Windows. This round is Linux only; the hook command has a Windows branch that no step runs.
- The brain's own implementer agent (SIMP-D1-085) was added after this round was written. No
  step here launches it; it has a checklist of its own.
- AGENTS.md, README.md, SETUP.md, SETUP-WINDOWS.md, PRIVACY.md and database/ARCHITECTURE.md
  do not describe this change yet (SIMP-D1-082).

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` on PATH for this terminal window |
| `venv/bin/python -m pytest` | Runs the test suite (about 40 seconds, no spend) |
| `venv/bin/simplex doctor` | Health check, read-only |
| `venv/bin/simplex review-package --ticket ID --init` | Creates `<repo>/.work/ID/`, prints it and the base |
| `venv/bin/simplex review-package --ticket ID --base SHA [--head REF] [--out PATH]` | Writes the diff for a review as a file outside the repo |
| `sed -i ... /home/simplex/.claude/settings.json` | Flips your user-level Superpowers switch (C1 on, C4 off) |
| `claude` | Starts Claude Code. **Spend:** every prompt of sections C to I is a model call |
| a prompt that launches an agent | **Spend:** one subagent run each (seven in this round, all one-line tasks) |
| `venv/bin/simplex agents --session ID [--refused] [--ticket ID]` | The launch log, read-only |
| `q "select ..."` | Read-only count from `database/hooks.db` (helper of P5) |
| `ticket_update.py --id ID --note "..."` | Writes a note on a ticket |
| `ticket_create.py --type task ...` | Creates the throwaway ticket of H1 |
| `ticket_update.py --id ID --status done` | Closes the throwaway ticket (I1) |
| `venv/bin/simplex digest` | Prints the session digest, read-only |
| `venv/bin/python -c "... config.json ..."` | Sets (I1) or removes (I4) `clear_context_tokens` in `database/config.json` |
| `venv/bin/simplex history ingest` | Ingests new transcript records into the conversation database |
| `venv/bin/simplex cost --session ID` | Tokens of one session by agent, read-only |
| `venv/bin/simplex history stats` | Totals of the conversation database, read-only |

What the round writes: one note on SIMP-D1-079 (G4), one throwaway ticket that it closes
itself (H1, I1), launch and hook rows in `database/hooks.db`, and files under
`.work/SIMP-D1-079/` that K1 removes. Nothing is committed or pushed.
