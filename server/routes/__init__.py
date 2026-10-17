"""The API routes. Importing this package registers every one of them:

    health      GET /api/health                                  (P1)
    projects    GET /api/projects
    tickets     GET /api/tickets, /api/tickets/:id
    checklists  GET /api/checklists, /api/checklists/:project/:date/:name
    checklist_write
                GET, PUT /api/checklists/:project/:date/:name/marks (data/marks/, this repo's own state)
                POST /api/checklists/:project/:date/:name/reviewed  (the reviewed twin: the one write)
    memory      GET /api/memory, /api/memory/:id
    overview    GET /api/overview

Every read goes through the brain's own functions (server/brain.py, routes/common.py) and writes
nothing: ticket reads only through ticket_db (ruling R-D4), memory reads never through a
function that writes access bookkeeping (ruling R-D3, memory #369). The only writes are
checklist_write's: marks under data/marks/, and a checklist's `_reviewed.md` twin.
"""

from server.routes import checklist_write, checklists, health, memory, overview, projects, tickets  # noqa: F401
