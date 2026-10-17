// The Sessions page's and the Overview's recent sessions' view state, all of it in the URL (memory #381):
// the list's sort and filters, the open session, its tab, the transcript's kind chips and the chosen
// tool call (DASH-D1-030, DASH-D1-033).
import type { Session, SessionEvent, SessionEventKind, SessionList, SessionMemory } from "../api/types";
import { chosenValues, type FilterValue, type FilterVariable } from "../screens/filters";
import { compareBy, sortState, type SortOption } from "../screens/sort";
import { TAKEN } from "../captures/model";

export const PAGE_SIZE = 50;
export const EVENTS_PAGE = 200;
/** Live updates poll every 5 seconds (CLAUDE.md.ref, Stack). */
export const POLL_MS = 5000;
export const SEARCH_DEBOUNCE_MS = 300;
/** The project chip of a session with no project (`?project=none`, the server's own value). */
export const NO_PROJECT = "none";
/** The brain command that stores the headers of sessions ingested before headers existed (a write: the user's to run). */
export const REBUILD_HEADERS = "simplex history ingest --rebuild-headers";
/** What the composer, Pause, Save to memory and Stop wait for. */
export const RUNNER_TITLE = "Starting and steering Claude sessions is the Claude runner's (DASH-D1-037), not built yet";

/** A status Badge's tone and text (Shell.jsx statusTone / statusLabel). */
export const STATUS_TONE = { running: "accent", done: "neutral" } as const;
export const STATUS_LABEL = { running: "Running", done: "Done" } as const;

export const TABS = ["transcript", "tools", "diff", "raw"] as const;
export type SessionTab = (typeof TABS)[number];

/** The tab the URL names (`?tab=`), Transcript when it names none or an unknown one. */
export function tabOf(query: URLSearchParams): SessionTab {
  const raw = query.get("tab");
  return (TABS as readonly string[]).includes(raw ?? "") ? (raw as SessionTab) : "transcript";
}

/** The server sorts the whole list (`sort=`, `dir=` of /api/sessions); the page keeps the order it gets. */
const SERVER_SORTED = (): number => 0;

/** The list's sorts: Started (the default, newest first), Last activity (the last message), Tokens (fresh) and Messages, most first. */
export const SESSION_SORTS: readonly SortOption<Session>[] = [
  { value: "started", label: "Started", asc: "Oldest first", desc: "Newest first", defaultDir: "desc", compare: SERVER_SORTED },
  { value: "last", label: "Last activity", asc: "Oldest first", desc: "Newest first", defaultDir: "desc", compare: SERVER_SORTED },
  { value: "tokens", label: "Tokens", asc: "Least first", desc: "Most first", defaultDir: "desc", compare: SERVER_SORTED },
  { value: "messages", label: "Messages", asc: "Fewest first", desc: "Most first", defaultDir: "desc", compare: SERVER_SORTED },
];

/** The status chips: `?status=running,done`. */
export const STATUS_FILTER: FilterVariable<Session> = {
  key: "status", label: "Status", field: "status",
  values: [{ value: "running", label: "Running" }, { value: "done", label: "Done" }],
};

/** The Started chips, as `?started=today,7d`: the Captures' Taken bands (a session of today is also in the last 7 and 30 days). */
export const STARTED_FILTER: FilterVariable<Session> = {
  key: "started", label: "Started", field: "started", values: TAKEN.map((t) => ({ value: t.value, label: t.label })),
};

/** The one-chip group `?subagents=yes`: sessions that ran a subagent. */
export const SUBAGENTS_FILTER: FilterVariable<Session> = {
  key: "subagents", label: "Has subagents", hideLabel: true, field: "subagents",
  values: [{ value: "yes", label: "Has subagents" }], bucket: (raw) => (typeof raw === "number" && raw > 0 ? "yes" : null),
};

/**
 * The one-chip group `?automated=show`: sessions with no user prompt (automated runs) are hidden
 * unless it is on.
 */
export const AUTOMATED_FILTER: FilterVariable<Session> = {
  key: "automated", label: "Automated", hideLabel: true, field: "automated",
  values: [{ value: "show", label: "Automated" }], bucket: (raw) => (raw === true ? "show" : null),
};

/** The one-chip group `?tickets=yes`: sessions that mention a ticket id. */
export const TICKETS_FILTER: FilterVariable<Session> = {
  key: "tickets", label: "Has tickets", hideLabel: true, field: "tickets",
  values: [{ value: "yes", label: "Has tickets" }], bucket: (raw) => (Array.isArray(raw) && raw.length > 0 ? "yes" : null),
};

/** A project chip's value: the project's name, or `none`. */
export const projectValue = (name: string | null): string => name ?? NO_PROJECT;

