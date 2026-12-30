# HERMES-GAPS.md: Hermes runtime differences vs Claude Code

On `develop`, Hermes Agent shares the same brain repo, `.claude/agents/` role sources (via
`simplex agents sync`), tickets, memory, and conversation history with Claude Code and Antigravity
CLI. This file lists only the **actual remaining differences** in the Hermes runtime after
integration. How Hermes is wired and checked is in [hermes-setup.md](hermes-setup.md).

## Architectural & runtime differences (accepted)

- **User-global `~/.hermes/config.yaml` wiring vs repo-local settings.** Claude Code
  (`.claude/settings.json`) and Antigravity CLI (`.agents/hooks.json`) register hooks inside the
  repository itself. Hermes registers hooks, plugin links, widget links, and
  `skills.trusted_project_dirs` in user-global `$HERMES_HOME` (`~/.hermes/config.yaml`), so one
  Hermes installation points at one `simplex_mind` checkout at a time via
  `scripts/hermes_setup.py --apply`.
- **No hook-to-shell environment channel.** Claude Code's `SessionStart` hook exports
  `SIMPLEX_PROJECT` into the agent's shell; Hermes has no equivalent hook-to-shell channel. Instead,
  each Hermes session keeps its own project in `database/hooks.db` (`hermes_project`, keyed by
  `HERMES_SESSION_ID`, `SIMP-D1-260`): new sessions start with no project,
  `simplex project use <name>` inside a session switches only that session, compacted/branched/reset
  sessions copy their parent's project, and delegated children follow their parent live. The shared
  `active_project` setting in `database/config.json` and the git branch never set a Hermes
  session's project.
- **Compaction mid-turn edge case.** Hermes assigns a new session id mid-turn on compaction without
  firing a dedicated compaction hook. The first hook adapter that sees the new id copies the
  parent's project (`write_file`, `patch`, `terminal`, and `delegate_task` run `pre_tool_call` first,
  whereas an unhooked tool like `read_file` runs before `project_relay` can see the new id once,
  accepted under `SIMP-M-D1-300`). If Hermes's `state.db` is unreadable at that moment, the session
  falls back to no project until `simplex project use`.
- **Starting `hermes` inside a Claude Code shell.** A `hermes` process launched inside a Claude
  Code terminal inherits `CLAUDE_PID`, which makes `simplex project use` write the Claude tab
  record while Hermes hooks follow `HERMES_SESSION_ID`. Always launch `hermes` from a plain
  terminal.
- **Project `subagent_stop` hooks observe only.** Hermes fires `subagent_stop` but ignores block
  responses from it; any block message is queued as a marker for the next prompt (`SIMP-D1-248`),
  and only the child's role reaches the hook command.
- **Project hooks stop at 25 seconds.** Hermes enforces a 30-second hook limit, so `project_relay`
  caps each command at 25 s (`RELAY_BUDGET_S`) and prints a marker if cut short. Claude Code allows
  `stop` hooks up to 175 s.
- **Verify/Stop hook timing.** Hermes's `pre_verify` (which runs `verify_gate` and a project's
  `stop` hooks) fires only on turns that edited files; Claude Code's `Stop` fires every turn.
  `ingest_adapter.py` and `doctor_stop_adapter.py` run on `on_session_end`, queuing `[doctor: ...]`
  for the next prompt instead of printing it immediately.
- **No live context token count in bridge transcripts.** `protocol_gate`'s `clear_context_tokens`
  check reads live token totals from Claude Code transcripts; the lightweight turn transcript the
  Hermes bridge writes carries text turns only, so that demand never fires under Hermes. Watch
  context usage in the Hermes TUI bar instead.
- **Per-subagent cost breakdown.**
  - `simplex distill`, `simplex bench`, and `simplex memory eval judge` now support configurable
    headless CLI backends (`--backend auto|claude|agy|hermes|codex`, `SIMP-D1-331`), and
    `simplex office` watches Claude Code, Antigravity CLI, and Hermes `state.db` subagents
    (`SIMP-D1-332`).
  - `simplex cost` still reports Hermes token usage per session and model (from Hermes `state.db`'s
    `session_model_usage`), rather than breaking down cost per delegated subagent. `simplex agents`
    still lists every Hermes `delegate_task` launch.
