// Review › Issues (DASH-D1-009, DASH-D1-019): the list's sorts and filters, the pin maths, the
// dictation split and the new issue's draft. An issue is a view of a bug ticket the user reported
// (memory #382); its statuses are the brain's own (CLAUDE.md.ref, Rules of the data 6).
import type { Capture, Issue, IssuePin, IssueProject, IssueSeverity, TicketStatus } from "../api/types";
import type { BadgeProps } from "../components/core/Badge";
import { projectValues, type FilterVariable } from "../screens/filters";
import { compareBy, type SortOption } from "../screens/sort";

type Tone = NonNullable<BadgeProps["tone"]>;

export const SEVERITIES: readonly IssueSeverity[] = ["blocker", "major", "minor", "polish"];
/** The hand-off's severity badges (ReviewScreen.jsx sevTone). */
export const SEVERITY_TONE: Record<IssueSeverity, Tone> = { blocker: "danger", major: "warn", minor: "neutral", polish: "neutral" };
const SEVERITY_WEIGHT: Record<IssueSeverity, number> = { blocker: 4, major: 3, minor: 2, polish: 1 };

/** Every status an issue can show (merged ones are not issues), with its readable label. */
export const STATUS_LABEL: Record<Exclude<TicketStatus, "merged">, string> = {
  open: "Open", in_progress: "In progress", blocked: "Blocked", pending_user_verification: "Awaiting you", done: "Done", wont_fix: "Won't fix",
};
export const STATUS_TONE: Record<TicketStatus, Tone> = {
  open: "accent", in_progress: "purple", blocked: "warn", pending_user_verification: "info", done: "ok", wont_fix: "neutral", merged: "neutral",
};
/** The statuses the editor's Status select sets directly; Won't fix asks for a reason first (R-D20). */
export const EDITOR_STATUSES = ["open", "in_progress", "blocked"] as const;

export function statusLabel(status: TicketStatus): string {
  return status === "merged" ? "Merged" : STATUS_LABEL[status];
}

/** The tickets.db time (`YYYY-MM-DD HH:MM:SS`) sorts as text; a missing one is null (it sorts last). */
const reported = (i: Issue) => i.created_at || null;
const updated = (i: Issue) => i.updated_at || i.created_at || null;
const weight = (i: Issue) => (i.severity ? SEVERITY_WEIGHT[i.severity] : null);
/** A list read without spend (the spend fallback) has none: those rows sort last. */
const spent = (i: Issue) => i.tokens ?? null;
const tried = (i: Issue) => i.attempts ?? null;

/** The list's sorts (DASH-D1-019), as `?sort=updated&dir=asc`; Date reported, newest first, is the default. */
export const ISSUE_SORTS: readonly SortOption<Issue>[] = [
  { value: "reported", label: "Date reported", asc: "Oldest first", desc: "Newest first", defaultDir: "desc", compare: compareBy(reported) },
  { value: "updated", label: "Last updated", asc: "Oldest first", desc: "Newest first", defaultDir: "desc", compare: compareBy(updated, reported) },
  { value: "severity", label: "Severity", asc: "Least severe first", desc: "Most severe first", defaultDir: "desc", compare: compareBy(weight, reported) },
  { value: "spend", label: "Spend", asc: "Least first", desc: "Most first", defaultDir: "desc", compare: compareBy(spent, reported) },
  { value: "attempts", label: "Attempts", asc: "Fewest first", desc: "Most first", defaultDir: "desc", compare: compareBy(tried, reported) },
];

/** The title on every spend figure (rulings R-D30 as amended, R-D32): how the number is counted. */
export const SPEND_TITLE = "An estimate: each session's tokens are split evenly among the tickets it mentions; "
  + "subagent work counts in full for each ticket its brief names. Cache reads are not counted.";

/** Tokens as thousands with one decimal, the hand-off's `22.4k` without the k: 47634 -> "47.6", 0 -> "0". */
export function kTokens(tokens: number): string {
  return String(Math.round(tokens / 100) / 10);
}

