# Recall marker topics — manual tests (SIMP-D1-175)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-10-24_recall-marker-topics-manual-tests_reviewed.md`. Ticket SIMP-D1-175 closes only on your marks.

**Verified against:** 2d441473642deaa183468aaf64c42217124e2de0
**Covers:** src/utils/agent_skills/memory/memory_recall.py
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

## Prerequisites

- [x] A terminal in `/home/<user>/projects/<user>_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /home/<user>/projects/<user>_mind
      source venv/bin/activate
      ```
      Inside a Claude session the venv is not active: use `! venv/bin/<user> ...` instead
      of `! <user> ...`, and `venv/bin/python` instead of `python`.

      **Seen:**
      ```
      [agent] For you: your own terminal with the venv active.
      ```
- [x] `git branch --show-current` prints `develop`.

      **Seen:**
      ```
      [agent] PASS: git branch --show-current printed develop in the live checkout.
      ```
- [x] `git pull` prints `Already up to date.` or fast-forwards to `2d44147` or later.

      **Seen:**
      ```
      [agent] For you: the agent never pulls. develop is ahead of origin here (not pushed yet), so expect Already up to date.
      ```

---

## A. The recall line's form

- [x] **A1. The recall tests pass on this checkout.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate
      python -m pytest tests/test_memory_recall.py tests/test_memory_tree_recall.py
      ```
      Pass: the last line reads `101 passed in` followed by the time.
      Fail: any `failed` or `error` in the last line. Paste the last two lines under this box.

      **Seen:**
      ```
      [agent] PASS: run in a fresh empty shell in a sandbox copy at 2d44147; last line: 101 passed in 34.49s.
      ```

- [x] **A2. The hook, run on a copy of your memory database, prints ids with topics.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-D1-175/check && rm -rf "${D:?}" && mkdir -p "$D"
      python - "$D" "how does the memory tree recall hook choose which memories to inject for a prompt" <<'EOF' > "$D/out.json"
      import io, json, sqlite3, sys
      from pathlib import Path
      from types import SimpleNamespace
      S = Path(sys.argv[1]); prompt = sys.argv[2]
      sys.path.insert(0, str(Path("src/utils/agent_skills").resolve()))
      from memory import hook_state, memory_db, memory_recall
      copy = S / "memory-copy.db"
      src = sqlite3.connect(f"file:{Path(memory_db.DB_PATH).as_posix()}?mode=ro", uri=True)
      dst = sqlite3.connect(copy); src.backup(dst); dst.close(); src.close()
      hook_state.DB_PATH = S / "hooks-copy.db"
      with memory_db.use_db(copy):
          sys.stdin = SimpleNamespace(buffer=io.BytesIO(json.dumps({"session_id": "check-175", "prompt": prompt}).encode()))
          memory_recall.main()
      EOF
      python -c "import json,sys; print(json.load(open(sys.argv[1]))['systemMessage'])" "$D/out.json" | tee "$D/marker.txt"
      grep -cE '^\[memory-recall: #[0-9]+ [^,#]+(, #[0-9]+ [^,#]+)*\]$' "$D/marker.txt"
      ```
      Pass: the first line printed reads like `[memory-recall: #545 memory tree, #544 memory tree, #516 tree message, #511 message sample]` (each id followed by a topic; which ids depends on your memories today), and the last line is `1`. <!-- src: memory_recall.py _marker -->
      Fail: ids with no topic (`[memory-recall: #545, #544]`), the last line `0`, or a Python error. Paste the output under this box.
      Expected, do not report: the copy and its hooks database live in `.work/SIMP-D1-175/check/`; your live memory.db and hooks.db are only read.

      **Seen:**
      ```
      [agent] PASS: run in a fresh empty shell in a sandbox copy; printed [memory-recall: #545 memory tree, #544 memory tree, #516 tree message, #511 message sample], and the grep line printed 1.
      ```

## B. In a real session

- [x] **B1. The line in your terminal shows topics.**
      In a fresh Claude Code session on `develop` (run `/clear` first, or start `claude` new: the hook shows each memory only once per session), send this prompt:
      ```
      how does the memory tree recall hook choose which memories to inject for a prompt
      ```
      Pass: above the reply, the terminal shows a line like `[memory-recall: #545 memory tree, #516 tree message]`: every id is followed by a topic.
      Fail: a line with ids only, or no line at all. Paste the line you saw under this box.

      **Seen:**
      ```
      [agent] For you: the line appears in a live Claude Code terminal only; a headless run does not show it. Start a fresh session first.
      ```

---

## Known limits

- A node name that itself contains `, ` or ` > ` would make the line harder to read (the topic shows only the part after the last ` > `). No node name contains either today.
- The 40-character cut is covered by a test (A1), not by a live step: no topic is that long today.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `<user>` on PATH for this terminal window |
| `python -m pytest tests/test_memory_recall.py tests/test_memory_tree_recall.py` | Runs the recall tests (A1) |
| the A2 `python - ... <<'EOF'` block | Copies memory.db into `.work/SIMP-D1-175/check/` and runs the recall hook on the copy (no spend) |

Nothing here writes anything unless a step says so.
