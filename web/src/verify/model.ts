// Review › Verify (DASH-D1-010, DASH-D1-028): the two queues' sorts and chips, how long ago an issue
// was last updated, the next issue after a verdict, the after-screenshot select and Passes now. An issue is a
// view of a bug ticket the user reported (memory #382); "fixed, waiting for you" is the brain's
// pending_user_verification.
import { apiGet, apiPut } from "../api";
import type { Capture, ChecklistFile, ChecklistMarks, FailedStep, Issue, SpendEntry, IssueProject } from "../api/types";
import { checklistApiPath } from "../checklist/route";
import { SEVERITIES } from "../issues/model";
import { dbTime } from "../screens/BoardScreen";
import { prefixed, type FilterVariable } from "../screens/filters";
import { compareBy, type SortOption } from "../screens/sort";

/** The status of an issue Claude marked fixed, waiting for the user's check. */
export const WAITING = "pending_user_verification";

const at = (ts: string | null): number | null => {
  const t = dbTime(ts);
  return Number.isNaN(t) ? null : t;
};
/**
 * Last updated: the ticket's updated_at. The brain keeps no status history, so the queue cannot say
 * when an issue was fixed: any later write to a parked ticket (a note, a finding) moves this date,
 * and the labels say "updated", never "fixed" (ruling R-D34).
 */
const updated = (i: Issue) => at(i.updated_at ?? i.created_at);
const reported = (i: Issue) => at(i.created_at);
const SEVERITY_WEIGHT: Record<string, number> = { blocker: 4, major: 3, minor: 2, polish: 1 };
const weight = (i: Issue) => (i.severity ? SEVERITY_WEIGHT[i.severity] ?? null : null);
const byUpdated = compareBy(updated, reported);

/**
 * The issue queue's sorts (DASH-D1-028), as `?sort=least-updated&dir=desc`; Last updated, newest
 * first, is the default. Least recently updated reads the same date the other way round. A missing
 * date sorts last either way.
 */
export const QUEUE_SORTS: readonly SortOption<Issue>[] = [
  { value: "updated", label: "Last updated", asc: "Oldest first", desc: "Newest first", defaultDir: "desc", compare: byUpdated },
  { value: "reported", label: "Date reported", asc: "Oldest first", desc: "Newest first", defaultDir: "desc", compare: compareBy(reported) },
  { value: "severity", label: "Severity", asc: "Least severe first", desc: "Most severe first", defaultDir: "desc", compare: (a, b, dir) => compareBy(weight)(a, b, dir) || byUpdated(a, b, 1) },
  { value: "least-updated", label: "Least recently updated", asc: "Most recent first", desc: "Least recent first", defaultDir: "desc", compare: (a, b, dir) => byUpdated(a, b, dir === 1 ? -1 : 1) },
  { value: "project", label: "Project", asc: "A–Z", desc: "Z–A", defaultDir: "asc", compare: (a, b, dir) => a.project.localeCompare(b.project) * dir || byUpdated(a, b, 1) },
];

/** The issue queue's chips, as `?project=alpha&severity=blocker,major`. */
export function queueFilters(issues: readonly Issue[], projects: readonly IssueProject[]): FilterVariable<Issue>[] {
  const names = [...new Set([...projects.map((p) => p.name), ...issues.map((i) => i.project)])];
  return [
    { key: "project", label: "Project", field: "project", values: names.map((n) => ({ value: n, label: n })) },
    { key: "severity", label: "Severity", field: "severity", values: SEVERITIES.map((s) => ({ value: s, label: s })) },
  ];
}

/** The failed-steps queue's URL keys are under this prefix: `?steps.sort=step&steps.project=alpha`. */
export const STEPS_PREFIX = "steps.";

/** A failed step with its place in the server's order (newest checklist first, then step order). */
export type FailedStepRow = FailedStep & { order: number };

const natural = (a: string, b: string) => a.localeCompare(b, undefined, { numeric: true });
/** Newest checklist first (day, then name), steps in the checklist's order within one; `dir` 1 turns the checklists oldest first. */
const byChecklist = (a: FailedStepRow, b: FailedStepRow, dir: 1 | -1) =>
  ((a.date.localeCompare(b.date) || a.name.localeCompare(b.name)) * dir) || a.order - b.order;

