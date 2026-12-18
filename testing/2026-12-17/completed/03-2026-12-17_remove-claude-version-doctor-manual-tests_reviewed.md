> Waived by the user on 2026-12-18: "waive it close the ticket". PRE2, A1-A3 passed in empty-shell agent pass (4/7 marked in runner) and live simplex doctor + stop-hook verified on D1.

# Remove claude version doctor — manual tests (SIMP-D1-320)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `03-2026-12-17_remove-claude-version-doctor-manual-tests_reviewed.md`. Ticket SIMP-D1-320 closes only on your marks.

**Verified against:** 61d03c6cb460c5a79ebfcf61e426b78b2436360d
**Covers:** src/utils/agent_skills/doctor.py,src/utils/agent_skills/_common.py,tests/test_doctor.py,src/utils/agent_skills/manifest.md,database/memory/systems.md,SETUP.md,SETUP-WINDOWS.md,HUMAN_INSTRUCTIONS.md,docs/project-layer-spec.md
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

## Prerequisites

- [ ] A terminal in `/home/simplex/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /home/simplex/projects/simplex_mind
      source venv/bin/activate
      ```
      Inside a Claude session the venv is not active: use `! venv/bin/simplex ...` instead
      of `! simplex ...`, and `venv/bin/python` instead of `python`.
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `61d03c6` or later.

---

## A. Doctor check removal and post-merge Hermes cleanups

- [ ] **A1. `simplex doctor` runs healthy with no `claude code:` check line.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      OUT=$(simplex doctor)
      echo "$OUT" | grep -E "^RESULT:|claude code:" || true
      echo "CLAUDE_LINES=$(echo "$OUT" | grep -c "claude code:" || true)"
      ```
      Pass: `RESULT: HEALTHY` appears <!-- src: src/utils/agent_skills/doctor.py main --> and `CLAUDE_LINES=0` (before SIMP-D1-320, `claude code: verified against ...` appeared and `CLAUDE_LINES` was `1`).
      Fail: `CLAUDE_LINES` is not `0`, or `RESULT:` is missing or reports `UNHEALTHY`. Paste the output under this box.

- [ ] **A2. Doctor test suite passes, including the removal regression test.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      TMPDIR=/tmp pytest tests/test_doctor.py
      ```
      Pass: ends with `153 passed in` <!-- src: tests/test_doctor.py test_claude_code_version_check_removed --> and exit code 0.
      Fail: any test fails, skips, or `153 passed in` does not appear. Paste the failure under this box.

- [ ] **A3. Retired Hermes sync cron, worktree, and `trusted_project_dirs` entry are gone while live Hermes wiring is intact.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      echo "CRON_SYNC=$(crontab -l 2>/dev/null | grep -c 'hermes_sync.py' || true)"
      echo "WORKTREE_DIR=$(test -e /home/simplex/projects/simplex_mind-hermes && echo PRESENT || echo GONE)"
      echo "CFG_OLD=$(grep -c 'simplex_mind-hermes' "$HOME/.hermes/config.yaml" || true)"
      python scripts/hermes_setup.py | tail -n 1
      ```
      Pass: prints `CRON_SYNC=0`, `WORKTREE_DIR=GONE`, `CFG_OLD=0`, and `OK nothing to change` <!-- src: scripts/hermes_setup.py main -->.
      Fail: any count is non-zero, `WORKTREE_DIR=PRESENT`, or `hermes_setup.py` does not end with `OK nothing to change`. Paste the output under this box.

---

## B. Live check for you

- [ ] **B1. Confirm `simplex doctor` output looks right in your own terminal.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      simplex doctor
      ```
      Pass: you see `RESULT: HEALTHY` with no `claude code:` warning line, and the remaining lines match your machine.
      Fail: the Claude Code version warning still appears or another check looks wrong. Paste what you saw under this box.

---

## Known limits

- Accepted limit (SIMP-D1-320 F1): Minor (reviewer): `src/utils/agent_skills/_common.py:6` module docstring still mentions `verified version` after `CLAUDE_CODE_VERIFIED_VERSION` was removed — cosmetic docstring only, no runtime or doctor behaviour affected.
- Not tested on Windows / macOS: `simplex doctor` output and `SETUP-WINDOWS.md` bootstrap wording on native Windows or macOS machines.
- Future Claude Code CLI changes to hook payloads or transcript record shapes are no longer flagged proactively by a `simplex doctor` version warning (user decision `SIMP-M-D1-399`).

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` and `pytest` on PATH for this terminal window (no spend) |
| `simplex doctor` | Runs the brain's 40 health checks (read-only, no spend) |
| `TMPDIR=/tmp pytest tests/test_doctor.py` | Runs the 153 doctor unit tests (read-only, no spend) |
| `python scripts/hermes_setup.py` | Dry-runs the Hermes wiring check against `~/.hermes/config.yaml` (read-only, no spend) |

Nothing here writes anything unless a step says so.
