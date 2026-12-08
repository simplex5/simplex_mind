// An existing issue's saves: PATCH /api/issues/:id with only the fields that changed. Changes are
// gathered for SAVE_DELAY_MS, at most one request is in flight, and a change made while one is in
// flight is merged into the next, so the latest state is the one that lands (DASH-D1-009).
//
// A change whose caller shows the error itself (`quiet`: the doc field, the Won't fix dialog) never
// shares a request with the user's other changes: changes wait in batches, merged only with changes
// of the same kind, and sent in order. So each refusal belongs to the one kind of change it was sent
// with, and is shown once, where it belongs: under the doc field, in the dialog, or as a toast (F17).
import * as React from "react";
import { ApiError, apiPatch } from "../api";
import type { Issue, IssuePatch } from "../api/types";

/** How long changes are gathered before they are sent. */
export const SAVE_DELAY_MS = 300;

export interface SaveCallbacks {
  /** The server's answer to a PATCH that sent `keys`. */
  onSaved: (issue: Issue, keys: readonly (keyof IssuePatch)[]) => void;
  /**
   * A PATCH that sent `keys` failed; nothing of it changed. `quiet` when its changes were queued by a
   * caller that shows the error itself (the doc field, the Won't fix dialog): a quiet request carries
   * nothing else.
   */
  onFailed: (error: ApiError, keys: readonly (keyof IssuePatch)[], quiet: boolean) => void;
}

export interface IssueSaver {
  /**
   * Save `patch` after SAVE_DELAY_MS (`now`: at once, or as soon as the requests before it answer).
   * Resolves with null once the request carrying it lands, or with its error. `quiet`: the caller
   * shows the error itself, and the change goes in a request of its own kind.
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

/** Changes waiting to go as one request: all quiet, or all the user's own. */
interface Batch {
  patch: IssuePatch;
  quiet: boolean;
  waiters: Waiter[];
}

export function useIssueSaver(id: string, callbacks: SaveCallbacks): IssueSaver {
  const cb = React.useRef(callbacks);
  cb.current = callbacks;
  const batches = React.useRef<Batch[]>([]);
  const inFlight = React.useRef<IssuePatch | null>(null);
  const timer = React.useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  // a waiting change asked for at once (`now`): the batches go as soon as the request in flight answers
  const urgent = React.useRef(false);
  const [busy, setBusy] = React.useState(false);

  const pump = React.useCallback(() => {
    if (timer.current !== undefined) clearTimeout(timer.current);
    timer.current = undefined;
    const batch = batches.current[0];
    if (inFlight.current !== null || batch === undefined) return;
    batches.current = batches.current.slice(1);
    if (batches.current.length === 0) urgent.current = false;
    const body = batch.patch;
    inFlight.current = body;
    const keys = Object.keys(body) as (keyof IssuePatch)[];
    apiPatch<Issue>("/api/issues/" + encodeURIComponent(id), body).then(
      (issue) => {
        inFlight.current = null;
        cb.current.onSaved(issue, keys);
        for (const w of batch.waiters) w(null);
      },
      (err: unknown) => {
        inFlight.current = null;
        const error = err instanceof ApiError ? err : new ApiError(0, String(err));
        cb.current.onFailed(error, keys, batch.quiet);
        for (const w of batch.waiters) w(error);
      },
    ).finally(() => {
      // what was changed meanwhile goes next, after its own delay
      if (batches.current.length > 0 && timer.current === undefined) timer.current = setTimeout(pump, urgent.current ? 0 : SAVE_DELAY_MS);
      setBusy(batches.current.length > 0 || inFlight.current !== null);
    });
  }, [id]);

  const queue = React.useCallback((patch: IssuePatch, { now = false, quiet = false }: { now?: boolean; quiet?: boolean } = {}) => {
    const keys = Object.keys(patch) as (keyof IssuePatch)[];
    // the latest change of a key wins: it leaves the batches waiting before it; a reason goes only
    // with wont_fix, so a later status choice drops a waiting one
    const dropReason = patch.status !== undefined && patch.status !== "wont_fix";
    let carried: Waiter[] = [];
    const kept: Batch[] = [];
    for (const b of batches.current) {
      const rest: Record<string, unknown> = { ...b.patch };
      for (const k of keys) delete rest[k];
      if (dropReason && !("reason" in patch)) delete rest.reason;
      if (Object.keys(rest).length > 0) kept.push({ ...b, patch: rest as IssuePatch });
      else carried = [...carried, ...b.waiters];   // emptied: its callers hear of the request that carries their keys now
    }
    const done = new Promise<ApiError | null>((resolve) => { carried = [...carried, resolve]; });
    const last = kept[kept.length - 1];
    if (last && last.quiet === quiet) kept[kept.length - 1] = { ...last, patch: { ...last.patch, ...patch }, waiters: [...last.waiters, ...carried] };
    else kept.push({ patch: { ...patch }, quiet, waiters: carried });
    batches.current = kept;
    if (now) urgent.current = true;
    setBusy(true);
    if (urgent.current) pump();
    else {
      if (timer.current !== undefined) clearTimeout(timer.current);
      timer.current = setTimeout(pump, SAVE_DELAY_MS);
    }
    return done;
  }, [pump]);

  const holds = React.useCallback((key: keyof IssuePatch) => batches.current.some((b) => key in b.patch) || (inFlight.current !== null && key in inFlight.current), []);

  // leaving the issue sends what is waiting at once; its answer still reaches onSaved
  React.useEffect(() => () => { pump(); }, [pump]);

  return React.useMemo(() => ({ queue, holds, busy, flush: pump }), [queue, holds, busy, pump]);
}
