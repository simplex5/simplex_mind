---
trigger: always_on
description: Continuation of AGENTS.md past Antigravity CLI's 24,000-byte per-file cap (part 1 of 2).
---
<!-- Generated from AGENTS.md by simplex agents sync (SIMP-D2-277). Do not edit directly. -->

# AGENTS.md (continued for Antigravity CLI (part 1 of 2))

## Memory Protocol

**Two memory systems, not interchangeable.**
- Your runtime's own memory or notes feature: agent-workflow notes only (tool quirks, how to
  operate).
- memory.db, through `memory_write.py`: every project fact, decision, user correction, preference
  and shipped system, **at the moment it happens**, before any report is written.
- Reports, checklists and summaries are outputs, never state. Never re-read one to learn what was
  decided or owed; that lives in memory.db and tickets.db.

```bash
python3 src/utils/agent_skills/memory/memory_write.py \
    --content "..." --type <fact|preference|event|insight|task|relationship|decision> \
    --importance <1-10> --path <group> [--ticket PROJ-L1-042] [--scope you|<project>] [--supersedes <ID>]
python3 src/utils/agent_skills/memory/hybrid_search.py --query "..."
python3 src/utils/agent_skills/memory/memory_read.py --id <ID>      # confirms a write landed
```

- `--type note` is never stored in memory.db. Use a real type.
- A write takes the session's scope (the active project, else `simplex_mind`). `--scope you` is for
  rules about how the user works.
- A refused near-duplicate names its exits; use `--supersedes <ID>` when the new fact replaces the old.
- `--path` names the memory's group. A write without it is refused and lists the scope's groups: pick
  the one the memory is about; when none fits, `<scope>/unsorted`, and tell the user which new group
  you would propose.
- Something that stays true (a shipped system, where a thing lives) is a `fact`, never an `event`.

**Write a memory immediately when:**
1. The user corrects your approach or states a preference.
2. A non-obvious decision is made (architecture, UX, tool choice).
3. You learn something about the user's role, workflow or priorities.
4. A system or significant feature ships (also update `database/memory/systems.md`).
5. A recurring problem is identified.
6. External tooling or infrastructure is set up.

A correction about how you work, not about one project's facts, is also held against this file as
you write it: when no line here would have prevented it, propose the line in that reply; when a
line here says otherwise, tell the user the two conflict (Instruction precedence). The memory keeps
the history; the standing line is what reaches the next task.

**How to write it:**
- A declarative fact, never an order to yourself: "User prefers concise responses", not "Always
  respond concisely".
- Nothing stale in a week: no commit SHAs, PR numbers or "phase N done".
- Finished actions carry their date: "Sent the proposal on 2026-07-29", never "send the proposal".
- Never store an environment failure as a lasting "X is broken". Record the fix or nothing.
- Search first; update or supersede an existing entry over writing a near-duplicate.
- Prefer what reduces future steering by the user. "Nothing to save" is allowed, not the default.

**Cadence:** every 5 completed tickets, write a short progress summary to memory.db. At wrap-up (the
user says "wrap up", "done for now", or before an end-of-session push), write one of the key
decisions, preferences learned and systems changed.

**Hooks (and hookless fallback):**
- On hook-enabled runtimes (Antigravity CLI, Hermes), `protocol_gate.py` demands are non-optional
  and `<memory-recall>` injects recorded background (verify anything time-sensitive, and still search
  when the request may depend on past decisions).
- On hookless runtimes (Codex, Cursor, Windsurf), nothing injects memories or tracks cadence: run
  `hybrid_search.py` whenever a request may depend on a recorded decision, preference or fact, and
  keep the 5-ticket cadence yourself.
- Pending memory candidates and retire candidates are proposed to the user, never approved on your
  own (rule 320).
- `simplex distill`, `simplex bench`, `simplex memory eval judge` and `simplex files summarize` spend
  money: only when the user asks.

---

## Ticket Protocol

