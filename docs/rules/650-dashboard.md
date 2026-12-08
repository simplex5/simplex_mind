# 650 Dashboard: the brain's browser dashboard in `dashboard/`

Rule file 650 of the index in CLAUDE.md. Read it whole before the work it covers. Paths below are
relative to `dashboard/` unless they start with the brain's own folders.

## What it is

The dashboard (`simplex-dashboard`) is a local browser dashboard for working with Claude Code over
the brain's own data. It is a window onto data that already exists: the brain's tickets
(`database/tickets.db` and every registered project's `<path>/database/tickets.db`), memory,
manual-test checklists (`<repo>/testing/<date>/`) and conversation history. It keeps no second store
of tickets, memories or checklists (user decision 2026-10-16, memory #367).

- **Part of the brain since 2026-12-05 (SIMP-D2-241).** It was the separate repo `simplex_dashboard`
  (DASH tickets); its history came along under `dashboard/`. New dashboard work is brain work: SIMP
  tickets with `--subject dashboard`, the brain's git rules (rule 630), commits through `git_commit.py`.
- Retiring the old project (user decisions 2026-12-05, memory SIMP-M-D2-332), on each machine by its own
  session: copy the machine's unfinished DASH tickets into SIMP tickets (`--subject dashboard`, same type,
  priority and status, the DASH notes as one note; a DASH ticket a SIMP ticket already covers gets a note
  there instead), note the SIMP id on each DASH ticket, carry the project's memory.db entries into
  simplex_mind memory, then delete the `simplex_dashboard` entry from projects.yaml. D2 did so on
  2026-12-05, D1 on 2026-12-08 (SIMP-D1-284). The old clone and the GitHub repo `simplex_dashboard` stay
  until every machine has moved; then the user archives the GitHub repo.
- A machine whose old clone holds commits it never pushed merges them before anything else: fetch the old
  clone's `develop` by its path, `git merge -X subtree=dashboard FETCH_HEAD`, keep `CLAUDE.md.ref` deleted
  (its new text goes into this file), never hand-merge `web/dist` (rebuild it), and check with
  `git merge-base --is-ancestor <old clone's HEAD> HEAD`. The entry leaves projects.yaml last: a DASH ticket
  id, a DASH-M memory id and an old memory number resolve only while it is registered.

## Stack

- `web/`: Vite + React + TypeScript. Exact versions pinned in `web/package.json` (no `^`/`~`).
  Node is v22 (nvm). Icons `lucide-react` with `strokeWidth={2}`, `strokeLinecap="square"`,
  `strokeLinejoin="miter"`. Plain CSS custom properties; no UI library.
- `server/`: Python, standard library only (`http.server.ThreadingHTTPServer`). It runs on the
  brain's venv interpreter and imports the brain's modules by path from its own checkout's
  `src/utils/agent_skills` (`server/brain.py`: `BRAIN_ROOT` is `dashboard/`'s parent; a worktree's
  dashboard runs on that worktree's brain). No package is added to the venv.
- At startup the server checks the brain against `server/brain_check.py`'s `REQUIRED` table (every
  brain module it imports and every attribute it reads on them) and refuses to start, naming each
  missing item and the brain's branch and commit, before it touches the token file or the port. A
  new brain call goes into that table and one no longer read comes out of it:
  `server/tests/test_brain_check.py` reads the server's code and fails otherwise (DASH-D1-072).
- Binds `127.0.0.1:4317` only. Every `/api/*` request needs the random token the server prints
  at start as `http://127.0.0.1:4317/#token=<token>`: the page keeps it in `localStorage` (scoped
  to the exact origin, port included) and sends it as an `X-SM-Token` header. No cookie, because
  browsers send cookies to every port of 127.0.0.1 (ruling R-D8, memory #371). The static app
  holds no data and is served without the token.
- Live updates poll every 5 seconds in v1; no WebSocket yet.

## Rules of the data

1. **Every write goes through a brain function.** The server never opens a brain database for
   writing itself, so the closure guard, memory scope and duplicate rules apply unchanged.
   Reads go through the brain's own read functions (`ticket_db.list_tickets_all`, `get_ticket`,
   `memory_db.list_entries`, `entry_chain`) on the brain's own connections, which may run the
   brain's forward-only schema migrations like any `simplex` command (rulings R-D4, R-D9,
   memories #369, #372). SQL the server writes itself (the memory search) opens read-only
   (`mode=ro`). Apart from those brain migrations, reads never write rows, access bookkeeping
   or files. The Concepts page (DASH-D1-080) reads each registered project's `concepts/**/*.md`
   through the docs index (`server/routes/concepts.py`) and never writes one; its reader draws a fenced
   block of language `concept-map` as a node map (`web/src/concepts/conceptMap.ts` documents the line format;
   the user rejected a text diagram on 2026-11-18), and Docs shows the same block as code. The Research page
   (DASH-D1-082) reads each registered project's `research/**/*.md` and `research/**/*.html` the same way
   (`server/routes/research.py`; any other file there, a PDF or a spreadsheet, is left out by the globs) and
   never writes one; it shows an HTML file in an iframe whose `sandbox` allows only links opening a new tab
   and a Content-Security-Policy that fetches nothing (`web/src/research/model.ts` FRAME_SANDBOX,
   FRAME_POLICY), so a saved web page runs no script and cannot reach the token. The list panels of Concepts and Research collapse like the side bar
   (`web/src/shell/ListPanel.tsx`), remembered in localStorage like it. The databases are WAL, so
   the hooks are never blocked.
2. **What the dashboard writes.** Into a repo, exactly one kind of file: a checklist's
   `<name>_reviewed.md` twin, beside the original under that repo's `testing/`. Only checkbox
   characters change, plus a fenced evidence block after each step that has evidence:
   `**Seen:**` on a passed or failed step, `**Evidence:**` on an unmarked one (R-D40). It never
   overwrites an existing twin without an explicit overwrite (R-D6). Into the brain, only through its
   functions (rule 1): bug tickets for Issues (create, update, append_note; memory #382), a
   ticket's status moved on the Board (`update_ticket`, the closure guard deciding; memory #408), a
   memory's archive and restore, a new memory, a correction and a note's Save to memory
   (`write_to_memory`, with supersedes for a correction; DASH-D1-029, DASH-D1-034), a distiller
   candidate's approval or rejection, only on the user's click (`distiller.resolve`; R-D39), and a
   finding on the ticket a failed checklist step refers to (`add_finding`, from the runner's Add
   finding; DASH-D1-009 F29, R-D51). The runner's Log issue no longer creates a bug ticket: a
   failed step's issue is that finding (memory #447). Into
   the git-ignored `dashboard/data/` only: `marks/`, `captures/`
   (images, their json and `.context.json`; R-D16, R-D36), `issues/<ticket>-pins.png` with its `.for` stamp of what it was drawn for (R-D24),
   `notes/` (DASH-D1-029), `memory-reviewed.json` (memory ids only, R-D39),
   `board-profiles.json` (the Board's saved filter profiles, DASH-D1-065),
   `settings.json` (with each project's last build time for the Devlog, `build_mark`; DASH-D2-003),
   `templates.json` if the user makes one. Outside those, two acts: Open in editor
   opens an indexed doc with the system's opener (`xdg-open` on Linux, `open` on macOS, `os.startfile` on
   Windows; DASH-D1-032, DASH-D1-070), and Delete (Linux only; DASH-D1-071) moves
   a screenshot (the watched folder's original, or the stored copy) to the system trash, after a
   confirm dialog naming the paths (memory #386); nothing is ever deleted for good.
3. Checklist marks in progress are saved under `dashboard/data/marks/` (git-ignored), never
   beside the checklist: `git_commit.py` stages `testing/`. `simplex checklist marks` writes there
   too (it finds the runner as this checkout's `dashboard/`). On a machine that ran the old separate
   clone, the launcher copies that clone's `data/` once, without overwriting, and stamps
   `data/.copied-from-old-clone`.
4. A file path from the browser is resolved and must stay inside the place it belongs to: a
   checklist under a registered repo's `testing/` folder, an issue's Context doc inside its
   project's folder; anything else is refused. The one exception is the watched screenshot folder
   (a setting the user types on the Captures screen), which may be any existing folder except the
   capture store itself; the watcher only reads it and only Delete moves a file out of it.
5. The server imports the brain code of its own checkout. A change to a brain function the
   dashboard reads updates `server/brain_check.py`'s `REQUIRED` table in the same commit; a
   dashboard bug is fixed in `dashboard/`, a brain bug in the brain, each under its own ticket.
6. Ticket statuses and memory types are the brain's own (statuses open, in_progress, blocked,
   pending_user_verification, done, wont_fix, merged; types fact, preference, event, insight,
   task, relationship, decision), not the hand-off's.

## Devlog and Known issues come from tickets (user decision 2026-11-17, DASH-D2-003)

Nothing on these two screens is written by hand ('im not writing any of this by hand'). A change since
the last build is a bug, feature or improvement ticket done or waiting on the user after the project's
build mark; a known issue is an open, in-progress or blocked bug or improvement ticket (server/devlog.py).
The text is the ticket's player line, the newest note starting `PLAYER:` that agents write (simplex_mind
CLAUDE.md "Player line", SIMP-D2-219), else its title with a NO PLAYER LINE badge.

## Lists: sort and filter on every one (standing rule, user decision 2026-10-17)

Every list the dashboard shows (cards, rows, columns, a queue, the steps of a checklist, findings,
notes) ships with sort and filter controls built from the shared filters-by-variables row and sort
control (DASH-D1-013): a chip group per variable (OR within a group, AND across groups) and a sort
select with a direction toggle, over the fields that list actually holds (dates, priority or
severity, type, status, project). Their state lives in the URL, so Back and reload keep it (memory
#381). A piece that adds a list names its sort and filter variables in its brief and tests them; a
list without them is not done. (Memory #384; the user's words: 'file all of them and add the
standing rule'.)

## Design reference

`design/` is the user's design hand-off, copied from `simplex_mind/design/simplex_mind Design
System/` on 2026-10-16. Read-only reference: tokens (`design/tokens/*.css`) and fonts
(`design/assets/fonts/`) are copied into `web/` verbatim; components in
`design/components/**` (`.jsx` + `.d.ts` + `.prompt.md`) are ported to `.tsx`; screens follow
`design/ui_kits/dashboard/` and `design/design_handoff_review_dashboard/README.md`.
`design/_ds_bundle.js` is the prototype's bundle and is never shipped.

The hand-off's architecture (Node server, `.simplex/` store, its own memory kinds and issue
statuses) is deliberately NOT followed; its screen designs, tokens and checklist parser
contract (`DATA_MODEL.md`) are. Copy rules: labels mono uppercase, product name `simplex_mind`
lowercase, no emoji, no exclamation marks.

**Placeholder content:** the prototype's sample data (`design/ui_kits/dashboard/data.js`,
`reviewData.js`, `featureData.js`, the sample checklist) and any fixture data in tests. A problem
that exists only in that sample data is placeholder-only (simplex_mind Ticket Protocol).

## Commands

Run from `dashboard/` (`cd dashboard` in the brain checkout); `PY` is the brain's venv python
(`../venv/bin/python`, on Windows `../venv/Scripts/python.exe`).

```bash
simplex-dashboard                     # the one command: rebuilds web/dist when its .source-hash differs and npm exists, starts the server, opens the browser linked (bin/simplex-dashboard; Linux, macOS, Git Bash)
SIMPLEX_DASHBOARD_PORT=4320 simplex-dashboard   # another port than 4317 (passed to the server as --port)
bin/install                           # makes simplex-dashboard callable: symlink in ~/.local/bin (Linux, macOS), wrapper in ~/bin (Git Bash); run again after the move from the old clone
(cd web && npm install)               # once
(cd web && npm run dev)               # Vite dev server (proxies /api to 4317)
(cd web && npm run build)             # -> web/dist, served by the server; postbuild writes web/dist/.source-hash (bin/source-hash)
(cd web && npx vitest run)            # web tests
$PY -m server                         # start, prints the URL with token
(cd extension && node --test)         # the capture extension's tests (no dependencies; load it unpacked in Chrome, extension/README.md)
```

The server tests run with the brain's pytest (`pyproject.toml` collects `dashboard/server/tests`
and puts `dashboard/` on the path), so `simplex ci` runs them; ruff checks `server/` with the brain.

Every merge to develop that changes web/ commits the rebuilt web/dist with its .source-hash (the
other computers have no Node), built only when `git status --short --ignored web/src` prints nothing: the
stamp hashes every file there, so a stray one makes Node-less machines report older sources.

## Testing

- Server tests are hermetic: temporary memory.db / tickets.db built with the brain's own
  functions, a temporary `testing/` tree. A test never reads or writes a live database or a live
  checklist.
- `.work/` (delegated-work papers holding copies of source and tests) is excluded from vitest,
  tsc, eslint and pytest collection.
- Manual-test checklists for dashboard work are in the brain's `testing/<date>/` (rule 410), the
  ones made before the move included (moved from `dashboard/testing/` on 2026-12-05).

## Key files

```
dashboard/
├── README.md              <- what it is and how to install it on another computer
├── bin/                   <- simplex-dashboard (the launcher), install (makes it callable), source-hash (the build stamp)
├── design/                <- the user's design hand-off (reference, read-only)
├── web/                   <- Vite + React + TS front end; web/dist (the build, with .source-hash) is committed
├── extension/             <- Chrome MV3 console/network capture extension, loaded unpacked (DASH-D1-011)
├── server/                <- Python stdlib server over the brain
├── tools/checklist-pass/  <- make_sandbox.sh (a brain copy with a dashboard server on its own port), steps.py (step ids); apply_marks.py and verifier-brief-template.md are superseded by the checklist-pass skill
├── docs/handover/         <- hand-over notes for other sessions (2026-10-19-checklist-agent-pass.md: how checklists are run)
└── data/                  <- local state (git-ignored): marks/, captures/, issues/, notes/, memory-reviewed.json, board-profiles.json, settings.json, token
```

## Claude Code only: subagent delegation

Dashboard code is brain code: sized pieces go to `implementer-<size>` and their review to
`code-reviewer-<size>` (rule 420; S has no review). Record-keeping goes to `scribe`.
