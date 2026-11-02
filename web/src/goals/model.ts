// Workspace › Goals (DASH-D1-076): the phase status words and tones, the open dropdowns kept in the URL,
// and the lists' filters and sorts (the standing rule, memory #384), each in the URL (memory #381). The
// answer's shape and the status rule are the contract, .work/DASH-D1-076/api-contract.md.
import type { GoalFile, GoalPhase, GoalPhaseStatus, GoalWork, TicketPriority, TicketStatus, TicketType } from "../api/types";
import type { BadgeProps } from "../components/core/Badge";
import { STATUS_LABEL, STATUS_TONE, statusLabel } from "../issues/model";
import { chosenCount, prefixed, projectValues, type FilterVariable } from "../screens/filters";
import { compareBy, sortState, type SortOption } from "../screens/sort";

type Tone = NonNullable<BadgeProps["tone"]>;

/** The phase statuses in the contract's rule order, first match first. */
export const PHASE_STATUSES: readonly GoalPhaseStatus[] = ["no_ticket", "epic_missing", "done", "dropped", "waiting", "blocked", "in_progress", "not_started"];

/**
 * A phase status's word on its badge, and its tone. One state reads the same everywhere on the screen
 * (review F7, F15): dropped, blocked, waiting and in progress take the word and tone a work row's ticket in
 * that state has (issues/model.ts statusLabel and STATUS_TONE for `wont_fix`, `blocked`,
 * `pending_user_verification`, `in_progress`), uppercase as the copy rule says.
 */
export const PHASE_WORD: Record<GoalPhaseStatus, string> = {
  done: "DONE", dropped: statusLabel("wont_fix").toUpperCase(), waiting: statusLabel("pending_user_verification").toUpperCase(), blocked: statusLabel("blocked").toUpperCase(),
  in_progress: statusLabel("in_progress").toUpperCase(), not_started: "NOT STARTED", no_ticket: "NO TICKET YET", epic_missing: "EPIC NOT FOUND",
};
export const PHASE_TONE: Record<GoalPhaseStatus, Tone> = {
  done: "ok", dropped: STATUS_TONE.wont_fix, waiting: STATUS_TONE.pending_user_verification, blocked: STATUS_TONE.blocked, in_progress: STATUS_TONE.in_progress,
  not_started: "neutral", no_ticket: "neutral", epic_missing: "danger",
};

/** `?open=<key>,<key>`: the phases whose dropdown is open. */
export const OPEN_KEY = "open";

/**
 * A phase's open key: `<project>:<phase index>:<goal file path>`, the phase's `index` (never its title's
 * number). Keyed by the file, so another file appearing or failing to read moves no open dropdown (review
 * F8). A `%` or `,` in the path is escaped, so the comma-separated list splits back into the same keys.
 */
export function phaseKey(project: string, file: string, phaseIndex: number): string {
  return project + ":" + phaseIndex + ":" + file.replace(/%/g, "%25").replace(/,/g, "%2C");
}

/** The open phases' keys in the URL. */
export function openKeys(query: URLSearchParams): Set<string> {
  return new Set((query.get(OPEN_KEY) ?? "").split(",").map((k) => k.trim()).filter(Boolean));
}

/** The `open` value with `key` switched (null clears it); the others keep their order. */
export function toggledOpen(query: URLSearchParams, key: string): string | null {
  const keys = [...openKeys(query)];
  const next = keys.includes(key) ? keys.filter((k) => k !== key) : [...keys, key];
  return next.length ? next.join(",") : null;
}

/** The values written under `key` in the URL, as written. */
function inUrl(query: URLSearchParams, key: string): string[] {
  return (query.get(key) ?? "").split(",").map((v) => v.trim()).filter(Boolean);
}

/**
 * The values of `all` that the data holds or the URL chose under `key`, in `all`'s order. Chips are only
 * for what the data has (review F7), but a chosen value stays a chip and keeps filtering when a poll's
 * answer no longer has it (review F13): its rows then show none, and its chip can be cleared.
 */
