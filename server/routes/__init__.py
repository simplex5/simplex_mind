"""The API routes. Importing this package registers every one of them:

    health      GET /api/health                                  (P1)
    projects    GET /api/projects
    tickets     GET /api/tickets, /api/tickets/:id
    checklists  GET /api/checklists, /api/checklists/:project/:date/:name
    memory      GET /api/memory, /api/memory/:id
    overview    GET /api/overview

Every read goes through the brain's own functions (server/brain.py, routes/common.py) and writes
nothing: ticket reads only through ticket_db (ruling R-D4), memory reads never through a
function that writes access bookkeeping (ruling R-D3, memory #369).
"""

from server.routes import checklists, health, memory, overview, projects, tickets  # noqa: F401
