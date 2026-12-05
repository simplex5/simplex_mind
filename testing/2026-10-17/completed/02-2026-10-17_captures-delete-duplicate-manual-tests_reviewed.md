# Captures delete, duplicate and drag, manual tests (DASH-D1-008, DASH-D1-038)

This checks the three things you reported on the Captures screen: dragging a capture onto another
one no longer adds it again (DASH-D1-008 F9), Delete moves the screenshot itself to the system
trash (F10, your follow-up "send it to the system trash instead"), and the new Duplicate button
(DASH-D1-038). You can run it in the dashboard's checklist runner and Send it back from there, or
mark this file by hand and send it back as
`02-2026-10-17_captures-delete-duplicate-manual-tests_reviewed.md`. Both tickets close only on
your marks.

**Verified against:** 3f484d2c16cbcd6e1667de0a170d81a11ee4be7c
**Corrected:** re-stamped against 3f484d2, the Evidence box on every step (DASH-D1-004, your decision of 2026-10-17): every value a step asks you to note now goes in that step's `EVIDENCE` box, which every step has, marked or not; the `____` blanks and `+ ADD EVIDENCE` clicks are gone. No step was added or renumbered.
**Corrected:** re-stamped against db7a099; every step still matches the code. P1 asks for db7a099; Covers adds web/src/captures/model.ts, which now decides the NEW badge and the `Unassigned` select; the Known limits line on the two double-failure cases is gone, because they were fixed in 2671620 (DASH-D1-008 F18 and F19: a leftover copy goes to the trash, never deleted, and the trash error keeps its cause).
**Covers:** server/captures.py, server/routes/captures.py, web/src/captures/CapturesScreen.tsx, web/src/captures/CapturesProvider.tsx, web/src/captures/model.ts
**Branch under test:** develop of `~/projects/<user>_dashboard`. This check is only valid on a
checkout that carries that code; another branch runs different code.

Steps C2 to C4 move real screenshots from `~/Pictures/Screenshots` to your desktop Trash. Use
throwaway screenshots taken for this test (press PrtSc on anything), not ones you want to keep.

## Prerequisites

The dashboard has no venv of its own; nothing has to be activated.

- [x] **P1. The dashboard folder is on develop at the tested commit or later.**
      ```
      cd /home/<user>/projects/<user>_dashboard && git branch --show-current && git log -1 --format=%h
      ```
      Pass: the first line is `develop`, the second `db7a099` or a later commit.
      Fail: another branch name, or an older commit. Paste both lines.
- [x] **P2. The dashboard is restarted, so its server and pages are the same version.** The server
      running since before this change has no Delete or Duplicate route. In the terminal where
      `<user>-dashboard` runs, press Ctrl-C, then start it again:
      ```
      <user>-dashboard
      ```
      Pass: a line `<user>-dashboard: running on http://127.0.0.1:4317, press Ctrl-C to stop`
      and the browser opens the dashboard.
      <!-- src: bin/<user>-dashboard say "running on $BASE, press Ctrl-C to stop" -->
      Fail: `already running on http://127.0.0.1:4317` (the old server was not stopped: find its
      terminal and stop it first), or an error. Paste the output.
- [x] **P3. The Captures screen shows at least two captures.** Open Captures in the side bar. If
      it shows fewer than two, press PrtSc twice (GNOME saves into `~/Pictures/Screenshots`) and
      wait up to 10 seconds.
      Pass: at least two cards; each new screenshot showed a toast `<its file name> captured`.
      <!-- src: web/src/captures/CapturesProvider.tsx announce: toast(c.name + " captured") -->
      Fail: no card appears after 10 seconds. Paste the watched-folder badge's text.

---

## A. Dragging a capture inside the page does not add it again (F9)

- [x] **A1. Count the cards before dragging.** Write the number of capture cards in this step's Evidence box

      **Seen:**
      ```
      2
      ```
- [x] **A2. Drag one thumbnail onto another and let go.** Press on a card's image, drag it onto
      another card's image and release.
      Pass: no `captured` toast, and after 10 seconds the count is still the number from A1.
      Fail: a toast `<name> captured` and one card more than in A1 (the bug you reported). Paste
      the toast text.
- [x] **A3. A file dragged in from outside the browser is still added.** Open the Files app at
      `~/Pictures/Screenshots`, drag any screenshot onto the dashboard's Captures page and release.
      Pass: a toast `<that file name> captured` and one more card than in A1.
      Fail: nothing happens, or the browser opens the image in the tab. Paste what you saw.

## B. Duplicate (DASH-D1-038)

