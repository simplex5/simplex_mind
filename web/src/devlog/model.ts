// Devlog and Known issues (DASH-D2-003): both derived from the tickets, nothing written by hand. The
// lists' filters and sorts live in the URL (memory #381, #384); the paste text for an itch.io devlog
// and its rich (HTML) copy are built here.
import type { DevlogChange, DevlogTicket, TicketPriority, TicketStatus, TicketType } from "../api/types";
import { parseInline, parseMarkdown, type MdBlock } from "../docs/markdownParse";
import { statusLabel } from "../issues/model";
import { projectValues, type FilterValue, type FilterVariable } from "../screens/filters";
import { compareBy, type SortOption } from "../screens/sort";

const capital = (v: string) => v.charAt(0).toUpperCase() + v.slice(1);
const idOrder = (a: { id: string }, b: { id: string }): number => a.id.localeCompare(b.id, "en", { numeric: true });

function inUrl(query: URLSearchParams, key: string): string[] {
  return (query.get(key) ?? "").split(",").map((v) => v.trim()).filter(Boolean);
}

/** The values of `all` the data has or the URL chose, in `all`'s order (a chosen chip stays to be cleared). */
function present<V extends string>(all: readonly V[], have: Iterable<string>, query: URLSearchParams, key: string): V[] {
  const set = new Set([...have, ...inUrl(query, key)]);
  return all.filter((v) => set.has(v));
}

const TYPES: readonly TicketType[] = ["bug", "feature", "improvement", "task", "documentation", "consideration"];
const PRIORITIES: readonly TicketPriority[] = ["critical", "high", "medium", "low"];
const PRIORITY_RANK: Record<TicketPriority, number> = { critical: 3, high: 2, medium: 1, low: 0 };
const typeValues = (types: readonly TicketType[]): FilterValue[] => types.map((v) => ({ value: v, label: capital(v) }));

// -- the change rows and their state

export type ChangeState = DevlogChange["state"];
export const STATE_WORD: Record<ChangeState, string> = { confirmed: "CONFIRMED", waiting: "WAITING ON YOU" };

/** A change row with its project, so the rows of every card share one set of chips. */
export type ChangeRow = DevlogChange & { project: string };
export type IssueRow = DevlogTicket & { project: string };

/** The project chips of a screen: the projects in the answer, then any chosen in the URL it no longer has. */
export function projectFilter<T extends { project: string }>(names: readonly string[], query: URLSearchParams): FilterVariable<T> {
  return { key: "project", label: "Project", field: "project", values: projectValues([...new Set([...names, ...inUrl(query, "project")])]) };
}

/** The change rows' chips: Type (`?type=bug`) and State (`?state=waiting`). */
export function changeFilters(rows: readonly ChangeRow[], query: URLSearchParams): FilterVariable<ChangeRow>[] {
  const types = present(TYPES, rows.map((r) => r.ticket_type), query, "type");
  const states = present<ChangeState>(["confirmed", "waiting"], rows.map((r) => r.state), query, "state");
  return [
    { key: "type", label: "Type", field: "ticket_type", values: typeValues(types) },
    { key: "state", label: "State", field: "state", values: states.map((s) => ({ value: s, label: STATE_WORD[s] })) },
    lineFilter(rows, query),
  ];
}

/** The change rows' sorts, `?sort=changed&dir=desc`: newest change first by default. */
export const CHANGE_SORTS: readonly SortOption<ChangeRow>[] = [
  { value: "changed", label: "Changed", asc: "Oldest first", desc: "Newest first", defaultDir: "desc",
    compare: (a, b, dir) => compareBy<ChangeRow>((r) => r.changed_at)(a, b, dir) || idOrder(a, b) },
  { value: "type", label: "Type", asc: "Fixes first", desc: "Fixes last", defaultDir: "asc",
    compare: (a, b, dir) => (TYPES.indexOf(a.ticket_type) - TYPES.indexOf(b.ticket_type)) * dir || idOrder(a, b) },
  { value: "id", label: "Id", asc: "Lowest first", desc: "Highest first", defaultDir: "asc", compare: (a, b, dir) => idOrder(a, b) * dir },
];

// -- the known issues

const ISSUE_STATUSES: readonly TicketStatus[] = ["open", "in_progress", "blocked"];

/** The known issues' chips: Type, Status and Priority (`?type=bug&status=blocked&priority=high`). */
export function issueFilters(rows: readonly IssueRow[], query: URLSearchParams): FilterVariable<IssueRow>[] {
  const types = present(TYPES, rows.map((r) => r.ticket_type), query, "type");
  const statuses = present(ISSUE_STATUSES, rows.map((r) => r.status), query, "status");
  const priorities = present(PRIORITIES, rows.map((r) => r.priority), query, "priority");
  return [
    { key: "type", label: "Type", field: "ticket_type", values: typeValues(types) },
    { key: "status", label: "Status", field: "status", values: statuses.map((s) => ({ value: s, label: statusLabel(s) })) },
    { key: "priority", label: "Priority", field: "priority", values: priorities.map((p) => ({ value: p, label: capital(p) })) },
    lineFilter(rows, query),
  ];
}

/** The known issues' sorts: priority (critical first) by default. */
export const ISSUE_SORTS: readonly SortOption<IssueRow>[] = [
  { value: "priority", label: "Priority", asc: "Low first", desc: "Critical first", defaultDir: "desc",
    compare: (a, b, dir) => (PRIORITY_RANK[a.priority] - PRIORITY_RANK[b.priority]) * dir || idOrder(a, b) },
  { value: "updated", label: "Last updated", asc: "Oldest first", desc: "Newest first", defaultDir: "desc",
    compare: (a, b, dir) => compareBy<IssueRow>((r) => r.updated_at || r.created_at)(a, b, dir) || idOrder(a, b) },
  { value: "project", label: "Project", asc: "A–Z", desc: "Z–A", defaultDir: "asc",
    compare: (a, b, dir) => compareBy<IssueRow>((r) => r.project)(a, b, dir) || idOrder(a, b) },
  { value: "id", label: "Id", asc: "Lowest first", desc: "Highest first", defaultDir: "asc", compare: (a, b, dir) => idOrder(a, b) * dir },
];

