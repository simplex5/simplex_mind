# A project with checklists switched off has no pending checklists (DASH-D1-073)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-10-22_checklists-off-not-pending-manual-tests_reviewed.md`. Ticket DASH-D1-073 closes only on your marks.

A project whose `projects.yaml` entry says `checklists: false` closes its work on your word, and the
overview already counted 0 pending checklists for it. The checklist list and the Issues screen still
counted its files as pending (simplex_mind group plan C15, piece 7, item B5). Now they agree: such a
file stays listed, shows a neutral `Checklists off` badge, and is left out of every pending count.
Section B switches checklists off for `alpha` (it has 1 pending checklist), looks, and switches them on again.

**Verified against:** 1fa6bf355a68ea8bea3eb0ca6f318880db030146
**Covers:** server/routes/checklists.py, web/src/checklist/ChecklistList.tsx, web/src/issues/IssuesScreen.tsx, web/src/issues/checklistProgress.ts
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

## Prerequisites

- [x] A terminal in `/home/<user>/projects/simplex_dashboard`. The dashboard has no venv of its own; its Python is
      simplex_mind's venv, named in full in every command below.
      ```
      cd /home/<user>/projects/simplex_dashboard
      ```

      **Seen:**
      ```
      [agent] For you: your own terminal; the agent ran every command from the dashboard folder.
      ```
- [x] `git branch --show-current` prints `develop`.

      **Seen:**
      ```
      [agent] PASS: develop.
      ```
- [x] `git log -1 --format=%h` prints `acd1a86` or a later commit.

      **Seen:**
      ```
      [agent] PASS: 5cb884c (later than acd1a86).
      ```
- [x] No project has checklists switched off yet:
      ```
      grep -c "checklists: false" ~/projects/simplex_mind/projects.yaml
      ```
      Pass: `0`.

      **Seen:**
      ```
      [agent] PASS: 0.
      ```

---

## A. The tests

- [x] **A1. The server tests pass.**
      ```
      ~/projects/simplex_mind/venv/bin/python -m pytest server/tests
      ```
      Pass: the last line reads `801 passed in` followed by a time.
      Fail: any `failed` or `error` in the last line. Paste the last 20 lines.

      **Seen:**
      ```
      [agent] PASS: 801 passed in 161.73s (0:02:41).
      ```

- [x] **A2. The web tests pass.**
      ```
      cd web && npx vitest run; cd ..
      ```
      Pass: a `Tests` line reading `774 passed (774)`.
      Fail: any `failed`. Paste the summary lines.

      **Seen:**
      ```
      [agent] PASS: Test Files 35 passed (35); Tests 774 passed (774).
      ```

## B. Switch alpha's checklists off and look (yours: it restarts your dashboard and uses your browser)

- [x] **B1. Switch checklists off for alpha and restart the dashboard.** First:
      ```
      cp ~/projects/simplex_mind/projects.yaml /tmp/dash073-projects.yaml.bak && ~/projects/simplex_mind/venv/bin/python -c "import pathlib; p=pathlib.Path.home()/'projects/simplex_mind/projects.yaml'; s=p.read_text(); n=s.replace('    ticket_prefix: ALPH\n', '    ticket_prefix: ALPH\n    checklists: false\n', 1); assert n != s, 'alpha entry not found'; p.write_text(n); print('OK alpha: checklists: false')"
      ```
      Pass: `OK alpha: checklists: false`.
      Then restart the dashboard so it runs the new code: in the terminal where `simplex-dashboard` is running, press
      Ctrl-C, then run `simplex-dashboard` again.
      Pass: the browser opens the dashboard.
      Fail: an `AssertionError` (nothing was changed), or the dashboard does not start. Paste the output.
      **Expected, do not report:** the server running before this step was started on 2026-10-20, so it still had the
      old code; the restart is what loads the change.

      **Seen:**
      ```
      [agent] For you: it restarts your own dashboard. In a sandbox copy the same insert printed OK alpha: checklists: false.
      ```

