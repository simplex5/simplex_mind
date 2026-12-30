# System Inventory

> Registry of significant features and systems across all projects.
> Update when creating, removing, or significantly changing a system.

---

## Active Systems

### simplex_mind brain (prefix SIMP)
**Conversation history preservation** (`src/utils/agent_skills/conversation/`): Stop/session-end hook +
5-min cron ingest Claude Code JSONL transcripts, Antigravity CLI transcripts, and (when Hermes `state.db` exists, via `hermes_ingest.py` + `hermes_cli.py`, `--source claude|hermes|all`) Hermes Agent sessions (read-only, per-session watermarks, `session_model_usage`) into `database/conversation_history.db`
(sessions/messages/FTS) before the ~30-day transcript cleanup deletes them. Incremental via
per-file byte offsets; dedup by message uuid. **Token accounting (SIMP-040):** `message_usage`
table captures per-response API token counts (input/output/cache write/cache read, model) for
every assistant response — including tool-call-only responses that carry usage but no text and
never reach `messages`. Backfilled 2026-07-15 (6,893 responses, 1.37B tokens, coverage from
2026-06-03; older usage unrecoverable — source files already cleaned).
Since 2026-10-13 (SIMP-D1-079) totals count each API response once; the figures above were taken
when every transcript record was counted, which counted most main-session responses about twice.
Totals + per-month
breakdown in `conversation_read.py --action stats`. Caveat: default source dirs derive from
`projects.yaml` paths; sessions launched from unregistered subdirs (e.g. a subfolder of a project)
need `--scan-all`. **Windows (SIMP-D1-052,
SIMP-D2-002):** framework runs on native Windows + Git Bash; transcript dirs are discovered by
matching the first JSONL `cwd` field (Windows slug encoding is undocumented; scans up to 200 lines,
newest files first, and a folder with transcripts but no cwd is reported as a `WARN:` in the ingest
log instead of dropped silently — SIMP-L3-016), hooks auto-select the venv's interpreter, else `py`
vs `python3`, via uname (the Windows venv arm since SIMP-L3-050), settings.json forces PYTHONUTF8=1 (cp1252 mojibake fix).
`scripts/setup_windows_tasks.ps1` registers Task Scheduler mirrors of the cron jobs
(SimplexMind-Ingest 5-min safety net, SimplexMind-MemorySweep Sun 4:30am; venv pythonw, per-user); it
unregisters the task of a retired job, SimplexMind-Autotune. Onboarding: `scripts/bootstrap.sh` in Git Bash (SETUP.md "Initialize", SETUP-WINDOWS.md).

**Recall eval** (`memory/recall_eval.py`, `simplex memory eval`, SIMP-D1-155, 2026-10-23;
extended SIMP-D1-161/165/168/171): measures whether a recall system shows memories relevant to the
user's real messages. `sample` freezes a stratified sample of real messages from
conversation_history.db; `pool` runs every recall system (old, today, each tree variant, several
tree copies with `--tree-db NAME=PATH`, e.g. the addressed tree from `simplex memory tree address`)
on memory.db copies and pools what they show with a plain search; `judge` (spends money, one
configured headless CLI call via `headless_llm.py` (`--backend auto|claude|agy|hermes|codex`) per message, `--budget-usd` and `--per-call-usd` caps, resumable) rates each
pooled memory blind; `report` writes metrics with bootstrap intervals, an overall 0-100 ranking, a
verdict, every judge side by side, and a self-contained page. Its results chose live recall: V3 at
floor 0.55 (SIMP-D1-172), then V6 (SIMP-D1-173). Output in `database/memory/eval/` (gitignored).

**Memory retire sweep** (`memory/memory_sweep.py` + `memory/memory_restore.py`, SIMP-D2-102/103,
2026-09-06, user decision: retirement is a conversation, never a chore and never automatic):
weekly cron (Sun 04:30; `SimplexMind-MemorySweep` on Windows) compiles a retire
PROPOSAL from deterministic rules — `closed-ticket` (pending-wording task/event/decision whose
cited tickets are all done/wont_fix), `duplicate-of` (older twin ≥ 0.85 covered by a newer
visible entry), `stale-event` (event > 45 days, importance ≤ 8); preferences never proposed —
into `database/memory/memory_sweep_state.json` (cap 20). session_digest prints
`PENDING RETIRE CANDIDATES: N`, protocol_gate re-surfaces it once per session, doctor checks the
state file; the session runs `simplex memory sweep --review --json` and renders the MANDATORY
proposal table, then resolves with `--approve`/`--reject <id|all>`; rejections are remembered per (id, rule).
Retiring is soft (row kept, `is_active = 0`) and `simplex memory restore <ID>` reverses it. No
write-time auto-expiry for events — every retirement goes through the queue. First dry run on
D2 (2026-09-06): 291 active entries scanned, 22 closed-ticket + 8 stale-event candidates.
Refined the same day in review rounds 13–18: every entry point drops pending ids already
superseded or retired by hand (SIMP-D2-106); `--review` prints one flat table and
`--review --json` carries the full content plus a deterministic `default_rec`/`default_why`,
from which the session renders the MANDATORY proposal table locked in CLAUDE.md/AGENTS.md —
`id | type | date | rule | summary | rec | why`, keep rows first, one `Run:` line — the user's
2026-09-06 decision after rejecting the first-60-characters snippet (SIMP-D2-109).

**Memory audit toggle** (`memory/memory_audit.py`, `memory/memory_set_importance.py`, `memory/hook_state.py`,
`memory/protocol_gate.py`, `memory/memory_recall.py`, `SIMP-D2-285`, 2026-12-18, user decisions SIMP-M-D2-362/363):
opt-in per-session live recall diagnosis toggle stored in `database/hooks.db` (`MEMORY_AUDIT_HOOK`, resets on
`/clear`, works inside any work mode including Talk; no `memory.db` schema change). Toggled via line-1
`memory audit on` / `memory audit off` (optional `: <prompt>`, case-insensitive except ALL CAPS ignored; markers
`[memory-audit: ON]` / `[memory-audit: OFF]`) or `simplex memory audit on|off|status` (cross-CLI session detection:
`CLAUDE_CODE_SESSION_ID` > `ANTIGRAVITY_CONVERSATION_ID` > `HERMES_SESSION_ID`). While ON, `protocol_gate.py`
injects `<memory-audit-status>` carrying the live unreviewed footer line (`memory audit: ON (<scope_unreviewed>/<scope_active> <scope>, <total_unreviewed>/<total_active> total unreviewed)`); `memory_recall.py` strips toggle prefixes, keeps
zero-recall turns quiet in the reply body (Option 2A; inspectable on demand via `simplex memory audit last`), and on
recalled turns swaps to `PREAMBLE_AUDIT` + `<memory-audit>` with `recall_log #<id>`, `situation_terms`, `lit_nodes`,
per-entry scores, reviewed flags, and a weekly-sweep-style proposal table (`id | group | imp | fit | summary | rec | why`)
focused on surfacing structural memory-architecture flaws (`over-broad node keywords`, `generic situation_terms`,
`unsorted catch-all`, `importance override`, `cross-scope bleed`, `write-time bugs`) for `SIMP` bug ticketing.
Permanent review tracking lives in `hooks.db` `memory_audit_reviews` (never pruned; `simplex memory audit tally|next|review`),
and `simplex memory set-importance <ID> <1-10> [--reason "..."]` adjusts active entry importance in place without
rewriting content or embeddings. Rules: `docs/rules/310-memory-tools.md`, `docs/rules/320-memory-upkeep.md`.

**File sweep** (`file_sweep.py`, `simplex files`, SIMP-D2-233, 2026-11-30, user decision: a file
leaves the brain only through the archive, nothing is deleted): a reachability scan answers "is
this file used?" from the roots (hook commands, `simplex` commands, bootstrap and setup scripts, CI,
CLAUDE.md, AGENTS.md, README.md, agents and skills) over imports, path strings, links and image
links; lists that only name a file (manifest.md, git_commit.py's framework lists, the rule 620
tree) never count, and a file only tests reach is not used. The weekly memory sweep chains it
(same Sun 04:30 task, a `FILES` line in its journal, fail-open) to queue up to 20 candidates in
`database/file_sweep_state.json` (machine-local); keeps live in the committed
`database/file_keep.json` (reason and `review_by`; an expired one returns as `keep-expired`,
never a CI or commit failure), and keeps on untracked paths only in the state file.
session_digest prints `PENDING FILE CANDIDATES: N` (or `FILE SWEEP FAILED`) in its sweep section,
protocol_gate demands the MANDATORY file proposal table once per session, doctor has a `file sweep`
line, and rule_guard holds `files resolve`/`files archive` until rule 640 is read. Archiving copies
to `simplex_archive` beside the checkout (never a git repository, never uploaded), checks the copy's
sha256, writes INDEX.md, then takes the file out (`git rm` for a tracked one). `git_commit.py commit`
refuses a newly added file nothing uses and no keep covers (`[file-gate degraded: ...]` when its
scan fails), and the repo-wide test in `simplex ci` fails on any tracked file neither used nor kept.
The first cleanup (2026-11-30) moved 250 tracked files (finished checklist rounds, the retired
subconscious pieces, one-time migrations, old hand-overs) and the user's untracked scratch to the
archive. Rules: `docs/rules/640-file-sweep.md`.

**Repo consistency** (`repo_consistency.py`, `docs/repo_consistency.yaml`, `simplex files roles|chains|audit`,
SIMP-D1-325, 2026-12-18): a single tracked YAML file classifies 100% of tracked files into roles/audiences
(with optional overrides), declares scoped consistency rules (fail/warn severity, `skip_comments`, allow
patterns/paths — starting with `no-subconscious-refs`, `dashboard-ui-cli-agnostic`, and `office-ui-cli-agnostic`),
and declares file-chain couplings (`when_changed` -> `check_also`, symmetric or asymmetric). `simplex doctor`
(`check_repo_consistency`) surfaces `FAIL` on fail-severity hits or invalid YAML and `WARN` on warn-severity
hits, unclassified files, or broken chains; `git_commit.py commit` stages `docs/repo_consistency.yaml` and
prints non-blocking fail-open `WARN` lines on missed chains or added-line rule hits; `file_sweep.REGISTRIES`
marks `docs/repo_consistency.yaml` `no-edges` so pattern entries never keep dead files alive.

