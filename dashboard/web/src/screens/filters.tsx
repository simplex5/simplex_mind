import * as React from "react";
import { Tag } from "../components/core/Tag";
import { setQuery } from "../router";
import { keepOwnCase } from "../shell/productName";
import { kitMono } from "../shell/kit";

/**
 * One filterable variable of a list's items: its URL key, its label, the item field it reads and
 * the values a chip can choose. Adding a variable to a screen is one entry in its table.
 */
export interface FilterVariable<T> {
  /** The query key: `?priority=critical,high`. */
  key: string;
  label: string;
  field: keyof T & string;
  /**
   * The chips. `ownCase` marks a label that is a name and keeps its own case in the uppercase chip
   * (a project's name: simplex_mind stays lowercase, R-D12); other labels follow the mono uppercase.
   */
  values: readonly FilterValue[];
  /**
   * The value a raw field reads as, when it is not the field itself (an importance band); a list
   * when the item counts under several values (taken today is also taken in the last 7 days).
   */
  bucket?: (raw: unknown) => string | readonly string[] | null;
  /**
   * A one-chip group whose chip says it all ("Hide missing folders"): the row shows the chip alone,
   * and the chip's name is its own label.
   */
  hideLabel?: boolean;
  /**
   * Set while the group's values cannot be known yet (they come from another read that has not
   * answered, or failed): the row shows this line in place of the chips, and the group neither
   * filters nor counts as set. Its URL value is kept for when the values arrive.
   */
  pending?: string;
  /**
   * The label of an All chip shown before the values ("All"): lit while none of the group's values
   * is chosen, and a click on it clears the group. Its count is FilterRow's `totals` for the key.
   */
  all?: string;
}

/** One chip of a variable: its URL value and its label. */
export interface FilterValue {
  value: string;
  label: string;
  ownCase?: boolean;
}

/** A Project group's chips: each project name keeps its own case (R-D12). */
export function projectValues(names: readonly string[]): FilterValue[] {
  return names.map((n) => ({ value: n, label: n, ownCase: true }));
}

/** The variables with their URL keys under `prefix` (`open.` -> `?open.priority=high`), for a list that shares its screen. */
export function prefixed<T>(variables: readonly FilterVariable<T>[], prefix: string): FilterVariable<T>[] {
  return variables.map((v) => ({ ...v, key: prefix + v.key }));
}

/** How many of `items` carry each value of `variable`, by value. */
export function valueCounts<T>(items: readonly T[], variable: FilterVariable<T>): Record<string, number> {
  const counts: Record<string, number> = {};
  for (const item of items) {
    for (const value of valuesOf(item, variable)) counts[value] = (counts[value] ?? 0) + 1;
  }
  return counts;
}

/** How many chips are set over `variables` in the URL. */
export function chosenCount<T>(query: URLSearchParams, variables: readonly FilterVariable<T>[]): number {
  return variables.reduce((n, v) => n + (v.pending === undefined ? chosenValues(query, v).length : 0), 0);
}

/** The values chosen for a variable in the URL, in the table's order; unknown values are ignored. */
export function chosenValues<T>(query: URLSearchParams, variable: FilterVariable<T>): string[] {
  const raw = new Set((query.get(variable.key) ?? "").split(",").map((v) => v.trim()).filter(Boolean));
  return variable.values.map((v) => v.value).filter((v) => raw.has(v));
}

function valuesOf<T>(item: T, variable: FilterVariable<T>): readonly string[] {
  const raw = item[variable.field];
  const value = variable.bucket ? variable.bucket(raw) : raw === null || raw === undefined ? null : String(raw);
  return value === null ? [] : typeof value === "string" ? [value] : value;
}

/**
 * The items every variable lets through: none chosen in a group is all; OR within a group, AND across
 * groups. A pending group lets everything through.
 */
export function applyFilters<T>(items: readonly T[], variables: readonly FilterVariable<T>[], query: URLSearchParams): T[] {
  const active = variables.filter((v) => v.pending === undefined).map((v) => ({ v, chosen: new Set(chosenValues(query, v)) })).filter((a) => a.chosen.size > 0);
  if (active.length === 0) return [...items];
  return items.filter((item) => active.every(({ v, chosen }) => valuesOf(item, v).some((value) => chosen.has(value))));
}