// -- the paste text

/** A ticket's text in the devlog: its player line (SIMP-D2-219), else its title. */
export function lineText(t: DevlogTicket): string {
  return (t.player_line ?? "").trim() || t.title.trim();
}

/** A row's line: its text, and with ids its ticket id and state in brackets. */
function line(t: DevlogTicket, ids: boolean, state: string): string {
  return "- " + lineText(t) + (ids ? " (" + t.id + ", " + state + ")" : "");
}

/** `?line=missing`: the rows whose ticket has no player line yet (the copy uses its title). */
export const LINE_WORD = { written: "Player line written", missing: "No player line" } as const;
export function lineFilter<T extends DevlogTicket>(rows: readonly T[], query: URLSearchParams): FilterVariable<T> {
  const have = rows.map((r) => (r.player_line ? "written" : "missing"));
  const values = present<keyof typeof LINE_WORD>(["written", "missing"], have, query, "line");
  return { key: "line", label: "Player line", field: "player_line", bucket: (raw) => (raw ? "written" : "missing"),
    values: values.map((v) => ({ value: v, label: LINE_WORD[v] })) };
}

/**
 * The devlog as Markdown: changes since the build (Fixed: the bugs; New and changed: the rest), then the
 * known issues. `ids` adds each ticket id and its state, for the user; without, it is the text to paste.
 * A part with nothing in it is left out; with nothing at all it says so.
 */
export function devlogMarkdown(changes: readonly DevlogChange[], known: readonly DevlogTicket[], ids: boolean): string {
  const fixed = changes.filter((c) => c.ticket_type === "bug");
  const other = changes.filter((c) => c.ticket_type !== "bug");
  const out: string[] = [];
  if (changes.length) {
    out.push("## Changes since the last build", "");
    if (fixed.length) out.push("### Fixed", ...fixed.map((c) => line(c, ids, c.state)), "");
    if (other.length) out.push("### New and changed", ...other.map((c) => line(c, ids, c.state)), "");
  }
  if (known.length) out.push("## Known issues", ...known.map((k) => line(k, ids, statusLabel(k.status).toLowerCase())), "");
  return out.length ? out.join("\n").trimEnd() + "\n" : "No changes since the last build and no known issues.\n";
}

const ESC: Record<string, string> = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" };
const esc = (s: string) => s.replace(/[&<>"]/g, (c) => ESC[c] as string);

function inlineHtml(text: string): string {
  return parseInline(text).map((p) => p.kind === "code" ? "<code>" + esc(p.text) + "</code>"
    : p.kind === "strong" ? "<strong>" + esc(p.text) + "</strong>"
    : p.kind === "em" ? "<em>" + esc(p.text) + "</em>"
    : p.kind === "link" ? '<a href="' + esc(p.href) + '">' + esc(p.text) + "</a>"
    : esc(p.text)).join("");
}

function blockHtml(b: MdBlock): string {
  if (b.type === "h") return "<h" + Math.min(b.level, 6) + ">" + inlineHtml(b.text) + "</h" + Math.min(b.level, 6) + ">";
  if (b.type === "p" || b.type === "quote") return "<p>" + inlineHtml(b.text) + "</p>";
  if (b.type === "ul") return "<ul>" + b.items.map((i) => "<li>" + inlineHtml(i) + "</li>").join("") + "</ul>";
  if (b.type === "ol") return '<ol start="' + b.start + '">' + b.items.map((i) => "<li>" + inlineHtml(i) + "</li>").join("") + "</ol>";
  if (b.type === "code") return "<pre>" + esc(b.text) + "</pre>";
  if (b.type === "hr") return "<hr>";
  return "<table>" + b.rows.map((r) => "<tr>" + r.map((c) => "<td>" + inlineHtml(c) + "</td>").join("") + "</tr>").join("") + "</table>";
}

/** The Markdown as plain HTML (headings, lists, emphasis), for a rich-text editor's paste. */
export function markdownHtml(markdown: string): string {
  return parseMarkdown(markdown).map(blockHtml).join("\n");
}

// -- the build mark: the server's UTC `YYYY-MM-DD HH:MM:SS`, the input's local `YYYY-MM-DDTHH:MM`

const pad = (n: number) => String(n).padStart(2, "0");

/** A stored mark as a datetime-local input's value, in this browser's time zone ("" for none). */
export function markToInput(mark: string | null): string {
  if (!mark) return "";
  const d = new Date(mark.replace(" ", "T") + "Z");
  if (Number.isNaN(d.getTime())) return "";
  return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()) + "T" + pad(d.getHours()) + ":" + pad(d.getMinutes());
}

/** A datetime-local value (local time) as a stored mark (UTC), or null when it is not a time. */
export function inputToMark(value: string): string | null {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(value)) return null;
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return null;
  return d.getUTCFullYear() + "-" + pad(d.getUTCMonth() + 1) + "-" + pad(d.getUTCDate()) + " " + pad(d.getUTCHours()) + ":" + pad(d.getUTCMinutes()) + ":00";
}

/** A stored mark in this browser's time, `2026-11-15 20:46`. */
export function markLabel(mark: string): string {
  return markToInput(mark).replace("T", " ") || mark + " UTC";
}
