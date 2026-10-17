import * as React from "react";
import { Tag } from "../components/core/Tag";
import { setQuery } from "../router";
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
  values: readonly { value: string; label: string }[];
  /** The value a raw field reads as, when it is not the field itself (an importance band). */
  bucket?: (raw: unknown) => string | null;
}

/** The values chosen for a variable in the URL, in the table's order; unknown values are ignored. */
export function chosenValues<T>(query: URLSearchParams, variable: FilterVariable<T>): string[] {
  const raw = new Set((query.get(variable.key) ?? "").split(",").map((v) => v.trim()).filter(Boolean));
  return variable.values.map((v) => v.value).filter((v) => raw.has(v));
}

function valueOf<T>(item: T, variable: FilterVariable<T>): string | null {
  const raw = item[variable.field];
  if (variable.bucket) return variable.bucket(raw);
  return raw === null || raw === undefined ? null : String(raw);
}

/** The items every variable lets through: none chosen in a group is all; OR within a group, AND across groups. */
export function applyFilters<T>(items: readonly T[], variables: readonly FilterVariable<T>[], query: URLSearchParams): T[] {
  const active = variables.map((v) => ({ v, chosen: new Set(chosenValues(query, v)) })).filter((a) => a.chosen.size > 0);
  if (active.length === 0) return [...items];
  return items.filter((item) => active.every(({ v, chosen }) => {
    const value = valueOf(item, v);
    return value !== null && chosen.has(value);
  }));
}

/** The query value for a variable with `value` switched on or off (null clears the key). */
export function toggledValue<T>(query: URLSearchParams, variable: FilterVariable<T>, value: string): string | null {
  const chosen = new Set(chosenValues(query, variable));
  if (chosen.has(value)) chosen.delete(value);
  else chosen.add(value);
  const next = variable.values.map((v) => v.value).filter((v) => chosen.has(v));
  return next.length ? next.join(",") : null;
}

const addChip: React.CSSProperties = { all: "unset", cursor: "pointer", ...kitMono, fontSize: 10, color: "var(--text-faint)", padding: "3px 6px" };

/**
 * The filter row: a chip group per variable, as the hand-off's Memory filter (MemoryScreen.jsx): a
 * chosen value is a Tag with a remove x, the others are `+ value` buttons, each in the table's
 * place. A chip writes the URL with replaceState, so a filter change is not a history step, and
 * Back and a reload keep it.
 */
export function FilterRow<T>({ variables, query }: { variables: readonly FilterVariable<T>[]; query: URLSearchParams }) {
  return (
    <div data-testid="filter-row" style={{ display: "flex", gap: 18, flexWrap: "wrap", alignItems: "center", paddingBottom: 4 }}>
      {variables.map((v) => {
        const chosen = chosenValues(query, v);
        // read at the click, not at the render: the URL is the state
        const flip = (value: string) => setQuery({ [v.key]: toggledValue(new URLSearchParams(window.location.search), v, value) });
        return (
          <div key={v.key} role="group" aria-label={v.label} data-testid={"filter-" + v.key} style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
            <span style={kitMono}>{v.label}</span>
            {v.values.map((o) => (chosen.includes(o.value)
              ? <Tag key={o.value} data-chosen="" removeLabel={"Remove " + v.label + " " + o.label} onRemove={() => flip(o.value)}>{o.label}</Tag>
              : <button key={o.value} type="button" aria-label={"Add " + v.label + " " + o.label} onClick={() => flip(o.value)} style={addChip}>{"+ " + o.label}</button>))}
          </div>
        );
      })}
    </div>
  );
}