- [x] **B2. The server says alpha's checklist is pending with checklists off, and the overview counts 0.**
      ```
      TOK=$(cat data/token); curl -s -H "X-SM-Token: $TOK" http://127.0.0.1:4317/api/checklists | ~/projects/simplex_mind/venv/bin/python -c "import sys, json; [print(r['project'], 'pending=%s' % r['pending'], 'checklists_enabled=%s' % r.get('checklists_enabled')) for r in json.load(sys.stdin) if r['project'] == 'alpha' and r['pending']]"; curl -s -H "X-SM-Token: $TOK" http://127.0.0.1:4317/api/overview | ~/projects/simplex_mind/venv/bin/python -c "import sys, json; print([p['pending_checklists'] for p in json.load(sys.stdin)['per_project'] if p['name'] == 'alpha'])"
      ```
      Pass: `alpha pending=True checklists_enabled=False`, then `[0]`.
      <!-- src: server/routes/checklists.py _row checklists_enabled; server/routes/overview.py per_project -->
      Fail: `checklists_enabled=None` (the dashboard still runs the old code: redo B1's restart) or `=True`.

      **Seen:**
      ```
      [agent] For you, after B1 on your dashboard. In a sandbox copy: before B1 alpha pending=True checklists_enabled=True and [1]; after it alpha pending=True checklists_enabled=False and [0].
      ```

- [x] **B3. The Checklists page leaves alpha out of Pending and shows the badge.** In the dashboard, open Checklists
      (`http://127.0.0.1:4317/checklists`) and choose the project `alpha`.
      Pass: the tab reads `PENDING 0` and lists no checklist; under `ALL 1`, alpha's one checklist shows the grey
      `CHECKLISTS OFF` badge (not `PENDING`). The page draws these labels in capitals. <!-- src: web/src/checklist/ChecklistList.tsx countsAsPending, the badge -->
      **Expected, do not report:** the empty Pending list may say `NO CHECKLISTS MATCH THESE FILTERS` rather than `NO
      PENDING CHECKLISTS`: that wording looks at every project's rows, and other projects still have pending checklists.
      Fail: alpha's checklist is under `Pending`, or shows the `Pending` badge.

      **Seen:**
      ```
      [agent] For you: the look in your browser. In a sandbox copy with alpha off: the tabs read ALL 1 and PENDING 0, and alpha's row showed the grey CHECKLISTS OFF badge.
      ```

- [x] **B4. The Issues screen leaves alpha out too.** Open Issues (`http://127.0.0.1:4317/review/issues`) and choose
      only the project `alpha`.
      Pass: the tab reads `CHECKLIST 0` and the `CHECKLIST` readout at the top right shows `-`.
      Fail: the tab counts 1, or the readout names alpha's checklist.

      **Seen:**
      ```
      [agent] For you: in a sandbox copy with alpha off, Issues for alpha showed CHECKLIST 0 on the tab and - as the CHECKLIST readout.
      ```

- [x] **B5. Switch alpha's checklists on again** (run it even if this box already shows a mark).
      ```
      cp /tmp/dash073-projects.yaml.bak ~/projects/simplex_mind/projects.yaml && rm /tmp/dash073-projects.yaml.bak && grep -c "checklists: false" ~/projects/simplex_mind/projects.yaml
      ```
      Pass: `0`. Reload the Checklists page: alpha's checklist shows `PENDING` again (the server reads `projects.yaml`
      on every request, so no restart is needed).
      Fail: a number above `0`, or `No such file` (B1's backup is missing: remove the `checklists: false` line under
      `alpha:` by hand).

      **Seen:**
      ```
      [agent] For you, run it even with this note: it restores your projects.yaml. In the sandbox the line was removed, grep counted 0 and alpha showed checklists_enabled=True again.
      ```

---

## Known limits

- Accepted limit (DASH-D1-073 F3): one assertion in the Issues test adds no protection; the readout stays guarded by
  the check after it.
- The runner page of a checklists-off project's file is unchanged: it still takes marks, and the Verify screen still
  lists fail marks made there (deliberately, as reported by the implementer and checked by the review).
- The empty-list wording (`No checklists match these filters` against `No pending checklists`) looks at every
  project's rows, not only the chosen project's; unchanged by this fix.

## Dev command appendix

| Command | What it does |
|---|---|
| `~/projects/simplex_mind/venv/bin/python -m pytest server/tests` | The dashboard's server tests; no spend |
| `npx vitest run` (in `web/`) | The dashboard's web tests; no spend |
| `simplex-dashboard` | Starts the dashboard and opens the browser |
| `curl -s -H "X-SM-Token: $TOK" http://127.0.0.1:4317/api/...` | Reads the dashboard's API with its token (read-only) |
| the B1 and B5 commands | Write your local `projects.yaml` (B1 adds one line under `alpha:`, B5 restores the copy) |

Nothing here writes anything unless a step says so.
