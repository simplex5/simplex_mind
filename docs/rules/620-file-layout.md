# 620 File layout: where things live

Rule file 620 of the index in AGENTS.md / CLAUDE.md. Read it whole before the work it covers.

- Each tool's file, purpose and flags are in `src/utils/agent_skills/manifest.md`: one long row per tool,
  about 100,000 characters in all. Look a tool up; never read it whole.
  ```bash
  grep -F 'simplex backup' src/utils/agent_skills/manifest.md             # one tool's row, by command, file name or word
  awk -F'|' 'NF>4 {print $2 "|" $3}' src/utils/agent_skills/manifest.md   # every tool with its file (about 80 lines)
  ```
- Check the manifest before writing a new script; a new tool needs a test.

```
simplex_mind/                          ← the brain repo; agents are launched here
├── AGENTS.md                          ← CLI-agnostic agent instructions (Antigravity CLI, Codex, Cursor, Windsurf, Hermes)
├── CLAUDE.md                          ← Claude Code mirror of AGENTS.md
├── PRIVACY.md                         ← what is stored, where, how to remove it
├── projects.yaml                      ← project names → paths (local, git-ignored; rule 120)
├── pyproject.toml                     ← the `simplex` entry point, pytest and ruff config
├── docs/                              ← rules/ (these rule files), repo_consistency.yaml, project-layer-spec.md, hermes-setup.md, HERMES-GAPS.md
├── logs/                              ← job journals: conversation_ingest.log, memory_sweep.log (git-ignored; not the memory logs)
├── .github/workflows/ci.yml           ← cloud CI, manual button only (it costs); the CI that runs is `simplex ci`
├── .agents/
│   ├── hooks.json                     ← Antigravity CLI hook registrations (routes all 5 events through `antigravity_hooks.py`)
│   ├── skills.json                    ← Antigravity CLI skill discovery (points entries at `.claude/skills/`)
│   ├── rules/agents-overflow-*.md     ← generated continuation chunks of `AGENTS.md` (<24,000 B each; `simplex agents sync`)
│   ├── model_map.json                 ← Antigravity CLI exact-model/tier and tool map for `.agents/agents/` (`simplex agents sync`; optional git-ignored `model_map.local.json` for local `<project>--` overrides)
│   ├── custom/trinity.md              ← Antigravity-only read-only sparring partner instructions (`simplex trinity` / `agy_trinity.py`, `Claude Opus 5.5 (High)`)
│   └── agents/                        ← generated Antigravity CLI subagent definitions (`subagent: true`, `mainAgent: false`, native tools; exact-pinned roles omit `model:` and embed `[Antigravity Model: <name>]` in `description`, enforced by `antigravity_hooks.py`, while legacy tier roles keep `model:`); `<project>--<name>.md` emitted by `simplex project use` (git-ignored)
├── .claude/
│   ├── settings.json                  ← hook registrations (every "hook" below; the project relay on six events, idle until a project with a manifest is on); reads and edits under ~/projects/**/.work allowed
│   ├── agents/                        ← one file per subagent, the only place a model or effort is set (never xhigh or max; Haiku never below high, except price-checker at low; rule 420); plus verifier and researcher; Explore and Plan pin the built-in agents; a project's own agents are generated as <project>--<name>
│   ├── skills/delegated-work/         ← the delegated-work procedure and its three brief templates
│   ├── skills/checklist-pass/         ← the agent pass over a checklist: procedure, verifier brief, brain sandbox script
│   ├── skills/checklist-authoring/    ← the Checklist Authoring Protocol, 16 rules
│   └── skills/pixelbrowse/            ← read a web page or PDF as screenshots (runner: src/utils/agent_skills/pixelbrowse.py)
├── .hermes/
│   ├── model_map.json                 ← Hermes Agent model/effort map for `.hermes/agents/` (`simplex agents sync`; optional git-ignored `model_map.local.json` for local `<project>--` overrides)
│   ├── agents/                        ← generated Hermes subagent definitions (`model`, `provider`, `reasoning_effort` <= `high`); `<project>--<name>.md` emitted by `simplex project use` (git-ignored)
│   └── skills/                        ← Hermes-tailored copies of the brain skills (`delegated-work`, `checklist-pass`, `checklist-authoring`, `pixelbrowse`); `<project>--<name>/` emitted by `simplex project use` (git-ignored)
├── tests/                             ← pytest, hermetic: temp databases; a run fails if a test creates a *.db under database/
├── scripts/                           ← bootstrap.sh (initialize, every OS), readiness_check.sh, setup_cron.sh and setup_windows_tasks.ps1 (ingest every 5 min, MemorySweep Sun 04:30), hermes_setup.py, hermes_roles.py, agy_statusline.sh and statusline.sh (reference copies; AGENTS.md / CLAUDE.md, Guardrails); stress/ (the old-versus-new stress test, its README has the steps)
├── office/                            ← the agent office page: src/ (React), public/ (images), dist/ (committed build; Node only to rebuild)
├── dashboard/                         ← the browser dashboard (rule 650): server/ (stdlib Python, tests in pytest), web/ (React; dist/ committed), bin/simplex-dashboard, extension/, design/; data/ git-ignored
├── testing/                           ← manual-test checklists by day (develop only; merge-master strips it)
├── database/
│   ├── memory.db                      ← simplex_mind's memory store (a project's is <project>/database/memory.db)
│   ├── memory/
│   │   ├── memory.db                  ← the combined memory file until `simplex memory split --apply` (then archive/)
│   │   ├── you.db                     ← the user's working rules (scope you)
│   │   ├── MEMORY.md                  ← curated notes (rule 320)
│   │   ├── systems.md                 ← the system inventory
│   │   ├── archive/                   ← archived combined `memory.db` backup after `simplex memory split --apply` (kept by design, git-ignored)
│   │   ├── split-work/                ← temporary staging runs from `simplex memory split` (git-ignored; safe to delete once the split is checked; `simplex doctor` reports leftovers as INFO)
│   │   └── logs/                      ← daily logs (YYYY-MM-DD.md)
│   ├── config.json                    ← local onboarding and config state (never committed)
│   ├── tickets.db                     ← the brain's SIMP tickets (a project's are in <project>/database/tickets.db)
│   ├── conversation_history.db        ← conversation transcripts and token usage
│   ├── hooks.db                       ← hook state, event log, verification evidence, agent launch log, recall log/misses, memory audit toggle & reviews (runtime, git-ignored)
│   ├── file_index.db                  ← local per-file SQLite index of tracked files, roles, summaries, critical-word tags, chains, and audit hits (git-ignored)
│   ├── file_keep.json                 ← the file sweep's folder rules, runtime paths and keep entries (committed; rule 640)
│   ├── file_sweep_state.json          ← the file sweep's queue, last run and machine-local keeps (git-ignored)
│   ├── backups/                       ← `simplex backup` snapshots (git-ignored)
│   └── ARCHITECTURE.md                ← database schema docs
├── src/simplex_cli/                   ← the installable `simplex` command
└── src/utils/agent_skills/            ← the tools: one file per `simplex` command or hook
    ├── manifest.md                    ← the inventory of every file here
    ├── memory/                        ← memory tools (`memory_audit.py`, `memory_set_importance.py`, …); session_digest.py (SessionStart hook), protocol_gate.py and memory_recall.py (UserPromptSubmit hooks); hook_state.py → hooks.db
    ├── tickets/                       ← ticket tools; pretooluse_gate.py is the ticket-gate hook; closure guard, findings and merge in ticket_db.py
    ├── conversation/                  ← history tools; conversation_ingest.py (with hermes_ingest.py and hermes_cli.py) is the Stop/session-end hook and the cron job
    ├── project_relay/                 ← the project hook relay: claude_code.py is the hook entry, generated.py reads database/generated.json
    ├── pixelbrowse.py                 ← the pixelbrowse skill's runner: pixelshot with a browser found on every OS
    ├── file_sweep.py                  ← `simplex files`: which files nothing uses, the weekly queue, the archive mover (rule 640)
    ├── repo_consistency.py            ← `simplex files roles|chains|audit`: tracked-file roles, consistency rules, and file-chain couplings (`docs/repo_consistency.yaml`)
    ├── file_index.py                  ← `simplex files sync|query|tag|summarize`: per-file SQLite index DB (`database/file_index.db`), deterministic auto-tagging/summaries, and on-demand LLM summarization
    ├── evidence_capture.py            ← PostToolUse hook: edits, test, lint and build runs, commits, rule-file reads → hooks.db
    ├── verification_stop.py           ← Stop hook: [verify-gate] when code edits outlive the last passing test run
    ├── doctor_stop.py                 ← Stop hook: [doctor: healthy, N warnings] or [doctor: DEGRADED - ...] after every reply with no project active, and after a brain edit in a project session
    ├── push_guard.py                  ← PreToolUse hook: brain pushes of master and develop only; in project repos no force-push, delete, other remote or `--all`, and only what the ref file's `- Pushing:` line allows
    ├── pip_guard.py                   ← PreToolUse hook: no installs into the brain's venv, no --user or system-Python installs
    ├── rm_guard.py                    ← PreToolUse (+ PermissionRequest in Claude Code) hook: denies destructive deletes without confirmation (a wildcard after a variable, the working folder or above, a subshell)
    ├── private_data_guard.py          ← PreToolUse hook: no read, search, edit or shell call that names a project's private folder
    ├── quick_loop_guard.py            ← PreToolUse hook: Quick-mode same-check circuit breaker (blocks code edits/checks after 3 consecutive failures of the same check in one turn; `quick_failure_threshold`)
    ├── agent_guard.py                 ← PreToolUse hook: agent launches (own model or effort, no definition file, wrong size, another project's agents, blocked report paths); logs launches; keeps report-only agents' writes in .work/
    ├── antigravity_hooks.py           ← Antigravity CLI lifecycle adapter invoked by `.agents/hooks.json` (translates camelCase payloads and native tool names into the 15 hook scripts)
    ├── antigravity_agents.py          ← `simplex agents sync [--check]`: generates `.agents/agents/*.md`, `.agents/rules/agents-overflow*.md`, and (via `hermes_agents.py`) `.hermes/agents/*.md` from `.claude/agents/*.md`, `model_map.json`, and `AGENTS.md`
    ├── agy_trinity.py                 ← Antigravity-only `simplex trinity` runner (`ask` / `conclude`) driving headless `agy --model claude-opus-5-5-high --mode plan` with `.agents/custom/trinity.md`
    ├── headless_llm.py                ← configurable headless CLI backend (`claude`, `agy`, `hermes`, `codex`) for manual spending tools (`distill`, `bench`, `memory eval judge`, `files summarize`)
    ├── hermes_agents.py               ← Hermes Agent role generator/sync (`simplex agents sync` / `scripts/hermes_roles.py`); called by `project_relay/generator.py` on `simplex project use`
    ├── hermes_bridge/                 ← Hermes Agent hook adapters, `wiring.py`, `doctor_checks.py`, `sweep_roots.py`, `delegation/` plugin, and `tui_widgets/simplex.mjs` widget (installed via `scripts/hermes_setup.py --apply`)
    └── rule_guard.py                  ← PreToolUse hook: a covered call waits until its rule file was read whole since the latest SessionStart (triggers in its RULES table)
```

- Files that leave the repo go to `simplex_archive`, a plain folder beside the checkout and outside it
  (`archive_dir` in `database/config.json` moves it). It is never a git repository and never uploaded;
  its INDEX.md lists what came from where (rule 640).