/**
 * The Project chips (`?project=a,b`), one per project the history holds sessions of (the list
 * answer's `projects`, most sessions first), plus a chosen value no longer among them so it can be
 * removed. `pending` until the first answer.
 */
export function projectFilter(list: SessionList | null, query: URLSearchParams, key = "project"): FilterVariable<Session> {
  const values: FilterValue[] = (list?.projects ?? []).map((p) => ({ value: projectValue(p.name), label: p.name ?? "No project", ownCase: p.name !== null }));
  for (const v of (query.get(key) ?? "").split(",").map((s) => s.trim()).filter(Boolean)) {
    if (!values.some((o) => o.value === v)) values.push({ value: v, label: v === NO_PROJECT ? "No project" : v, ownCase: v !== NO_PROJECT });
  }
  return {
    key, label: "Project", field: "project", values, bucket: (raw) => projectValue(typeof raw === "string" ? raw : null),
    ...(list === null ? { pending: "Loading projects…" } : {}),
  };
}

/** {project value: sessions} for the Project chips' counts. */
export function projectCounts(list: SessionList | null, key = "project"): Record<string, Record<string, number>> {
  return { [key]: Object.fromEntries((list?.projects ?? []).map((p) => [projectValue(p.name), p.sessions])) };
}

/** Every chip's count, from the list answer (each over every session, whatever the filters). */
export function chipCounts(list: SessionList | null): Record<string, Record<string, number>> {
  return {
    ...projectCounts(list),
    [STATUS_FILTER.key]: { running: list?.statuses?.running ?? 0, done: list?.statuses?.done ?? 0 },
    [TICKETS_FILTER.key]: { yes: list?.with_tickets ?? 0 },
    [SUBAGENTS_FILTER.key]: { yes: list?.with_subagents ?? 0 },
    [STARTED_FILTER.key]: { ...(list?.started ?? {}) },
    [AUTOMATED_FILTER.key]: { show: list?.automated ?? 0 },
  };
}

/** The URL's values of a chip key as they are (a list's chip values may come from the same answer). */
function rawValues(query: URLSearchParams, key: string): string[] {
  return (query.get(key) ?? "").split(",").map((v) => v.trim()).filter(Boolean);
}

/**
 * /api/sessions for the Sessions page's URL: `q`, the chips (`project`, `status`, `started`,
 * `tickets`, `subagents`, `automated`) and the sort, each left out when unset or the default, then
 * `tz` (the browser's Date.getTimezoneOffset(), which the Started bands and their counts are taken
 * by), `limit` and `offset`.
 */
export function sessionsPath(query: URLSearchParams, limit: number = PAGE_SIZE, offset = 0, tz: number = new Date().getTimezoneOffset()): string {
  const params = new URLSearchParams();
  const q = (query.get("q") ?? "").trim();
  if (q) params.set("q", q);
  const projects = rawValues(query, "project");
  if (projects.length) params.set("project", projects.join(","));
  for (const v of [STATUS_FILTER, STARTED_FILTER]) {
    const chosen = chosenValues(query, v);
    if (chosen.length) params.set(v.key, chosen.join(","));
  }
  if (chosenValues(query, TICKETS_FILTER).length) params.set("tickets", "yes");
  if (chosenValues(query, SUBAGENTS_FILTER).length) params.set("subagents", "yes");
  if (chosenValues(query, AUTOMATED_FILTER).length) params.set("automated", "show");
  const { option, dir } = sortState(query, SESSION_SORTS);
  if (option !== SESSION_SORTS[0]) params.set("sort", option.value);
  if (dir !== option.defaultDir) params.set("dir", dir);
  params.set("tz", String(tz));
  params.set("limit", String(limit));
  params.set("offset", String(offset));
  return "/api/sessions?" + params.toString().replace(/%2C/gi, ",");
}

/**
 * /api/sessions for the Overview's recent sessions: the newest RECENT_ROWS of the projects chosen
 * (`?rs.project=`), automated sessions left out (the server's default). Nothing else of the
 * Overview's URL is sent: its other keys belong to the project cards.
 */
export function recentPath(query: URLSearchParams): string {
  const params = new URLSearchParams();
  const projects = rawValues(query, RECENT_PREFIX + "project");
  if (projects.length) params.set("project", projects.join(","));
  params.set("limit", String(RECENT_ROWS));
  params.set("offset", "0");
  return "/api/sessions?" + params.toString().replace(/%2C/gi, ",");
}

// -- the transcript

