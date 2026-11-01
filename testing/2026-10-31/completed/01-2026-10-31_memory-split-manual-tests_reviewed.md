# Memory split: text ids, you and <user>_mind scopes, one store per project, conversion, commit_db projects

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-10-31_memory-split-manual-tests_reviewed.md`. Ticket SIMP-D1-180 closes only on your marks.

**Verified against:** 62d38044a7865aea77a4016d2528b6d1a097cf49
**Covers:** src/utils/agent_skills/memory/memory_db.py, src/utils/agent_skills/memory/memory_write.py, src/utils/agent_skills/memory/memory_read.py, src/utils/agent_skills/memory/memory_retire.py, src/utils/agent_skills/memory/memory_recall.py, src/utils/agent_skills/memory/memory_tree.py, src/utils/agent_skills/memory/hybrid_search.py, src/utils/agent_skills/memory/semantic_search.py, src/utils/agent_skills/memory/session_digest.py, src/utils/agent_skills/memory/memory_split.py, src/utils/agent_skills/project_db_git.py, src/utils/agent_skills/project_resolver.py, src/utils/agent_skills/doctor.py, src/<user>_cli/cli.py
**Branch under test:** feature/SIMP-D1-180-memory-split, in the worktree
`/home/<user>/projects/<user>_mind-180` — this check is only valid on a checkout that carries
that code. Every step runs a copy of that worktree's code, made in P2 and E1, so the branch of the
main checkout (`/home/<user>/projects/<user>_mind`, develop) does not change what is tested; a run
after the worktree moved on tests different code (re-run P2 and E1 first).

**Nothing here touches your live data.** P2 copies the worktree's code and your live databases
(SQLite's backup API, read-only on the originals) into a sandbox under
`/home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/`; every project in the copy's
`projects.yaml` points at an empty folder inside the sandbox, never at a real project folder.
Section E builds pretend computers and temp git remotes there too: never your real alpaca folder or
repo (E12 to E16 use the sandbox's copy of alpaca's memories in a sandbox folder). Section F removes
it all and checks the live files are as they were.

Run the sections in order: A to C work on the combined file, D splits it, E1 to E11 are separate,
E12 to E16 use the sandbox after D. Each step runs on its own in a fresh terminal: its block starts
with `(` and reads the sandbox's `env.sh`, so your terminal is left as it was. To start over, run P2
again (and E1 for section E).

`<today>` in a Pass line is the date of the run (UTC), as `date -u +%F` prints it.

**Copy each command with the runner's Copy command button.** The blocks are indented under their
step; copying the raw file keeps that indent, and the Python lines inside a block then fail.
Inside a Claude session put `!` before a pasted block.

## Prerequisites

- [x] **P1. The worktree is on the branch under test.**
      ```
      ( cd /home/<user>/projects/<user>_mind-180 || exit 1; git branch --show-current; git log -1 --format=%h )
      ```
      Pass: `feature/SIMP-D1-180-memory-split`, then `62d3804` (or a later commit of that branch: then
      the header's Verified against no longer matches, say so under the box).
      Fail: another branch name, or `No such file or directory`.

      **Seen:**
      ```
      [agent] PASS: feature/SIMP-D1-180-memory-split / 62d3804
      ```

- [x] **P2. Make the sandbox brain.** It is a copy of the worktree's code (without `.git`), your
      live `database/` files (the four databases copied with SQLite's backup API, nothing written to
      the originals), your `projects.yaml` with every project's `path:` moved to an empty folder
      `sb/projects/<name>`, and your `config.json` without its `active_project`. There is no venv to
      activate: `sb/env.sh` puts the sandbox's `venv/bin` first on PATH, whose `python` and `<user>`
      run your main checkout's venv Python (`/home/<user>/projects/<user>_mind/venv/bin/python`,
      macOS/Linux layout) on the copied code. It also stops git from looking above the sandbox and
      unsets `ANTHROPIC_API_KEY` and `SIMPLEX_PROJECT`.

      ```
      ( WT=/home/<user>/projects/<user>_mind-180; LIVE=/home/<user>/projects/<user>_mind; LPY="$LIVE/venv/bin/python"
        SB="$LIVE/.work/SIMP-D1-180/checklist-sb/sb"; BR="$SB/brain"
        [ -f "$LIVE/database/memory/memory.db" ] || { echo "ERROR no live combined file $LIVE/database/memory/memory.db: this checklist runs before the live split"; exit 1; }
        rm -rf "${SB:?}"; mkdir -p "$BR" "$SB/projects" "$SB/work"
        rsync -a --exclude .git --exclude venv --exclude .work --exclude design --exclude __pycache__ --exclude '*.db' --exclude '*.db-wal' --exclude '*.db-shm' "$WT/" "$BR/"
        rsync -a --exclude '*.db' --exclude '*.db-wal' --exclude '*.db-shm' --exclude '*.bak' --exclude backups --exclude ci --exclude ARCHITECTURE.md --exclude memory/MEMORY.md --exclude memory/systems.md "$LIVE/database/" "$BR/database/"
        cp "$LIVE/projects.yaml" "$BR/projects.yaml"
        "$LPY" - "$LIVE" "$BR" "$SB" <<'PY'
      import json, re, sqlite3, sys, pathlib
      live, br, sb = map(pathlib.Path, sys.argv[1:])
      for rel in ("database/tickets.db", "database/hooks.db", "database/memory/memory.db", "database/conversation_history.db"):
          s = sqlite3.connect(f"file:{live / rel}?mode=ro", uri=True); d = sqlite3.connect(br / rel); s.backup(d); d.close(); s.close()
      cfg = br / "database" / "config.json"
      data = json.loads(cfg.read_text(encoding="utf-8")); data.pop("active_project", None)
      cfg.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
      out, name, moved, other = [], None, 0, 0
      for line in (br / "projects.yaml").read_text(encoding="utf-8").split("\n"):
          m = re.match(r"^  ([A-Za-z0-9_.-]+):\s*$", line)
          if m:
              name = m.group(1)
          elif name and re.match(r"^    path:", line):
              folder = sb / "projects" / name
              folder.mkdir(parents=True, exist_ok=True)
              line, moved = f"    path: {folder}", moved + 1
          out.append(line)
      (br / "projects.yaml").write_text("\n".join(out), encoding="utf-8")
      other = sum(1 for l in out if l.startswith("    path:") and str(sb / "projects") not in l)
      print(f"projects moved into the sandbox: {moved}, pointing anywhere else: {other}")
      PY
        git -C "$BR" init -q -b develop
        mkdir -p "$BR/venv/bin"
        printf '#!/bin/sh\nexport PYTHONPATH="%s/src"\nexec "%s" "$@"\n' "$BR" "$LPY" > "$BR/venv/bin/python"
        printf '#!/bin/sh\nexec "%s/venv/bin/python" -m <user>_cli "$@"\n' "$BR" > "$BR/venv/bin/<user>"
        chmod +x "$BR/venv/bin/python" "$BR/venv/bin/<user>"
        printf 'export SB="%s" BR="%s"\nexport PATH="%s/venv/bin:$PATH" GIT_CEILING_DIRECTORIES="%s" SIMPLEX_DASHBOARD_PORT=9\nunset ANTHROPIC_API_KEY SIMPLEX_PROJECT\ncd "%s"\n' "$SB" "$BR" "$BR" "$SB" "$BR" > "$SB/env.sh"
        echo "sandbox ready: $SB" )
      ```
      Pass: `projects moved into the sandbox: 22, pointing anywhere else: 0` (22 is the number of
      projects in your projects.yaml), then
      `sandbox ready: /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/sb`.
      Fail: an `ERROR` line, a Python traceback, or `pointing anywhere else:` followed by anything but `0`
      (stop: a step could then reach a real project folder).

      **Seen:**
      ```
      [agent] PASS: projects moved into the sandbox: 22, pointing anywhere else: 0; sandbox ready: .../checklist-sb/sb
      ```

---

## A. Text ids and the you / <user>_mind scopes (sandbox copy of your combined file)

- [x] **A1. Opening the old file migrates it to schema v8 and shows an old memory by its new id.**
      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/sb/env.sh || exit 1
        python -c 'import sqlite3; print("before:", sqlite3.connect("file:database/memory/memory.db?mode=ro", uri=True).execute("PRAGMA user_version").fetchone()[0])'
        python src/utils/agent_skills/memory/memory_read.py --id 82
        python -c 'import sqlite3; print("after:", sqlite3.connect("file:database/memory/memory.db?mode=ro", uri=True).execute("PRAGMA user_version").fetchone()[0])' )
      ```
      Pass, in this order:
      - `before: 6`
      - `NOTE memory.db backed up to /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/sb/brain/database/backups/<UTC time>-pre-memory-v7/memory.db before migration 7 (text memory ids)` <!-- src: memory_db.py _backup_before_v7 -->
      - `USER-M-D1-001 (was #82) [preference, importance 6, scope you, authored 2026-03-30, active]`
        followed by the memory's text (`User's preferred remote workflow is Remote Control ...`) <!-- src: memory_read.py _shown_id, _entry_line -->
      - `after: 8` <!-- src: memory_db.py MIGRATIONS (7 text ids, 8 split global) -->

      Fail: `after: 6`, an `ERROR` line, or no `(was #82)`.
      Expected — do not report: the NOTE line. The first open of a file from before text ids takes a
      safety copy; here it lands in the sandbox's own `database/backups/`. A second run of A1 prints
      `before: 8` and no NOTE, because the copy is migrated already.

      **Seen:**
      ```
      [agent] PASS: before: 6; NOTE memory.db backed up to .../sb/brain/database/backups/20261101-093..Z-pre-memory-v7/memory.db before migration 7 (text memory ids); USER-M-D1-001 (was #82) [preference, importance 6, scope you, authored 2026-03-30, active]; after: 8
      ```

- [x] **A2. An old number works in every form, and a brain memory is now in scope <user>_mind.**
      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/sb/env.sh || exit 1
        python src/utils/agent_skills/memory/memory_read.py --id "#1"
        python src/utils/agent_skills/memory/memory_read.py --id 1 | head -1
        python src/utils/agent_skills/memory/memory_read.py --id SIMP-M-D1-001 | head -1
        python src/utils/agent_skills/memory/memory_read.py --id 999999 || echo "exit=$? (expected: no memory ever had that number)" )
      ```
      Pass: three times the same first line,
      `SIMP-M-D1-001 (was #1) [fact, importance 5, scope <user>_mind, authored 2026-02-25, active]`
      (the first with `Memory system operational` under it), then
      `ERROR Memory entry 999999 not found` and `exit=1 (expected: no memory ever had that number)`. <!-- src: memory_read.py describe_entry; memory_db.py entry_chain, resolve_id -->
      Fail: `scope global`, an `ERROR` on one of the first three, or the last one printing a memory.

      **Seen:**
      ```
      [agent] PASS: SIMP-M-D1-001 (was #1) [fact, importance 5, scope <user>_mind, authored 2026-02-25, active] for #1, 1 and SIMP-M-D1-001; ERROR Memory entry 999999 not found; exit=1 (expected)
      ```

- [x] **A3. No memory is left in the old 'global' scope; kind:you rows went to you, the others to <user>_mind.**

      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/sb/env.sh || exit 1
        python - <<'PY'
      import sqlite3
      c = sqlite3.connect("file:database/memory/memory.db?mode=ro", uri=True)
      q = lambda sql: c.execute(sql).fetchone()[0]
      print("global:", q("SELECT COUNT(*) FROM memory_entries WHERE scope = 'global'"))
      print("you:", q("SELECT COUNT(*) FROM memory_entries WHERE scope = 'you'"),
            "| kind:you outside you:", q("SELECT COUNT(*) FROM memory_entries WHERE tags LIKE '%kind:you%' AND scope != 'you'"))
      print("<user>_mind:", q("SELECT COUNT(*) FROM memory_entries WHERE scope = '<user>_mind'"),
            "| kind:brain outside <user>_mind:", q("SELECT COUNT(*) FROM memory_entries WHERE tags LIKE '%kind:brain%' AND scope != '<user>_mind'"))
      PY
      )
      ```
      Pass: `global: 0`, `you: 37 | kind:you outside you: 0`, `<user>_mind: 204 | kind:brain outside <user>_mind: 0`
      (37 and 205 were the counts on 2026-11-01; any numbers above 0 pass, the two `outside` counts
      must be `0`). Before A1 the copy held about 240 rows in scope `global` and none in `you`. <!-- src: memory_db.py _migration_8_split_global -->
      Fail: `global:` above 0, or an `outside` count above 0.

      **Seen:**
      ```
      [agent] PASS: global: 0; you: 37 | kind:you outside you: 0; <user>_mind: 205 | kind:brain outside <user>_mind: 0
      ```

- [x] **A4. `--scope global` is refused with the two choices, and nothing is written.**

      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/sb/env.sh || exit 1
        python src/utils/agent_skills/memory/memory_write.py --scope global --type fact --importance 5 --content "Checklist A4: this write names the old global scope and must be refused" || echo "exit=$? (expected)"
        python - <<'PY'
      import sqlite3
      c = sqlite3.connect("file:database/memory/memory.db?mode=ro", uri=True)
      print("rows with the A4 text:", c.execute("SELECT COUNT(*) FROM memory_entries WHERE content LIKE 'Checklist A4:%'").fetchone()[0])
      PY
      )
      ```
      Pass: `ERROR --scope global no longer exists: use --scope you (a rule about how the user works, true everywhere) or --scope <user>_mind (brain development)`,
      `exit=1 (expected)`, `rows with the A4 text: 0`. <!-- src: memory_write.py GLOBAL_REFUSED, write_to_memory; _common.py cli_finish -->
      Fail: an `OK Memory entry created` line, or a count above 0.

      **Seen:**
      ```
      [agent] PASS: ERROR --scope global no longer exists: use --scope you (...) or --scope <user>_mind (brain development); exit=1 (expected); rows with the A4 text: 0
      ```

- [x] **A5. A write with no project active lands in <user>_mind with a SIMP-M id.**
      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/sb/env.sh || exit 1
        N=$(python src/utils/agent_skills/memory/memory_write.py --type fact --importance 5 --content "Checklist A5: a sandbox write made with no project active lands in the <user>_mind scope" | sed -n 's/^OK Memory entry created with ID \([A-Z0-9-]*\).*/\1/p'); echo "$N" > "$SB/work/A5"; echo "A5=$N"
        python src/utils/agent_skills/memory/memory_read.py --id "$N" | head -1 )
      ```
      Pass: `A5=SIMP-M-D1-206` (the number may differ), then
      `SIMP-M-D1-206 [fact, importance 5, scope <user>_mind, authored <today>, active]` with no
      `(was #...)`: a new memory never had a number. <!-- src: memory_db.py add_entry, _default_scope, memory_prefix -->
      The id is the `A5=` value — write it here: ____
      Fail: `A5=` with nothing after it, or another scope.
      Expected — do not report: a `FILED under <user>_mind/<node> (auto, 0.xx)` line above it (the
      write is filed in the memory tree as it is made). <!-- src: memory_write.py file_entry -->

      **Seen:**
      ```
      [agent] PASS: A5=SIMP-M-D1-206; SIMP-M-D1-206 [fact, importance 5, scope <user>_mind, authored 2026-11-01, active]; FILED under <user>_mind/project-layer (auto, 0.71)
      ```

---

## B. Recall and search over every scope

- [x] **B1. Recall, a prompt about another project that does not name it: that project counts at 0.60.**
      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/sb/env.sh || exit 1
        <user> memory explain "should filter profiles live only on the Board screen as saved filter configurations" | grep -E "^lit nodes|^ADMITTED|DASH-M-D1-066" )
      ```
      Pass: the `lit nodes:` line starts with `<user>_dashboard/profile-board 0.60 (own 1.00)`, and
      `DASH-M-D1-066 tree s=0.61 n=0.60 lit=0.60 ...` is listed under `ADMITTED:`. 0.60 is the weight
      of a project other than the session's (here <user>_mind, no project active). <!-- src: memory_recall.py explain, _lit_line, _verdict; memory_tree.py ROOT_OTHER, walk_roots -->
      Fail: no `<user>_dashboard/profile-board` on the lit line.
      Expected — do not report: the other project's memory is shown even unnamed; other projects are
      weighed lower, not hidden.

      **Seen:**
      ```
      [agent] PASS: lit nodes: <user>_dashboard/profile-board 0.60 (own 1.00); ADMITTED DASH-M-D1-066 tree s=0.61 n=0.60 lit=0.60
      ```

- [x] **B2. The same prompt naming the project: its memories count at full weight.**
      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/sb/env.sh || exit 1
        <user> memory explain "in <user>_dashboard should filter profiles live only on the Board screen as saved filter configurations" | grep -E "^lit nodes|^ADMITTED|DASH-M-D1-066" )
      ```
      Pass: the `lit nodes:` line starts with `<user>_dashboard/profile-board 1.00 (own 1.00)`, and
      `DASH-M-D1-066 tree s=1.02 n=1.00 lit=1.00 ...` is under `ADMITTED:` (it was 0.60 / 0.61 in B1). <!-- src: memory_tree.py named_scopes, walk_roots (a named scope at root_project) -->
      Fail: `<user>_dashboard/profile-board 0.60` again.

      **Seen:**
      ```
      [agent] PASS: lit nodes: <user>_dashboard/profile-board 1.00 (own 1.00); ADMITTED DASH-M-D1-066 tree s=1.02 n=1.00 lit=1.00
      ```

