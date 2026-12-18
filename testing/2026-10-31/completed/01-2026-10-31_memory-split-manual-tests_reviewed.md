# Dashboard on the split memory: text ids, you and <user>_mind scopes, every project's store

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-10-31_memory-split-manual-tests_reviewed.md`. Ticket DASH-D1-075 closes only on your marks.

**Verified against:** dashboard e3e59ce82935e7fcd7ed4b8c035b22e40e97713c, brain 62d38044a7865aea77a4016d2528b6d1a097cf49
**Covers:** server/routes/memory.py, server/routes/memory_review.py, server/memory_reviewed.py, server/routes/common.py, server/routes/notes.py, server/routes/sessions.py, server/sessions.py, server/brain_check.py, web/src/screens/MemoryScreen.tsx, web/src/screens/memoryReview.tsx, web/src/screens/memoryModel.ts, web/src/notes/NotesScreen.tsx, web/src/notes/model.ts, web/src/sessions/SessionsScreen.tsx, web/src/sessions/model.ts, web/dist
**Branch under test:** two worktrees together, and only them: the dashboard's
`feature/DASH-D1-075-memory-split` in `/home/<user>/projects/<user>_dashboard-180` and the brain's
`feature/SIMP-D1-180-memory-split` in `/home/<user>/projects/<user>_mind-180`. This check is only
valid with both: the dashboard code refuses to start on a brain without the split (it names
`memory.memory_db.store_files` and `memory.memory_db.visible_scopes`), and a different branch runs
different code. Your main checkouts (`<user>_dashboard` and `<user>_mind`, both on develop) are not
what is tested, and their branches do not matter here.

**Nothing here touches your live data or your live dashboard.** A1 copies the two worktrees' code
(without `.git`) and your live memory, hooks and conversation databases (SQLite's backup API,
read-only on the originals) into `/tmp/dash-d1-075-sandbox`, with every project's `path:` in the
copy's `projects.yaml` moved to an empty folder inside it. The sandbox dashboard runs on port 4475,
not 4317, with its own token; your own dashboard keeps running as it is. Section C splits the copy,
never your memory.db. D1 removes it all.

Run the sections in order: A makes the sandbox and starts its server, B checks every changed page on
the combined memory file (your live file as it is today, migrated to text ids when the copy is first
opened), C splits the copy into one store per scope and checks again, D cleans up. Run this checklist
**before** you split your live memory: A1 copies your live combined file. Each step runs on its own
in a fresh terminal: its block starts with `(` and sets everything it uses, so your terminal is left
as it was. Copy each block with the runner's **Copy command** button: it takes off the 6-space indent
the file gives every block, which the Python inside the blocks must not have (a block copied from the raw
`.md` keeps it and fails with `IndentationError`). Inside a Claude session put `!` before it. To start
over, run D1, then A1.

## Prerequisites

- [x] **P1. Both worktrees are on the branches under test.**
      ```
      ( for wt in /home/<user>/projects/<user>_dashboard-180 /home/<user>/projects/<user>_mind-180; do git -C "$wt" log -1 --format='%h %D' || echo "FAIL $wt"; done )
      ```
      Pass: two lines, `e3e59ce HEAD -> feature/DASH-D1-075-memory-split` and
      `62d3804 HEAD -> feature/SIMP-D1-180-memory-split` (or a later commit of those branches: then
      the header's Verified against no longer matches, say so under the box).
      Fail: another branch name, or `FAIL` with `cannot change to` (a worktree is missing).
      There is no venv to activate: every block names <user>_mind's venv Python in full
      (`$HOME/projects/<user>_mind/venv/bin/python`, macOS/Linux layout) and runs it on the copied code.
      Do not `git pull` in the worktrees: their branches are local.

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected: the commits re-stamped to e3e59ce and 62d3804): e3e59ce HEAD -> feature/DASH-D1-075-memory-split; 62d3804 HEAD -> feature/SIMP-D1-180-memory-split
      ```

---

## A. The sandbox, on the combined memory file

- [x] **A1. Make the sandbox.** It copies the dashboard worktree's code (without `.git`, `data/` and
      `database/`), the brain worktree's code (without `.git`), your live `memory.db`, `hooks.db` and
      `conversation_history.db` (SQLite's backup API), your `projects.yaml` with every `path:` moved into
      the sandbox (<user>_dashboard to the dashboard copy, every other project to an empty folder
      `/tmp/dash-d1-075-sandbox/projects/<name>`), and your dashboard's `data/memory-reviewed.json` (the
      memories you marked correct before the change, as whole numbers). It refuses when port 4475 is
      taken or your live memory is already split.
      ```
      ( SB=/tmp/dash-d1-075-sandbox; BR="$SB/brain"; DS="$SB/dash"; PY="$HOME/projects/<user>_mind/venv/bin/python"; PORT=4475
        if (exec 3<>/dev/tcp/127.0.0.1/$PORT) 2>/dev/null; then echo "FAIL port $PORT is in use: run D1 first"; exit 1; fi
        [ -f "$HOME/projects/<user>_mind/database/memory/memory.db" ] || { echo "FAIL no live combined file: this checklist runs before the live split"; exit 1; }
        rm -rf "${SB:?}" && mkdir -p "$SB/projects" "$SB/shots" "$SB/ids" "$DS/data" || exit 1
        rsync -a --exclude .git --exclude venv --exclude node_modules --exclude .work --exclude .pytest_cache --exclude '*.db' --exclude '*.db-wal' --exclude '*.db-shm' "$HOME/projects/<user>_mind-180/" "$BR/" || exit 1
        rsync -a --exclude .git --exclude node_modules --exclude .work --exclude data --exclude database "$HOME/projects/<user>_dashboard-180/" "$DS/" || exit 1
        "$PY" - "$SB" <<'EOF'
      import json, re, shutil, sqlite3, sys
      from pathlib import Path
      sb = Path(sys.argv[1]); br, ds = sb / "brain", sb / "dash"
      live = Path.home() / "projects/<user>_mind"
      lines, name = [], None
      for line in (live / "projects.yaml").read_text(encoding="utf-8").splitlines():
          m = re.match(r"^  (\S+):\s*$", line)
          if m:
              name = m.group(1)
          p = re.match(r"^(    path:\s*)\S.*$", line)
          if p and name:
              target = ds if name == "<user>_dashboard" else sb / "projects" / name
              target.mkdir(parents=True, exist_ok=True)
              line = p.group(1) + str(target)
          lines.append(line)
      (br / "projects.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")
      for rel in ("database/memory/memory.db", "database/hooks.db", "database/conversation_history.db"):
          s = sqlite3.connect(f"file:{live / rel}?mode=ro", uri=True); d = sqlite3.connect(br / rel)
          s.backup(d); d.close(); s.close()
      shutil.copy(Path.home() / "projects/<user>_dashboard/data/memory-reviewed.json", ds / "data/memory-reviewed.json")
      (ds / "data/settings.json").write_text(json.dumps({"watch_folder": str(sb / "shots")}) + "\n", encoding="utf-8")
      paths = [l for l in lines if l.lstrip().startswith("path:")]
      outside = [l for l in paths if str(sb) not in l]
      print(f"FAIL projects.yaml still points outside the sandbox: {outside}" if outside else f"OK sandbox at {sb} - {len(paths)} project paths inside it")
      EOF
      )
      ```
      Pass: `OK sandbox at /tmp/dash-d1-075-sandbox - 22 project paths inside it` (22 on D1: the number of
      projects in your `projects.yaml`).
      Fail: a `FAIL` line, an rsync error, or a Python traceback. Paste it under the box.

      **Seen:**
      ```
      [agent] PASS: OK sandbox at /tmp/dash-d1-075-sandbox - 22 project paths inside it
      ```