export const EVENT_KINDS: readonly SessionEventKind[] = ["user", "agent", "tool", "ok", "warn", "error"];
/** The transcript's kind chips, as `?t.kind=user,agent` (the key prefixed: a second list on the screen). */
export const KIND_FILTER: FilterVariable<SessionEvent> = {
  key: "t.kind", label: "Kind", field: "kind", values: EVENT_KINDS.map((k) => ({ value: k, label: k })),
};

/** The transcript's order (`?t.dir=desc`): oldest first, the session's own order, by default. */
export function transcriptDir(query: URLSearchParams): "asc" | "desc" {
  return query.get("t.dir") === "desc" ? "desc" : "asc";
}

/** /api/sessions/:id/events for a filter, an order and a page; or one tool call's rows (`call`). */
export function eventsPath(id: string, { kinds = [], tools = [], results = [], call = "", sort = "", dir = "", limit = EVENTS_PAGE, offset = 0 }: {
  kinds?: readonly string[]; tools?: readonly string[]; results?: readonly string[]; call?: string; sort?: string; dir?: string; limit?: number; offset?: number;
} = {}): string {
  const params = new URLSearchParams();
  if (kinds.length) params.set("kind", kinds.join(","));
  if (tools.length) params.set("tool", tools.join(","));
  if (results.length) params.set("result", results.join(","));
  if (call) params.set("call", call);
  if (sort) params.set("sort", sort);
  if (dir) params.set("dir", dir);
  params.set("limit", String(limit));
  params.set("offset", String(offset));
  return "/api/sessions/" + encodeURIComponent(id) + "/events?" + params.toString().replace(/%2C/gi, ",");
}

// -- the tool calls (keys `c.`)

export const TOOLS_PREFIX = "c.";
/** The Tool calls' sorts, on the server: Time (the session's order, default oldest first) and Tool (A–Z, then time). */
export const TOOL_SORTS: readonly SortOption<SessionEvent>[] = [
  { value: "time", label: "Time", asc: "Oldest first", desc: "Newest first", defaultDir: "asc", compare: () => 0 },
  { value: "tool", label: "Tool (A–Z)", asc: "A–Z", desc: "Z–A", defaultDir: "asc", compare: () => 0 },
];
/** The result chips, `?c.result=error`: a call's own result, or none stored. */
export const RESULT_FILTER: FilterVariable<SessionEvent> = {
  key: TOOLS_PREFIX + "result", label: "Result", field: "result",
  values: [{ value: "ok", label: "OK" }, { value: "error", label: "Error" }, { value: "none", label: "No result" }],
};
/** The tool chips, `?c.tool=Bash,Edit`: one per tool the session called (the answer's `tools`, most first). */
export function toolFilter(tools: Record<string, number> | null, query: URLSearchParams): FilterVariable<SessionEvent> {
  const values = Object.keys(tools ?? {}).map((t) => ({ value: t, label: t }));
  for (const v of rawValues(query, TOOLS_PREFIX + "tool")) if (!values.some((o) => o.value === v)) values.push({ value: v, label: v });
  return { key: TOOLS_PREFIX + "tool", label: "Tool", field: "tool", values, ...(tools === null ? { pending: "Loading tools…" } : {}) };
}
/** The Tool calls' server query from the URL: its chips (tool names as the URL has them) and its sort. */
export function toolsQuery(query: URLSearchParams): { tools: string[]; results: string[]; sort: string; dir: string } {
  const { option, dir } = sortState(query, TOOL_SORTS, TOOLS_PREFIX);
  return {
    tools: rawValues(query, TOOLS_PREFIX + "tool"), results: chosenValues(query, RESULT_FILTER),
    sort: option === TOOL_SORTS[0] ? "" : option.value, dir: dir === "asc" ? "" : dir,
  };
}

// -- the files changed (keys `d.`), filtered and sorted here: the details hold them all

export interface FileRow { path: string; edits: number; folder: string; ext: string }
export const DIFF_PREFIX = "d.";

/** The folder every path lies under (no trailing slash; "" when they share none). */
export function commonDir(paths: readonly string[]): string {
  if (paths.length === 0) return "";
  const parts = paths.map((p) => p.split("/").slice(0, -1));
  const first = parts[0] as string[];
  let n = first.length;
  for (const p of parts) {
    let k = 0;
    while (k < n && p[k] === first[k]) k++;
    n = k;
  }
  return first.slice(0, n).join("/");
}

/** The edited files with their top folder (the first folder under the paths' common folder; `.` for a file there) and extension. */
export function fileRows(files: readonly { path: string; edits: number }[]): FileRow[] {
  const base = commonDir(files.map((f) => f.path));
  return files.map((f) => {
    const rest = (base ? f.path.slice(base.length + 1) : f.path).split("/").filter(Boolean);
    const name = f.path.split("/").pop() ?? "";
    const dot = name.lastIndexOf(".");
    return { ...f, folder: rest.length > 1 ? (rest[0] as string) : ".", ext: dot > 0 ? name.slice(dot + 1).toLowerCase() : "(none)" };
  });
}

