# Board filter profiles

This covers your filter profiles (DASH-D1-065), as you described them: Board only, a saved filter
setup for debugging and other work, with the project saved if you choose. A profile keeps the
Board's chips, Filter text and each column's sort and chips. The one you choose stays in the address
as `profile=…`, reads `· changed` when you move a filter, and Update saves the change. Run it in the
dashboard's checklist runner and press Send back, or mark this file by hand and send it back as
`04-2026-10-18_board-profiles-manual-tests_reviewed.md`. DASH-D1-065 closes only on your marks.

**This checklist writes.** It saves two test profiles named `test bugs` and `all critical` into the
dashboard's own `data/board-profiles.json` and deletes them again in A9. Nothing touches a ticket,
memory or checklist.

**Verified against:** 42c53e9
**Covers:** web/src/screens/boardProfiles.tsx, web/src/screens/BoardScreen.tsx, server/routes/board_profiles.py
**Branch under test:** develop of `~/projects/<user>_dashboard`. This check is only valid on a
checkout that carries that code; another branch runs different code.

**Two tabs.** Keep this checklist open in the runner in your first tab and mark it there. Do every
step in a **second tab**, so A2's reload does not reload the runner.

## Prerequisites

The dashboard has no venv of its own; nothing has to be activated. The repository has no remote,
so there is nothing to pull.

- [x] **P1. The dashboard folder is on develop at the tested commit or later.**
      ```
      cd /home/<user>/projects/<user>_dashboard && git branch --show-current && git log -1 --format=%h
      ```
      Pass: the first line is `develop`, the second `42c53e9` or a later commit.
      Fail: another branch name, or an older commit. Paste both lines.

      **Seen:**
      ```
      [agent] PASS: sandbox copy: git -C $DS branch --show-current -> develop; log -1 -> f572335; git merge-base --is-ancestor 42c53e9 HEAD -> true (f572335 is later than 42c53e9).
      ```
- [x] **P2. The dashboard is restarted, so the profiles route exists.** In the terminal where
      `<user>-dashboard` runs, press Ctrl-C, then start it again:
      ```
      <user>-dashboard
      ```
      Pass: possibly `building the web app` first, then
      `<user>-dashboard: running on http://127.0.0.1:4317, press Ctrl-C to stop`, and the
      browser opens the dashboard.
      <!-- src: bin/<user>-dashboard say "building the web app"; say "running on $BASE, press Ctrl-C to stop" -->
      Fail: `already running on http://127.0.0.1:4317` (the old server is still up: stop it in
      its own terminal first), or an error. Paste the output.

      **Seen:**
      ```
      [agent] For you: the sandbox server was started as `python -m server --port 4403` on a fresh `npm run build`; the bin/<user>-dashboard lines this step quotes were not exercised, so your own restart is the step.
      ```
- [x] **P3. No profiles yet.**
      ```
      cat /home/<user>/projects/<user>_dashboard/data/board-profiles.json 2>/dev/null || echo "no profiles file"
      ```
      Pass: `no profiles file`, or `[]`.
      Fail: profiles named `test bugs` or `all critical` are already there (an earlier run): delete
      them on the Board first. Paste the output.

      **Seen:**
      ```
      [agent] PASS: `cat $DS/data/board-profiles.json 2>/dev/null || echo "no profiles file"` -> `no profiles file` (sandbox data/, not yours).
      ```

---

## A. Save, change, update, apply, rename, delete

