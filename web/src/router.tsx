// A small URL router: History API paths, `:name` segments, one redirect for anything unmatched.
// No dependency; the dashboard has six routes.
//
// Every view's state is in the URL (memory #381), so the history restores it. Each history entry
// the app writes also carries a small state object (EntryState): `depth`, how many in-app entries
// lie behind it, which is how the Back button knows that history.back() stays inside the app;
// `scroll`, the last scroll position of each named scroll container (useScrollMemory); `item`, the
// query key of an item opened on this screen from the entry before (openItem); and `values`, small
// view facts a screen keeps with the entry (setEntryValue: how many Memory rows were loaded).
//
// Closing an item within its screen (Back, the browser's back, or the item's Close) returns to the
// list as it is now (ruling R-D17, memory #383): the search, chips, scroll and loaded rows changed
// while the item was open are carried into the entry returned to. Leaving to another screen and
// coming back restores that screen as it was left.
import { useEffect, useLayoutEffect, useMemo, useRef, useState, useSyncExternalStore, type RefCallback } from "react";

export type Params = Record<string, string>;

interface ScrollPos { top: number; left: number }

/** What the app keeps in history.state. An entry the app did not write (the first load) has none. */
export interface EntryState {
  /** In-app entries behind this one; 0 (or absent) when the entry before it is not the app's. */
  depth?: number;
  /** Scroll positions by container name. */
  scroll?: Record<string, ScrollPos>;
  /** The query key of the item this entry opened on the screen of the entry before (openItem). */
  item?: string;
  /** View facts a screen keeps with the entry, by name (setEntryValue). */
  values?: Record<string, unknown>;
}

function entryState(): EntryState {
  const s: unknown = window.history.state;
  return s && typeof s === "object" ? (s as EntryState) : {};
}

/** How many in-app history entries lie behind the current one. */
export function historyDepth(): number {
  const d = entryState().depth;
  return typeof d === "number" && d > 0 ? d : 0;
}

// -- traversals: a popstate the browser fired (Back, Forward, the mouse's back button,
// history.back()), as against the one navigate() dispatches itself after a push or replace.

let dispatching = false;
let traversals = 0;

/** The entry the app last wrote or arrived at: what a traversal has just left. */
interface Snapshot { pathname: string; search: string; state: EntryState }
function snapshot(): Snapshot {
  return typeof window === "undefined" ? { pathname: "", search: "", state: {} } : { pathname: window.location.pathname, search: window.location.search, state: entryState() };
}
let last: Snapshot = snapshot();

function writeEntry(state: EntryState, url: string, push = false): void {
  if (push) window.history.pushState(state, "", url);
  else window.history.replaceState(state, "", url);
  last = snapshot();
}

function subscribe(onChange: () => void): () => void {
  window.addEventListener("popstate", onChange);
  return () => window.removeEventListener("popstate", onChange);
}

export function usePathname(): string {
  return useSyncExternalStore(subscribe, () => window.location.pathname);
}

/** The URL's query string (`?a=1`, or "" when there is none); re-renders when navigate() changes it. */
export function useSearch(): string {
  return useSyncExternalStore(subscribe, () => window.location.search);
}

/** The URL's query as URLSearchParams. */
export function useSearchParams(): URLSearchParams {
  const search = useSearch();
  return useMemo(() => new URLSearchParams(search), [search]);
}

/** historyDepth(), re-rendering when the entry changes. */
export function useHistoryDepth(): number {
  return useSyncExternalStore(subscribe, historyDepth);
}

/** A query string from params; a comma stays a comma, so `?priority=critical,high` reads as written. */
export function queryString(params: URLSearchParams): string {
  const s = params.toString().replace(/%2C/gi, ",");
  return s ? "?" + s : "";
}

/**
 * Set or clear query values on the current path. A null or "" value drops the key; the other keys
 * are kept as they are. By default the history entry is swapped (a filter change, a keystroke, is
 * not a step back); `push` adds an entry instead, for opening an item, so Back returns to the list.
 */
export function setQuery(values: Record<string, string | null>, { push = false, item }: { push?: boolean; item?: string } = {}): void {
  const params = new URLSearchParams(window.location.search);
  for (const [key, value] of Object.entries(values)) {
    if (value === null || value === "") params.delete(key);
    else params.set(key, value);
  }
  navigate(window.location.pathname + queryString(params), { replace: !push, item });
}

