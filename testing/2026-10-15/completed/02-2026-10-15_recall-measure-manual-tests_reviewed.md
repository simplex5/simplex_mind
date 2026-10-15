# Recall measure — manual tests (SIMP-L3-030)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `02-2026-10-15_recall-measure-manual-tests_reviewed.md`. Ticket SIMP-L3-030 closes only on your marks.

**Verified against:** 1431f68 (checklist edit; code unchanged since 77cbfb7)
**Covers:** src/utils/agent_skills/memory/recall_miss.py, src/utils/agent_skills/memory/memory_recall.py, src/utils/agent_skills/memory/memory_write.py, src/utils/agent_skills/memory/hook_state.py, src/simplex_cli/cli.py
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

What this piece does: every recall decision is logged, a memory that should have been shown
and was not can be logged as a **miss** (by hand, or automatically when a memory write repeats
one already on file), and `simplex memory explain --eval` replays every miss. Nothing changes
in what recall shows you.

**Run every step inside the Claude session where this checklist was handed to you**
(session `ed4991cc`), typing each command after `!`. Sections A and D depend on that session:
A reads what its own recall logged, D depends on which memories that session has already shown.

## Prerequisites

- [ ] The session is in `/Users/<user>/projects/simplex_mind`. Inside a Claude session the venv
      is not active, so commands use `venv/bin/simplex`:
      ```
      ! venv/bin/simplex --help | head -3
      ```
      Pass: a usage text. Fail: `No such file or directory` (you are in another folder).
- [ ] The branch is develop:
      ```
      ! git branch --show-current
      ```
      Pass: `develop`.
- [ ] The commit is there:
      ```
      ! git log --oneline -1 77cbfb7
      ```
      Pass: a line starting `77cbfb7 fix: simplex memory explain --eval names the database`.
      Fail: `fatal: bad object` (pull first).

---

## A. Every recall decision is logged

- [ x] **A1. A message you send is logged.** Send this exact message to me in the session
      (it has 7 words, so recall runs on it; I will just answer "logged"):
      ```
      checklist probe lantern 4417 for recall logging
      ```
      Then run:
      ```
      ! sqlite3 database/hooks.db "select id, scope, prompt_excerpt from recall_log order by id desc limit 1"
      ```
      Pass: one line `<id>|global|checklist probe lantern 4417 for recall logging`.
      <!-- src: memory_recall.py main -> hook_state.log_recall(session_id, prompt, transcript_path, result["signal"], ids, scope); scope = memory_db._default_scope() = 'global' on develop -->
      Fail: the line shows an older message, or nothing. Write the id here: ____
      Before you send the message, no row can contain "lantern 4417", so this cannot pass early.

- [x ] **A2. A short message is not logged.** Send `ok thanks` to me, then run the same query:
      ```
      ! sqlite3 database/hooks.db "select id, scope, prompt_excerpt from recall_log order by id desc limit 1"
      ```
      Pass: still the lantern 4417 line, same id as A1 (recall skips messages under 5 words).
      <!-- src: memory_recall.py main, MIN_PROMPT_WORDS = 5, the short-or-command-prompt exit writes no row -->
      Fail: a row with `ok thanks`.

## B. The baffle miss and the replay

- [x ] **B1. The 2026-10-15 baffle miss is on file.**
      ```
      ! venv/bin/simplex memory miss --list
      ```
      Pass: a line `#1  memory #163  manual  session 5a2dd641  prompt 3  2026-10-15 20:47:13`
      and a last line `<N> miss(es)`.
      <!-- src: recall_miss.py _list -->
      Fail: `0 miss(es)` or no #163 line.

- [x ] **B2. The replay judges the miss in the cad memories, from develop.**
      ```
      ! venv/bin/simplex memory explain --eval
      ```
      Pass: a first line `MISSES: <n> case(s) — <h> hit, <m> miss, <s> skipped`, a line starting
      `  MISS  memory #163  prompt 3  session 5a2dd641  2026-10-15 18:42:12` that ends with
      `(rank <number>, #163 none b=... cov=... c=...)`, and a line starting `NOISE:`.
      <!-- src: memory_recall.py eval lines "  MISS  {where}  ({why}){note}", MISSES:/NOISE: headers -->
      Fail: the #163 line ends with `(not a candidate: scope cad not visible here)` or with
      `[scope not recorded: replayed against the current pool]` — the replay is not using the
      project the miss happened in.
      **Expected — do not report:** MISS is the right answer today. Your 18:42 message never
      named the baffles; only the conversation before it did, and recall starts reading the
      conversation in piece 4 (SIMP-L3-033). Lines `+#207` / `+#209` under NOISE are memories this
      session showed before the log existed, not wrong matches.

