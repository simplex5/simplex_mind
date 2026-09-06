# Round 4 — digest open-ticket count on animal-town (SIMP-D2-058)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file back.
SIMP-D2-058 is the last ticket waiting on you; it closes on your marks.

**Verified against:** animal-town 8128ed7 (2026-09-06, develop merged in)
**Covers:** src/utils/agent_skills/memory/session_digest.py

**Why this is possible now.** Last night this check failed with `Open: 50` because the
animal-town branch still ran the old digest code. Develop has now been merged into
animal-town (and into gta4-debug, dlss5, florida-property-tax), so the fixed digest runs
there. Master was not touched.

## Prerequisites

- [ x] Git Bash in the repo with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```

---

## A. The count (SIMP-D2-058)

- [ x] **A1. Switch to animal-town.**
      ```
      simplex project use animal-town
      ```
      Pass: `OK active project: animal-town (branch animal-town)`.

- [x ] **A2. Run the digest and read the `Open:` line** (third line under `## Tickets`).
      ```
      simplex digest
      ```
      Pass: `Open: 211` (or whatever the true count is today, but well over 50).
      Fail: `Open: 50` or `Open: UNAVAILABLE`.
evidence: 
user@host MINGW64 /h/projects/simplex_mind (animal-town)
$ simplex digest
# Session Digest — 2026-09-06 01:54
Branch: `animal-town`

## Tickets
Open: 211
  HIGH: ANML-D2-006 — [EPIC] G1 — Foundation & Core Architecture
  HIGH: ANML-D2-007 — [EPIC] G2 — World Generation & Biomes
  HIGH: ANML-D2-101 — Villager navigation to raised/stacked homes: jump or no-clip prevention, stairs/ramps later
  HIGH: ANML-D2-232 — Unified tabbed inventory UI - one window for all inventory surfaces (G6.x/G7.x)
  HIGH: ANML-D2-235 — Mittens cannot reach an assigned home - confined to the town centre area (G6.2.1)
  HIGH: ANML-D2-248 — Campfire: pre-built starter fire in Grasslands, plus cooking station (G1.x/G8.4)
  HIGH: ANML-D2-295 — Campfire establishes a town: radius, town editing at the fire, multi-fire merge (G6.x)
  HIGH: ANML-D2-364 — [EPIC] G13 — Dev Tooling & Agent Infrastructure
  HIGH: ANML-D2-367 — DECISION: define Fear meter effects (G8.5.1) - P2-blocking per exit criteria (d)
In progress:
  ANML-D2-241 — Trees: harvestability gaps now, harvest animation later - single tree ticket (G3.1.x)
  ANML-D2-187 — Villager raw-movement writers unguarded while agent disabled by correction
  ANML-D2-196 — Streaming suspension unreachable for resident home tile - applyReady latch never resets on LOD-hide
  ANML-D2-220 — Build/HUD UI revamp - current UI is test-grade, needs real design (G6.x)
  ANML-D2-328 — Editor tool: Tools/Animal Town/Dump Scene Inventory - text manifest of instanced prefabs (G13.x tooling)
  ANML-D2-183 — Enemy attack coroutine can land a hit while streaming-suspended
  ANML-D2-329 — Editor tool: Tools/Animal Town/Audit Component Coverage - loaded-asset prefab coverage audit (G13.x tooling)
AWAITING YOUR CONFIRMATION (user-reported fixes — please test):
  ANML-D2-288 — Job icon renders on top of the villager name label (G7.1.x)
  ANML-D2-289 — Ambiguous villager name should resolve to the only valid target instead of refusing (G7.1.x)
  ANML-D2-308 — DevConsole: time set and temp set accept NaN/Infinity - NaN permanently kills the game clock
  ANML-D2-312 — Townie home walk has the same permanent-idle latch UpdateCollectorWork had (G6.2.x)
  ANML-D2-318 — WoodTree_1-4 carry duplicate ResourceNode components - four trees harvestable twice (G3.1.x)
  ANML-D2-325 — BuildingTypeLabel leaks concealed villager identity: 'Hut - ???'s home' has no Known gate (G6.2.x)
  ANML-D2-344 — Inventory slot caption's second line is occluded by the next slot row when the grid exceeds one row (G6.x)
  ANML-D2-351 — Six red Animator errors on every save-file load in ProvingGroundsMM - enemy RestoreFromSave path; Error Pause turns them into a play-mode halt
  ANML-D2-354 — StructureTopNavBlocker.TryBlock logs one line per blocked collider - ~190 lines per session after tree consolidation
  ANML-D2-504 — Talk-candidate marker cap picks first-8-registered, not nearest - crowding hides the actionable villager (from ANML-D2-501 review)
  ANML-D2-519 — PlayerInteractor 16-collider buffer saturates at 12 dropped stacks - silent truncation measured (from ANML-D2-472 verification)
  ANML-D2-544 — SaveManager decode blocks pass raw ItemId to db.Get without null guard - ArgumentNullException aborts Load mid-restore (inventory/stockpile/dropped-items)
  ANML-D2-546 — Villager.LeaveTown drops the party flag with no carry handling - a storming-out villager walks off with carried items, unreachable by any UI
  ANML-D2-582 — BuildPlacer.UpdateOccupancyLabel leaks concealed occupant identity: 'occupied by ??? — they'll be turned out' has no Known gate (G6.2.x)
  ANML-D2-585 — DESIGN: party markers are unbounded - party size has no cap, so 24+ tamed party members fill the whole chip/pip budget in registry order and starve the threat pass (G4.x/G5.x)
  ANML-D2-588 — Talk-candidate markers rank from the CAMERA, so a villager 1 m in front of the player loses its chip/pip to a crowd behind the player (follow-up to ANML-D2-504)
  ANML-D2-265 — nav usage line overruns the console display width and gets clipped
  ANML-D2-275 — DevConsole job status line prints VillagerName, leaking a concealed villager's real name
  ANML-D2-298 — Ticket IDs must not appear in game console output (G6.x)
  ANML-D2-310 — PlayerRespawner faint teleport skips ResetVerticalVelocity - ~0.5m first-frame drop after respawn
  ANML-D2-320 — RestoreJob lacks the State guard AssignJob has - a save can restore a job onto a non-townie (G7.1.x)
  ANML-D2-343 — Stale _beyondLeashSince timestamp can skip a relentless mob's chase-persistence window (G4.x)
  ANML-D2-350 — SaveManager.Load: unguarded db.Get on saved ids - null key throws on corrupt/hand-edited save
  ANML-D2-403 — BuildPlacer._overlaps is a fixed Collider[8] - OverlapBoxNonAlloc truncates silently
  ANML-D2-452 — UiSlot.Set: clear _initials.text and _icon.sprite when emptying - stale state behind disabled components traps reflection readers
  ANML-D2-507 — Villager.cs:216 prose comment trips validate_script duplicate-signature false positive - hard-fails every future validation of the file
  ANML-D2-508 — Dev cheat 'speed <mult>' survives F9 load - same class as ANML-D2-500
  ANML-D2-509 — Dev cheat 'temp set <F>' pin survives F9 load - same class as ANML-D2-500
  ANML-D2-512 — Villager conversation line uses scaled clock while notification feed is unscaled - lines outlive their feed rows during pause (from ANML-D2-468)
  ANML-D2-513 — DevConsole.SettleAfterWarp deadline unreachable while paused - warp settle idles until resume (from ANML-D2-468)
  ANML-D2-520 — PlayerCombat overlap query sees pickup triggers - filter for consistency with the codebase-wide trigger policy (from ANML-D2-472)
  ANML-D2-548 — I-key closes the inventory host UNDER an open DismissPopup - first in-host-raised modal invalidates the deliberate unguarded I close
  ANML-D2-551 — Party tab bag strip: 'YOUR BAG N / M' heading and 'click a pile to hand it over' hint overlap and render garbled
  ANML-D2-583 — BuildingNavMeshIgnore.TryIgnore logs one line per declined structure - same burst class as ANML-D2-354, scales with save-file structure count
  ANML-D2-584 — PlayerCombat._hits (Collider[64]) has no saturation warning - dropped stacks share its overlap query, truncation silently drops an enemy from a swing
  ANML-D2-586 — BuildCatalogue grid RowGap 34 < caption tail 49.92 - a two-line cost caption would be occluded by the next row (latent, same class as ANML-D2-344)
  ANML-D2-589 — Bag grid row 3+ sits behind the quickslot strip after the ANML-D2-344 row gap - inv maxslots 18 hides 44% of row 3 and all of its captions at 16:9
  ANML-D2-590 — Bag caption headroom is font-dependent: JetBrainsMono 18pt (1.266x line height) leaves 1.10 units of glyph clearance above row 2 - raise GridRowGapClearance or derive it from the live font
  ANML-D2-591 — Console output concealment policy: party / vgive / vinv result lines print VillagerName - decide once which console outputs conceal (follow-up to ANML-D2-275)
  ANML-D2-593 — JobIcon.cs:161 keeps stale initials text behind a disabled Text when a job gains authored art - third instance of the ANML-D2-452 pattern
  ANML-D2-596 — RuntimeNavMesh.LogWarps ('nav warp on') survives a save load - add to the SaveManager.Load cheat-reset block (same rule as ANML-D2-500/508/509)