/** `s` after a count other than one. */
export function plural(n: number, word: string): string {
  return n + " " + word + (n === 1 ? "" : "s");
}

/** The URL key of the Project chip group; it is also the header strip's project. */
export const PROJECT_KEY = "project";

/** The projects chosen in the URL (`?project=a,b`), in the URL's order; none is every project. */
export function chosenProjects(query: URLSearchParams): string[] {
  return (query.get(PROJECT_KEY) ?? "").split(",").map((p) => p.trim()).filter(Boolean);
}

/** The distinct non-blank areas of `issues`, sorted. */
export function areasOf(issues: readonly Issue[]): string[] {
  return [...new Set(issues.map((i) => i.area).filter((a) => a.trim() !== ""))].sort((a, b) => a.localeCompare(b));
}

/** The Origin group's chips (DASH-D1-009, memory #426): a bug the user reported, by its origin. */
export const ORIGIN_VALUES = [{ value: "reported", label: "Reported by you" }, { value: "none", label: "No origin recorded" }] as const;

/**
 * The list's filter variables (DASH-D1-019): Status, Severity, Area (the areas present), Project, Origin
 * (origin user_report is `reported`, none recorded is `none`), Has screenshot and Circling, as
 * `?status=open,blocked&severity=blocker&area=Charts&project=alpha&origin=none&shot=yes&circling=yes`.
 * A capture whose file is gone (no capture_path) is no screenshot. `spendPending` is set while the list
 * has no spend (the server refused it): the Circling group shows it instead of chips and filters nothing.
 */
export function issueFilters(issues: readonly Issue[], projects: readonly IssueProject[], spendPending: string | null = null): FilterVariable<Issue>[] {
  const names = [...new Set([...projects.map((p) => p.name), ...issues.map((i) => i.project)])];
  return [
    { key: "status", label: "Status", field: "status", values: Object.entries(STATUS_LABEL).map(([value, label]) => ({ value, label })) },
    { key: "severity", label: "Severity", field: "severity", values: SEVERITIES.map((s) => ({ value: s, label: s })) },
    { key: "area", label: "Area", field: "area", values: areasOf(issues).map((a) => ({ value: a, label: a })) },
    { key: PROJECT_KEY, label: "Project", field: "project", values: projectValues(names) },
    { key: "origin", label: "Origin", field: "origin", values: ORIGIN_VALUES, bucket: (raw) => (raw === "user_report" ? "reported" : raw === null ? "none" : null) },
    { key: "shot", label: "Has screenshot", field: "capture_path", values: [{ value: "yes", label: "Yes" }, { value: "no", label: "No" }], bucket: (raw) => (raw ? "yes" : "no") },
    {
      key: "circling", label: "Circling", field: "circling", values: [{ value: "yes", label: "Circling" }, { value: "no", label: "Not circling" }],
      bucket: (raw) => (raw === true ? "yes" : raw === false ? "no" : null), ...(spendPending === null ? {} : { pending: spendPending }),
    },
  ];
}

/** A percentage rounded to one decimal and held within 0 to 100 (the server's pin rule). */
export function pinCoordinate(fraction: number): number {
  const pct = Math.min(100, Math.max(0, fraction * 100));
  return Math.round(pct * 10) / 10;
}

/** Where a click at (clientX, clientY) falls on an image drawn in `rect`, as a pin with no note. */
export function pinAt(rect: Pick<DOMRect, "left" | "top" | "width" | "height">, clientX: number, clientY: number): IssuePin {
  const x = rect.width > 0 ? (clientX - rect.left) / rect.width : 0;
  const y = rect.height > 0 ? (clientY - rect.top) / rect.height : 0;
  return { x: pinCoordinate(x), y: pinCoordinate(y), note: "" };
}