- [x] **B3. Search with a project active: that project's memories come first, other scopes after.**

      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/sb/env.sh || exit 1
        SIMPLEX_PROJECT=<user>_dashboard <user> memory search --query "checklist runner marks evidence" --limit 14 > "$SB/work/B3.json" || echo "FAIL exit=$?"
        head -1 "$SB/work/B3.json"
        python - "$SB/work/B3.json" <<'PY'
      import json, sys
      text = open(sys.argv[1], encoding="utf-8").read()
      rows = json.loads(text[text.index("{"):])["results"]
      for i, r in enumerate(rows, 1):
          print(i, r["scope"], r["id"], r["score"])
      other = next((i for i, r in enumerate(rows, 1) if r["scope"] != rows[0]["scope"]), None)
      print("first:", rows[0]["scope"], "| first row of another scope:", other)
      PY
      )
      ```
      Pass: `OK Found 14 results using hybrid search`, 14 numbered rows, and a last line like
      `first: <user>_dashboard | first row of another scope: 9` (the row number may differ; it is
      well below the top). Rows of `you` and `<user>_mind` appear only after the leading
      <user>_dashboard rows. <!-- src: hybrid_search.py hybrid_search, main; semantic_search.py scope_weigher; memory_db.py scope_weight -->
      Fail: `first: <user>_mind`, or `first row of another scope: 2`.

      **Seen:**
      ```
      [agent] PASS: OK Found 14 results using hybrid search; rows 1-8 <user>_dashboard; first: <user>_dashboard | first row of another scope: 9
      ```

- [x] **B4. The same search with no project active: <user>_mind's memories lead instead.**

      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/sb/env.sh || exit 1
        <user> memory search --query "checklist runner marks evidence" --limit 14 > "$SB/work/B4.json" || echo "FAIL exit=$?"
        head -1 "$SB/work/B4.json"
        python - "$SB/work/B4.json" <<'PY'
      import json, sys
      text = open(sys.argv[1], encoding="utf-8").read()
      rows = json.loads(text[text.index("{"):])["results"]
      for i, r in enumerate(rows, 1):
          print(i, r["scope"], r["id"], r["score"])
      other = next((i for i, r in enumerate(rows, 1) if r["scope"] != rows[0]["scope"]), None)
      print("first:", rows[0]["scope"], "| first row of another scope:", other)
      PY
      )
      ```
      Pass: `first: <user>_mind | first row of another scope: 4` (the number may differ), and the
      <user>_dashboard rows of B3 now score lower (B3's top row `DASH-M-D1-046 0.9146` is here about
      0.55, its score times 0.6). <!-- src: memory_db.py scope_weight; memory_tree.py ROOT_OTHER -->
      Fail: `first: <user>_dashboard` with the same scores as B3.

      **Seen:**
      ```
      [agent] PASS: first: <user>_mind | first row of another scope: 4; DASH-M-D1-046 scored 0.5487 (0.9146 in B3)
      ```

- [x] **B5. Make a retired and a replaced sample memory (for B6 and B7).**
      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/sb/env.sh || exit 1
        W=src/utils/agent_skills/memory/memory_write.py; D="$SB/work"; ID='s/^OK Memory entry created with ID \([A-Z0-9-]*\).*/\1/p'
        R=$(python $W --type fact --importance 5 --content "Quokkabridge probe: the retired sample memory for the include-retired search step" 2>/dev/null | sed -n "$ID"); echo "$R" > "$D/R"; echo "R=$R"
        <user> memory retire "$R" --reason "checklist probe B5" || echo "FAIL exit=$?"
        O=$(python $W --type fact --importance 5 --content "Quokkabridge probe: the first wording, replaced in the next command" 2>/dev/null | sed -n "$ID"); echo "$O" > "$D/O"; echo "O=$O"
        N=$(python $W --type fact --importance 5 --supersedes "$O" --content "Quokkabridge probe: the second wording that replaced the first" 2>/dev/null | sed -n "$ID"); echo "$N" > "$D/N"; echo "N=$N" )
      ```
      Pass: `R=SIMP-M-D1-207`, `OK retired SIMP-M-D1-207: checklist probe B5`, `O=SIMP-M-D1-208`,
      `N=SIMP-M-D1-209` (numbers may differ; none empty). <!-- src: memory_retire.py main; memory_db.py supersede_entry -->
      Write them here — R: ____ O: ____ N: ____
      Fail: an empty `R=`, `O=` or `N=`, or an `ERROR` line.

      **Seen:**
      ```
      [agent] PASS: R=SIMP-M-D1-207; OK retired SIMP-M-D1-207: checklist probe B5; O=SIMP-M-D1-208; N=SIMP-M-D1-209
      ```

- [x] **B6. A plain search finds only the current wording.**

      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/sb/env.sh || exit 1
        <user> memory search --query quokkabridge --limit 20 > "$SB/work/B6.json" || echo "FAIL exit=$?"
        head -1 "$SB/work/B6.json"
        python - "$SB/work/B6.json" "$SB/work" <<'PY'
      import json, sys, pathlib
      text = open(sys.argv[1], encoding="utf-8").read()
      rows = {r["id"]: r for r in json.loads(text[text.index("{"):])["results"]}
      for name in ("R", "O", "N"):
          mid = (pathlib.Path(sys.argv[2]) / name).read_text(encoding="utf-8").strip()
          r = rows.get(mid)
          if r is None:
              print(name, mid, "not in the results")
          else:
              print(name, mid, "in the results, state", r.get("state", "(none shown)"), r.get("superseded_by") or r.get("retired_note") or "")
      PY
      )
      ```
      Pass: `OK Found 20 results using hybrid search` (no `not current` part), then
      `R SIMP-M-D1-207 not in the results`, `O SIMP-M-D1-208 not in the results`,
      `N SIMP-M-D1-209 in the results, state (none shown)` (a plain search adds no state to its
      results). <!-- src: memory_db.py scope_predicate; hybrid_search.py hybrid_search -->
      Fail: R or O in the results.

      **Seen:**
      ```
      [agent] PASS: OK Found 20 results using hybrid search; R SIMP-M-D1-207 not in the results; O SIMP-M-D1-208 not in the results; N SIMP-M-D1-209 in the results, state (none shown)
      ```

