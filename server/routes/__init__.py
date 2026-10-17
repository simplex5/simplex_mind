"""The API routes. Importing this package registers every one of them:

    health      GET /api/health                                  (P1)
    projects    GET /api/projects
    tickets     GET /api/tickets, /api/tickets/:id
    checklists  GET /api/checklists, /api/checklists/:project/:date/:name
    checklist_write
                GET, PUT /api/checklists/:project/:date/:name/marks (data/marks/, this repo's own state)
                POST /api/checklists/:project/:date/:name/reviewed  (the reviewed twin: the one write)
    memory      GET /api/memory, /api/memory/:id
                POST /api/memory/:id/retire, /api/memory/:id/restore (archive and restore, DASH-D1-012)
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
    notes       GET, POST /api/notes, PATCH, DELETE /api/notes/:id, POST /api/notes/:id/restore,
                POST /api/notes/:id/memory (data/notes/, this repo's own state; Save to memory through
                memory_write.write_to_memory with an explicit scope; DASH-D1-029)

Every read goes through the brain's own functions (server/brain.py, routes/common.py) and writes
nothing: ticket reads only through ticket_db (ruling R-D4), memory reads never through a
function that writes access bookkeeping (ruling R-D3, memory #369). The only writes are
checklist_write's (marks under data/marks/, and a checklist's `_reviewed.md` twin), the
dashboard's own data/ files: captures and their contexts under data/captures/ and data/settings.json (ruling R-D16),
an issue's pinned image and the file naming what it was drawn for under data/issues/, a memory's archive and restore, only through
memory_db.retire_entry() and restore_entry(), a note under data/notes/ and its Save to memory, only through
memory_write.write_to_memory(), and an issue's bug ticket, only through
ticket_db.create_ticket(), update_ticket() and append_note() (CLAUDE.md.ref rule 1). An issue's
spend is read from conversation_history.db only through agent_usage's read-only functions
(server/spend.py).
"""

from server.routes import (  # noqa: F401
    captures, checklist_write, checklists, health, issues, memory, notes, overview, projects, settings, tickets, verify,
)