/** The Diff list's chips: top folder and extension, their values from the files themselves. */
export function diffFilters(rows: readonly FileRow[]): FilterVariable<FileRow>[] {
  const values = (field: "folder" | "ext") => [...new Set(rows.map((r) => r[field]))].sort().map((v) => ({ value: v, label: v }));
  return [
    { key: DIFF_PREFIX + "folder", label: "Folder", field: "folder", values: values("folder") },
    { key: DIFF_PREFIX + "ext", label: "Extension", field: "ext", values: values("ext") },
  ];
}
export const DIFF_SORTS: readonly SortOption<FileRow>[] = [
  { value: "path", label: "Path (A–Z)", asc: "A–Z", desc: "Z–A", defaultDir: "asc", compare: compareBy((f) => f.path) },
  { value: "edits", label: "Edits", asc: "Fewest first", desc: "Most first", defaultDir: "desc", compare: compareBy((f) => f.edits, (f) => f.path) },
];

// -- memory in context (keys `m.`), filtered and sorted here

export const MEMORY_PREFIX = "m.";
const MEMORY_TYPES = ["fact", "preference", "event", "insight", "task", "relationship", "decision"] as const;
/** The type chips, `?m.type=decision`; `missing` for an id no longer in memory.db. */
export const MEMORY_TYPE_FILTER: FilterVariable<SessionMemory> = {
  key: MEMORY_PREFIX + "type", label: "Type", field: "type",
  values: [...MEMORY_TYPES.map((t) => ({ value: t, label: t })), { value: "missing", label: "not in memory.db" }],
  bucket: (raw) => (typeof raw === "string" ? raw : "missing"),
};
export const MEMORY_SORTS: readonly SortOption<SessionMemory>[] = [
  { value: "id", label: "Id", asc: "Lowest first", desc: "Highest first", defaultDir: "asc", compare: compareBy((m) => m.id) },
  { value: "importance", label: "Importance", asc: "Least first", desc: "Most first", defaultDir: "desc", compare: compareBy((m) => m.importance, (m) => m.id) },
];

// -- how values read

const pad = (n: number) => String(n).padStart(2, "0");

/** An ISO time as `HH:MM:SS` in the browser's zone (the LogStream's 64px time column). */
export function clock(iso: string | null): string {
  if (!iso) return "-";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : pad(d.getHours()) + ":" + pad(d.getMinutes()) + ":" + pad(d.getSeconds());
}

/** A session's token title: the fresh figure shown is input + cache write + output; the total adds cache reads. */
export function tokensTitle(fresh: number, total: number): string {
  return "Fresh tokens (input + cache write + output): " + fresh.toLocaleString("en-US") + ". With cache reads: " + total.toLocaleString("en-US") + ".";
}

/** A token count as `950`, `48.2k`, `1.23M`, `1.24B`. */
export function tokens(n: number): string {
  if (n < 1000) return String(n);
  if (n < 1_000_000) return (n / 1000).toFixed(1).replace(/\.0$/, "") + "k";
  if (n < 1_000_000_000) return (n / 1_000_000).toFixed(2).replace(/\.?0+$/, "") + "M";
  return (n / 1_000_000_000).toFixed(2).replace(/\.?0+$/, "") + "B";
}

/** A session id as the list shows it: its first 8 characters. */
export const shortId = (id: string): string => id.slice(0, 8);

/** Thousands of tokens to one decimal, for a Meter in `k`. */
export const kTokens = (n: number): number => Math.round(n / 100) / 10;

/** The recent sessions table's own sorts (DASH-D1-033): over the rows it shows, keys prefixed `rs.`. */
const at = (iso: string | null): number | null => {
  const t = iso ? Date.parse(iso) : NaN;
  return Number.isNaN(t) ? null : t;
};
export const RECENT_PREFIX = "rs.";
export const RECENT_ROWS = 8;
export const RECENT_SORTS: readonly SortOption<Session>[] = [
  { value: "started", label: "Started", asc: "Oldest first", desc: "Newest first", defaultDir: "desc", compare: compareBy((s) => at(s.started), (s) => s.id) },
  { value: "tokens", label: "Tokens", asc: "Least first", desc: "Most first", defaultDir: "desc", compare: compareBy((s) => s.tokens, (s) => at(s.started)) },
  { value: "project", label: "Project (A–Z)", asc: "A–Z", desc: "Z–A", defaultDir: "asc", compare: compareBy((s) => (s.project ? s.project.toLowerCase() : null), (s) => at(s.started)) },
];