- [x] **B7. `--include-retired` also finds the retired and the replaced one, each with its state.**

      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/sb/env.sh || exit 1
        <user> memory search --query quokkabridge --limit 20 --include-retired > "$SB/work/B7.json" || echo "FAIL exit=$?"
        head -1 "$SB/work/B7.json"
        python - "$SB/work/B7.json" "$SB/work" <<'PY'
      import json, sys, pathlib
      text = open(sys.argv[1], encoding="utf-8").read()
      rows = {r["id"]: r for r in json.loads(text[text.index("{"):])["results"]}
      for name in ("R", "O", "N"):
          mid = (pathlib.Path(sys.argv[2]) / name).read_text(encoding="utf-8").strip()
          r = rows.get(mid)
          if r is None:
              print(name, mid, "not in the results")
          else:
              print(name, mid, "in the results, state", r.get("state", "(none shown)"), r.get("superseded_by") or r.get("retired_note") or "")
      PY
      )
      ```
      Pass: a first line `OK Found 20 results using hybrid search (9 not current)` (the counts may
      differ; the `(N not current)` part must be there), then
      `R SIMP-M-D1-207 in the results, state retired retired <today>: checklist probe B5`,
      `O SIMP-M-D1-208 in the results, state superseded SIMP-M-D1-209`,
      `N SIMP-M-D1-209 in the results, state active`. <!-- src: hybrid_search.py main (not current note); memory_db.py entry_state, retired_note, state_fields -->
      Fail: R or O `not in the results`, or no `(N not current)`.
      Expected — do not report: other old memories in the 20 results (also retired ones from the
      weekly sweep): the meaning search matches loosely; the step reads only R, O and N.

      **Seen:**
      ```
      [agent] PASS: OK Found 20 results using hybrid search (9 not current); R ... state retired retired 2026-11-01: checklist probe B5; O ... state superseded SIMP-M-D1-209; N ... state active
      ```

---

## C. Replacing a memory across scopes

- [x] **C1. Replacing a `you` memory without `--scope` keeps it in `you`.**
      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/sb/env.sh || exit 1
        W=src/utils/agent_skills/memory/memory_write.py; D="$SB/work"; ID='s/^OK Memory entry created with ID \([A-Z0-9-]*\).*/\1/p'
        python $W --scope you --type preference --importance 6 --content "Checklist C1: the user likes tea breaks announced, a sample rule about how the user works" > "$D/C1a.out" 2>/dev/null || echo "FAIL exit=$?"
        U1=$(sed -n "$ID" "$D/C1a.out"); echo "$U1" > "$D/U1"; echo "U1=$U1"
        python $W --supersedes "$U1" --type preference --importance 6 --content "Checklist C1: the user wants tea breaks announced ten minutes ahead, the rule as replaced" > "$D/C1b.out" 2>/dev/null || echo "FAIL exit=$?"
        grep "^OK" "$D/C1b.out"; U2=$(sed -n "$ID" "$D/C1b.out"); echo "$U2" > "$D/U2"; echo "U2=$U2"
        python src/utils/agent_skills/memory/memory_read.py --id "$U2" )
      ```
      Pass: `U1=USER-M-D1-038`, `OK linked under you/unsorted (from USER-M-D1-038)` (the new rule
      takes the old one's place in the memory tree), then `OK Memory entry created with ID USER-M-D1-039, superseding USER-M-D1-038`
      (no `(scope ...)` part: the scope did not change), `U2=USER-M-D1-039`, then
      `USER-M-D1-039 [preference, importance 6, scope you, authored <today>, active]`, its text,
      `  context: supersedes USER-M-D1-038` and `  supersedes USER-M-D1-038 (authored <today>): Checklist C1: the user likes tea breaks announced, ...`
      (numbers may differ). <!-- src: memory_write.py write_to_memory (_predecessor_scope); memory_db.py _supersede_message; memory_read.py describe_entry -->
      Write them here — U1: ____ U2: ____
      Fail: `scope <user>_mind` on the U2 line, or a `SIMP-M-` id for U2.

      **Seen:**
      ```
      [agent] PASS: U1=USER-M-D1-038; OK linked under you/unsorted (from USER-M-D1-038); OK Memory entry created with ID USER-M-D1-039, superseding USER-M-D1-038; USER-M-D1-039 [preference, importance 6, scope you, authored 2026-11-01, active] + supersedes USER-M-D1-038
      ```

- [x] **C2. Replacing it with `--scope <user>_dashboard` moves it to that project; both ends show the pointer.**
      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/sb/env.sh || exit 1
        W=src/utils/agent_skills/memory/memory_write.py; D="$SB/work"; ID='s/^OK Memory entry created with ID \([A-Z0-9-]*\).*/\1/p'; U2=$(cat "$D/U2")
        python $W --supersedes "$U2" --scope <user>_dashboard --type preference --importance 6 --content "Checklist C2: in this one project tea breaks are announced ten minutes ahead, the rule moved here" > "$D/C2.out" 2>/dev/null || echo "FAIL exit=$?"
        grep "^OK" "$D/C2.out"; P=$(sed -n "$ID" "$D/C2.out"); echo "$P" > "$D/C2"; echo "C2=$P"
        python src/utils/agent_skills/memory/memory_read.py --id "$U2"
        echo ---
        python src/utils/agent_skills/memory/memory_read.py --id "$P" )
      ```
      Pass: `OK Memory entry created with ID DASH-M-D1-080, superseding USER-M-D1-039 (scope you) by DASH-M-D1-080 (scope <user>_dashboard)`,
      `C2=DASH-M-D1-080`; the U2 line ends `scope you, authored <today>, superseded]` with
      `  superseded by DASH-M-D1-080 (authored <today>): Checklist C2: ...` under it; after `---`,
      `DASH-M-D1-080 [preference, importance 6, scope <user>_dashboard, authored <today>, active]`
      with `  supersedes USER-M-D1-038 ...` and `  supersedes USER-M-D1-039 ...` (numbers may differ). <!-- src: memory_db.py _supersede_message, entry_chain, entry_state; memory_read.py describe_entry, _entry_line -->
      Write it here — C2: ____
      Fail: `scope you` on the C2 line, `retired]` on the U2 line, or no `superseded by` line under U2.

      **Seen:**
      ```
      [agent] PASS: OK Memory entry created with ID DASH-M-D1-080, superseding USER-M-D1-039 (scope you) by DASH-M-D1-080 (scope <user>_dashboard); U2 line ends superseded] with superseded by DASH-M-D1-080; DASH-M-D1-080 [..., scope <user>_dashboard, ..., active] + two supersedes lines
      ```

---

## D. The conversion: `<user> memory split` on the sandbox copy

- [x] **D1. Refused while a registered project with memories has no folder; nothing is made.**
      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/sb/env.sh || exit 1
        mv "${SB:?}/projects/cornucopia2" "$SB/projects/cornucopia2.away" || exit 1
        B=$(ls database/backups | wc -l)
        <user> memory split || echo "exit=$? (refused, as expected)"
        echo "backup folders before: $B, after: $(ls database/backups | wc -l)"
        mv "$SB/projects/cornucopia2.away" "$SB/projects/cornucopia2" && echo "cornucopia2 folder put back" )
      ```
      Pass: `memory split: dry run (nothing is written at a live path)`, then
      `ERROR refused: project 'cornucopia2' has 66 memories and 2 tree nodes, but its folder /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/sb/projects/cornucopia2 (projects.yaml) does not exist: its store would land where no read looks. Fix its path in projects.yaml or restore the folder, then run it again`,
      `exit=1 (refused, as expected)`, the same number twice in `backup folders before: 1, after: 1`,
      and `cornucopia2 folder put back`. <!-- src: memory_split.py refusals, main -->
      Fail: a `backup:` line, or `OK dry run`.

      **Seen:**
      ```
      [agent] PASS: ERROR refused: project 'cornucopia2' has 66 memories and 2 tree nodes, but its folder .../sb/projects/cornucopia2 (projects.yaml) does not exist ...; exit=1; backup folders before: 1, after: 1; cornucopia2 folder put back
      ```