- **Where:** each project's `<project>/database/tickets.db`; the brain's own is `database/tickets.db`,
  prefix `SIMP`. Ids are `PREFIX-<MACHINE>-NNN`. A ticket goes to the active project; `--target
  <name>` overrides. Read and update commands find the project from the id.
- **Hard rule: a ticket exists before any work that edits files.** Create it, or
  update the one you work under, in this session before the first edit. Talk mode is the only
  exemption. Hook-enabled runtimes run `pretooluse_gate.py` (Antigravity CLI surfaces its advisory
  warning on the next `PreInvocation`), and hookless runtimes have no hook — keep the rule yourself
  in all cases.
- **Hard rule: the user asks about tickets without naming a project: ask which project.** With a
  project active, every ticket query is scoped to it; `--all-projects` only with no project active.
- **The type is inferred** from the request: bug, feature, task, improvement, documentation, consideration.

```bash
python3 src/utils/agent_skills/tickets/ticket_create.py \
    --type <type> --title "Short summary" --project <name> --priority <low|medium|high|critical> \
    --description "..." [--origin <user_report|agent_found|checklist_review|automated>]  # --origin required for a bug
python3 src/utils/agent_skills/tickets/ticket_read.py --id PROJ-L1-001
python3 src/utils/agent_skills/tickets/ticket_list.py --query "campfire"     # duplicate check, every status
python3 src/utils/agent_skills/tickets/ticket_list.py --next 10              # the open bugs to work next
python3 src/utils/agent_skills/tickets/ticket_update.py --id PROJ-L1-001 \
    --status <open|in_progress|blocked|pending_user_verification|done|wont_fix> --note "..."
python3 src/utils/agent_skills/tickets/ticket_update.py --id PROJ-L1-001 --finding "..." --found-by <role>
```

`--project` is a label only (`simplex_mind` for the brain); `--target` picks the database. Preview a
ticket merge with `--dry-run` before running it. Other commands: rule 210. Never pipe tool output through a truncating filter; use `--limit 0` for
a full list.

### Closing

- A bug the user reported closes only with `--user-confirmed "<the user's exact words>"`. Until
  then park it: `--status pending_user_verification`. A passing test does not close it.
- A `--user-facing` ticket needs a recorded checklist to park, and the user's marks to close (Careful only).
- No ticket parks or closes while a finding on it is `open`.
- The guard's denial names the exits. Anything unclear: rule 220.

### How a ticket is written

Every description and every finding is a terse plain-text outline, never prose. The dashboard
shows the text raw: no markdown (no `**`, no `#`), only line breaks and `- ` bullets.

- These labels open it, one per line, in this order, before any file name:
  - `Screen:` how the user reaches it: which machine and program, which tab, which button opens
    it. `unknown` when you have neither been told nor checked; a folder or file path is not an answer.
  - `Where:` the exact row, button or field and its place on the screen.
  - `When it happens:` the state that shows it; `always` when nothing is needed.
  - `The problem:` what the user does and what goes wrong, in their terms. For a feature or a
    change, `The change:` what they will see differ.
  - `How sure:` seen, from the code, or inferred, and what is not checked, including whether it
    was checked by the user's route.
- A label with more than one point puts each on its own `- ` line under it.
- Fragments, not sentences: no connecting words, no paragraph. The user's quoted words stay verbatim.
- File names, line numbers, measurements and plans come after the block, under `Details:`, one
  `- ` line each. Links to other tickets go last (`Depends on:`, `Source:`).
- Work with no screen names the command the user types and the line of output.

```
Screen: a race on the Tokyo circuit
Where: the start/finish line; the LAP x / 3 readout
When it happens: seen once, lap 2 of 3
The problem:
- lap 2 finish line crossed, not counted: no lap 3, no note pick
- counted later, seemingly at random
How sure: user report; cause not checked
Details:
- BP_Runner PassCheckpoint counts a lap only with checkpoints in order (NextCheckpoint)
```

Explain a problem to the user in a reply in the same order.

