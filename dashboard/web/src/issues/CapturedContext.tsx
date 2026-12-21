import * as React from "react";
import { ApiError, apiGet, usePoll } from "../api";
import type { Capture, CaptureContext, ConsoleKind, ConsoleLine, Issue, NetworkRequest } from "../api/types";
import { LogStream } from "../components/app/LogStream";
import { Badge } from "../components/core/Badge";
import { Switch } from "../components/forms/Switch";
import { setQuery, useSearchParams } from "../router";
import { applyFilters, type FilterVariable, FilterRow, prefixed, valueCounts } from "../screens/filters";
import { DirButton, type SortDir } from "../screens/sort";
import { ErrorNote } from "../screens/states";
import { kitMono } from "../shell/kit";
import { clockTime, hasEntries, includeByDefault, isFailed, orderConsole, orderNetwork, readInclude, writeInclude } from "./context";

/** The context poll: the extension may post again for the same screenshot, and the second replaces the first. */
export const CONTEXT_POLL_MS = 5000;
/** The captured context's two lists share the Issues screen: their URL keys carry this prefix (as the session history's carry `hist.`). */
export const CONTEXT_PREFIX = "ctx.";
/** `?ctx.console.order=desc` newest first; oldest first (as a log reads) when absent. */
export const CONSOLE_ORDER_KEY = CONTEXT_PREFIX + "console.order";
/** `?ctx.network.order=desc` the last request first; in the order they were made when absent. */
export const NETWORK_ORDER_KEY = CONTEXT_PREFIX + "network.order";
export const CONTEXT_HEAD = "Captured with screenshot · browser extension";
export const INCLUDE_LABEL = "Include in packet";
export const NO_CONTEXT = "No console or network capture with this screenshot";
export const NO_CONSOLE_MATCH = "No console lines match these filters";
export const NO_NETWORK_MATCH = "No requests match these filters";

const CONSOLE_KINDS: readonly ConsoleKind[] = ["error", "warn", "log", "info"];

/** The console's Kind chips (the standing rule, memory #384), as `?ctx.kind=error,warn`. */
export const CONSOLE_KIND_FILTER: FilterVariable<ConsoleLine> = prefixed<ConsoleLine>([{
  key: "kind", label: "Kind", field: "kind", values: CONSOLE_KINDS.map((k) => ({ value: k, label: k })),
}], CONTEXT_PREFIX)[0] as FilterVariable<ConsoleLine>;

/** The network's Status chips, as `?ctx.status=failed`: failed (>= 400 or 0) or ok. */
export const NETWORK_STATUS_FILTER: FilterVariable<NetworkRequest> = prefixed<NetworkRequest>([{
  key: "status", label: "Status", field: "status", values: [{ value: "failed", label: "failed" }, { value: "ok", label: "ok" }],
  bucket: (raw) => (typeof raw === "number" ? (isFailed({ status: raw }) ? "failed" : "ok") : null),
}], CONTEXT_PREFIX)[0] as FilterVariable<NetworkRequest>;

export interface CapturedContextState {
  /** The stored context; null while loading, and when the screenshot has none. */
  context: CaptureContext | null;
  /** Whether the screenshot has one and it has not answered yet, or the capture list itself is not known yet. */
  loading: boolean;
  /** A failed read (not a 404: a context deleted meanwhile is simply none). */
  error: ApiError | null;
}

/**
 * The context of the screenshot `captureId` (GET /api/captures/:id/context), polled while the capture
 * list says it has one (`has_context`); nothing is read for a screenshot without one. While the capture
 * list is not known (`listKnown` false: not loaded yet, or its read failed) it is loading, never "none".
 */
export function useCapturedContext(captureId: string | null, hasContext: boolean, listKnown = true): CapturedContextState {
  const path = captureId && hasContext ? "/api/captures/" + encodeURIComponent(captureId) + "/context" : null;
  const poll = usePoll<CaptureContext>(path, CONTEXT_POLL_MS);
  const data = poll.data && Array.isArray(poll.data.console) && Array.isArray(poll.data.network) ? poll.data : null;
  const gone = poll.error?.status === 404;
  const waiting = captureId !== null && !listKnown;
  return { context: gone ? null : data, loading: waiting || (path !== null && data === null && poll.error === null), error: gone ? null : poll.error };
}

/**
 * The Include in packet switch of `issueId` (null: a new issue, which has no packet yet): the user's
 * own choice kept per issue in localStorage, else on when the context has an error or a failed request.
 */