- [x] **B1. Duplicate a capture.** On any card, press the copy icon beside its name (its tooltip
      reads `Duplicate <name>`).
      Pass: a toast `Duplicated as <name without extension> (copy).<extension>`, and a new card
      with that name sits next to the original with the NEW badge and Unassigned in its select.
      <!-- src: web/src/captures/CapturesScreen.tsx toast("Duplicated as " + got.name); server/captures.py duplicate f"{name.stem} (copy){name.suffix}" -->
      Fail: an error toast, or no new card. Paste the toast.
      > Expected, do not report: the copy carries the original's time, so it sorts beside the
      > original rather than at the top. That is how the two stay side by side.
- [x] **B2. The copy is not announced twice.** Wait 10 seconds after B1.
      Pass: no further toast `... (copy).png captured` appears.
      Fail: a second toast for the copy. Paste it.

## C. Delete moves the screenshot to the system trash (F10)

- [x] **C1. Deleting the duplicate trashes only the dashboard's copy.** On the `(copy)` card from
      B1, press the trash icon (tooltip `Delete <name>`).
      Pass: a dialog titled `Delete capture` with exactly one line starting `Moved to the trash:`
      that names a file under `/home/<user>/projects/<user>_dashboard/data/captures/`, and no
      line naming `Pictures/Screenshots`. Press `Move to trash`: a toast `<name> moved to the trash`
      and the card is gone. In the Files app's Trash there is now a file with the card's own name,
      ending in `(copy).png` (not a name like `c3f9....png`).
      <!-- src: web/src/captures/CapturesScreen.tsx DELETE_TITLE, DELETE_ACTION, MOVED_TO_TRASH, toast(c.name + " moved to the trash") -->
      Fail: the dialog names a file in `Pictures/Screenshots`, an error, or the Trash shows a file
      named like `c3f9....png`. Paste the dialog lines.
- [x] **C2. Deleting a screenshot from the watched folder trashes the original.** Press PrtSc,
      wait for the toast `<name> captured`, and write the name in this step's Evidence box. Press that card's trash
      icon.
      Pass: the dialog shows `Moved to the trash: /home/<user>/Pictures/Screenshots/<name>` and
      `Removed (the trash keeps the same image): ` followed by a file under `data/captures/`. Press
      `Move to trash`: the toast `<name> moved to the trash`, the card is gone, the file is gone
      from `~/Pictures/Screenshots` in the Files app, and the Trash holds it under its own name.
      Fail: the screenshot is still in `~/Pictures/Screenshots`, or it is not in the Trash. Paste
      the dialog lines.

      **Seen:**
      ```
      Screenshot from 2026-10-17 22-14-47.png
      ```
- [x] **C3. A trashed screenshot can be restored.** In the Files app's Trash, right-click the file
      from C2 and choose Restore.
      Pass: it is back in `~/Pictures/Screenshots` with its own name and opens as an image.
      Fail: Restore is missing or fails. Paste the message.
      > Expected, do not report: the restored file does not come back into the dashboard. The
      > watcher imports only files changed after it started, and Restore keeps the file's old time.
- [x] **C4. Cancel changes nothing.** Press any card's trash icon, then `Cancel`.
      Pass: the dialog closes, the card is still there, and nothing new is in the Trash.
      Fail: the card disappears or a file is trashed. Paste what happened.
- [x] **C5. An original changed since capture is kept.** Press PrtSc and wait for its toast. Then
      change that file on disk by appending one byte (most image viewers ignore it):
      ```
      F=$(ls -t /home/<user>/Pictures/Screenshots/* | head -1); echo "F=$F"; printf x >> "$F"
      ```
      Write the printed path in this step's Evidence box. Press that card's trash icon.
      Pass: the dialog shows `The original stays: <that path> changed since it was captured` and
      one `Moved to the trash:` line under `data/captures/`. Press `Move to trash`: the toast reads
      `<name> moved to the trash · original kept: <that path> changed since it was captured`, and
      the file is still in `~/Pictures/Screenshots`.
      <!-- src: server/captures.py original(): f"{candidate} changed since it was captured"; CapturesScreen.tsx onDeleted toast -->
      Fail: the dialog offers to trash the changed original, or the original disappears. Paste the
      dialog lines.

---

## Known limits

- The trash move to a second disk (a `.Trash-1000` folder on that disk) is covered by tests only;
  this machine's screenshots are on the home disk.
- Delete-to-trash works on Linux only (the freedesktop Trash); elsewhere Delete refuses with
  `the system trash is not supported here` and moves nothing.
- A pasted image, or one dropped from a folder other than the watched one, has no original the
  dashboard knows about: Delete trashes only the dashboard's copy.

## Dev command appendix

| Command | What it does |
|---|---|
| `git branch --show-current`, `git log -1 --format=%h` | Shows the branch and commit under test; writes nothing |
| `<user>-dashboard` | Builds the web app if its code changed, starts the server on 127.0.0.1:4317, opens the browser |
| `ls -t ... \| head -1; printf x >> "$F"` | C5 only: appends one byte to the newest screenshot so it differs from the dashboard's copy |

No step spends money or pushes anything.
