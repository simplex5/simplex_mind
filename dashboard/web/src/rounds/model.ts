// The Rounds page's model (DASH-D1-031): a ticket's rounds as /api/rounds gives them (oldest first),
// the step history across them, and what carried over from one round to the next.
//
// Steps match across rounds by step id AND title (ruling R-D10's spirit: a result is never moved to
// another step). A step renamed in place (same id, new title) or renumbered (new id, same title) is
// a new row from that round on; the old row shows no square in the rounds that no longer have it.
// Titles compare with their whitespace runs collapsed, so a re-wrapped title is the same step.
import type { Round, RoundResult, RoundsTicket } from "../api/types";
import { checklistRoute } from "../checklist/route";
import { queryString } from "../router";
import { projectValues, type FilterVariable } from "../screens/filters";
import { compareBy, type SortOption } from "../screens/sort";

/** A step in one round: its result, unmarked, or absent (the round's checklist has no such step). */
export type Cell = "pass" | "fail" | "unmarked" | "absent";

/** One row of the step history: a step (id and title), with its cell in each round, oldest first. */
export interface StepRow {
  key: string;
  id: string;
  title: string;
  cells: Cell[];
  /** Its latest pass or fail is a fail. */
  failing: boolean;
  /** It has passed in one round and failed in another. */
  changed: boolean;
  /** Its place in the history's own order (stepRows), from 0: the Step order sort. */
  order: number;
  /** Its latest pass or fail, or null when no round marked it. */
  latest: "pass" | "fail" | null;
  /** The rounds it failed in. */
  fails: number;
}

/** A round with its counts and its place in the ticket's rounds (oldest first), for the cards. */
export interface RoundView extends Round {
  index: number;
  /** The project whose testing tree holds its file. */
  project: string;
  pass: number;
  fail: number;
  unmarked: number;
  /** "failures" when a step failed, "passed" when every step passed, else null. */
  outcome: "failures" | "passed" | null;
}

export function stepKey(id: string, title: string): string {
  return id + "\u0000" + title.trim().replace(/\s+/g, " ");
}

function cellOf(round: Round, key: string): Cell {
  const step = round.steps.find((s) => stepKey(s.id, s.title) === key);
  if (!step) return "absent";
  const r: RoundResult | undefined = round.results[step.id];
  return r === "pass" || r === "fail" ? r : "unmarked";
}

/**
 * The step history's rows: the newest round's steps in its order, then each step only older rounds
 * have, newest round first, in that round's order. `rounds` are oldest first.
 */
export function stepRows(rounds: readonly Round[]): StepRow[] {
  const rows: StepRow[] = [];
  const seen = new Set<string>();
  for (let i = rounds.length - 1; i >= 0; i--) {
    for (const s of (rounds[i] as Round).steps) {
      const key = stepKey(s.id, s.title);
      if (seen.has(key)) continue;
      seen.add(key);
      const cells = rounds.map((r) => cellOf(r, key));
      const marked = cells.filter((c): c is "pass" | "fail" => c === "pass" || c === "fail");
      const latest = marked[marked.length - 1] ?? null;
      rows.push({ key, id: s.id, title: s.title, cells, failing: latest === "fail", changed: marked.includes("pass") && marked.includes("fail"),
        order: rows.length, latest, fails: marked.filter((c) => c === "fail").length });
    }
  }
  return rows;
}

export function roundViews(rounds: readonly Round[]): RoundView[] {
  return rounds.map((r, index) => {
    const values = r.steps.map((s) => r.results[s.id] ?? null);
    const pass = values.filter((v) => v === "pass").length;
    const fail = values.filter((v) => v === "fail").length;
    const outcome = fail > 0 ? "failures" : values.length > 0 && pass === values.length ? "passed" : null;
    return { ...r, index, project: r.file.project, pass, fail, unmarked: values.length - pass - fail, outcome };
  });
}

/** Carried over into round `cur` from the round before it: each step that failed there, and how it stands now. */
export type CarriedState = "passes" | "fails" | "not-run";

export function carriedOver(rows: readonly StepRow[], cur: number): { row: StepRow; now: CarriedState }[] {
  if (cur < 1) return [];
  return rows.filter((r) => r.cells[cur - 1] === "fail").map((row) => {
    const now = row.cells[cur];
    return { row, now: now === "pass" ? "passes" : now === "fail" ? "fails" : "not-run" };
  });
}

export const CARRIED_LABEL: Record<CarriedState, string> = { passes: "Now passes", fails: "Still fails", "not-run": "Not re-run" };

/** The carried-over list's chips: `?carried=passes,fails,not-run`. */
export const CARRIED_FILTERS: readonly FilterVariable<{ row: StepRow; now: CarriedState }>[] = [
  { key: "carried", label: "Now", field: "now", values: (["passes", "fails", "not-run"] as const).map((v) => ({ value: v, label: CARRIED_LABEL[v] })) },
];

/** The round shown when the URL names none (or one the ticket does not have): the Live round, else the newest. */
export function defaultRound(rounds: readonly Round[]): number {
  const live = rounds.findIndex((r) => r.live);
  return live >= 0 ? live : rounds.length - 1;
}

/** The Rounds page of a ticket: `/rounds?ticket=<id>` (the Board's ticket panel and the Checklists rows link here). */
export function roundsPath(ticket: string): string {
  return "/rounds" + queryString(new URLSearchParams({ ticket }));
}

/** The runner's URL for a round, and for one of its steps (`?step=`); null when it has no day folder. */
export function roundLink(round: Round, stepId?: string): string | null {
  const to = checklistRoute(round.file.project, round.file.path_rel);
  return to && stepId !== undefined ? to + queryString(new URLSearchParams({ step: stepId })) : to;
}

