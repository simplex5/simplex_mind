import { ArrowDown, ArrowUp } from "lucide-react";
import { Button } from "../components/core/Button";
import { IconButton } from "../components/core/IconButton";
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

/**
 * The sort the URL names (the first option when it names none or an unknown one), and its direction.
 * `prefix` namespaces the keys for a list that shares its screen with others: `open.` reads
 * `?open.sort=&open.dir=` (a Board column, DASH-D1-020).
 */
export function sortState<T>(query: URLSearchParams, options: readonly SortOption<T>[], prefix = ""): { option: SortOption<T>; dir: SortDir } {
  const option = options.find((o) => o.value === query.get(prefix + "sort")) ?? (options[0] as SortOption<T>);
  const raw = query.get(prefix + "dir");
  return { option, dir: raw === "asc" || raw === "desc" ? raw : option.defaultDir };
}

/** The items in the URL's order; a stable sort, so equal items keep the order they came in. */
export function sortItems<T>(items: readonly T[], query: URLSearchParams, options: readonly SortOption<T>[], prefix = ""): T[] {
  const { option, dir } = sortState(query, options, prefix);
  return [...items].sort((a, b) => option.compare(a, b, dir === "asc" ? 1 : -1));
}

/**
 * A direction button: the arrow and the current direction's text, `title` naming the other one.
 * `compact` draws the arrow alone, for a column head; its text is then the button's name.
 */
export function DirButton({ dir, text, otherText, onToggle, compact = false, testId = "sort-dir" }: {
  dir: SortDir; text: string; otherText: string; onToggle: () => void; compact?: boolean; testId?: string;
}) {
  const arrow = <Icon icon={dir === "asc" ? ArrowUp : ArrowDown} size={14} />;
  if (compact) {
    return <IconButton size="sm" variant="ghost" label={text} data-testid={testId} data-dir={dir} onClick={onToggle}>{arrow}</IconButton>;
  }
  return <Button size="sm" variant="secondary" data-testid={testId} data-dir={dir} title={"Switch to " + otherText} icon={arrow} onClick={onToggle}>{text}</Button>;
}

/**
 * A Sort select and its direction button. Both write the URL with replaceState; a new sort starts in
 * its own default direction. `prefix` namespaces the keys (sortState); `compact` drops the field
 * label and draws the direction as an arrow, for a column head, with `name` in the select's
 * accessible name ("Sort Open").
 */
export function SortControls<T>({ options, query, prefix = "", compact = false, name }: {
  options: readonly SortOption<T>[]; query: URLSearchParams; prefix?: string; compact?: boolean; name?: string;
}) {
  const { option, dir } = sortState(query, options, prefix);
  const other: SortDir = dir === "asc" ? "desc" : "asc";
  const ariaLabel = name ? "Sort " + name : "Sort";
  const select = (
    <Select label={compact ? undefined : "Sort"} compact={compact} aria-label={ariaLabel} value={option.value} onChange={(e) => setQuery({ [prefix + "sort"]: e.target.value, [prefix + "dir"]: null })}
      options={options.map((o) => ({ value: o.value, label: o.label }))} />
  );
  const button = <DirButton dir={dir} text={option[dir]} otherText={option[other]} compact={compact} testId={prefix + "sort-dir"} onToggle={() => setQuery({ [prefix + "dir"]: other })} />;
  if (compact) {
    return (
      <div style={{ display: "flex", gap: 4, alignItems: "center", flex: 1, minWidth: 0 }}>
        <div style={{ flex: 1, minWidth: 0 }}>{select}</div>
        {button}
      </div>
    );
  }
  return (
    <div style={{ display: "flex", gap: 8, alignItems: "flex-end" }}>
      <div style={{ width: 180 }}>{select}</div>
      <div style={{ paddingBottom: 4 }}>{button}</div>
    </div>
  );
}
