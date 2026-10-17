// An existing issue's saves: PATCH /api/issues/:id with only the fields that changed. Changes are
// gathered for SAVE_DELAY_MS, at most one request is in flight, and a change made while one is in
// flight is merged into the next, so the latest state is the one that lands (DASH-D1-009).
import * as React from "react";
import { ApiError, apiPatch } from "../api";
import type { Issue, IssuePatch } from "../api/types";

/** How long changes are gathered before they are sent. */
export const SAVE_DELAY_MS = 300;

export interface SaveCallbacks {
  /** The server's answer to a PATCH that sent `keys`. */
  onSaved: (issue: Issue, keys: readonly (keyof IssuePatch)[]) => void;
  /**
   * A PATCH that sent `keys` failed; nothing of it changed. `quiet` when every change in it was
   * queued by a caller that shows the error itself (the doc field, the Won't fix dialog).
   */
  onFailed: (error: ApiError, keys: readonly (keyof IssuePatch)[], quiet: boolean) => void;
}

export interface IssueSaver {
  /**
   * Save `patch` after SAVE_DELAY_MS (`now`: at once, or as soon as the request in flight answers).
   * Resolves with null once the request carrying it lands, or with its error. `quiet`: the caller
   * shows the error itself.
   */
  queue: (patch: IssuePatch, opts?: { now?: boolean; quiet?: boolean }) => Promise<ApiError | null>;
  /** Whether `key` is waiting or in flight: a poll answer must not overwrite it. */
  holds: (key: keyof IssuePatch) => boolean;
  /** Something is waiting or in flight (the SAVING badge). */
  busy: boolean;
  /** Send whatever is waiting now (leaving the issue). */
  flush: () => void;
}

type Waiter = (error: ApiError | null) => void;

export function useIssueSaver(id: string, callbacks: SaveCallbacks): IssueSaver {
  const cb = React.useRef(callbacks);
  cb.current = callbacks;
  const pending = React.useRef<IssuePatch | null>(null);
  const waiters = React.useRef<Waiter[]>([]);
  // whether any change waiting was queued without `quiet`
  const loud = React.useRef(false);
  const inFlight = React.useRef<IssuePatch | null>(null);
  const timer = React.useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  // a waiting change asked for at once (`now`): it goes as soon as the request in flight answers
  const urgent = React.useRef(false);
  const [busy, setBusy] = React.useState(false);

  const pump = React.useCallback(() => {
    if (timer.current !== undefined) clearTimeout(timer.current);
    timer.current = undefined;
    if (inFlight.current !== null || pending.current === null) return;
    const body = pending.current;
    const settle = waiters.current;
    const quiet = !loud.current;
    pending.current = null;
    waiters.current = [];
    urgent.current = false;
    loud.current = false;
    inFlight.current = body;
    const keys = Object.keys(body) as (keyof IssuePatch)[];
    apiPatch<Issue>("/api/issues/" + encodeURIComponent(id), body).then(
      (issue) => {
        inFlight.current = null;
        cb.current.onSaved(issue, keys);
        for (const w of settle) w(null);
      },
      (err: unknown) => {
        inFlight.current = null;
        const error = err instanceof ApiError ? err : new ApiError(0, String(err));
        cb.current.onFailed(error, keys, quiet);
        for (const w of settle) w(error);
      },
    ).finally(() => {
      // what was changed meanwhile goes next, after its own delay
      if (pending.current !== null && timer.current === undefined) timer.current = setTimeout(pump, urgent.current ? 0 : SAVE_DELAY_MS);
      setBusy(pending.current !== null || inFlight.current !== null);
    });
  }, [id]);

  const queue = React.useCallback((patch: IssuePatch, { now = false, quiet = false }: { now?: boolean; quiet?: boolean } = {}) => {
    const next: IssuePatch = { ...(pending.current ?? {}), ...patch };
    // a reason goes only with wont_fix: a later status choice drops a waiting one
    if (patch.status !== undefined && patch.status !== "wont_fix") delete next.reason;
    pending.current = next;
    if (!quiet) loud.current = true;
    if (now) urgent.current = true;
    setBusy(true);
    const done = new Promise<ApiError | null>((resolve) => { waiters.current.push(resolve); });
    if (urgent.current) pump();
    else {
      if (timer.current !== undefined) clearTimeout(timer.current);
      timer.current = setTimeout(pump, SAVE_DELAY_MS);
    }
    return done;
  }, [pump]);

  const holds = React.useCallback((key: keyof IssuePatch) => (pending.current !== null && key in pending.current) || (inFlight.current !== null && key in inFlight.current), []);

  // leaving the issue sends what is waiting at once; its answer still reaches onSaved
  React.useEffect(() => () => { pump(); }, [pump]);

  return React.useMemo(() => ({ queue, holds, busy, flush: pump }), [queue, holds, busy, pump]);
}
