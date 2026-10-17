// A small URL router: History API paths, `:name` segments, one redirect for anything unmatched.
// No dependency; the dashboard has five routes.
import { useEffect, useSyncExternalStore } from "react";

export type Params = Record<string, string>;

function subscribe(onChange: () => void): () => void {
  window.addEventListener("popstate", onChange);
  return () => window.removeEventListener("popstate", onChange);
}

export function usePathname(): string {
  return useSyncExternalStore(subscribe, () => window.location.pathname);
}

/** Go to `to` (a same-origin path); `replace` swaps the current history entry. */
export function navigate(to: string, { replace = false }: { replace?: boolean } = {}): void {
  if (replace) window.history.replaceState(null, "", to);
  else window.history.pushState(null, "", to);
  window.dispatchEvent(new PopStateEvent("popstate"));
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
