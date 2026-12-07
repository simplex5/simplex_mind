# Synthetic line endings - manual tests (DASH-D1-004)

Synthetic fixture: the same small checklist is stored once with CRLF endings and once with no
final newline, so the round trip and the shape check are tested on both.

**Verified against:** 0000000
**Covers:** web/src/checklist/parse.ts, web/src/checklist/export.ts

## Prerequisites

- [ ] `git branch --show-current` prints `develop`.
- [ ] A terminal in the repo:
      ```
      cd ~/projects/simplex_dashboard
      ```

## A. Steps

- [ ] **A1. The first step.**
      ```
      echo one
      ```
      Pass: prints `one`.
      Fail: anything else.

- [ ] **A2. The last step, at the end of the file.**
      Pass: nothing to do.
      Fail: never.
