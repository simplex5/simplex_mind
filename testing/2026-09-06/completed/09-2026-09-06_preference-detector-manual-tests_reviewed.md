# Preference / correction detector — manual tests (SIMP-D2-095)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `09-2026-09-06_preference-detector-manual-tests_reviewed.md`. Ticket SIMP-D2-095 closes only on your marks.

**Verified against:** bf0456a (protocol_gate.py itself last changed in 7072f17; B4 re-issued
without a placeholder after round 07, SIMP-D2-096; the working tree also carried untracked
reviewer notes — `random_docs/`, `.hermes_scratch_*.py` — which are not under test)
**Covers:** src/utils/agent_skills/memory/protocol_gate.py
**Branch under test:** feature/SIMP-D2-093-memory-hygiene — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before). Hooks are
loaded when a Claude Code session starts, so section B needs a session started AFTER this
branch is checked out.

This round proves protocol_gate's eighth check: when a prompt in your own words matches a
directive shape ("from now on", "i'd prefer", "stop doing", "don't push …", "you keep …") the
gate demands a memory.db write, and on the next prompt re-demands once if no write followed.
It is the only item of the MemPalace batch that costs prompt tokens (about 80 per matching
prompt), so section A also re-measures the fire rate over your stored prompts: it must stay
under 5% (measured 2.8% of 635 user-authored prompts on D2 on 2026-09-06).

## Prerequisites

