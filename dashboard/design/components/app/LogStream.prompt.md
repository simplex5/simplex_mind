Mono event log for agent sessions (Claude Code transcripts, tool calls, errors); use wherever a session's activity is shown.

```jsx
<LogStream style={{ height: 320 }} lines={[
  { time: "14:02:11", kind: "user", text: "Run the failing auth tests" },
  { time: "14:02:12", kind: "tool", text: "bash · pnpm test auth/" },
  { time: "14:02:19", kind: "error", text: "3 failed · token.spec.ts:42" },
]} />
```

- `kind` colours the kind column: user = accent, tool = faint ink, ok/warn/error = semantic.
- `inverse` gives an ink terminal surface for raw output.