export function useIncludeContext(issueId: string | null, context: CaptureContext | null): [boolean, (on: boolean) => void] {
  const [stored, setStored] = React.useState<boolean | null>(() => (issueId === null ? null : readInclude(issueId)));
  React.useEffect(() => { setStored(issueId === null ? null : readInclude(issueId)); }, [issueId]);
  const set = React.useCallback((on: boolean) => {
    setStored(on);
    if (issueId !== null) writeInclude(issueId, on);
  }, [issueId]);
  return [stored ?? (context !== null && includeByDefault(context)), set];
}

export interface BatchContexts {
  /** By issue id: the captured context of each issue whose Include in packet switch is on. */
  included: Record<string, CaptureContext>;
  /** Whether a context read has not answered yet (Copy waits for it). */
  loading: boolean;
  /** The ids whose context could not be read: their packets go without it. */
  failed: string[];
}

/**
 * The captured contexts for the batch packet (the coordinator's ruling on DASH-D1-011): each of
 * `issues` whose screenshot has a context (the capture list's `has_context`) is read once, and kept
 * when its Include in packet switch is on, the user's choice or else the default (includeByDefault),
 * as the editor decides it. While the capture list is null it is loading (Copy waits).
 */
export function useBatchContexts(issues: readonly Issue[], captures: readonly Capture[] | null): BatchContexts {
  const withContext = new Set((captures ?? []).filter((c) => c.has_context === true).map((c) => c.id));
  const wanted = issues.filter((i) => i.capture !== null && withContext.has(i.capture)).map((i) => i.id + "\u0000" + i.capture);
  const key = wanted.join("\u0001");
  const [got, setGot] = React.useState<Record<string, CaptureContext | "none" | "failed">>({});
  React.useEffect(() => {
    let cancelled = false;
    for (const pair of key ? key.split("\u0001") : []) {
      const capture = pair.split("\u0000")[1] as string;
      apiGet<CaptureContext>("/api/captures/" + encodeURIComponent(capture) + "/context").then(
        (ctx) => { if (!cancelled) setGot((g) => ({ ...g, [pair]: Array.isArray(ctx?.console) && Array.isArray(ctx?.network) ? ctx : "failed" })); },
        (err: unknown) => { if (!cancelled) setGot((g) => ({ ...g, [pair]: err instanceof ApiError && err.status === 404 ? "none" : "failed" })); },
      );
    }
    return () => { cancelled = true; };
  }, [key]);
  const included: Record<string, CaptureContext> = {};
  const failed: string[] = [];
  // the capture list not known yet: which screenshots have a context is not known either, so Copy waits
  let loading = captures === null && issues.some((i) => i.capture !== null);
  for (const pair of wanted) {
    const id = pair.split("\u0000")[0] as string;
    const ctx = got[pair];
    if (ctx === undefined) loading = true;
    else if (ctx === "failed") failed.push(id);
    else if (ctx !== "none" && hasEntries(ctx) && (readInclude(id) ?? includeByDefault(ctx))) included[id] = ctx;
  }
  return { included, loading, failed };
}

const dashed: React.CSSProperties = { ...kitMono, color: "var(--text-faint)", border: "1px dashed var(--border-soft)", padding: "10px 12px" };
const ORDER_TEXT = { asc: "Oldest first", desc: "Newest first" } as const;

/** One list's head: its label with the count, its chips and its order toggle. */
function ListHead<T>({ label, items, filter, orderKey, testId }: { label: string; items: readonly T[]; filter: FilterVariable<T>; orderKey: string; testId: string }) {
  const query = useSearchParams();
  const dir: SortDir = query.get(orderKey) === "desc" ? "desc" : "asc";
  const other: SortDir = dir === "asc" ? "desc" : "asc";
  return (
    <div style={{ display: "flex", gap: 10, alignItems: "center", justifyContent: "space-between", flexWrap: "wrap" }}>
      <span style={kitMono}>{label + " · " + items.length}</span>
      <span style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap", marginLeft: "auto" }}>
        <FilterRow variables={[filter]} query={query} counts={{ [filter.key]: valueCounts(items, filter) }} />
        {items.length > 1 && <DirButton dir={dir} text={ORDER_TEXT[dir]} otherText={ORDER_TEXT[other]} testId={testId}
          onToggle={() => setQuery({ [orderKey]: other === "asc" ? null : other })} />}
      </span>
    </div>
  );
}

