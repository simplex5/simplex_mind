# Evidence scrub on checklist complete — manual tests (SIMP-D2-090)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `05-2026-09-06_evidence-scrub-manual-tests_reviewed.md`. Ticket SIMP-D2-090 closes only on your marks.

**Verified against:** 8ccf641904d23441367448f270d4932a24479306
**Covers:** src/utils/agent_skills/checklist_complete.py
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

This round proves that your shell prompt, your Windows user name, your machine name and
your home-folder paths never reach `completed/` again. It uses one throwaway checklist
pair (`06-...probe-scrub`) which you delete at the end. This file itself, when you return
it, will be scrubbed by the same code when I complete the round — so paste evidence
freely.

## Prerequisites

- [x ] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`.
- [x ] `git branch --show-current` prints `develop`.
- [ x] `git pull` prints `Already up to date.` or fast-forwards to `8ccf641` or later.
      (If develop was force-pushed for SIMP-D2-091 before you run this, `git pull` may
      refuse — run `git fetch origin && git reset --hard origin/develop` instead. Expected —
      do not report.)

---

## A. The scrub runs on completion

- [x ] **A1. Make a probe pair that contains your identity.** Paste these three lines
      exactly; the first two are what your terminal normally shows:
      ```
      printf '# probe\n\nevidence:\n%s@%s MINGW64 /h/projects/simplex_mind (develop)\n$ ls C:\\Users\\<user>\\Documents\n' "$USERNAME" "$COMPUTERNAME" "$USERNAME" > testing/2026-09-06/06-2026-09-06_probe-scrub-manual-tests.md
      cp testing/2026-09-06/06-2026-09-06_probe-scrub-manual-tests.md testing/2026-09-06/06-2026-09-06_probe-scrub-manual-tests_reviewed.md
      grep -c "$USERNAME" testing/2026-09-06/06-2026-09-06_probe-scrub-manual-tests.md
      ```
      Pass: the grep prints `2` (your user name appears twice in the probe).
      Where the values come from: `$USERNAME` and `$COMPUTERNAME` are your Windows
      environment variables; Git Bash expands them.
evidence:
user@host MINGW64 /h/projects/simplex_mind (develop)
$ printf '# probe\n\nevidence:\n%s@%s MINGW64 /h/projects/simplex_mind (develop)\n$ ls C:\\Users\\<user>\\Documents\n' "$USERNAME" "$COMPUTERNAME" "$USERNAME" > testing/2026-09-06/06-2026-09-06_probe-scrub-manual-tests.md
(venv)
user@host MINGW64 /h/projects/simplex_mind (develop)
$ cp testing/2026-09-06/06-2026-09-06_probe-scrub-manual-tests.md testing/2026-09-06/06-2026-09-06_probe-scrub-manual-tests_reviewed.md
(venv)
user@host MINGW64 /h/projects/simplex_mind (develop)
$ grep -c "$USERNAME" testing/2026-09-06/06-2026-09-06_probe-scrub-manual-tests.md
2
(venv)
user@host MINGW64 /h/projects/simplex_mind (develop)
$

- [x ] **A2. Complete the probe round.**
      ```
      simplex checklist complete testing/2026-09-06/06-2026-09-06_probe-scrub-manual-tests.md --result "scrub probe"
      ```
      Pass: the first output line is `OK scrubbed N identity token(s) from the pair` with N
      of `4` or more (prompt + path, in each of the two files), then
      `OK summary updated: ...`, then two `moved -> ...` lines.
      <!-- src: checklist_complete.py main -->
evidence:
$ simplex checklist complete testing/2026-09-06/06-2026-09-06_probe-scrub-manual-tests.md --result "scrub probe"
OK scrubbed 4 identity token(s) from the pair
OK summary updated: H:/projects/simplex_mind/testing/2026-09-06/00-REVIEW_SUMMARY.md
   moved -> H:/projects/simplex_mind/testing/2026-09-06/completed/06-2026-09-06_probe-scrub-manual-tests.md
   moved -> H:/projects/simplex_mind/testing/2026-09-06/completed/06-2026-09-06_probe-scrub-manual-tests_reviewed.md
(venv)

- [x ] **A3. Nothing identifying survived.**
      ```
      grep -c "$USERNAME\|$COMPUTERNAME" testing/2026-09-06/completed/06-2026-09-06_probe-scrub-manual-tests.md testing/2026-09-06/completed/06-2026-09-06_probe-scrub-manual-tests_reviewed.md
      cat testing/2026-09-06/completed/06-2026-09-06_probe-scrub-manual-tests.md
      ```
      Pass: the grep prints `0` for both files, and the cat shows
      `user@host MINGW64 /h/projects/simplex_mind (develop)` and `$ ls C:\Users\<user>\Documents`.
      <!-- src: checklist_complete.py scrub_identity -->
      Fail: your user name or machine name anywhere in either file. Paste the line.
evidence:
$ grep -c "$USERNAME\|$COMPUTERNAME" testing/2026-09-06/completed/06-2026-09-06_probe-scrub-manual-tests.md testing/2026-09-06/completed/06-2026-09-06_probe-scrub-manual-tests_reviewed.md
testing/2026-09-06/completed/06-2026-09-06_probe-scrub-manual-tests.md:0
testing/2026-09-06/completed/06-2026-09-06_probe-scrub-manual-tests_reviewed.md:0
(venv)

- [x ] **A4. Clean up the probe** (the summary block and the two files):
      ```
      rm testing/2026-09-06/completed/06-2026-09-06_probe-scrub-manual-tests.md testing/2026-09-06/completed/06-2026-09-06_probe-scrub-manual-tests_reviewed.md
      git checkout -- testing/2026-09-06/00-REVIEW_SUMMARY.md
      git status --short
      ```
      Pass: `git status --short` prints nothing.

---
evidence:
user@host MINGW64 /h/projects/simplex_mind (develop)
$ rm testing/2026-09-06/completed/06-2026-09-06_probe-scrub-manual-tests.md testing/2026-09-06/completed/06-2026-09-06_probe-scrub-manual-tests_reviewed.md
(venv)
user@host MINGW64 /h/projects/simplex_mind (develop)
$ git checkout -- testing/2026-09-06/00-REVIEW_SUMMARY.md
(venv)
user@host MINGW64 /h/projects/simplex_mind (develop)
$ git status --short
(venv)
user@host MINGW64 /h/projects/simplex_mind (develop)
$

## B. The opt-out still exists

- [x ] **B1. `--no-scrub` is documented in the tool's help.**
      ```
      simplex checklist complete --help
      ```
      Pass: an option `--no-scrub` with the words `<user>/<host> placeholders`.

---
evidence:
$ simplex checklist complete --help
usage: simplex checklist complete [-h] --result RESULT [--tickets [TICKETS ...]] [--no-scrub] checklist

Complete a review round: summary entry + move to completed/

positional arguments:
  checklist             Path of the original checklist (not the _reviewed twin)

options:
  -h, --help            show this help message and exit
  --result RESULT       One-line outcome for the day's summary
  --tickets [TICKETS ...]
                        Ticket IDs created from the annotations
  --no-scrub            Keep shell prompts / home paths / user+host names in the evidence (default: replaced with <user>/<host> placeholders — SIMP-D2-090)
(venv)

## C. History (SIMP-D2-091, read-only check after the force-push)

- [ x] **C1. The old prompts are gone from develop's history on origin.** Run this only
      after you have force-pushed develop (the command I give you in the response):
      ```
      git fetch origin && git log -p origin/develop -- testing | grep -c "$USERNAME"
      ```
      Pass: `0`.
      Expected — do not report: `git log -p` prints nothing else; the count is the whole output.

---
evidence:
$ git fetch origin && git log -p origin/develop -- testing | grep -c "$USERNAME"
0
(venv)

## Known limits

- The scrub recognises prompt shapes (`name@host MINGW64`, `name@host:~`, `PS C:\Users\<user>
  home-directory paths on Windows/Git Bash/macOS/Linux, and the literal user and host names
  of the machine that runs `checklist complete`. Other people's names, e-mail addresses, or
  paths outside a home directory are not scrubbed.
- GitHub keeps force-pushed-away commits reachable by their old URLs for a while; C1 checks
  the branch, not GitHub's cache. Purging the cache needs a GitHub support request.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` on PATH for this terminal window |
| `printf ... > file` | Writes the probe checklist with your real prompt and home path |
| `simplex checklist complete <path> --result "..."` | Scrubs both files, appends the day summary, moves the pair into `completed/` |
| `simplex checklist complete <path> --result "..." --no-scrub` | Same, but keeps the evidence verbatim |
| `grep -c "<text>" <files>` | Counts matching lines per file |
| `git checkout -- <file>` | Restores a tracked file to its committed content |
| `git log -p origin/develop -- testing` | Full history of the testing tree as pushed |

No step spends tokens. A2 writes and moves two throwaway files that A4 removes.