**File index DB** (`file_index.py`, `database/file_index.db`, `simplex files sync|query|tag|summarize`,
SIMP-D1-326, 2026-12-18): local git-ignored SQLite index (WAL mode, foreign keys on, via `_common.connect_db`)
tracking every file in `simplex_mind` with its configured role/audience, content hash, deterministic
docstring/heading summary, deterministic critical-word tags (matching both path and content against
`critical_terms:` in `docs/repo_consistency.yaml`), expanded file-chain partners, and active audit hits.
Auto-refreshes incrementally on SessionStart (`session_digest.py --hook`, covering Claude Code, Antigravity CLI,
and Hermes Agent; fail-open with `hooks.db` degraded logging) and after `git_commit.py commit` (which also emits
non-blocking `WARN tag-audit` hints for shared critical tags before commit). Manual tags (`simplex files tag`)
survive all syncs; optional on-demand headless LLM summaries/tags (`simplex files summarize`, via `headless_llm.py`,
gated under rule 320 in `rule_guard.py`) survive syncs until a file's content hash changes. `simplex doctor`
monitors freshness and audit health via `check_file_index` (WARN when missing, stale, or unclassified; FAIL on
fail hits) and checks `database/file_index.db` in `check_db_integrity` when present.

**Subagent roster** (`.claude/agents/`, SIMP-D2-006, 2026-07-20; effort tiers added
SIMP-D2-008, 2026-07-22; retiered for Opus 5 SIMP-D2-009, 2026-07-25): project-agnostic
subagent definitions (since SIMP-D1-200, 2026-11-04: `implementer` and `project-implementer` in `-s/-m/-l` size variants,
`code-reviewer-m/-l`, `rechecker`, `verifier`, `researcher`, `scribe`; the delegated-work skill picks the variant from the ticket's size), with per-agent model+effort pins, set once in frontmatter
and NOT tied to whatever model the orchestrating session happens to be running — the pins
stay fixed even if the orchestrator later runs a cheaper/pricier model itself. Opus 5's
release (same $5/$25 price as Opus 4.8, stronger agentic coding, review accurate at lower
effort; `model: opus` is an alias so opus pins auto-resolve to it) motivated promoting
implementer/verifier from sonnet to opus. Current pins (synced to frontmatter
2026-11-04, SIMP-D1-200; no agent runs at xhigh or max, by user decision): implementer-s/-m/-l (haiku/high, opus/medium, opus/high; the brain's own code from a brief file, runs pytest and ruff, never commits; one family since SIMP-D1-085), project-implementer-s/-m/-l (same three pins; a project's own code, no engine tools, never commits), rechecker (haiku/high: re-checks a fix round, each finding ADDRESSED or NOT, read-only),
verifier (haiku/high since 2026-11-02, SIMP-D1-195; opus/high from 2026-10-21, SIMP-D2-191: develop's generic verifier, checks work and runs checklist-pass steps in a sandbox with evidence, never fixes, no engine tools),
code-reviewer-m/-l (opus/medium, claude-fable-5-2/low since SIMP-D1-212; read-only diff review, -l also the final review of an L ticket), scribe
(haiku/high since 2026-11-02, SIMP-D1-195, was opus/low; record-keeping through the CLI tools: tickets, memory, checklists; since 2026-10-13, SIMP-D1-079, also document edits and other mechanical changes a brief specifies exactly), researcher (haiku/high since 2026-11-02, SIMP-D1-195, was opus/medium; sourced lookups; since 2026-12-03 Bash for the pixelbrowse runner only, SIMP-L3-083), price-checker (haiku/low since 2026-11-12, SIMP-D1-239, the one named exception to Haiku-never-below-high: copies quotes from a market-data MCP's read-only quote tool into a file, never an order tool; tools Read, Write until a quote tool is named). The switch follows the model x effort benchmark (SIMP-D1-190): Haiku 5.5 high scored 0.98 against Opus high 0.99 on 15 single-answer tasks. All project-agnostic per the framework guardrail.
gameplay-implementer, playtest-verifier and game-designer left develop in plan step C13b (SIMP-D2-191, 2026-10-21):
they are the Unity project's roles, generated from its manifest as `<project>--<name>`.
**Antigravity CLI subagent sync** (`antigravity_agents.py`, `simplex agents sync [--check]`, `.agents/model_map.json`, SIMP-D2-272, 2026-12-16; exact model pinning SIMP-D1-337, 2026-12-26; MCP frontmatter cleanup SIMP-D1-340, 2026-12-27): keeps one brain repo serving both Claude Code (`.claude/agents/*.md`) and Antigravity CLI (`.agents/agents/*.md`) from the same canonical role bodies. `.agents/model_map.json` (project-free, committed) maps each brain role and project default rule to either exact Antigravity display model names (omitting frontmatter `model:` and embedding `[Antigravity Model: <name>]` in `description`, enforced on `invoke_subagent` by `antigravity_hooks.py`) or legacy frontmatter tiers (`inherit`, `flash`, `flash_lite`; `pro` excluded), and translates Claude tool grants to native Antigravity tool names (omitting invalid MCP tool names from subagent frontmatter); optional git-ignored `.agents/model_map.local.json` holds local `<project>--<role>` overrides. `project_relay/generator.py` emits matching git-ignored `.agents/agents/<project>--*.md` files during `simplex project use` and removes them on `simplex project clean`; `tests/test_antigravity_agents.py` guards that `.agents/agents/*.md` stays in sync in CI.
**Antigravity CLI transcript & token ingestion** (`conversation_ingest.py`, `doctor.py`, SIMP-D2-275, 2026-12-17; widened SIMP-D4-016, 2026-12-22): `conversation_ingest.py` discovers Antigravity 2.0, CLI, and IDE transcripts (`~/.gemini/antigravity{,-cli,-ide}/brain/<id>/.system_generated/logs/transcript_full.jsonl`, falling back to `transcript.jsonl`) alongside Claude Code's `~/.claude/projects/`, pulls titles from `annotations/<id>.pbtxt`, unwraps `<USER_REQUEST>` prompts and `tool_calls`/`GENERIC` tool rows (skipping leading `SYSTEM_SDK` hooks in subagent headers), captures `PLANNER_RESPONSE` token usage (including subagent sessions linked via step-0 `sender=<parent_uuid>`), and tracks freshness through `ingest_health()`. `doctor.py` checks Antigravity ingest freshness and `agy statusline` sync (`~/.gemini/antigravity-cli/statusline.sh` vs `scripts/agy_statusline.sh`).
**Antigravity CLI rule overflow sync** (`antigravity_agents.py`, `.agents/rules/agents-overflow-*.md`, SIMP-D2-277, 2026-12-17): `simplex agents sync [--check]` slices the tail of `AGENTS.md` past Antigravity's 24,000-byte per-file rule cap into `trigger: always_on` chunk(s) under `.agents/rules/` (with CRLF-safe heading overlap), so Antigravity receives 100% of `AGENTS.md` alongside `AGENTS.md` itself without trimming `CLAUDE.md`/`AGENTS.md`; guarded in CI by `tests/test_antigravity_agents.py` and registered in `database/file_keep.json`, `file_sweep.py`, and `git_commit.py`.
**Antigravity CLI skill discovery** (`.agents/skills.json`, SIMP-D2-278, 2026-12-17): points Antigravity CLI directly at `.claude/skills` with zero duplicate skill copies, exposing both committed brain skills (`delegated-work`, `checklist-authoring`, `checklist-pass`, `pixelbrowse`) and generated `<project>--*` skills; guarded in CI by `tests/test_antigravity_agents.py`.
**Antigravity-only `trinity` sparring partner** (`.agents/custom/trinity.md`, `src/utils/agent_skills/agy_trinity.py`, SIMP-D1-338, 2026-12-27): Antigravity-only read-only discussion partner running genuine `claude-opus-5-5-high` (`Claude Opus 5.5 (High)`) via headless `agy --model claude-opus-5-5-high --mode plan --output-format json` (since `agy 1.6.4` `invoke_subagent` does not expose Claude models). Supports multi-turn `--resume` sessions (`--session-file`) and writes structured JSON + companion Markdown transcripts (`--transcript`) plus `conclude` outcomes so `neo` (`Gemini Neon (XHigh)`) or the orchestrator can debate with `trinity` and report what they agreed on (and feed the future visualizer `SIMP-D1-339`); never placed in `.claude/agents/` or `.hermes/agents/`.
**Antigravity CLI lifecycle hooks** (`.agents/hooks.json`, `antigravity_hooks.py`, SIMP-D2-276, 2026-12-17; hardened SIMP-D2-287, 2026-12-18; SIMP-D4-015, 2026-12-22; SIMP-D1-343, 2026-12-29): wires all 5 Antigravity CLI lifecycle events (`SessionStart`, `PreInvocation`, `PreToolUse`, `PostToolUse`, `Stop`) through a fail-open protojson adapter into the 15 existing hook scripts (including `quick_loop_guard.py`) without duplicating guard logic (`PreInvocation` debounced to `invocationNum == 0`, exact `Model` pinning enforced on `invoke_subagent` while `"inherit"` and `browser`'s `"flash"` default pass cleanly, non-blocking `PreToolUse` advisories queued under `database/relay-state/agy-advisory/` for the next `PreInvocation`, `PostToolUse` `run_command` exit_code/stdout parsed from payload `result` before transcript fallback without fabricating `0`, chunked `read_file` byte/line coverage forwarded to `evidence_capture.py`, and `Stop` running ingest + verify/doctor gates); falls back from OS venv paths to `py`/`python3`/`python` on bare clones so `ONBOARDING INCOMPLETE` reaches Antigravity CLI before `bootstrap.sh` runs; checked by `doctor.py` (`check_agy_hooks`, `check_agy_config` for `.agents/skills.json` and `.agents/rules/agents-overflow*.md`, `check_agy_tab_anchor`, and `check_ref_file_size` enforcing the 46,080-byte / 800-line ref-file ceiling), traced as a code root by `file_sweep.py`, and exercised end-to-end (with `HERMES_HOME` isolation and `simplex agents sync --check`) by `local_ci.py` and `.github/workflows/ci.yml`.
**Hermes Agent single-branch integration** (`hermes_bridge/`, `hermes_agents.py`, `scripts/hermes_setup.py`, `scripts/hermes_roles.py`, `.hermes/`, `SIMP-D1-319`, 2026-12-17; auto-wired in `scripts/bootstrap.sh` step 9/10 in `SIMP-D2-299`, 2026-12-20; `write_boundary_adapter.py` SIMP-D1-344, 2026-12-29): integrates Hermes Agent as a first-class optional CLI directly on `develop` alongside Claude Code and Antigravity CLI (retiring the separate `develop-hermesTUI` worktree, DB symlinks, `hermes_sync.py`, and `tests/hermes_skips.py`). `scripts/bootstrap.sh` auto-runs `scripts/hermes_setup.py --apply` before the final doctor check when `HERMES_SESSION_ID` is set or `--hermes` is passed (`--no-hermes` skips; non-Hermes runs stay a no-op; missing `config.yaml` warns and continues; flags forward across `--_reexec`). `scripts/hermes_setup.py --apply` wires `$HERMES_HOME/config.yaml` hooks (`pre_llm_call`, `pre_tool_call` including `quick_loop_guard_adapter.py` and `write_boundary_adapter.py` for `.work/`-only writes by read-only report subagents, `post_tool_call`, `pre_verify`, `subagent_stop`, `on_session_end`), links the `simplex` delegation plugin (`~/.hermes/plugins/simplex`), and links the TUI statusline widget (`~/.hermes/tui-widgets/simplex.mjs`). `hermes_agents.py` (invoked by `simplex agents sync` and `scripts/hermes_roles.py`) syncs all 14 `.hermes/agents/*.md` roles from `.claude/agents/*.md` and `.hermes/model_map.json` (Gemini 4 tiers, `reasoning_effort` <= `high`; optional git-ignored `.hermes/model_map.local.json`), while `project_relay/generator.py` emits `.hermes/agents/<project>--*.md` and `.hermes/skills/<project>--*/` on `simplex project use`. `doctor.py` runs `hermes_bridge.doctor_checks.check_hermes` (`OK: not wired (optional)` when unwired, else 5 `hermes` lines), and `file_sweep.py` uses `hermes_bridge.sweep_roots.hermes_graph`. The
orchestrator retains git and ticket authority. Replaced the removed `/agents` wizard
workflow. A project branch may retier its own copies. Those pins are recorded on that branch
and never here.

**Old-versus-new stress test** (`scripts/stress/`, SIMP-D2-227, 2026-11-30, user-shaped): one scripted
scenario of about 20 messages is run by the user in two copies of the brain built outside the repo
(`setup.py`: the instructions before the CLAUDE.md rewrite, commit 584ba51, and the current ones; own
venv, same database snapshot, no git remote, same fixtures). `collect.py` gathers each session's
transcript, tickets, memories, hook events, git log and tokens as evidence labelled A and B; `score.py`
scores the plain facts against `expected-core.csv` into `results-core.csv`; a plain Claude Code session
given `judge-brief.md` settles the rest and writes `comparison-core.csv` and `.md`. The Careful scenario (12
messages, its own folder, `--round careful`, with the helper agents, their files and tokens collected) is
the second round. Rerun it after any later change to the instructions.

**Agent bench** (`src/utils/agent_skills/agent_bench.py`, `simplex bench`, SIMP-D2-126,
2026-09-22): decides roster pins with evidence instead of guesses. It runs one agent
definition via the configured headless CLI backend (`headless_llm.py`: `claude`, `agy`, or `hermes`, `--backend`) under each MODEL:EFFORT config against a fixed task
suite. The scribe suite has five tasks, modelled on real delegations from the conversation
history: review findings to tickets (duplicate check, split-from, parent note); parking
user-facing tickets past a closure-guard denial plus a systems.md add and update; recording
results as notes plus memory (scope, supersede); authoring a two-tier checklist from verifier
evidence that misquotes the code; and applying dry-run corrections across two checklists.
Grading is deterministic, and
silent failures (wrong scope, ticked boxes, stale re-stamp, out-of-scope edits, git
mutations) are reported apart from loud ones. Every run gets a hermetic sandbox: a copied
brain tree with fresh DBs, the fixture project `benchtown`, hooks and user settings and MCP
off, and the parent session's CLAUDE_* env stripped (an inherited CLAUDE_EFFORT would
override the effort under test). A leak guard aborts the run if the real memory.db or any
registered tickets.db changes. `--self-test` proves that every outcome check fails on the
seeded baseline and passes on a golden solution. It and `--dry-run` never call a model;
every other mode spends money, capped per run and per matrix. Known limit: the stream-json
init event names neither the agent nor the effort. The agent is confirmed by its exact tool
grant, and the effort is trusted from the flag. Output and sandboxes live outside every repo,
in `<system temp>/simplex-bench/<UTC>/`, because a nested sandbox would inherit the real
CLAUDE.md. Fixed 2026-09-27 (SIMP-D2-137): the child reads no user settings, so on Windows it
lost its Bash tool whenever Git Bash was not at the default path; the bench now passes
`CLAUDE_CODE_GIT_BASH_PATH` (inherited, or the bash.exe beside `git`) and refuses to spend when
the agent declares Bash and none is found.

**Protocol enforcement layer** (SIMP-D2-017, 2026-07-26): hooks enforce what instructions
couldn't. SessionStart hook auto-injects `session_digest.py` (start protocol can no longer be
skipped); `memory/protocol_gate.py` on UserPromptSubmit machine-counts the 5-ticket memory
cadence (`tickets.resolved_at` vs `MAX(memory_entries.created_at)`) and detects harness-auto-memory-instead-of-memory.db
substitution. Since SIMP-D1-217 the digest carries a `## Latest tickets` section (the 5 most recently updated active
tickets with a one-line brief each, and the count waiting on the user), and the hook's visible systemMessage is that
greeting with the RESUME line, above the ref-file marker. Read-only DBs, throttled (cadence nag ≤ every 10 prompts, others once/session),
always fail-open. Since SIMP-D1-297 the gate also puts the `<reading-step>` block on every prompt outside
Talk mode (not a demand, no marker): note `Reading:` and `Other readings:` (sensible meanings only)
on the ticket before the first change, build directly when only one sensible reading exists, ask with
clear working options with explicit Pros/Cons and no size-or-open-gap recommendation shortcuts (never
suggesting a broken result) when 2+ sensible readings or real costs exist, and never hand over a
result nobody would want (refined 2026-12-18 SIMP-D2-283, 2026-12-20 SIMP-D2-296). Born from the 2026-07-26 breakdown: a ~5-hour session wrote zero memory.db
entries while following the ticket protocol perfectly — response-shaped instructions fire,
condition-shaped ones don't. CLAUDE.md carries the matching routing rules (two memory systems,
reports are outputs never state, instruction precedence, wrap-up trigger replacing the
unreachable "End" cadence). Extended 2026-07-27 (SIMP-D2-022): digest sections render broken
subsystems as `UNAVAILABLE — <reason>` instead of healthy emptiness, gate checks that raise
surface a once-per-session `[protocol-gate degraded: ...]` marker, and the cadence query is
scoped to `project:<name>` tags (memory_write auto-tags; global fallback until first tagged
write per project). Extended 2026-07-29 (Hermes reports batch, SIMP-D2-038/039): hook session
state moved from leaked temp-dir JSON into `database/hooks.db` via `memory/hook_state.py`
(WAL, fail-open, 90-day event retention) — `hook_events` logs every check outcome + invocation
duration, the measurement substrate for warn→deny decisions and hook-latency questions; doctor
gained a hook-events section. New `tickets/pretooluse_gate.py` PreToolUse hook enforces the
last prose-only hard rule: warn-once `[ticket-gate]` demand when an Edit/Write/NotebookEdit
call starts with no open/in_progress/pending_user_verification ticket in the routed DB created
or touched since the session started — re-scoped 2026-09-05, SIMP-D2-071, after hooks.db showed
the any-open-ticket version fired 0 times in 2,177 invocations; parked tickets count since
2026-09-06 (SIMP-D2-099, review-round work happens under them); the session start is the
authoritative stamp the SessionStart digest writes to hooks.db (SIMP-D2-108 — a `! cmd`
prompt never fires UserPromptSubmit, so the gate's own lazy stamp missed a ticket touched 135 s
before the first edit in round 16). Unmanaged paths skipped; v1
never denies and never emits a permissionDecision. Memory recall became project-scoped the
same day (SIMP-D2-037): `scope` + `provenance` columns, shared `scope_predicate()` (active +
unexpired + project-or-global) on every read path, `--all-projects` to widen.
Extended 2026-08-04 (SIMP-D2-053): `push_guard.py`, the layer's FIRST DENYING hook —
PreToolUse on Bash/PowerShell, denies agent-driven `git push` of any simplex_mind branch
outside {master, develop} (plus protected deletes, `--all`/`--mirror`, force-to-protected,
non-origin remotes, and all post-establishment ambiguity — zero ask rows; deny message
names the hand-run remediation). Born from the 2026-08-04 incident where the orchestrator
pushed `animal-town` to origin by momentum. Live-fire verified same day: the harness
denied a real `git push --dry-run origin animal-town` tool call.
Extended 2026-10-21 (SIMP-D2-191, plan rule 8 amended, memory #584/#585): in a project repo
registered in projects.yaml (never the brain's own entry) it denies every force-push and
delete, a push to a remote other than `origin` and `--all`, and any other push unless the ref file holds `- Pushing: allowed after the user
says yes` (a missing line is the user's); asking the user first stays the agent's. `~` and
`$HOME` in cd and `git -C` paths now resolve to the home (SIMP-L3-063). Doctor's `project
repos` check lists unpushed commits per project repo (current branch, no fetch).
Extended 2026-10-20 (SIMP-L3-062): `pip_guard.py`, a second denying PreToolUse hook on
Bash/PowerShell/Monitor (memory #262: installs never go into the brain's venv) — denies an
agent's `pip`/`python -m pip`/`py -m pip`/`uv pip` install or uninstall whose target is the
brain's venv (an explicit path inside the brain folder, the brain's venv activated or in
`VIRTUAL_ENV`, or a bare pip in the brain folder with no venv), except the setup lines the
brain's own documents run; refuses a `--user`, `--break-system-packages` or system-Python
install too (memory #265; a conda environment counts as an environment); a project's own
venv passes silently. Born from agents forgetting which venv they are in. The brain-venv
refusal names the project's venv, `uv run --with` and `requirements.txt`; the outside-venv
refusal names the project's venv, `uv run --with`, `uv tool install` and `pipx`.
Extended 2026-11-05 (SIMP-D1-206): `rm_guard.py`, a denying hook on Bash/Monitor at
PreToolUse and PermissionRequest. Claude Code's built-in delete check asks the user about
some `rm` commands in every permission mode, bypass included, and a background agent waited
5.1 hours unseen on one (SIMP-D1-205). At PreToolUse, in every mode, it denies an `rm`/`rmdir`
with a wildcard or trailing slash after a variable, a target that is `/`, home, `.`, `..`,
`*`, the working folder or a folder above it, or a mounted-drive path (memory SIMP-M-D1-257),
a `<folder>/*` on any of those, an `rm` inside a subshell, `bash -c` or `eval`, or in a
command with two `cd`s; its message says how to rewrite the delete. At PermissionRequest,
in a `bypassPermissions` session, it answers every Bash/Monitor prompt with a deny so nothing
waits on a user who is not there; in other modes it is silent. Every PermissionRequest is
logged with its mode and tool. Logging never decides: the deny is printed even when hooks.db
cannot be reached.
Extended 2026-11-17 (SIMP-D2-220): `private_data_guard.py`, a denying PreToolUse hook on the
file, search and shell tools, registered first. A projects.yaml entry's `private_paths`
(list or comma string, relative to its path) names folders of the user's own data; any call
that names one (a path field, a Glob/Grep pattern head, an absolute path in a command, or
a shell word that resolves into it from the cwd or a `cd` target) is refused so the data never enters
the transcript. A search root that is only an ancestor passes. Fail-open with a degraded marker.
Extended 2026-08-11 (SIMP-D2-063): **closure guard**, the layer's second denying
enforcement — a deny inside `ticket_db.update_ticket()` (the single status-transition
choke point, covering CLI/simplex/direct callers with no hook registration): `done`/
`wont_fix` on `origin=user_report` tickets, or fail-safe on NULL-origin bugs, requires
`--user-confirmed "<verbatim user statement>"` (stored on the ticket as an audit string);
otherwise the fix parks at the new non-terminal `pending_user_verification` status,
surfaced by session_digest as AWAITING YOUR CONFIRMATION. Schema v2 (rebuild migration —
status CHECK can't be ALTERed) adds `origin` (user_report/agent_found/checklist_review/
automated; ticket_create requires it for bugs; deliberately NOT update-mutable so the
guard can't be laundered around) and `split_from` (queryable split lineage; protocol_gate
gained a fourth check that demands reframes of user-reported bugs be surfaced before
implementation — split-variant coverage only, honestly labelled). Fail-open with
`[closure-guard degraded]` marker; outcomes logged to hooks.db event `closure_guard`;
doctor gained a closure-guard schema check.
Extended 2026-09-05 (SIMP-D2-073): **tool rows in conversation history** — ingest stores
compact `tool_use` (name + key inputs) and `tool_result` (first 500 chars) rows under a new
`messages.kind` column (migration v3, ADD COLUMN); `conversation_read --kind` filters them.
Before this, tool calls were dropped and history could not answer "what command ran".
Extended 2026-09-05 (SIMP-D2-072): **memory recall hook** (`memory/memory_recall.py`,
UserPromptSubmit) — the read half of memory.db made automatic after telemetry showed 299
entries written and 5 ever read: per prompt, BM25 + stored-embedding cosine against the
entries of every scope (importance ≥ 6, weighted by scope since SIMP-D1-180), ≤ 2 injected once per session each with a
`[memory-recall: #id]` marker (`[memory-recall: SIMP-M-D1-530 topic]`: each id with the last segment of its tree path, SIMP-D1-175; text ids since SIMP-D1-180), access bookkeeping written back so pruning finally has data. Since 2026-09-08 (SIMP-D2-020) this hook skips background-task completion notices - a finished subagent's report arrives as a user-turn message in the `<task-notification>` envelope (`hook_state.is_task_notification`), and one measured session had 6 real prompts against 25 fires of the hook, the tail hours after the last prompt; the skip is logged as outcome `skipped`, reason `task-notification`. Precision floor added the same day (SIMP-D2-077) after a
replay of real prompts showed stopword-only overlap injecting unrelated entries: stopwords
dropped, ≥ 2 shared content tokens and ≥ 25% coverage required before any keyword score.
Extended 2026-09-06 (SIMP-D2-092): the floor counts only signal tokens (a static `BRAIN_NOISE`
list plus tokens in ≥ 20% of the pool, digits and short tokens dropped) at ≥ 34% coverage, the
cosine rescue floor is 0.70 (unrelated prompts measured ≤ 0.63, paraphrases ≥ 0.72), prompts
under 4 signal tokens skip the embedding (logged), hooks.db reasons carry path + scores, and
`simplex memory explain "<prompt>"` replays any prompt's decision read-only — after four
consecutive noise injections (~1,100 tokens) on 2026-09-06.
Tuned 2026-09-27 (SIMP-D2-133): `event` entries older than 14 days (by `authored_at`) leave the
recall pool — old progress notes were 29% of injections and mostly noise — and fixed
harness-sent prompts (the usage-limit-reset notice) are skipped (reason `harness-prompt`).
Rebuilt 2026-10-15 (SIMP-L3-033): it injects up to four entries (about 4,000 characters) chosen
by walking the memory tree with the keywords of the prompt, the last three turns and the tickets
in play, each with its tree path and ticket ids, and memories not yet sorted into the tree are
matched by words and meaning only when no sorted memory matches well.
Extended 2026-10-16 (SIMP-D1-098): every scoring choice is one `RecallConfig` (live values
unchanged), the tree tools take `--db <copy>`, and `simplex memory battery` replays frozen
labelled cases under named scoring variants on a memory.db snapshot, so the setting is picked
from a controlled comparison rather than one example.
Automatic filing 2026-10-22 (SIMP-D1-147, the user's decision that no person or agent sorts
memories): on a built tree every write is filed as it is made (best node at 0.60 or more, else
`<scope>/unsorted`), and the weekly memory sweep runs the tree upkeep (`simplex memory tree
maintain`): files leftovers, grows new nodes out of unsorted, and builds a machine's first tree on
its own: `TREE_BUILD_READY` is set since SIMP-D1-172, which made the battery's V3 at floor 0.55 live recall's setting; since SIMP-D1-173 live recall is the battery's V6 (V3 at 0.55, where one word alone no longer lights a node, and a memory carrying the situation's words wins back its node's full lighting in step with text^`RESTORE_POWER` 1.5, and a memory's score falls in step when its own words carry under `MIN_TEXT` 0.1 of the situation).
The writer names the group since 2026-12-07 (SIMP-L3-090, the user's decision after about half of L3's
automatically filed memories were found under an unrelated group: the filing score has a floor near
0.6, so the 0.60 bar almost never sent a write to unsorted): `memory_write.py` refuses a write with no
`--path` and lists the scope's groups, the agent picks one or `<scope>/unsorted`; writes with nobody to
choose (the dashboard, `simplex distill --approve`, the weekly file step) are still filed by score.
The weekly upkeep adds no group to a built tree since the same day (`GROW_ADDS_NODES` False): it reports
the groups of alike memories waiting in unsorted (`WAITING` lines of `simplex memory tree maintain`), a
write that lands in an unsorted holder where such a group waits says so, and an agent proposes the name to the user.
A machine's first tree is still built and named automatically.
Hardened 2026-09-05 (SIMP-D2-070): the v2
rebuild migration runs in one `BEGIN IMMEDIATE` transaction with a row-presence assertion
and recovers remnants left by the earlier non-atomic version (found by the security review
of the SIMP-D2-063 push, before any project DB had hit the window). Born from the 2026-08-11 ANML-D2-557
incident: a reframed diagnosis was implemented and the user's ticket closed against
fixture verification while the user's symptom persisted — prose lessons (ANML-D2-172)
already covered it and failed to bind; only tool-level denial binds.
Extended 2026-09-05 (backlog sweep, plan close-53-63-im-iterative-babbage): **ref-file
injection** (SIMP-D2-062) — the SessionStart digest now injects the active project's
`<path>/<ref_file>` verbatim under a `[ref-file: … injected — N lines]` marker (`--hook` JSON
envelope; section exempt from the 200-line cap; MISSING rendered loudly; doctor checks the
file exists), closing the last unenforced session-start step after the 2026-08-10 skip
(ANML-D2-533); protocol_gate gained `ref_drift` (re-read demand once when the file changes
mid-session) and `branch_drift` (SIMP-D2-061: `[branch-drift: session started on X, now on
Y]` on every prompt while the checkout differs — branch switches are session boundaries)
and re-surfaces the distiller queue. **Ticket gate covers a project's MCP edit tools**
(SIMP-D2-049; since plan step C13b the manifest's `edits:` and `read_only:` keys, read from the
generation record, replace the in-code Unity set; measured: subagent hook payloads carry the
parent session_id). **Verification
evidence** (SIMP-D2-042, warn-only v1): `evidence_capture.py` (PostToolUse) records edits by
suffix and classified test/lint/build runs with pass/fail into hooks.db `evidence` (measured
Bash payload has no exit code — output heuristics, keys logged); `verification_stop.py`
(Stop) prints `[verify-gate: N code edit(s) since last passing test run]` once per gap.
push_guard skips shell redirect tokens (SIMP-D2-076); git_commit stages `.claude/agents|skills`
and lists untracked files (SIMP-D2-050); memory_sync marker hardening + atomic writes (SIMP-D2-044).
Extended 2026-11-29 (SIMP-D2-223, SIMP-D2-224): CLAUDE.md / AGENTS.md stay compact while their Rule index names 14 rule files under `docs/rules/` (110 to 650), each read
whole before the work its row covers. `rule_guard.py`, a denying PreToolUse hook on the shell
tools, agent launches and file writes, refuses the main session's call when a rule file covers
it and that file has not been read with the Read tool since the session's latest start or
compaction, every time until it is read, printing `[rule-guard: read <file> first]`. Its `RULES`
table is the only list of triggers; `evidence_capture.py` records the reads in hooks.db. A
subagent's call is never refused, a missing rule file is skipped, and a crash lets the call
through with `[rule-guard degraded: ...]`. `simplex doctor` has a `rule index` check.
Extended 2026-12-22 (SIMP-D2-303, SIMP-D2-304): `evidence_capture.py` now classifies `npm --prefix`/`-C`
and `node --test` commands and parses Node's built-in test runner summary when no exit code is
present. `quick_loop_guard.py` (PreToolUse, wired across Claude Code, Antigravity CLI, and Hermes via
`quick_loop_guard_adapter.py`) adds a Quick-mode same-check circuit breaker: after 3 consecutive
failures of the same `(kind, command)` in one real user turn (`hook_state.TURN_HOOK`, stamped by
`protocol_gate.py`; `evidence_capture._shell_scope` keeps commands up to 512 chars or hashes longer
ones so distinct long commands never collide; configurable via `quick_failure_threshold`), it blocks
further code mutations and test/lint/build runs while keeping reads/inspection, doc/scratch notes
(`.md`/`.work/`), and ticket/memory bookkeeping open, skips agent-raised Careful sessions (newest
active session ticket sized, unless overridden by user-typed `quick:`), logs every trigger in
hooks.db, and prompts the agent to ask the user (`debug:`, `careful:`, or a redirect; a tripped
breaker resets on the next real user prompt, SIMP-D4-013).

**Conversation views + memory distiller** (SIMP-D2-041/043/046, 2026-09-05, user-shaped):
conversation_history migration 4 keys `ingest_state` by transcript directory with a tail-hash
fingerprint (a rewritten file can no longer resume mid-stream) and adds per-session
`header` (first prompt · tickets · edited files) + `keywords` (memory-recall tokenizer),
built at every ingest (`--rebuild-headers` backfills). `conversation_read` no longer dumps
transcripts by default: header + outline of user prompts, `--query` context windows,
`--around` one window, `--full` with head+tail truncation, search grouped by session,
`list-sessions --query` keyword ranking. Full transcripts stay stored. `simplex distill`
(MANUAL, zero unattended spend) runs the configured headless CLI backend (`headless_llm.py`: `--backend auto|claude|agy|hermes|codex`; for Claude, not `--bare`, which drops the login
state, SIMP-D2-082) in an empty temp cwd over quiet undistilled sessions: writes the prose `sessions.summary` (shown at the top of get-session) and queues
memory CANDIDATES to `database/memory/distiller_state.json` with near-duplicate hints;
`--review/--approve/--reject` validated together; approved entries carry
`provenance=distiller` and the session's project scope; digest and protocol_gate surface
the queue. Follow-up ticketed: session_recall hook (SIMP-D2-078). **Checklist audit**
(SIMP-D2-032): `simplex checklist audit` reports pending `*-manual-tests.md` staleness per
project (closed-ticket citations as WARN, commits under Covers since the Verified-against
sha) with one digest line; layout from projects.yaml `testing_dir`/`completed_subdir`. Since
SIMP-D2-218 (2026-11-17) it counts and lists only this machine's checklists (by the machine
segment of the ticket ids in the title and the closing sentence) and sums the other machines'
on one line; `--all-machines` lists every one.

**Review-round workflow for the brain** (SIMP-D2-080, 2026-09-06, USER-MANDATED after the
2026-09-05 report review): simplex_mind runs the animal-town verification loop on itself.
Every user-facing change (anything the user runs, reads or sees) ships with a checkbox
checklist under `testing/<date>/NN-<date>_<slug>-manual-tests.md`; the user returns
`_reviewed.md`; tickets come from the annotations; `00-REVIEW_SUMMARY.md` per day; the pair
moves to `completed/`. Enforced in the ticket tool: schema v3 adds set-only `user_facing`
and `checklist`; closure-guard rule 2 denies `pending_user_verification` without a recorded
checklist and `done`/`wont_fix` without checklist + the user's quoted marks. Tools:
`simplex checklist new` (scaffold with Verified-against/Covers/Branch-under-test header,
venv prerequisites, step template, appendix; records the path), `simplex checklist complete`
(summary entry + move), audit/digest fall back to the brain's own tree on develop/master,
digest names the checklist next to AWAITING tickets. `testing/` is develop-only: a
.gitignore cannot differ per branch, so `git_commit.py merge-master` strips it from every
master merge (auto-resolving develop-only `testing/` modify/delete conflicts since SIMP-D1-347), push_guard denies pushing a master that carries it, doctor warns (the
`master develop-only` check); `git_commit.py commit` stages `testing/` on develop only, and on
any other branch prints a skip line unless `--paths` forces it (SIMP-D2-123); the digest's
AWAITING list says `…and N more` when capped (SIMP-D2-135: 116 awaiting rendered as 50). Rounds 1–4 of the backlog sweep were migrated into the tree as
completed history. CLAUDE.md and AGENTS.md carry the two MANDATORY sections (user-facing rule,
authoring protocol). Since 2026-11-09 (SIMP-D1-219) the authoring rules (15 then, 16 since SIMP-D1-228 on 2026-11-10: a user-reported bug's checklist repeats the reporter's scenario) live in one file, `.claude/skills/checklist-authoring/SKILL.md`, loaded when a checklist is written; CLAUDE.md and AGENTS.md keep the heading and a pointer. Rounds 05–18 on 2026-09-06 grew the authoring protocol to 13 items from
the defects they surfaced: copy-paste-runnable commands (SIMP-D2-096), a Pass line false before
and true after the action and no `-q` on pytest (SIMP-D2-105), preconditions that survive until
the user reaches the step (SIMP-D2-110), evidence anchored to the run with loud failure and
unmasked exit codes (SIMP-D2-107).

**Memory hygiene — supersede, retire, authored_at, duplicate guard, preference detector**
(SIMP-D2-093/094/095, 2026-09-06, the MemPalace evaluation's adopted subset — the MemPalace
architecture itself was rejected: its verbatim palace equals conversation_history.db +
session headers + memory_recall, and its numbers come from 19k-session corpora). memory.db
migration v4 adds `superseded_by` and `authored_at` (backfilled). `memory_write --supersedes
<ID>` inserts the replacement and closes the old row (`is_active=0`, `expires_at=now` as its
validity end, link) in ONE transaction, same scope or widening to global only; `simplex
memory retire <ID> --reason` closes without a successor, reason on the row; `simplex memory
read --id` walks the chain; nothing is deleted. `authored_at` dates a fact by when it was
decided — the distiller stamps approvals with the session's first message, `--authored` for
hand-recorded history — and digest/get_recent/recall recency read it, while protocol_gate's
cadence keeps `created_at` (last write). The recall hook annotates `(supersedes #N — the
earlier entry is retired)` and tolerates a DB no writer has migrated yet (found live: the
read-only hook broke on the new column until a writer ran). **Duplicate guard:** every plain
`memory write` scores the best existing active entry by coverage (share of the new entry's
content words already in it, absolute — the SIMP-D2-083 lesson) via
`memory_db.find_similar_entries`, shared with the distiller's hint; ≥ 0.85 with ≥ 6 words on
an entry the new one can see (same scope or `you`) REFUSES with the exits supersede accepts
(`--supersedes`, `--supersedes --scope you`, `--allow-duplicate`), 0.6–0.85 or another
project's pool WARNS; the DB write runs before the daily-log line so a refusal leaves no
trace; verdicts in hooks.db `memory_write/dup`. **Preference detector** (the only adopted
item with a runtime token cost, ~80 tokens per matching prompt): protocol_gate check 9
matches directive shapes in the user's own words, demands the write, and re-demands once on
the next prompt if `MAX(created_at)` did not move; pasted/harness prompts and slash commands
excluded; replay over 635 user-authored prompts measured 2.8%. `cadence_followup` rows
(`written`/`ignored`) are the evidence base for a future Stop-hook block (deferred, plan
item H: 6 cadence fires in 39 days). Rejected from MemPalace with reasons in the plan: digest
core-memory tier (700 tokens/session), PreCompact/SessionEnd hooks, date-window filters,
temporal boost, orphan-transcript doctor check; a recall benchmark harness awaits the user's
call (it would reverse memory #84). Shipped on `feature/SIMP-D2-093-memory-hygiene` and
verified by the user in rounds 07–12 on 2026-09-06. The rounds themselves produced three
fixes — the digest fetched Recent Decisions top-20-by-importance before the date window
(SIMP-D2-097), the guard judged 4-word entries (098), snippets cut mid-word (101) — and two
authoring rules now in CLAUDE.md/AGENTS.md: every checklist command runs as pasted (no
`<placeholder>` inside a command, ids captured into shell variables — SIMP-D2-096) and no
environment step (`export PYTHONPATH=a:b` cannot work on Windows Python — SIMP-D2-100).

**simplex CLI + doctor + CI** (SIMP-D2-021/023/025/026/027, 2026-07-27 — born from an external
GPT 5.6 review of a friend's failed fresh-clone install): `pip install -e .` installs the
`simplex` command (`src/simplex_cli/cli.py`, thin dispatcher over the agent-skills tools —
script paths stay canonical for hooks/cron/other agents). Subcommands: init, doctor, status,
digest, ticket/memory/history tools, `checklist audit|new|complete`, `distill`, `history purge` (transcript retention/deletion, preserves
`message_usage` by default, see PRIVACY.md), `backup` (SQLite online-backup of the persistent DBs to
gitignored `database/backups/<UTC>/`), `project use <name>` (writes the local `active_project`
setting and generates the project's files beside other projects'; `--clear` clears the setting only), `project clean
<name>|--all` (removes generated files, only right before a `git checkout` of a brain branch and on the user's word; refused
while a session of the project was active in the last 24 hours unless `--user-confirmed "<the user's words>"`, SIMP-D1-259;
back to branch mode: `--clear`, on the user's word `clean --all`, `git checkout <branch>`), `memory retire|restore|sweep|explain`, `bench`
(SIMP-D2-126), `project list`, `review-package`, `agents`, `cost` (SIMP-D1-079). Since 2026-09-06 (SIMP-D2-104) the CLI forces
UTF-8 stdout/stderr before dispatch — piped output in Git Bash was cp1252 (em dash 0x97, grep
reporting `Binary file matches`). `doctor.py` runs read-only health checks (43 check functions covering databases, memory stores, ref-file size ceilings, hooks, `agy tab anchor`, repo consistency, `file_index.db`, Hermes wiring, etc.) with per-check remediation, exit 1 when degraded;
six of them, since 2026-10-20 (SIMP-L3-062, plan step C9), are project-layer readiness checks (project manifest, brain python, relay, generated paths ignored, changeover, machine-level content), all OK on a machine in branch mode with no setting (memory #263);
two more since 2026-10-21 (SIMP-L3-050, plan step C14): statusline (WARN when `~/.claude/statusline.sh` differs from `scripts/statusline.sh`, never FAIL) and memory tree (`memory_tree.tree_status()`; since 2026-10-22, SIMP-D1-147, it reports state and WARNs only when memories stay unfiled on a built tree or the weekly upkeep failed, and, since `TREE_BUILD_READY` is set (SIMP-D1-172), when memories exist and no tree is built yet), both OK on a fresh clone;
`classify_onboarding` distinguishes fresh_clone from lost_config — the seam created by
untracking `database/config.json` (the root-cause bug: a committed
`onboarding_complete: true` made every fresh clone skip SETUP.md onboarding). Established
machines pulling the untrack commit lose their config.json; digest + doctor print the repair
(`init.py --mark-onboarded`). Since 2026-09-28 (SIMP-L3-002) only `projects.yaml` or recorded
ticket/memory rows count as an established machine — the session hooks create empty
`memory.db`/`tickets.db` on first launch, which had made a fresh macOS clone read as lost-config.
CI (`.github/workflows/ci.yml`): pytest + ruff on ubuntu/macos/windows × py3.10/3.12, plus a
live bare-checkout doctor assertion run AFTER the SessionStart digest hook (must exit nonzero
and say "fresh clone"), plus a `bootstrap` job (ubuntu + macos + windows in Git Bash, since SIMP-L3-050) that runs
`scripts/bootstrap.sh` twice and requires a healthy doctor and a venv hook interpreter, then
`scripts/readiness_check.sh`: the fixture project `tests/fixtures/readiness-project` registered,
switched on and off, doctor's project-layer lines OK both ways (refuses unless `machine: C1`).

**Initialize, macOS/Linux and since SIMP-L3-050 Windows** (SIMP-L3-005/002/003/004, 2026-09-28 — born from a buggy first macOS
setup on L3): the user clones, opens Claude Code and says "initialize"; the agent asks machine ID
and cron and runs `scripts/bootstrap.sh --machine <ID>` (SETUP.md "Initialize"): develop
checkout, Python ≥ 3.10 discovery (Apple's 3.9 skipped), venv + requirements + dev tools +
editable install, `projects.yaml`, repo-local simplex5 identity when none is set, init.py,
an embedding-model warm-up (`memory/embed_memory.py --content warm-up`, so the model downloads
during setup, not in the first recall hook), `scripts/setup_cron.sh` (one path-labelled managed
crontab block), mark onboarded, doctor. Idempotent: re-running repairs a
half-finished setup. Since 2026-10-21 (SIMP-L3-050) the same script is the Windows installer, run in Git Bash:
Python through the py launcher, `venv/Scripts/python.exe`, and `scripts/setup_windows_tasks.ps1` in place of
cron; the Windows hook arm runs `venv/Scripts/python.exe`, else `py`. Hooks run `venv/bin/python` with a `python3` fallback; agent shells are told
(CLAUDE.md/AGENTS.md macOS/Linux note) to run tools as `venv/bin/python`. Checklist scaffolds pick
venv/bin vs venv/Scripts by platform. Linux is verified by CI only (no local Linux on L3). Since 2026-09 the suite is hermetic by fixture: autouse conftest
isolation points memory_db/hook_state/conversation_db at tmp DBs and a session guard fails the run on any new
`database/*.db` (a test had leaked a live memory.db onto the bare CI checkout and doctor called
it lost-config — SIMP-D2-113). Every test git runs with `core.fsmonitor=false`, after 1,406
orphaned fsmonitor daemons (~5.3 GB) piled up on D2 (SIMP-D2-129). Deferred: full bootstrap state machine (SIMP-D2-028, do not start
without user) — the L3 `scripts/bootstrap.sh` is a plain idempotent script, not that state machine.

**Claude Code compatibility facts + ingest staleness alarm** (SIMP-D2-148/147, 2026-10-06 — born from
conversation ingest silently skipping the launch directory for 13 hours on 2026-10-05): the Claude Code
facts the brain leans on live in `_common.py` — `HARNESS_PROMPT_PREFIXES` (the usage-limit auto-continuation wordings, one list for
the hooks and the stored-row views) and `claude_project_folder` (every non-alphanumeric character of the
launch path becomes `-`; None past 200 characters). (`CLAUDE_CODE_VERIFIED_VERSION` and `doctor`'s `claude code`
version-drift warning were removed in SIMP-D1-320.) `simplex doctor` warns when the brain's own transcript folder resolves to nothing, and when
`conversation_history.db` is more than 15 minutes behind the transcripts (`conversation_ingest.ingest_health`,
shared with the session digest's `INGEST STALE` / `INGEST NOT FINDING THIS REPO` lines). The recall hooks and
the protocol gate skip task notifications and harness prompts; `push_guard` also gates the `Monitor` tool;
prompts typed mid-turn (`queued_command` attachments) are stored as user rows. The two gaps named here on 2026-10-06 (token usage stored once per content block, SIMP-D2-149;
subagent transcripts not ingested, SIMP-D2-150) were closed on 2026-10-13 by the token measure of
SIMP-D1-079.

**Ticket findings, merge, subject groups and epics** (SIMP-D2-155, 2026-10-07 — user decision after agents
created 56 bug tickets against 37 handled in three days, 35 of them split off a ticket being fixed): a
finding made while resolving a ticket is recorded ON that ticket (`ticket_update --finding`, shown as
F1, F2 …; states open / fixed / accepted_limit / wont_fix / moved) instead of minted as a new ticket.
Closure guard rule 3 denies `pending_user_verification` / `done` / `wont_fix` while a finding is open;
the exits are `--resolve-finding N --as …` (a note is required for a limit or a decline) and
`--promote-finding N` (an entirely new bug: its own ticket, recorded and not worked right away).
`ticket_merge.py CHILD --into PARENT` folds an existing ticket into another as one finding, leaves the
child at status `merged` with a pointer, carries a user-reported child's confirmation requirement to the
parent, and reverses with `--undo`. Tickets carry `subject` (kebab-case group) and `epic` (another
ticket's id); `ticket_list` gains `--subject`, `--epic`, `--group-by subject|epic`, `--epics` and
`--next N` (open bugs critical → low, oldest first — the order bug work is taken in). The session digest
prints open bugs by subject and open findings. tickets.db migration 4; level-3 code keeps working on a
migrated file but does not see findings or apply rule 3, so findings and merges are recorded in a
project's DB only once that project's branch carries this code.

**Consideration ticket type and the relevance test** (SIMP-D2-157, 2026-10-09 — user decision after one
project collected 76 agent-found bugs against 1 user-reported in eleven days, about half tied to test
content): a project's ref file says what in it is placeholder content, and what an agent finds is sorted
before it is recorded — a bug (a user of the final product would meet it whatever replaces the
placeholder), placeholder-only (one line in the report; no ticket, no finding, no fix), or a
consideration (seen on a placeholder, may still apply once real content replaces it). `consideration`
is a ticket type: `ticket_create --type consideration` needs `--subject placeholder-<what>`,
`ticket_update --type` re-types an existing ticket (a user-reported bug leaves `bug` only with
`--user-confirmed`; refused on a merged ticket), considerations never enter `--next`, and the session
digest and the statusline count them apart from open work (`Considerations: N (…)`, `N considerations`).
The implementer, verifier and reviewer reports carry Placeholder-only and Considerations lists; the
verifier stops at the acceptance criteria and sibling sweeps stay inside the delegated scope.
tickets.db migration 5 rebuilds the type CHECK; level-4 code reads, updates and closes consideration
rows but cannot create or filter them and counts them as open.

**Agent office** (`src/utils/agent_skills/agent_office/`, `office/`, `simplex office up|down|status`,
SIMP-D2-161, 2026-10-11): a page that shows what the running subagents are doing. Each subagent is a
pixel-art character at a desk, labelled with its type and its current step (the task is in the activity
log beside the room and in the label's tooltip), and it leaves when it really finishes, background
agents included. Agents beyond the eight free desks wait and are seated as desks free up. The page
prints only what real events say: upstream's random announcements and replies were removed. One Python process (standard library only) reads
subagent transcripts and state from Claude Code (`~/.claude/projects/<folder>/<session>/subagents/`), Antigravity 2.0/CLI/IDE (`~/.gemini/antigravity{,-cli,-ide}/brain/`), and Hermes Agent (`$HERMES_HOME/state.db`), serves
the committed ready-built page from `office/dist` with the images in `office/public`, and streams
events to it on 127.0.0.1 (default port 3333); no hook, no settings change, nothing stored, never
started on its own. The page is a trimmed and patched copy of W17ant/Claude-Office (MIT, commit
291e7608; origin and changes in `office/NOTICE.md`); Node is needed only to rebuild the page after
changing `office/src`. It is a brain feature, not a project, because it has to watch while another
project's branch is checked out.

**Fast mode** (SIMP-D1-208, 2026-11-05: user decisions): a `fast:` request builds an idea with one Opus-medium `prototyper` (brain) or `project-prototyper` (project) agent on its own `fast/<ID>-<slug>` branch in a git worktree at `<repo>/.work/<ID>/tree`, with no size, tests, lint, review or checklist. The ticket carries a fast mark (`tickets.fast_base`, migration v7, `--fast <sha>`): closure guard rule 4 refuses `done` and size S while it is set, the agent guard refuses a prototyper launch on a ticket without it, and the digest's `FAST (unchecked):` line and `ticket_list --fast` show what is unchecked. When the user keeps the build it is hardened by review-then-fix (delegated-work skill, section 7): sized M or L, the size's reviewer reads the whole fast diff against the user's confirming words and lists the missing tests, the size's implementer fixes and adds them, the rechecker confirms, at most 2 rounds; a verdict 'not a sound base' rebuilds it through the normal process. "drop it" deletes the branch and closes the ticket wont_fix.

**Delegated-work protocol, agent guard and the token measure** (SIMP-D1-079, 2026-10-13: user
decision after phase 1 of one project ran under a plugin whose git-ignored progress file took 67
rulings and about 25 deferred findings, of which one decision reached memory.db): when work is
handed to subagents, tickets.db and memory.db are the only record (CLAUDE.md "Delegated Work"). The
procedure is the `delegated-work` skill in `.claude/skills/delegated-work/` (since SIMP-D1-200,
2026-11-04: every delegated ticket sized S, M or L first; S built by `implementer-s` with no review,
M built in one go by `implementer-m` and reviewed once by `code-reviewer-m`, L at most 3 pieces by
`implementer-l` with a final review by `code-reviewer-l`; pieces strictly in order; fix rounds capped
at 2, re-checked by `rechecker`; briefs with Why, Who else uses this, Earlier pieces and a Seen, not
touched report section; since 2026-11-10 also The failure on bug tickets (SIMP-D1-228), Later pieces
on L with a conflict table written from the later piece's needs (SIMP-D1-229), a bug fix's test shown
failing first in every implementer, and a brief self-check that reads the brief as its reviewer
(SIMP-D1-226); the size variants carry the models, Haiku high for S and the rechecker,
Opus medium for M, Opus high for L; three brief templates; since SIMP-D1-202, 2026-11-04, the
agent guard enforces the size on sized launches: a sized agent is refused when its ticket has no size
or one its variant does not serve, or when it names no ticket); parts
of it are adapted from Superpowers 6.4.1 (MIT), and that plugin is switched off for this repo in
`.claude/settings.json`. Papers (briefs, reports, diff packages) live in
`<repo>/.work/<TICKET-ID>/` of the ticket's own checkout, ignored by git (SIMP-D1-088, 2026-10-15; config key `work_dir` moves every folder under one root), never cleaned automatically;
`simplex review-package` writes the diff for a review there. `agent_guard.py` (PreToolUse on
`Agent|Write|Skill`) refuses a launch that sets its own model or effort and an agent type with no
definition file (`Explore`, `Plan`, `claude-code-guide`, `browser` and `image-generator` excepted; since SIMP-D1-234, 2026-11-09, `.claude/agents/Explore.md` and `Plan.md` override the built-ins at opus medium, tested in a fresh session), since SIMP-D1-202 a sized agent that names no ticket or whose ticket has no size or one its variant does not serve, since SIMP-D1-196 (2026-11-09) a launch whose prompt or brief file (a named `.md` under a scratch root with `brief` in its name) names a report file Claude Code refuses (a `.md` name starting with report, summary, findings or analysis) and a subagent Write of such a file, with the safe name `out-<name>`, and since C12a (SIMP-D1-131) a
generated `<project>--` agent or skill of a project other than the session's own (every one in a
branch-mode session), logs every launch to hooks.db `agent_launches` (`simplex agents` shows the log)
and every Skill call to `hook_events`, and keeps the Write-tool calls of report-only agents
(`Write` without `Edit`) inside the scratch root; a file written through a shell is not seen. The
protocol gate gained two checks: a demand for
dispatch notes after 3 agent launches with no ticket write, and a demand for a `HAND-OVER:` note
plus `/clear` when a piece is completed in a context of 500,000 tokens or more (config
`clear_context_tokens`), a completed piece being a commit that `evidence_capture.py` recorded in hooks.db `evidence`
(a new `commit` kind), a ticket resolved, or a ticket newly parked; the session digest shows the newest hand-over note on a `RESUME:` line.
Token measure: `message_usage` counts one row per API response (conversation_history.db migration
5: `message_id`, `agent_id`, `agent_type`, `ticket`, `counted`; repeats flagged, never deleted),
subagent transcripts are ingested for their usage under the parent session, and `simplex cost`
shows tokens per session, per agent and per ticket. A machine updated from before the measure runs
`simplex history ingest --force` once so the figures of its on-disk transcripts are exact.
A forced ingest re-reads every transcript still on disk, so a session removed with
`simplex history purge` comes back unless its JSONL file was deleted first (PRIVACY.md).

**Project layer, step C6: the project setting** (SIMP-D1-121, 2026-10-20; the group plan, completed on
2026-10-22 and archived outside the repo; spec `docs/project-layer-spec.md` 1.7, 3.10, 4.4).
`project_resolver.get_active_project()` answers in order: the session's stamp in hooks.db (hooks pin
their session with `use_session`), `SIMPLEX_PROJECT`, the local `active_project` in
`database/config.json`, the brain branch. The SessionStart stamp records the project and the hook
exports `export SIMPLEX_PROJECT=<name>` through `CLAUDE_ENV_FILE` only when the setting is set, so
branch mode is unchanged. The digest adds a `Project:` line and the project's `simplex-systems.md`
in setting mode; protocol_gate adds `[setting-drift: …]` (every prompt) and `[setting-invalid: …]`
(once). `simplex project use <name>` / `--clear` writes the setting and never runs `git checkout`;
doctor reports the setting and branches tracking `config.json`; the status line reads the setting.
Since SIMP-D2-211 (2026-11-16) a tab (one running Claude Code, recognised by the undocumented
`CLAUDE_PID`) keeps its project across `/clear` and a compaction: its record in hooks.db
(`pid-<CLAUDE_PID>` / `process`: `current`, a waiting switch `pending`) decides a new session's
project, and a session with no project keeps none whatever the setting says. `simplex project use`
run inside a tab (`! simplex project use <name>`, or by the agent) also writes that tab's waiting
switch, taken at its next `/clear`; in a separate terminal it changes only what new sessions start
on, and a fresh `claude` starts on the last project switched to. `[setting-drift: this tab moves to
<name> at /clear]` shows only in the tab with a switch waiting, the status line adds `· moves to
<name> at /clear` there, and doctor's `tab project` check warns when the newest `/clear` had no
usable `CLAUDE_PID` (`pid=missing`). A waiting switch survives a compaction; a `/resume` in that tab,
or closing it, forgets it.
Since SIMP-D1-260 a Hermes session keeps its own project in hooks.db (`hermes_project`, keyed on its
Hermes session id; a delegated child follows its parent's live), starts with no project, and never reads the
setting: the resolver, the relay, the agent guard and the digest's stamp all answer from that record, and a
session open before records existed answers from its SessionStart stamp until a record is written.
`simplex project use <name>` / `--clear` run inside a Hermes session rewrites only that record, at once
(refused in a delegated child; the shared setting is never written there), the protocol gate then demands
the new project's ref file and prints no setting drift for it, and `simplex project clean` counts a Hermes
session for its record's project. Since SIMP-D1-341 (2026-12-28, Option B2, memory SIMP-M-D1-425)
Antigravity CLI sessions follow the exact same per-session isolation model in hooks.db (`agy_project`,
keyed on `ANTIGRAVITY_CONVERSATION_ID`; delegated subagents follow `ANTIGRAVITY_ROOT_CONVERSATION_ID` /
`follow` rows up to 5 hops and cannot switch): new tabs start with no project, pre-existing stamped tabs
inherit their SessionStart stamp, `simplex project use <name>` / `--clear` switches only that tab live
without touching `database/config.json`, `antigravity_hooks.py` propagates conversation ids and writes
subagent `follow` rows, the resolver (step 0b), relay, agent guard, digest, protocol gate, and
`simplex project clean` all read `agy_project`, and `scripts/agy_statusline.sh` displays only that
session's project (`PROJECT <name> (session)` or `PROJECT none (brain)`). Since SIMP-D1-348 (2026-12-30),
Antigravity CLI tabs persist their active project across `/clear` and `/resume` via a dedicated `agy_tab`
pointer row in `database/hooks.db` (keyed on the interactive `agy` ancestor process; synced on root
`SessionStart` and root `PreInvocation` turn 0; checked by `doctor.py`'s `check_agy_tab_anchor`), and
root `SessionStart` (`antigravity_hooks.py` -> `session_digest.py --hook --agy-inline-ref`) emits 2-step
`injectSteps` placing the static formatted ref file first (`refContext`, `<= 46,080` UTF-8 bytes, falling
back to `mode="read"` with `budget_label` above that) and the dynamic digest second (`additionalContext`).

**Project layer, step C7: the hook relay** (SIMP-D2-177, 2026-10-20; spec sections 3.1-3.3, 4, 5).
`src/utils/agent_skills/project_relay/`: `core.py` (agent-neutral: manifest hooks validation, commands
run in order under `-S` brain-python, project-python or an allow-listed `.exe` program, first block ends
the chain, timeouts kill the whole process tree, every failure fails open with a `[project-hook: …]`
marker, repeat per command, hooks.db logging, output within the 9,500-unit hook-text budget),
`claude_code.py` (the translator and hook entry, registered on all six events incl. SubagentStop),
`generated.py` (reads the edit-tool list per project from `database/generated.json`, which C8 writes),
`fastcheck.py` (the standard-library stamp and MCP-edit check shared by the relay, the ticket gate and
evidence capture). Inert unless the session started with the project setting: it exits in about 12 ms
over a bare Python start otherwise, and never runs in branch mode. The ticket gate and evidence capture
run for every MCP tool (an exact plain-tool group plus an anchored `^mcp__` group) and count one as an
edit from the session's generated list. Since plan step C13b the gate holds no project's tool names: a
server's `read_only:` key (a tool of `edits:` to the values of its `action` argument that only read) goes into
the generation record as `read_only_actions`, and the gate and evidence capture skip such a call (the same
union as the edit lists); an engine's MCP edit is gated only while its project is generated or is the
session's own. develop gained the
generic `project-implementer` agent.

**Project layer, step C8: the generator** (SIMP-D2-179, 2026-10-20; spec sections 3, 6, 7).
`simplex project use <name>` refuses a project whose old brain branch still carries more than its
systems.md section or shares no history with develop (`project_relay/changeover.py`; a manifest or an
archived branch lifts both), validates the whole manifest (`manifest.py`) and generates its agents
(`.claude/agents/<project>--<name>.md`), skills, `.mcp.json` servers and `settings.local.json` keys
(`generator.py`), recording exactly what it added in `database/generated.json` and writing the setting
last, with every step undone on a failure. Since C12a (SIMP-D1-131) several projects are generated side
by side, each session uses only its own project's agents and skills (the agent guard refuses the others', and every one in a branch-mode session),
`--clear` clears the setting only and is, with `use <other>`, all leaving a project needs; `simplex project clean
<name>|--all` removes generated files, only right before a `git checkout` of a brain branch and on the user's word, and
refuses while a session of that project was active in the last 24 hours unless `--user-confirmed "<the user's words>"`
(SIMP-D1-259); the way back to branch mode is `--clear`, then on the user's word `clean --all`, then `git checkout <branch>`. The digest reads the project's
systems file from the manifest's `systems:` key and adds a `GENERATED FILES DIFFER:` line when the
record has drifted; doctor has a `generation record` check.
Since C13a (SIMP-D1-139) `simplex project add <name> --path <dir> --prefix <PFX>` registers a new project with no
brain branch: a `projects.yaml` entry with no `branch:`, and its ref file, `simplex-systems.md` and ticket database
created in its own folder when missing; doctor accepts a branchless entry. C13 migrates existing projects the same way
and archives their brain branches.

**Checklist agent pass** (SIMP-D1-110, 2026-10-20). After a checklist is written the agent runs it first: the
`checklist-pass` skill (`.claude/skills/checklist-pass/`: procedure, verifier brief, `make_brain_sandbox.sh` for a
copy cut off from live data and the runner) and `simplex checklist marks <results.json>`, which puts the results
into the dashboard's checklist runner as marks (merge, never over the user's), for any project's checklist.
Evidence lives only in the runner: `git_commit.py commit` refuses an added `[agent]` line in a checklist, and
`simplex checklist audit` and the digest's `Pending checklists:` line flag one. Since SIMP-D1-347 (SIMP-M-D1-430),
`git_commit.py commit` also checks newly added lines under `testing/` for local `projects.yaml` project content
(preserving the project-branch exemption) and local home/checkout/non-C-drive paths (allowing `~/...` and
placeholder names/usernames).

**Dashboard** (`dashboard/`, moved in 2026-12-05, SIMP-D2-241). The browser dashboard (`simplex-dashboard`:
Board, Devlog, Concepts, Research, checklist runner, memory review, captures, the Chrome capture extension) was a separate repo
with its own DASH tickets; `git subtree add` brought it with its history. Its stdlib server imports its own
checkout's brain code (`BRAIN_ROOT` is `dashboard/`'s parent, no `SIMPLEX_MIND_ROOT`); `web/dist` is committed;
`data/` (token, marks, captures, settings) is git-ignored, and the launcher copies an old clone's `data/` once.
`simplex checklist marks` finds the runner in the checkout, not through projects.yaml. Its server tests run in the
brain's pytest. Rules: docs/rules/650-dashboard.md. Its pre-move checklists are in the brain's `testing/`; each machine copies
its DASH tickets into SIMP tickets and unregisters the old project; the old repo is archived once every machine has moved.

**Local CI** (SIMP-L3-059, 2026-10-20). GitHub Actions CI runs only by its manual button, since the private
repo's minutes are billed (macOS 10x, Windows 2x; about 130 billed minutes per push). Each machine runs
`simplex ci` for its own OS (`local_ci.py`): a fresh clone of HEAD, ruff, pytest and the bare-checkout doctor check
(`--bootstrap` adds the installer and the readiness check, on every OS since SIMP-L3-050), posted as the GitHub commit status `local-ci/<macos|linux|windows>` through
`gh`. `simplex ci status` shows the three, and `git_commit.py merge-master` refuses unless all three are green on
develop's commit (`--skip-ci-check` overrides, recorded in the merge commit). A commit that changes only docs/**, testing/** or top-level *.md keeps the marks of the newest commit before it that is green on all three. Doctor warns when gh is not logged in.

**Modes (SIMP-D2-206, 2026-11-16):** every task runs in Quick (the default: the agent builds directly, no
review agents, no checklist, the user's word closes), Careful (the sized, reviewed, checklisted process;
typed by the user, or raised by the agent only for a database schema or migration change, a hook or
guard, a merge to master, or a deletion), Debug (cause shown before any change) or Talk (no changes).
The user switches by starting a message with the mode word; the footer of every reply names the mode
and the words that change it, replacing the Commands line and the typed prefixes. Instruction text
(CLAUDE.md and AGENTS.md, section Modes); since SIMP-D2-207 the hooks print the mode marker and doctor's result.
Fast mode is being retired (SIMP-D2-208). Since 2026-11-30 (SIMP-D2-228, 229, 230) the footer has a
`quick (you typed it)` line, the careful line reads 'an agent builds it, reviewed from size M up, with a checklist
when you would see the change', a raise to Careful shows in the mode line from the reply that announces it, and
two things come before a reply's answer: **Latest:** in a session's first reply (also after `/clear`) and the
misread line after a pushback. Since 2026-12-27 (SIMP-D2-312) the footer also always includes
`project: <active project> / none (brain)` right above `status:` so desktop access without a statusline sees
the active project.

**Mode marker and doctor hooks (SIMP-D2-207, 2026-11-16):** three terminal markers for the modes.
The protocol gate reads the start of the message's first line: a mode word (not in capitals, so a
pasted `DEBUG:` log line does nothing) followed by a colon or the end of the line prints `[mode: <word> - you typed it]` and stores the mode in hooks.db `mode`;
the word followed by anything else prints `[mode: unchanged - …]` and switches nothing. The ticket
gate warns once, never blocks: `[mode: talk - this edit is outside talk mode]` on an edit in talk,
and `[mode: <file> is on the careful list - size the ticket, or the user types quick]` on an edit of
a registered hook script, `.claude/settings.json` or `tickets/ticket_db.py` when no ticket touched
this session in the brain's tickets.db carries a size (an old tickets.db with no size column gives
no warning); it also flags a brain edit in hooks.db
`brain_edit`. The Stop hook `doctor_stop.py` runs doctor (all but the local-ci network check) after
every reply in a brain session, and after a reply that edited a brain file in a project session (the
flag is cleared only after doctor ran), and
prints `[doctor: healthy, N warnings]` or `[doctor: DEGRADED - <checks>; run simplex doctor]`.

**pixelbrowse skill (SIMP-L3-083, 2026-12-03):** a brain skill (`.claude/skills/pixelbrowse/`) that reads a
web page or PDF as screenshots: `src/utils/agent_skills/pixelbrowse.py` runs `pixelshot` from PixelRAG
(StarTrail-org, Apache-2.0), installed per machine with `uv tool` pinned to an upstream commit (PyPI's 0.4.0
captures only the first screen of Wikipedia-like pages), with 1568-px strips and PDFs at 120 dpi, into the
ticket's `.work/<ID>/pixelbrowse/`. It finds Playwright's browser itself (pixelshot's own search misses the
current macOS layout). For layout-heavy pages and sessions with no web-fetch agent; about 2.5x the tokens of a
page's text, far below its raw HTML. Doctor's `pixelbrowse` line is INFO when the tools are not installed.
Since 2026-12-03 it also saves each web page's text as `text.md` beside the strips (`--no-text` skips it):
a sticky header or cookie banner is drawn on every strip and hides what lies under it (SIMP-L3-083 F1, seen on
xometry.com).
PixelRAG's visual search index is not used.

**Antigravity CLI statusline (SIMP-L3-088, 2026-12-07; SIMP-D1-341, 2026-12-28):** `scripts/agy_statusline.sh`
is a bash port of `scripts/statusline.sh` for the Antigravity CLI (`agy`); its live copy is
`~/.gemini/antigravity-cli/statusline.sh`. It reads the status JSON `agy` passes on stdin (model and effort,
context window, cost, quota, agent state, subagent and task counts) and shows the active simplex_mind
project, the branch and the ticket counts beside them. Since SIMP-D1-341 it resolves the active project
per session exclusively from `database/hooks.db` (`agy_project` following up to 5 `follow` hops, else the
session's `SessionStart` stamp fallback; never `database/config.json` or git branch), caching per session
for up to 2 s with immediate invalidation whenever `hooks.db` or `hooks.db-wal` updates so live
`simplex project use` / `--clear` switches show on the next render. It makes no network call; its state
and cache files sit in `/tmp` and `~/.cache/agy-statusline/` (`%LOCALAPPDATA%\Temp` on Windows). Tests:
`tests/test_agy_statusline.py`.

---

## Retired Systems

**Subconscious** (retired 2026-10-27, SIMP-D2-197, user decision; why: its two live review pieces
repeated CLAUDE.md's always-on "Before you send" items, and its weekly audit cost model calls every
Sunday): context-triggered reasoning-piece injection, made of a piece library (SIMP-L1-019; retired
on 2026-10-27 and archived outside the repo on 2026-11-30), a keyword-only UserPromptSubmit hook (`subconscious_recall.py`), a
derived index with a personal keyword overlay (SIMP-D1-045/046), and from 2026-09-27 a weekly paid
miss audit that labelled real prompts with headless `claude -p` and queued trigger proposals
(SIMP-D2-130, which also moved corrections and bug reports to always-on CLAUDE.md rules). The
engine, the hook, `simplex subconscious index|audit`, the cron line and
`SimplexMind-SubconsciousAudit` task (the setup scripts now remove them), the digest's
`## Subconscious` section, the protocol gate's candidates check and doctor's two checks were
removed, and the machine-local leftovers
(`subconscious_index.json`, `subconscious_audit_state.json`, `subconscious_keywords.json`,
`logs/subconscious_audit*.log`) are read by nothing.

**Per-project memory stores** (SIMP-D1-180, 2026-10-31): each project's memories in
`<project>/database/memory.db`, simplex_mind's in `database/memory.db`, the user's working rules in
`database/memory/you.db`; text memory ids `<PREFIX>-M-<MACHINE>-NNN` with old numbers still
resolving; recall over every scope weighted current 1.0, you 0.7, other projects 0.6, and a
project named in the prompt or the last three turns at 1.0; `simplex memory split` converts a
computer once; `commit_db: true` projects commit their databases with a merge driver
(`simplex project db setup|pull|status`).