- [x] **D2. The dry run: one table row per store, every check ok, nothing at a live path changed.**
      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/sb/env.sh || exit 1
        H='import hashlib, sys; print(hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest()[:16])'
        H1=$(python -c "$H" database/memory/memory.db)
        <user> memory split || echo "FAIL exit=$?"
        echo "old file before: $H1, after: $(python -c "$H" database/memory/memory.db)"
        echo "store files at the live paths: $(ls database/memory.db database/memory/you.db "$SB"/projects/*/database/memory.db 2>/dev/null | wc -l)" )
      ```
      Pass: `memory split: dry run (nothing is written at a live path)`, a `backup:` and a `copy:` line,
      a table with the columns `scope store active inactive links nodes refiled result` and one row
      per scope (`you`, `<user>_mind`, then the projects: 14 rows on 2026-10-31), every row's result
      `ok`, `work folder kept: ...`, then
      `OK dry run: every check passed; nothing was written at a live path. <user> memory split --apply installs the stores and archives the old file`,
      the two hashes of `old file before: ..., after: ...` equal, and `store files at the live paths: 0`. <!-- src: memory_split.py main, _print_table, check -->
      Fail: a row whose result is not `ok`, `ERROR stopped at check ...`, different hashes, or a count above 0.
      Expected — do not report: the dry run writes a backup snapshot (`backup:`) and a work folder
      (`copy:`, `work folder kept:`); it never writes a store or moves the old file.

      **Seen:**
      ```
      [agent] PASS: 14 table rows, every result ok; OK dry run: every check passed; nothing was written at a live path ...; old file hashes equal; store files at the live paths: 0
      ```

- [x] **D3. `--apply` installs the stores and moves the old file to archive/.**
      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/sb/env.sh || exit 1
        <user> memory split --apply > "$SB/work/D3.out" 2>&1 || echo "FAIL exit=$?"
        cat "$SB/work/D3.out"
        sed -n 's/^OK split: \([0-9]*\) store(s).*/\1/p' "$SB/work/D3.out" > "$SB/work/K"; echo "K=$(cat "$SB/work/K")"
        ls database/memory/memory.db 2>&1; ls database/memory/archive/ )
      ```
      Pass: `memory split: --apply`, the `backup:` and `copy:` lines, one `install: <path>` line per store, an
      `archive: .../sb/brain/database/memory/memory.db -> .../sb/brain/database/memory/archive/<UTC time>-memory.db` line,
      the table as in D2 (every result `ok`), `work folder kept: ...`, then
      `OK split: 14 store(s) installed, the old file archived at .../archive/<UTC time>-memory.db; after: live layout split, 709 memories in 14 scope(s), counts equal to the archive`
      (the counts may differ), `K=14`,
      `ls: cannot access 'database/memory/memory.db': No such file or directory`, and the archive
      folder listing `<UTC time>-memory.db`. <!-- src: memory_split.py main, install, archive, after_check -->
      Write K here: ____
      Fail: `ERROR`, `moved back:` lines, or `database/memory/memory.db` still listed.
      Expected — do not report: `-wal` and `-shm` files beside the archive and the stores: SQLite's
      companion files, left by the read-only check afterwards (the `-wal` is empty).

      **Seen:**
      ```
      [agent] PASS: 14 install: lines; archive: .../memory/memory.db -> .../archive/20261101-09....Z-memory.db; OK split: 14 store(s) installed ... 709 memories in 14 scope(s), counts equal to the archive; K=14; ls: cannot access 'database/memory/memory.db'
      ```

- [x] **D4. After the split a memory write lands in <user>_mind's own store, and the digest shows it.**

      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/sb/env.sh || exit 1
        python src/utils/agent_skills/memory/memory_write.py --type decision --importance 6 --content "Checklist D4: after the split this sandbox decision goes into the <user>_mind store file" > "$SB/work/D4.out" 2>/dev/null || echo "FAIL exit=$?"
        N=$(sed -n 's/^OK Memory entry created with ID \([A-Z0-9-]*\).*/\1/p' "$SB/work/D4.out"); echo "$N" > "$SB/work/D4"; echo "D4=$N"
        python - "$N" <<'PY'
      import sqlite3, sys
      c = sqlite3.connect("file:database/memory.db?mode=ro", uri=True)
      print("rows with that id in database/memory.db:", c.execute("SELECT COUNT(*) FROM memory_entries WHERE id = ?", (sys.argv[1],)).fetchone()[0])
      PY
        <user> digest 2>/dev/null | grep -A1 "^## Recent Decisions"
      )
      ```
      Pass: `D4=SIMP-M-D1-210` (the number may differ; it continues the <user>_mind counter),
      `rows with that id in database/memory.db: 1`, then `## Recent Decisions (14d)` and
      `- [<today>] Checklist D4: after the split this sandbox decision goes into the <user>_mind store file`. <!-- src: memory_db.py get_connection, store_path; project_resolver.py get_memory_db_path; session_digest.py _get_recent_decisions, _compose -->
      Fail: an empty `D4=`, a count of `0`, or another decision on the line under the heading.

      **Seen:**
      ```
      [agent] PASS: D4=SIMP-M-D1-210; rows with that id in database/memory.db: 1; ## Recent Decisions (14d) / - [2026-11-01] Checklist D4: after the split this sandbox decision goes into the <user>_mind store file
      ```

- [x] **D5. Recall still works on the stores, and the C2 pointer is followed from you.db into the project's store.**

      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/sb/env.sh || exit 1
        <user> memory explain "in <user>_dashboard should filter profiles live only on the Board screen as saved filter configurations" | grep -E "^lit nodes|^ADMITTED|DASH-M-D1-066"
        U2=$(cat "$SB/work/U2"); P=$(cat "$SB/work/C2")
        python src/utils/agent_skills/memory/memory_read.py --id "$U2"
        python - "$U2" "$P" "$SB" <<'PY'
      import sqlite3, sys
      u, p, sb = sys.argv[1:]
      for label, path, mid in (("database/memory/you.db", "database/memory/you.db", u),
                               ("projects/<user>_dashboard/database/memory.db", sb + "/projects/<user>_dashboard/database/memory.db", p)):
          c = sqlite3.connect("file:" + path + "?mode=ro", uri=True)
          print(mid, "in", label + ":", c.execute("SELECT COUNT(*) FROM memory_entries WHERE id = ?", (mid,)).fetchone()[0])
      PY
      )
      ```
      Pass: the lit line starts `<user>_dashboard/profile-board 1.00` and `DASH-M-D1-066 tree s=1.02 ...`
      is under `ADMITTED:`, as in B2; the U2 line (`USER-M-D1-039 ... scope you ... superseded]`) with
      `  superseded by DASH-M-D1-080 ...` under it; then `USER-M-D1-039 in database/memory/you.db: 1`
      and `DASH-M-D1-080 in projects/<user>_dashboard/database/memory.db: 1` (your ids from C1 and C2). <!-- src: memory_recall.py candidates (POOL_SCOPE '*'); memory_db.py entry_chain, _row_of, locate_entry -->
      Fail: `ADMITTED:` followed by `(none)`, no `superseded by` line, or a count of `0`.

      **Seen:**
      ```
      [agent] PASS: lit <user>_dashboard/profile-board 1.00, DASH-M-D1-066 admitted s=1.02; USER-M-D1-039 ... superseded] + superseded by DASH-M-D1-080; USER-M-D1-039 in database/memory/you.db: 1; DASH-M-D1-080 in projects/<user>_dashboard/database/memory.db: 1
      ```

- [x] **D6. `<user> doctor` shows one line per store.**
      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/sb/env.sh || exit 1
        <user> doctor > "$SB/work/D6.out" 2>/dev/null; grep -E '^\[.{4}\] memory' "$SB/work/D6.out"
        echo "store lines: $(grep -c '\] memory store ' "$SB/work/D6.out"), stores installed in D3: $(cat "$SB/work/K")" )
      ```
      Pass: `[ OK ] memory: 710 entries in 14 store(s), last write <today>`, then one line per store
      such as `[ OK ] memory store you: 39 entries, schema v8, integrity and foreign keys clean`
      (you, <user>_mind, then each project), `[INFO] memory archive: .../archive/<UTC time>-memory.db (6.0 MiB): archived combined memory file, kept by design`,
      `[ OK ] memory ids: no memory id active in two of 14 stores`, the memory sweep and memory tree
      lines, and `store lines: 14, stores installed in D3: 14` (the two numbers equal). <!-- src: doctor.py check_memory_db, _check_store, check_memory_split_leftovers, check_memory_ids -->
      Fail: a `[FAIL] memory` line, or two different numbers on the last line. Before D3 the same
      command printed a single `[ OK ] memory: N entries, ...` line and no `memory store` lines.
      Expected — do not report: doctor's `RESULT: DEGRADED` in the sandbox. Its project folders are
      empty, so `tickets` fails (`no tickets.db`) and `projects.yaml` warns (`ref_file missing`), and
      ingest discovery and the generation record warn about the copy's folder; the step reads only
      the `memory` lines.

      **Seen:**
      ```
      [agent] PASS: [ OK ] memory: 710 entries in 14 store(s), last write 2026-11-01; 14 [ OK ] memory store <scope>: ... schema v8, integrity and foreign keys clean; [INFO] memory archive; [ OK ] memory ids: no memory id active in two of 14 stores; store lines: 14, stores installed in D3: 14
      ```

---

## E. A project that commits its databases (pretend computers and temp remotes; never your real alpaca folder or repo)

- [x] **E1. Make two pretend computers A and B and a temp remote.** Each computer is its own copy
      of the worktree's code with its own empty databases and its own projects.yaml (machine `E1`
      on A, `E2` on B) registering one project `demo` with `commit_db: true` at that computer's
      clone of the temp remote. The remote starts with one commit: a README, a `.gitignore` of
      `database/` and a ref file with a Pushing line and a line about `database/`.

      ```
      ( WT=/home/<user>/projects/<user>_mind-180; LPY=/home/<user>/projects/<user>_mind/venv/bin/python; E=/home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/e
        export GIT_CEILING_DIRECTORIES="$(dirname "$E")"
        rm -rf "${E:?}"; mkdir -p "$E/seed" "$E/work"
        git init -q --bare -b main "$E/remote.git"
        cd "$E/seed" && git init -q -b main || exit 1
        printf '# demo\n' > README.md
        printf 'database/\n' > .gitignore
        printf '# demo ref file\n- Pushing: allowed after the user says yes\n- Git: database/ is git-ignored (local state)\n' > CLAUDE.md.ref
        git add -A && git commit -q -m "demo: first commit" && git push -q "$E/remote.git" main || exit 1
        for C in A B; do
          M=$([ "$C" = A ] && echo E1 || echo E2); BR="$E/$C/brain"
          git clone -q "$E/remote.git" "$E/$C/demo" && git -C "$E/$C/demo" config pull.rebase false
          mkdir -p "$BR"
          rsync -a --exclude .git --exclude venv --exclude .work --exclude design --exclude __pycache__ --exclude '*.db' --exclude '*.db-wal' --exclude '*.db-shm' "$WT/" "$BR/"
          printf '{\n  "onboarding_complete": true\n}\n' > "$BR/database/config.json"
          printf 'machine: %s\nprojects:\n  demo:\n    path: %s\n    ref_file: CLAUDE.md.ref\n    ticket_prefix: DEMO\n    commit_db: true\n' "$M" "$E/$C/demo" > "$BR/projects.yaml"
          mkdir -p "$BR/venv/bin"
          printf '#!/bin/sh\nexport PYTHONPATH="%s/src"\nexec "%s" "$@"\n' "$BR" "$LPY" > "$BR/venv/bin/python"
          printf '#!/bin/sh\nexec "%s/venv/bin/python" -m <user>_cli "$@"\n' "$BR" > "$BR/venv/bin/<user>"
          chmod +x "$BR/venv/bin/python" "$BR/venv/bin/<user>"
          printf 'export E="%s" BR="%s" P="%s"\nexport PATH="%s/venv/bin:$PATH" GIT_CEILING_DIRECTORIES="%s" GIT_MERGE_AUTOEDIT=no\nunset ANTHROPIC_API_KEY SIMPLEX_PROJECT\ncd "%s"\n' "$E" "$BR" "$E/$C/demo" "$BR" "$(dirname "$E")" "$BR" > "$E/$C/env.sh"
        done
        echo "computers ready: $E/A $E/B"; git -C "$E/A/demo" log --oneline; git -C "$E/B/demo" log --oneline )
      ```
      Pass: `computers ready: /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/e/A /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/e/B`,
      then the same `<sha> demo: first commit` line twice.
      Fail: an error from git or rsync. (`pull.rebase false` and `GIT_MERGE_AUTOEDIT=no` make the
      later pulls merge without asking for a message.)

      **Seen:**
      ```
      [agent] PASS: computers ready: .../e/A .../e/B; <sha> demo: first commit twice
      ```

