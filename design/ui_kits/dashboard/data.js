window.SMData = {
  projects: [
    { id: "orbit-api", name: "orbit-api", path: "~/dev/orbit-api", branch: "feat/token-refresh", status: "warn", sessions: 2, memory: 41, updated: "4 min ago", agent: "Claude Code" },
    { id: "ground-ui", name: "ground-ui", path: "~/dev/ground-ui", branch: "main", status: "ok", sessions: 1, memory: 37, updated: "22 min ago", agent: "Claude Code" },
    { id: "telemetry", name: "telemetry-pipe", path: "~/dev/telemetry-pipe", branch: "fix/backpressure", status: "danger", sessions: 1, memory: 29, updated: "1 h ago", agent: "Claude Code" },
    { id: "infra", name: "infra", path: "~/dev/infra", branch: "main", status: "ok", sessions: 0, memory: 21, updated: "yesterday", agent: "—" },
  ],
  sessions: [
    { id: "S-0142", project: "orbit-api", title: "Fix failing auth token tests", status: "running", started: "14:02", tokens: "48.2k", tools: 17 },
    { id: "S-0141", project: "telemetry-pipe", title: "Investigate backpressure stall", status: "error", started: "13:10", tokens: "91.6k", tools: 42 },
    { id: "S-0140", project: "ground-ui", title: "Refactor pass panel to grid", status: "done", started: "11:48", tokens: "33.0k", tools: 12 },
    { id: "S-0139", project: "orbit-api", title: "Add rate-limit middleware", status: "done", started: "09:15", tokens: "27.4k", tools: 9 },
  ],
  transcript: [
    { time: "14:02:11", kind: "user", text: "Run the failing auth tests and fix them." },
    { time: "14:02:12", kind: "tool", text: "bash · pnpm test src/auth" },
    { time: "14:02:19", kind: "error", text: "3 failed, 9 passed · token.spec.ts:42 expected expired=true, got false" },
    { time: "14:02:20", kind: "tool", text: "read · src/auth/token.ts" },
    { time: "14:02:24", kind: "agent", text: "isExpired() compares exp (seconds) against Date.now() (milliseconds). Converting exp to ms before the comparison." },
    { time: "14:02:27", kind: "tool", text: "edit · src/auth/token.ts  +2 −1" },
    { time: "14:02:28", kind: "tool", text: "bash · pnpm test src/auth" },
    { time: "14:02:35", kind: "ok", text: "12 passed" },
    { time: "14:02:36", kind: "agent", text: "All auth tests pass. Saving a memory note: JWT exp is in seconds across this repo." },
  ],
  memory: [
    { id: "M-128", scope: "orbit-api", kind: "convention", title: "JWT exp is in seconds", body: "All tokens issued by orbit-api store exp as UNIX seconds. Convert to ms before comparing with Date.now().", source: "S-0142", updated: "14:02", tags: ["auth", "jwt"] },
    { id: "M-127", scope: "telemetry-pipe", kind: "incident", title: "Backpressure stall at 4k msg/s", body: "Consumer stalls when the ring buffer fills; the producer retry loop never yields. Reproduce with load.sh --rate 4000.", source: "S-0141", updated: "13:41", tags: ["perf", "open"] },
    { id: "M-126", scope: "global", kind: "preference", title: "Use pnpm, never npm", body: "All repos use pnpm workspaces. Do not generate package-lock.json.", source: "manual", updated: "yesterday", tags: ["tooling"] },
    { id: "M-125", scope: "ground-ui", kind: "convention", title: "Panels use CSS grid", body: "Layout panels are grid-based with named areas. Avoid absolute positioning in pass panels.", source: "S-0140", updated: "11:59", tags: ["ui"] },
    { id: "M-124", scope: "infra", kind: "fact", title: "Staging runs on k3s", body: "Staging cluster is k3s on three nodes. kubectl context: stg-k3s.", source: "manual", updated: "2 days ago", tags: ["k8s"] },
  ],
};
