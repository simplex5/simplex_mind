# 510 Conversation history

Rule file 510 of the index in CLAUDE.md. Read it whole before the work it covers.

**Hard rule: After `/clear`, if the user references anything from a past conversation, your FIRST action is to run `conversation_read.py --action list-sessions --limit 10`. Never say "I have no prior context." The Stop hook keeps the DB fresh after every response — trust it and query.**

**Ingest** (runs automatically via two mechanisms):
- **Stop hook** (`.claude/settings.json`): runs after every Claude response, ~0 lag.
- **Cron** (every 5 min): safety net for crashes or missed hooks.

```bash
python3 src/utils/agent_skills/conversation/conversation_ingest.py
```
Scans JSONL files from `~/.claude/projects/*/` for all registered projects.

**Search past conversations:**
```bash
python3 src/utils/agent_skills/conversation/conversation_read.py \
    --action search --query "..."            # add --kind tool_use to find commands/paths, --kind tool_result for outputs
```
Tool calls and results are stored as compact rows (SIMP-D2-073), so "what command ran" and
"what did it return" are answerable from history, not only what was said.

**List recent sessions:**
```bash
python3 src/utils/agent_skills/conversation/conversation_read.py \
    --action list-sessions --limit 10
```

**Read a session without reading all of it (SIMP-D2-043):**
```bash
python3 src/utils/agent_skills/conversation/conversation_read.py \
    --action get-session --session-id <UUID>                       # header + keywords + summary + outline of user prompts
python3 src/utils/agent_skills/conversation/conversation_read.py \
    --action get-session --session-id <UUID> --query "..." --context 2   # only the windows around matching messages
python3 src/utils/agent_skills/conversation/conversation_read.py \
    --action get-session --session-id <UUID> --around <uuid-prefix>      # one window (--before/--after)
python3 src/utils/agent_skills/conversation/conversation_read.py \
    --action get-session --session-id <UUID> --full                # everything, long messages head+tail truncated
python3 src/utils/agent_skills/conversation/conversation_read.py \
    --action list-sessions --query "campfire smoke"                # sessions ranked by keyword coverage
```
Every session carries a stored header (first prompt, tickets touched, files edited) and a
keyword list built at ingest; a prose summary appears once the session has been distilled
(`simplex distill`, manual — see Memory Protocol). Transcripts are always stored whole.

**Stats:**
```bash
python3 src/utils/agent_skills/conversation/conversation_read.py --action stats
```

Ingestion also captures per-response API token usage into the `message_usage` table
(input/output/cache counts — including tool-call-only responses), so token accounting
survives Claude Code's ~30-day transcript cleanup. Lifetime totals + per-month breakdown
are included in `--action stats`. Each API response is counted once: a response is written as
several transcript records, and the repeats are stored flagged, never deleted (SIMP-D1-079).
Subagent transcripts are ingested for their usage under the parent session, with the agent
type and the ticket their brief names; their messages are not stored. `--action stats` shows
`Files ingested: N session transcripts, M subagent transcripts`, the subagents' share
(`Of it, subagents:`) and a `Not counted:` line for the repeats; `simplex cost` shows tokens
per session, per agent and per ticket. On a machine updated from before this measure, run
`simplex history ingest --force` once so the figures of its on-disk transcripts are exact;
until its first ingest after the update `simplex cost` refuses and says so.
A forced ingest re-reads every transcript still on disk, so a session removed with
`simplex history purge` comes back unless its JSONL file was deleted first (PRIVACY.md).

**Delete stored transcripts** (retention — see `PRIVACY.md`):
```bash
python3 src/utils/agent_skills/conversation/conversation_purge.py \
    --older-than 90 --dry-run    # preview; --yes to delete; message_usage preserved by default
```