- [x ] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`.
- [x ] `git branch --show-current` prints `feature/SIMP-D2-093-memory-hygiene`.
- [ x] `git pull` prints `Already up to date.` or `There is no tracking information for the
      current branch.` — expected, do not report: this feature branch is local-only.

The one-liners below import the gate module directly; they read nothing and write nothing.
Set the path once per terminal: <!-- src: tests/conftest.py sys.path shape -->
```
export PYTHONPATH=src/utils/agent_skills:src/utils/agent_skills/memory
```

---

## A. The detector, offline

- [ ] **A1. A directive phrase is recognised and the phrase is returned.**
      ```
      python -c "import protocol_gate as g; print(g.match_preference('from now on always ask before you push anything'))"
      ```
      Pass: `from now on`. <!-- src: protocol_gate.py match_preference, PREFERENCE_PATTERNS -->
      Fail: `None` or an ImportError (PYTHONPATH not set — rerun the export above). Paste it.
evidence:
$ python -c "import protocol_gate as g; print(g.match_preference('from now on always ask before you push anything'))"
Traceback (most recent call last):
  File "<string>", line 1, in <module>
ModuleNotFoundError: No module named 'protocol_gate'
(venv)

- [ ] **A2. Spec language does not count.**
      ```
      python -c "import protocol_gate as g; print(g.match_preference('the function should never return null and always close the file'))"
      ```
      Pass: `None` — bare "never"/"always" are excluded; only "never/don't <do|ask|use|add|
      create|push|commit|run|assume|touch|edit|delete|write>" and "always <ask|use|run|check|
      write|create|verify>" fire. <!-- src: protocol_gate.py PREFERENCE_PATTERNS comments -->
      Fail: a phrase printed. Paste it.
evidence: 
$ python -c "import protocol_gate as g; print(g.match_preference('the function should never return null and always close the file'))"
Traceback (most recent call last):
  File "<string>", line 1, in <module>
ModuleNotFoundError: No module named 'protocol_gate'
(venv)

- [ ] **A3. Pasted documents and harness-composed prompts never count.**
      ```
      python -c "import protocol_gate as g; print(g.match_preference('[IMPORTANT: The user has invoked the plan skill] going forward do X'), g.match_preference('from now on ' + 'x ' * 700), g.match_preference('/clear from now on'))"
      ```
      Pass: `None None None` (a `[`/`<`/`/` prefix, a skill/review template prefix, or more
      than 1,200 characters = not your words). <!-- src: protocol_gate.py PREF_SKIP_PREFIXES, PREF_MAX_PROMPT_CHARS -->
      Fail: any phrase printed. Paste it.
evidence:
$ python -c "import protocol_gate as g; print(g.match_preference('[IMPORTANT: The user has invoked the plan skill] going forward do X'), g.match_preference('from now on ' + 'x ' * 700), g.match_preference('/clear from now on'))"
Traceback (most recent call last):
  File "<string>", line 1, in <module>
ModuleNotFoundError: No module named 'protocol_gate'
(venv)

- [ ] **A4. Fire rate over your stored prompts stays under 5%.**
      ```
      python -c "import sqlite3, protocol_gate as g; c=sqlite3.connect('file:database/conversation_history.db?mode=ro', uri=True); ps=[r[0] for r in c.execute(\"select content from messages where role='user' and kind='text'\") if r[0]]; el=[p for p in ps if p.lstrip() and not p.lstrip().startswith(g.PREF_SKIP_PREFIXES) and len(p.lstrip())<=g.PREF_MAX_PROMPT_CHARS]; f=[p for p in el if g.match_preference(p)]; print(len(el), len(f), round(100*len(f)/max(1,len(el)),1))"
      ```
      Pass: three numbers `<eligible> <fires> <rate>` with the rate below `5.0` (on D2 on
      2026-09-06: `635 18 2.8`; your counts differ as history grows — expected, do not
      report). Read-only: `mode=ro`. <!-- src: protocol_gate.py docstring check 8 -->
      Fail: a rate of 5.0 or more — paste the numbers; that is the retune trigger.
evidence:
ModuleNotFoundError: No module named 'protocol_gate'
not doing the rest until this module thing is fixed
## B. Live, in a Claude Code session

Start a NEW Claude Code session in `H:/projects/simplex_mind` on this branch (hooks are read
at session start). The session digest will show `Branch: feature/SIMP-D2-093-memory-hygiene`.

- [ ] **B1. A preference in your own words fires the gate.**
      Type exactly (the `question:` prefix keeps it ticket-free; the detector still fires
      because a stated preference is durable regardless):
      ```
      question: from now on i'd prefer that you keep answers under ten lines
      ```
      Pass: a `[protocol-gate: preference]` marker line appears in the terminal before/with
      the answer, and the answer acts on it — it writes (or explicitly declines to write) a
      memory.db entry for the preference. <!-- src: protocol_gate.py main systemMessage; check_preference DETECTED demand -->
      If it wrote one, the response summary's DB line names the id — write it here: ____
      Fail: no `[protocol-gate: preference]` marker. Paste the marker lines you did see.

- [ ] **B2. The next prompt either stays quiet (write happened) or re-demands once (it did not).**
      Type:
      ```
      question: what does the verify-gate marker mean
      ```
      Pass, EITHER: no `[protocol-gate: preference]` marker (B1 wrote the memory — the gate
      saw `MAX(created_at)` move), OR a `[protocol-gate: preference]` marker whose demand
      text says `PREFERENCE NOT RECORDED` (B1 did not write it — the gate re-demands exactly
      once). Write which one you saw: ____ <!-- src: protocol_gate.py check_preference follow-up half -->
      Fail: a marker with `PREFERENCE/CORRECTION DETECTED` again on this prompt (a new
      detection inside the 3-prompt throttle), or a `NOT RECORDED` marker on a THIRD prompt.

- [ ] **B3. The verdicts are in hooks.db with the phrase.**
      Back in the terminal:
      ```
      python -c "import sqlite3; c=sqlite3.connect('file:database/hooks.db?mode=ro', uri=True); print(c.execute(\"select outcome, reason from hook_events where hook='protocol_gate' and check_name='preference' order by id desc limit 3\").fetchall())"
      ```
      Pass: the newest rows include `('fired', "matched 'from now on'")` and, only if B2
      re-demanded, `('fired', 'not-recorded')`. <!-- src: protocol_gate.py reasons['preference'] -->
      Fail: no `preference` rows. Paste the list.

- [ ] **B4. Cleanup — the checklist preference is not a real one.**
      Retire whatever B1 wrote (the command finds it by content; if nothing matches it says so):
      ```
      ID=$(python -c "import sqlite3;r=sqlite3.connect('database/memory/memory.db').execute(\"select id from memory_entries where is_active=1 and content like '%under ten lines%' order by id desc limit 1\").fetchone();print(r[0] if r else 'none')"); echo "ID=$ID"; [ "$ID" != none ] && simplex memory retire "$ID" --reason "checklist 095 test preference, not real" || echo "nothing to retire"
      ```
      Pass: `ID=<a number>` then `OK retired #<that number>: checklist 095 test preference, not
      real` — or `ID=none` then `nothing to retire` if B1 wrote nothing (expected either way;
      write which one: ____).
      Fail: `ERROR …`. Paste it.

## C. Cadence follow-up rows (measurement only)

- [ ] **C1.**
      ```
      python -c "import sqlite3; c=sqlite3.connect('file:database/hooks.db?mode=ro', uri=True); print(c.execute(\"select outcome, reason, created_at from hook_events where check_name='cadence_followup' order by id desc limit 5\").fetchall())"
      ```
      Pass: either `[]` (no cadence demand has fired since this shipped — expected, do not
      report; the row appears two prompts after the next `[protocol-gate: cadence]`), or rows
      with outcome `written` or `ignored` and reason `prompts_after=<n>`.
      <!-- src: protocol_gate.py cadence_followup -->
      Fail: any other outcome value. Paste the list.

---

## Known limits

- The detector is deliberately generous inside the directive shapes: "don't do anything yet,
  this is just a question" fires too, and the demand says "if it is not one, ignore this
  line". That is the accepted cost (one line) of catching real corrections; A4 bounds the
  frequency.
- The throttle (one detection per 3 prompts) and the exact re-demand-once behaviour are
  asserted by `tests/test_protocol_gate.py`; B2 observes one branch of it.
- Prompts from other agents (Codex, Hermes) do not pass through this hook — Claude Code only.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` and the venv `python` on PATH for this terminal window |
| `export PYTHONPATH=…` | Lets `python -c "import protocol_gate"` find the gate module; read-only |
| `python -c "… g.match_preference(…)"` | Read-only: runs the detector on one string, no DB, no hooks.db row |
| `python -c "… conversation_history.db?mode=ro …"` | Read-only replay of the detector over stored prompts (~1 s) |
| `python -c "… hooks.db?mode=ro …"` | Read-only: hook event rows |
| a Claude Code session prompt | **Runs every UserPromptSubmit hook** (recall, gate, subconscious) and costs model tokens like any prompt |
| `simplex memory retire ID --reason "…"` | **Writes memory.db**: closes the entry, reason on the row |

Nothing here writes anything unless a step says so.