// -- sort and filter (the standing rule, memory #384), each list's state in the URL (memory #381)

/** The rounds (cards and the history's columns): `?sort=date|round&dir=`, newest first by default. */
export const ROUND_SORTS: readonly SortOption<RoundView>[] = [
  { value: "date", label: "Date", asc: "Oldest first", desc: "Newest first", defaultDir: "desc", compare: compareBy((r) => r.date, (r) => r.index) },
  { value: "round", label: "Round", asc: "Lowest first", desc: "Highest first", defaultDir: "desc", compare: compareBy((r) => r.index) },
];

/**
 * The rounds' chips: `?result=failures,passed` (a step failed, every step passed) and `?repo=a,b`, the
 * project whose testing tree holds each round's file (`repo`, since `project=` names the slug view's project).
 */
export function roundFilters(rounds: readonly RoundView[]): FilterVariable<RoundView>[] {
  const projects = [...new Set(rounds.map((r) => r.project))].sort();
  return [
    { key: "result", label: "Result", field: "outcome", values: [{ value: "failures", label: "Has failures" }, { value: "passed", label: "All passed" }] },
    { key: "repo", label: "Project", field: "project", values: projectValues(projects) },
  ];
}

const YES = { value: "yes" };

/** The step history's chips: `?failing=yes` (its latest result is a fail), `?changed=yes` (passed and failed in different rounds). */
export const STEP_FILTERS: readonly FilterVariable<StepRow>[] = [
  { key: "failing", label: "Only failing now", hideLabel: true, field: "failing", values: [{ ...YES, label: "Only failing now" }], bucket: (raw) => (raw ? "yes" : null) },
  { key: "changed", label: "Changed between rounds", hideLabel: true, field: "changed", values: [{ ...YES, label: "Changed between rounds" }], bucket: (raw) => (raw ? "yes" : null) },
];

/** A step's latest result as a sort key: failing first ascending, then never marked, then passing. */
const LATEST_RANK: Record<"fail" | "none" | "pass", number> = { fail: 0, none: 1, pass: 2 };
const byOrder = (a: StepRow, b: StepRow) => a.order - b.order;

/**
 * The step history's sorts, keyed under STEPS_PREFIX: `?steps.sort=order|title|result|fails&steps.dir=`.
 * The default is the history's own order (stepRows: the newest round's checklist order). Ties keep
 * that order, whichever the direction.
 */
export const STEPS_PREFIX = "steps.";
export const STEP_SORTS: readonly SortOption<StepRow>[] = [
  { value: "order", label: "Step order", asc: "Checklist order", desc: "Reverse order", defaultDir: "asc", compare: (a, b, dir) => byOrder(a, b) * dir },
  { value: "title", label: "Title", asc: "A–Z", desc: "Z–A", defaultDir: "asc", compare: (a, b, dir) => a.title.localeCompare(b.title) * dir || byOrder(a, b) },
  { value: "result", label: "Latest result", asc: "Failing first", desc: "Passing first", defaultDir: "asc",
    compare: (a, b, dir) => (LATEST_RANK[a.latest ?? "none"] - LATEST_RANK[b.latest ?? "none"]) * dir || byOrder(a, b) },
  { value: "fails", label: "Failures", asc: "Fewest first", desc: "Most first", defaultDir: "desc", compare: (a, b, dir) => (a.fails - b.fails) * dir || byOrder(a, b) },
];

type CarriedRow = { row: StepRow; now: CarriedState };
/** How a carried-over step stands now, as a sort key: still failing first ascending. */
const NOW_RANK: Record<CarriedState, number> = { fails: 0, "not-run": 1, passes: 2 };

/** The carried-over list's sorts, keyed under CARRIED_PREFIX: `?carried.sort=order|title|status|fails&carried.dir=`. */
export const CARRIED_PREFIX = "carried.";
export const CARRIED_SORTS: readonly SortOption<CarriedRow>[] = [
  { value: "order", label: "Step order", asc: "Checklist order", desc: "Reverse order", defaultDir: "asc", compare: (a, b, dir) => byOrder(a.row, b.row) * dir },
  { value: "title", label: "Title", asc: "A–Z", desc: "Z–A", defaultDir: "asc", compare: (a, b, dir) => a.row.title.localeCompare(b.row.title) * dir || byOrder(a.row, b.row) },
  { value: "status", label: "Now", asc: "Still fails first", desc: "Now passes first", defaultDir: "asc",
    compare: (a, b, dir) => (NOW_RANK[a.now] - NOW_RANK[b.now]) * dir || byOrder(a.row, b.row) },
  { value: "fails", label: "Failures", asc: "Fewest first", desc: "Most first", defaultDir: "desc", compare: (a, b, dir) => (a.row.fails - b.row.fails) * dir || byOrder(a.row, b.row) },
];

export const PICKER_PREFIX = "picker.";

/** The ticket picker: `?picker.sort=rounds|newest&picker.dir=`, most rounds first by default. */
export const PICKER_SORTS: readonly SortOption<RoundsTicket>[] = [
  { value: "rounds", label: "Most rounds", asc: "Fewest first", desc: "Most first", defaultDir: "desc", compare: compareBy((t) => t.rounds, (t) => t.newest) },
  { value: "newest", label: "Newest round", asc: "Oldest first", desc: "Newest first", defaultDir: "desc", compare: compareBy((t) => t.newest, (t) => t.rounds) },
];

/** The picker's Project chips (`?picker.project=a,b`), over the projects the tickets name. */
export function pickerFilters(tickets: readonly RoundsTicket[]): FilterVariable<RoundsTicket>[] {
  const projects = [...new Set(tickets.map((t) => t.project))].sort();
  return [{ key: PICKER_PREFIX + "project", label: "Project", field: "project", values: projectValues(projects) }];
}
