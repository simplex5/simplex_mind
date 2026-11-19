# Ref file hook limit — manual tests (SIMP-D2-176)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `03-2026-10-20_ref-file-hook-limit-manual-tests_reviewed.md`. Ticket SIMP-D2-176 closes only on your marks.

**Verified against:** cdc2b95 (PRE3, B2, C1 corrected on 2026-11-17, SIMP-D2-214; first written against 9f9047c6e84ea10f46de2d4f678844355cfcf914, dirty)
**Covers:** src/utils/agent_skills/memory/session_digest.py, src/utils/agent_skills/evidence_capture.py, src/utils/agent_skills/memory/protocol_gate.py, .claude/settings.json
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before). The
`animal-town` brain branch does NOT carry this fix until develop is merged into it, so
section C points a develop session at the Unity project with `SIMPLEX_PROJECT` instead of
checking that branch out.

What changed: Claude Code passes at most 10,000 characters of hook text into a session.
The Unity project's start-up digest was about 56,000 characters, so Claude only ever saw a
2,000-character preview and never the 434-line ref file. Now the digest stays under the
limit, and when the ref file does not fit, Claude is told to read it and the protocol gate
keeps asking until it has.

## Prerequisites

- [ ] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`.
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `8f5e177` or later (`git merge-base --is-ancestor 8f5e177 HEAD && echo PRESENT` prints `PRESENT`).
- [ ] No other Claude Code session is open in `simplex_mind` while you run section C.

---

## A. The tests

- [ ] **A1. The tests for the digest, evidence capture and the gate pass.**
      ```
      venv/Scripts/python.exe -m pytest tests/test_session_digest.py tests/test_evidence_capture.py tests/test_protocol_gate.py
      ```
      Pass: the last line reads `N passed in …` with no `failed`.
      Fail: any `failed` or `error` in the last line. Paste it under this box.

## B. What the start-up hook now prints (read-only, nothing is written)

- [ ] **B1. On develop with no project, the digest is unchanged and under the limit.**
      ```
      printf '{}' | py src/utils/agent_skills/memory/session_digest.py --hook | py -c "import json,sys; d=json.load(sys.stdin); c=d['hookSpecificOutput']['additionalContext']; print(d['systemMessage'].splitlines()[-1]); print('units', len(c.encode('utf-16-le'))//2)"
      ```
      Pass: two lines, `[ref-file: none — branch develop, no active project]` and `units N` with N at most 9500.
      <!-- src: session_digest.py ref_section, render_hook, HOOK_TEXT_BUDGET, main (_greeting) -->
      Fail: N above 9500, or a different first line.
      Expected, do not report: the hook's whole systemMessage opens with a `Latest tickets (…)`
      greeting since SIMP-D1-217; the marker is its last line, which is the line this step prints.
      Expected, do not report: when the digest had to be cut it ends with the line
      `` (digest shortened to fit Claude Code's 10,000-character hook limit — run `simplex digest` to see all of it) ``.
      Develop's digest sits close to the limit, so this line can appear on some days and not others.

- [ ] **B2. For the Unity project, the ref file is no longer stuffed into the hook text.**
      ```
      SIMPLEX_PROJECT=animal-town py src/utils/agent_skills/memory/session_digest.py --hook < /dev/null | py -c "import json,sys; d=json.load(sys.stdin); c=d['hookSpecificOutput']['additionalContext']; print(d['systemMessage'].splitlines()[-1]); print('units', len(c.encode('utf-16-le'))//2); print('directive at', c.find('[ref-file:')); print(c.rstrip().splitlines()[-1])"
      ```
      Pass: four lines:
      `[ref-file: H:/projects/PROJECT_ANIMAL_TOWN/CLAUDE.md.ref — 448 lines, too large to inject: the agent must Read it]`,
      `units N` with N at most 9500, `directive at M` with M under 2000, and
      `` (digest shortened to fit Claude Code's 10,000-character hook limit — run `simplex digest` to see all of it) ``.
      <!-- src: session_digest.py render_hook, ref_read_directive, SHORTENED_LINE, main (_greeting) -->
      The first line is the last line of the systemMessage: the greeting above it (SIMP-D1-217) is not printed.
      Before the fix the same command printed `[ref-file: … injected — 434 lines]` and about 56,000 units.
      Fail: `injected — 448 lines`, or N above 9500. Paste the four lines.
      (The line count changes if the ref file is edited; the path and the rest of the text do not.)

## C. A real session pointed at the Unity project

Run this in Git Bash, in your own terminal (not inside another Claude session). It starts a
develop session whose project is animal-town for this one session only; nothing in
`database/config.json` changes. Expected, do not report: the digest's `Project:` line says
`(active_project setting; …)` although the project came from `SIMPLEX_PROJECT`; that wording is C6's.
Ask nothing that creates tickets or edits files: this session's tickets would go to the Unity project.

- [ ] **C1. The start-up marker says the ref file must be read.**
      ```
      SIMPLEX_PROJECT=animal-town claude
      ```
      Pass: the start-up lines show
      `[ref-file: H:/projects/PROJECT_ANIMAL_TOWN/CLAUDE.md.ref — 448 lines, too large to inject: the agent must Read it]`.
      Fail: `[ref-file: … injected — 448 lines]`, or no ref-file line.

- [ ] **C2. The first prompt makes Claude read the file.** Type:
      ```
      question: reply with the single word ok
      ```
      Pass: the prompt's marker line contains `ref_unread` and
      `[ref-file-unread: H:/projects/PROJECT_ANIMAL_TOWN/CLAUDE.md.ref]`, and Claude makes a
      `Read` tool call on `H:/projects/PROJECT_ANIMAL_TOWN/CLAUDE.md.ref` (or the same path with
      backslashes) before it answers.
      <!-- src: protocol_gate.py check_ref_unread, main systemMessage -->
      Fail: no `ref-file-unread` marker, or Claude answers without reading the file.
      Expected, do not report: the same marker line may list other names
      (`retire_candidates`, `subconscious_review` and so on). They are the gate's usual demands.

- [ ] **C3. The read is recorded.** In a second Git Bash window in the same folder:
      ```
      py -c "import sqlite3,json; c=sqlite3.connect('database/hooks.db'); r=c.execute(\"select session_id, state, updated_at from hook_session_state where hook='ref_file' order by updated_at desc limit 1\").fetchone(); print(r[0], r[2]); print(json.loads(r[1]))"
      ```
      Pass: the time on the first line is from the last few minutes (UTC), and the second line shows
      `'mode': 'read'` with `'read_at':` followed by a time, not `None`.
      <!-- src: evidence_capture.py _ref_read; hook_state.py REF_FILE_HOOK -->
      Fail: `'read_at': None`, or an old time on the first line.

- [ ] **C4. Once read, the demand stops.** Back in the Claude session, type:
      ```
      question: reply with the single word ok again
      ```
      Pass: no `ref-file-unread` on this prompt's marker line (the line may be absent altogether),
      and Claude answers without reading the file again.
      Fail: `[ref-file-unread: …]` shows again.

- [ ] **C5. After a compaction, it asks again.** Type `/compact`, wait for it to finish, then type:
      ```
      question: reply with the single word ok
      ```
      Pass: the marker line shows `[ref-file-unread: H:/projects/PROJECT_ANIMAL_TOWN/CLAUDE.md.ref]`
      again and Claude reads the file again before answering.
      Why: a compaction replaces the conversation with a summary, so the earlier read is gone from context.
      Fail: no marker after the compaction.

- [ ] **C6. Close the session.** Type `/exit`. Nothing to check; this only ends the test session.

---

## Known limits

- Accepted limit (SIMP-D2-176 F2): a project ref file longer than 2,000 lines (or over the Read tool's 25,000-token cap) is counted as read after its first part; the animal-town ref file has 448 lines (2026-11-17).
- Accepted limit (SIMP-D2-176 F3): when the digest is too long, the ref file goes to read mode even if it would have fit after the digest was shortened; the agent then reads it with one tool call.
- Accepted limit (SIMP-D2-176 F5): in a session started with `claude --agent <name>` the ref-file read is not recorded, so the "ref file not read" demand keeps repeating; the brain never starts sessions that way.
- Not covered here: a subagent reading the ref file does not count as the main agent's read. That is
  covered by the tests in A1 (`test_a_subagents_read_records_nothing`), since a live check would launch a subagent.
- Not covered here: sessions on the `animal-town` brain branch itself. That branch runs its own older code and
  keeps sending only the preview until develop is merged into it.
- A resumed session (`claude --resume`) is treated like a new start: the gate asks for the read again,
  even though the earlier read is still in the restored conversation. It costs one extra read.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` on PATH for this terminal window |
| `venv/Scripts/python.exe -m pytest <files>` | Runs the named test files; no spend |
| `py src/utils/agent_skills/memory/session_digest.py --hook` | Prints the start-up hook's JSON; with no session id on stdin it writes nothing |
| `SIMPLEX_PROJECT=animal-town <command>` | Points that one command (or session) at the Unity project; changes no setting |
| `SIMPLEX_PROJECT=animal-town claude` | A real Claude Code session: spends on your normal plan like any session |
| `py -c "…hooks.db…"` | Reads the newest ref-file record from `database/hooks.db`; read-only |
| `/compact`, `/exit` | Claude Code commands: compact the conversation, end the session |

Nothing here writes anything unless a step says so. Section C's session writes its own normal
hook records to `database/hooks.db`, like any session.