- [x] **E2. Computer A, the dry run: what would change, and nothing changed.**
      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/e/A/env.sh || exit 1
        <user> project db setup demo || echo "FAIL exit=$?"
        echo "git status after the dry run:"; git -C "$P" status --short; echo "(end of git status)" )
      ```
      Pass: `<user> project db setup demo (.../e/A/demo): dry run, nothing is changed (--apply makes the changes marked WOULD)`, then nine `WOULD` lines:
      `WOULD .gitignore: line 1: "database/" -> "database/*" (git cannot re-include a file under an ignored folder)`,
      `WOULD .gitignore: the # <user>_mind commit_db block: track database/tickets.db and database/memory.db, ignore their -wal, -shm and -journal files`,
      `WOULD .gitattributes: the # <user>_mind commit_db block: database/tickets.db and database/memory.db merge=<user>-db -diff`,
      `WOULD .git/config: merge.<user>-db.name = <user>_mind: project databases merged by id`,
      `WOULD .git/config: merge.<user>-db.driver = .../e/A/brain/venv/bin/python .../e/A/brain/src/utils/agent_skills/project_db_git.py merge %O %A %B %P`,
      and `WOULD .git/hooks/<hook>: create it with the # <user>_mind commit_db block` for pre-commit,
      post-commit, post-merge and post-checkout; then
      `NOTE CLAUDE.md.ref line 3 names the databases; check it still holds once they are committed: - Git: database/ is git-ignored (local state)`,
      the `Then commit ...` lines with `git -C .../e/A/demo add .gitignore .gitattributes`,
      `A commit of the databases alone: git add database/tickets.db database/memory.db first (or git commit -a); git counts nothing the hook stages when nothing else is staged`,
      and nothing between `git status after the dry run:` and `(end of git status)`. <!-- src: project_db_git.py setup, _plan_gitignore, _plan_gitattributes, _plan_driver, _plan_hooks, _ref_file_lines, STAGE_FIRST -->
      Fail: a `DONE` line, or a file listed by git status.

      **Seen:**
      ```
      [agent] PASS: dry run, nothing is changed (--apply makes the changes marked WOULD); 9 WOULD lines; NOTE CLAUDE.md.ref line 3 names the databases; empty git status
      ```

- [x] **E3. Computer A, `--apply`: the changes are made.**
      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/e/A/env.sh || exit 1
        <user> project db setup demo --apply || echo "FAIL exit=$?"
        git -C "$P" status --short; ls "$P/.git/hooks" | grep -v sample; head -2 "$P/.gitignore" )
      ```
      Pass: `<user> project db setup demo (.../e/A/demo): done`, the same nine lines as E2 with
      `DONE` for `WOULD`, the NOTE and the commit lines; then ` M .gitignore` and `?? .gitattributes`;
      the four hooks `post-checkout`, `post-commit`, `post-merge`, `pre-commit`; and
      `# <user>_mind commit_db: was "database/"; git cannot re-include a file under an ignored folder`
      over `database/*`. <!-- src: project_db_git.py setup, _plan_gitignore -->
      Fail: `ERROR <user> project db setup demo: ...`, or a hook missing.

      **Seen:**
      ```
      [agent] PASS: done; 9 DONE lines; ' M .gitignore', '?? .gitattributes'; hooks post-checkout post-commit post-merge pre-commit; # <user>_mind commit_db: was "database/" ... over database/*
      ```

- [x] **E4. Computer A, `--apply` again changes nothing.**
      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/e/A/env.sh || exit 1
        <user> project db setup demo --apply > "$E/work/E4.out" || echo "FAIL exit=$?"
        cat "$E/work/E4.out"; echo "DONE lines: $(grep -c '^  DONE' "$E/work/E4.out")" )
      ```
      Pass: `<user> project db setup demo (.../e/A/demo): nothing to change`, eight lines starting
      `  OK ` (.gitignore, .gitattributes, the two .git/config keys, the four hooks), and `DONE lines: 0`. <!-- src: project_db_git.py setup -->
      Fail: `DONE lines:` above 0.

      **Seen:**
      ```
      [agent] PASS: nothing to change; 8 OK lines; DONE lines: 0
      ```

- [x] **E5. Computer A adds a ticket and a memory, commits the setup with the databases, and pushes.**
      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/e/A/env.sh || exit 1
        T=$(python src/utils/agent_skills/tickets/ticket_create.py --type task --priority low --target demo --title "Check the backup schedule (made on computer A)" | sed -n 's/^OK \(DEMO-[A-Z0-9-]*\) created$/\1/p'); echo "$T" > "$E/work/TA1"; echo "TA1=$T"
        M=$(python src/utils/agent_skills/memory/memory_write.py --scope demo --type fact --importance 5 --content "Computer A wrote this demo memory before the databases were first committed" | sed -n 's/^OK Memory entry created with ID \([A-Z0-9-]*\).*/\1/p'); echo "$M" > "$E/work/MA1"; echo "MA1=$M"
        cd "$P" && git add .gitignore .gitattributes database/tickets.db database/memory.db && git commit -q -m "Track the <user>_mind databases (commit_db)" && git push -q origin main || echo "FAIL exit=$?"
        git log --oneline --stat -1 )
      ```
      Pass: `TA1=DEMO-E1-001`, `MA1=DEMO-M-E1-001` with no `WARN memory store ... is not git-ignored`
      line (a commit_db project's store is tracked on purpose), then the commit `Track the <user>_mind databases (commit_db)`
      with four files: `.gitattributes`, `.gitignore`, `database/memory.db | Bin 0 -> ... bytes`,
      `database/tickets.db | Bin 0 -> ... bytes`. <!-- src: tickets/ticket_create.py main; memory_db.py memory_prefix, _mint_id, _warn_if_not_ignored -->
      Fail: an empty `TA1=` or `MA1=`, a `WARN memory store ... is not git-ignored` line, `FAIL exit=`,
      or the databases missing from the commit.

      **Seen:**
      ```
      [agent] PASS: TA1=DEMO-E1-001; MA1=DEMO-M-E1-001; no WARN line (0 in the output); commit Track the <user>_mind databases (commit_db) with .gitattributes, .gitignore, database/memory.db Bin 0 -> 143360, database/tickets.db Bin 0 -> 81920
      ```

- [x] **E6. Computer B: db pull refuses before setup; after a plain pull and the setup, B is wired.**
      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/e/B/env.sh || exit 1
        <user> project db pull demo || echo "exit=$? (refused, as expected)"
        git -C "$P" pull -q || echo "FAIL exit=$?"
        <user> project db setup demo --apply || echo "FAIL exit=$?"
        git -C "$P" status --short; echo "(end of git status)" )
      ```
      Pass (the ERROR line goes to stderr, so it may print above or below the next line): `ERROR <user> project db pull demo: this computer is not set up for it (merge driver not configured; hooks pre-commit missing, post-commit missing, post-merge missing, post-checkout missing); run <user> project db setup demo (a dry run), then again with --apply`
      and `exit=1 (refused, as expected)`; then `<user> project db setup demo (.../e/B/demo): done` with
      `OK .gitignore`, `OK .gitattributes` (they came with the pull) and six `DONE` lines (the two
      .git/config keys, the four hooks); nothing before `(end of git status)`. <!-- src: project_db_git.py pull, local_problems, setup_command, setup -->
      Fail: `DONE .gitignore` (the pull did not bring A's commit), or a file in git status.

      **Seen:**
      ```
      [agent] PASS: ERROR <user> project db pull demo: this computer is not set up for it (merge driver not configured; hooks ... missing); exit=1; setup done with OK .gitignore, OK .gitattributes and 6 DONE; empty git status
      ```

- [x] **E7. Computer B adds a ticket and a memory, commits only the databases (git add first), and pushes.**
      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/e/B/env.sh || exit 1
        T=$(python src/utils/agent_skills/tickets/ticket_create.py --type task --priority low --target demo --title "Rename the export folder (made on computer B)" | sed -n 's/^OK \(DEMO-[A-Z0-9-]*\) created$/\1/p'); echo "$T" > "$E/work/TB"; echo "TB=$T"
        M=$(python src/utils/agent_skills/memory/memory_write.py --scope demo --type fact --importance 5 --content "Computer B wrote this demo memory while computer A was offline" 2>/dev/null | sed -n 's/^OK Memory entry created with ID \([A-Z0-9-]*\).*/\1/p'); echo "$M" > "$E/work/MB"; echo "MB=$M"
        cd "$P" && git add database/tickets.db database/memory.db && git commit -q -m "demo: records from computer B" && git push -q origin main || echo "FAIL exit=$?"
        git log --oneline -1; git status --short; echo "(end of git status)" )
      ```
      Pass: `TB=DEMO-E2-002`, `MB=DEMO-M-E2-002`, `<sha> demo: records from computer B`, nothing
      before `(end of git status)`. <!-- src: tickets/ticket_create.py main; memory_db.py _mint_id -->
      Fail: an empty value, or `FAIL exit=`.
      Expected — do not report: the numbers start at 002 on B. The counter lives in the database
      that came from A; the machine part (`E2`) is what keeps the two computers' ids apart.

      **Seen:**
      ```
      [agent] PASS: TB=DEMO-E2-002; MB=DEMO-M-E2-002; <sha> demo: records from computer B; empty git status
      ```

- [x] **E8. Computer A adds a second ticket and memory; db pull refuses while they are not committed.**
      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/e/A/env.sh || exit 1
        T=$(python src/utils/agent_skills/tickets/ticket_create.py --type task --priority low --target demo --title "Order label printer paper (made on computer A)" | sed -n 's/^OK \(DEMO-[A-Z0-9-]*\) created$/\1/p'); echo "$T" > "$E/work/TA2"; echo "TA2=$T"
        M=$(python src/utils/agent_skills/memory/memory_write.py --scope demo --type fact --importance 5 --content "Computer A added a second demo memory before pulling from the remote" | sed -n 's/^OK Memory entry created with ID \([A-Z0-9-]*\).*/\1/p'); echo "$M" > "$E/work/MA2"; echo "MA2=$M"
        <user> project db pull demo || echo "exit=$? (refused, as expected)" )
      ```
      Pass: `TA2=DEMO-E1-002`, `MA2=DEMO-M-E1-002`, then
      `ERROR <user> project db pull demo: database/tickets.db and database/memory.db have changes not committed; run <user> project db pull demo --commit (commits only the two databases), or git -C .../e/A/demo add database/tickets.db database/memory.db and git -C .../e/A/demo commit, then run it again`
      and `exit=1 (refused, as expected)`. <!-- src: project_db_git.py pull, _uncommitted -->
      Fail: `Merge made` or `Fast-forward` (it pulled with uncommitted databases).

      **Seen:**
      ```
      [agent] PASS: TA2=DEMO-E1-002; MA2=DEMO-M-E1-002; ERROR <user> project db pull demo: database/tickets.db and database/memory.db have changes not committed; run ... --commit ...; exit=1
      ```

- [x] **E9. Computer A, `db pull --commit`: the databases are committed, B's commit is merged by the driver, A pushes.**
      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/e/A/env.sh || exit 1
        <user> project db pull demo --commit || echo "FAIL exit=$?"
        git -C "$P" push -q origin main || echo "FAIL exit=$?"
        git -C "$P" log --oneline --graph -4; git -C "$P" status --short; echo "(end of git status)" )
      ```
      Pass: first `committed database/tickets.db, database/memory.db: chore: databases before pull (not pushed)`,
      then git's `Auto-merging database/memory.db`, `Auto-merging database/tickets.db`,
      `Merge made by the 'ort' strategy.`; the graph shows a merge commit over
      `chore: databases before pull` and `demo: records from computer B`; nothing before
      `(end of git status)`. <!-- src: project_db_git.py pull (flush=True), _commit_databases, PULL_COMMIT, merge -->
      Fail: `CONFLICT`, `<user>-db: ... failed`, `FAIL exit=`, or the `committed ...` line after git's lines.

      **Seen:**
      ```
      [agent] PASS: committed database/tickets.db, database/memory.db: chore: databases before pull (not pushed) printed first, then Auto-merging database/memory.db, Auto-merging database/tickets.db, Merge made by the 'ort' strategy.; graph merge over chore + B's commit; empty git status
      ```