- **Project `.mcp.json` servers vs Hermes's `config.yaml`.** `simplex project use <name>` generates
  project roles in `.hermes/agents/<proj>--*.md` and skills in `.hermes/skills/<proj>--*/`, and
  writes MCP server definitions to `.mcp.json` (for Claude Code). Hermes reads its own MCP servers
  from `~/.hermes/config.yaml` (`mcp_servers:`), so project MCP servers are not auto-wired into
  Hermes config.

## Guard and tool-surface differences

- **What `private_data_guard` sees on Hermes (`SIMP-D1-271`).** The adapter guards Hermes tools
  that take local paths in known fields (`wiring.PRIVATE_TOOLS`: `terminal`, `process_manage`,
  `execute_code`, `browser_exec`, `browser_cdp`, `read_file`, `write_file`, `patch`,
  `search_files`, `vision_analyze`, `video_analyze`, `image_generate`, `video_generate`,
  `delegate_task`, `text_to_speech`, `cronjob_manage`, `desktop_project`, `desktop_preview`). Tools
  without inspectable local paths (`mcp__*` tools, `computer_use`, `read_terminal`,
  `read_window_below`, `manage_connections`) or deferred `delegate_task` / cron prompt text are
  not blocked up front (a delegated child's own tool calls are guarded).
- **Ancestor searches above a private folder (`SIMP-D1-271`).** A `search_files` call on a parent
  folder passes because ripgrep skips gitignored folders, though Hermes's fallback search over
  ignored files may surface up to five matching file names with match counts (names only, not
  contents).
- **Parallel `pre_tool_call` adapters (`SIMP-D1-271`).** Hermes runs every matching `pre_tool_call`
  entry and surfaces the first block. If `private_data_guard` blocks a call, later adapters on
  the same event (`ticket_gate`, `delegate_adapter`, `project_relay`) still execute for that call.
- **Rule guard limits (`SIMP-D1-271`).**
  - Matches rule-covered pushes/commands against the wired checkout root only.
  - Tool calls invoked from inside `execute_code` carry no `session_id` and pass through.
  - In-session compaction keeps the same `session_id` without firing a new `SessionStart`, so
    earlier rule reads stay recorded in `hooks.db` across compaction.
- **Ticket gate blocks once instead of warning.** Because Hermes `pre_tool_call` cannot warn
  without blocking, the first file edit in a session with no ticket touched is blocked with the
  demand; retrying after creating/updating a ticket succeeds.
- **`rm_guard` does not run on Hermes.** Hermes's `pre_tool_call` blocks destructive patterns
  before approval prompts, and its approval flow does not stall delegated subagents the way
  Claude Code's bypass-mode `rm` prompt does (`wiring.DEVELOP_HOOKS`).
- **Subagents inherit all parent tools.** Hermes gives delegated children the parent's toolset
  (`.hermes/agents/*.md` omits `tools:` frontmatter). For read-only report roles (brain and
  `<project>--*` whose canonical `.claude/agents/<role>.md` lists `Write` without `Edit`),
  `write_boundary_adapter.py` enforces `.work/`-only `write_file` and `patch` calls via
  `agent_guard.decide_write`; `terminal`/`execute_code` writes still rely on role instructions.
- **Agent guard checks split between Hermes and Claude Code.** `delegate_adapter.py` enforces role
  existence, ticket sizes (`S`/`M`/`L`), `fast:` marks on prototypers, rule 420 reads, and launch
  logging (`simplex agents`), and blocks another project's `<other>--` roles.
  `write_boundary_adapter.py` enforces `.work/`-only `write_file` and `patch` calls for read-only
  report roles (brain and `<project>--*`). `terminal`/`execute_code` writes, `Skill`, and Claude
  Code's report-filename (`report*`/`summary*`...) restrictions have no Hermes twin.
- **`AGENTS.md` size in context.** Hermes loads one instruction file (`AGENTS.md`) and truncates at
  `context_file_max_chars`; `scripts/hermes_setup.py --apply` sets `100000` so the full file fits
  instead of truncating silently.

## Testing quirk inside a Hermes shell

- **Prefix `pytest` with `TMPDIR=/tmp` when running from inside Hermes.** Hermes sets `TMPDIR` to
  `~/.hermes/cache/scratch` (on the user's home filesystem). Tests that assume temp files sit on a
  separate filesystem or outside `$HOME` (such as `dashboard/server/tests/test_captures.py` trash
  and mount-point checks) should be run with `TMPDIR=/tmp`:
  ```bash
  TMPDIR=/tmp venv/bin/pytest -n auto -rs
  ```