Pending checklists: 36 — 36 cite closed tickets, 35 have commits since verification, 1 unreadable header(s) (checklist_audit.py)

## Recent Decisions (14d)
- [2026-09-06] USER DECISION 2026-09-05: simplex_mind adopts the animal-town review-round workflow. Every change that affects a user-facing feature of the brain (CLI commands, digest output, hook markers, reports) must be vetted by the user t
hrough a step-by-step checkbox checklist (exact commands, expected output, pass/fail) before its ticket closes; the user annotates, tickets come from the annotations, checklist moves to completed/. Ticket SIMP-D2-080 holds the design points;
user said do nothing about it yet beyond the ticket. Triggered by the 2026-09-05 backlog-sweep report review: the 058 check ran old code on the animal-town branch (brain fixes cannot be verified on a project branch before the merge), the venv
 activation step was missing, and step 3.5 did not say where the session id comes from.
- [2026-09-05] DECISIONS 2026-09-05 (SIMP backlog audit on develop, plan close-53-63-im-iterative-babbage.md): SIMP-D2-053 and 063 closed (both on master). User chose to implement 062 (inject the FULL project ref-file content at SessionStart
with a [ref-file: ... injected] marker, not a demand), 061 branch-drift guard, 067, 076, 050, 030, 044, 049, 032, 041, 042, 046 and a reshaped 043: per-session header + keyword list + outline/--around/--query views in conversation_read, full
transcripts still stored; the prose summary paragraph comes from the 046 distiller pass (manual simplex distill, zero unattended spend); a per-prompt session-recall hook is ticketed separately for later. Parked by user: 018 (substitution dete
ctor fired 3x in 6 weeks, cheap fix holds), 028 and 045 (trigger-described). Kept open...
- [2026-08-26] PROJECT_ANIMAL_TOWN town model, ORCHESTRATOR DECIDED 2026-08-26 from the 295 design pass (Docs/design/2026-08-26_campfire-town-design.md): towns are DERIVED from fire positions (union-find), only name + founded day are saved (k
eyed by anchor fire position) - same identity-stored/shape-derived discipline as HomeRecognition. TownRadius 40 m (= TownMeters.FearRadius) and MergeDistance 150 m are separate live-tunable fields (option R2; R3 radius-grows-with-structures r
ejected: unstable predicate, silent merges). Villager affiliation = claimed home's town first, standing position fallback. Older town's name wins a merge. Founding has no confirm dialog (build preview says NEW TOWN / JOINS). E at a fire opens
 the existing Town tab - design board 32's standalone campfire modal is superseded by ...

## Active Systems
- **simplex_mind brain (prefix SIMP)**: 5-min cron ingest Claude Code JSONL transcripts into `database/conversation_history.db`
- **PROJECT_ANIMAL_TOWN (prefix ANML)**: in the Unity 6000.3 project at `H:/projects/PROJECT_ANIMAL_TOWN`; Claude Code registered as an

## Recent Commits
- 8128ed7 merge: develop into animal-town - backlog sweep batch + 082/083/084; conflicts resolved keep-both (Unity Pipeline + Memory Candidates digest sections, unity_compile_check + new manifest rows, pipeline + ref-file/distiller tests); st
ale Push Guard manifest row dropped; ruff E401 fixed in test_unity_compile_check (SIMP-D2-085)
- b94fb3c improvement: conversation views skip harness-injected user rows (slash-command echoes, ! shell captures, task notifications, reminders, limit-reset continuations) in the outline, header and keywords; tool vocabulary dropped from key
words; rows stay stored (SIMP-D2-084)
- a3e6c2b fix: distiller dup_hint judges duplicates by absolute token coverage (>=60% of the candidate's content tokens in one active entry, >=4 tokens) and shows the matched entry's id, overlap and snippet - the rank-normalised keyword score
 flagged 6/6 candidates (SIMP-D2-083)
- e44679f fix: distiller runs claude -p without --bare (bare mode skips login state -> 'Not logged in'), in an empty temp cwd so no project hooks fire, and surfaces the envelope's result/terminal_reason instead of a 300-char slice (SIMP-D2-08
2)
- b25fe19 docs: backlog sweep - manifest rows (checklist_audit, evidence_capture, verification_stop, distiller, digest/gate/ticket-gate/push-guard/git_commit/memory_sync/conversation updates), systems.md protocol-layer + conversation/distille
r entries, ARCHITECTURE conversation v4 / hooks evidence / distiller state, AGENTS.md + CLAUDE.md history views and distiller notes (SIMP-D2-032, 041, 042, 043, 044, 046, 049, 050, 061, 062, 076)

## Subconscious
Autotune last run: 2026-08-30 — run over 457 prompts: 10 queued for review, 0 already pending
SUBCONSCIOUS INDEX STALE — pieces/keywords edited after last build; run subconscious_index.py to refresh

## Unity Pipeline
Unity Pipeline: ready on 127.0.0.1:7800 (PID 80444, Unity 6000.3.20f1, playMode stopped) — CLI lane live: `unity command …`; compile-verdict hook armed

## Project Ref File
[ref-file: H:/projects/PROJECT_ANIMAL_TOWN/CLAUDE.md.ref injected — 214 lines] These are the active project's standing instructions; follow them for the rest of the session. This is a session-start snapshot — the protocol gate demands a re-re
ad if the file changes mid-session.
<project-ref-file path="H:/projects/PROJECT_ANIMAL_TOWN/CLAUDE.md.ref">
# PROJECT_ANIMAL_TOWN — Project Reference

