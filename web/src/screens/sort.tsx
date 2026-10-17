import { ArrowDown, ArrowUp } from "lucide-react";
import { Button } from "../components/core/Button";
import { Select } from "../components/forms/Select";
import { Icon } from "../components/Icon";
import { setQuery } from "../router";

export type SortDir = "asc" | "desc";

/** One sort a list offers: `?sort=<value>&dir=asc|desc`. */
export interface SortOption<T> {
  value: string;
  label: string;
  /** The direction button's text for each direction ("A–Z", "Newest first"). */
  asc: string;
  desc: string;
  /** The direction when the URL names none. */
  defaultDir: SortDir;
  /** Ascending order; `dir` is -1 for descending. */
  compare: (a: T, b: T, dir: 1 | -1) => number;
}

type Key<T> = (item: T) => string | number | null;

/**
 * A comparison over keys in turn, each in the direction asked; a null key (no date, no round
 * number) sorts after every value, whichever the direction.
 */
export function compareBy<T>(...keys: Key<T>[]): (a: T, b: T, dir: 1 | -1) => number {
  return (a, b, dir) => {
    for (const key of keys) {
      const x = key(a);
      const y = key(b);
      if (x === y) continue;
      if (x === null) return 1;
      if (y === null) return -1;
      const c = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y));
      if (c !== 0) return c * dir;
    }
    return 0;
  };
}

/** The sort the URL names (the first option when it names none or an unknown one), and its direction. */
export function sortState<T>(query: URLSearchParams, options: readonly SortOption<T>[]): { option: SortOption<T>; dir: SortDir } {
  const option = options.find((o) => o.value === query.get("sort")) ?? (options[0] as SortOption<T>);
  const raw = query.get("dir");
  return { option, dir: raw === "asc" || raw === "desc" ? raw : option.defaultDir };
}

/** The items in the URL's order; a stable sort, so equal items keep the order they came in. */
export function sortItems<T>(items: readonly T[], query: URLSearchParams, options: readonly SortOption<T>[]): T[] {
  const { option, dir } = sortState(query, options);
  return [...items].sort((a, b) => option.compare(a, b, dir === "asc" ? 1 : -1));
}

/** A Sort select and its direction button. Both write the URL with replaceState; a new sort starts in its own default direction. */
export function SortControls<T>({ options, query }: { options: readonly SortOption<T>[]; query: URLSearchParams }) {
  const { option, dir } = sortState(query, options);
  const other: SortDir = dir === "asc" ? "desc" : "asc";
  return (
    <div style={{ display: "flex", gap: 8, alignItems: "flex-end" }}>
      <div style={{ width: 180 }}>
        <Select label="Sort" aria-label="Sort" value={option.value} onChange={(e) => setQuery({ sort: e.target.value, dir: null })}
          options={options.map((o) => ({ value: o.value, label: o.label }))} />
      </div>
      <div style={{ paddingBottom: 4 }}>
        <Button size="sm" variant="secondary" data-testid="sort-dir" data-dir={dir} title={"Switch to " + option[other]}
          icon={<Icon icon={dir === "asc" ? ArrowUp : ArrowDown} size={14} />} onClick={() => setQuery({ dir: other })}>{option[dir]}</Button>
      </div>
    </div>
  );
}
