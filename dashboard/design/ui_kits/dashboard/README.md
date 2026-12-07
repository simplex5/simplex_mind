# simplex_mind Dashboard — UI kit

Click-through mock of the simplex_mind dashboard, composed from the design-system primitives.

**Proposed, not recreated** — no existing product screens were provided. Layout follows the Simplex foundations; treat it as a starting draft.

Screens (`index.html`, last view persisted in localStorage):
- **Review desk** (`ReviewScreen.jsx` + `ReviewIssues.jsx`, `ReviewChecklist.jsx`, `ReviewLibrary.jsx`, data in `reviewData.js`) — the manual-review workflow. Issues: screenshot with numbered pins, expected/actual, attached docs, and a generated packet to copy or send to Claude Code. Checklist: renders a manual-test `.md` in the house format (`checklists/`; title, intro, `**Key:**` meta, `## ` sections, `- [ ] **S1. Title**` steps with commands, Pass/Fail criteria and `>` callouts). Pass/Fail per step, paste what you saw on fail, log an issue, then download or send back `<name>_reviewed.md` with `[x]` marks and `**Seen:**` blocks inserted. Marks persist per file in localStorage; "Open .md" loads any file in the same format. Captures: OS-screenshot inbox (real ⌘V paste and file drop work), assign to issues. Docs & notes: search specs/notes/records/session logs, attach to the current issue.
- **Overview** (`OverviewScreen.jsx`) — KPIs, project plates, recent sessions, context budget meters.
- **Sessions** (`SessionScreen.jsx`) — session list, transcript/tool calls/diff/raw tabs, composer (Enter sends), spec sidebar.
- **Memory** (`MemoryScreen.jsx`) — search/scope/kind filters, entry list + detail, "New entry" dialog, archive/inject with toasts.

Shared: `Shell.jsx` (SideNav + TopBar + Lucide `Icon` helper), `data.js` (fake data).


v2 additions: Verify tab (re-test queue + before/after compare, `ReviewVerify.jsx`), Board / Rounds / Notes screens (`WorkspaceScreens.jsx`), issue extras (captured console/network, dictated repro steps, session history, spend meter, prompt templates, ordered batch send — `IssueExtras.jsx`), Memory "Needs review". Mock data in `featureData.js`.