Read at session start when the simplex_mind branch is `animal-town`.

## Project

- **Name:** PROJECT_ANIMAL_TOWN
- **Path:** `H:/projects/PROJECT_ANIMAL_TOWN`
- **Description:** Unity game (multiplayer/netcode-based; asset groups: Blocks, Core, Platformer, Shooter)
- **Tech stack:** Unity 6000.3 (Unity 6), C#, Unity Netcode (DefaultNetworkPrefabs.asset present)
- **Ticket prefix:** `ANML` (IDs like `ANML-D2-001`; DB at `database/tickets.db` in this repo)

## Working Rules

- **Git:** native git commands in this directory. Working branch is `main`. Commit messages: `type: description (ANML-D2-NNN)`. Push `main` to origin at the end of every work session (offsite backup; LFS-heavy, so batch pushes rather than per
-commit).
- **Binary-attr guard:** `Tools/ci/check_binary_attrs.py` refuses content that is binary (a NUL byte in the first 8000) on a path `.gitattributes` resolves to text with eol forcing. Git disables binary autodetection there and strips the CR of
 every CRLF pair on check-in, corrupting the blob silently — that is how 16 assets were damaged before the ANML-D2-409 audit found them (Unity writes TerrainData, NavMeshData and some scenes binary regardless of Force Text). It runs full-tree
 in CI (`.github/workflows/binary-attr-guard.yml`) and over the staged blobs as a pre-commit hook; **every fresh clone installs the hook itself**, since `.git/hooks` is not tracked — `cp Tools/git-hooks/pre-commit .git/hooks/pre-commit && chm
od +x .git/hooks/pre-commit`. When it blocks a genuinely binary asset the fix is the one it prints: add `<path> binary` to `.gitattributes` (escaping spaces as `[[:space:]]`), or track it via LFS.
- **File edits:** absolute paths into `H:/projects/PROJECT_ANIMAL_TOWN`. Never edit anything under `Library/`, `Temp/`, `Logs/`, `obj/` — Unity-generated.
- **Meta files:** every asset has a `.meta` file managed by Unity. Never hand-create or delete `.meta` files; let the Unity editor generate them, then commit them alongside the asset.
- **Tickets/memory/conversation:** always via simplex_mind's tools (they auto-target this project while on the `animal-town` branch).
- **Manual testing:** significant features get a checklist at `testing/<YYYY-MM-DD>/NN-<YYYY-MM-DD>_<feature>-manual-tests.md` before the work is reported done. Authoring rules are in the **Checklist Authoring Protocol** section below — they
are binding, not advisory.
- **Review rounds:** when the user returns an annotated `*_reviewed.md` checklist, the order is fixed — (1) create the tickets from their annotations; (2) update that day's summary at `testing/<date>/00-REVIEW_SUMMARY.md` (the `00-` prefix ke
eps it sorted above the numbered checklists): for each reviewed checklist, the result and the tickets created (ID + title); (3) move both files (checklist + `_reviewed`) into `testing/<date>/completed/`, so the top level of a date folder is a
lways what still needs testing plus the day's summary. The summary is a user-facing digest ONLY — never read it to decide or reconstruct work, never treat it as state, and never build a cross-day aggregate; the queue lives in the ticket DB (A
NML-D2-280, correcting ANML-D2-273 — the old MASTER_TESTING_REPORT misunderstood the request and was removed).

## Checklist Authoring Protocol (MANDATORY)

Born from the ANML-D2-324 re-audit (2026-07-27): six pending checklists were audited
against the code and ~80% of their defects were wrong at authoring time. Each rule below
kills a measured failure mode. The foundation is unchanged: a checklist is built from the
**repo's current state**, never from ticket notes or design intent (both can describe
reverted or unimplemented work), and names the exact command or input for every step. A
checklist is a claim about the game; every claim needs a source.

1. **Header block.** After the `Scene:` line, every checklist carries:
   `**Verified against:** <project HEAD sha>` (append `(dirty)` when the implementation is
   uncommitted at authoring) and `**Covers:** <code paths its claims depend on>` (e.g.
   `Assets/_Game/Scripts/UI/GiftWindow.cs, Assets/_Game/Scripts/Villagers/Villager.cs`).
   **Any later edit to the checklist re-stamps Verified against** — the stamp means
   last-verified-at, not authored-at. Covers is what makes future staleness tooling
   (SIMP-D2-032) precise instead of noisy.
2. **Quoted strings come from code.** Every quoted HUD / dialogue / console string is
   copied from the source at authoring time, with `<!-- src: File.cs SymbolName -->` beside
   it (file + symbol, never line numbers — they rot). Same for the dev-command appendix:
   verify names, argument shapes and ids against the console dispatch code, never against
   help strings. If no source can be cited for a claimed output, the behavior probably
   does not exist — that discovery is the rule working.
3. **Scene availability before play steps.** Enumerate what the named scene actually
   instances before writing steps against it — via the scene-inventory manifest once
   ANML-D2-328's dump tool ships; via MCP hierarchy/object queries until then — and cite
   the source in an HTML comment. Scene files are binary: text grep cannot inventory them.
   Every step that needs an absent object states how to produce it (build cost, spawn
   command, drag-in). This is the operational method behind the standing rule that a
   checklist must not ask for a state the tester has no way to produce.
4. **Expected-but-looks-like-a-bug callouts.** Any correct behavior whose appearance
   matches a plausible failure signature gets an explicit "expected — do not report" line
   with one sentence of why (depleted trees vanish; tier-locked pages hide the material
   strip; leftover snap offsets reproduce the exact bug signature). The audit found three
   traps where the checklist ordered the tester to "report loudly" the correct behavior.
5. **Correction passes are held to the same standard.** The audit's worst error was
   introduced by a *correction* (ANML-D2-274: a YAML text-grep over prefab variants —
   which store only overrides, making inherited components invisible — manufactured a
   false defect and a false ticket). A correction to a checklist's engine claims must
   state its inspection method inline; claims about prefabs/scenes/components use
   loaded-asset inspection (editor tools, MCP object queries, ANML-D2-329's coverage
   auditor once shipped), never text-grep over asset YAML. Corrections re-stamp
   Verified against. When a ticket cited by a pending checklist changes state, edit the
   checklist the same day (manual until SIMP-D2-032 automates detection).
6. **Known limits** (named so they are not mistaken for covered): semantic errors in
   sections with no quoted strings and outside a verifier dry-run; invalidation from code
   changes outside the Covers paths; an agent ignoring rule 5. Accepted residuals until
   tooling narrows them.
7. **Layout (USER-MANDATED 2026-08-11, ANML-D2-555/556).** Every checklist lives in its
   day's folder: `testing/<YYYY-MM-DD>/NN-<YYYY-MM-DD>_<feature>-manual-tests.md`, where
   `NN-` is the next free two-digit sequence number in that folder. Nothing sits flat at
   the `testing/` root. Delegation prompts state the full dated-folder path — the 2026-08-10
   batch landed flat because prompts quoted only the filename rule and the layout was left
   to agent judgment.