function ConsoleList({ lines }: { lines: readonly ConsoleLine[] }) {
  const query = useSearchParams();
  const dir: SortDir = query.get(CONSOLE_ORDER_KEY) === "desc" ? "desc" : "asc";
  const shown = orderConsole(applyFilters(lines, [CONSOLE_KIND_FILTER], query), dir);
  return (
    <div data-testid="context-console" style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      <ListHead label="Console" items={lines} filter={CONSOLE_KIND_FILTER} orderKey={CONSOLE_ORDER_KEY} testId="context-console-dir" />
      {shown.length === 0
        ? <div data-testid="no-console-match" style={dashed}>{NO_CONSOLE_MATCH}</div>
        : <LogStream inverse lines={shown.map((l) => ({ time: clockTime(l.time), kind: l.kind, text: l.text }))} style={{ maxHeight: 280 }} />}
    </div>
  );
}

const netRow: React.CSSProperties = { fontFamily: "var(--font-mono)", fontSize: 12.5, display: "grid", gridTemplateColumns: "48px minmax(0,1fr) 52px 56px", gap: 12, padding: "5px 12px", alignItems: "center" };

function NetworkTable({ requests }: { requests: readonly NetworkRequest[] }) {
  const query = useSearchParams();
  const dir: SortDir = query.get(NETWORK_ORDER_KEY) === "desc" ? "desc" : "asc";
  const shown = orderNetwork(applyFilters(requests, [NETWORK_STATUS_FILTER], query), dir);
  return (
    <div data-testid="context-network" style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      <ListHead label="Network" items={requests} filter={NETWORK_STATUS_FILTER} orderKey={NETWORK_ORDER_KEY} testId="context-network-dir" />
      {shown.length === 0
        ? <div data-testid="no-network-match" style={dashed}>{NO_NETWORK_MATCH}</div>
        : (
          <div style={{ border: "1px solid var(--border-soft)", maxHeight: 280, overflow: "auto" }}>
            {shown.map((r, i) => (
              <div key={i} data-testid="network-row" data-failed={isFailed(r) ? "" : undefined} style={{ ...netRow, borderTop: i ? "1px solid var(--border-hair)" : 0 }}>
                <span style={{ color: "var(--lavender)" }}>{r.method}</span>
                <span title={r.url} style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{r.url}</span>
                <span>{isFailed(r) ? <Badge tone="danger" title={r.status === 0 ? "failed, no answer" : undefined}>{r.status}</Badge> : <span style={{ color: "var(--ok)" }}>{r.status}</span>}</span>
                <span style={{ color: "var(--text-faint)", textAlign: "right" }}>{Math.round(r.ms)}ms</span>
              </div>
            ))}
          </div>
        )}
    </div>
  );
}

/**
 * Captured context (README §1b, rulings R-D36, R-D37): below the pins, the console lines the browser
 * extension captured with the screenshot in the LogStream's inverse look, and its network table
 * `method | url | status | ms` with a failed request (>= 400, or 0) as a danger badge. Each list has its
 * chips and its own order toggle, in the URL under `ctx.`. `include` and `onInclude` draw the Include in
 * packet switch (an existing issue only); the dashed empty state when the screenshot has nothing captured.
 */
export function CapturedContextSection({ state, include, onInclude }: {
  state: CapturedContextState; include?: boolean; onInclude?: (on: boolean) => void;
}) {
  const { context, loading, error } = state;
  let body: React.ReactNode;
  if (error) body = <ErrorNote what="captured context" error={error} />;
  else if (loading) body = <span data-testid="context-loading" style={{ ...kitMono, color: "var(--text-faint)" }}>Loading captured context…</span>;
  else if (!hasEntries(context)) body = <div data-testid="no-context" style={dashed}>{NO_CONTEXT}</div>;
  else {
    body = (
      <>
        <div style={{ display: "flex", gap: 10, alignItems: "center", justifyContent: "space-between", flexWrap: "wrap" }}>
          <span style={kitMono}>{CONTEXT_HEAD}</span>
          {include !== undefined && onInclude && <Switch label={INCLUDE_LABEL} aria-label={INCLUDE_LABEL} checked={include} onChange={(e) => onInclude(e.target.checked)} />}
        </div>
        {context.console.length > 0 && <ConsoleList lines={context.console} />}
        {context.network.length > 0 && <NetworkTable requests={context.network} />}
      </>
    );
  }
  return <div data-testid="captured-context" style={{ display: "flex", flexDirection: "column", gap: 8 }}>{body}</div>;
}