- [x] **A2. The brain branch opens the copy: migrated to text ids, still one combined file.** It also
      saves the text ids of three old numbers to `/tmp/dash-d1-075-sandbox/ids/` for the later steps.
      ```
      ( SB=/tmp/dash-d1-075-sandbox; BR="$SB/brain"; PY="$HOME/projects/<user>_mind/venv/bin/python"
        cd "$BR" || exit 1; env -u OPENAI_API_KEY -u ANTHROPIC_API_KEY -u SIMPLEX_PROJECT SIMPLEX_MIND_ROOT="$BR" PYTHONPATH="$BR/src" "$PY" - "$SB" <<'EOF'
      import sys; sys.path.insert(0, "src/utils/agent_skills")
      from memory import memory_db as m
      SB = sys.argv[1]
      assert str(m.DB_PATH).startswith(SB), f"FAIL the code reads {m.DB_PATH}, not the sandbox"
      c = m.get_connection(); v = c.execute("PRAGMA user_version").fetchone()[0]
      n = dict(c.execute("SELECT scope, COUNT(*) FROM memory_entries WHERE is_active = 1 GROUP BY scope").fetchall()); c.close()
      print("layout", m.layout(), "| schema", v, "| store files", len(m.store_files()), "| active", m.list_entries(project_scope="*", limit=1)["total"])
      print("active rows: global", n.get("global", 0), "| you", n.get("you", 0), "| <user>_mind", n.get("<user>_mind", 0))
      for old in ("471", "501", "64"):
          open(f"{SB}/ids/{old}", "w").write(m.resolve_id(old) + "\n")
          print("old", old, "is", m.resolve_id(old))
      EOF
      )
      ```
      Pass: in this order (the numbers come from your live file of today; these are D1's on 2026-11-01):
      `NOTE memory.db backed up to /tmp/dash-d1-075-sandbox/brain/database/backups/<time>-pre-memory-v7/memory.db before migration 7 (text memory ids)`,
      then `layout combined | schema 8 | store files 1 | active 622`,
      then `active rows: global 0 | you 37 | <user>_mind 163`,
      then `old 471 is USER-M-D1-022`, `old 501 is SIMP-M-D1-126`, `old 64 is DATA-M-D1-059`.
      <!-- src: memory_db.py _backup_before_v7 NOTE, layout, _migration_7_text_ids, _migration_8_split_global, resolve_id -->
      **Expected, do not report:** the NOTE line comes only on the first open of the copy (A2 run twice
      prints no NOTE the second time). `global 0`: migration 8 has moved every global memory to `you`
      (tag `kind:you`) or `<user>_mind`.
      Fail: `AssertionError: FAIL the code reads …` (stop: the code is not the sandbox's), `schema` below 8,
      `global` above 0, or `layout split`.
      Write the three ids here: 471 ____  501 ____  64 ____

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected: its example values now match this run, your live memory grew by 2): NOTE memory.db backed up to the sandbox's backups/…-pre-memory-v7 before migration 7; layout combined | schema 8 | store files 1 | active 622; global 0 | you 37 | <user>_mind 163; old 471 USER-M-D1-022, 501 SIMP-M-D1-126, 64 DATA-M-D1-059
      ```

- [x] **A3. Start the sandbox dashboard.** It runs in the background on port 4475, on the copied
      dashboard code with `SIMPLEX_MIND_ROOT` at the copied brain; its log is `/tmp/dash-d1-075-sandbox/server.log`.
      ```
      ( SB=/tmp/dash-d1-075-sandbox; BR="$SB/brain"; DS="$SB/dash"; PY="$HOME/projects/<user>_mind/venv/bin/python"; PORT=4475
        cd "$DS" || exit 1; (env -u OPENAI_API_KEY -u ANTHROPIC_API_KEY -u SIMPLEX_PROJECT SIMPLEX_MIND_ROOT="$BR" PYTHONPATH="$BR/src" XDG_DATA_HOME="$SB/xdg" nohup "$PY" -m server --port "$PORT" > "$SB/server.log" 2>&1 & echo $! > "$SB/server.pid")
        for i in 1 2 3 4 5 6 7 8 9 10; do grep -q '#token=' "$SB/server.log" && break; sleep 1; done; head -3 "$SB/server.log" )
      ```
      Pass: one line `<user>_dashboard: http://127.0.0.1:4475/#token=<a long token>`.
      <!-- src: server/__main__.py start_line -->
      Then open that whole address (with its `#token=…`) in your browser: the sandbox dashboard opens, and
      the sidebar's Memory count reads the `active` number of A2. Every later page step opens a
      `http://127.0.0.1:4475/…` address in that same browser, which keeps this token.
      Fail: a line naming `memory.memory_db.store_files` (the copy is not the brain branch), or
      `Address already in use`. Paste the log lines.

      **Seen:**
      ```
      [agent] PASS: <user>_dashboard: http://127.0.0.1:4475/#token=…; the page opened (headless Chromium)
      ```

---

## B. Combined memory file: every page that changed

- [x] **B1. The Memory list sends text ids only.**
      ```
      ( "$HOME/projects/<user>_mind/venv/bin/python" - <<'EOF'
      import json, re, urllib.parse, urllib.request, urllib.error
      SB = "/tmp/dash-d1-075-sandbox"; TOK = open(SB + "/dash/data/token").read().strip()
      def api(path, method="GET", body=None):
          req = urllib.request.Request("http://127.0.0.1:4475" + path, method=method, headers={"X-SM-Token": TOK, "Content-Type": "application/json"}, data=None if body is None else json.dumps(body).encode())
          try:
              with urllib.request.urlopen(req) as r: return r.status, json.loads(r.read())
          except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}")
      ID = re.compile(r"[A-Z0-9]+-M-[A-Z0-9]+-[0-9]{3,}")
      code, d = api("/api/memory?limit=0")
      ids = [e["id"] for e in d["entries"]]
      bad = [i for i in ids if not ID.fullmatch(str(i))]
      print(("OK" if code == 200 and ids and not bad and len(ids) == d["total"] else "FAIL"), d["total"], "entries; ids that are not text ids:", len(bad), "; first ids:", ", ".join(ids[:3]))
      EOF
      )
      ```
      Pass: `OK 622 entries; ids that are not text ids: 0 ; first ids: DEMO-M-D1-209, …` (the count is
      A2's `active`; the first ids are your newest memories). <!-- src: server/routes/memory.py list_memory -->
      Fail: `FAIL`, or a `ConnectionRefusedError` traceback (the server is not running: redo A3).

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected: its example values now match this run, your live memory grew by 2): OK 622 entries; ids that are not text ids: 0 ; first ids: DEMO-M-D1-209, SIMP-M-D1-205, SIMP-M-D1-204
      ```

- [x] **B2. The All entries page shows the ids with no `#`.** Open
      `http://127.0.0.1:4475/memory`, then click the first row.
      Pass: the list's head reads `622 ENTRIES` (B1's count); each row starts with a text id such as
      `DEMO-M-D1-209`, with no `#` before it; after the click the top line reads
      `READY. LOAD "MEMORY/DEMO-M-D1-209",8,1` and the detail card's label reads `DEMO-M-D1-209 · DECISION`
      (the page draws labels in capitals). <!-- src: web/src/screens/MemoryScreen.tsx MemoryRow, TopBar crumbs, MemoryDetailCard label -->
      Fail: a `#` before an id, or a row with a plain number.

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected: its example values now match this run, your live memory grew by 2): 622 ENTRIES; 50 rows, 0 ids with #; after the click the top line MEMORY/DEMO-M-D1-209, card DEMO-M-D1-209 · DECISION (headless)
      ```

- [x] **B3. An old number opens the same memory in every form.**
      ```
      ( "$HOME/projects/<user>_mind/venv/bin/python" - <<'EOF'
      import json, re, urllib.parse, urllib.request, urllib.error
      SB = "/tmp/dash-d1-075-sandbox"; TOK = open(SB + "/dash/data/token").read().strip()
      def api(path, method="GET", body=None):
          req = urllib.request.Request("http://127.0.0.1:4475" + path, method=method, headers={"X-SM-Token": TOK, "Content-Type": "application/json"}, data=None if body is None else json.dumps(body).encode())
          try:
              with urllib.request.urlopen(req) as r: return r.status, json.loads(r.read())
          except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}")
      want = open(SB + "/ids/471").read().strip()
      got = {form: api("/api/memory/" + form)[1].get("entry", {}).get("id") for form in ("%23471", "471", want.lower())}
      print(("OK" if set(got.values()) == {want} else "FAIL"), "old 471 is", want, "|", "  ".join(f"{k} -> {v}" for k, v in got.items()))
      EOF
      )
      ```
      Pass: `OK old 471 is USER-M-D1-022 | %23471 -> USER-M-D1-022  471 -> USER-M-D1-022  user-m-d1-022 -> USER-M-D1-022`
      (the id A2 saved for 471). <!-- src: server/routes/memory.py entry_id_param, get_memory; memory_db.py resolve_id -->
      Fail: `FAIL`, or `None` after a form.

      **Seen:**
      ```
      [agent] PASS: OK old 471 is USER-M-D1-022 | %23471, 471 and user-m-d1-022 all -> USER-M-D1-022
      ```

- [x] **B4. An old `#471` link opens the memory in the page, under its stored id.** Open
      `http://127.0.0.1:4475/memory?id=%23471` (the address an old link with `#471` makes).
      Pass: all four of these.
      - The detail card opens, labelled `USER-M-D1-022 · PREFERENCE` (A2's id for 471), with no `#`.
      - The address bar changes to `http://127.0.0.1:4475/memory?id=USER-M-D1-022`.
      - The top line reads `READY. LOAD "MEMORY/USER-M-D1-022",8,1`.
      - The `USER-M-D1-022` row in the list has the highlight bar on its left. The list is newest first,
        so press Load more until the row shows if it is not on the first page.
      <!-- src: web/src/screens/MemoryScreen.tsx MemoryDetailCard onResolved, MemoryScreen resolved, MemoryRow chosen; web/src/shell/TopBar.tsx -->
      **Expected, do not report:** the address changes in the same history entry. Back leaves Memory as
      it would from a link with the text id, without returning to `#471`.
      Fail: `Memory entry not found`, a card label with `#`, a top line still showing `#471`, or the row
      without the highlight bar.

      **Seen:**
      ```
      [agent] PASS: card USER-M-D1-022 · PREFERENCE; address became http://127.0.0.1:4475/memory?id=USER-M-D1-022; top line MEMORY/USER-M-D1-022; the USER-M-D1-022 row (after 4 Load more) has the green left bar, other rows none; Back left Memory, not to #471 (headless)
      ```

- [x] **B5. The Scope filter offers you and <user>_mind, and no global.** Open
      `http://127.0.0.1:4475/memory` and open the Scope select above the list; then choose `you`.
      Pass: the options read `All scopes`, `you`, `<user>_mind`, then every project of your
      `projects.yaml` by name (`demo_project`, `demo_app`, …); there is no `global`. After choosing `you`
      the address ends `/memory?scope=you` and the head reads `37 ENTRIES` (A2's `you`).
      <!-- src: web/src/screens/MemoryScreen.tsx scopes -->
      Fail: a `global` option, or no `you`.

      **Seen:**
      ```
      [agent] PASS: options All scopes, you, <user>_mind, demo_project … <user>_dashboard, no global; choosing you gives /memory?scope=you and 37 ENTRIES (headless)
      ```

- [x] **B6. The server's scope filter: you, <user>_mind with you, a project with you, and the old global read as <user>_mind.**
      ```
      ( "$HOME/projects/<user>_mind/venv/bin/python" - <<'EOF'
      import json, re, urllib.parse, urllib.request, urllib.error
      SB = "/tmp/dash-d1-075-sandbox"; TOK = open(SB + "/dash/data/token").read().strip()
      def api(path, method="GET", body=None):
          req = urllib.request.Request("http://127.0.0.1:4475" + path, method=method, headers={"X-SM-Token": TOK, "Content-Type": "application/json"}, data=None if body is None else json.dumps(body).encode())
          try:
              with urllib.request.urlopen(req) as r: return r.status, json.loads(r.read())
          except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}")
      def rows(scope):
          code, d = api("/api/memory?limit=0&scope=" + scope)
          return sorted(e["id"] for e in d.get("entries", [])), sorted({e["scope"] for e in d.get("entries", [])})
      you, you_scopes = rows("you"); brain, brain_scopes = rows("<user>_mind"); old, _ = rows("global"); app, app_scopes = rows("demo_app")
      ok = you_scopes == ["you"] and brain_scopes == ["<user>_mind", "you"] and old == brain and app_scopes == ["demo_app", "you"]
      print("OK" if ok else "FAIL", f"you: {len(you)} rows {you_scopes} | <user>_mind: {len(brain)} rows {brain_scopes} | global: {len(old)} rows, {'the same list as <user>_mind' if old == brain else 'NOT the <user>_mind list'} | demo_app: {len(app)} rows {app_scopes}")
      EOF
      )
      ```
      Pass: `OK you: 37 rows ['you'] | <user>_mind: 200 rows ['<user>_mind', 'you'] | global: 200 rows, the same list as <user>_mind | demo_app: 222 rows ['demo_app', 'you']`
      (the counts are D1's; the scopes in brackets and `the same list` are what matter).
      <!-- src: server/routes/memory.py list_memory OLD_GLOBAL; memory_db.py visible_scopes -->
      Fail: `FAIL`, another scope inside a bracket, or `NOT the <user>_mind list`.

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected: its example values now match this run, your live memory grew by 2): OK you: 37 rows ['you'] | <user>_mind: 200 rows ['<user>_mind', 'you'] | global: 200 rows, the same list as <user>_mind | demo_app: 222 rows ['demo_app', 'you']
      ```

- [x] **B7. An old `?scope=global` link lists <user>_mind's memories.** Open
      `http://127.0.0.1:4475/memory?scope=global`.
      Pass: the head reads `200 ENTRIES` (B6's <user>_mind count), and every row's scope, at the right
      end of its first line, is `<user>_mind` or `you`. <!-- src: server/routes/memory.py list_memory OLD_GLOBAL -->
      **Expected, do not report:** the Scope select shows `global`, and `global` is added as the last
      option: the select shows any value the address holds that it does not offer (B5 shows it is not
      offered). It goes away when you choose another scope.
      Fail: an error instead of the list, or rows of another project.

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected: its example values now match this run, your live memory grew by 2): 200 ENTRIES; the select shows global, also its last option; row scopes <user>_mind and you (headless)
      ```

- [x] **B8. A memory you marked correct before the change is still marked.** It reads the copy of your
      `data/memory-reviewed.json`, which holds old whole numbers.
      ```
      ( "$HOME/projects/<user>_mind/venv/bin/python" - <<'EOF'
      import json, re, urllib.parse, urllib.request, urllib.error
      SB = "/tmp/dash-d1-075-sandbox"; TOK = open(SB + "/dash/data/token").read().strip()
      def api(path, method="GET", body=None):
          req = urllib.request.Request("http://127.0.0.1:4475" + path, method=method, headers={"X-SM-Token": TOK, "Content-Type": "application/json"}, data=None if body is None else json.dumps(body).encode())
          try:
              with urllib.request.urlopen(req) as r: return r.status, json.loads(r.read())
          except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}")
      marks = json.load(open(SB + "/dash/data/memory-reviewed.json"))
      print("data/memory-reviewed.json (copied from your live dashboard):", marks)
      code, review = api("/api/memory/review")
      listed = {i["id"] for i in review["items"]}
      for old in [m for m in marks if isinstance(m, int)]:
          code, d = api(f"/api/memory/{old}")
          e = d.get("entry", {})
          print("OK" if code == 200 and e.get("needs_review") is False and e["id"] not in listed else "FAIL",
                f"old {old} is {e.get('id')}: needs_review {e.get('needs_review')}, in Needs review: {e.get('id') in listed}")
      code, d = api("/api/memory?limit=0")
      print(f"Needs review lists {review['memories']} memories; the list has {sum(1 for x in d['entries'] if x['needs_review'])} rows flagged Review of {d['total']}")
      EOF
      )
      ```
      Pass: `data/memory-reviewed.json (copied from your live dashboard): [501]`, then
      `OK old 501 is SIMP-M-D1-126: needs_review False, in Needs review: False` (one OK line per whole
      number in your file), then `Needs review lists 621 memories; the list has 621 rows flagged Review of 622`.
      <!-- src: server/memory_reviewed.py marked, needs_review; server/routes/memory.py marked_ids -->
      Fail: a `FAIL` line, or `needs_review True` (the old mark no longer reaches its memory).
      Write the Needs review count here: ____

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected: its example values now match this run, your live memory grew by 2): [501]; OK old 501 is SIMP-M-D1-126: needs_review False, in Needs review: False; Needs review lists 621 memories; 621 rows flagged Review of 622
      ```

- [x] **B9. Needs review: the YOU scope chip, no GLOBAL, ids with no `#`.** Open
      `http://127.0.0.1:4475/memory?view=review`, then open `http://127.0.0.1:4475/memory?id=SIMP-M-D1-126`
      (A2's id for 501).
      Pass: the list's head reads `621 TO REVIEW` (B8's count); the Scope chips read `YOU · 37`, then the
      projects and `<user>_mind · 162` with their counts, and there is no `GLOBAL` chip; the rows' ids have
      no `#`; SIMP-M-D1-126 is not in the list, and its detail opens with no dashed review box.
      <!-- src: web/src/screens/memoryReview.tsx reviewFilters, ReviewRow; MemoryScreen.tsx review list head -->
      Fail: a `GLOBAL` chip, a `#` before an id, or SIMP-M-D1-126 with the dashed box.

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected: its example values now match this run, your live memory grew by 2): 621 TO REVIEW; chips YOU · 37 … <user>_mind · 162, no GLOBAL; 0 ids with #; SIMP-M-D1-126 not listed, its detail has no review box (headless)
      ```

- [x] **B10. The recall sentence for a `you` memory and for a project memory.** The command picks one of
      each from Needs review and prints their addresses.
      ```
      ( "$HOME/projects/<user>_mind/venv/bin/python" - <<'EOF'
      import json, re, urllib.parse, urllib.request, urllib.error
      SB = "/tmp/dash-d1-075-sandbox"; TOK = open(SB + "/dash/data/token").read().strip()
      def api(path, method="GET", body=None):
          req = urllib.request.Request("http://127.0.0.1:4475" + path, method=method, headers={"X-SM-Token": TOK, "Content-Type": "application/json"}, data=None if body is None else json.dumps(body).encode())
          try:
              with urllib.request.urlopen(req) as r: return r.status, json.loads(r.read())
          except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}")
      code, review = api("/api/memory/review")
      mems = [i for i in review["items"] if i["kind"] == "memory" and i["recall"] == "eligible"]
      you = next(i for i in mems if i["scope"] == "you")
      proj = next(i for i in mems if i["scope"] not in ("you", "<user>_mind"))
      for name, item in (("you", you), ("project", proj)):
          print(f"{name} memory {item['id']} (scope {item['scope']}, importance {item['importance']}, recall {item['recall']}): open http://127.0.0.1:4475/memory?id={item['id']}")
      EOF
      )
      ```
      Pass: two lines, such as `you memory USER-M-D1-037 (scope you, importance 8, recall eligible): open http://127.0.0.1:4475/memory?id=USER-M-D1-037`
      and `project memory DEMO-M-D1-209 (scope demo_app, importance 6, recall eligible): open …`. Open each address:
      the dashed box of the `you` memory reads `Claude saved this in a session. Recall may bring it into any session when a prompt matches it, after the session's project's own memories. Is it right?`;
      the project memory's reads `Claude saved this in a session. Recall may bring it into demo_app sessions when a prompt matches it; elsewhere only if a prompt names demo_app or matches very strongly. Is it right?`
      (with that memory's project in place of `demo_app`). <!-- src: web/src/screens/memoryModel.ts reachOf, recallLine; memoryReview.tsx ReviewBox -->
      Fail: a `StopIteration` traceback (no such memory in Needs review), or a sentence naming `global`
      or "new sessions".

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected: its example values now match this run, your live memory grew by 2): USER-M-D1-037: 'Claude saved this in a session. Recall may bring it into any session when a prompt matches it, after the session's project's own memories. Is it right?'; DEMO-M-D1-209: '… into demo_app sessions when a prompt matches it; elsewhere only if a prompt names demo_app or matches very strongly. Is it right?' (headless)
      ```

- [x] **B11. Two distiller candidates queued as `global` show where their approval writes.** The command
      writes the sandbox's distiller queue with two candidates of scope `global`, as the distiller queued
      them before the change: `dash075a` tagged `kind:you`, `dash075b` tagged `kind:brain`.
      ```
      ( "$HOME/projects/<user>_mind/venv/bin/python" - <<'EOF'
      import json, re, urllib.parse, urllib.request, urllib.error
      SB = "/tmp/dash-d1-075-sandbox"; TOK = open(SB + "/dash/data/token").read().strip()
      def api(path, method="GET", body=None):
          req = urllib.request.Request("http://127.0.0.1:4475" + path, method=method, headers={"X-SM-Token": TOK, "Content-Type": "application/json"}, data=None if body is None else json.dumps(body).encode())
          try:
              with urllib.request.urlopen(req) as r: return r.status, json.loads(r.read())
          except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}")
      from datetime import datetime, timezone
      now = datetime.now(timezone.utc).isoformat()
      def cand(cid, kind, text, ctype):
          return {"id": cid, "session_id": "d1075c00-0000-4000-8000-000000000075", "branch": "develop", "scope": "global", "content": text, "type": ctype,
                  "importance": 7, "tags": [kind, "DASH-D1-075"], "dup_hint": None, "queued_at": now}
      state = {"pending": [cand("dash075a", "kind:you", "Sandbox candidate 2026-10-31: queued as global with the tag kind:you, about how the user works.", "preference"),
                           cand("dash075b", "kind:brain", "Sandbox candidate 2026-10-31: queued as global with the tag kind:brain, about the brain itself.", "decision")],
               "applied": [], "rejected": []}
      open(SB + "/brain/database/memory/distiller_state.json", "w").write(json.dumps(state, indent=2) + "\n")
      code, review = api("/api/memory/review")
      got = {i["id"]: i["scope"] for i in review["items"] if i["kind"] == "candidate"}
      print("OK" if got == {"dash075a": "you", "dash075b": "<user>_mind"} else "FAIL", "candidates queued as global show:", ", ".join(f"{k} -> {v}" for k, v in sorted(got.items())))
      EOF
      )
      ```
      Pass: `OK candidates queued as global show: dash075a -> you, dash075b -> <user>_mind`.
      <!-- src: server/routes/memory_review.py candidate_scope; memory_db.py _split_global -->
      Fail: `FAIL`, or `-> global`.

      **Seen:**
      ```
      [agent] PASS: OK candidates queued as global show: dash075a -> you, dash075b -> <user>_mind
      ```

- [x] **B12. The candidates in Needs review, and Approve.** Open
      `http://127.0.0.1:4475/memory?view=review&r.source=candidate`, then
      `http://127.0.0.1:4475/memory?view=review&id=c-dash075b`, then
      `http://127.0.0.1:4475/memory?view=review&id=c-dash075a` and click **Approve**.
      Pass: the list's head reads `2 TO REVIEW`; the rows read `candidate dash075a` with scope `you` and
      `candidate dash075b` with scope `<user>_mind`. dash075b's box reads
      `Claude proposed this in d1075c00. Approved, recall may bring it into <user>_mind sessions when a prompt matches it; elsewhere only if a prompt names <user>_mind or matches very strongly. Is it right?`
      and its Scope row reads `<user>_mind`. dash075a's box reads
      `Claude proposed this in d1075c00. Approved, recall may bring it into any session when a prompt matches it, after the session's project's own memories. Is it right?`
      and its Scope row reads `you`. After Approve the toast reads `Candidate dash075a approved as USER-M-D1-038`
      and that memory's detail opens (the id is the next free `USER-M-D1-` number).
      <!-- src: web/src/screens/memoryReview.tsx ReviewRow, ReviewBox, CandidateCard; MemoryScreen.tsx approve toast -->
      Fail: a `GLOBAL` scope, a sentence naming global sessions, or a refusal toast.
      Write the approved id here: ____

      **Seen:**
      ```
      [agent] PASS: 2 TO REVIEW; rows dash075b <user>_mind, dash075a you; both box sentences as quoted, Scope rows <user>_mind and you; toast 'Candidate dash075a approved as USER-M-D1-038'; detail USER-M-D1-038 · PREFERENCE (headless)
      ```