- [x] **A1. Save a profile with its project.** In the second tab paste and press Enter:
      ```
      http://127.0.0.1:4317/board?project=<user>_dashboard&type=bug
      ```
      The toolbar has a `PROFILES` menu reading `No profile` and a `SAVE AS PROFILE` button. Click
      `SAVE AS PROFILE`. In the dialog, leave Name empty and click `SAVE` first, then type
      `test bugs` and click `SAVE`.
      Pass: the first Save shows `REQUIRED: WRITE A NAME` under Name and keeps the dialog open; the
      `Save the project with it` box is ticked; after the second Save a toast reads
      `Profile test bugs saved`, the menu reads `test bugs`, and the address gains
      `&profile=bp…` (an id).
      <!-- src: web/src/screens/boardProfiles.tsx NAME_REQUIRED, SAVE_PROJECT, create: toast "Profile " + name + " saved", PROFILE_KEY -->
      Fail: the menu stays on `No profile`, or the address has no `profile=`. Paste the address.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4403, /board?project=<user>_dashboard&type=bug: menu `No profile`, button `SAVE AS PROFILE`. Empty Save: dialog stays open with `REQUIRED: WRITE A NAME` under NAME*; `Save the project with it` checkbox checked (enabled). Name `test bugs`, Save: toast `Profile test bugs saved`, menu `test bugs`, address gains `&profile=bp20261018T214551-2a4328`.
      ```
- [x] **A2. A reload keeps it.** Press F5.
      Pass: the same address with `profile=`; the menu still reads `test bugs`; the `Bug` tag is
      still chosen.
      Fail: the menu is back at `No profile`. Paste the address.

      **Seen:**
      ```
      [agent] PASS: reload: address /board?project=<user>_dashboard&type=bug&profile=bp20261018T214551-2a4328, menu `test bugs`, chosen tag `Bug`.
      ```
- [x] **A3. A change marks it.** Click `+ CRITICAL` in the PRIORITY group.
      Pass: the menu reads `test bugs · changed`; an `UPDATE` button appears beside `RENAME` and
      `DELETE`.
      <!-- src: web/src/screens/boardProfiles.tsx CHANGED " · changed"; Update only while changed (R-D50) -->
      Fail: no `· changed`, or no `UPDATE`. Paste what the menu reads.
      > Expected, do not report: while it is changed, the open menu lists `test bugs · changed` and
      > `test bugs` both; the first is only a label.

      **Seen:**
      ```
      [agent] PASS: +CRITICAL: menu `test bugs · changed`; profile bar buttons `SAVE AS PROFILE, UPDATE, RENAME, DELETE`. Open menu options: `No profile / test bugs · changed / test bugs` (the expected-do-not-report case).
      ```
- [x] **A4. Choosing it again brings back what it saved.** Open the PROFILES menu and choose
      `test bugs`.
      Pass: the `Critical` tag is gone, `Bug` stays; the menu reads `test bugs` without `· changed`;
      `UPDATE` is gone.
      Fail: Critical stays. Paste the address.

      **Seen:**
      ```
      [agent] PASS: chose `test bugs`: tags `Bug` only (Critical gone), menu `test bugs` without `· changed`, buttons `SAVE AS PROFILE, RENAME, DELETE` (UPDATE gone).
      ```
- [x] **A5. Clear all keeps the profile chosen.** Click `+ HIGH`, then `CLEAR ALL`.
      Pass: every chip is a `+` chip and Project reads `All projects`; the address still has
      `profile=`; the menu reads `test bugs · changed`. Then choose `test bugs` in the menu: Project
      is `<user>_dashboard` and `Bug` is chosen again.
      <!-- src: web/src/screens/filters.tsx Clear all leaves profile (not a filter); boardProfiles.tsx apply -->
      Fail: Clear all drops `profile=`, or choosing it does not restore the project. Paste the address.

      **Seen:**
      ```
      [agent] PASS: +HIGH then CLEAR ALL: no chosen chip, Project `All projects`, address /board?profile=bp20261018T214551-2a4328, menu `test bugs · changed`. Choosing `test bugs`: Project `<user>_dashboard`, tag `Bug`, address ...&type=bug&project=<user>_dashboard.
      ```
- [x] **A6. Update saves the change.** Click `+ CRITICAL`, then `UPDATE`.
      Pass: a toast `Profile test bugs updated`; the menu reads `test bugs` without `· changed`.
      Fail: an error toast, or `· changed` stays. Paste the toast.

      **Seen:**
      ```
      [agent] PASS: +CRITICAL, UPDATE: toast `Profile test bugs updated`, menu `test bugs` (no `· changed`), UPDATE gone. File then held query `priority=critical&type=bug`, project <user>_dashboard.
      ```
- [ ] **A7. A profile without a project keeps the project you are on.** Choose `All projects` in
      Project, click `+ CRITICAL`, then `SAVE AS PROFILE`.
      Pass: in the dialog `Save the project with it` is unticked and greyed. Name it `all critical`
      and Save. Then choose `<user>_mind` in Project, and choose `all critical` in the PROFILES menu:
      Project stays `<user>_mind` and `Critical` is chosen.
      Fail: the box can be ticked with All projects, or applying `all critical` changes the project.
      Paste the address.

      **Seen:**
      ```
      [agent] FAIL (CHECKLIST STALE): after A6, Critical is already chosen (A6 clicked +CRITICAL and saved it), and choosing `All projects` keeps the chips (address /board?profile=...&type=bug&priority=critical, tags `Critical,Bug`), so there is no `+ CRITICAL` chip to click (0 found). The rest held when continued without that click: Save as profile dialog checkbox unchecked and disabled (could not be ticked); saved `all critical` (toast `Profile all critical saved`); Project <user>_mind, then `all critical` chosen: Project stays `<user>_mind`, `Critical` chosen (plus `Bug`, which the profile also saved because Bug was still set). The step needs the Bug and Critical state named, e.g. Clear all before All projects.
      ```
- [x] **A8. Rename.** Choose `test bugs` in the menu, click `RENAME`, change the name to
      `test bugs 2` and click `SAVE`.
      Pass: a toast `Profile renamed to test bugs 2`; the menu reads `test bugs 2`; the address keeps
      the same `profile=` id.
      <!-- src: web/src/screens/boardProfiles.tsx rename: toast "Profile renamed to " + name -->
      Fail: a new id in the address, or the old name stays. Paste the address.

      **Seen:**
      ```
      [agent] PASS: chose `test bugs`, RENAME to `test bugs 2`, Save: toast `Profile renamed to test bugs 2`, menu `test bugs 2`, address keeps profile=bp20261018T214551-2a4328 (same id).
      ```
- [x] **A9. Delete both (clean up).** With `test bugs 2` chosen click `DELETE`. Then choose
      `all critical` and click `DELETE`.
      Pass: each time a `DELETE PROFILE` dialog reads `Delete the profile <name>. The Board keeps its
      filters as they are.`; after its `DELETE`, a toast `Profile <name> deleted`, `profile=` leaves
      the address, and the menu reads `No profile`.
      <!-- src: web/src/screens/boardProfiles.tsx delete dialog "Delete the profile ", toast "Profile " + name + " deleted" -->
      Fail: the profile stays in the menu, or `profile=` stays. Paste the address.

      **Seen:**
      ```
      [agent] PASS: twice a dialog `DELETE PROFILE` reading `Delete the profile test bugs 2. The Board keeps its filters as they are.` (then `... all critical. ...`); after DELETE: toast `Profile test bugs 2 deleted` / `Profile all critical deleted`, address without profile= (/board?type=bug&priority=critical&project=<user>_dashboard), menu `No profile`; menu options finally only `No profile`. Sandbox cleanup only: a live run makes and deletes its own profiles.
      ```
- [x] **A10. The file is empty again.**
      ```
      cat /home/<user>/projects/<user>_dashboard/data/board-profiles.json
      ```
      Pass: `[]`.
      Fail: a profile is left. Paste the output.

      **Seen:**
      ```
      [agent] PASS: `cat $DS/data/board-profiles.json` -> `[]` (it held the test bugs profile before A9).
      ```

---

## Known limits

- **Board only.** Profiles exist on the Board, as you asked; no other screen has them.
- **No default profile.** The Board opens with no profile chosen. You did not choose one, so none
  was built.
- **Update with All projects selected.** On a profile that saved a project, Update while
  `All projects` is selected saves the profile without one.
- **Two tabs at once.** If a profile was deleted in another tab and you choose a different profile
  while an Update of the deleted one is still answering, your new choice can be dropped from the
  address; choose it again.
- **A failed read.** If the profiles file cannot be read, a line `The profiles could not be read: …`
  shows under the menu until a read succeeds.

## Dev command appendix

| Command | What it does |
|---|---|
| `git branch --show-current`, `git log -1 --format=%h` | P1: shows the branch and commit under test; writes nothing |
| `<user>-dashboard` | P2: builds the web app if its code changed, starts the server on 127.0.0.1:4317, opens the browser |
| Ctrl-C in the `<user>-dashboard` terminal | P2: stops the running server |
| `cat …/data/board-profiles.json` | P3, A10: shows the saved profiles; writes nothing |

The A steps write and then delete two test profiles in the dashboard's own data folder. No step
spends money.
