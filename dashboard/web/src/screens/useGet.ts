import { useEffect, useState } from "react";
import { ApiError, apiGet } from "../api";

export interface GetState<T> {
  data: T | null;
  error: ApiError | null;
}

/**
 * One GET of `path` each time it changes (null: nothing to read). An answer that arrives after the
 * path has moved on is discarded, so a quick click through several ids shows the last one only.
 */
export function useGet<T>(path: string | null): GetState<T> {
  const [state, setState] = useState<GetState<T> & { path: string | null }>({ data: null, error: null, path: null });
  useEffect(() => {
    if (path === null) return undefined;
    let cancelled = false;
    setState({ data: null, error: null, path });
    apiGet<T>(path).then(
      (data) => { if (!cancelled) setState({ data, error: null, path }); },
      (err: unknown) => { if (!cancelled) setState({ data: null, error: err instanceof ApiError ? err : new ApiError(0, String(err)), path }); },
    );
    return () => { cancelled = true; };
  }, [path]);
  return state.path === path ? { data: state.data, error: state.error } : { data: null, error: null };
}