8. **Outline sequential format (USER-MANDATED 2026-07-28, ANML-D2-336).** Every
   instruction in a testing doc is a numbered, sequential outline: steps appear in the
   exact order the tester performs them, ONE action or ONE observation per step, phrased
   imperatively ("Press B", "Type `give item_wood 20`"). Multi-part actions use nested
   sub-steps (1 → a, b, c), never prose paragraphs that bundle several actions. Any step
   touching editor UI spells out the full click path from the top of the screen (e.g.
   `Tools → Animal Town → Validate Tree Harvestability`, then how to open the Console
   window if the result appears there) — assume no Unity fluency. The expected result
   sits on its own `Expected:` line after the action steps; the checkbox confirms the
   expected result was observed, not that the actions were attempted. Born from the
   round-06 review: an entire validator section went untested because its instructions
   assumed editor knowledge and buried actions in prose. Checklists authored before this
   rule (09/10 of the 2026-07-26 batch) are grandfathered; everything after follows it.

## Claude Code only — Subagent Delegation Protocol (MANDATORY)

These rules bind every session on this project, **regardless of which model runs the main
loop** (Fable, Opus, Sonnet). The main session is the orchestrator: it owns tickets, git,
user communication, and plan sequencing. It does **not** implement.

- **The main session never edits project code inline. No exceptions — not even one-liners.**
  All edits under `Assets/` (or any project source) go through `gameplay-implementer`.
- **gameplay-implementer** — ALL implementation work: features, bugfixes, refactors,
  one-line fixes. Every delegation prompt must include a ticket ID, exact scope (files/systems
  to touch and to leave alone), and acceptance criteria.
- **playtest-verifier** — must run and return PASS with evidence before ANY ticket that
  changed project code is reported done. No self-certification by the implementer or the
  orchestrator. Verifier never saves a scene after mutating its state.
  - **Review first:** code-reviewer runs on a diff *before* its first play pass, so
    review-driven fixes land before verification and re-verification passes stay the
    exception. (2026-07-27 batch: review-after-play forced two extra passes.)
  - **Tiered depth:** a full multi-check pass only for changes touching navmesh/agent
    movement, UI construction, physics/geometry claims, or streaming. Statically-certain
    changes (message ordering, guard clauses, state refactors with a written truth-table)
    ride the next full pass as smoke checks instead of earning their own session.
  - **Checks must be able to fail:** the orchestrator strips delegated checks that cannot
    discriminate (e.g. a code path the diff does not touch); the verifier may replace such
    a check with one that exercises the changed branch, and says so. Any fix justified by
    a physical engine claim (distances, parking, snapping, bake behaviour) is *measured*
    before commit, never accepted from static reasoning — whoever proposed it. (The
    2026-07-27 batch's only near-shipped regression was a review-suggested fix whose
    theory play-mode measurement refuted.)
  - **Checklist dry-run in PASS:** when the ticket under verification has a manual-test
    checklist, the verifier's PASS additionally dry-runs the checklist steps that
    reference that ticket — each step performable in the named scene, each quoted string
    matched against observed output — and the PASS evidence includes the **verbatim
    observed quotes**. Scope is bounded to that ticket's steps, not the whole document.
    A checklist that fails its dry-run is fixed before the work is reported done; it is
    part of the deliverable, not paperwork after it.
- **code-reviewer** — required before committing any non-trivial diff (multi-file or
  logic-bearing changes). Trivial diffs (comment/doc-only) may commit without review.
- **game-designer** — any design, balance, or mechanics question is delegated here before
  it becomes tickets. The orchestrator and user decide on the returned options.
- **researcher** — engine API, third-party asset/library, and factual lookups. The main
  session does not burn context on web/doc searching.
- **scribe** — batches of 3+ mechanical bookkeeping operations (tickets, memory entries,
  checklists). Single operations may stay inline.
- Executing a multi-ticket plan without delegating the implementation is a **protocol
  violation** — stop and restructure the execution around subagents before continuing.
- Independent delegations (e.g. implementer on ticket A, researcher for ticket B) run in
  parallel in one message.
- **Delegation prompts carry ticket/scope/acceptance and evidence sources — not asserted
  file mechanics.** Do not tell an agent what a file's internals do when it can check itself;
  orchestrator-asserted mechanics were the source of four false premises in the 2026-07-27
  batch (each caught downstream, each costing a correction cycle). Point at the evidence
  ("the audit report says X at file:line") rather than restating it as fact.
- **Before dispatching an implementer, check the ticket isn't already implemented:**
  `git log --oneline --grep <ticket-id>` in the project repo. (ANML-D2-257 was dispatched
  for implementation a day after its core fix had been committed.)

## Unity MCP (CoplayDev MCP For Unity)

The Unity editor runs an MCP bridge (`Window → MCP for Unity`). Claude Code connects to it as an MCP server.

- **Tools are live only while the Unity editor is open with this project.** If MCP calls fail, first check that the editor is running and the MCP for Unity window shows the bridge as started.
- **Prefer MCP tools** for scene hierarchy, GameObject/component inspection and manipulation, asset queries, running editor tests, and reading console errors — they reflect live editor state that files can't show.
- **C# scripts:** edit with normal file tools (Read/Edit/Write) under `Assets/`; Unity recompiles on focus. After script changes, check the Unity console via MCP for compile errors before continuing.
- **Scenes/prefabs:** prefer MCP manipulation over hand-editing `.unity`/`.prefab` YAML — hand edits are error-prone and bypass Unity's serialization.

### Unity CLI / Pipeline bridge (second bridge, added 2026-08-22, ANML-D2-578)

The project also carries `com.unity.pipeline` (0.5.0-exp.1), which runs an in-editor HTTP server
that the `unity` CLI (1.0.0-beta.5, on PATH) drives from any shell. Facts, not workflow:

- **Auto-starts with the editor** (`[InitializeOnLoad]`; menu `Window/Pipeline/Start|Stop Server`)
  on `127.0.0.1:7800` (range 7800–7849). Descriptor with port + bearer token:
  `Library/Pipeline/.unity-pipeline-port`. Coexists with the CoplayDev MCP bridge (port 8080) —
  they are independent; either can be down while the other answers.
- **Entry points:** `unity status` (ready/port/PID), `unity pipeline list` (package + reachability +
  **Safe Mode** — a C# compile error present at editor *startup* boots Safe Mode and the server does
  not load; an error introduced into a running editor leaves the old assemblies loaded and the
  bridge up), `unity command` (lists ~147 commands; `--detail compact --query <term>` for a
  schema), `unity command <name> --arg value --format json`.
- **Measured lane (ANML-D2-579, 2026-08-22):** `editor_status` (liveness only — identical before/
  during/after a compile failure), `list_open_scenes` (dirty flag), `recompile` → poll
  `recompile_status` (works unfocused, 2–9 s; **a failed compile still returns exit 0 /
  `success:true` — the verdict is `data.result.failed` + `errors[]`, a doubly-encoded JSON
  string**), `get_console_logs --severity error|warning --limit N` and `console --tail N` (fed by
  `Application.logMessageReceivedThreaded`, immune to the Console window's filter buttons —
  measured with Error+Warning filters off; `get_console_logs` is wiped by every domain reload,
  `console --tail` is cumulative with a `seq` cursor), `find_gameobjects` →
  `get_component_properties` / `get_serialized_fields`, `capture_game_view --source screen`
  (play mode, includes the overlay HUD, zero console entries, live frames while unfocused;
  `--source camera` omits the HUD), `screenshot --view game --output <abs path>`,
  `editor_play` (fire-and-forget; play entry reloads the domain, ~3 s to `playing`) /
  `editor_stop` (~1 s, no reload), `eval_file --file <abs path>.cs` (no path confinement),
  `--detach` + `unity job status|wait`, `get_performance_stats`.
