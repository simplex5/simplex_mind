# Docs match the current simplex_mind

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `06-2026-09-27_docs-sweep-manual-tests_reviewed.md`. Ticket SIMP-D2-139 closes only on your marks.

**Verified against:** 60eb501 — every command below was run as pasted before handing over.
**Covers:** CLAUDE.md, AGENTS.md, AGENT_PROTOCOL.md, README.md, SETUP.md, SETUP-WINDOWS.md, HUMAN_INSTRUCTIONS.md, PRIVACY.md, src/utils/agent_skills/memory/session_digest.py, src/utils/agent_skills/memory/protocol_gate.py
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

What changed: three read-only audits checked every doc's claims against the code, and about 75
fixes went in across 13 docs. The ones you will notice:
- **PRIVACY.md** now says the weekly subconscious audit sends recent prompts to the model
  provider (up to 5 calls of 40 prompts a week), and how to stop it. It used to say nothing
  leaves the machine.
- **`simplex bench`**, your decline form (SIMP-D2-136), and this pass's fixes are documented.
- **Linux cron lines** are one line each (crontab has no line continuation) with a literal PATH
  placeholder (crontab does not expand `$HOME`). Still untested on Linux — SIMP-D2-131.

Two code changes rode along: the "…and N more" line now points at the full waiting-ticket list
(the old pointer, `simplex checklist audit`, missed the 46 waiting Animal Town tickets that have
no checklist), and the retire-sweep reminders ask for your proposal table instead of "walk the
user through by rule".

## Prerequisites

- [ ] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `60eb501` or later.

---

## A. The two code changes

- [ ] **A1. Their tests pass.**
      ```
      python -m pytest tests/test_protocol_gate.py tests/test_session_digest.py
      ```
      Pass: the last line starts with `51 passed in`.
      Fail: any `failed`.

- [ ] **A2. Against Animal Town's real tickets (read-only), the "more" line now points at the ticket list.**
      ```
      python -c "import sys; sys.path[:0]=['src/utils/agent_skills','src/utils/agent_skills/memory']; import session_digest as d; d._get_active=lambda: {'name': 'animal-town'}; t=d.generate_digest().split(chr(10)+'## Recent')[0]; print([l for l in t.split(chr(10)) if l.startswith('  …and')])"
      ```
      Pass: `['  …and 66 more — run `simplex ticket list --status pending_user_verification --limit 0`']` <!-- src: session_digest.py generate_digest -->
      Fail: the line ends in `simplex checklist audit` (old wording), or `[]`.
      **Expected — do not report:** 66 can differ if Animal Town tickets were parked or closed since; it is the waiting total minus 50.

- [ ] **A3. That command really lists all of them** (guard, true before and after).
      ```
      simplex ticket list --status pending_user_verification --limit 0 --target animal-town | tail -1
      ```
      Pass: `116 of 116 ticket(s) shown` (same caveat about the number).
      Fail: `50 of 116` or a truncation banner.

- [ ] **A4. The retire-sweep reminder asks for the proposal table** (fed a fake one-entry queue in a temp folder; your real queue is not touched).
      ```
      python -c "import sys,json,tempfile,pathlib; sys.path[:0]=['src/utils/agent_skills','src/utils/agent_skills/memory']; import protocol_gate as g; p=pathlib.Path(tempfile.mkdtemp())/'sweep.json'; p.write_text(json.dumps({'pending':[{'id':1}]})); g.SWEEP_STATE=p; print(g.check_sweep({'once':[]}))"
      ```
      Pass: one line containing `Render the MANDATORY proposal table for the user this session (simplex memory sweep --review --json`. <!-- src: protocol_gate.py check_sweep -->
      Fail: the line says `Walk the user through them by rule`.

## B. The docs

- [ ] **B1. Your decline rule is written into all three instruction files.**
      ```
      grep -c "Declined before anything ships" CLAUDE.md AGENTS.md AGENT_PROTOCOL.md
      ```
      Pass: `CLAUDE.md:1`, `AGENTS.md:1`, `AGENT_PROTOCOL.md:1`.
      Fail: any `:0`.

- [ ] **B2. The README feature list has the bench.**
      ```
      grep -c "^- \*\*Agent bench\*\*" README.md
      ```
      Pass: `1`.
      Fail: `0`.

- [ ] **B3. Read PRIVACY.md's "Where it does NOT go" section. This box is your judgement.**
      ```
      sed -n '/^## Where it does NOT go/,/^## How to remove/p' PRIVACY.md
      ```
      Pass: it tells you plainly that the weekly audit sends prompts to the model provider, how
      much, and how to stop it — and nothing in it contradicts that.
      Fail: anything that reads as untrue or unclear — paste the sentence.

- [ ] **B4. Skim the README "What's included" list as a newcomer would. Judgement box.**
      ```
      sed -n "/^## What's included/,/^## Installation/p" README.md
      ```
      Pass: nothing describes a feature that no longer exists (autotune, "nothing leaves the machine") and `simplex bench` is there.
      Fail: paste any line that reads wrong.

---

## Known limits

- About 75 edits went in; this checklist samples the ones you would notice. The rest were checked
  mechanically: every `simplex …` command named in any doc exists in the CLI (checked before
  handing over), and the full suite passes (476).
- The Linux cron instructions are corrected on paper only; nobody has run them (SIMP-D2-131).
- Unity-specific content still sitting in develop's agent files was left alone (SIMP-D2-119).
- `animal-town` does not get any of this until the held develop merge.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` and the venv `python` on PATH for this window |
| `python -m pytest tests/…` | The named test files; no spend |
| `python -c "… session_digest …"` | Renders the digest in memory; reads the ticket DBs, writes nothing |
| `python -c "… protocol_gate … check_sweep …"` | Calls the gate's sweep check on a fake queue in your temp folder |
| `simplex ticket list --status pending_user_verification --limit 0 --target animal-town` | Lists Animal Town's waiting tickets; read-only |
| `grep` / `sed -n` | Read-only searches and section prints |

Nothing here writes anything except one small temp file in A4. No model calls, no pushes.
