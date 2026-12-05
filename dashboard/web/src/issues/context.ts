// A screenshot's captured context (DASH-D1-011, rulings R-D36, R-D37) as text and choices, shared by the
// Issues editor's Captured context section (CapturedContext.tsx) and the packet (packet.ts). No React.
import type { CaptureContext, ConsoleLine, NetworkRequest } from "../api/types";
import type { SortDir } from "../screens/sort";

/** The one localStorage key of the Include in packet switches: {issue id: on}. */
export const INCLUDE_KEY = "sm_context_include";

/** A request that failed: an HTTP status of 400 or more, or 0 (no answer at all). */
export function isFailed(r: Pick<NetworkRequest, "status">): boolean {
  return r.status >= 400 || r.status === 0;
}

const pad = (n: number) => String(n).padStart(2, "0");

/** A console line's ISO time as `HH:MM:SS` in the browser's own zone; the text as it came when it cannot be read. */
export function clockTime(iso: string): string {
  const d = new Date(iso);
  if (iso.trim() === "" || Number.isNaN(d.getTime())) return iso;
  return pad(d.getHours()) + ":" + pad(d.getMinutes()) + ":" + pad(d.getSeconds());
}

/** The console lines in time order (`asc` oldest first); a time that cannot be read goes last, equal times keep their order. */
export function orderConsole(lines: readonly ConsoleLine[], dir: SortDir): ConsoleLine[] {
  const at = (l: ConsoleLine) => {
    const t = Date.parse(l.time);
    return Number.isNaN(t) ? null : t;
  };
  return [...lines].sort((a, b) => {
    const x = at(a), y = at(b);
    if (x === y) return 0;
    if (x === null) return 1;
    if (y === null) return -1;
    return dir === "asc" ? x - y : y - x;
  });
}

/** The requests in the order they were made (`asc`), or the last one first. */
export function orderNetwork(requests: readonly NetworkRequest[], dir: SortDir): NetworkRequest[] {
  return dir === "asc" ? [...requests] : [...requests].reverse();
}

/** Whether the context holds anything to show: a console line or a request. */
export function hasEntries(context: CaptureContext | null): context is CaptureContext {
  return context !== null && (context.console.length > 0 || context.network.length > 0);
}

/** The switch's default: on when the context has a console error or a failed request, else off. */
export function includeByDefault(context: CaptureContext): boolean {
  return context.console.some((l) => l.kind === "error") || context.network.some(isFailed);
}

function readIncludes(): Record<string, boolean> {
  try {
    const raw = window.localStorage.getItem(INCLUDE_KEY);
    const got: unknown = raw ? JSON.parse(raw) : {};
    return got && typeof got === "object" && !Array.isArray(got) ? got as Record<string, boolean> : {};
  } catch {
    return {};
  }
}

/** The switch as the user left it for `issueId`, or null when they never touched it. */
export function readInclude(issueId: string): boolean | null {
  const v = readIncludes()[issueId];
  return typeof v === "boolean" ? v : null;
}

/** Remember the switch for `issueId`; storage that is full or blocked keeps it for this page only. */
export function writeInclude(issueId: string, on: boolean): void {
  try {
    window.localStorage.setItem(INCLUDE_KEY, JSON.stringify({ ...readIncludes(), [issueId]: on }));
  } catch {
    // storage blocked: the switch still holds while the page is open
  }
}