function present<V extends string>(all: readonly V[], values: Iterable<string>, query: URLSearchParams, key: string): V[] {
  const have = new Set([...values, ...inUrl(query, key)]);
  return all.filter((v) => have.has(v));
}

/** The goal cards' Project chips (`?project=alpaca`): the projects in the answer, then any chosen in the URL that it no longer has. */
export function goalFilters(goals: readonly GoalFile[], query: URLSearchParams): FilterVariable<GoalFile>[] {
  return [{ key: "project", label: "Project", field: "project", values: projectValues([...new Set([...goals.map((g) => g.project), ...inUrl(query, "project")])]) }];
}

/** The phase rows' Phase status chips (`?phase=waiting,blocked`), for the statuses the phases have or the URL chose. */
export function phaseFilters(phases: readonly GoalPhase[], query: URLSearchParams): FilterVariable<GoalPhase>[] {
  const statuses = present(PHASE_STATUSES, phases.map((p) => p.status), query, "phase");
  return [{ key: "phase", label: "Phase status", field: "status", values: statuses.map((s) => ({ value: s, label: PHASE_WORD[s] })) }];
}

const PRIORITIES: readonly TicketPriority[] = ["critical", "high", "medium", "low"];
const TYPES: readonly TicketType[] = ["bug", "feature", "task", "improvement", "documentation", "consideration"];
const capital = (v: string) => v.charAt(0).toUpperCase() + v.slice(1);

/** The work rows' keys, under every phase's dropdown: `?work.status=open&work.sort=updated`. */
export const WORK_PREFIX = "work.";

/**
 * The work rows' chips: Status, Priority and Type, as `?work.status=blocked&work.priority=high&work.type=bug`,
 * each for the values the work rows have or the URL chose (review F7, F13).
 */
export function workFilters(work: readonly GoalWork[], query: URLSearchParams): FilterVariable<GoalWork>[] {
  const statuses = present(Object.keys(STATUS_LABEL) as (keyof typeof STATUS_LABEL)[], work.map((w) => w.status), query, WORK_PREFIX + "status");
  const priorities = present(PRIORITIES, work.map((w) => w.priority), query, WORK_PREFIX + "priority");
  const types = present(TYPES, work.map((w) => w.ticket_type), query, WORK_PREFIX + "type");
  return prefixed<GoalWork>([
    { key: "status", label: "Status", field: "status", values: statuses.map((v) => ({ value: v, label: STATUS_LABEL[v] })) },
    { key: "priority", label: "Priority", field: "priority", values: priorities.map((v) => ({ value: v, label: capital(v) })) },
    { key: "type", label: "Type", field: "ticket_type", values: types.map((v) => ({ value: v, label: capital(v) })) },
  ], WORK_PREFIX);
}

const PRIORITY_RANK: Record<TicketPriority, number> = { critical: 3, high: 2, medium: 1, low: 0 };
const STATUS_RANK: Record<TicketStatus, number> = { open: 0, in_progress: 1, blocked: 2, pending_user_verification: 3, done: 4, wont_fix: 5, merged: 6 };
/** Ids with their numbers as numbers, as the server sorts them: TBOT-D1-999 before TBOT-D1-1000. */
const idOrder = (a: GoalWork, b: GoalWork): number => a.id.localeCompare(b.id, "en", { numeric: true });

/**
 * The work rows' sorts, as `?work.sort=updated&work.dir=desc`. Priority, critical first, is the
 * default and the server's own order (ties by id). A row without updated_at sorts by created_at.
 */