/** The query value for a variable with `value` switched on or off (null clears the key). */
export function toggledValue<T>(query: URLSearchParams, variable: FilterVariable<T>, value: string): string | null {
  const chosen = new Set(chosenValues(query, variable));
  if (chosen.has(value)) chosen.delete(value);
  else chosen.add(value);
  const next = variable.values.map((v) => v.value).filter((v) => chosen.has(v));
  return next.length ? next.join(",") : null;
}

/** A chip's accessible name: the group's label and the value's ("Severity blocker"), or the value's alone for a hideLabel group. */
function chipName<T>(variable: FilterVariable<T>, value: { label: string }): string {
  return variable.hideLabel ? value.label : variable.label + " " + value.label;
}

/** A chip's value written to the URL, switched on or off; read at the click, not at the render: the URL is the state. */
function flipChip<T>(variable: FilterVariable<T>, value: string): void {
  setQuery({ [variable.key]: toggledValue(new URLSearchParams(window.location.search), variable, value) });
}

const addChip: React.CSSProperties = { all: "unset", cursor: "pointer", ...kitMono, fontSize: 10, color: "var(--text-faint)", padding: "3px 6px" };

/** The URL keys a list's Clear all drops: every chip key of its row, then the list's other filter inputs (`clearKeys`). */
function filterKeys<T>(variables: readonly FilterVariable<T>[], clearKeys: readonly string[] = []): string[] {
  return [...new Set([...variables.map((v) => v.key), ...clearKeys])];
}

/** Whether any of `keys` holds a value in the URL: a list's filter is set. */
function anyFilterSet(query: URLSearchParams, keys: readonly string[]): boolean {
  return keys.some((k) => (query.get(k) ?? "") !== "");
}

const clearListeners = new Set<(keys: readonly string[]) => void>();

/**
 * A debounced search box's part in Clear all: when a Clear all drops `key`, `onClear` empties the box's
 * own text, so a write still waiting in its debounce is cancelled with it (the effect that set the
 * timer re-runs on the emptied text) and the text never comes back after the clear (DASH-D1-064).
 */
export function useOnClearAll(key: string, onClear: () => void): void {
  const latest = React.useRef(onClear);
  latest.current = onClear;
  React.useEffect(() => {
    const listener = (keys: readonly string[]) => { if (keys.includes(key)) latest.current(); };
    clearListeners.add(listener);
    return () => { clearListeners.delete(listener); };
  }, [key]);
}

/**
 * Clear all (DASH-D1-064, R-D46): one click drops every one of the list's filter keys in one
 * replaceState, as any filter change; its sort, its view tab and the open item stay. Shown only while
 * one of them is set. A search box's text waiting in its debounce is emptied with it (useOnClearAll).
 */
function ClearAll({ keys, query }: { keys: readonly string[]; query: URLSearchParams }) {
  if (!anyFilterSet(query, keys)) return null;
  const clear = () => {
    for (const listener of [...clearListeners]) listener(keys);
    setQuery(Object.fromEntries(keys.map((k) => [k, null])));
  };
  return (
    <button type="button" aria-label="Clear all filters" data-testid="filter-clear-all" onClick={clear} style={addChip}>
      Clear all
    </button>
  );
}

/**
 * The filter row: a chip group per variable, as the hand-off's Memory filter (MemoryScreen.jsx): a
 * chosen value is a Tag with a remove x, the others are `+ value` buttons, each in the table's
 * place. A chip writes the URL with replaceState, so a filter change is not a history step, and
 * Back and a reload keep it. `counts` (by variable key, then value) adds ` · N` to each chip, and
 * `totals` (by variable key) to a group's All chip. The row ends with Clear all while a filter of the
 * list is set: its chips, or `clearKeys`, the list's other filter inputs (a text box, a select). A
 * list whose filters span several rows shows it on one of them: the others pass `clearAll={false}`.
 */
