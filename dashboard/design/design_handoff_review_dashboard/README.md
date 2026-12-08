# Handoff: simplex_mind Review Dashboard

## Overview
A local browser dashboard for working with Claude Code during manual review. It replaces the loop of "take OS screenshots → explain issues in chat → hunt for docs → tick a markdown checklist by hand" with one place to:

- **Capture** OS screenshots (folder watch, paste, drag-drop) into an inbox.
- **Log issues** with a screenshot, numbered pins + notes, expected/actual, severity, attached docs — and send a structured packet to a Claude Code session.
- **Run review checklists** Claude Code generates as markdown (`NN-YYYY-MM-DD_<slug>-manual-tests.md`), mark Pass/Fail, paste what was seen, and write back `<name>_reviewed.md`.
- **Browse project docs / notes / records / session logs** and attach them as context.
- **Watch sessions** (live transcript, tool calls, diff, context usage) and **manage memory** entries.
- **Close the loop**: re-test fixed issues with before/after screenshots, track checklist rounds per ticket, move tickets across a board, keep per-project notes, review what Claude saved to memory, and see token spend per issue.

This folder sits at the root of the simplex_mind design-system project; paths below are relative to that root. Companion docs in this folder:
- `ARCHITECTURE.md` — local server, Claude Code integration (headless CLI / Agent SDK, hooks, MCP), file layout.
- `DATA_MODEL.md` — entity shapes, checklist markdown format, packet format, API routes.

## About the Design Files
Everything outside this folder (`ui_kits/dashboard/`, `components/`, `tokens/`, `assets/`, `styles.css`) is a **design reference built in HTML/React-in-the-browser** — a clickable prototype showing intended look and behavior, with faked data and faked Claude calls. It is **not production code to ship**. Recreate it in a real app. No codebase exists yet; recommended stack: **Vite + React + TypeScript** frontend, **Node (Fastify or Express) + WebSocket** local server. Use plain CSS custom properties from `tokens/` (copy them as-is) rather than a UI library — the look depends on exact values.

Open `ui_kits/dashboard/index.html` in a browser (serve the project root with any static server, e.g. `npx serve .`, because it fetches the sample checklist `.md`).

## Fidelity
**High-fidelity.** Colors, type, borders, spacing and interactions are final. Recreate pixel-accurately. Data and Claude responses are placeholders.

## Visual system (summary — exact tokens in `tokens/*.css`)
C64-terminal aesthetic: flat, square, no shadows/gradients/radii.
- **Frame:** body `#2b2e34` (bezel) with 12px padding; inner app `#17191e` (screen). Sunken wells (terminal output, packet preview) `#101114`.
- **Colors:** phosphor `#94E089` (headlines, primary button, active/chosen) · purple `#6C5EB5` (all borders/rules, tag fills) · purple-2 `#494073` (soft borders) · purple-1 `#2a2444` (hairlines) · lavender `#A9A3E3` (labels, icons) · blue `#7EB8E8` (2nd category only) · warn `#E3D27F` · danger `#E7837A`. Text: bright `#edf0f2`, body `#b8bfc7`, muted `#9aa3ad`, faint `#7d8590`. Row hover/active fill `rgba(108,94,181,0.14)`.
- **Type:** `VT323` (always UPPERCASE) for headlines 40px, sub-headlines 30px, card titles 21px, nav sections 19px, top-bar line 24px, stat numbers 40px, wordmark 26px. `IBM Plex Mono` for everything else: body 14px/1.45, rows 13–13.5px, logs 12.5px/1.6, labels 10.5px UPPERCASE letter-spacing 0.08em lavender. Fonts in `assets/fonts/`.
- **Borders:** cards `2px solid #6C5EB5`, no fill. Quiet cards `2px solid #2a2444`. Selected item `2px solid #94E089`. Drop zones `2px dashed #6C5EB5`. Panel dividers `1px solid #494073`; main rules (top bar, sidebar, tabs) `2px solid #6C5EB5`.
- **Icons:** Lucide (`lucide@0.460.0`), 16px, stroke 2, `square` caps, `miter` joins, lavender default / phosphor active. Hardware **pictograms** are CSS boxes (see `components/core/Pictogram.jsx`) — never SVG illustrations, never emoji.
- **Motion:** 90–160ms color/background transitions; buttons press `translate(1px,1px)`; only loop is the block cursor blink (1060ms, `steps(1,end)`).