/**
 * Go to `to` (a same-origin path); `replace` swaps the current history entry and keeps its depth.
 * A push saves the scroll positions on the entry being left and counts one more in-app entry; on
 * the same path (an item opened on the same screen) the new entry starts from those positions.
 */
export function navigate(to: string, { replace = false, item }: { replace?: boolean; item?: string } = {}): void {
  const cur = entryState();
  const samePath = new URL(to, window.location.href).pathname === window.location.pathname;
  if (replace) {
    const kept: EntryState = samePath ? { ...cur } : { depth: cur.depth };
    // the item closed in place (a project switch, a direct URL's Close): no longer an item entry
    if (kept.item && !new URL(to, window.location.href).searchParams.get(kept.item)) delete kept.item;
    writeEntry(kept, to);
  } else {
    saveScrollNow();
    const left = entryState();
    const next: EntryState = { depth: historyDepth() + 1 };
    if (samePath && left.scroll) next.scroll = left.scroll;
    if (samePath && left.values) next.values = left.values;
    if (samePath && item) next.item = item;
    writeEntry(next, to, true);
  }
  dispatching = true;
  try {
    window.dispatchEvent(new PopStateEvent("popstate"));
  } finally {
    dispatching = false;
  }
}

/** Go to `to` unless it is where the page already is (a second click on the current section adds no entry). */
export function navigateIfNew(to: string): void {
  if (to !== window.location.pathname + window.location.search) navigate(to);
}

/**
 * Open the item `key=value` on this screen (a ticket's panel, a memory entry). From the list it is a
 * history step marked with `key`, so Back or closeItem returns to the list. Clicking another row of
 * the list while an item is open swaps the entry, so Back still returns to the list. Following a link
 * from inside the open item (`follow`: a supersede-chain row) is a step of its own, so Back returns
 * to the item it was followed from (memory #381, DASH-D1-005 F19).
 */
export function openItem(key: string, value: string, { follow = false }: { follow?: boolean } = {}): void {
  const open = new URLSearchParams(window.location.search).get(key);
  if (open === value) return;
  if (open && !follow) setQuery({ [key]: value });
  else setQuery({ [key]: value }, { push: true, item: key });
}

/**
 * Close the open item `key`. When this entry was opened from the list just behind it, that is a step
 * back (the list is carried forward as it is now, R-D17), so no copy of the list is left to press
 * Back through; an item reached by a direct URL is closed in place.
 */
export function closeItem(key: string): void {
  if (entryState().item === key && historyDepth() > 0) window.history.back();
  else setQuery({ [key]: null });
}

/** A view fact kept with the current entry (setEntryValue), or undefined. */
export function entryValue<T>(name: string): T | undefined {
  return entryState().values?.[name] as T | undefined;
}

/** Keep a view fact with the current entry (swapping its state, no history step). */
export function setEntryValue(name: string, value: unknown): void {
  const s = entryState();
  writeEntry({ ...s, values: { ...(s.values ?? {}), [name]: value } }, window.location.href);
}

/** Match `/a/:b` against a path; returns the decoded params or null. */
export function matchPath(pattern: string, path: string): Params | null {
  const want = pattern.split("/").filter(Boolean);
  const got = path.split("/").filter(Boolean);
  if (want.length !== got.length) return null;
  const params: Params = {};
  for (let i = 0; i < want.length; i++) {
    const w = want[i] as string;
    const g = got[i] as string;
    if (w.startsWith(":")) {
      try {
        params[w.slice(1)] = decodeURIComponent(g);
      } catch {
        return null;
      }
    } else if (w !== g) {
      return null;
    }
  }
  return params;
}

/** The first route whose pattern matches the URL; anything unmatched (including `/`) redirects to `fallback`. */
export function useRoutes<R extends { pattern: string }>(routes: readonly R[], fallback: string): { route: R; params: Params } | null {
  const path = usePathname();
  let hit: { route: R; params: Params } | null = null;
  for (const route of routes) {
    const params = matchPath(route.pattern, path);
    if (params) {
      hit = { route, params };
      break;
    }
  }
  const missed = hit === null;
  useEffect(() => {
    if (missed) navigate(fallback, { replace: true });
  }, [missed, path, fallback]);
  return hit;
}

// -- scroll memory

