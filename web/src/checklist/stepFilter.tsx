// The runner's step filter (DASH-D1-023): one chip group of the shared filters-by-variables row,
// All, Unmarked, Failed, Passed with their counts, kept in the URL as `?steps=none,fail` (memory
// #381). It only hides steps: the marks, the meter, Download and Send back see every step.
import * as React from "react";
import { useSearchParams } from "../router";
import { applyFilters, chosenValues, FilterRow, type FilterVariable, valueCounts } from "../screens/filters";
import type { Marks } from "./export";
import type { ChecklistDoc } from "./parse";

/** A step as the filter reads it: its id and its mark, `none` when unmarked. */
export interface StepRow {
  id: string;
  state: "pass" | "fail" | "none";
}

export const STEP_FILTER: FilterVariable<StepRow> = {
  key: "steps", label: "Steps", field: "state", all: "All",
  values: [{ value: "none", label: "Unmarked" }, { value: "fail", label: "Failed" }, { value: "pass", label: "Passed" }],
};

/** Every step of the checklist in file order, with its mark. */
export function stepRows(doc: ChecklistDoc, marks: Marks): StepRow[] {
  return doc.items.map((it) => ({ id: it.id, state: marks[it.id]?.state ?? "none" }));
}

const NOTHING: ReadonlySet<string> = new Set();

export interface StepFilter {
  /** Whether a step is shown; null when no chip is set (every step is). */
  shown: ((id: string) => boolean) | null;
  /** Call when the user marks a step: it stays shown until the filter changes. */
  keep: (id: string) => void;
  /** The chip row for the toolbar. */
  row: React.ReactNode;
}

/**
 * The step filter over `doc` (null while loading). A step the user marks while a filter is set
 * stays shown until the chips change, so failing an Unmarked step leaves its What you saw box on
 * the page; the counts follow the marks at once.
 */
export function useStepFilter(doc: ChecklistDoc | null, marks: Marks): StepFilter {
  const query = useSearchParams();
  const chosen = chosenValues(query, STEP_FILTER);
  const filterKey = chosen.join(",");
  const [kept, setKept] = React.useState<{ key: string; ids: ReadonlySet<string> }>({ key: filterKey, ids: NOTHING });
  // Every chip change empties the kept set, so a step kept under one chip set never comes back when
  // that set is chosen again (set during render: the render that sees the new chips shows none kept).
  if (kept.key !== filterKey) setKept({ key: filterKey, ids: NOTHING });
  const keep = React.useCallback((id: string) => {
    if (!filterKey) return;
    setKept((k) => (k.key !== filterKey ? { key: filterKey, ids: new Set([id]) } : k.ids.has(id) ? k : { key: filterKey, ids: new Set([...k.ids, id]) }));
  }, [filterKey]);
  const rows = doc ? stepRows(doc, marks) : [];
  const keptIds = kept.key === filterKey ? kept.ids : NOTHING;
  const matching = new Set(applyFilters(rows, [STEP_FILTER], query).map((r) => r.id));
  const shown = chosen.length === 0 ? null : (id: string) => matching.has(id) || keptIds.has(id);
  const row = <FilterRow variables={[STEP_FILTER]} query={query} counts={{ steps: valueCounts(rows, STEP_FILTER) }} totals={{ steps: rows.length }} />;
  return { shown, keep, row };
}