- **Rules of thumb:** a successful recompile or play entry restarts the server — ~1–2 s of
  exit 6 with a misleading "No Unity Editor instances found" message; poll loops keep polling.
  Use `eval_file` rather than inline `eval` for anything with a quoted string (PowerShell
  native-arg quoting breaks it). Never dump `get_scene_hierarchy` unfiltered (1.36 MB on
  ProvingGroundsMM) — use `--path` or `find_gameobjects`. The CLI adds ~0.7 s process startup per
  call; for polling loops `POST /api/exec` on the descriptor's port with its bearer token is
  ~90 ms. Autotick is on by default after every domain reload and measured no benefit here.
  `simulate_key`/`simulate_pointer` are Player-only, not an editor input path.
- **Two compile-verdict traps, both hit on 2026-08-31 (ANML-D2-294 implementation +
  verification):** (1) `unity command recompile` can fail with "No Unity Editor instances found
  with reachable Pipeline servers" **or** return `Pipeline command 'recompile' timed out after
  30000ms` while `unity pipeline list` reports `Server Reachable: true` — in both cases the
  recompile usually *did* start, so poll `recompile_status` rather than concluding anything.
  Full-lane fallback is the MCP bridge: `refresh_unity(compile=request, mode=force,
  scope=scripts)`, then read `["error"]` and `["warning"]` as **separate** console calls (an
  empty error read means something only when the warning channel is demonstrably live).
  (2) **`recompile_status` answering `completed` / `failed:false` can be a verdict on a build
  that predates your last edit.** Whichever lane gave the answer, confirm
  `Library/ScriptAssemblies/Assembly-CSharp.dll`'s mtime is NEWER than your last source write
  before reporting a compile clean — Unity does not emit the DLL on a failed compile, so a
  fresh DLL is the corroborating half of the verdict.
- **Launch flag (set 2026-08-22, ANML-D2-580):** the project is launched from the Hub with the
  per-project command-line argument `-automated` (Hub → project row ⋯ → Add command line
  arguments). Measured: `EditorUtility.DisplayDialog` returns `false` in 0 ms with no UI, so
  modal pop-ups no longer freeze the main thread (the MCP/Pipeline bridge-killer) — but the
  auto-answer is the *negative/Cancel* branch; any flow that asks "Save? / Proceed?" silently
  takes the no-path. If a session sees the Pipeline warning "Editor is not in automated mode"
  at startup, the flag did not reach the editor. `--detach` responses carry the id at
  `data.jobId`.
- Skills: `~/.claude/skills/unity-cli` (vendor, CLI-wide) and `~/.claude/skills/unity-pipeline`
  (copied from the package). Where a skill's example contradicts the subagent rules above (e.g.
  `save_scene`, free `editor_play`), the subagent rules win.
</project-ref-file>

(venv)

- [x ] **A3. Cross-check the true count.**
      ```
      simplex ticket list --status open --limit 0 --target animal-town
      ```
      Pass: the last line `N of N ticket(s) shown` has the same N as A2's `Open:` number.
evidence:
user@host MINGW64 /h/projects/simplex_mind (animal-town)
$ simplex ticket list --status open --limit 0 --target animal-town
ID           Type           Status  Priority  Origin       Project      Title
-----------  -------------  ------  --------  -----------  -----------  ------------------------------------------------------------
ANML-D2-006  feature        open    high                   animal-town  [EPIC] G1 — Foundation & Core Architecture
ANML-D2-007  feature        open    high                   animal-town  [EPIC] G2 — World Generation & Biomes
ANML-D2-101  feature        open    high                   animal-town  Villager navigation to raised/stacked homes: jump or no-clip
ANML-D2-232  feature        open    high                   animal-town  Unified tabbed inventory UI - one window for all inventory s
ANML-D2-235  bug            open    high                   animal-town  Mittens cannot reach an assigned home - confined to the town
ANML-D2-248  feature        open    high                   animal-town  Campfire: pre-built starter fire in Grasslands, plus cooking
ANML-D2-295  feature        open    high                   animal-town  Campfire establishes a town: radius, town editing at the fir
ANML-D2-364  feature        open    high                   animal-town  [EPIC] G13 — Dev Tooling & Agent Infrastructure
ANML-D2-367  task           open    high                   animal-town  DECISION: define Fear meter effects (G8.5.1) - P2-blocking p
ANML-D2-008  feature        open    medium                 animal-town  [EPIC] G3 — Player, Exploration & Gathering
ANML-D2-009  feature        open    medium                 animal-town  [EPIC] G4 — Combat & Party
ANML-D2-010  feature        open    medium                 animal-town  [EPIC] G5 — Villagers & Recruitment
ANML-D2-011  feature        open    medium                 animal-town  [EPIC] G6 — Town Building & Aesthetics
ANML-D2-012  feature        open    medium                 animal-town  [EPIC] G7 — Jobs & Economy
ANML-D2-013  feature        open    medium                 animal-town  [EPIC] G8 — Town Meters
ANML-D2-014  feature        open    medium                 animal-town  [EPIC] G9 — Animal Races
ANML-D2-015  feature        open    medium                 animal-town  [EPIC] G10 — Tameable Creatures
ANML-D2-016  feature        open    medium                 animal-town  [EPIC] G11 — Death, Souls & Resurrection
ANML-D2-017  feature        open    medium                 animal-town  [EPIC] G12 — Tech & Progression Tiers
ANML-D2-018  feature        open    medium                 animal-town  [EPIC] G14 — Multiplayer Co-op (STRETCH)
ANML-D2-036  feature        open    medium                 animal-town  See-through/x-ray occlusion: view character through occludin
ANML-D2-090  feature        open    medium                 animal-town  Stone progression gating: Mason/Blacksmith unlock chain + ga
ANML-D2-100  feature        open    medium                 animal-town  Portable crafting: base-supply access + belt equipment slots
ANML-D2-104  feature        open    medium                 animal-town  Structural support system: side supports, support propagatio
ANML-D2-137  feature        open    medium                 animal-town  Player temperature damage + cold/hot zones + armor placehold
ANML-D2-150  feature        open    medium                 animal-town  Make Shop/Storage/Workstation buildings functional
ANML-D2-173  bug            open    medium                 animal-town  NavMesh has no ground/building distinction - rooftop-snap ha
ANML-D2-179  feature        open    medium                 animal-town  Wilderness monster spawn/roam system (design)
ANML-D2-181  bug            open    medium                 animal-town  Collider-bearing props bake walkable tops with no carve
ANML-D2-190  task           open    medium                 animal-town  Audit Grasslands.unity for navmesh ring / roof-patch defects
ANML-D2-192  feature        open    medium                 animal-town  Second NavMesh agent type + bake for large monsters (design)
ANML-D2-209  feature        open    medium                 animal-town  Party management UI - stance and order without the console (
ANML-D2-212  feature        open    medium                 animal-town  World map on M with fog of war over undiscovered areas (G2.2
ANML-D2-214  feature        open    medium                 animal-town  Stairs as a buildable modular piece (G6.1.x)
ANML-D2-215  feature        open    medium                 animal-town  Structural logic on exiting build mode: unsupported upper pi
ANML-D2-224  improvement    open    medium                 animal-town  Tech tier advancement should be mission-gated, not material-
ANML-D2-226  feature        open    medium                 animal-town  Villager activity panel: see what everyone is doing, assign
ANML-D2-229  improvement    open    medium                 animal-town  Town stockpile tab in the unified inventory UI - currently c
ANML-D2-240  feature        open    medium                 animal-town  Forest should cover the whole biome and stream with the map
ANML-D2-246  improvement    open    medium                 animal-town  Spread roaming monsters across the map, further from town (G
ANML-D2-249  feature        open    medium                 animal-town  Combat audio: source creature/impact clips (G4.x)
ANML-D2-252  bug            open    medium                 animal-town  Villager Say() bubbles only render while that villager is th
ANML-D2-256  task           open    medium                 animal-town  Scene cleanup: remove redundant CombatAudio/AudioSource inst
ANML-D2-262  improvement    open    medium                 animal-town  Bare 'job' should list every employed villager and their tow
ANML-D2-263  feature        open    medium                 animal-town  Nav debug helper HUD with mob lock-on, world highlight and c
ANML-D2-270  improvement    open    medium                 animal-town  Enemy respawn countdown is invisible - nothing to watch for
ANML-D2-276  improvement    open    medium                 animal-town  respect command: no name targeting and no absolute set - the
ANML-D2-286  bug            open    medium                 animal-town  One-frame swap-engage race still writes a 45 degree offset s
ANML-D2-293  feature        open    medium                 animal-town  Party tab expansion: activity, collected totals, member inve
ANML-D2-304  task           open    medium                 animal-town  Re-run component-coverage audits with loaded assets - GUID-g
ANML-D2-338  improvement    open    medium                 animal-town  Job assignment on a party follower auto-resolves party state
ANML-D2-340  task           open    medium                 animal-town  Agent protocol gap: scripted OpenScene discarded unsaved Pro
ANML-D2-341  bug            open    medium                 animal-town  spawn x z ground-snap latches elevated geometry when the pla
ANML-D2-346  task           open    medium                 animal-town  Integrate selected unity-mcp fork features into own fork
ANML-D2-356  bug            open    medium                 animal-town  ProvingGrounds runtime navmesh is fragmented - about half th
ANML-D2-357  bug            open    medium                 animal-town  Non-readable source meshes make the player build's runtime n
ANML-D2-370  bug            open    medium                 animal-town  Character sheet stats overflow the pane at aspect ratios wid
ANML-D2-381  feature        open    medium                 animal-town  Weather counterweight for floors-as-roofs: rain degrades exp
ANML-D2-384  feature        open    medium                 animal-town  Audio foundation: architecture decision, mixer wiring, volum
ANML-D2-385  feature        open    medium                 animal-town  UI sounds: inventory open/close, tab switch, equip, drag/dro
ANML-D2-386  feature        open    medium                 animal-town  Build-mode sounds: place, delete/refund, swap, auto-roof, re
ANML-D2-387  feature        open    medium                 animal-town  World interaction sounds: harvest, node deplete/regrow, camp
ANML-D2-388  feature        open    medium                 animal-town  Combat and character sounds: swing clips, melee-hit feedback
ANML-D2-389  improvement    open    medium                 animal-town  Footsteps for villagers and enemies, player jump/land
ANML-D2-390  task           open    medium                 animal-town  Source cozy SFX and music assets - gap list from the 2026-08
ANML-D2-397  bug            open    medium                 animal-town  unity-mcp manage_asset delete: silent partial failure + same
ANML-D2-398  task           open    medium                 animal-town  DECIDE: Easy Save 3 autoUpdateReferences rewrites scenes on
ANML-D2-410  task           open    medium                 animal-town  DECISION: Cinemachine SaveDuringPlay policy - enabled projec
ANML-D2-411  improvement    open    medium                 animal-town  CM PlayerCamera rig is triplicated across 3 scenes with no p
ANML-D2-416  feature        open    medium                 animal-town  No waypoint/marker record exists - the compass strip is buil
ANML-D2-417  improvement    open    medium                 animal-town  UiGate has no activity-input mode - minigames need input red
ANML-D2-418  task           open    medium                 animal-town  The bottom HUD band has three claimants and no ownership rul
ANML-D2-419  task           open    medium                 animal-town  DECISION: nothing in the build can die, so G11's soul econom
ANML-D2-461  bug            open    medium                 animal-town  Roof can swap-replace a placed Floor via in-place swap - cro
ANML-D2-464  improvement    open    medium                 animal-town  World name labels should be proximity-gated, not persistentl
ANML-D2-499  feature        open    medium                 animal-town  Gamepad integration: user's gamepad unrecognized by Input Sy
ANML-D2-505  task           open    medium                 animal-town  DESIGN: hostile (StartsHostile) villagers appear on no HUD m
ANML-D2-511  task           open    medium                 animal-town  DESIGN: Settings Controls page is full (13/13/12) - catalogu
ANML-D2-532  task           open    medium                 animal-town  DECIDE: uncommitted URP/graphics changes sitting in the work
ANML-D2-543  improvement    open    medium                 animal-town  Save browser: virtualize thumbnail decode to visible rows -
ANML-D2-559  improvement    open    medium                 animal-town  Blocked melee swing needs feedback - LOS-failed attacks are
ANML-D2-564  bug            open    medium    agent_found  animal-town  World health bars frequently occluded by mob bodies, trees a
ANML-D2-565  feature        open    medium                 animal-town  Jobs and Rename live in the party UI inside the inventory mo
ANML-D2-571  feature        open    medium                 animal-town  Player character stats (DEX/INT/STR/CHA/VIT) + expanded char
ANML-D2-577  documentation  open    medium                 animal-town  Diggable terrain evaluation - repo research report and metho
ANML-D2-618  improvement    open    medium                 animal-town  Bag tab drop gestures are undiscoverable - no on-screen hint
ANML-D2-619  bug            open    medium    agent_found  animal-town  PlayerInventoryTab.GroundDropPoint has no occupancy probe -
ANML-D2-621  bug            open    medium    agent_found  animal-town  Post-load uniqueness not re-asserted: rename A off its autho
ANML-D2-630  task           open    medium                 animal-town  DECISION: Gothic Hall (and gothic set) cannot be assigned as
ANML-D2-635  task           open    medium                 animal-town  DECISION: 624 forage-marker judgment calls - stone in the sc
ANML-D2-637  task           open    medium                 animal-town  DECISION: Shift+R whole-building auto-roof merges houses sha
ANML-D2-651  feature        open    medium                 animal-town  Per-town TownStockpile - split the singleton, key the save b
ANML-D2-652  feature        open    medium                 animal-town  Per-town TownMeters - Fear/Wealth/Happiness computed per tow
ANML-D2-655  bug            open    medium    agent_found  animal-town  Villagers can never damage a Legendary-tier mob - DuelAttack
ANML-D2-105  task           open    low                    animal-town  Evaluate destructible-environment asset compatibility with U
ANML-D2-140  feature        open    low                    animal-town  Gemstone/crystal equipment empowerment informed by real-worl
ANML-D2-164  improvement    open    low                    animal-town  Tighten built-over collision check for hut/crate collider ga
ANML-D2-165  improvement    open    low                    animal-town  Directional light casts no shadows (Grasslands sun cycle, AN
ANML-D2-180  task           open    low                    animal-town  Decide building streaming/LOD policy
ANML-D2-188  bug            open    low                    animal-town  Perpetual agent enable-cycle for off-mesh mob with no navmes
ANML-D2-193  bug            open    low                    animal-town  Tall scaled monsters clip through low overhangs - vertical b
ANML-D2-198  bug            open    low                    animal-town  BuildPlacer/GameModeController singletons null on first quer
ANML-D2-200  task           open    low                    animal-town  Port elevation-drift self-healing checks from archived 07-22
ANML-D2-219  improvement    open    low                    animal-town  Modular piece sides are not flush at corners - revisit with
ANML-D2-238  feature        open    low                    animal-town  Harvest animation + material reaction: stone / boulders (G3.
ANML-D2-239  feature        open    low                    animal-town  Harvest animation + material reaction: flowers (G3.1.x)
ANML-D2-242  feature        open    low                    animal-town  [PARENT] Harvest action framework: animations and material r
ANML-D2-243  feature        open    low                    animal-town  Harvest animation + material reaction: berries (G3.1.x)
ANML-D2-247  feature        open    low                    animal-town  Organic respect loss: remaining paths beyond battle KO (G5.3
ANML-D2-253  bug            open    low                    animal-town  HasReadyMainTerrain reports ready for a draft-only tile - co
ANML-D2-255  task           open    low                    animal-town  Highlight/ghost materials split across two wiring mechanisms
ANML-D2-264  improvement    open    low                    animal-town  Console verb to force streaming suspension so the SUSPENDED
ANML-D2-279  improvement    open    low                    animal-town  Evicted villager should walk out of the home and stand besid
ANML-D2-284  bug            open    low                    animal-town  One-frame scroll race between BuildPlacer and FlyCamera on t
ANML-D2-305  improvement    open    low                    animal-town  Enemy_CrabMonsterRare and Enemy_WormMonsterRare are independ
ANML-D2-306  improvement    open    low                    animal-town  Decide _snapYawOffset lifetime: survives Free-aim excursions
ANML-D2-307  improvement    open    low                    animal-town  Sweep leftover raycastTarget=true on display-only screen-spa
ANML-D2-309  improvement    open    low                    animal-town  Rename 'nav warp on|off' logging sub-verb - collides with th
ANML-D2-314  feature        open    low                    animal-town  Anything-collector node weighting: 194 wood vs 8 other nodes
ANML-D2-315  bug            open    low                    animal-town  Unity MCP read_console types:[all] is not a superset - retur
ANML-D2-321  task           open    low                    animal-town  Conversation freeze: two design calls for the user - mid-com
ANML-D2-326  improvement    open    low                    animal-town  ResourceNode harvest state is not persisted - reload restore
ANML-D2-337  feature        open    low                    animal-town  Villager respect visible outside the gift window - party tab
ANML-D2-342  improvement    open    low                    animal-town  Deliberate off-mesh spawn (x y z) prints a red NavMeshAgent
ANML-D2-353  bug            open    low                    animal-town  ResourceNode_Wood.prefab: duplicate ResourceNode component,
ANML-D2-355  bug            open    low                    animal-town  ProvingGrounds scene: second NavMeshSurface references Grass
ANML-D2-358  bug            open    low                    animal-town  Auto-roof does not physics-test enclosed cells - a Structure
ANML-D2-360  bug            open    low                    animal-town  Slab corner aims escape both snap tiers - free-aim permits a
ANML-D2-361  task           open    low                    animal-town  Home recognition: interior-doorway anchor starvation - two r
ANML-D2-362  improvement    open    low                    animal-town  Home-assign hover: highlight the whole recognized room, not
ANML-D2-372  bug            open    low                    animal-town  ProvingGroundsMM: missing-script reference plus repeating An
ANML-D2-377  task           open    low                    animal-town  DECISION: keep home pre-assignment for met-but-untamed villa
ANML-D2-399  task           open    low                    animal-town  ProvingGroundsMM.unity is binary despite ForceText - re-extr
ANML-D2-400  improvement    open    low                    animal-town  Audio clip import batch pass: 23 SoundEvent clips are 96kHz
ANML-D2-401  task           open    low                    animal-town  Audio leftovers cleanup: 7 orphan scene AudioSources, unrout
ANML-D2-407  feature        open    low                    animal-town  Dev-build agent console bridge: local TCP/named-pipe listene
ANML-D2-430  improvement    open    low                    animal-town  Dev console layout target: top-anchored 1600x430 full width,
ANML-D2-441  feature        open    low                    animal-town  WormMonster locomotion design: burrow-travel or stationary a
ANML-D2-442  improvement    open    low                    animal-town  BuildHotbar: point unaffordable-red literal at UiSlot.Unaffo
ANML-D2-443  improvement    open    low                    animal-town  BuildCatalogue latent follow-ups from 434 review: scroll-sur
ANML-D2-445  task           open    low                    animal-town  DECISION: faint/respawn silently exits build mode (GameModeC
ANML-D2-446  feature        open    low                    animal-town  Quickslot: removing a weapon from the bar entirely - per-ite
ANML-D2-447  improvement    open    low                    animal-town  Inventory modal 21:9 vertical budget: quickslot strip overla
ANML-D2-448  task           open    low                    animal-town  DECISION: reserved quickslot seats are invisible on the play
ANML-D2-449  improvement    open    low                    animal-town  Shared KeyBindings table + input-keybind-map board re-stamp
ANML-D2-450  improvement    open    low                    animal-town  Gamepad parity gaps: Space/South cannot Submit everywhere co
ANML-D2-453  improvement    open    low                    animal-town  Home eviction reads twice: AssignHome's folded message + the
ANML-D2-454  improvement    open    low                    animal-town  Feed: burst coalescing for same-category villager lines (N f
ANML-D2-455  improvement    open    low                    animal-town  Feed wrap polish: mid-word breaks on flagship lines + two-li
ANML-D2-456  task           open    low                    animal-town  DECISION: compass marker rules to confirm - 3s aggro linger
ANML-D2-457  improvement    open    low                    animal-town  Marker system follow-ups: hoist IconLibrary.InitialsFor(stri
ANML-D2-458  task           open    low                    animal-town  DECISION: minimap zoom controls - board wants clickable -/+
ANML-D2-459  bug            open    low                    animal-town  ZoneLabel_Trap grazes BirchTree02 + Panel after monospace re
ANML-D2-470  feature        open    low                    animal-town  Accessibility settings page - colourblind palette, text scal
ANML-D2-488  feature        open    low                    animal-town  Repair beat: 'level the walls and roof it' offer on an uneve
ANML-D2-490  improvement    open    low                    animal-town  SeatItem doc overclaims 'the one place an item is written in
ANML-D2-506  bug            open    low                    animal-town  EnclosureDetector.Find room selection still first-wins on of
ANML-D2-510  improvement    open    low                    animal-town  Settings Controls: right-mouse cancel/back actions unlisted
ANML-D2-514  documentation  open    low                    animal-town  Stale ASCII-only font claims: JetBrains Mono carries the arr
ANML-D2-515  improvement    open    low                    animal-town  HUD right rail: clock panel now 320 wide vs 240 minimap abov
ANML-D2-516  documentation  open    low                    animal-town  Band-geometry and materials-strip references stale after ANM
ANML-D2-517  documentation  open    low                    animal-town  EnclosureDetector: cross-reference the two 1m-boundary parag
ANML-D2-518  bug            open    low                    animal-town  ModularSnap yaw is a third registry-order channel - 180-degr
ANML-D2-521  bug            open    low                    animal-town  WorldItemPickup initials render through terrain while the ti
ANML-D2-522  task           open    low                    animal-town  Measure Render-Meshes navmesh bake with a WorldItemPickup pr
ANML-D2-528  task           open    low                    animal-town  DECIDE: [BB] FreeLook.prefab carries a LIVE CinemachineDeocc
ANML-D2-529  improvement    open    low                    animal-town  ResourceNode.All static registry to replace FindObjectsByTyp
ANML-D2-535  task           open    low                    animal-town  DECIDE: seat-sourced void drop discards EVERY pile of that w
ANML-D2-536  feature        open    low                    animal-town  Bag drag: pile-onto-pile merge and socket reorder (post-503
ANML-D2-537  task           open    low                    animal-town  DECIDE: Remove(heldItem, 0) now returns false - zero-cost ch
ANML-D2-538  improvement    open    low                    animal-town  Notification feed overlaps the inventory tab strip - toasts
ANML-D2-540  improvement    open    low                    animal-town  Save browser: keyboard navigation - keyboard-only player can
ANML-D2-542  task           open    low                    animal-town  Post-523 cleanup: retire caller-free SaveManager compat memb
ANML-D2-545  improvement    open    low                    animal-town  Party tab scale limits: 21:9 bag-strip overlaps carry tiles
ANML-D2-547  task           open    low                    animal-town  DECIDE: fainted party member dismissible via the keep-or-tak
ANML-D2-550  documentation  open    low                    animal-town  goal.md is behind the code - 8+ epic items shipped but unche
ANML-D2-552  improvement    open    low                    animal-town  SceneInventoryDump.RuntimeAttachedNotes omits 8 code-built U
ANML-D2-553  improvement    open    low                    animal-town  PlayerHUD MakeCircleSprite/MakeBulldozerSprite: uncached Hid
ANML-D2-562  improvement    open    low                    animal-town  Theme HP-bar sprite guards diverge: PlayerHUD requires both
ANML-D2-568  documentation  open    low                    animal-town  Stale R-key and consumer-count comments after ANML-D2-465 re
ANML-D2-570  documentation  open    low                    animal-town  Board 34 specs the notification column bottom-left but shipp
ANML-D2-573  improvement    open    low                    animal-town  Party roster rows need a visible in-party marker - grouping
ANML-D2-574  documentation  open    low                    animal-town  Gift-window design boards orphaned by the GiftWindow deletio
ANML-D2-613  bug            open    low       agent_found  animal-town  Buildable_Campfire.Description renders internal epic id '(G7
ANML-D2-614  bug            open    low       agent_found  animal-town  PlayerInventoryTab.GroundDropPoint is geometry-unaware - pla
ANML-D2-615  improvement    open    low       agent_found  animal-town  MonoAdvance 0.625 units/char text-metric constant now duplic
ANML-D2-620  improvement    open    low                    animal-town  Locked-ghost BLOCKED verdict from the nudge ground guard giv
ANML-D2-623  improvement    open    low                    animal-town  Backquote opens DevConsole mid-rename-edit and destroys the
ANML-D2-625  feature        open    low                    animal-town  Optional NodeDisplayName override on ResourceNode - species
ANML-D2-626  improvement    open    low                    animal-town  Composed player-built homes gate their label on the recognis
ANML-D2-627  bug            open    low       agent_found  animal-town  Nudge ground guard fail-open: unreadable lock baseline disar
ANML-D2-628  improvement    open    low                    animal-town  Roof snapped over a closed room goes BLOCKED on its first nu
ANML-D2-629  documentation  open    low                    animal-town  Label-stack comments cite File.cs:NN line numbers that have
ANML-D2-631  improvement    open    low                    animal-town  Structure label text is physically huge and the 12m gate tri
ANML-D2-632  task           open    low                    animal-town  DECISION: world labels are X-ray (GUI/Text Shader never dept
ANML-D2-633  improvement    open    low       agent_found  animal-town  SaveLoadBrowser: fold BuildDeleteButton and MakeRowButton ne
ANML-D2-634  bug            open    low       agent_found  animal-town  SaveManager.EnumerateSlots does not clamp a hand-edited Disp
ANML-D2-636  improvement    open    low       agent_found  animal-town  Shift+R whole-building auto-roof HUD hint hidden on single-r
ANML-D2-638  improvement    open    low       agent_found  animal-town  ProbeEnclosures runs two full EnclosureDetector passes per p
ANML-D2-639  improvement    open    low       agent_found  animal-town  Build-mode HUD hint line has zero width budget left - prefer
ANML-D2-641  task           open    low                    animal-town  DECISION: debug drawing ships in retail builds - DebugVisRen
ANML-D2-642  bug            open    low       agent_found  animal-town  vis enclosure ROOM/BUILDING labels can re-collapse on a slop
ANML-D2-643  bug            open    low       agent_found  animal-town  H homes / J jobs HUD billing is narrower than their uncondit
ANML-D2-644  improvement    open    low       agent_found  animal-town  PlacedStructure.Renderers lazy cache is safe only by priming
ANML-D2-653  task           open    low                    animal-town  DECIDE: what happens to a town's goods when its last fire is
ANML-D2-654  improvement    open    low       agent_found  animal-town  Starter-fire re-seed cannot tell 'save predates towns' from
ANML-D2-656  improvement    open    low                    animal-town  Fear factor: minimal away-bias so a fleeing member does not
ANML-D2-657  bug            open    low       agent_found  animal-town  BuildPlacer.CommitPendingJob success test 'Job == _pendingJo
ANML-D2-658  improvement    open    low                    animal-town  Build-mode job tool has no 'waiting for storage' advisory af
ANML-D2-659  feature        open    low                    animal-town  Party tab LEASH stepper for the hybrid collect radius - prom
ANML-D2-661  improvement    open    low       agent_found  animal-town  A stale townie _workNode rides into the party across a load

211 of 211 ticket(s) shown
(venv)

- [ ] **A4. The new sections are there too** (same `simplex digest` output as A2):
      a `Pending checklists:` line under the tickets, a `## Unity Pipeline` section (the
      animal-town-only line survived the merge), and at the very bottom a block starting
      `[ref-file: H:/projects/PROJECT_ANIMAL_TOWN/CLAUDE.md.ref injected — 214 lines]`.
      Pass: all three present.
i don't think this is a pass?

- [x ] **A5. Switch back.**
      ```
      git checkout develop
      ```
      Pass: `Switched to branch 'develop'`.

---

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` on PATH for this terminal window |
| `simplex project use <name>` | `git checkout` of that project's branch; the branch decides which project (and which code) is active |
| `simplex digest` | Prints the session-start digest for the active project |
| `simplex ticket list --status open --limit 0 --target <project>` | Full open-ticket listing for one project; the last line carries the uncapped total |
| `git checkout develop` | Back to the brain's soak branch |

Nothing here writes anything. Safe to rerun.