- [x] **B13. The approved candidate is a `you` memory, already marked reviewed; the other is still pending.**
      ```
      ( "$HOME/projects/<user>_mind/venv/bin/python" - <<'EOF'
      import json, re, urllib.parse, urllib.request, urllib.error
      SB = "/tmp/dash-d1-075-sandbox"; TOK = open(SB + "/dash/data/token").read().strip()
      def api(path, method="GET", body=None):
          req = urllib.request.Request("http://127.0.0.1:4475" + path, method=method, headers={"X-SM-Token": TOK, "Content-Type": "application/json"}, data=None if body is None else json.dumps(body).encode())
          try:
              with urllib.request.urlopen(req) as r: return r.status, json.loads(r.read())
          except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}")
      state = json.load(open(SB + "/brain/database/memory/distiller_state.json"))
      done = {c["id"]: c.get("memory_id") for c in state["applied"]}
      pending = [c["id"] for c in state["pending"]]
      mid = done.get("dash075a")
      e = api("/api/memory/" + str(mid))[1].get("entry", {}) if mid else {}
      marks = json.load(open(SB + "/dash/data/memory-reviewed.json"))
      print("OK" if mid and e.get("scope") == "you" and mid in marks and pending == ["dash075b"] else "FAIL",
            f"dash075a approved as {mid}: scope {e.get('scope')}, in data/memory-reviewed.json: {mid in marks} | still pending: {pending}")
      EOF
      )
      ```
      Pass: `OK dash075a approved as USER-M-D1-038: scope you, in data/memory-reviewed.json: True | still pending: ['dash075b']`
      (B12's id). <!-- src: server/routes/memory_review.py approve_candidate; distiller.py resolve -->
      Fail: `FAIL`, `approved as None` (B12's Approve was not clicked), or `scope <user>_mind`.

      **Seen:**
      ```
      [agent] PASS: OK dash075a approved as USER-M-D1-038: scope you, in data/memory-reviewed.json: True | still pending: ['dash075b']
      ```

- [x] **B14. New memory with no scope filter starts at <user>_mind.** Open
      `http://127.0.0.1:4475/memory` (no `scope=` in the address) and click **New memory**.
      Pass: the dialog's Scope shows `<user>_mind`; its options read `you`, `<user>_mind`, then every
      project, and there is no `global`. Type
      `Sandbox check 2026-10-31: written from New memory with no scope filter, on the combined memory file.`
      into Memory and click **Write entry**: the toast reads `SIMP-M-D1-206 written to memory` (the next
      free `SIMP-M-D1-` number) and that memory's detail opens. Then open
      `http://127.0.0.1:4475/memory?scope=global`, click **New memory**: the Scope shows `<user>_mind`
      again; click Cancel. <!-- src: web/src/screens/MemoryScreen.tsx writeScopes, NewMemoryDialog defaultScope, wroteEntry -->
      Fail: the Scope shows `you` or `global`, or a refusal under the text.
      Write the new id here: ____

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected: its example values now match this run, your live memory grew by 2): dialog Scope <user>_mind; options you, <user>_mind, demo_project, demo_app … (24), no global; toast 'SIMP-M-D1-206 written to memory'; from ?scope=global the Scope is <user>_mind (headless)
      ```

- [x] **B15. The server refuses New memory to `global`, and B14's memory is <user>_mind's.**
      ```
      ( "$HOME/projects/<user>_mind/venv/bin/python" - <<'EOF'
      import json, re, urllib.parse, urllib.request, urllib.error
      SB = "/tmp/dash-d1-075-sandbox"; TOK = open(SB + "/dash/data/token").read().strip()
      def api(path, method="GET", body=None):
          req = urllib.request.Request("http://127.0.0.1:4475" + path, method=method, headers={"X-SM-Token": TOK, "Content-Type": "application/json"}, data=None if body is None else json.dumps(body).encode())
          try:
              with urllib.request.urlopen(req) as r: return r.status, json.loads(r.read())
          except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}")
      code, d = api("/api/memory", "POST", {"content": "Sandbox check 2026-10-31: this write names the old scope global and must be refused.", "type": "fact", "scope": "global"})
      print("New memory with scope global:", code, d.get("error"))
      code2, found = api("/api/memory?limit=0&q=" + urllib.parse.quote("written from New memory with no scope filter"))
      rows = found.get("entries", [])
      for e in rows:
          open(SB + "/ids/new", "w").write(e["id"] + "\n")
          print(f"B14's entry: {e['id']} scope {e['scope']} source {e['source']} importance {e['importance']}")
      print("OK" if code == 404 and len(rows) == 1 and rows[0]["scope"] == "<user>_mind" else "FAIL", "global refused; B14's entry is", rows[0]["id"] if rows else "NOT FOUND (do B14 first)")
      EOF
      )
      ```
      Pass: `New memory with scope global: 404 unknown project 'global'`, then
      `B14's entry: SIMP-M-D1-206 scope <user>_mind source user importance 6`, then
      `OK global refused; B14's entry is SIMP-M-D1-206` (B14's id). It also saves that id for B17 and C3.
      <!-- src: server/routes/common.py project_or_404; server/routes/memory_review.py new_memory -->
      Fail: `FAIL`, `201` for global, or `NOT FOUND (do B14 first)`.

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected: its example values now match this run, your live memory grew by 2): New memory with scope global: 404 unknown project 'global'; B14's entry: SIMP-M-D1-206 scope <user>_mind source user importance 6; OK
      ```

- [x] **B16. Archive and restore by an old number, and the Archived list.** It archives old memory 64
      through `#64`, reads the Archived list, then restores it through `64`.
      ```
      ( "$HOME/projects/<user>_mind/venv/bin/python" - <<'EOF'
      import json, re, urllib.parse, urllib.request, urllib.error
      SB = "/tmp/dash-d1-075-sandbox"; TOK = open(SB + "/dash/data/token").read().strip()
      def api(path, method="GET", body=None):
          req = urllib.request.Request("http://127.0.0.1:4475" + path, method=method, headers={"X-SM-Token": TOK, "Content-Type": "application/json"}, data=None if body is None else json.dumps(body).encode())
          try:
              with urllib.request.urlopen(req) as r: return r.status, json.loads(r.read())
          except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}")
      want = open(SB + "/ids/64").read().strip()
      code, d = api("/api/memory/%2364/retire", "POST", {})
      print("retire #64:", code, d.get("entry", {}).get("id"), "active", d.get("entry", {}).get("is_active"))
      code, d = api("/api/memory?archived=1&limit=0&scope=" + d.get("entry", {}).get("scope", "?"))
      row = next((e for e in d.get("entries", []) if e["id"] == want), None)
      print("archived list:", "holds" if row else "does NOT hold", want, "|", row and f"retired_at {row['retired_at']}, reason '{row['retired_reason']}'")
      code2, r = api("/api/memory/64/restore", "POST", {})
      print("restore 64:", code2, r.get("entry", {}).get("id"), "active", r.get("entry", {}).get("is_active"))
      code3, d3 = api("/api/memory?archived=1&limit=0")
      print("OK" if row and code2 == 200 and r["entry"]["is_active"] and want not in {e["id"] for e in d3["entries"]} else "FAIL", want, "archived and restored by its old id")
      EOF
      )
      ```
      Pass: `retire #64: 200 DATA-M-D1-059 active 0`, then
      `archived list: holds DATA-M-D1-059 | retired_at 2026-11-01, reason 'archived by the user in the dashboard'`,
      then `restore 64: 200 DATA-M-D1-059 active 1`, then `OK DATA-M-D1-059 archived and restored by its old id`
      (A2's id for 64). <!-- src: server/routes/memory.py retire_memory, restore_memory, archived, RETIRE_REASON -->
      **Expected, do not report:** `retired_at` is today's date in UTC, so after 20:00 New York time it is
      tomorrow's date.
      Fail: `FAIL`, a `404`, or `does NOT hold`.

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected: its example values now match this run, your live memory grew by 2): retire #64: 200 DATA-M-D1-059 active 0; archived list holds it, retired_at 2026-11-01, reason 'archived by the user in the dashboard'; restore 64: 200 active 1; OK
      ```

- [x] **B17. Archive and restore in the page.** Open `http://127.0.0.1:4475/memory?id=SIMP-M-D1-206` (the id B15 printed
      for B14's memory; put yours in its place), click **Archive**, then **Archive** in the dialog; open the **Archived** tab, click that row, click
      **Restore**, then **Restore** in the dialog.
      Pass: the first dialog's title reads `ARCHIVE MEMORY SIMP-M-D1-206?` over
      `It stops being recalled into Claude's sessions. Nothing is deleted; you can restore it from Archived.`;
      the toast reads `SIMP-M-D1-206 archived` with UNDO; in Archived the row starts `SIMP-M-D1-206` (no `#`)
      and ends `Archived 2026-11-01 · archived by the user in the dashboard`; the second dialog's title reads
      `RESTORE MEMORY SIMP-M-D1-206?` over
      `It is active again. Recall may bring it into <user>_mind sessions when a prompt matches it; elsewhere only if a prompt names <user>_mind or matches very strongly.`;
      the toast reads `SIMP-M-D1-206 restored`.
      <!-- src: web/src/screens/MemoryScreen.tsx EntryActions, archive, restore, retiredLine; memoryModel.ts archiveLine, restoreLine -->
      Fail: a `#` before the id anywhere, or a danger toast.

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected: its example values now match this run, your live memory grew by 2): ARCHIVE MEMORY SIMP-M-D1-206? over the archive line; toast 'SIMP-M-D1-206 archived' with UNDO; archived row ends 'Archived 2026-11-01 · archived by the user in the dashboard'; RESTORE MEMORY SIMP-M-D1-206? over the restore line; toast 'SIMP-M-D1-206 restored' (headless)
      ```

- [x] **B18. A note saved to memory as `you`.** Open `http://127.0.0.1:4475/notes?project=<user>_dashboard`,
      type `Sandbox note 2026-10-31: purple kumquats taste better than green ones.` in the box and click
      **Save note**; on that note click **Save to memory**, choose Scope `you` and click **Save to memory**.
      Pass: the dialog's Scope starts at `<user>_dashboard` and offers exactly `<user>_dashboard` and `you`;
      after the save the toast reads `Saved to memory as USER-M-D1-039` (the next free `USER-M-D1-` number)
      and the note's badge reads `→ MEMORY USER-M-D1-039`. <!-- src: web/src/notes/NotesScreen.tsx MemoryDialog, onSavedToMemory, CardHead; web/src/notes/model.ts promotedLabel -->
      Fail: a `global` option, a Scope that cannot be changed, or a refusal in the dialog.
      Write the memory id here: ____

      **Seen:**
      ```
      [agent] PASS: Scope starts <user>_dashboard, options [<user>_dashboard, you]; toast 'Saved to memory as USER-M-D1-039'; badge '→ MEMORY USER-M-D1-039' (headless)
      ```