/** The pins less the one at `index`; the rest number themselves again by their place (1, 2, ...). */
export function removePin(pins: readonly IssuePin[], index: number): IssuePin[] {
  return pins.filter((_, i) => i !== index);
}

/**
 * One final speech result as repro steps (ruling R-D26): split on the whole word "then" anywhere (an
 * "and" before it goes with it), and on "next" only where it opens the result (what was said after a
 * pause) or follows "and", so "click the next button" stays one step. Each step is capitalised.
 */
export function splitDictation(text: string): string[] {
  const opened = text.trim().replace(/^next\b/i, "");
  return opened.split(/\b(?:and\s+)?then\b|\band\s+next\b/i)
    .map((s) => s.trim().replace(/^[,.;:]\s*/, "").replace(/[,;:]$/, "").trim())
    .filter(Boolean).map((s) => s.charAt(0).toUpperCase() + s.slice(1));
}

/** The fields the editor edits: the write-up, the title and severity, and the status. */
export interface IssueForm {
  title: string;
  severity: IssueSeverity;
  area: string;
  status: TicketStatus;
  expected: string;
  actual: string;
  repro: string[];
  capture: string | null;
  pins: IssuePin[];
  docs: string[];
}

export type FormKey = keyof IssueForm;
export const FORM_KEYS: readonly FormKey[] = ["title", "severity", "area", "status", "expected", "actual", "repro", "capture", "pins", "docs"];

export function formOf(issue: Issue): IssueForm {
  return {
    title: issue.title ?? "", severity: issue.severity ?? "minor", area: issue.area ?? "", status: issue.status,
    expected: issue.expected ?? "", actual: issue.actual ?? "", repro: issue.repro ?? [], capture: issue.capture,
    pins: issue.pins ?? [], docs: issue.docs ?? [],
  };
}

/** An unsaved new issue: the form and the project it will be created in ("" until one is chosen). */
export interface IssueDraft extends IssueForm {
  project: string;
}

export function emptyDraft(project: string): IssueDraft {
  return { project, title: "", severity: "minor", area: "", status: "open", expected: "", actual: "", repro: [], capture: null, pins: [], docs: [] };
}

/** `?id=new&capture=<capture id>`: the new issue's form with that screenshot chosen (Captures' "+ New issue from this"). */
export const PRESELECT_KEY = "capture";

/**
 * The new issue's form as it opens: the stored draft (kept until create, 6b), else an empty one, in
 * the one chosen project when the draft has none. `capture`, read once from the URL, replaces the
 * draft's screenshot, and the draft's pins leave with the old one (they were placed on it). The
 * project is never taken from the screenshot: it still has to be chosen.
 */
export function openingDraft(draft: IssueDraft | null, single: string, capture: string | null): IssueDraft {
  const base = draft ? { ...draft, project: draft.project || single } : emptyDraft(single);
  if (!capture) return base;
  return { ...base, capture, pins: base.capture === capture ? base.pins : [] };
}

/**
 * `?id=new&from_note=<note id>`: the new issue's form opened by a note's Make issue (DASH-D1-029). The
 * key stays in the URL until the issue is created; then the note is promoted to the new ticket (one
 * PATCH /api/notes/<id>) and the key leaves with the form.
 */
export const FROM_NOTE_KEY = "from_note";
/** The longest title a note's first line gives. */
export const NOTE_TITLE_MAX = 80;

/**
 * The new issue's form from a note (Make issue): a fresh draft in the note's project, the title its
 * first non-blank line (at most NOTE_TITLE_MAX characters), Actual its whole text. It replaces the
 * stored draft.
 */
export function noteDraft(note: { project: string; text: string }): IssueDraft {
  const first = note.text.split("\n").map((l) => l.trim()).find(Boolean) ?? "";
  // code points, not UTF-16 units: a cut through an emoji would leave half of it, which the brain cannot store
  return { ...emptyDraft(note.project), title: Array.from(first).slice(0, NOTE_TITLE_MAX).join("").trim(), actual: note.text };
}