- [x] **E10. Computer B pulls; both computers now hold all three tickets and all three memories.**

      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/e/B/env.sh || exit 1
        <user> project db pull demo || echo "FAIL exit=$?"
        for C in A B; do
          python - "$E/$C/demo" "$E/work" "$C" <<'PY'
      import pathlib, sqlite3, sys
      repo, work, who = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), sys.argv[3]
      want = {f: (work / f).read_text(encoding="utf-8").strip() for f in ("TA1", "TB", "TA2", "MA1", "MB", "MA2")}
      t = {r[0] for r in sqlite3.connect(f"file:{repo / 'database/tickets.db'}?mode=ro", uri=True).execute("SELECT id FROM tickets")}
      m = {r[0] for r in sqlite3.connect(f"file:{repo / 'database/memory.db'}?mode=ro", uri=True).execute("SELECT id FROM memory_entries")}
      tk = [want[f] for f in ("TA1", "TB", "TA2")]; mm = [want[f] for f in ("MA1", "MB", "MA2")]
      print(f"computer {who}: tickets {sum(x in t for x in tk)} of 3 ({' '.join(tk)}), memories {sum(x in m for x in mm)} of 3 ({' '.join(mm)})")
      PY
        done
        git -C "$P" status --short; echo "(end of git status)"
      )
      ```
      Pass: git's `Fast-forward` with `database/memory.db` and `database/tickets.db`, then
      `computer A: tickets 3 of 3 (DEMO-E1-001 DEMO-E2-002 DEMO-E1-002), memories 3 of 3 (DEMO-M-E1-001 DEMO-M-E2-002 DEMO-M-E1-002)`
      and the same line for `computer B`; nothing before `(end of git status)`.
      Fail: a count below 3 on either computer.

      **Seen:**
      ```
      [agent] PASS: Fast-forward; computer A: tickets 3 of 3 (DEMO-E1-001 DEMO-E2-002 DEMO-E1-002), memories 3 of 3 (DEMO-M-E1-001 DEMO-M-E2-002 DEMO-M-E1-002); same for computer B
      ```

- [x] **E11. `<user> project db status` on both computers: everything wired, the databases tracked and flushed.**
      ```
      ( for C in A B; do source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/e/$C/env.sh || exit 1; echo "== computer $C"; <user> project db status || echo "FAIL exit=$?"; done )
      ```
      Pass: for each computer, `demo (.../e/<A or B>/demo)` and
      `  commit_db: true`, `  .gitignore: the databases tracked, their temp files ignored`,
      `  .gitattributes: merge=<user>-db -diff`, `  merge driver (this computer): ok`,
      `  hooks (this computer): pre-commit ok, post-commit ok, post-merge ok, post-checkout ok`,
      `  tracked in git: database/tickets.db yes, database/memory.db yes`,
      `  WAL: database/tickets.db flushed, database/memory.db flushed` and the `git add ... first` line. <!-- src: project_db_git.py status, _status_lines, local_state -->
      Fail: `not configured`, `missing`, `differs` or `no` in those lines.

      **Seen:**
      ```
      [agent] PASS: both computers: merge driver (this computer): ok; hooks: pre-commit ok, post-commit ok, post-merge ok, post-checkout ok; tracked in git: yes, yes; WAL: flushed, flushed
      ```

### E12 to E17: alpaca's memories shared, and a second computer that still has its own combined file

These steps use the sandbox brain after D3 as computer D1. Its alpaca store (the copy of your alpaca
memories that D3 installed in `sb/projects/alpaca`, a sandbox folder) becomes a commit_db project with
a temp remote; a pretend laptop L9 with its own alpaca memories in an old combined file then pulls it
and converts.

- [x] **E12. D1: the sandbox's alpaca folder becomes a commit_db project, its store committed and pushed to a temp remote.**
      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/sb/env.sh || exit 1
        A="${SB:?}/projects/alpaca"; [ -f "$A/database/memory.db" ] || { echo "ERROR no alpaca store in the sandbox: run D3 first"; exit 1; }
        python - "$BR/projects.yaml" <<'PY'
      import pathlib, re, sys
      p = pathlib.Path(sys.argv[1]); t = p.read_text(encoding="utf-8")
      if "commit_db: true" not in t:
          t = re.sub(r"(\n  alpaca:\n(?:    .*\n)*?    ticket_prefix: TBOT)\n", r"\1\n    commit_db: true\n", t, count=1)
          p.write_text(t, encoding="utf-8")
      print("alpaca commit_db in the sandbox's projects.yaml:", "commit_db: true" in t)
      PY
        git init -q --bare -b main "$SB/alpaca-remote.git" && git -C "$A" init -q -b main && git -C "$A" remote add origin "$SB/alpaca-remote.git" || exit 1
        printf '# alpaca (sandbox copy)\n- Pushing: allowed after the user says yes\n' > "$A/CLAUDE.md.ref"
        <user> project db setup alpaca --apply | grep -E "^<user> project db setup|DONE" || echo "FAIL setup"
        cd "$A" && git add .gitignore .gitattributes CLAUDE.md.ref database/memory.db && git commit -q -m "alpaca sandbox: track the memory store" && git push -q -u origin main || echo "FAIL exit=$?"
        git log --oneline --stat -1; git status --short; echo "(end of git status)" )
      ```
      Pass: `alpaca commit_db in the sandbox's projects.yaml: True`,
      `<user> project db setup alpaca (.../sb/projects/alpaca): done` with eight `DONE` lines (the
      .gitignore and .gitattributes blocks, the two .git/config keys, the four hooks), then the commit
      `alpaca sandbox: track the memory store` with `.gitattributes`, `.gitignore`, `CLAUDE.md.ref` and
      `database/memory.db | Bin 0 -> ... bytes`, and nothing before `(end of git status)`. <!-- src: project_db_git.py setup; project_resolver.py commits_db -->
      Fail: `True` missing, an `ERROR` line, or `FAIL`.
      Expected — do not report: the folder is the sandbox's, made in P2; your real alpaca folder and
      its GitHub repo are never read or written.

      **Seen:**
      ```
      [agent] PASS: alpaca commit_db in the sandbox's projects.yaml: True; setup alpaca (.../sb/projects/alpaca): done with 8 DONE lines; commit alpaca sandbox: track the memory store with .gitattributes, .gitignore, CLAUDE.md.ref, database/memory.db Bin 0 -> 319488; empty git status
      ```

