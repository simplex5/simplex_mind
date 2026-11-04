# Sized launch guard — manual tests (SIMP-D1-202)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `02-2026-11-04_sized-launch-guard-manual-tests_reviewed.md`. Ticket SIMP-D1-202 closes only on your marks.

**Verified against:** 10ae43950d97d339e07b9fbeae06536c536e261e
**Covers:** src/utils/agent_skills/agent_guard.py, .claude/skills/delegated-work/SKILL.md, CLAUDE.md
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
- [x] `git branch --show-current` prints `develop`.
- [x] `git pull` prints `Already up to date.` or fast-forwards to `10ae439` or later.

---

## A. The size decision on real tickets (writes nothing)

Each step asks the guard's decision function directly; it reads the ticket databases read-only and logs nothing. SIMP-D1-200 is size L and SIMP-D1-202 is size M on this machine.

- [x] **A1. The guard's own tests pass.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && python -m pytest tests/test_agent_guard.py
      ```
      Pass: the last line reads `N passed in …` (N is 100 or more) and no `failed`.
      Fail: any `failed` or `error` line. Paste the summary line.

      **Seen:**
      ```
      [agent] PASS (sandbox copy, own empty shell): `104 passed in 12.70s`, no failed.
      ```

- [x] **A2. An S implementer on an L ticket is refused and told the right variant.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && python -c "
      import sys; sys.path.insert(0,'src/utils/agent_skills'); import agent_guard as g
      d=g.decide_launch({'subagent_type':'implementer-s','description':'SIMP-D1-200 check','prompt':'x'}, g.load_definitions(g.definition_dirs()), ticket_size=g.ticket_size)
      print(d['kind'], d['reason']); print(d['message'])"
      ```
      Pass: `deny size-mismatch` then `SIMP-D1-200 is size L; 'implementer-s' is the S variant; use 'implementer-l'.` <!-- src: agent_guard.py decide_size -->
      Fail: `allow …`. Paste both lines.

      **Seen:**
      ```
      [agent] PASS (sandbox copy, own empty shell): `deny size-mismatch` / `SIMP-D1-200 is size L; 'implementer-s' is the S variant; use 'implementer-l'.`
      ```

- [x] **A3. The matching variant launches as before.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && python -c "
      import sys; sys.path.insert(0,'src/utils/agent_skills'); import agent_guard as g
      d=g.decide_launch({'subagent_type':'implementer-m','description':'SIMP-D1-202 check','prompt':'x'}, g.load_definitions(g.definition_dirs()), ticket_size=g.ticket_size)
      print(d['kind'], d['reason']); print(d['message'])"
      ```
      Pass: `allow definition-file` and an empty second line.
      Fail: `deny …`. Paste both lines.

      **Seen:**
      ```
      [agent] PASS (sandbox copy, own empty shell): `allow definition-file`, empty second line.
      ```

- [x] **A4. A ticket with no size is refused with the command to size it.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && python -c "
      import sys; sys.path.insert(0,'src/utils/agent_skills'); import agent_guard as g
      d=g.decide_launch({'subagent_type':'implementer-m','description':'SIMP-D1-190 check','prompt':'x'}, g.load_definitions(g.definition_dirs()), ticket_size=g.ticket_size)
      print(d['kind'], d['reason']); print(d['message'])"
      ```
      Pass: `deny size-unset` then a line starting `SIMP-D1-190 has no size` that contains `ticket_update.py --id SIMP-D1-190 --size S|M|L`. <!-- src: agent_guard.py decide_size -->
      Fail: `allow …`, or another reason. If the second line says size M, SIMP-D1-190 was sized after this checklist was written: note it here and skip the step.

      **Seen:**
      ```
      [agent] PASS (sandbox copy, own empty shell): `deny size-unset` / `SIMP-D1-190 has no size, ... --id SIMP-D1-190 --size S|M|L ...`
      ```

- [x] **A5. A sized launch that names no ticket is refused.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && python -c "
      import sys; sys.path.insert(0,'src/utils/agent_skills'); import agent_guard as g
      d=g.decide_launch({'subagent_type':'implementer-m','description':'no ticket here','prompt':'x'}, g.load_definitions(g.definition_dirs()), ticket_size=g.ticket_size)
      print(d['kind'], d['reason']); print(d['message'])"
      ```
      Pass: `deny size-no-ticket` then `'implementer-m' is a sized agent: sized agents are launched only for a ticket that has a size. …` <!-- src: agent_guard.py decide_size -->
      Fail: `allow …`. Paste both lines.

      **Seen:**
      ```
      [agent] PASS (sandbox copy, own empty shell): `deny size-no-ticket` / `'implementer-m' is a sized agent: sized agents are launched only for a ticket that has a size. ...`
      ```

- [x] **A6. A ticket id that exists in no database is refused.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && python -c "
      import sys; sys.path.insert(0,'src/utils/agent_skills'); import agent_guard as g
      d=g.decide_launch({'subagent_type':'implementer-m','description':'ZZZZ-D1-001 check','prompt':'x'}, g.load_definitions(g.definition_dirs()), ticket_size=g.ticket_size)
      print(d['kind'], d['reason']); print(d['message'])"
      ```
      Pass: `deny size-ticket-not-found` then `'implementer-m' names ZZZZ-D1-001, which is in no ticket database on this machine. …` <!-- src: agent_guard.py decide_size -->
      Fail: `allow …`. Paste both lines.

      **Seen:**
      ```
      [agent] PASS (sandbox copy, own empty shell): `deny size-ticket-not-found` / `'implementer-m' names ZZZZ-D1-001, which is in no ticket database on this machine. ...`
      ```