/** An issue in these statuses no longer holds the screenshot its write-up names (routes/issues.py CLOSED_STATUSES). */
export const CLOSED_STATUSES: readonly TicketStatus[] = ["done", "wont_fix"];

/**
 * The issue a capture belongs to, as the server decides it (routes/issues.py check_free, R-D23): its
 * own link, else an open issue (not done or won't fix) whose write-up names it (a capture unassigned
 * on its own, before DASH-D1-009, left the write-up naming it), else null. Every view of who holds a
 * capture reads this: the Captures card (select, NEW badge, the Assignment, Project and Ticket status
 * filters), the editor's Screenshot select, the INBOX readout, and the new form's preselect.
 */
export function heldBy(capture: Pick<Capture, "id" | "issue">, issues: readonly Issue[]): string | null {
  return capture.issue ?? issues.find((i) => i.capture === capture.id && !CLOSED_STATUSES.includes(i.status))?.id ?? null;
}

/** The server's own words for a capture held by another issue (routes/issues.py check_free, R-D23). */
export function heldMessage(issue: string): string {
  return "capture is attached to " + issue;
}

/**
 * Why the URL's `capture` cannot be preselected, or null when it can: it is not in the inbox (or the
 * inbox cannot be read), or it belongs to an issue (heldBy), which a new issue would be refused.
 */
export function preselectRefusal(id: string, captures: readonly Capture[] | null, issues: readonly Issue[]): string | null {
  if (captures === null) return "Cannot read the inbox to check capture " + id + ": the new issue opens without a screenshot";
  const capture = captures.find((c) => c.id === id);
  if (!capture) return "No capture " + id + " in the inbox: the new issue opens without a screenshot";
  const holder = heldBy(capture, issues);
  if (holder !== null) return capture.name + " is attached to " + holder + ": the new issue opens without it, a capture belongs to one issue";
  return null;
}

/** The one localStorage key of the new issue's draft (memory #382: the unsaved write-up is only the open form). */
export const DRAFT_KEY = "sm_issue_draft";

/** The stored draft, or null; a broken entry or blocked storage is no draft. */
export function readIssueDraft(): IssueDraft | null {
  try {
    const raw = window.localStorage.getItem(DRAFT_KEY);
    if (!raw) return null;
    const d: unknown = JSON.parse(raw);
    if (!d || typeof d !== "object") return null;
    const got = { ...emptyDraft(""), ...(d as Partial<IssueDraft>) };
    const lists = Array.isArray(got.repro) && Array.isArray(got.pins) && Array.isArray(got.docs);
    const texts = [got.project, got.title, got.area, got.expected, got.actual].every((v) => typeof v === "string");
    if (!lists || !texts || !SEVERITIES.includes(got.severity)) return null;
    return { ...got, status: "open" };
  } catch {
    return null;
  }
}

export function writeIssueDraft(draft: IssueDraft): void {
  try {
    window.localStorage.setItem(DRAFT_KEY, JSON.stringify(draft));
  } catch {
    // storage full or blocked: the form still holds it while open
  }
}

export function clearIssueDraft(): void {
  try {
    window.localStorage.removeItem(DRAFT_KEY);
  } catch {
    // nothing to do
  }
}

/** The one localStorage key of the compact issue list's Hide (DASH-D1-058): "hidden", else shown. */
export const COMPACT_LIST_KEY = "sm_issues_compact_list";

/** Whether the compact list beside a narrow editor is hidden; blocked storage is shown. */
export function readCompactHidden(): boolean {
  try {
    return window.localStorage.getItem(COMPACT_LIST_KEY) === "hidden";
  } catch {
    return false;
  }
}

export function writeCompactHidden(hidden: boolean): void {
  try {
    window.localStorage.setItem(COMPACT_LIST_KEY, hidden ? "hidden" : "shown");
  } catch {
    // storage blocked: the choice holds while the page is open
  }
}