export const WORK_SORTS: readonly SortOption<GoalWork>[] = [
  { value: "priority", label: "Priority", asc: "Low first", desc: "Critical first", defaultDir: "desc",
    compare: (a, b, dir) => (PRIORITY_RANK[a.priority] - PRIORITY_RANK[b.priority]) * dir || idOrder(a, b) },
  { value: "status", label: "Status", asc: "Open first", desc: "Closed first", defaultDir: "asc",
    compare: (a, b, dir) => ((STATUS_RANK[a.status] ?? 9) - (STATUS_RANK[b.status] ?? 9)) * dir || idOrder(a, b) },
  { value: "updated", label: "Last updated", asc: "Oldest first", desc: "Newest first", defaultDir: "desc",
    compare: (a, b, dir) => compareBy<GoalWork>((w) => w.updated_at || w.created_at || null)(a, b, dir) || idOrder(a, b) },
  { value: "id", label: "Id", asc: "Lowest first", desc: "Highest first", defaultDir: "asc", compare: (a, b, dir) => idOrder(a, b) * dir },
];

/**
 * `?work=open|closed`: the Filter work button's choice (review F14), so Back and a reload keep it. With no
 * value the controls open on their own while the URL sets a work chip or a sort other than the default.
 */
export const WORK_OPEN_KEY = "work";

/** Whether the work controls show open: the URL's choice, else whether a work chip or non-default work sort is set. */
export function workControlsOpen(query: URLSearchParams, filters: readonly FilterVariable<GoalWork>[]): boolean {
  const chosen = query.get(WORK_OPEN_KEY);
  return chosen === "open" ? true : chosen === "closed" ? false : workControlsSet(query, filters);
}

/** Whether the URL sets a work chip or a work sort other than the default (priority, critical first): the work controls then show open. */
export function workControlsSet(query: URLSearchParams, filters: readonly FilterVariable<GoalWork>[]): boolean {
  const { option, dir } = sortState(query, WORK_SORTS, WORK_PREFIX);
  return chosenCount(query, filters) > 0 || option !== WORK_SORTS[0] || dir !== option.defaultDir;
}

/** The phase list's sort keys, `?phase.sort=status&phase.dir=asc`. */
export const PHASE_PREFIX = "phase.";
/** The statuses in the order the Status sort puts them, ascending: what needs the user first, settled last. */
const PHASE_ATTENTION: readonly GoalPhaseStatus[] = ["waiting", "blocked", "epic_missing", "in_progress", "not_started", "no_ticket", "done", "dropped"];
const byIndex = (a: GoalPhase, b: GoalPhase) => a.index - b.index;
/** done of total; a phase with no work that counts has none (it sorts last, either way). */
const progressOf = (p: GoalPhase): number | null => (p.total_count > 0 ? p.done_count / p.total_count : null);

/**
 * The phase list's sorts (review F6). The default is goal.md's own order (the phase's `index`), as the
 * Rounds step history keeps the checklist's (rounds/model.ts STEP_SORTS); ties keep that order.
 */
export const PHASE_SORTS: readonly SortOption<GoalPhase>[] = [
  { value: "order", label: "goal.md order", asc: "goal.md order", desc: "Reverse order", defaultDir: "asc", compare: (a, b, dir) => byIndex(a, b) * dir },
  { value: "status", label: "Status", asc: "Needs you first", desc: "Settled first", defaultDir: "asc",
    compare: (a, b, dir) => (PHASE_ATTENTION.indexOf(a.status) - PHASE_ATTENTION.indexOf(b.status)) * dir || byIndex(a, b) },
  { value: "progress", label: "Progress", asc: "Least done first", desc: "Most done first", defaultDir: "desc",
    compare: (a, b, dir) => compareBy<GoalPhase>(progressOf)(a, b, dir) || byIndex(a, b) },
];

/** The goal cards' sort keys, `?cards.sort=title&cards.dir=desc`. */
export const CARD_PREFIX = "cards.";
/** The goal cards' sorts (review F6): by project (the default), or by title; ties keep the answer's order. A card with no title sorts last. */
export const CARD_SORTS: readonly SortOption<GoalFile>[] = [
  { value: "project", label: "Project", asc: "A–Z", desc: "Z–A", defaultDir: "asc", compare: compareBy((g) => g.project) },
  { value: "title", label: "Title", asc: "A–Z", desc: "Z–A", defaultDir: "asc", compare: compareBy((g) => g.title, (g) => g.project) },
];