- [x] **B19. The note's memory is a `you` memory, and a note cannot be saved to `global`.** It also
      writes a second note to ask for `global`.
      ```
      ( "$HOME/projects/<user>_mind/venv/bin/python" - <<'EOF'
      import json, re, urllib.parse, urllib.request, urllib.error
      SB = "/tmp/dash-d1-075-sandbox"; TOK = open(SB + "/dash/data/token").read().strip()
      def api(path, method="GET", body=None):
          req = urllib.request.Request("http://127.0.0.1:4475" + path, method=method, headers={"X-SM-Token": TOK, "Content-Type": "application/json"}, data=None if body is None else json.dumps(body).encode())
          try:
              with urllib.request.urlopen(req) as r: return r.status, json.loads(r.read())
          except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}")
      code, notes = api("/api/notes?project=<user>_dashboard")
      saved = [n for n in notes.get("notes", []) if (n.get("promoted") or {}).get("kind") == "memory" and "purple kumquats" in n["text"]]
      e = {}
      for n in saved:
          e = api("/api/memory/" + n["promoted"]["id"])[1].get("entry", {})
          open(SB + "/ids/note", "w").write(str(e.get("id")) + "\n")
          print(f"B18's note {n['id']} -> memory {e.get('id')}: scope {e.get('scope')}, source {e.get('source')}")
      code, note = api("/api/notes", "POST", {"project": "<user>_dashboard", "text": "Sandbox note 2026-10-31: this one asks for the old scope global."})
      code2, d2 = api(f"/api/notes/{note.get('id')}/memory", "POST", {"type": "fact", "importance": 5, "scope": "global"})
      print("Save to memory with scope global:", code2, d2.get("error"))
      print("OK" if len(saved) == 1 and e.get("scope") == "you" and code2 == 400 else "FAIL", "note saved to you;", "global refused" if code2 == 400 else "global NOT refused")
      EOF
      )
      ```
      Pass: `B18's note <note id> -> memory USER-M-D1-039: scope you, source user`, then
      `Save to memory with scope global: 400 scope must be <user>_dashboard or you for a note of <user>_dashboard`,
      then `OK note saved to you; global refused`. <!-- src: server/routes/notes.py _memory_fields, save_to_memory -->
      Fail: `FAIL`, no `B18's note` line (B18's save did not happen), or `scope <user>_dashboard`.

      **Seen:**
      ```
      [agent] PASS: B18's note -> memory USER-M-D1-039: scope you, source user; Save to memory with scope global: 400 scope must be <user>_dashboard or you for a note of <user>_dashboard; OK
      ```

- [x] **B20. Sessions: memory in context shows text ids for old recorded numbers.** The command picks your
      newest session whose recall record holds old whole numbers.
      ```
      ( "$HOME/projects/<user>_mind/venv/bin/python" - <<'EOF'
      import json, re, urllib.parse, urllib.request, urllib.error
      SB = "/tmp/dash-d1-075-sandbox"; TOK = open(SB + "/dash/data/token").read().strip()
      def api(path, method="GET", body=None):
          req = urllib.request.Request("http://127.0.0.1:4475" + path, method=method, headers={"X-SM-Token": TOK, "Content-Type": "application/json"}, data=None if body is None else json.dumps(body).encode())
          try:
              with urllib.request.urlopen(req) as r: return r.status, json.loads(r.read())
          except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}")
      import sqlite3
      ID = re.compile(r"[A-Z0-9]+-M-[A-Z0-9]+-[0-9]{3,}")
      h = sqlite3.connect(f"file:{SB}/brain/database/hooks.db?mode=ro", uri=True)
      rows = h.execute("SELECT session_id, injected FROM recall_log WHERE injected LIKE '[%' ORDER BY created_at DESC").fetchall()
      sid, raw = next((s, r) for s, r in rows if any(isinstance(v, int) for v in json.loads(r)))
      code, d = api("/api/sessions/" + sid)
      ids = [m["id"] for m in d.get("details", {}).get("memory_in_context") or []]
      bad = [i for i in ids if not ID.fullmatch(i)]
      print("OK" if code == 200 and ids and not bad else "FAIL", f"session {sid[:8]}: hooks.db holds old whole numbers such as {raw}; the API lists {len(ids)} memories, {len(bad)} without a text id: {', '.join(ids[:3])}")
      print(f"open http://127.0.0.1:4475/sessions?id={sid}")
      EOF
      )
      ```
      Pass: `OK session 01d5b628: hooks.db holds old whole numbers such as [212, 588, 679]; the API lists 6 memories, 0 without a text id: DEMO-M-D1-029, …`
      (your newest such session), then an `open http://127.0.0.1:4475/sessions?id=…` line. Open that address:
      the **Memory in context** card lists the same ids (`DEMO-M-D1-029`, …) with no `#`, each with its first
      line (a `#` with a number inside a memory's text is that memory's own citation, not an id); the small
      arrow button beside its `Id` sort shows the tooltip `A–Z`, and after a click `Z–A` with the list reversed. <!-- src: server/sessions.py memory_in_context, _ids; server/routes/sessions.py; web/src/sessions/SessionsScreen.tsx MemoryInContext; web/src/sessions/model.ts MEMORY_SORTS -->
      Fail: `FAIL`, a whole number or `#` in the card, or `Lowest first`.

      **Seen:**
      ```
      [agent] PASS: OK session 01d5b628: old numbers [212, 588, 679]; 6 memories, 0 without a text id; the card lists DEMO-M-D1-029 … 195 with no # before an id; arrow tooltip A–Z, after a click Z–A and the list reversed (headless)
      ```

---

## C. Split memory: the copy in one store per scope

- [x] **C1. Stop the sandbox server and split the copy.** It checks that the split acts on the sandbox
      before it runs `memory_split.py --apply` (the code behind `<user> memory split --apply`) from the
      brain copy.
      ```
      ( SB=/tmp/dash-d1-075-sandbox; BR="$SB/brain"; PY="$HOME/projects/<user>_mind/venv/bin/python"
        kill "$(cat "$SB/server.pid")" && sleep 2; cd "$BR" || exit 1
        env -u OPENAI_API_KEY -u ANTHROPIC_API_KEY -u SIMPLEX_PROJECT SIMPLEX_MIND_ROOT="$BR" PYTHONPATH="$BR/src" "$PY" -c "import sys; sys.path.insert(0, 'src/utils/agent_skills'); from memory import memory_db as m; assert str(m.DB_PATH).startswith('$SB'), m.DB_PATH; print('split acts on', m.DB_PATH)" || exit 1
        env -u OPENAI_API_KEY -u ANTHROPIC_API_KEY -u SIMPLEX_PROJECT SIMPLEX_MIND_ROOT="$BR" PYTHONPATH="$BR/src" "$PY" "$BR/src/utils/agent_skills/memory/memory_split.py" --apply 2>&1 | tail -22 )
      ```
      Pass: first `split acts on /tmp/dash-d1-075-sandbox/brain/database/memory/memory.db`; then a table with
      one row per scope (`you`, `<user>_mind`, `demo_app`, …, every result `ok`), each store under the
      sandbox (`/tmp/dash-d1-075-sandbox/brain/database/memory/you.db`, `…/brain/database/memory.db`,
      `…/projects/<name>/database/memory.db`, `…/dash/database/memory.db`); the last line reads
      `OK split: 14 store(s) installed, the old file archived at /tmp/dash-d1-075-sandbox/brain/database/memory/archive/<time>-memory.db; after: live layout split, 705 memories in 14 scope(s), counts equal to the archive`
      (14 and 705 on D1 on 2026-11-01). <!-- src: memory_split.py report, _print_table -->
      **Expected, do not report:** "live layout" in that line means the sandbox brain's own layout: the
      split ran on the copy's code and files only.
      Fail: `AssertionError` (stop: not the sandbox), `ERROR refused: …` or `ERROR stopped at …`. Paste the lines.

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected: its example values now match this run, your live memory grew by 2): split acts on /tmp/dash-d1-075-sandbox/brain/database/memory/memory.db; 14 rows all ok, every store under the sandbox; OK split: 14 store(s) installed …; after: live layout split, 705 memories in 14 scope(s), counts equal to the archive
      ```

- [x] **C2. Start the sandbox dashboard again**, now on the split stores (the same command as A3).
      ```
      ( SB=/tmp/dash-d1-075-sandbox; BR="$SB/brain"; DS="$SB/dash"; PY="$HOME/projects/<user>_mind/venv/bin/python"; PORT=4475
        cd "$DS" || exit 1; (env -u OPENAI_API_KEY -u ANTHROPIC_API_KEY -u SIMPLEX_PROJECT SIMPLEX_MIND_ROOT="$BR" PYTHONPATH="$BR/src" XDG_DATA_HOME="$SB/xdg" nohup "$PY" -m server --port "$PORT" > "$SB/server.log" 2>&1 & echo $! > "$SB/server.pid")
        for i in 1 2 3 4 5 6 7 8 9 10; do grep -q '#token=' "$SB/server.log" && break; sleep 1; done; head -3 "$SB/server.log" )
      ```
      Pass: `<user>_dashboard: http://127.0.0.1:4475/#token=<the same token as in A3>` (the token file is
      kept, so your browser stays linked). <!-- src: server/__main__.py start_line -->
      Fail: `Address already in use` (C1's stop failed), or a line naming a missing brain attribute.

      **Seen:**
      ```
      [agent] PASS: the same token line as A3
      ```

- [x] **C3. The Memory list reads every store, and every id saved so far still opens.**
      ```
      ( "$HOME/projects/<user>_mind/venv/bin/python" - <<'EOF'
      import json, re, urllib.parse, urllib.request, urllib.error
      SB = "/tmp/dash-d1-075-sandbox"; TOK = open(SB + "/dash/data/token").read().strip()
      def api(path, method="GET", body=None):
          req = urllib.request.Request("http://127.0.0.1:4475" + path, method=method, headers={"X-SM-Token": TOK, "Content-Type": "application/json"}, data=None if body is None else json.dumps(body).encode())
          try:
              with urllib.request.urlopen(req) as r: return r.status, json.loads(r.read())
          except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}")
      import sqlite3
      from pathlib import Path
      stores = [Path(SB, "brain/database/memory/you.db"), Path(SB, "brain/database/memory.db"), Path(SB, "dash/database/memory.db")] + sorted(Path(SB).glob("projects/*/database/memory.db"))
      direct = {}
      for p in [p for p in stores if p.exists()]:
          c = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
          direct[str(p)] = c.execute("SELECT COUNT(*) FROM memory_entries WHERE is_active = 1").fetchone()[0]; c.close()
      code, d = api("/api/memory?limit=0")
      prefixes = sorted({e["id"].split("-M-")[0] for e in d["entries"]})
      print(f"{len(direct)} store files hold {sum(direct.values())} active memories (read directly); the list shows {d['total']} from {len(prefixes)} id prefixes: {', '.join(prefixes)}")
      gone = [n for n in ("471", "501", "64", "new", "note") if api("/api/memory/" + open(f"{SB}/ids/{n}").read().strip())[0] != 200]
      old = api("/api/memory/%23471")[1].get("entry", {}).get("id")
      print("OK" if not Path(SB, "brain/database/memory/memory.db").exists() and len(direct) > 2 and d["total"] == sum(direct.values()) and not gone and old == open(SB + "/ids/471").read().strip() else "FAIL",
            f"split layout; every id saved in sections A and B opens ({'missing: ' + ', '.join(gone) if gone else 'none missing'}); #471 opens {old}")
      EOF
      )
      ```
      Pass: `14 store files hold 625 active memories (read directly); the list shows 625 from 14 id prefixes: CMAN, CMFY, CORN, DASH, DISK, FPT, MBIG, OFFC, RONE, SHOP, SIMP, TBOT, USER, VTUB`
      (D1's numbers: A2's 622 plus B12's, B14's and B18's memories; the two counts must be equal), then
      `OK split layout; every id saved in sections A and B opens (none missing); #471 opens USER-M-D1-022`.
      <!-- src: server/routes/memory.py list_memory, every_entry; memory_db.py store_files, list_entries -->
      Fail: `FAIL`, two different counts, or `missing: …` (an id that no longer opens after the split).

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected: its example values now match this run, your live memory grew by 2): 14 store files hold 625 active memories (read directly); the list shows 625 from 14 id prefixes CMAN … VTUB; OK split layout; none missing; #471 opens USER-M-D1-022
      ```

- [x] **C4. The overview's memory count equals the list's total.**
      ```
      ( "$HOME/projects/<user>_mind/venv/bin/python" - <<'EOF'
      import json, re, urllib.parse, urllib.request, urllib.error
      SB = "/tmp/dash-d1-075-sandbox"; TOK = open(SB + "/dash/data/token").read().strip()
      def api(path, method="GET", body=None):
          req = urllib.request.Request("http://127.0.0.1:4475" + path, method=method, headers={"X-SM-Token": TOK, "Content-Type": "application/json"}, data=None if body is None else json.dumps(body).encode())
          try:
              with urllib.request.urlopen(req) as r: return r.status, json.loads(r.read())
          except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}")
      code, o = api("/api/overview")
      code2, d = api("/api/memory?limit=1")
      print("OK" if code == 200 and o["memories_active"] == d["total"] else "FAIL", f"overview memories_active {o['memories_active']} | Memory list total {d['total']}")
      EOF
      )
      ```
      Pass: `OK overview memories_active 625 | Memory list total 625` (C3's count).
      <!-- src: server/routes/overview.py overview memories_active -->
      Fail: `FAIL`, or two different numbers.

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected: its example values now match this run, your live memory grew by 2): OK overview memories_active 625 | Memory list total 625
      ```

