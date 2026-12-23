# 510 Conversation history: search, read, stats, purge

Rule file 510 of the index in AGENTS.md / CLAUDE.md. Read it whole before the work it covers.

- **Hard rule:** after `/clear`, when the user refers to anything from a past conversation, the first
  action is `conversation_read.py --action list-sessions --limit 10`. Never say "I have no prior
  context". The history is current: the Stop hook ingests after every reply, a cron job every 5
  minutes as a safety net.
- Transcripts are stored whole, tool calls and their results included as short rows, so "what command
  ran" and "what did it return" are answerable.

## Find and read

```bash
python3 src/utils/agent_skills/conversation/conversation_read.py --action search --query "..."   # --kind tool_use: commands and paths; --kind tool_result: outputs
python3 src/utils/agent_skills/conversation/conversation_read.py --action list-sessions --limit 10
python3 src/utils/agent_skills/conversation/conversation_read.py --action list-sessions --query "campfire smoke"   # sessions ranked by keyword coverage
python3 src/utils/agent_skills/conversation/conversation_read.py --action get-session --session-id <UUID>   # header, keywords, summary, outline of the user's prompts
python3 src/utils/agent_skills/conversation/conversation_read.py --action get-session --session-id <UUID> --query "..." --context 2   # only the windows around matches
python3 src/utils/agent_skills/conversation/conversation_read.py --action get-session --session-id <UUID> --around <uuid-prefix>   # one window (--before / --after)
python3 src/utils/agent_skills/conversation/conversation_read.py --action get-session --session-id <UUID> --full   # everything; long messages cut head and tail
```

- Read a session in windows, not whole. A session's prose summary exists only once it was distilled
  (`simplex distill`, manual, rule 320).

## Tokens

```bash
python3 src/utils/agent_skills/conversation/conversation_read.py --action stats   # lifetime and per-month token totals
simplex cost [--session <ID> | --ticket <ID>]                                         # tokens per session, per agent, per ticket
```

- Token figures outlive CLI transcript cleanup. Each API response counts once.
- Subagents count under their parent session, with their agent type and ticket; their messages are
  not stored. `stats` shows them as `Of it, subagents:`.
- On a machine updated from before this count existed, run `simplex history ingest --force` once;
  until then `simplex cost` refuses and says so.

## Ingest and purge

```bash
python3 src/utils/agent_skills/conversation/conversation_ingest.py   # by hand; reads ~/.gemini/antigravity{,-cli,-ide}/brain/, ~/.claude/projects/*/, and ~/.hermes/state.db for every registered project
python3 src/utils/agent_skills/conversation/conversation_purge.py --older-than 90 --dry-run   # preview; --yes deletes; token figures are kept by default
```

- A forced ingest re-reads every transcript still on disk, so a purged session comes back unless its
  JSONL file was deleted first (PRIVACY.md).
- Take a backup (`simplex backup`) before any purge: without one a purge cannot be undone.
- Antigravity (2.0, CLI, and IDE), Claude Code, and Hermes Agent transcripts are ingested (SIMP-D2-275, SIMP-D1-319, SIMP-D4-016). What a session in another agent decides reaches memory.db
  and tickets only by being written there.
