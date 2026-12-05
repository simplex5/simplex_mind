import * as React from "react";
import { ApiError, apiGet } from "../api";
import { POLL_MS } from "./model";

export interface Pages<T, A> {
  /** Every row loaded so far, in the server's order, each once. */
  items: T[];
  /** Rows matching on the server (before paging). */
  total: number;
  /** The newest answer for the first page (its counts and notes). */
  answer: A | null;
  error: ApiError | null;
  /** The first page has answered (or failed). */
  loaded: boolean;
  loading: boolean;
  /** Read the next page and add it. */
  loadMore: () => void;
}

/**
 * A list read a page at a time by offset, each page added to the rows already shown. Every page asks
 * for `page` rows at its own offset, so a list of any length is reached, whatever cap the server puts
 * on one answer (LIMIT_MAX). `key` names the list (its filters and sort): a new key starts from the
 * first page again, and an answer for an old key is dropped.
 *
 * While `live`, every page loaded is read again POLL_MS after the last read finished, so the rows a
 * running session adds show up, at the top of a newest-first list or in the count of an oldest-first
 * one. A row that moved from one page to the next between reads is kept once (`idOf`). A re-read
 * that began before a Load more, or while one was loading, is dropped when it ends after it (the
 * newest Load more wins): it read fewer pages than are now shown, and the next re-read reads them all.
 */
export function usePages<T, A>(pathAt: (offset: number, limit: number) => string, key: string | null, page: number, live: boolean,
  pick: (answer: A) => { items: T[]; total: number }, idOf: (item: T) => string): Pages<T, A> {
  const [state, setState] = React.useState<{ key: string | null; pages: T[][]; total: number; answer: A | null; error: ApiError | null; loading: boolean }>(
    { key: null, pages: [], total: 0, answer: null, error: null, loading: false });
  const current = React.useRef(key);
  current.current = key;
  const pathRef = React.useRef(pathAt);
  pathRef.current = pathAt;
  const pickRef = React.useRef(pick);
  pickRef.current = pick;
  const pagesRef = React.useRef(0);
  pagesRef.current = state.key === key ? state.pages.length : 0;
  const moreRef = React.useRef(0);   // counts Load more calls: a live re-read older than the newest is dropped
  const loadedRef = React.useRef(0);
  loadedRef.current = state.key === key ? state.pages.reduce((n, p) => n + p.length, 0) : 0;

  const fail = (forKey: string, err: unknown) => {
    if (current.current !== forKey) return;
    setState((s) => ({ ...(s.key === forKey ? s : { key: forKey, pages: [], total: 0, answer: null }), error: err instanceof ApiError ? err : new ApiError(0, String(err)), loading: false }));
  };

  React.useEffect(() => {
    if (key === null) return undefined;
    const forKey = key;
    setState({ key: forKey, pages: [], total: 0, answer: null, error: null, loading: true });
    apiGet<A>(pathRef.current(0, page)).then((answer) => {
      if (current.current !== forKey) return;
      const got = pickRef.current(answer);
      setState({ key: forKey, pages: [got.items], total: got.total, answer, error: null, loading: false });
    }, (err: unknown) => fail(forKey, err));
    return undefined;
  }, [key, page]);

  // live: read every loaded page again, one after another, then wait POLL_MS
  React.useEffect(() => {
    if (!live || key === null) return undefined;
    const forKey = key;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const run = async () => {
      const n = Math.max(1, pagesRef.current);
      const more = moreRef.current;
      try {
        const pages: T[][] = [];
        let first: A | null = null;
        let total = 0;
        for (let k = 0; k < n; k++) {
          const answer = await apiGet<A>(pathRef.current(k * page, page));
          const got = pickRef.current(answer);
          if (k === 0) first = answer;
          total = got.total;
          pages.push(got.items);
        }
        if (cancelled || current.current !== forKey) return;
        // dropped when older than what is shown: a Load more began since, or one that was loading when
        // this began has added its page (DASH-D1-049)
        if (moreRef.current === more)
          setState((s) => (s.key === forKey && !s.loading && s.pages.length <= pages.length ? { ...s, pages, total, answer: first, error: null } : s));
      } catch (err) {
        if (!cancelled) fail(forKey, err);
      }
      if (!cancelled) timer = setTimeout(() => void run(), POLL_MS);
    };
    timer = setTimeout(() => void run(), POLL_MS);
    return () => {
      cancelled = true;
      if (timer !== undefined) clearTimeout(timer);
    };
  }, [live, key, page]);

  const loadMore = React.useCallback(() => {
    if (key === null) return;
    const forKey = key;
    moreRef.current += 1;
    setState((s) => (s.key === forKey ? { ...s, loading: true } : s));
    apiGet<A>(pathRef.current(loadedRef.current, page)).then((answer) => {
      if (current.current !== forKey) return;
      const got = pickRef.current(answer);
      setState((s) => (s.key === forKey ? { ...s, pages: [...s.pages, got.items], total: got.total, error: null, loading: false } : s));
    }, (err: unknown) => fail(forKey, err));
  }, [key, page]);

  const mine = state.key === key ? state : null;
  const items: T[] = [];
  const seen = new Set<string>();
  for (const p of mine?.pages ?? []) {
    for (const item of p) {
      const id = idOf(item);
      if (!seen.has(id)) {
        seen.add(id);
        items.push(item);
      }
    }
  }
  return {
    items, total: mine?.total ?? 0, answer: mine?.answer ?? null, error: mine?.error ?? null,
    loaded: mine !== null && (mine.pages.length > 0 || mine.error !== null), loading: mine?.loading ?? key !== null, loadMore,
  };
}