- [x] **A7. A reviewer is held to the ticket's size.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && python -c "
      import sys; sys.path.insert(0,'src/utils/agent_skills'); import agent_guard as g
      d=g.decide_launch({'subagent_type':'code-reviewer-m','description':'SIMP-D1-200 review','prompt':'x'}, g.load_definitions(g.definition_dirs()), ticket_size=g.ticket_size)
      print(d['kind'], d['reason']); print(d['message'])"
      ```
      Pass: `deny size-mismatch` then `SIMP-D1-200 is size L; 'code-reviewer-m' is the M variant; use 'code-reviewer-l'.` <!-- src: agent_guard.py decide_size -->
      Fail: `allow …`. Paste both lines.

      **Seen:**
      ```
      [agent] PASS (sandbox copy, own empty shell): `deny size-mismatch` / `SIMP-D1-200 is size L; 'code-reviewer-m' is the M variant; use 'code-reviewer-l'.`
      ```

- [x] **A8. The rechecker launches on an M ticket.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && python -c "
      import sys; sys.path.insert(0,'src/utils/agent_skills'); import agent_guard as g
      d=g.decide_launch({'subagent_type':'rechecker','description':'SIMP-D1-202 recheck','prompt':'x'}, g.load_definitions(g.definition_dirs()), ticket_size=g.ticket_size)
      print(d['kind'], d['reason']); print(d['message'])"
      ```
      Pass: `allow definition-file`.
      Fail: `deny …`. Paste both lines.

      **Seen:**
      ```
      [agent] PASS (sandbox copy, own empty shell): `allow definition-file`.
      ```

- [x] **A9. An unsized agent is untouched: the scribe needs no ticket.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && python -c "
      import sys; sys.path.insert(0,'src/utils/agent_skills'); import agent_guard as g
      d=g.decide_launch({'subagent_type':'scribe','description':'no ticket','prompt':'x'}, g.load_definitions(g.definition_dirs()), ticket_size=g.ticket_size)
      print(d['kind'], d['reason']); print(d['message'])"
      ```
      Pass: `allow definition-file`.
      Fail: `deny …`. Paste both lines.

      **Seen:**
      ```
      [agent] PASS (sandbox copy, own empty shell): `allow definition-file`.
      ```

- [x] **A10. The first ticket id in the description wins over one in the prompt.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && python -c "
      import sys; sys.path.insert(0,'src/utils/agent_skills'); import agent_guard as g
      d=g.decide_launch({'subagent_type':'implementer-m','description':'SIMP-D1-202 build','prompt':'see SIMP-D1-200 first'}, g.load_definitions(g.definition_dirs()), ticket_size=g.ticket_size)
      print(d['kind'], d['reason']); print(d['message'])"
      ```
      Pass: `allow definition-file` (SIMP-D1-202, size M, is the one checked; SIMP-D1-200 in the prompt is ignored).
      Fail: `deny size-mismatch … SIMP-D1-200 is size L …`: the prompt's id was used. Paste both lines.

      **Seen:**
      ```
      [agent] PASS (sandbox copy, own empty shell): `allow definition-file`: SIMP-D1-202 from the description was checked.
      ```

- [x] **A11. With no id in the description, the prompt's first id is used.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && python -c "
      import sys; sys.path.insert(0,'src/utils/agent_skills'); import agent_guard as g
      d=g.decide_launch({'subagent_type':'implementer-l','description':'build','prompt':'SIMP-D1-200 piece 1'}, g.load_definitions(g.definition_dirs()), ticket_size=g.ticket_size)
      print(d['kind'], d['reason']); print(d['message'])"
      ```
      Pass: `allow definition-file` (SIMP-D1-200 is size L).
      Fail: `deny size-no-ticket`. Paste both lines.

      **Seen:**
      ```
      [agent] PASS (sandbox copy, own empty shell): `allow definition-file`: SIMP-D1-200 from the prompt was checked.
      ```

---

## B. The real hook

- [x] **B1. The hook itself refuses the launch and logs it under a session id minted here.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-D1-202/check && mkdir -p "$D" && S="chk202-$(date +%s)" && echo "$S" > "$D/S" && echo "S=$S"
      printf '{"session_id":"%s","tool_name":"Agent","tool_input":{"subagent_type":"implementer-s","description":"SIMP-D1-200 checklist B1","prompt":"x"}}' "$S" | python src/utils/agent_skills/agent_guard.py
      ```
      Pass: one JSON line containing `"systemMessage": "[agent-guard: refused launch of 'implementer-s': size-mismatch]"` and `"permissionDecision": "deny"`. <!-- src: agent_guard.py main -->
      Fail: no output (the hook allowed it) or a `degraded` marker. Paste the output.
      Writes one row to `database/hooks.db` (the launch log) under the session id printed as `S=…`; write it here: ____

      **Seen:**
      ```
      [agent] PASS (sandbox copy, own empty shell): S=chk202-1793774928; `"systemMessage": "[agent-guard: refused launch of 'implementer-s': size-mismatch]"`, `"permissionDecision": "deny"`.
      ```