## Screens / Views
App shell (all screens): **SideNav** 232px fixed left · **TopBar** 52px · content fills the rest, scrolls internally.

### Shell
- **SideNav** (`components/app/SideNav.jsx`): header 52px, 26px square "S" mark (2px phosphor border, VT323 22px) + "SIMPLEX_MIND" VT323 26px phosphor. Sections: (no title) Overview · **REVIEW · R-018**: Issues, Checklist, Captures, Docs & notes · **WORKSPACE**: Sessions (count), Memory (count) · **PROJECTS**: one per project. Item 32px tall, 16px x-padding, 13px Plex, 3px left border (phosphor when active), icon lavender → phosphor when active. Footer: laptop pictogram (phosphor = connected) + rack pictogram (dashed = not connected), "● CLAUDE CODE LINKED" badge, `64K RAM SYSTEM · 38911 BYTES FREE` VT323 18px lavender, version/port line.
- **TopBar**: left `READY. LOAD "<PATH>",8,1` VT323 24px phosphor, path segments separated by lavender `/`, 10×18 blinking phosphor block cursor; truncates with ellipsis. Right: screen actions (small buttons 28px tall), never wrap.
- **Toasts**: fixed bottom-left (left 264px, bottom 28px), stacked, `#101114` bg, 2px purple border, 8px status square, auto-dismiss 3.2s.

### 1. Review › Issues (default view)
Purpose: write up a defect with visual evidence and send it to Claude.
- **Header strip**: mono label `R-018 · ground-ui · feat/pass-panel @ a41c9e2`; title VT323 40px phosphor uppercase; right: stat readouts Open issues / Checklist done/total / Inbox N NEW.
- **Tabs** (Issues · Checklist · Captures · Docs with counts); active = phosphor text + 3px phosphor underline.
- **Layout** ≥1100px: `260px | 1fr` (issue list | editor); editor ≥1480px adds a 360px sticky packet column. Below 1100 the list stacks on top (max-height 220px, scroll).
- **Issue list row**: ID (11px faint) · severity badge · status badge (right) · title 13.5px/500. Selected row: 3px phosphor left border + hover fill. "+ NEW ISSUE" at bottom.
- **Editor**: title input VT323 30px phosphor (dashed bottom rule) · Severity / Area / Status selects · Screenshot select + "Add pin" toggle · screenshot viewer (aspect from image, 2px purple border; in pin mode cursor = crosshair, click places a pin) · pins: 22px circles, phosphor fill when active else lavender-ish ink, numbered, with a note input each and remove ✕ · Expected / Actual textareas · Context: attached docs as purple tags + "+ ATTACH DOC" select.
- **Packet card** ("PACKET FOR CLAUDE CODE"; badge Draft / `SENT → S-0143`): `#101114` pre with the generated markdown packet (format in DATA_MODEL.md); buttons "Send to Claude Code" (primary) / "Copy" (ghost).
- TopBar actions: "New issue" (secondary), "Send open to Claude" (primary) — batch-sends every `open` issue.

