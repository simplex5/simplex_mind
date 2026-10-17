# Architecture: local server + Claude Code integration

> Verify the Claude Code CLI flags, SDK package names and hook event names below against the current Claude Code docs before building — they evolve. The design doesn't depend on any one mechanism; pick what's current.

## Shape

```
Browser (Vite/React)  ⇄  HTTP + WebSocket  ⇄  simplex_mind server (Node, localhost:4317)
                                                   │
                     ┌─────────────────────────────┼──────────────────────────────┐
                     │                             │                              │
          Claude Code runner              File watchers                    MCP server (stdio)
          (Agent SDK or `claude -p`)      screenshots dir, project docs     tools Claude can call
                     │                             │                              │
                     └──────── project repo on disk ┴──── .simplex/ data dir ─────┘
```

Single-user, local only. Bind to `127.0.0.1`. No auth beyond a random token in the URL/cookie.

## 1. Sending work to Claude Code
Two options; start with A.

**A. Claude Agent SDK** (TypeScript, e.g. `@anthropic-ai/claude-agent-sdk`): call `query({ prompt, options: { cwd: projectPath, resume: sessionId?, allowedTools, permissionMode } })` and iterate the streamed messages. Each message → normalize to a `SessionEvent` → persist → broadcast `session.event` over WebSocket. This drives the Sessions transcript, Tool calls tab and token/context meters.

**B. Headless CLI**: spawn `claude -p "<packet>" --output-format stream-json --verbose [--resume <sessionId>]` with `cwd` = project root; parse newline-delimited JSON from stdout the same way.

"Send to Claude Code" from an issue = build the packet (DATA_MODEL.md), include screenshot **file paths** (Claude Code can read image files from disk), then either resume the review's linked session or start a new one. Store the returned session id on the issue (`sent`).

Permissions: default to a conservative `permissionMode` and an allow-list; surface permission prompts in the UI later (out of scope for v1 — design doesn't show them).

## 2. Claude Code → dashboard
**MCP server (recommended).** Ship a small stdio MCP server (`simplex-mcp`) registered in the project's `.mcp.json`. Tools:
- `review_get_open_issues(reviewId?)` → issues with packets + screenshot paths
- `review_update_issue(id, status, note)` → e.g. mark `fixed` after a change
- `checklist_publish(path)` → tells the dashboard a new checklist `.md` exists (fires `checklist.created`)
- `checklist_get_results(path)` → marks + "seen" text, i.e. the `_reviewed.md` content
- `memory_add(scope, kind, title, body, tags)` / `memory_search(q)`
- `docs_search(q)`

The MCP server talks to the dashboard server over localhost HTTP.

**Hooks (optional, for live status without MCP).** Configure Claude Code hooks in `.claude/settings.json` to `curl` the server on events such as tool use, stop/finish and session start. Hook input JSON includes the session id and transcript path; forward it as-is to `POST /api/hooks/:event`.

**Transcript files.** Claude Code keeps session transcripts as JSONL under `~/.claude/projects/…`. The server can tail these to show sessions started outside the dashboard (read-only).

## 3. Screenshots
- Watch the OS screenshot folder (`chokidar`). macOS default is the Desktop unless changed (`defaults read com.apple.screencapture location`). Make the folder a setting.
- On new image: copy into `.simplex/captures/<id>.png`, record `{name, w, h, time}` (read size with `image-size`), broadcast `capture.added`.
- Paste/drop in the browser → `POST /api/captures` (multipart) → same path.

## 4. Docs, notes, records
Index configured globs per project (default `docs/**/*.md`, `notes/**/*.md`, `CHANGELOG.md`, `.simplex/sessions/*.md`), grouped by folder → Specs / Notes / Records / Session logs. Full-text search with MiniSearch (in-memory) — small enough. Watch for changes.

## 5. Checklists
- Location: `<project>/.simplex/checklists/NN-YYYY-MM-DD_<slug>-manual-tests.md` (configurable). Claude writes them (prompt it with the format in DATA_MODEL.md or via `checklist_publish`).
- Marks saved to `.simplex/checklists/<name>.marks.json` as the user clicks.
- "Send back" writes `<name>_reviewed.md` next to the original (exporter logic in `ui_kits/dashboard/ReviewChecklist.jsx → exportReviewed`) and sends Claude a short prompt pointing at it.

## 5b. v2 features
- **Console + network capture**: a small browser extension (Manifest V3) for the app under test. It keeps a ring buffer of console messages (via an injected script) and failed or recent requests (`chrome.webRequest` / `devtools.network`). On a hotkey, or when a new OS screenshot lands within ~5s, it posts the last 30s to `POST /api/captures/:id/context`. Make it opt-in per origin.
- **Dictation**: browser Web Speech API on the client. No server part. Split on "then"/"next".
- **Before/after**: when an issue goes to `fixed`, the server records the session end time, and the first capture after that is suggested as AFTER.
- **Fixed → re-test**: Claude marks an issue fixed through the MCP tool `issue_mark_fixed(id, summary, files)`. That appends a history entry, broadcasts `issue.updated`, and the issue shows up in Verify.
- **Rounds**: a glob over `.simplex/checklists/`, grouped by slug, results from each `.marks.json`, or by parsing `[x]` and `**Seen:**` in `_reviewed.md` files.
- **Memory review**: when Claude writes memory (MCP `memory_write`), store it with `reviewed: false`. Only reviewed entries, or all of them if the user turns that setting off, get injected into new sessions.
- **Spend**: aggregate `usage` per session and attribute it to the issue IDs in that session's prompt.

## 6. Storage
`<project>/.simplex/` (git-ignored): `reviews.json`, `issues/*.json`, `captures/` (+ `<id>.context.json`), `checklists/` (+ `.marks.json`), `memory.json`, `notes.json`, `templates.json`, `sessions/*.jsonl`. Use plain JSON files or SQLite (`better-sqlite3`) — SQLite once memory search matters.

## Suggested build order
1. Server skeleton + WebSocket + `.simplex/` storage; static UI shell with tokens.
2. Captures (folder watch, paste, drop) and Issues editor with pins → packet → **Copy** (useful before any Claude integration).
3. Checklist renderer + marks + `_reviewed.md` export.
4. Docs index + search + attach.
5. Claude runner (SDK) → Send, Sessions transcript.
6. MCP server for two-way updates; Memory.