- [x] **C5. The pages on the split stores.** Open `http://127.0.0.1:4475/memory`, then choose Scope
      `demo_app`; then open `http://127.0.0.1:4475/` (Overview).
      Pass: the Memory head reads `625 ENTRIES` (C3's count) and the rows carry ids of several stores
      (`SIMP-M-…`, `DEMO-M-…`, `USER-M-…`, …), none with `#`; with `demo_app` the rows are `DEMO-M-…` and
      `USER-M-…` only; on the Overview the `MEMORIES` readout and the sidebar's Memory count read the same
      625. <!-- src: web/src/screens/MemoryScreen.tsx list head; web/src/screens/OverviewScreen.tsx StatReadout Memories -->
      Fail: a head lower than C3's count, or rows of another project under `demo_app`.

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected: its example values now match this run, your live memory grew by 2): 625 ENTRIES; first page USER, SIMP, SHOP, CMAN, 0 with #; demo_app 224 ENTRIES, prefixes USER and SHOP only; Overview MEMORIES 625, sidebar Memory 625 (headless)
      ```

- [x] **C6. A new memory goes to its project's own store.**
      ```
      ( "$HOME/projects/<user>_mind/venv/bin/python" - <<'EOF'
      import json, re, urllib.parse, urllib.request, urllib.error
      SB = "/tmp/dash-d1-075-sandbox"; TOK = open(SB + "/dash/data/token").read().strip()
      def api(path, method="GET", body=None):
          req = urllib.request.Request("http://127.0.0.1:4475" + path, method=method, headers={"X-SM-Token": TOK, "Content-Type": "application/json"}, data=None if body is None else json.dumps(body).encode())
          try:
              with urllib.request.urlopen(req) as r: return r.status, json.loads(r.read())
          except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}")
      import sqlite3
      code, d = api("/api/memory", "POST", {"content": "Sandbox check 2026-10-31: a memory written to demo_project after the split lands in demo_project's own store.", "type": "fact", "scope": "demo_project"})
      e = d.get("entry", {})
      c = sqlite3.connect(f"file:{SB}/projects/demo_project/database/memory.db?mode=ro", uri=True)
      inside = c.execute("SELECT scope FROM memory_entries WHERE id = ?", (e.get("id"),)).fetchone(); c.close()
      print("OK" if code == 201 and inside == ("demo_project",) else "FAIL", f"New memory to demo_project: {code} {e.get('id') or d.get('error')} | in projects/demo_project/database/memory.db: {inside is not None}")
      EOF
      )
      ```
      Pass: `OK New memory to demo_project: 201 PROJ-M-D1-047 | in projects/demo_project/database/memory.db: True`
      (demo_project's ticket prefix TBOT and its next free number). <!-- src: server/routes/memory_review.py new_memory; memory_db.py _store_for_insert, memory_prefix -->
      Fail: `FAIL`, or `in …: False`.

      **Seen:**
      ```
      [agent] PASS: OK New memory to demo_project: 201 PROJ-M-D1-047 | in projects/demo_project/database/memory.db: True
      ```

---

## D. Clean up

- [x] **D1. Stop the sandbox server and remove the sandbox** (run it even when the box already shows a mark).
      ```
      ( SB=/tmp/dash-d1-075-sandbox; [ -f "$SB/server.pid" ] && kill "$(cat "$SB/server.pid")" 2>/dev/null; sleep 2; rm -rf "${SB:?}"
        if (exec 3<>/dev/tcp/127.0.0.1/4475) 2>/dev/null; then echo "FAIL port 4475 still answers"; elif [ -e "$SB" ]; then echo "FAIL $SB is still there"; else echo "OK sandbox removed, port 4475 closed"; fi )
      ```
      Pass: `OK sandbox removed, port 4475 closed`.
      Fail: `FAIL port 4475 still answers`: run `fuser -k 4475/tcp`, then this block again.

      **Seen:**
      ```
      [agent] PASS: OK sandbox removed, port 4475 closed
      ```

---

## Known limits

- Accepted limit (DASH-D1-075 F3): a store whose scope is not a registered project (an extra `*.db` under
  the brain's `database/memory/scopes/`) is listed under All scopes, but `?scope=<it>` is refused, the
  Scope select does not offer it, and New memory cannot write to it. Not exercised here: your
  `projects.yaml` registers every scope your memory has.
- Accepted limit (DASH-D1-075 F1): in the split layout the brain's exact-duplicate check runs per store,
  so the same text in another scope's store, or a distiller approval duplicating another scope's memory,
  is accepted where the combined file refused it. Not exercised here.
- The dashboard needs the brain branch to start: once merged, a dashboard on a brain without the split
  refuses to start, naming `memory.memory_db.store_files` and `memory.memory_db.visible_scopes`. The two
  branches merge together.
- Your `data/memory-reviewed.json` holds one old number (501), so B8 checks one old mark. The rule that an
  old number marks this computer's memory before another computer's (two stores with the same old number)
  is covered by the server tests only.
- Correct, its Undo, Fix it (`… marked correct`, `… back in Needs review`, `… corrected: now …`), the Notes
  refusal badges (`Open memory <ID>`) and the server's duplicate refusal texts are covered by the server and
  web tests only; this checklist does not walk them.
- New memory opened from a scope filter other than none or `global` starts at that scope (unchanged
  behaviour); only those two are checked (B14).
- The split here runs on a copy in a sandbox whose projects are empty folders. The split of your live memory
  into your real project folders, and the commit_db projects, are the brain checklist's
  (`<user>_mind/testing/2026-10-31/01-2026-10-31_memory-split-manual-tests.md`, SIMP-D1-180).

## Dev command appendix

| Command | What it does |
|---|---|
| `$HOME/projects/<user>_mind/venv/bin/python` | <user>_mind's venv Python; with `SIMPLEX_MIND_ROOT` and `PYTHONPATH` at the copy it runs the copied brain's code |
| `rsync -a --exclude .git …` (A1) | Copies the two worktrees' code into `/tmp/dash-d1-075-sandbox` |
| the A1 Python block | Copies three live databases read-only with SQLite's backup API, `projects.yaml` with every path moved into the sandbox, and `data/memory-reviewed.json` |
| `python -m server --port 4475` (A3, C2) | Starts the sandbox dashboard in the background; `server.pid` holds its process id; no spend |
| the B and C Python blocks | Call the sandbox dashboard's API on port 4475 with its token; B11 writes the sandbox's distiller queue; B15, B16, B19 and C6 write only to the sandbox's memory and notes |
| `memory_split.py --apply` (C1) | The code behind `<user> memory split --apply`, run on the sandbox copy only; no spend |
| `kill "$(cat …/server.pid)"`, `rm -rf "${SB:?}"` (C1, D1) | Stop the sandbox server and remove the sandbox |
| `fuser -k 4475/tcp` | Stops whatever still holds port 4475 (only if D1 says so) |

Nothing here writes anything outside `/tmp/dash-d1-075-sandbox`, and nothing makes a model call.
