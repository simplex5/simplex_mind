// Review › Captures (DASH-D1-022): the inbox's filter variables, and the join that gives each capture
// its attached issue's project and status. Issue statuses are the brain's own (CLAUDE.md.ref, Rules of
// the data 6), labelled as the Issues list labels them.
import type { Capture, CaptureVia, Issue, IssueProject, TicketStatus } from "../api/types";
import { heldBy, STATUS_LABEL } from "../issues/model";
import type { SelectGroup, SelectOption } from "../components/forms/Select";
import { projectValues, type FilterVariable } from "../screens/filters";

/**
 * A capture with the issue it belongs to (`owner`, heldBy: its link, else an open issue's write-up) and
 * that issue's project and status: null without an owner, or for one /api/issues does not list.
 */
export interface CaptureRow extends Capture {
  via: CaptureVia;
  owner: string | null;
  issue_project: string | null;
  issue_status: TicketStatus | null;
}

/** How a capture came in; an answer without `via` reads it from `source` (a watched import has one). */
export function viaOf(c: Pick<Capture, "via" | "source">): CaptureVia {
  return c.via ?? (c.source ? "watched" : "pasted");
}

/** Each capture joined in the browser with the issue it belongs to (heldBy), from GET /api/issues (all projects). */
export function joinIssues(captures: readonly Capture[], issues: readonly Issue[]): CaptureRow[] {
  const byId = new Map(issues.map((i) => [i.id, i]));
  return captures.map((c) => {
    const owner = heldBy(c, issues);
    const issue = owner ? byId.get(owner) : undefined;
    return { ...c, via: viaOf(c), owner, issue_project: issue?.project ?? null, issue_status: issue?.status ?? null };
  });
}

/** The Taken chips, as `?taken=today,7d`. */
export const TAKEN = [
  { value: "today", label: "Today" }, { value: "7d", label: "Last 7 days" }, { value: "30d", label: "Last 30 days" }, { value: "older", label: "Older" },
] as const;

/**
 * The Taken values a capture's `time` falls in, by local calendar days: today is also within the
 * last 7 and the last 30 days (today and the 6 or 29 days before it); older is before those 30 days.
 * A time later than now counts as today; an unreadable one is in none.
 */
export function takenBands(time: string, now: Date): string[] {
  const t = Date.parse(time);
  if (Number.isNaN(t)) return [];
  const daysBack = (n: number) => {
    const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() - n);
    return d.getTime();
  };
  if (t >= daysBack(0)) return ["today", "7d", "30d"];
  if (t >= daysBack(6)) return ["7d", "30d"];
  if (t >= daysBack(29)) return ["30d"];
  return ["older"];
}

/** The stored file's type from its extension (the server names it by the bytes): png, jpeg or webp. */
export function fileTypeOf(path: unknown): string | null {
  const ext = typeof path === "string" ? (/\.([^./\\]+)$/.exec(path)?.[1] ?? "").toLowerCase() : "";
  return ext === "png" ? "png" : ext === "jpg" || ext === "jpeg" ? "jpeg" : ext === "webp" ? "webp" : null;
}

/** The URL key of the Assignment chips; `?filter=unassigned`, from before them, is read as `?assignment=unassigned`. */
export const ASSIGNMENT_KEY = "assignment";
export const LEGACY_FILTER_KEY = "filter";

/**
 * The inbox's filter variables (DASH-D1-022): Assignment, Taken (local days before `now`), Source,
 * File type, and the Project and Ticket status of the issue it belongs to (heldBy), as
 * `?assignment=unassigned&taken=7d&via=watched,dropped&type=png&project=alpha&status=open`. Assigned
 * is a capture with an owner (its link, else an open issue's write-up naming it). A capture
 * with no owner, or one /api/issues does not list, matches no Project and no Ticket status value.
 * `issuesPending` (the issues are not known yet: loading, or the read failed) makes the two issue
 * groups pending: they show that line and filter nothing until the issues arrive.
 */