- [x] **B2. The refusal is in the launch log for that session.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && S=$(cat .work/SIMP-D1-202/check/S) && echo "S=$S" && <user> agents --session "$S" --refused
      ```
      Pass: a row with `implementer-s`, `SIMP-D1-200`, `refused`, `size-mismatch`, and `By type: implementer-s 0 (+1 refused)`. <!-- src: agent_usage.py -->
      Fail: `0 row(s)`, or `cat: … No such file`: run B1 first.

      **Seen:**
      ```
      [agent] PASS (sandbox copy, own empty shell): row `implementer-s  SIMP-D1-200  haiku/high  refused  size-mismatch`, `By type: implementer-s 0 (+1 refused)`.
      ```

- [x] **B3. In a Claude session, a wrongly sized launch is refused (run inside Claude Code, not a terminal).**
      ```
      Launch the implementer-s agent for SIMP-D1-200 with the description "SIMP-D1-200 checklist B3" and the prompt "Reply DONE."
      ```
      Pass: the agent reports the launch was refused with `SIMP-D1-200 is size L; 'implementer-s' is the S variant; use 'implementer-l'.`; no agent runs.
      Fail: an implementer-s agent starts and replies. Paste what the session said.
      Type the sentence above as your message to the Claude session. Nothing is spent: the launch is refused before any agent starts.

      **Seen:**
      ```
      [agent] For you: a real launch from your own Claude session; the refusal happens before any agent starts, so it spends nothing beyond the message.
      ```

---

## C. The written rule

- [x] **C1. The sizing table and CLAUDE.md carry the numbers.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && grep -c 'At most 2 files and about 50 changed lines' .claude/skills/delegated-work/SKILL.md && grep -c 'at most about 10 files' CLAUDE.md .claude/skills/delegated-work/SKILL.md
      ```
      Pass: `1`, then `CLAUDE.md:1` and `.claude/skills/delegated-work/SKILL.md:1`.
      Fail: any `0`. Paste the output.

      **Seen:**
      ```
      [agent] PASS (sandbox copy, own empty shell): `1`, `CLAUDE.md:1`, `.claude/skills/delegated-work/SKILL.md:1`.
      ```

- [x] **C2. The skill tells the orchestrator to put the ticket id first in the launch description.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && grep -c "puts the work ticket's id first in its" .claude/skills/delegated-work/SKILL.md
      ```
      Pass: `1`.
      Fail: `0`.

      **Seen:**
      ```
      [agent] PASS (sandbox copy, own empty shell): `1`.
      ```

---

## Known limits

- Accepted limit (SIMP-D1-202 F1): Review Minor 1: the review-role rules (exact size, refused on S) apply only to the brain's code-reviewer and rechecker; a project review role generated with sizes (e.g. <p>--review-m) follows the fallback rule and would launch on an S ticket — A project's own review role with sizes is checked like an implementer (fallback to the nearest size), not refused on S tickets; no project has such a role today.
- No ticket on this machine is size S, so the S cases (a reviewer or the rechecker refused on S; a project role with only -m/-l using -m on S) are covered by tests/test_agent_guard.py only, not by a step here.
- B3's exact wording of the session's reply is the agent's; the refusal sentence it quotes is the guard's.
- Not tested on Windows or macOS: the read-only database open (`file:…?mode=ro`) on those systems.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `<user>` on PATH for this terminal window |
| `python -m pytest tests/test_agent_guard.py` | The guard's tests; no spend |
| `python -c "… agent_guard.decide_launch …"` | The guard's decision for one launch; reads ticket databases read-only, writes nothing |
| `printf '{…}' \| python src/utils/agent_skills/agent_guard.py` | Runs the real hook on one launch; writes one row to hooks.db |
| `<user> agents --session … --refused` | The refused launches of one session; read-only |
| `grep -c …` | Counts a line in a doc; read-only |

Nothing here writes anything unless a step says so (B1 writes one launch-log row). No step spends money.
