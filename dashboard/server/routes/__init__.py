"""The API routes. Importing this package registers every one of them:

    health      GET /api/health                                  (P1)
    projects    GET /api/projects
    tickets     GET /api/tickets (?meta=1 adds the Board's card meta), /api/tickets/:id
                PATCH /api/tickets/:id (the Board's status move, only through ticket_db.update_ticket; DASH-D1-035)
    checklists  GET /api/checklists, /api/checklists/:project/:date/:name
    checklist_write
                GET, PUT /api/checklists/:project/:date/:name/marks (data/marks/, this repo's own state)
                POST /api/checklists/:project/:date/:name/reviewed  (the reviewed twin: the one write)
                POST /api/checklists/:project/:date/:name/finding   (a failed step's finding on its ticket,
                only through ticket_db.add_finding; DASH-D1-009 F29)
    memory      GET /api/memory, /api/memory/:id
                POST /api/memory/:id/retire, /api/memory/:id/restore (archive and restore, DASH-D1-012)
    memory_review
                GET /api/memory/review, POST, DELETE /api/memory/:id/reviewed (data/memory-reviewed.json),
                POST /api/memory/:id/correct, POST /api/memory, POST /api/memory/candidates/:id/approve,
                /reject (Needs review and New memory, DASH-D1-034)
    overview    GET /api/overview
    captures    GET, POST /api/captures, PATCH, DELETE /api/captures/:id, GET /api/captures/:id/image,
                POST /api/captures/:id/duplicate (data/captures/, this repo's own state; DASH-D1-008),
                GET, POST /api/captures/:id/context (the browser extension's console and network
                capture beside it; the one write that also takes a Chrome extension's Origin, DASH-D1-011)
    settings    GET, PUT /api/settings (data/settings.json: the screenshot folder, the circle limits)
    issues      GET, POST /api/issues, GET, PATCH /api/issues/:id, PUT /api/issues/:id/pinned-image,
                GET /api/templates (an issue is a user-reported bug ticket; DASH-D1-009),
                GET /api/issues/:id/spend, /api/issues/:id/after, POST /api/issues/:id/verify (DASH-D1-010)
    verify      GET /api/verify/failed-steps (fail marks of pending checklists, read from data/marks/)
    rounds      GET /api/rounds (a ticket's manual-test rounds: checklists, twins and data/marks/, read only; DASH-D1-031)
    sessions    GET /api/sessions, /api/sessions/:id, /api/sessions/:id/events (the brain's conversation
                history, read only through server/sessions.py; DASH-D1-030)
    docs        GET /api/docs, /api/docs/:project/:path, POST /api/docs/open (each project's docs index,
                read only; open in editor runs xdg-open, open (macOS) or os.startfile (Windows) on this
                machine; DASH-D1-032, DASH-D1-070)
    notes       GET, POST /api/notes, PATCH, DELETE /api/notes/:id, POST /api/notes/:id/restore,
                POST /api/notes/:id/memory (data/notes/, this repo's own state; Save to memory through
                memory_write.write_to_memory with an explicit scope; DASH-D1-029)
    goals       GET /api/goals (each project's goal.md, in its folder and every git worktree, with its phases'
                epic tickets and their work, read only through ticket_db; DASH-D1-076)
    devlog      GET /api/devlog (each project's changes since its last build and its known issues, derived from
                its tickets.db through ticket_db), PUT /api/devlog/build (the build mark in data/settings.json;
                DASH-D2-003)
    concepts    GET /api/concepts, /api/concepts/:project/:path (each project's concepts/**/*.md, read only
                through the docs index; DASH-D1-080)
    research    GET /api/research, /api/research/:project/:path (each project's research/**/*.md and *.html, read
                only through the docs index; DASH-D1-082)
    board_profiles
                GET, POST /api/board-profiles, PATCH, DELETE /api/board-profiles/:id (the Board's saved
                filter profiles in data/board-profiles.json, this repo's own state; DASH-D1-065)

Every read goes through the brain's own functions (server/brain.py, routes/common.py) and writes
nothing: ticket reads only through ticket_db (ruling R-D4), memory reads never through a
function that writes access bookkeeping (ruling R-D3, memory #369). The only writes are
checklist_write's (marks under data/marks/, and a checklist's `_reviewed.md` twin), the
dashboard's own data/ files: captures and their contexts under data/captures/ and data/settings.json (ruling R-D16),
an issue's pinned image and the file naming what it was drawn for under data/issues/, a memory's archive and restore, only through
memory_db.retire_entry() and restore_entry(), a note under data/notes/ and its Save to memory, the Board's
profiles in data/board-profiles.json, the reviewed memory ids in data/memory-reviewed.json, a memory's correction and a new memory, only through
memory_write.write_to_memory(), a distiller candidate's approval or rejection, only through
distiller.resolve(), a ticket's status from the Board and an issue's bug ticket, only through
ticket_db.create_ticket(), update_ticket() and append_note(), and a failed checklist step's finding on
the ticket it refers to, only through ticket_db.add_finding() (CLAUDE.md.ref rule 1). An issue's
spend is read from conversation_history.db only through agent_usage's read-only functions
(server/spend.py), and so are the sessions (server/sessions.py), whose memory in context is read
from hooks.db on a read-only connection.
"""

from server.routes import (  # noqa: F401
    board_profiles, captures, checklist_write, checklists, concepts, devlog, docs, goals, health, issues, memory,
    memory_review, notes, overview, projects, research, rounds, sessions, settings, tickets, verify,
)