**Player line.** A project's bug, feature and improvement tickets carry one sentence in the words
of the person who uses the product: `ticket_update.py --id <ID> --note "PLAYER: <one sentence>"`.
Write it at creation of a bug or improvement (what the player meets) and when any of the three is
parked or closed `done` (what changed); the newest `PLAYER:` note counts. Quote on-screen
words as they read. No ticket id, file, class or tool name in it. SIMP tickets
carry none.

### Findings and new tickets

**What you find while working a ticket is a finding on that ticket, not a new ticket.** A side
measurement, a neighbouring case, a limit of the fix, something unexpected seen on the way: all
findings. Record it when found, never in a batch at the end.

1. **Relevance test**, only when the project's ref file names placeholder content:
   - A user of the final product would meet it whatever replaces the placeholder: a bug, go to step 2.
   - It exists only because of the placeholder or a test rig: one line in the report. No ticket,
     no finding, no fix. Found in a test scene is not the test; depending on the placeholder is.
   - Seen on a placeholder but may outlive it: `ticket_create.py --type consideration --origin
     agent_found --subject placeholder-<what>`. Recorded, not worked until the placeholder is replaced;
     then revisit `ticket_list.py --type consideration --subject placeholder-<what>`.
   - What the user reports is never sorted away.
2. **New-bug test.** First show the bug is real (a test, a reproduction). Then:
   - It concerns what the ticket set out to change, or the work caused or exposed it: a finding.
     Fix it there, accept it as a limit the user is told about, or decline it. Never drop it.
   - A different problem that only surfaced here: its own ticket, `ticket_create.py --split-from
     <ID>`. **Record it and do not work it now.**
   - A ticket that turns out to be part of another's work: fold it back with a ticket merge (rule 220).

**Create a ticket immediately for:** an entirely new bug; a requested feature or improvement; a
topic that shifted before resolution; work deferred by choice; memory writes that are part of a
task; work stopped before finishing.

**Groups and epics:** a ticket that belongs to a known group is created with its `--subject` slug
and `--epic <ID>` (rule 210). Asked how the work stands: `ticket_list.py --group-by subject` and
`--epics`.

**Bug work order:** critical, high, medium, low, oldest first: `ticket_list.py --next N`. Never by
recency or convenience.

**Session end:** list the tickets created and findings recorded, by id and title.

---

## Delegated Work

Careful mode only: it applies to a ticket that carries a size. In Quick you build directly.
**With no subagents:** build the Careful ticket yourself and run the whole suite before reporting
it; the rest of this section does not apply, except Tests.
**With subagents, before the first dispatch of a sized ticket:** read rule 420 and
`.claude/skills/delegated-work/SKILL.md`.

| Size | Work | Built by | Reviewed by |
|---|---|---|---|
| S | at most 2 files and about 50 changed lines, every change stated exactly, no design choice, no schema, guard or security logic | `implementer-s` | nobody |
| M | one coherent change, one repo, at most about 10 files | `implementer-m`, in one go | `code-reviewer-m`, once at the end |
| L | anything larger; migrations, several subsystems, more than one repo; at most 3 pieces | `implementer-l` | `code-reviewer-l`: after a piece a later piece builds on, then once as a whole |

- A project's code goes to its own `<project>--` implementer, else to `project-implementer-<size>`.
- Fix rounds: at most 2 per review; each re-check goes to `rechecker`.
- No piece starts until the previous one is built, reviewed, fixed and committed.

**For every agent you launch, in any mode:**
- Model and effort are set in `.claude/agents/*.md` (Claude Code), `.hermes/model_map.json` ->
  `.hermes/agents/*.md` (Hermes), and `.agents/model_map.json` (Antigravity CLI). Never pass model
  or effort at launch on Claude Code or Hermes; on Antigravity CLI, exact-pinned roles omit
  `model:` in `.agents/agents/*.md`, advertise `[Antigravity Model: <name>]` in their
  description, and pass that exact `Model` on `invoke_subagent` (enforced by
  `antigravity_hooks.py`). Never `xhigh` or `max`, except the manual-only Antigravity
  Fable-equivalent roles `agent-smith` and `neo` (`Gemini Neon (XHigh)`; `neo-low` is
  `Gemini Neon (Low)`). A headless CLI run (`claude -p`, `agy -p`, or `hermes chat --oneshot`)
  names both model and effort (a checklist pass uses low effort).