- [x] **E13. D1: replacing an alpaca memory with one in `you` is refused, and the shared store stays as it was.**
      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/sb/env.sh || exit 1
        H='import hashlib, sys; print(hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest()[:16])'; S="$SB/projects/alpaca/database/memory.db"
        H1=$(python -c "$H" "$S")
        python src/utils/agent_skills/memory/memory_write.py --supersedes TBOT-M-D1-001 --scope you --type preference --importance 6 --content "Checklist E13: a rule taken out of alpaca into you, which must be refused" || echo "exit=$? (refused, as expected)"
        python src/utils/agent_skills/memory/memory_read.py --id TBOT-M-D1-001 | head -1
        echo "alpaca store before: $H1, after: $(python -c "$H" "$S")"
        git -C "$SB/projects/alpaca" status --short; echo "(end of git status)" )
      ```
      Pass: `ERROR Refused: TBOT-M-D1-001 is not superseded and nothing was written: the store of commit_db project 'alpaca' is shared with your other computers through git; taking a memory out of it into scope 'you' (a store that is not shared) would remove it from the other computers' stores on their next pull. To keep it on both computers, write the new fact in the project's own scope (--scope alpaca)`,
      `exit=1 (refused, as expected)`, `TBOT-M-D1-001 (was #556) [decision, importance 7, scope alpaca, authored 2026-10-24, active]`,
      two equal hashes on `alpaca store before: ..., after: ...` (reading it in another project's
      session changed nothing either), and nothing before `(end of git status)`. <!-- src: memory_db.py supersede_entry, leaving_synced_store, synced_store, quiet_store -->
      Fail: `OK Memory entry created`, `superseded]` on the TBOT line, different hashes, or ` M database/memory.db`.

      **Seen:**
      ```
      [agent] PASS: ERROR Refused: TBOT-M-D1-001 is not superseded and nothing was written: the store of commit_db project 'alpaca' is shared ... (--scope alpaca); exit=1; TBOT-M-D1-001 (was #556) [decision, ..., scope alpaca, ..., active]; alpaca store hashes equal; empty git status
      ```

- [x] **E14. Make the laptop L9: its own brain with an old combined file holding its own alpaca memories, and a clone of the alpaca remote.**
      The combined file is built from the safety copy A1 took (schema 6), emptied, with three rows of
      the laptop's own: a `you` rule that has the same old number as D1's `TBOT-M-D1-001`, and two
      alpaca memories.
      ```
      ( WT=/home/<user>/projects/<user>_mind-180; LPY=/home/<user>/projects/<user>_mind/venv/bin/python
        E=/home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/e; SB=/home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/sb
        L="$E/L9"; BR="$L/brain"; export GIT_CEILING_DIRECTORIES="$(dirname "$E")"
        [ -d "$SB/alpaca-remote.git" ] || { echo "ERROR no sandbox alpaca remote: run E12 first"; exit 1; }
        rm -rf "${L:?}"; mkdir -p "$BR/database/memory" "$BR/venv/bin" "$E/work"
        git clone -q "$SB/alpaca-remote.git" "$L/alpaca" && git -C "$L/alpaca" config pull.rebase false || exit 1
        rsync -a --exclude .git --exclude venv --exclude .work --exclude design --exclude __pycache__ --exclude '*.db' --exclude '*.db-wal' --exclude '*.db-shm' "$WT/" "$BR/"
        printf '{\n  "onboarding_complete": true\n}\n' > "$BR/database/config.json"
        printf 'machine: L9\nprojects:\n  alpaca:\n    path: %s\n    ref_file: CLAUDE.md.ref\n    ticket_prefix: TBOT\n    commit_db: true\n' "$L/alpaca" > "$BR/projects.yaml"
        printf '#!/bin/sh\nexport PYTHONPATH="%s/src"\nexec "%s" "$@"\n' "$BR" "$LPY" > "$BR/venv/bin/python"
        printf '#!/bin/sh\nexec "%s/venv/bin/python" -m <user>_cli "$@"\n' "$BR" > "$BR/venv/bin/<user>"
        chmod +x "$BR/venv/bin/python" "$BR/venv/bin/<user>"
        printf 'export E="%s" SB="%s" BR="%s" P="%s"\nexport PATH="%s/venv/bin:$PATH" GIT_CEILING_DIRECTORIES="%s" GIT_MERGE_AUTOEDIT=no\nunset ANTHROPIC_API_KEY SIMPLEX_PROJECT\ncd "%s"\n' "$E" "$SB" "$BR" "$L/alpaca" "$BR" "$(dirname "$E")" "$BR" > "$L/env.sh"
        "$LPY" - "$SB" "$BR" <<'PY'
      import glob, hashlib, sqlite3, sys
      sb, br = sys.argv[1:]
      old = sqlite3.connect(f"file:{sb}/projects/alpaca/database/memory.db?mode=ro", uri=True).execute(
          "SELECT old_id FROM memory_entries WHERE id = 'TBOT-M-D1-001'").fetchone()[0]
      src = sqlite3.connect(f"file:{sorted(glob.glob(sb + '/brain/database/backups/*-pre-memory-v7/memory.db'))[0]}?mode=ro", uri=True)
      dst = sqlite3.connect(f"{br}/database/memory/memory.db"); src.backup(dst); src.close()
      dst.execute("PRAGMA foreign_keys = OFF")
      for table in ("memory_node_links", "node_keywords", "memory_nodes", "memory_access_log", "memory_entries", "daily_logs"):
          dst.execute(f"DELETE FROM {table}")
      rows = [(old, "preference", "Laptop L9 rule: the user wants the laptop to stay quiet after ten at night", "global", '["kind:you"]'),
              (9001, "fact", "Laptop L9 alpaca memory one: the laptop ran the hourly backtest on battery power", "alpaca", "[]"),
              (9002, "fact", "Laptop L9 alpaca memory two: the laptop's Gemini sandbox key was rotated on the train", "alpaca", "[]")]
      for rid, kind, text, scope, tags in rows:
          dst.execute("INSERT INTO memory_entries (id, type, content, content_hash, scope, tags) VALUES (?, ?, ?, ?, ?, ?)",
                      (rid, kind, text, hashlib.sha256(text.strip().lower().encode()).hexdigest()[:16], scope, tags))
      dst.commit()
      print("laptop combined file: schema", dst.execute("PRAGMA user_version").fetchone()[0], "| rows:",
            ", ".join(f"#{r[0]} {r[1]}" for r in dst.execute("SELECT id, scope FROM memory_entries ORDER BY id")))
      print("old number shared with D1's TBOT-M-D1-001:", old)
      PY
        cd "$BR" && PATH="$BR/venv/bin:$PATH" <user> project db setup alpaca --apply | head -1
        echo "laptop ready: $L"; git -C "$L/alpaca" log --oneline -1 )
      ```
      Pass: `laptop combined file: schema 6 | rows: #556 global, #9001 alpaca, #9002 alpaca`,
      `old number shared with D1's TBOT-M-D1-001: 556`,
      `<user> project db setup alpaca (.../e/L9/alpaca): done`, `laptop ready: .../e/L9`, and the
      `<sha> alpaca sandbox: track the memory store` line (the laptop pulled D1's store).
      Fail: an `ERROR` line or a Python traceback.

      **Seen:**
      ```
      [agent] PASS: laptop combined file: schema 6 | rows: #556 global, #9001 alpaca, #9002 alpaca; old number shared with D1's TBOT-M-D1-001: 556; setup alpaca (.../e/L9/alpaca): done; laptop ready
      ```

- [x] **E15. Laptop: without `commit_db: true` the conversion refuses; with it, the dry run merges into the pulled store on a copy.**
      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/e/L9/env.sh || exit 1
        H='import hashlib, sys; print(hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest()[:16])'
        H1=$(python -c "$H" "$P/database/memory.db")
        cp projects.yaml "$E/work/L9-projects.yaml" && grep -v "commit_db: true" "$E/work/L9-projects.yaml" > projects.yaml
        <user> memory split || echo "exit=$? (refused, as expected)"
        cp "$E/work/L9-projects.yaml" projects.yaml && echo "commit_db: true put back"
        <user> memory split || echo "FAIL exit=$?"
        echo "alpaca store before: $H1, after: $(python -c "$H" "$P/database/memory.db")"
        git -C "$P" status --short; echo "(end of git status)" )
      ```
      Pass: first `ERROR refused: the store of scope 'alpaca' already exists with memory rows: .../e/L9/alpaca/database/memory.db`
      and `exit=1 (refused, as expected)`, then `commit_db: true put back`; then the dry run: `backup:`,
      `copy:`, `merge: .../e/L9/alpaca/database/memory.db (tracked by git) with this computer's 'alpaca' memories -> .../merged/alpaca.db`,
      a table whose `alpaca` row has active `44`, inactive `4` and result `merged` (D1's 42 active and
      4 inactive plus the laptop's 2) and whose `you` row has active `1`, `tracked by design (commit_db): .../e/L9/alpaca: .../e/L9/alpaca/database/memory.db`,
      `merged: the 48 memories of 'alpaca' in ... are one store; its copy from before is .../tracked/alpaca.db`,
      `OK dry run: every check passed; nothing was written at a live path. ...`, two equal hashes, and
      nothing before `(end of git status)`. <!-- src: memory_split.py refusals, _tracked, merge_targets, merge_tracked, check_merged, report -->
      Fail: the second run refused, a row result other than `ok`/`merged`, different hashes, or a file in git status.
      Expected — do not report: the refusal's text does not mention commit_db; it is the general one
      for a store that already holds memories (a known limit below).

      **Seen:**
      ```
      [agent] PASS: ERROR refused: the store of scope 'alpaca' already exists with memory rows: .../e/L9/alpaca/database/memory.db; exit=1; commit_db: true put back; merge: ... (tracked by git) ...; alpaca row 44 active, 4 inactive, merged; tracked by design (commit_db): ...; merged: the 48 memories of 'alpaca' ...; OK dry run ...; hashes equal; empty git status
      ```

- [x] **E16. Laptop, `--apply`: both computers' alpaca memories in one store, and an old number opens this computer's own memory first.**
      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/e/L9/env.sh || exit 1
        <user> memory split --apply > "$E/work/E16.out" 2>&1 || echo "FAIL exit=$?"
        grep -E "^(merge|merged|archive|tracked by design|OK|ERROR|WARN)" "$E/work/E16.out"
        python - "$P/database/memory.db" <<'PY'
      import sqlite3, sys
      c = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
      ids = [r[0] for r in c.execute("SELECT id FROM memory_entries WHERE scope = 'alpaca'")]
      print("alpaca store: D1's", sum(i.startswith("TBOT-M-D1-") for i in ids), "| the laptop's", sum(i.startswith("TBOT-M-L9-") for i in ids),
            "(" + " ".join(sorted(i for i in ids if i.startswith("TBOT-M-L9-"))) + ")")
      PY
        python src/utils/agent_skills/memory/memory_read.py --id 556 | head -1
        python src/utils/agent_skills/memory/memory_read.py --id TBOT-M-D1-001 | head -1
        git -C "$P" status --short; echo "(end of git status)" )
      ```
      Pass: the `merge:`, `archive:`, `tracked by design (commit_db): ...` and `merged: the 48 memories of 'alpaca' ...` lines, then
      `OK split: 3 store(s) installed, the old file archived at .../archive/<UTC time>-memory.db; after: live layout split, 49 memories in 2 scope(s), counts equal to the archive and the 1 merged store(s)`,
      `alpaca store: D1's 46 | the laptop's 2 (TBOT-M-L9-001 TBOT-M-L9-002)`,
      `USER-M-L9-001 (was #556) [preference, importance 5, scope you, authored <today>, active]` (the
      laptop's own memory, though D1's alpaca memory has the same old number),
      `TBOT-M-D1-001 (was #556) [decision, importance 7, scope alpaca, authored 2026-10-24, active]`, and
      ` M database/memory.db` (the merged store, to commit in E17). <!-- src: memory_split.py run, install, after_check; memory_db.py _open_entry, from_this_computer, _open_old_number -->
      Fail: `the laptop's 0`, `D1's` below 46, or `--id 556` opening `TBOT-M-D1-001`.

      **Seen:**
      ```
      [agent] PASS: OK split: 3 store(s) installed ...; after: live layout split, 49 memories in 2 scope(s), counts equal to the archive and the 1 merged store(s); alpaca store: D1's 46 | the laptop's 2 (TBOT-M-L9-001 TBOT-M-L9-002); --id 556 -> USER-M-L9-001 (was #556) [..., scope you, ...]; TBOT-M-D1-001 (was #556) still D1's; ' M database/memory.db'
      ```

- [x] **E17. The laptop commits and pushes the merged store; D1 pulls it and has the laptop's memories too.**
      ```
      ( source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/e/L9/env.sh || exit 1
        cd "$P" && git add database/memory.db && git commit -q -m "alpaca: the laptop's memories merged in" && git push -q origin main || echo "FAIL exit=$?"
        source /home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/sb/env.sh || exit 1
        <user> project db pull alpaca || echo "FAIL exit=$?"
        python - "$SB/projects/alpaca/database/memory.db" <<'PY'
      import sqlite3, sys
      c = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
      ids = [r[0] for r in c.execute("SELECT id FROM memory_entries WHERE scope = 'alpaca'")]
      print("D1's alpaca store after the pull: D1's", sum(i.startswith("TBOT-M-D1-") for i in ids), "| the laptop's", sum(i.startswith("TBOT-M-L9-") for i in ids))
      PY
        git -C "$SB/projects/alpaca" status --short; echo "(end of git status)" )
      ```
      Pass: git's `Fast-forward` with `database/memory.db`, then
      `D1's alpaca store after the pull: D1's 46 | the laptop's 2`, and nothing before `(end of git status)`. <!-- src: project_db_git.py pull, check -->
      Fail: `the laptop's 0`, `CONFLICT`, or `FAIL exit=`.

      **Seen:**
      ```
      [agent] PASS: Fast-forward database/memory.db; D1's alpaca store after the pull: D1's 46 | the laptop's 2; empty git status
      ```

---

## F. Cleanup

- [x] **F1. Remove the sandbox and the temp repos.**
      ```
      ( R=/home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb; rm -rf "${R:?}"; ls "$R" 2>&1 )
      ```
      Pass: `ls: cannot access '/home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb': No such file or directory`.
      Fail: a file listing.

      **Seen:**
      ```
      [agent] PASS: ls: cannot access '/home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb': No such file or directory
      ```

- [x] **F2. The live files are as they were: the combined file still at schema 6, no live store made.**
      ```
      ( cd /home/<user>/projects/<user>_mind || exit 1
        venv/bin/python -c 'import sqlite3; print("live memory file schema:", sqlite3.connect("file:database/memory/memory.db?mode=ro", uri=True).execute("PRAGMA user_version").fetchone()[0])'
        ls database/memory.db database/memory/you.db /home/<user>/projects/alpaca/database/memory.db 2>&1 )
      ```
      Pass: `live memory file schema: 6` and three lines `ls: cannot access '...': No such file or directory`
      (for `database/memory.db`, `database/memory/you.db` and `/home/<user>/projects/alpaca/database/memory.db`).
      Fail: `live memory file schema: 8`, or any of the three files listed. Valid only before the
      branch is merged and `<user> memory split --apply` is run live.

      **Seen:**
      ```
      [agent] PASS: live memory file schema: 6; ls: cannot access for database/memory.db, database/memory/you.db, /home/<user>/projects/alpaca/database/memory.db
      ```

---

## Known limits

- Accepted limit (SIMP-D1-180 F2): Piece 1a re-review (Minor): memory_db.py:412 _has_v7_backup compares row count, highest id and latest update only; access counts, tree links and access-log rows written by older code after a failed rebuild are not seen, so the existing backup can be older than the live file in those tables (the live file loses nothing; the failed rebuild rolls back). — If the text-id upgrade fails once and older code then writes, the safety backup taken before it may lack those later reads and links; the live file itself loses nothing.
- Accepted limit (SIMP-D1-180 F7): Piece 1b review (Minor): battery problem lines show the text id, not the integer the case file holds. — Recall-battery problem lines name a memory by its new text id, not by the old number in the case file.
- Accepted limit (SIMP-D1-180 F8): Piece 1b re-review (Minor): recall_battery.py:712-716 battery check now rewrites a pre-v7 snapshot; on a machine with no machine id it exits 1 where it used to validate; check help text and module docstring do not say so. — <user> memory battery check upgrades a snapshot from before text ids, and that needs this computer's machine id in projects.yaml.
- Accepted limit (SIMP-D1-180 F15): Piece 2 review (Minor): hybrid_search.py:270-300 BM25 is normalised against the best hit of every scope and min_score reads the unweighted score, so a very strong hit in another project can push a weak current-project hit under --min-score. — With --min-score, a weak search hit in this project can drop out when another project has a much stronger one; without --min-score the order is unaffected.
- Accepted limit (SIMP-D1-180 F18): Piece 2 review (open item): semantic_search --similar-to (find_similar) still reads the session scope plus you, not every scope. — semantic_search --similar-to finds neighbours within the session scope plus you, not every scope (ruling, memory #666).
- Accepted limit (SIMP-D1-180 F27): Piece 3a re-review (Minor): memory_db _combined_seen caches the layout per process and never re-checks; piece 4 must remove the combined file, not empty it in place. — The memory layout is decided once per process; the conversion moves the old file and checks in a fresh process, so this does not bite in normal use.
- Accepted limit (SIMP-D1-180 F28): Piece 3a re-review (Minor): agent_bench main() leak loop has no test. — The benchmark's leak-check loop has no test of its own (coverage gap only).
- Accepted limit (SIMP-D1-180 F32): Piece 3b review (Minor): memory_tree.py:540-547 rebuild_nodes(node_ids, scope=None) in the split layout opens the <user>_mind store and rebuilds nodes by bare integer id; refuse it as rebuild_keywords does. — Rebuilding tree nodes by number without naming their store would read the <user>_mind store; no caller does it today.
- Accepted limit (SIMP-D1-180 F33): Piece 3b review (Minor): the live store list is built three times (doctor._split_stores, backup_db._memory_stores, memory_db._live_store_paths/stores) and will drift. — The list of live memory stores is built in three places that agree today; a future store kind must be added to all three.
- Accepted limit (SIMP-D1-180 F34): Piece 3b review (Minor): memory_tree._linked_entries (2103) does not skip an unreadable store as the report claims; unreachable from the hook today. — One tree helper does not skip an unreadable store; the recall hook never reaches it.
- Accepted limit (SIMP-D1-180 F40): Piece 3b re-review r2 (Minor, pre-existing): if the brain's own database/memory/ folder cannot be entered, layout()'s is_dir() raises before _holds_memories' handling. — If the brain's own database/memory folder cannot be entered, the memory layout check stops with a permission error (as before this change).
- Accepted limit (SIMP-D1-180 F46): Piece 4 re-review (Minor): memory_split.py:210 resolve() ignores letter case on macOS, so two registered projects at Alpha and alpha with different prefixes pass the same-file refusal. — On macOS, two projects whose paths differ only in letter case are not caught by the conversion's same-file refusal.
- Accepted limit (SIMP-D1-180 F48): Piece 4 re-review (out of scope): memory_prefix does not stop a scope created after the split from reusing another store's prefix. — A scope created after the conversion that mints the same id prefix as another store can give two memories one id; <user> doctor names any id active in two stores.
- Accepted limit (SIMP-D1-180 F54): Piece 5a review (Minor): a merge can leave a done ticket with an open finding, a state the ticket tool refuses to write. — When both computers change one ticket, a merge can leave a done ticket with an open finding, a state the ticket tool itself refuses; the user reopens or resolves the finding afterwards.
- Accepted limit (SIMP-D1-180 F61): Piece 5b re-review r1 (Minor, out of scope): local_state accepts a project path that is a subfolder of a git repo; doctor then names setup as the fix and setup refuses that case. — A project registered at a subfolder of its git repo gets setup advice from doctor that setup then refuses.
- Accepted limit (SIMP-D1-180 F64): Piece 5b re-review r3 (Minor, the ruled trade-off): a database staged by hand and then git commit --no-verify -- other.py gets unstaged by the post-commit hook, and a staged git rm --cached of a database is undone the same way; the file is untouched and the hook prints a line. — After a --no-verify commit of other files, the after-commit step unstages a database you staged by hand (the file is untouched and a line is printed).
- Accepted limit (SIMP-D1-180 F65): Piece 5b re-review r3 (Minor, out of scope): doctor.py:1046 iterdir() raises PermissionError on an existing unreadable project folder; doctor reports a crash and that run loses the rows for the other commit_db projects. — An unreadable project folder makes doctor's project-databases check fail for that run.
- Accepted limit (SIMP-D1-180 F75): Final re-review (Minor): checklist sandbox project folders hold only memory.db, tickets.db and the ref file (no <user>.yaml, <user>-systems.md, testing/), so <user> project use inside a sandbox finds no manifest; a step needing more copies it in (now in SKILL.md and verifier-brief.md). — The checklist sandbox copies each project's memory store, tickets.db and ref file only; a step that needs more of a project copies it in first.
- Accepted limit (SIMP-D1-180 F76): Final re-review (Minor): after a failed install, a rolled-back tracked store has the same rows but different bytes, so git in that project shows database/memory.db modified. — If the conversion has to undo a merge into a project's shared memory file, the rows come back the same but git may show the file as changed.
- Accepted limit (SIMP-D1-183 F2): Review 2b (Minor): tests/test_search_include_retired.py:111 scope filtering with --all-projects is tested through the library (project_scope='*'), not through the CLI flags together. — Scope filtering together with --all-projects and --include-retired is tested through the library, not the command line (coverage gap only).
- An old `#N` reference (`--id 82`, `#82` in a note) is reliable only on the computer that wrote it,
  before its first sync: another computer's memories carry their own old numbers.
- The same memory text in two projects is refused (exact duplicate) only within one store; two
  stores can each hold it.
- When both computers merge before either pushes, the same finding can be listed twice (never lost).
- A database that already fails `foreign_key_check` blocks merging until it is repaired.
- A commit of only the databases needs `git add database/tickets.db database/memory.db` first (E7
  does it); the pre-commit hook's staging alone does not make git see a commit.
- After a second computer's conversion merges into a pulled store (E16), an old number that both
  computers had stays with the memory sorting first in that one store; the split says so
  (`N old number(s) stay with the other computer's memory`). Across stores, this computer's row wins (E16).
- The weekly tree upkeep (`<user> memory tree maintain`) filing another commit_db project's memory
  still writes that project's tracked store; only reads leave it untouched (E13).
- The conversion's refusal for a store that already holds memories does not say that setting
  `commit_db: true` lets it merge (E15).
- Recall across stores is about 1.4 times slower than on one file (15 stores: 104 ms against 73 ms).
- Not run on Windows or on a real second computer: E's computers (A, B, D1's sandbox, the laptop L9)
  are folders on this one, with temp remotes beside them.
- Not covered here: the live hooks in a real session (`memory_recall.py` on a prompt, the
  SessionStart digest), `<user> memory miss` with text ids, the weekly sweep and tree upkeep on
  the stores, the dashboard's pages (their own checklist), and the live `<user> memory split --apply`
  itself, which runs once per computer after the merge.

## Dev command appendix

| Command | What it does |
|---|---|
| `source .../checklist-sb/sb/env.sh` | Enters the sandbox brain: its `venv/bin` first on PATH, git kept inside the sandbox, `cd` into the copy (each step does it inside `( ... )`) |
| `python src/utils/agent_skills/memory/memory_read.py --id <id>` | One memory with its replace chain; takes a text id or an old number (`82`, `#82`) |
| `python src/utils/agent_skills/memory/memory_write.py --content ... [--scope you\|<project>] [--supersedes <id>]` | Writes a memory (sandbox only here) |
| `<user> memory retire <id> --reason ...` | Closes a memory without a successor (sandbox only here) |
| `<user> memory explain "<prompt>"` | Replays the recall decision for a prompt, read-only |
| `<user> memory search --query ... [--include-retired] [--all-projects]` | Search over every scope, the session's project first; `--include-retired` adds replaced, retired and expired memories with their state |
| `SIMPLEX_PROJECT=<name> <user> ...` | Runs one command as if that project were active |
| `<user> memory split [--apply]` | The conversion: dry run by default (backup, copy, split, checks); `--apply` installs the stores and archives the old file |
| `<user> digest` | The session-start digest |
| `<user> doctor` | Health checks; one `memory store` line per store after the split |
| `python src/utils/agent_skills/tickets/ticket_create.py --type task --target demo --title ...` | Makes a ticket in the demo project (sandbox only) |
| `<user> project db setup <name> [--apply]` | Shows, then makes, a commit_db project's git wiring on this computer |
| `<user> project db pull <name> [--commit]` | The safe pull: refuses on unset wiring or uncommitted databases; `--commit` commits the two databases first (never pushes) |
| `<user> project db status [<name>]` | Each commit_db project's wiring on this computer |
| `git push -q origin main` (E5, E7, E9, E12, E17) | A push, but only to a temp remote (`checklist-sb/e/remote.git`, `checklist-sb/sb/alpaca-remote.git`); nothing leaves the computer |

Nothing here makes a model call. Every write goes into the sandbox under
`/home/<user>/projects/<user>_mind/.work/SIMP-D1-180/checklist-sb/`, which F1 removes.