### 1b. Issues — additions (v2)
- **Issue list row**: adds a mono line `<N>k tokens · <N> sessions`; turns warn-coloured with `· circling` when the issue is over the circle limit (≥3 fix attempts or ≥80k tokens; configurable).
- **Captured context** (below pins): console lines (LogStream, inverse) + network table (`method | url | status | ms`; status ≥400 as danger badge) captured with the screenshot by the browser extension. Switch "Include in packet". Empty state: dashed "No console or network capture with this screenshot".
- **Repro steps** (below Expected/Actual): numbered list (VT323 20px phosphor numbers), reorder ↑↓, remove ✕; input + Add; **Dictate** button uses the Web Speech API (`SpeechRecognition`), splitting on "then"/"next" into separate steps; falls back to a warn toast when unsupported.
- **Spend**: Meter "Spend on this issue · N attempts" (max 120k, dashed limit at 80k). Over the limit: dashed warn box "Going in circles?" suggesting the "Investigate only" template.
- **Session history**: vertical timeline (10px square node: phosphor fixed, danger still broken, lavender introduced; 2px dashed purple connector). Each entry: session link, time, tokens, result badge, summary, changed-file chips.
- **Packet card**: Template select at top (Fix this issue / Investigate only / Write a re-test checklist / Explain the diff). The packet is `template.intro + packet + template.outro`. Packet now also includes repro steps, console + failed requests (when included), and earlier attempts that did not fix it.
- **Batch send** ("Send open to Claude"): Dialog listing open issues, pre-sorted by severity; checkbox to include, ↑↓ to reorder, numbered by send order; Template select; footer "Send N in this order". Sent as one prompt with "fix in this order, finish and test each before the next".

### 2. Review › Checklist
Purpose: execute a Claude-generated manual test checklist and return results.
- Renders the markdown file faithfully (parser rules in DATA_MODEL.md). Sample: `ui_kits/dashboard/checklists/04-2026-10-13_statusline-live-copy-manual-tests.md`.
- **Sticky toolbar**: meter "N of M marked · K failed" · Open .md · Preview reviewed.md · Download · Send back (primary).
- **Layout** ≥1200px: `220px` sticky step index (dot per step: phosphor = pass, danger = fail, hollow = unmarked; click scrolls to step) + content max 820px.
- **Header card**: file name, "ROUND NN" badge from filename prefix, title block `<TICKET> | <date> · N/M MARKED`; title VT323 40px; intro paragraphs; `**Key:** value` meta lines as a 140px/1fr table.
- **Sections** (`## `): VT323-ish label with 2px rule; prose blocks render as text, bullets, tables, quote callouts (dashed box).
- **Step card**: ID chip (phosphor/ok/danger fill), bold title, PASS / FAIL segmented toggle (click again to clear). Body: paragraphs, code blocks in `#101114` with copy button, `Pass:` / `Fail:` criteria rows (label column 44px, colored). On Fail: a danger-tinted panel "WHAT YOU SAW" textarea (mono) + "Log issue with screenshot" → creates an issue prefilled (title `<ID> failed: <title>`, expected = Pass criteria, actual = what you saw) and links it.
- Marks persist per file name.

### 2b. Review › Verify (re-test queue + before/after)
Purpose: confirm Claude's fixes without hunting for old screenshots.
- **Layout** ≥1100px: `280px` queue | detail. Queue section 1 "FIXED · WAITING FOR YOU" = issues with status `fixed` (ID, severity, fixing session). Section 2 "FAILED STEPS TO RE-RUN" = checklist steps currently marked fail, each with "Passes now" (sets the mark) and "Open step".
- **Detail**: `<ID> · fixed in <session>` label, VT323 title, "Open issue" ghost button. **Compare view** with mode buttons Side by side / Slider. Side by side: two panes, BEFORE (purple tag, 2px purple border) and AFTER (phosphor tag, 2px phosphor border). Slider: AFTER layer clipped by `inset(0 0 0 X%)`, 2px phosphor divider, full-area invisible range input (cursor `ew-resize`).
- "After screenshot" select (any capture; new unassigned ones are labelled `· new`). Production: auto-pick the first capture taken after the fixing session ended.
- Two quiet cards: "What should be true now" (expected + repro steps) and "What Claude changed" (last session summary + files).
- Footer (2px rule): **Verified** (primary) → status `verified` · input "Still broken? What you see now" · **Still broken** (danger) → status back to `open`, appends a `still broken` history entry, prepends the note to Actual.

