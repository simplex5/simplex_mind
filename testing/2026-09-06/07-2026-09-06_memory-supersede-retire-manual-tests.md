# Memory supersede retire — manual tests (SIMP-D2-093)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `07-2026-09-06_memory-supersede-retire-manual-tests_reviewed.md`. Ticket SIMP-D2-093 closes only on your marks.

**Verified against:** 8bcde7d3dd8a6fd3960c84140706ce6a7d30e2ff (dirty)
**Covers:** src/utils/agent_skills/memory/memory_db.py,src/utils/agent_skills/memory/memory_write.py,src/utils/agent_skills/memory/memory_retire.py,src/utils/agent_skills/memory/memory_read.py,src/utils/agent_skills/memory/memory_recall.py,src/utils/agent_skills/memory/distiller.py,src/utils/agent_skills/memory/session_digest.py,src/simplex_cli/cli.py
**Branch under test:** feature/SIMP-D2-093-memory-hygiene — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

## Prerequisites

- [ ] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`.
- [ ] `git branch --show-current` prints `feature/SIMP-D2-093-memory-hygiene`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `8bcde7d` or later.

---

## A. <section name>

- [ ] **A1. <what this step proves>.**
      ```
      <exact command>
      ```
      Pass: `<expected output, quoted from code — cite <!-- src: file symbol -->>`.
      Fail: `<what failure looks like>`. Paste the line under this box.
      Where the value comes from: <e.g. "the id is the first token of the DISTILLED line in A1">

<!-- expected-but-looks-like-a-bug callouts go next to the step they affect -->

---

## Known limits

- <what this checklist does not cover, so it is not mistaken for covered>

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` on PATH for this terminal window |
| `<command used above>` | <one line; call out any spend> |

Nothing here writes anything unless a step says so.