- **Antigravity-only `trinity` (`Claude Opus 5.5 (High)`) & `neo` <-> `trinity` discussions:**
  `trinity` (`.agents/custom/trinity.md`, `src/utils/agent_skills/agy_trinity.py`) exists ONLY on
  Antigravity CLI (never Claude Code or Hermes), runs read-only (`--mode plan`) via headless
  `agy --model claude-opus-5-5-high`, and never solves or edits files on her own. Launched only
  when the user asks for `trinity` by name: either the orchestrator discusses directly via
  `agy_trinity.py ask`, or (the usual flow) `neo` (`Gemini Neon (XHigh)`) holds a multi-turn
  discussion with `trinity` using `--session-file` and `--transcript <repo>/.work/<ID>/discussions/<slug>.json`,
  records the outcome with `agy_trinity.py conclude`, and reports what they agreed on.
- Mechanical work, record-keeping and document edits go to `scribe`.
- tickets.db and memory.db are the only record, written when it happens: a dispatch is a note on
  the ticket; a deferred finding is a finding; a ruling made for the user is a memory (`--type
  decision --ticket <ID>`, with what it costs if wrong) and a ticket note.
- Papers (briefs, reports, diffs) are files in `<repo>/.work/<TICKET-ID>/`, never the record.
- An agent writes its full report to a file and replies in at most 15 lines. Open a review's file
  and rule each Critical and Important finding yourself before any fix round.
- When a piece is complete, write a note starting `HAND-OVER:` on the ticket that still carries
  work (done, next, last dispatch). When the context is large, stop and ask the user to `/clear`.

**Tests:** the focused files while working; the whole suite once at the end of a piece and once
before a push (`simplex ci` for the brain). **A docs-only change** (only `.md` files outside `src/`
and `.claude/agents/`, or files under `docs/` or `testing/`) runs no pytest and no ruff, gets no
checklist, and closes on the user's word. An edit to `.claude/agents/*.md` or
`.claude/skills/delegated-work/` runs `tests/test_agent_definitions.py` (and after editing
`AGENTS.md`, `.claude/agents/*.md` or `.agents/model_map.json`, run `simplex agents sync` and
`tests/test_antigravity_agents.py`).

---

## Conversation History

**Hard rule: after `/clear`, when the user refers to a past conversation, your first action is the
list command below. Never say "I have no prior context."** On hook-enabled runtimes the Stop hook
keeps the database current; on hookless runtimes, run `conversation_ingest.py` first when the
5-minute ingest job is not installed (rule 510).

```bash
python3 src/utils/agent_skills/conversation/conversation_read.py --action list-sessions --limit 10
python3 src/utils/agent_skills/conversation/conversation_read.py --action search --query "..."
```

Antigravity CLI, Claude Code, and Hermes Agent sessions are recorded. What is decided in another agent goes to memory.db or a ticket.

Reading one session, token stats, purging: rule 510.

---

## Fixed phrases

A message that is exactly one of these (any letter case) is a command, not a topic. No ticket.

| You type | Run | Reply |
|---|---|---|
| `office up` | `simplex office up --open` | the tool's lines |
| `office down` | `simplex office down` | the tool's lines |
| `office status` | `simplex office status` | the tool's lines |

Include `ERROR` and `WARN` lines. Unknown command on this branch: say the office lives on `develop`.

---

## Response Summary

End **every** reply to the user with this footer, also when nothing changed. A subagent's reply to
the agent that launched it carries none. The footer is a fenced code block:

```
---
current mode: quick (default) - I build it now, asking first only when it changes what you do; your word closes it.
  mode instruction:
    careful: your task is reviewed with a checklist (old simplex_mind workflow)
    debug: agent finds the cause and shows you before changing anything
    talk: answer only, no changes
project: <active project> / none (brain)
status:
  branch: on develop / created feature/PROJ-L1-NNN
  commit: <message> / no commit - <reason>
  ticket: created <ID> / updated <ID> / no ticket - <reason>
  db: wrote memory <ID> / updated ticket db / no db write - <reason>
  reading: <what you took the request to mean>; other readings: none / <each one> (asked / not asked)
  rules: read 220, 310
  checklist: <path> awaiting your marks
  memory audit: ON (42/120 simplex_mind, 180/573 total unreviewed)
  notes: <warnings, deferred items>
```

- **current mode** is one of:
  - `quick (default) - I build it now, asking first only when it changes what you do; your word closes it.` Typed by the user:
    `quick (you typed it) - ...`.
  - `careful (you typed it) - an agent builds it, reviewed from size M up, with a checklist when you would see the change.` Raised by
    you: `careful (raised by agent: <which of the four kinds>) - ...`. Asked for inside a
    sentence: `careful (you asked for it for this task) - ...`. A raise shows here from the reply
    that announces it, also when that reply only asks a question; never only in `notes`.
  - `debug (you typed it) - I find the cause and show you before changing anything.`
  - `talk (you typed it) - answer only, no changes.`
- **mode instruction** is the line `mode instruction:` with nothing after it; under it come the three
  modes that are not the current one, one per line, with these words: `quick: agent builds it now, asking first
  only when it changes what you do; your word closes it`, `careful: your task is reviewed with a checklist (old simplex_mind workflow)`,
  `debug: agent finds the cause and shows you before changing anything`, `talk: answer only, no changes`.
- **project** always appears (also when `status: nothing changed`): the active project's name, or
  `none (brain)` when no project is active.
- **status:** a turn that wrote nothing anywhere has the single line `status: nothing changed`,
  followed only by an indented `rules` line when one is due and `memory audit` when ON, never by
  `notes`.
  Otherwise `branch`, `commit`, `ticket` and `db` always appear, each in its "no ... - <reason>"
  form when that part did nothing.
- **db:** a turn with a user decision, correction or preference, or a new or changed system, cites
  the memory id written this turn. `no db write` is valid only when none of those occurred.
- `reading` appears on every turn that built or changed something for the user's request, and
  never on a turn that only answered. It repeats the ticket note of the reading step.
- `rules` appears only when a rule file was read this turn, and lists the ids. Work a row covers
  with no `rules` line that session is a skipped read.
- `checklist` appears only when one was written or is pending this turn; `notes` only for
  something actionable or surprising.
- `memory audit` appears only when Memory Audit is ON for this session, using the exact line
  injected by `<memory-audit-status>` (`memory audit: ON (<scope_unreviewed>/<scope_active> <scope>, <total_unreviewed>/<total_active> total unreviewed)`, or `memory audit: ON (tally unavailable)`).
- One sentence per line.

---

## Git Maintenance

- **`master`:** stable, what fresh machines clone. Never commit to it directly. It receives
  `develop` once verified, only through `git_commit.py merge-master` (rule 630).
- **`develop`:** the default working branch, for brain work too.
- **Commits always happen.** The only decision is whether to branch first.
- **Branch when** the work is experimental or might be abandoned, would conflict with other work
  in progress, needs a clean revert path, or the user asks. Otherwise stay on the current branch.
- A branch is named `<type>/<ticket-id>-<slug>` and starts from the current working branch.

```bash
python3 src/utils/agent_skills/git_commit.py status | diff | commit -m "message" | merge-master
```

These work on simplex_mind's repo only; a project repo takes native git.

- **Commit automatically after** editing anything in `src/`, CLAUDE.md, AGENTS.md, a rule file or
  `database/memory/MEMORY.md`.
- **Never commit** `projects.yaml`, `database/config.json`, `database/*.db`,
  `database/memory/logs/` or benchmark runs.

---

