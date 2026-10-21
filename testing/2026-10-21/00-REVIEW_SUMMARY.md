# Review summary — 2026-10-21

User-facing digest of returned checklists. Not state: the queue lives in the ticket DB.

## 04-2026-10-21_c12-shop-smart-pilot-dashboard-brain-check-manual-tests.md — 2026-10-21 03:53

**Result:** 19 of 19 ticked by the user (14 on the agent's pass, PRE1, B4, C1-C4 and E3 by the user; C3 run from the orchestrator's session; the user's B4 paste shows branch mode, the setting-mode lines were seen in the live pilot); no notes

**Tickets:**
- SIMP-D1-130 — Group plan step C12 on D1: pilot 3, Shop Smart (app_test2) on the project layer (4 roles, 1 plugin), and piece 5, the dashboard's startup check of the brain
- DASH-D1-072 — Startup check of the brain: the server refuses to start, with one message naming what is missing, when the simplex_mind checkout lacks a brain module or function the dashboard uses
- SHOP-D1-366 — Shop Smart on simplex_mind's project layer: simplex.yaml with the four roles (data-engineer, device-verifier, frontend-engineer, security-auditor) and the code-simplifier plugin; ref file names the agents in both modes

## 05-2026-10-21_c12a-projects-side-by-side-manual-tests.md — 2026-10-21 10:23

**Result:** C12a projects side by side: 20 of 20 ticked by the user, 17 on the agent's pass; C6 run live (app_test2--security-auditor launched); D3 confirmed after the switch-off ran live (F15, the hand-over's order)

**Tickets:**
- SIMP-D1-131 — Project layer: two sessions on different projects at once - simplex project use replaces the previous project's generated agents, skills, MCP servers and plugins, so a running session in a manifest project loses them

## 06-2026-10-21_reply-outline-format-manual-tests.md — 2026-10-21 10:41

**Result:** Reply outline format: 6 of 6 ticked by the user, 3 on the agent's pass; no notes

**Tickets:**
- SIMP-D1-133 — Every reply in simplex_mind is an outline: bold group headings, one-line bullets, explanations as sub-bullets, no prose paragraphs

## 07-2026-10-21_reply-format-commands-manual-tests.md — 2026-10-21 11:19

**Result:** Reply format commands: 5 of 5 ticked by the user, 3 on the agent's pass; no notes

**Tickets:**
- SIMP-D1-133 — Every reply in simplex_mind is an outline: bold group headings, one-line bullets, explanations as sub-bullets, no prose paragraphs

## 03-2026-10-21_manifest-timeout-limit-and-skill-folders-manual-tests.md — 2026-10-21 12:21

**Result:** 8 of 8 ticked by the user in the runner (5 on the agent's pass, 3 prerequisites answered live), no notes: the per-event timeout limit and the SKILL.md rule confirmed

**Tickets:**
- SIMP-D2-182 — Doctor and the relay do not check spec 5.3's timeout ceiling: a manifest whose timeouts for one event add up to more than the registered ceiling minus 5 s is accepted
- SIMP-D2-184 — Doctor's machine-level content check counts ~/.claude/skills/synced (Claude Code's sync folder, no SKILL.md) as a skill outside any manifest and warns once a project is switched on

## 02-2026-10-21_c11-pilot-unity-project-layer-manual-tests.md — 2026-10-21 12:21

**Result:** 19 of 19 ticked by the user in the runner, no notes; section C (gate G5) answered live with the Unity editor open and confirmed: the compile marker through the relay from the project's own implementer

**Tickets:**
- SIMP-D2-181 — Group plan C11: pilot 2, the Unity project on the project layer (manifest, roles, procedure, UnityMCP server, requires; compile check and pipeline-status scripts moved into the project repo on the relay contract) + gate G4 on D2
- ANML-D2-1007 — Project layer: the project's own manifest (simplex.yaml), roles, procedure, UnityMCP server, requires, systems file, and the compile check and pipeline-status commands on the brain's relay contract

## 01-2026-10-21_c10-pilot-avionics-software-project-layer-manual-tests.md — 2026-10-21 12:45

**Result:** C10 pilot avionics-software: 14 of 14 ticked by the user (PRE1, C3, E1, E2 theirs; 10 on the agent's pass, PRE3, B2 and D1 re-sent after the R5 correction at 2d62c32); E1's pasted session answer noted the ref-file marker's misleading 'too large' wording, ticketed as SIMP-L3-071

**Tickets:**
- SIMP-L3-066 — Group plan step C10: pilot 1 - avionics-software on the project layer (Mac)
- SIMP-L3-071 — Ref-file read-mode marker says the file is 'too large for the 10,000-character hook limit' when only the digest plus the file is over budget

## 08-2026-10-21_project-add-manual-tests.md — 2026-10-21 17:13

**Result:** C13a simplex project add confirmed on D1: all 11 steps marked; C1 passed after its correction (Project: c13a-demo, ref file injected, 21 lines); D1 cleanup run by the agent on the live brain

**Tickets:**
- SIMP-D1-139 — Group plan step C13a: simplex project add and the add-a-project instructions for the project layer (no brain branch; ref file and systems file in the project's repo), plus using an existing project on another machine; doctor accepts an entry with no branch

## 09-2026-10-21_c13b-general-agents-and-project-pushes-manual-tests.md — 2026-10-21 19:46

**Result:** 18 of 18 ticked by the user, 17 on the agent's pass; E1 run live by the user: the ticket gate skipped a real Unity manage_asset search as read-only-action and no ticket-gate message appeared (the Unity call itself timed out on the editor side, outside this change)

**Tickets:**
- SIMP-D2-191 — Group plan step C13b: general agents on develop (verifier, project-implementer), no Unity names in the ticket gate (manifest read_only:), project-repo push rule (rule 8 amended) - design awaits D1 and L3 marks