export function captureFilters(rows: readonly CaptureRow[], projects: readonly IssueProject[], now: Date, issuesPending: string | null = null): FilterVariable<CaptureRow>[] {
  const pending = issuesPending === null ? {} : { pending: issuesPending };
  const names = [...new Set([...projects.map((p) => p.name), ...rows.flatMap((r) => (r.issue_project ? [r.issue_project] : []))])];
  return [
    { key: ASSIGNMENT_KEY, label: "Assignment", field: "owner", values: [{ value: "unassigned", label: "Unassigned" }, { value: "assigned", label: "Assigned" }],
      bucket: (raw) => (raw ? "assigned" : "unassigned") },
    { key: "taken", label: "Taken", field: "time", values: TAKEN, bucket: (raw) => (typeof raw === "string" ? takenBands(raw, now) : null) },
    { key: "via", label: "Source", field: "via", values: [
      { value: "watched", label: "Watched folder" }, { value: "pasted", label: "Pasted" }, { value: "dropped", label: "Dropped" }, { value: "duplicate", label: "Duplicate" },
    ] },
    { key: "type", label: "File type", field: "path", values: [{ value: "png", label: "PNG" }, { value: "jpeg", label: "JPEG" }, { value: "webp", label: "WebP" }], bucket: fileTypeOf },
    { key: "project", label: "Project", field: "issue_project", values: projectValues(names), ...pending },
    { key: "status", label: "Ticket status", field: "issue_status", values: Object.entries(STATUS_LABEL).map(([value, label]) => ({ value, label })), ...pending },
  ];
}

/** Every key the filter row writes, for the screen's "any chip set" test. */
export const FILTER_KEYS = [ASSIGNMENT_KEY, "taken", "via", "type", "project", "status"] as const;

/**
 * The query with `?filter=unassigned` read as the Unassigned chip (old links still open), the
 * legacy key dropped; null when there is nothing to map.
 */
export function mapLegacyFilter(query: URLSearchParams): URLSearchParams | null {
  if (query.get(LEGACY_FILTER_KEY) !== "unassigned") return null;
  const next = new URLSearchParams(query);
  next.delete(LEGACY_FILTER_KEY);
  const chosen = (next.get(ASSIGNMENT_KEY) ?? "").split(",").map((v) => v.trim()).filter(Boolean);
  if (!chosen.includes("unassigned")) next.set(ASSIGNMENT_KEY, [...chosen, "unassigned"].join(","));
  return next;
}

/** The assign select's last option: the Issues screen's new-issue form with this screenshot chosen. */
export const NEW_ISSUE = { value: "__new", label: "+ New issue from this" };
/** Its title on a capture attached to an issue: a capture belongs to one issue (R-D23). */
export const NEW_ISSUE_HELD = "Attached to an issue: choose Unassigned first, a capture belongs to one issue";
export const UNASSIGNED = "Unassigned";
/** An issue's option is cut to this many characters: a native select's list is as wide as its longest option. */
export const ISSUE_LABEL_MAX = 56;

/**
 * `<ID> · <title>`, cut with an ellipsis to ISSUE_LABEL_MAX characters (code points, so an emoji is never
 * cut in half); a blank title reads as the Issues list's "Untitled issue".
 */
export function issueLabel(issue: Pick<Issue, "id" | "title">): string {
  const full = issue.id + " · " + ((issue.title ?? "").trim() || "Untitled issue");
  const chars = Array.from(full);
  return chars.length > ISSUE_LABEL_MAX ? chars.slice(0, ISSUE_LABEL_MAX - 1).join("").trimEnd() + "…" : full;
}

/** The statuses of an issue not yet fixed: the ones the assign select offers (open, in progress, blocked). */
export const UNFIXED: readonly TicketStatus[] = ["open", "in_progress", "blocked"];

/**
 * A capture card's assign select (README §3, DASH-D1-009), as the Select component's options:
 * Unassigned; the issue the capture belongs to (heldBy: its link, else a write-up naming it; by its
 * id alone while /api/issues does not list it); the issues not yet fixed (UNFIXED) of every project, one group per project in the list's
 * project order, newest reported first, less the attached one; then "+ New issue from this", which a
 * capture attached to an issue cannot take (R-D23), its title saying why.
 */
export function assignChoices(capture: Pick<Capture, "id" | "issue">, issues: readonly Issue[], projects: readonly IssueProject[]): (SelectOption | SelectGroup)[] {
  const out: (SelectOption | SelectGroup)[] = [{ value: "", label: UNASSIGNED }];
  const holder = heldBy(capture, issues);
  if (holder) {
    const held = issues.find((i) => i.id === holder);
    out.push({ value: holder, label: held ? issueLabel(held) : holder });
  }
  const unfixed = issues.filter((i) => UNFIXED.includes(i.status) && i.id !== holder);
  const names = [...new Set([...projects.map((p) => p.name), ...unfixed.map((i) => i.project)])];
  for (const name of names) {
    const options = unfixed.filter((i) => i.project === name)
      .sort((a, b) => (b.created_at || "").localeCompare(a.created_at || "") || a.id.localeCompare(b.id))
      .map((i) => ({ value: i.id, label: issueLabel(i) }));
    if (options.length > 0) out.push({ group: name, options });
  }
  out.push(holder ? { ...NEW_ISSUE, disabled: true, title: NEW_ISSUE_HELD } : { ...NEW_ISSUE });
  return out;
}