## C. Logging a miss by hand (these write nothing)

- [x ] **C1. An unknown memory is refused.**
      ```
      ! venv/bin/simplex memory miss 999999 --session 5a2dd641
      ```
      Pass: `ERROR memory entry 999999 not found in memory.db`.
      <!-- src: recall_miss.py main, _fail -->

- [ x] **C2. Logging the same miss twice makes no second record.**
      ```
      ! venv/bin/simplex memory miss 163 --session 5a2dd641 --at "2026-10-15 18:42:12"
      ```
      Pass: `OK miss #1 already recorded for memory #163 in session 5a2dd641`.
      <!-- src: recall_miss.py main, the miss["existing"] branch -->
      Fail: `OK miss #2 recorded: ...` (a duplicate was made).

- [ x] **C3. With no session it refuses rather than guess.**
      ```
      ! env -u CLAUDE_CODE_SESSION_ID venv/bin/simplex memory miss 163
      ```
      Pass: `ERROR no session: pass --session (CLAUDE_CODE_SESSION_ID is not set)`.
      <!-- src: recall_miss.py main, raw_session check -->

## D. Automatic miss on a memory write (session ed4991cc only)

Both steps try to write the exact text of an existing memory. The duplicate guard refuses the
write, so **nothing is added to memory.db**. D2 does add one row to the miss log (see Known limits).

- [x ] **D1. Repeating a memory this session already showed is not a miss.** Memory #181 (the
      2026-10-14 develop-sync decisions) was shown in this session.
      ```
      ! venv/bin/simplex memory write --type decision --importance 6 --content "$(sqlite3 database/memory/memory.db 'select content from memory_entries where id=181')" 2>&1 | grep -E "Refused|NOTE recall miss"
      ```
      Pass: a line starting `ERROR Refused: near-duplicate of #181` and **no** line
      `NOTE recall miss logged: memory #181 ...`.
      <!-- src: memory_write.py check_duplicate (refuse band), detect_recall_misses (shown set = hook state injected + recall_log injected) -->
      Fail: a `NOTE recall miss logged: memory #181` line.

- [ x] **D2. Repeating a memory this session never showed is a miss.** Memory #115 (the
      2026-10-06 Windows ingest fix) has not been shown in this session. Run section D before
      anything else: the moment recall shows #115 in this session, D2 can no longer pass (that is what
      happened to the first choice, #86, while this checklist was being handed over).
      ```
      ! venv/bin/simplex memory write --type decision --importance 6 --content "$(sqlite3 database/memory/memory.db 'select content from memory_entries where id=115')" 2>&1 | grep -E "Refused|NOTE recall miss"
      ```
      Pass: `ERROR Refused: near-duplicate of #115 ...` and
      `NOTE recall miss logged: memory #115 was already on file but not shown this session (simplex memory miss --list)`.
      <!-- src: memory_write.py detect_recall_misses -->
      Fail: no NOTE line (check that `! echo $CLAUDE_CODE_SESSION_ID` prints `ed4991cc-...`; empty means detection had no session).
      Then confirm it was recorded:
      ```
      ! venv/bin/simplex memory miss --list | grep "memory #115"
      ```
      Pass: one line `#<n>  memory #115  overlap-write  session ed4991cc  prompt <id>  <time>`.

---

## Known limits

- Accepted limit (SIMP-L3-030 F8): `simplex memory explain --eval` judges each memory's retired/expired/event-age status as of today, not as of the replayed prompt; the noise figure can undercount entries retired since then.
- D2 leaves one test miss (memory #115, session ed4991cc) in the miss log. From piece 6 (SIMP-L3-035) a miss refiles its memory; that one will appear in the tree review, where you reject it.
- Until piece 4 the replay reads the message alone, so misses that depend on earlier conversation (like #163) stay MISS.
- Not covered here: retention pruning of recall_log after 90 days (covered by tests only), `--prompt-id`, and `--json` output.

## Dev command appendix

| Command | What it does |
|---|---|
| `venv/bin/simplex memory miss --list` | Every logged miss, newest first. Reads only |
| `venv/bin/simplex memory miss <id> --session S [--at "UTC"] [--prompt-id N]` | Logs that memory `<id>` should have been shown. Writes one hooks.db row |
| `venv/bin/simplex memory explain --eval` | Replays every miss and a noise sample. Reads only |
| `sqlite3 database/hooks.db "select ... from recall_log ..."` | Reads the recall log |
| `venv/bin/simplex memory write ...` | Writes a memory; in D the duplicate guard refuses it, so nothing is written to memory.db |

No step spends money or pushes anything.
