# 640 File sweep: unused files, the archive, keep entries, the commit gate

Rule file 640 of the index in AGENTS.md / CLAUDE.md. Read it whole before the work it covers.

## What "used" means

- A file is used when a root reaches it. The roots: the hook commands in `.agents/hooks.json` and
  `.claude/settings.json`, the `simplex` commands, the scheduled and setup scripts (`scripts/bootstrap.sh` and what it runs), the CI
  workflow, AGENTS.md, CLAUDE.md, README.md, and every agent and skill under `.claude/`.
- Edges: Python imports, file-path strings in code and scripts, markdown links and image links, and
  backticked paths in a reached doc. Comments and docstrings are no edges.
- A list that only names a file never makes it used: manifest.md, git_commit.py's framework lists, the
  tree in rule 620, pyproject's ruff excludes.
- A file only tests reach is not used.

## The rules `simplex files scan` applies

- `unreached`: nothing reaches it. Recommends archive.
- `doc-only`: a code file only docs name. Recommends archive.
- `test-only`: a code file only `tests/` reaches. Recommends archive.
- `copy-of-rules`: five or more lines copied from CLAUDE.md, AGENTS.md or a rule file. Recommends fixing
  the copy.
- `registry-names-missing`: a list, or a keep entry (committed or on this machine), names a path that does
  not exist. Recommends dropping the entry.
- `untracked-old`: an untracked file or folder unchanged for 14 days. Recommends archive.
- `ignored-leftover`: a git-ignored file or folder that no runtime rule covers. Recommends archive.
- `keep-expired`: a keep entry passed its review date. Recommends deciding again.

## The archive is the only exit

- A file leaves the repo only through `simplex files archive` or `simplex files resolve <id> --archive`.
  Both copy it to the archive folder, verify the copy by hash, add a line to the archive's INDEX.md, and
  only then take it out of the repo (a tracked file by `git rm`, so the removal waits for the commit).
- Nothing is deleted. Never remove an unused file any other way.
- The archive folder is `archive_dir` in `database/config.json`, else `simplex_archive` beside the
  checkout. It is refused inside the repo or inside any git work tree.
- The archive is never a git repository and is never uploaded anywhere.
- Archiving a folder is the user's decision for everything inside it: every pending row inside it,
  `keep-expired` included, is settled as archived, and every keep entry for a path inside it is dropped.
- To bring a file back: copy it from the archive to its old path and commit it.

## Keep entries

- `database/file_keep.json` (committed) holds the folder rules, the runtime paths and the keeps for
  tracked files.
- Every keep has a reason and a review date (`review_by`). An expired keep comes back as `keep-expired` in
  the weekly sweep; it never fails CI or a commit.
- A file only a test uses that still guards something real (a check CI runs) gets a keep entry whose
  reason names that use.
- A keep for an untracked path stays on this machine (the sweep's state file) and covers untracked paths
  only. An untracked path is never written into a committed file.

## The commit gate

- `git_commit.py commit` refuses a newly added file that nothing reaches and no keep covers. Its refusal
  names both exits: add a keep entry, or make something use the file.
- `[file-gate degraded: <error>]` means the gate's scan failed and the commit went on: run
  `simplex files scan` and fix what it reports.
- The repo-wide test that `simplex ci` runs fails when a tracked file is neither reached nor kept.
- Only `unreached`, `doc-only` and `test-only` fail the gate and CI. `copy-of-rules`, `keep-expired` and
  `registry-names-missing` are the weekly sweep's matters, never a commit or CI failure. They are settled
  in the sweep:
  - `copy-of-rules`: fix the copy (a link to the rule instead), then `simplex files sweep`; or `--reject`.
    A keep entry is not the exit for a copy.
  - `keep-expired`: `--keep` with a new `--until`, `--archive`, or `--reject` when no rule fires now.
  - `registry-names-missing`: drop the entry from its list or keep file, then `simplex files sweep`; or
    `--reject`.
- A file can still lose its last user without a decision: the gate reads the working tree, not what is
  staged, and a commit that only removes a link adds no file to ask about. The next code CI run or the
  weekly sweep catches such an orphan.

## Pending candidates

- The weekly memory sweep runs the file sweep. It queues up to 20 candidates in
  `database/file_sweep_state.json`.
- When the digest shows `PENDING FILE CANDIDATES` (the protocol gate repeats it once per session), run
  `simplex files review --json`, show the proposal table below, and resolve on the user's answer.
- Nothing is archived without the user's word.
- A pending row whose path is gone (removed by hand) drops off at the next sweep; a missing path that a
  list names (`registry-names-missing`) stays until the entry is dropped.
- `FILE SWEEP FAILED` in the digest, or a FAIL on doctor's `file sweep` line: run `simplex files sweep`
  and read its error. A WARN that the last run is over 14 days old means the weekly job is not running
  it: run `simplex files sweep` now and check the weekly task.

**File proposal table (MANDATORY format).** Every proposal that asks the user to decide is exactly this
block, never prose grouped by rule:

```
FILE PROPOSAL — 3 candidates (sweep 2026-12-06)

| id | path                        | rule          | rec     | why                               |
|----|-----------------------------|---------------|---------|-----------------------------------|
| F3 | docs/old-notes.md           | unreached     | archive | no doc links it                   |
| F4 | src/utils/agent_skills/x.py | test-only     | keep    | its test guards the CI build      |
| F5 | docs/guide.md               | copy-of-rules | fix     | repeats rule 320; link it instead |

Run: simplex files resolve F3 --archive
Reply with ids to flip, or "run it".
```

- Always the table, even for one candidate. Nothing around it but the title line, the `Run:` line and the
  reply line.
- `rec` is `archive`, `keep`, `fix` (a copy to link instead, a list entry to drop), `re-decide` (an expired
  keep) or `reject`; start from the tool's `recommendation`, then override after reading the file. `why`
  is 8 words or fewer.
- After fixing a `fix` row, run `simplex files sweep` so it leaves the queue; otherwise the protocol gate
  keeps asking until the next weekly run.
- A `re-decide` row: when its why ends "no rule fires now", the file is used again and `--reject` drops
  the keep entry (committed or local) and settles the row. While a rule still fires, `--reject` is
  refused: `--keep` with a new `--until`, or `--archive`.
- A `keep` row needs a reason and a date from the user before it runs:
  `simplex files resolve F4 --keep "<reason>" --until <YYYY-MM-DD>`.
- Untracked paths appear in the table, never in a commit message, a ticket or a memory.
- `copy-of-rules` is settled by fixing the copy (a link to the rule instead), never by archiving.
- `--reject` means never propose that path under that rule again (a `keep-expired` row: see `re-decide`).

## One home per rule

- Rules live only in CLAUDE.md, AGENTS.md and `docs/rules/`. Every other document links to the rule and
  never copies it. `copy-of-rules` flags a copy.

## Commands

```bash
simplex files scan [--json]          # every candidate now; writes nothing
simplex files sweep                  # queue candidates in the state file (the weekly job runs it)
simplex files review [--json]        # the pending queue, a recommendation per row
simplex files resolve <ids|all> --archive | --keep "<reason>" --until <YYYY-MM-DD> | --reject
simplex files archive <path>... --reason "<why>"   # move any file or folder to the archive by hand
```

- `all` with `--archive` takes only the rows recommended archive; `all` never takes a `keep-expired` row
  for `--reject` (name it by id). The rows `all` leaves are named on a `left pending:` line: settle them by id.
- Check a command's flags with `--help` before running it.
