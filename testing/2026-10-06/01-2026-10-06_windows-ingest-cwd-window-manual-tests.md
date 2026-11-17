# Windows ingest cwd window — manual tests (SIMP-L3-016)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-10-06_windows-ingest-cwd-window-manual-tests_reviewed.md`. Ticket SIMP-L3-016 closes only on your marks.

**Verified against:** 4f9477b (fix commit; the checklist re-stamp follows it); steps A1, B1 corrected on 2026-10-19 against 0b1b8e2 for later code (SIMP-L3-047); PRE3, A0, A1 corrected on 2026-11-17 against cdc2b95, the fix being on D2 since (SIMP-D2-214)
**Covers:** src/utils/agent_skills/conversation/conversation_ingest.py, tests/test_conversation_ingest.py
**Branch under test:** develop. This check is only valid on a checkout that carries the code
(a different branch runs different code, so verify after the pull, not before).

**Run this on the Windows machine (D2), where the bug was seen.** On macOS/Linux the ingester never
reads `cwd` (it computes the folder name from the project path), so this check proves nothing there.

## Prerequisites

- [ ] Open **Git Bash** in your simplex_mind checkout on D2 and activate the venv (prompt shows `(venv)`):
      ```
      source venv/Scripts/activate
      ```
      PowerShell instead: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active, so prefix commands with `!` and use `venv/Scripts/python.exe`.
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards. (The fix reached D2 before
      this round could run its "before" step; see Known limits.)

---

## A. Coverage now, and the fix is here

- [ ] **A0. Per-folder ingest coverage.** Prints one row per Claude transcript folder:
      how many of its transcript files the ingester has ever processed.
      ```
      cd /h/projects/simplex_mind && venv/Scripts/python.exe -c "import glob,os,sqlite3; from pathlib import Path; seen={r[0] for r in sqlite3.connect('file:database/conversation_history.db?mode=ro', uri=True).execute('SELECT file_name FROM ingest_state')}; rows=[(d.name,[os.path.basename(f) for f in glob.glob(str(d/'*.jsonl'))]) for d in sorted((Path.home()/'.claude'/'projects').iterdir()) if d.is_dir()]; [print('OK  ' if sum(f in seen for f in fs)==len(fs) else 'MISS', str(sum(f in seen for f in fs))+'/'+str(len(fs)), n) for n,fs in rows if fs]"
      ```
      Pass: every folder belonging to simplex_mind or a project in `projects.yaml` shows
      `OK   N/N` (on 2026-11-17: `OK   2/2 H--projects-PROJECT-ANIMAL-TOWN` and
      `OK   71/71 H--projects-simplex-mind`). Write the simplex_mind row here: ____
      Fail: a `MISS` row for a registered folder (other than `N-1/N` for the session you are in).
      Paste the output.
      Expected, do not report: `MISS` for a folder from a directory that is **not** registered in
      `projects.yaml` (e.g. Claude started in your home folder). The ingester only reads
      registered projects, by design. `N-1/N` on the folder of the session you are in right now
      means the live session hasn't been ingested yet, which is normal.

- [ ] **A1. The fix is on this checkout.**
      ```
      cd /h/projects/simplex_mind && git log --oneline --grep=SIMP-L3-016 | grep "fix: Windows ingest"
      ```
      Pass: one line starting with a short sha and `fix: Windows ingest finds transcript folders`.
      (Plain `-1` would now print the later merge commit 183a26a, which also names SIMP-L3-016.)
      Fail: no line printed (the fix isn't on this checkout).

## B. After the fix

- [ ] **B1. The new tests pass on Windows.**
      ```
      venv/Scripts/python.exe -m pytest tests/test_conversation_ingest.py
      ```
      Pass: `40 passed in` (15 when the fix landed; the merge 183a26a and 55f6b31 added the rest).
      Fail: any `FAILED` line, or a count lower than 40. Paste the summary.

- [ ] **B2. One ingest run picks up the missing folder.**
      ```
      venv/Scripts/python.exe src/utils/agent_skills/conversation/conversation_ingest.py
      ```
      Pass: the `Source dirs:` line includes the simplex_mind folder from A0, and no `WARN:` line is printed.
      <!-- src: conversation_ingest.py main() "Source dirs:" print; unresolved_warning() -->
      Fail: that folder is absent from `Source dirs:`, or a line
      `WARN: N transcript folder(s) skipped, no cwd found: <names>` appears. Paste it: it names
      folders the ingester still can't place.
      Expected, do not report: `Files: 0 processed`. The 5-minute task or the Stop hook may have
      backfilled already between A1 and B2; B3 is the real proof.

- [ ] **B3. Coverage is complete.** Run the exact A0 command again.
      Pass: the simplex_mind folder shows `OK   N/N` (or `N-1/N` if it is the folder of the
      session you are in right now), with N at least the number you wrote in A0.
      Fail: it still shows `MISS`. Paste the output.

- [ ] **B4. Your symptom is gone.** Search for a conversation you knew was missing on D2.
      Edit the word in quotes to something you remember saying in that conversation:
      ```
      Q="ingest"; venv/Scripts/python.exe src/utils/agent_skills/conversation/conversation_read.py --action list-sessions --query "$Q" --limit 10
      ```
      Pass: the session you were looking for is listed (check the PERIOD and HEADER columns).
      Fail: it is not listed. Paste the output and tell me which conversation you expected.

---

## Known limits

- The "before" picture (a registered folder showing `MISS 0/N` on the old code) was not captured
  on D2: the fix arrived, and the 5-minute ingest backfilled the folders, before this round ran.
  A0 and B3 now prove coverage is complete, and the tests in B1 cover the old failure.
- The fix only changes how **Windows** finds transcript folders. Mac/Linux has a separate,
  untouched gap: a registered path containing `.` or a space computes a folder name that doesn't
  exist (SIMP-L3-017, not fixed here).
- Folders for directories not registered in `projects.yaml` are still not ingested. That's by design.
  `conversation_ingest.py --scan-all` ingests them on demand.
- The scan reads up to 200 lines per transcript looking for `cwd`. A transcript with more than
  200 header lines would still be missed, but now it's reported by the `WARN:` line instead of
  dropped silently.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Activates the repo venv in Git Bash for this terminal |
| A0 one-liner (`venv/Scripts/python.exe -c "import glob…"`) | Read-only: compares transcript files on disk with `ingest_state` rows |
| `git pull && git log --oneline -1 --grep=SIMP-L3-016` | Fetches develop and shows the fix commit |
| `venv/Scripts/python.exe -m pytest tests/test_conversation_ingest.py` | Runs the ingest tests (temp DBs only) |
| `venv/Scripts/python.exe src/utils/agent_skills/conversation/conversation_ingest.py` | Ingests new transcripts into conversation_history.db (writes; the same thing the 5-minute task does) |
| `conversation_read.py --action list-sessions --query "$Q"` | Read-only: lists stored sessions ranked by keyword match |

Nothing here spends money or pushes anything.
