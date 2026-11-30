# 620 File layout: where things live

Rule file 620 of the index in CLAUDE.md. Read it whole before the work it covers.

The layout, and the rules no other section of this file states. Each tool's file, purpose and
flags are in `src/utils/agent_skills/manifest.md`: one long row per tool, about 100,000 characters
in all, so look a tool up instead of reading the file whole.

```bash
grep -F 'simplex backup' src/utils/agent_skills/manifest.md             # one tool's row: search by command, file name or word
awk -F'|' 'NF>4 {print $2 "|" $3}' src/utils/agent_skills/manifest.md   # every tool with its file (about 80 lines)
```

```
simplex_mind/                          ← brain repo (Claude launches here)
├── CLAUDE.md                          ← this file — agnostic base instructions
├── AGENTS.md                          ← Codex/Cursor/Windsurf instructions
├── PRIVACY.md                         ← what is stored, where, how to remove it
├── projects.yaml                      ← maps project names → paths (local, gitignored)
├── subconscious/                      ← retired reasoning pieces, kept for reading in archive/ (SIMP-D2-197)
├── pyproject.toml                     ← `simplex` CLI entry point, pytest/ruff config
├── docs/                              ← project-layer-spec.md (the project layer), handover/, plans/
├── logs/                              ← job journals: conversation_ingest.log, memory_sweep.log (gitignored; not the daily memory logs)
├── .github/workflows/ci.yml           ← cloud CI, manual button only (cost, SIMP-L3-059); the CI that runs is `simplex ci`
├── .claude/
│   ├── settings.json                  ← hook registrations: every file marked "hook" below (the project relay on six events, inert until a project with a manifest is switched on); Superpowers plugin off; reads and edits under ~/projects/**/.work allowed
│   ├── agents/                        ← one definition file per subagent, the only place a model or an effort is set: the agents Delegated Work names, plus `verifier` and `researcher`, and `Explore` and `Plan`, which pin those built-in agents' model and effort (SIMP-D1-234); a project's own agents are generated from its manifest as <project>--<name>
│   ├── skills/delegated-work/         ← the delegated-work procedure (S/M/L sizing, strict sequence, two-round fix cap) and its three brief templates (loaded when used)
│   ├── skills/checklist-pass/         ← the agent pass over a checklist: procedure, verifier brief, brain sandbox script
│   └── skills/checklist-authoring/    ← the Checklist Authoring Protocol: the 16 rules, loaded when a checklist is written
├── tests/                             ← pytest suite, hermetic: temp databases, and the run fails if a test creates a *.db under database/; a new tool needs a test
├── scripts/                           ← bootstrap.sh (initialize on every OS, SETUP.md "Initialize"), readiness_check.sh, setup_cron.sh and setup_windows_tasks.ps1 (ingest every 5 min, MemorySweep Sun 04:30), statusline.sh (reference copy, see Guardrails); stress/ (the old-versus-new stress test, its README has the steps)
├── office/                            ← agent office page: src/ (React), public/ (images), dist/ (committed bundle; Node only to rebuild)
├── testing/                           ← manual-test checklists by day (develop only; stripped from master by merge-master)
├── database/
│   ├── memory.db                      ← simplex_mind's own memory store (each project's is <project>/database/memory.db)
│   ├── memory/
│   │   ├── memory.db                  ← the combined memory file until `simplex memory split --apply` (then archive/)
│   │   ├── you.db                     ← the user's working rules (scope you)
│   │   ├── MEMORY.md                  ← curated persistent memory
│   │   ├── systems.md                 ← system inventory
│   │   └── logs/                      ← daily logs (YYYY-MM-DD.md)
│   ├── config.json                    ← local onboarding/config state (never committed)
│   ├── tickets.db                     ← brain (SIMP) tickets — each project has its own <project>/database/tickets.db
│   ├── conversation_history.db        ← conversation transcripts + token usage
│   ├── hooks.db                       ← hook session state + event log + verification evidence + agent launch log (runtime, gitignored)
│   ├── backups/                       ← `simplex backup` snapshots (gitignored)
│   └── ARCHITECTURE.md                ← database schema docs
├── src/simplex_cli/                   ← installable `simplex` CLI (pip install -e .)
└── src/utils/agent_skills/            ← the tools: one file per `simplex` command or hook
    ├── manifest.md                    ← the inventory of every file here (look-ups above)
    ├── memory/                        ← memory tools; session_digest.py (SessionStart hook), protocol_gate.py and memory_recall.py (UserPromptSubmit hooks); hook_state.py → hooks.db
    ├── tickets/                       ← ticket tools; pretooluse_gate.py is the ticket-gate hook; closure guard, findings and merge live in ticket_db.py
    ├── conversation/                  ← conversation history tools; conversation_ingest.py is the Stop hook and the cron job
    ├── project_relay/                 ← the project hook relay (docs/project-layer-spec.md): claude_code.py is the hook entry, generated.py reads database/generated.json
    ├── evidence_capture.py            ← PostToolUse hook: edits + test/lint/build runs + commits -> hooks.db evidence
    ├── verification_stop.py           ← Stop hook: [verify-gate] nag when code edits outlive the last passing test run
    ├── doctor_stop.py                 ← Stop hook: [doctor: healthy, N warnings] or [doctor: DEGRADED - ...] after a reply (every reply with no active project; after a brain edit in a project session)
    ├── push_guard.py                  ← PreToolUse hook: denies pushes of brain branches other than master/develop, and in registered project repos every force-push and delete, a push to a remote other than `origin` or `--all`, and any push the ref file's `- Pushing:` line does not allow
    ├── pip_guard.py                   ← PreToolUse hook: refuses package installs into the brain's venv and --user / system-Python installs
    ├── rm_guard.py                    ← PreToolUse + PermissionRequest hook: denies a delete Claude Code would stop to ask about (a wildcard after a variable, the working folder or above, a subshell); in bypass mode denies any Bash/Monitor permission prompt
    ├── private_data_guard.py          ← PreToolUse hook: refuses a Read, search, edit or shell call that names a project's private folder (projects.yaml `private_paths`)
    ├── agent_guard.py                 ← PreToolUse hook: refuses a launch that sets its own model/effort or has no definition file, a sized agent whose ticket has no size or the wrong one, another project's <project>-- agents and skills, or names a report file Claude Code refuses, logs launches, keeps report-only agents' Write-tool calls in a .work/ folder
    └── rule_guard.py                  ← PreToolUse hook: refuses a main-session call a docs/rules/ file governs until that file was read whole since the latest SessionStart (triggers in its RULES table)
```
