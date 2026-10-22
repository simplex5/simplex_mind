# Statusline macos — manual tests (SIMP-L3-015)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-10-05_statusline-macos-manual-tests_reviewed.md`. Ticket SIMP-L3-015 closes only on your marks.

**Verified against:** 66d31cdb17ea087ff76e69c19773ba79f28456ec; steps C1 corrected on 2026-10-19 against 0b1b8e2 for later code (SIMP-L3-047)
**Covers:** scripts/statusline.sh
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

## Prerequisites

- [ ] A terminal in `/Users/blackstar/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /Users/blackstar/projects/simplex_mind
      source venv/bin/activate
      ```
      Inside a Claude session the venv is not active: use `! venv/bin/simplex ...` instead
      of `! simplex ...`, and `venv/bin/python` instead of `python`.
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `3210cda` or later.

---

## A. The reference copy works under macOS bash 3.2

All A steps run the repo copy with `/bin/bash` (Apple's bash 3.2, the one Claude Code uses on this Mac).

- [ ] **A1. Branch and path are found (the `\~` bug is gone).**
      ```
      echo '{"model":{"display_name":"Opus 5.5"},"version":"x","workspace":{"current_dir":"'"$PWD"'"},"cost":{"total_cost_usd":0}}' | /bin/bash scripts/statusline.sh | sed 's/\x1b\[[0-9;]*m//g' | grep '^BRANCH'
      ```
      Pass: `BRANCH develop (?N)   PATH ~/projects/simplex_mind` (no backslash before `~`). <!-- src: statusline.sh BRANCH_STR / L3_LINE -->
      Fail: `BRANCH no git   PATH \~/projects/simplex_mind`, which is what it printed before the fix. Paste the line under this box.

- [ ] **A2. Ticket rows appear.**
      ```
      echo '{"model":{"display_name":"Opus 5.5"},"version":"x","workspace":{"current_dir":"'"$PWD"'"},"cost":{"total_cost_usd":0}}' | /bin/bash scripts/statusline.sh | sed 's/\x1b\[[0-9;]*m//g' | grep -E '^(TICKETS|✓|⏳)'
      ```
      Pass: a `TICKETS  simplex_mind  N active   C:… H:… M:… L:…` line, plus `✓  DONE` and/or `⏳ AWAITING YOU` rows with a `feat · bug · impr · task · docs` breakdown. <!-- src: statusline.sh L8_LINE, type_breakdown -->
      Fail: nothing printed (before the fix, projects.yaml was never found, so there were no rows).

- [ ] **A3. Usage comes from the Keychain.** The first command deletes the 60-second usage cache so the script has to fetch the usage again.
      ```
      rm -f ~/.cache/claude-statusline/claude-statusline-usage-cache.json; echo '{"model":{"display_name":"Opus 5.5"},"version":"x","workspace":{"current_dir":"'"$PWD"'"},"cost":{"total_cost_usd":0}}' | /bin/bash scripts/statusline.sh | sed 's/\x1b\[[0-9;]*m//g' | grep -E '^(BLOCK|WEEK)'
      ```
      Pass: both lines show a value after `RESETS` (e.g. `RESETS  4h`), and the WEEK percentage matches your real weekly usage. <!-- src: statusline.sh CREDS_JSON Keychain fallback -->
      Fail: `RESETS` followed by nothing on both lines (no token found, which is what happened before the fix). macOS may ask whether `security` can read "Claude Code-credentials". If it does, choose Allow or Always Allow and note it here.

## B. The live copy is the fixed one

- [ ] **B1. `~/.claude/statusline.sh` matches the repo copy.**
      ```
      cmp scripts/statusline.sh ~/.claude/statusline.sh && echo IDENTICAL
      ```
      Pass: `IDENTICAL`.
      Fail: `differ: byte …`. Your previous script is saved as `~/.claude/statusline.sh.bak-20261005-114139`.

- [ ] **B2. The status bar in Claude Code shows the develop layout.** Look at the status bar under this session's prompt (send any message to refresh it).
      Pass: MODEL/CONTEXT, PROJECT/ELAPSED, BRANCH/PATH, IN/OUT, BLOCK, WEEK, then TICKETS with DONE / AWAITING YOU rows.
      Fail: `BRANCH no git`, a `\~` in PATH, or no TICKETS row.
      **Expected, do not report:** the old one-line `⏳ AWAITING YOUR CHECKLISTS` view with `[checklist NN]` numbers is gone. The develop copy you pushed replaced it with DONE / AWAITING YOU rows counted per ticket type (SIMP-D2-141).

## C. Tests

- [ ] **C1. The repo's statusline tests pass.**
      ```
      venv/bin/python -m pytest tests/test_statusline.py
      ```
      Pass: `7 passed in` <!-- src: tests/test_statusline.py, seven tests since 0ff69f2 -->.
      Fail: any `failed` or `error`.

---

## Known limits

- The Linux and Windows file-based token path is unchanged but not re-tested here (D2 covers it in the 2026-10-03 checklist).
- macOS bash 3.2 was checked with `bash -n` and the renders above only. No other bash-4-only constructs were found in a grep scan.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` on PATH for this terminal window |
| `/bin/bash scripts/statusline.sh` | Renders the statusline from sample JSON; A3 makes one usage call to api.anthropic.com (free) |
| `cmp …` | Byte-compares the repo copy and the live copy |
| `venv/bin/python -m pytest tests/test_statusline.py` | Runs the statusline tests |

Nothing here writes anything except A3, which deletes the usage cache file.
