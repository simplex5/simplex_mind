# Data model, formats, API

## Entities (TypeScript)
```ts
type Severity = "blocker" | "major" | "minor" | "polish";
type IssueStatus = "open" | "sent" | "fixed" | "won't fix";

interface Review { id: string; title: string; project: string; branch: string; commit: string; session?: string; createdAt: string }

interface Pin { x: number; y: number; note: string }           // x,y = % of image width/height
interface Issue {
  id: string; reviewId: string; title: string; severity: Severity; area: string; status: IssueStatus;
  expected: string; actual: string;
  capture: string | null; pins: Pin[];                           // capture id
  docs: string[];                                                 // doc ids
  sent: string | null;                                            // Claude session id
  checklistStep?: { file: string; stepId: string };
}

interface Capture { id: string; name: string; path: string; w: number; h: number; time: string; issue: string | null }

interface Doc { id: string; group: "Specs" | "Notes" | "Records" | "Session logs"; title: string; path: string; updated: string }

type Mark = { state: "pass" | "fail" | null; seen?: string; issue?: string };
interface ChecklistFile { name: string; path: string; raw: string; marks: Record<string, Mark> }

interface Session { id: string; project: string; title: string; status: "running" | "done" | "error"; started: string; tokens: number; tools: number }
interface SessionEvent { time: string; kind: "user" | "agent" | "tool" | "ok" | "warn" | "error"; text: string }

interface Memory { id: string; scope: string; kind: "convention" | "incident" | "preference" | "fact"; title: string; body: string; source: string; tags: string[]; updated: string; pinned?: boolean }
```

## v2 additions
```ts
type IssueStatus = "open" | "sent" | "fixed" | "verified" | "won't fix";
interface Issue {           // added fields
  repro: string[];                       // ordered steps
  console: { time: string; kind: "error" | "warn" | "tool"; text: string }[];
  network: { method: string; url: string; status: number; ms: number }[];
  history: { session: string; when: string; summary: string; files: string[]; tokens: number; result: "introduced" | "still broken" | "fixed" }[];
  tokens: number;                        // k tokens spent across sessions on this issue
  verify?: { after?: string };           // capture id of the after screenshot
}
interface PromptTemplate { id: string; name: string; intro: string; outro: string }
interface Round { n: string; date: string; file: string; note: string; live?: boolean; results: Record<string, "pass" | "fail" | undefined> }
interface Ticket { id: string; ticket: string; project: string; title: string; severity: Severity; status: IssueStatus; tokens: number; attempts: number; captures: number; review: string }
interface Note { id: string; project: string; text: string; time: string; pinned: boolean; promoted?: "issue" | "memory" }
interface MemoryEntry { reviewed: boolean }  // false when source is a session and the user hasn't confirmed it
const circleLimit = { attempts: 3, tokensK: 80 }; // per-project setting
```
Token spend per issue: sum `usage` from every session whose prompt included that issue ID (headless JSON output and Agent SDK result messages report usage).

Batch packet: `template.intro` + "Fix these in order. Finish and test each one before starting the next." + each issue packet separated by `---` + `template.outro`.

Extra routes:
```
POST   /api/issues/batch          {ids[], template}  → { sessionId }
POST   /api/issues/:id/verify     {result: "verified" | "still broken", note?}
GET    /api/rounds?ticket=SIMP-…  → Round[]
GET    /api/board?project=…       → Ticket[]
GET/POST/PATCH/DELETE /api/notes
PATCH  /api/memory/:id            {reviewed?, body?}
POST   /api/captures/:id/context  {console[], network[]}   (from the browser extension)
```

## Issue packet (sent to Claude / copied)
```
## I-01 · Pass panel clips countdown at 1280px
Review R-018 · ground-ui @ feat/pass-panel (a41c9e2)
Severity: major · Area: Pass panel

Expected
Countdown stays on the same row as the pass name at every width from 1024px up.

Actual
At 1280px the header takes the full row, the countdown wraps underneath and is clipped by the panel edge.

Screenshot: .simplex/captures/c1.png
  [1] at 74%, 16% — Countdown clipped by panel edge
  [2] at 28%, 16% — Header spans the full row

Context
  docs/specs/pass-panel.md
  docs/decisions/ADR-007-grid-panels.md
```
In production use the absolute or repo-relative capture path, not the original OS filename. Optionally also render a copy of the screenshot with pins burned in (numbered circles) and attach that path, since Claude sees the image, not the coordinates.

## Checklist markdown format (parser contract)
See the sample in `ui_kits/dashboard/checklists/`. Rules the renderer follows:
- `# Title` → document title.
- Text before the first `##` → intro. Lines `**Key:** value` (value may wrap to following lines) → meta table.
- `## Section` → section. `---` lines are ignored.
- `- [ ] **ID. Title**` (ID = letters+digits, e.g. `P1`, `S3`) → a step. `[x]` is accepted on input. Indented lines that follow belong to the step (blank lines allowed while the next non-blank line is indented).
- Inside a step: fenced ``` code → command block with copy; `Pass: …` / `Fail: …` → criteria rows; `> …` → callout; `| table |` → table; `- ` → bullet; other text → paragraph.
- Inline: `` `code` `` and `**bold**`.
- Ticket id: first match of `[A-Z]+-[A-Z]\d+-\d+` in intro/title. Round + date: filename prefix `NN-YYYY-MM-DD_`.

**Export (`<name>_reviewed.md`)**: original file with each step's checkbox set to `[x]` if marked pass, else `[ ]`; after the last line of each failed step insert:
```
      **Seen:**
      ```
      <what the user pasted>
      ```
```

## REST + WebSocket (suggested)
```
GET    /api/projects
GET    /api/reviews/:id                    POST /api/reviews
GET    /api/reviews/:id/issues             POST /api/reviews/:id/issues
PATCH  /api/issues/:id                     POST /api/issues/:id/send        → { sessionId }
POST   /api/reviews/:id/send-open          → sends all open issues in one prompt
GET    /api/captures?unassigned=1          POST /api/captures (multipart)   PATCH /api/captures/:id
GET    /api/captures/:id/image
GET    /api/checklists                     GET  /api/checklists/:name       PUT /api/checklists/:name/marks
POST   /api/checklists/:name/export        → writes _reviewed.md            POST /api/checklists/:name/send-back
GET    /api/docs?q=                        GET  /api/docs/:id
GET    /api/sessions                       GET  /api/sessions/:id/events    POST /api/sessions/:id/message
POST   /api/sessions/:id/stop
GET/POST/PATCH /api/memory
POST   /api/hooks/:event                   ← Claude Code hooks

WS /ws  events: capture.added · issue.updated · checklist.created · session.event · session.status · memory.updated
```