/** The failed steps' sorts, keyed under STEPS_PREFIX; newest checklist first is the default. */
export const STEP_SORTS: readonly SortOption<FailedStepRow>[] = [
  { value: "checklist", label: "Checklist date", asc: "Oldest first", desc: "Newest first", defaultDir: "desc", compare: byChecklist },
  { value: "step", label: "Step", asc: "A–Z", desc: "Z–A", defaultDir: "asc", compare: (a, b, dir) => natural(a.step_id, b.step_id) * dir || byChecklist(a, b, -1) },
];

/** The failed steps' chips: Project, keyed `steps.project`. */
export function stepFilters(steps: readonly FailedStep[], projects: readonly IssueProject[]): FilterVariable<FailedStepRow>[] {
  const names = [...new Set([...projects.map((p) => p.name), ...steps.map((s) => s.project)])];
  return prefixed<FailedStepRow>([{ key: "project", label: "Project", field: "project", values: names.map((n) => ({ value: n, label: n })) }], STEPS_PREFIX);
}

/** How long ago a time was: `12m`, `5h` (under two days), `3d`; null without a date. The row reads `updated <it> ago` (R-D34). */
export function ago(ts: string | null, now: number): string | null {
  const t = at(ts);
  if (t === null) return null;
  const minutes = Math.max(0, Math.floor((now - t) / 60000));
  if (minutes < 60) return minutes + "m";
  const hours = Math.floor(minutes / 60);
  return hours < 48 ? hours + "h" : Math.floor(hours / 24) + "d";
}

/**
 * The issue to open once `id` has left the queue: the one after it in the list as shown, else the one
 * before it, else none.
 */
export function nextAfter(list: readonly Pick<Issue, "id">[], id: string): string | null {
  const k = list.findIndex((i) => i.id === id);
  if (k === -1) return list[0]?.id ?? null;
  return list[k + 1]?.id ?? list[k - 1]?.id ?? null;
}

/** The newest history entry with a session (the history is newest first): the fixing session, or null. */
export function fixingSession(history: readonly SpendEntry[] | null | undefined): SpendEntry | null {
  return (history ?? []).find((e) => e.session !== null) ?? null;
}

/** A session id as the label shows it: its first 8 characters (the full id is the title). */
export function shortSession(session: string): string {
  return session.length > 8 ? session.slice(0, 8) : session;
}

/** A capture's time (UTC ISO) in local `YYYY-MM-DD HH:MM`; the raw text when unreadable. */
export function localTime(iso: string): string {
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return iso;
  const d = new Date(t);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

/** The "After screenshot" select's value for no screenshot. */
export const NO_AFTER = "";

/**
 * The After screenshot select's options: none, then every capture but the issue's before screenshot,
 * newest first as the inbox lists them, each `<time> · <name>`, an unassigned one with ` · new`.
 */
export function afterOptions(captures: readonly Capture[], before: string | null): { value: string; label: string }[] {
  return [
    { value: NO_AFTER, label: "None yet" },
    ...captures.filter((c) => c.id !== before).map((c) => ({ value: c.id, label: localTime(c.time) + " · " + c.name + (c.issue ? "" : " · new") })),
  ];
}

/** The slider's clip of the AFTER layer: shown right of `pos` percent. */
export function sliderClip(pos: number): string {
  return `inset(0 0 0 ${pos}%)`;
}

/**
 * Passes now: the step's mark set to pass through the runner's marks PUT, as the runner saves it: the
 * mark's evidence, fingerprint and issue link kept, the checklist's SHA-256 as the file route gives it,
 * and saved_at the time of the change (later than the stored one, so it is never taken for an older
 * save). A step no longer marked fail is an Error saying so.
 */
export async function passNow(step: Pick<FailedStep, "project" | "date" | "name" | "step_id">): Promise<ChecklistMarks> {
  const path = checklistApiPath(step.project, step.date, step.name);
  const [file, saved] = await Promise.all([apiGet<ChecklistFile>(path), apiGet<ChecklistMarks>(path + "/marks")]);
  const mark = saved.marks?.[step.step_id];
  if (!saved.marks || !mark || mark.state !== "fail") throw new Error("not marked fail any more");
  const marks = { ...saved.marks, [step.step_id]: { ...mark, state: "pass" as const } };
  const savedAt = Math.max(Date.now(), (saved.saved_at ?? 0) + 1);
  return apiPut<ChecklistMarks>(path + "/marks", { marks, sha256: file.sha256, saved_at: savedAt });
}
