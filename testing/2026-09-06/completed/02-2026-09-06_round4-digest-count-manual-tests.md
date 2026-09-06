# Round 4 — digest open-ticket count on animal-town (SIMP-D2-058)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file back.
SIMP-D2-058 is the last ticket waiting on you; it closes on your marks.

**Verified against:** animal-town 8128ed7 (2026-09-06, develop merged in)
**Covers:** src/utils/agent_skills/memory/session_digest.py

**Why this is possible now.** Last night this check failed with `Open: 50` because the
animal-town branch still ran the old digest code. Develop has now been merged into
animal-town (and into gta4-debug, dlss5, florida-property-tax), so the fixed digest runs
there. Master was not touched.

## Prerequisites

- [ ] Git Bash in the repo with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```

---

## A. The count (SIMP-D2-058)

- [ ] **A1. Switch to animal-town.**
      ```
      simplex project use animal-town
      ```
      Pass: `OK active project: animal-town (branch animal-town)`.

- [ ] **A2. Run the digest and read the `Open:` line** (third line under `## Tickets`).
      ```
      simplex digest
      ```
      Pass: `Open: 211` (or whatever the true count is today, but well over 50).
      Fail: `Open: 50` or `Open: UNAVAILABLE`.

- [ ] **A3. Cross-check the true count.**
      ```
      simplex ticket list --status open --limit 0 --target animal-town
      ```
      Pass: the last line `N of N ticket(s) shown` has the same N as A2's `Open:` number.

- [ ] **A4. The new sections are there too** (same `simplex digest` output as A2):
      a `Pending checklists:` line under the tickets, a `## Unity Pipeline` section (the
      animal-town-only line survived the merge), and at the very bottom a block starting
      `[ref-file: H:/projects/PROJECT_ANIMAL_TOWN/CLAUDE.md.ref injected — 214 lines]`.
      Pass: all three present.

- [ ] **A5. Switch back.**
      ```
      git checkout develop
      ```
      Pass: `Switched to branch 'develop'`.

---

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` on PATH for this terminal window |
| `simplex project use <name>` | `git checkout` of that project's branch; the branch decides which project (and which code) is active |
| `simplex digest` | Prints the session-start digest for the active project |
| `simplex ticket list --status open --limit 0 --target <project>` | Full open-ticket listing for one project; the last line carries the uncapped total |
| `git checkout develop` | Back to the brain's soak branch |

Nothing here writes anything. Safe to rerun.