### 3. Review › Captures
Purpose: triage screenshots.
- Drop banner (dashed): "Paste (⌘V) or drop screenshots anywhere on this page", watched-folder badge, filter All / Unassigned.
- Grid `repeat(auto-fill, minmax(220px,1fr))`, gap 20: card = thumbnail (with that issue's pins) + filename (ellipsis) + "NEW" badge if unassigned + select (Unassigned / issues / "+ New issue from this").
- Paste and drop work anywhere on the Review screens (global listeners).

### 4. Review › Docs & notes
Purpose: find context fast and attach it.
- `280px` list (search input; groups SPECS / NOTES / RECORDS / SESSION LOGS; title + path) | reader on dotted background: card with path, updated date, title block `<GROUP> | ATTACHED TO I-01 / NOT ATTACHED`, rendered markdown, actions "Attach to <current issue>" and "Open in editor".

### 5. Overview
Today card with 4 stat readouts · project cards grid (minmax 260px) with status badge, path/updated title block, pictogram + branch, session/memory counts · recent sessions table · context-budget meters.

### 6. Sessions
`240px` session list | transcript column | `260px` details (≥1280px; details drop below under 1280, list hides under 1000). Tabs Transcript / Tool calls / Diff / Raw output. LogStream rows `64px time | 56px kind | 1fr message`; kind colors user = phosphor, tool = lavender, ok/warn/error semantic. Composer input + Send. Details: SpecTable (agent, model, branch, tool calls, files changed, tests), context-window meter, "Memory in context". Actions: Pause (icon), Save to memory, Stop (danger).

### 7. Memory
Search / Scope select / tag chips toolbar · Tabs **All entries / Needs review (N)** · entry list (ID, title, body, scope/kind badges, warn "REVIEW" badge when unreviewed) | detail · "New memory" dialog (kind radios, scope, body, pin switch).
- **Memory review**: entries Claude saved (source = a session ID) start as unreviewed. Detail shows a dashed warn box: "Claude saved this in S-0142. It goes into every new <scope> session. Is it right?" with **Correct** (mark reviewed) · **Fix it** (inline mono textarea → Save correction) · **Wrong, delete** (danger).

### 8. Board
Purpose: every ticket across projects in one place.
- Toolbar: Project select · `N tickets · Nk tokens · drag cards between columns`. "Reset demo" in TopBar is prototype-only.
- 4 columns (min 230px each, horizontal scroll under 960px): **Open** (accent) · **Sent to Claude** (purple) · **Fixed · re-test** (info) · **Verified** (ok). Column head: VT323 21px phosphor + count badge, 2px purple rule. Drop target highlights with a 2px dashed phosphor border.
- Card: 2px purple border; ticket ID (lavender mono) + severity badge; title 13.5/500; meta row project · captures · attempts · tokens (warn when circling) · origin (review / round / session). "Going in circles?" warn badge when over the limit and not verified. Click: R-018 issues → Issues (or Verify if fixed); rounds → Rounds; others → Sessions.
- Drag-and-drop changes status (HTML5 DnD in the prototype; use dnd-kit in production) and posts `PATCH /api/issues/:id`.

### 9. Rounds
Purpose: see how a ticket's manual-test rounds trend and what carried over.
- Header: `<TICKET> · N rounds` + VT323 40px title.
- Round cards grid (minmax 200px): "ROUND NN" VT323 26px, stacked pass/fail bar (phosphor / danger), `date · N pass · N fail · N unmarked`. The newest round is **Live** — its results are the current Checklist marks. Selected card = phosphor border.
- **Step history** matrix: rows = step IDs + titles, columns = rounds; 14px squares (phosphor pass, danger fail, dashed outline unmarked); selected round column tinted.
- Two cards: round summary (file name + date in title block, note, Pass / Fail readouts) and "Carried over from round NN" — steps that failed last round with badges Now passes / Still fails / Not re-run.
- Rounds are discovered from checklist file names `NN-YYYY-MM-DD_<slug>-manual-tests[_reviewed].md` sharing a slug/ticket.

### 10. Notes
Purpose: a scratchpad per project instead of random text files.
- `220px` project list (with counts) | notes column (max 820px).
- Composer: 2px purple box on sunken bg, mono textarea, "⌘↵ to save" + Save note.
- Note card: time, Pinned / `→ issue` / `→ memory` badges, pin/unpin and delete icons; text; **Make issue** (creates an issue in the current review prefilled from the note and opens it) · **Save to memory**. Pinned notes sort first and get a phosphor border.

## Interactions & Behavior
- Last view persists (`localStorage`); in production use the URL (`/review/:id/issues`, etc.).
- Pin placement: one click in pin mode → pin at `(x%, y%)` of the image, focus its note; pins renumber on removal.
- Sending: optimistic status → `sent`, toast `I-01 sent to Claude Code · S-0143`; on failure revert + danger toast.
- Checklist Pass/Fail toggles are tri-state (none / pass / fail). Failing reveals the "what you saw" panel.
- Responsive breakpoints: Issues 1100 / 1480; Checklist index 1200; Docs 1100; Sessions 1000 / 1280.
- Focus: 2px phosphor outline, offset 2px, on every control.

## State Management
Server is the source of truth; the client caches per view (React Query / SWR) and subscribes to a WebSocket for live events.
- `review` (current), `issues[]`, `captures[]`, `checklist` (`{file, raw, parsed}`), `marks{stepId: {state, seen, issue}}`, `docs[]`, `sessions[]`, `transcript[sessionId]`, `memory[]`.
- Live events: `capture.added`, `session.event` (transcript line), `session.status`, `issue.updated` (e.g. Claude marks fixed), `checklist.created`, `memory.saved` (lands in Needs review), `capture.context` (console/network attached by the extension).

## Design Tokens
Copy `tokens/*.css` verbatim (`colors.css`, `typography.css`, `spacing.css`, `effects.css`, `fonts.css`). Spacing: 4px base (4, 8, 12, 16, 20, 24, 32, 40, 48, 64). Radius: 0 everywhere (pins and radio dots are the only circles). Shadows: none.

## Assets
- Fonts: `VT323-400.woff2`, `IBMPlexMono-{400,400-italic,500,600}.woff2` (Google Fonts, OFL).
- Icons: Lucide CDN — in production `npm i lucide-react` and set `strokeWidth={2}`, `strokeLinecap="square"`, `strokeLinejoin="miter"`.
- Pictograms: CSS only (`Pictogram.jsx`).
- No logo exists; the wordmark is VT323 text.

## Files
- v2 files: `IssueExtras.jsx` (CapturedContext, ReproSteps, IssueHistory, SpendLine, BatchSendDialog, renderTemplate), `ReviewVerify.jsx` (Verify tab + CompareView), `WorkspaceScreens.jsx` (Board, Rounds, Notes), mock data `featureData.js`.
- `ui_kits/dashboard/index.html` — entry; `Shell.jsx`, `ReviewScreen.jsx`, `ReviewIssues.jsx`, `ReviewChecklist.jsx` (markdown parser + `_reviewed.md` exporter — reuse the logic), `ReviewLibrary.jsx` (Captures + Docs), `OverviewScreen.jsx`, `SessionScreen.jsx`, `MemoryScreen.jsx`; mock data `data.js`, `reviewData.js`; sample checklist in `checklists/`.
- `components/**` — primitive components (Button, IconButton, Badge, Tag, Card, Pictogram, Input, Select, Checkbox, Radio, Switch, Tabs, Meter, SpecTable, StatReadout, Dialog, Toast, Tooltip, SideNav, LogStream) with `.d.ts` prop contracts and `.prompt.md` usage notes.
- `tokens/`, `styles.css`, `assets/fonts/`.
- `_ds_bundle.js` — compiled components for the prototype only; do not ship.
