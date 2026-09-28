# Digest awaiting list says what it hides

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `05-2026-09-27_digest-awaiting-more-line-manual-tests_reviewed.md`. Ticket SIMP-D2-135 closes only on your marks.

**Verified against:** 46038f2 — every command below was run as pasted before handing over; A2 and A3 re-run after the 2026-09-27 correction (both now read only the digest's ticket section).
**Covers:** src/utils/agent_skills/memory/session_digest.py
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).
Stay on `develop` for every step. A2 reads Animal Town's ticket database without switching
branches, so `animal-town` is not touched (your rule until the develop merge).

What changed: the session-start summary lists the tickets waiting for your checklist marks, but
it stops at 50 rows. Animal Town has 116 waiting, so 66 never showed and nothing said so. The
list still stops at 50, and now ends with one line: `…and 66 more — run `simplex checklist audit``.
When everything fits, nothing is added.

## Prerequisites

- [ ] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `46038f2` or later.

---

## A. The awaiting list

- [ ] **A1. The digest tests pass, including the two new ones.**
      ```
      python -m pytest tests/test_session_digest.py
      ```
      Pass: the last line starts with `25 passed in`.
      Fail: any `failed`, or `23 passed` (the new tests are missing — wrong branch or not pulled).

- [ ] **A2. Rendered against Animal Town's real tickets (read-only), the list shows 50 rows and then says how many more there are.**
      ```
      python -c "import sys; sys.path[:0]=['src/utils/agent_skills','src/utils/agent_skills/memory']; import session_digest as d; d._get_active=lambda: {'name': 'animal-town'}; out=d.generate_digest().split(chr(10)+'## Recent')[0]; lines=out.split(chr(10)); i=[n for n,l in enumerate(lines) if l.startswith('AWAITING')][0]; j=[n for n,l in enumerate(lines) if 'more — run' in l]; print(lines[i]); print('rows shown:', (j[0] if j else len(lines))-i-1); print(lines[j[0]] if j else 'NO MORE LINE')"
      ```
      Pass: three lines — `AWAITING YOUR CONFIRMATION (user-reported fixes — please test):`, then `rows shown: 50`, then `  …and 66 more — run `simplex checklist audit``. <!-- src: session_digest.py generate_digest (hidden = pending_total - rows) -->
      Fail: `NO MORE LINE` — that is the old behaviour, 66 tickets silently missing.
      **Expected — do not report:** the number can differ from 66 if Animal Town tickets were parked or closed since 2026-09-27; it must equal the Animal Town waiting total minus 50.

- [ ] **A3. Guard: when everything fits, no line is added.** `develop`'s own list is short.
      ```
      python -c "import sys; sys.path[:0]=['src/utils/agent_skills','src/utils/agent_skills/memory']; import session_digest as d; t=d.generate_digest().split('## Tickets')[1].split(chr(10)+'## ')[0]; print('develop ticket section more-lines:', sum(1 for l in t.split(chr(10)) if l.startswith('  …and')))"
      ```
      Pass: `develop ticket section more-lines: 0`.
      Fail: `1` or more — the line appears even though nothing is hidden.
      **Corrected 2026-09-27 after your round:** the first version searched the whole digest and printed `True`, because memory #495 (written after the dry-run, describing this fix) shows up under Recent Decisions. The check now reads only the ticket section.
      This step does not prove the change; it proves the change does not add noise.

---

## Known limits

- Animal Town sessions will show the new line only after `develop` is merged into
  `animal-town` (merges are on hold, your call). A2 shows the same output early by pointing
  develop's code at Animal Town's ticket database.
- The digest's HIGH and CRITICAL ticket lists come from the same 50-row query; they are sorted by
  priority first, so they are complete unless a project has more than 50 critical+high tickets
  (Animal Town has 12). Not changed here.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts the venv `python` on PATH for this window |
| `python -m pytest tests/test_session_digest.py` | The digest's tests; no spend |
| `python -c "… session_digest …"` | Renders the session-start digest in memory and prints part of it; reads the ticket databases, writes nothing |

Nothing here writes anything. No model calls, no pushes.