/** How long a scroll waits before it is written to history.state (replaceState is rate-limited by browsers). */
export const SCROLL_SAVE_MS = 200;

interface Container {
  el: HTMLElement;
  /** False until this entry's saved position has been put back; an unsettled container is not saved over it. */
  settled: boolean;
}

const containers = new Map<string, Container>();
let saveTimer: ReturnType<typeof setTimeout> | null = null;

function cancelScrollSave(): void {
  if (saveTimer !== null) clearTimeout(saveTimer);
  saveTimer = null;
}

/** Write every settled container's position into the current entry's state now. */
export function saveScrollNow(): void {
  cancelScrollSave();
  const settled = [...containers].filter(([, c]) => c.settled);
  if (settled.length === 0) return;
  const s = entryState();
  const scroll = { ...(s.scroll ?? {}) };
  for (const [name, c] of settled) scroll[name] = { top: c.el.scrollTop, left: c.el.scrollLeft };
  writeEntry({ ...s, scroll }, window.location.href);
}

if (typeof window !== "undefined") {
  window.addEventListener("popstate", () => {
    if (dispatching) return;
    traversals += 1;
    // a save still waiting was measured on the entry just left: it must not land on this one
    cancelScrollSave();
    const left = last;
    const now = entryState();
    // One step back from an item to where it was opened from (R-D17): the list as it is now, which
    // is the entry just left with the item this entry had (none for the list, the item a link was
    // followed from), with the scroll the screen shows and its view facts.
    if (left.state.item && left.pathname === window.location.pathname && historyDepth() === (left.state.depth ?? 0) - 1) {
      const params = new URLSearchParams(left.search);
      const here = new URLSearchParams(window.location.search).get(left.state.item);
      if (here) params.set(left.state.item, here);
      else params.delete(left.state.item);
      const scroll = { ...(left.state.scroll ?? {}) };
      for (const [name, c] of containers) if (c.settled) scroll[name] = { top: c.el.scrollTop, left: c.el.scrollLeft };
      const carried: EntryState = { ...now, scroll };
      if (left.state.values) carried.values = left.state.values;
      writeEntry(carried, window.location.pathname + queryString(params));
    }
    last = snapshot();
    for (const c of containers.values()) c.settled = false;
  });
}

function scheduleScrollSave(): void {
  if (saveTimer === null) saveTimer = setTimeout(saveScrollNow, SCROLL_SAVE_MS);
}

/** The ref useScrollMemory hands out: pass it as an element's `ref`; `current` is the element now. */
export type ScrollRef<T extends HTMLElement> = RefCallback<T> & { readonly current: T | null };

/**
 * Remember a scroll container's position in the history entry and put it back when the entry is
 * returned to (Back, Forward, a reload). `ready` is true once the content the position belongs to
 * has rendered (the list's data has arrived); the position is restored then, once per arrival.
 * The ref follows its element: one mounted later, or a new one in place of the last (a list shown
 * only in one layout), is registered then and given the entry's position (DASH-D1-058 review).
 */
export function useScrollMemory<T extends HTMLElement>(name: string, ready: boolean): ScrollRef<T> {
  const [el, setEl] = useState<T | null>(null);
  const ref = useMemo(() => {
    const holder = { current: null as T | null };
    const set = (node: T | null) => {
      holder.current = node;
      setEl(node);
    };
    return Object.defineProperty(set, "current", { get: () => holder.current }) as ScrollRef<T>;
  }, []);
  const traversal = useSyncExternalStore(subscribe, () => traversals);
  const applied = useRef<number | null>(null);
  useLayoutEffect(() => {
    if (!el) return undefined;
    const entry: Container = { el, settled: false };
    containers.set(name, entry);
    el.addEventListener("scroll", scheduleScrollSave, { passive: true });
    return () => {
      el.removeEventListener("scroll", scheduleScrollSave);
      if (containers.get(name) === entry) containers.delete(name);
      applied.current = null;
    };
  }, [name, el]);
  useLayoutEffect(() => {
    const entry = containers.get(name);
    if (!ready || !entry || entry.el !== el || applied.current === traversal) return;
    applied.current = traversal;
    const saved = entryState().scroll?.[name];
    if (saved) {
      entry.el.scrollTop = saved.top;
      entry.el.scrollLeft = saved.left;
    }
    entry.settled = true;
  }, [name, ready, traversal, el]);
  return ref;
}