export function FilterRow<T>({ variables, query, counts, totals, clearKeys, clearAll = true }: {
  variables: readonly FilterVariable<T>[]; query: URLSearchParams; counts?: Record<string, Record<string, number>>; totals?: Record<string, number>;
  clearKeys?: readonly string[]; clearAll?: boolean;
}) {
  return (
    <div data-testid="filter-row" style={{ display: "flex", gap: 18, flexWrap: "wrap", alignItems: "center", paddingBottom: 4 }}>
      {variables.map((v) => {
        const chosen = chosenValues(query, v);
        const flip = (value: string) => flipChip(v, value);
        const name = (o: { label: string }) => chipName(v, o);
        const text = (o: FilterValue) => (counts ? o.label + " · " + (counts[v.key]?.[o.value] ?? 0) : o.label);
        const shown = (o: FilterValue, prefix = "") => (o.ownCase ? keepOwnCase(prefix + text(o)) : prefix + text(o));
        const allText = v.all === undefined ? "" : totals?.[v.key] !== undefined ? v.all + " · " + totals[v.key] : v.all;
        return (
          <div key={v.key} role="group" aria-label={v.label} data-testid={"filter-" + v.key} style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
            {!v.hideLabel && <span style={kitMono}>{v.label}</span>}
            {v.pending !== undefined && <span data-testid={"filter-pending-" + v.key} style={{ ...kitMono, fontSize: 10, color: "var(--text-faint)", textTransform: "none" }}>{v.pending}</span>}
            {v.pending === undefined && v.all !== undefined && (chosen.length === 0
              ? <Tag data-chosen="" data-testid={"filter-all-" + v.key}>{allText}</Tag>
              : <button type="button" aria-label={"Show " + name({ label: v.all })} data-testid={"filter-all-" + v.key} onClick={() => setQuery({ [v.key]: null })} style={addChip}>{allText}</button>)}
            {v.pending === undefined && v.values.map((o) => (chosen.includes(o.value)
              ? <Tag key={o.value} data-chosen="" removeLabel={"Remove " + name(o)} onRemove={() => flip(o.value)}>{shown(o)}</Tag>
              : <button key={o.value} type="button" aria-label={"Add " + name(o)} onClick={() => flip(o.value)} style={addChip}>{shown(o, "+ ")}</button>))}
          </div>
        );
      })}
      {clearAll && <ClearAll keys={filterKeys(variables, clearKeys)} query={query} />}
    </div>
  );
}

/**
 * The chosen chips alone, each a Tag with its remove x, for a toolbar that folds its chip groups behind
 * a Filters button (the Issues toolbar, DASH-D1-043): a set filter stays in sight and one click from
 * gone while the groups are closed. Each reads `<group>: <value>` (the value alone for a hideLabel
 * group; the group name uppercase, as a label, the value in its own case), with the same remove name as in the FilterRow. A pending group shows none, as it counts as
 * none set (chosenCount). The tags end with the list's Clear all, as the FilterRow's (`clearKeys`,
 * `clearAll`). Nothing is drawn when no chip and no other filter is set.
 */
export function ChosenTags<T>({ variables, query, clearKeys, clearAll = true }: {
  variables: readonly FilterVariable<T>[]; query: URLSearchParams; clearKeys?: readonly string[]; clearAll?: boolean;
}) {
  const chosen = variables.filter((v) => v.pending === undefined).flatMap((v) => chosenValues(query, v).flatMap((value) => {
    const o = v.values.find((x) => x.value === value);
    return o ? [{ v, o }] : [];
  }));
  const keys = filterKeys(variables, clearKeys);
  if (chosen.length === 0 && !(clearAll && anyFilterSet(query, keys))) return null;
  return (
    <div data-testid="chosen-tags" style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
      {chosen.map(({ v, o }) => (
        <Tag key={v.key + "=" + o.value} data-chosen="" removeLabel={"Remove " + chipName(v, o)} onRemove={() => flipChip(v, o.value)}>
          {!v.hideLabel && <span data-tag-group="" style={{ textTransform: "uppercase" }}>{v.label + ": "}</span>}{o.ownCase ? keepOwnCase(o.label) : o.label}
        </Tag>
      ))}
      {clearAll && <ClearAll keys={keys} query={query} />}
    </div>
  );
}
