// Same-origin JSON client for the dashboard server (server/app.py).
// Every call carries the X-SM-Token header from localStorage (ruling R-D8: no cookie); the
// server answers JSON and reports failures as {"error": "..."}. A 401 means not linked.
import { useCallback, useEffect, useRef, useState } from "react";

/** localStorage key of the access token. */
export const TOKEN_KEY = "sm_token";
export const TOKEN_HEADER = "X-SM-Token";

/**
 * Move `#token=<token>` from the URL (the link the server prints) into localStorage and drop
 * the hash, so the token is not left in the address bar or history. Call once before rendering.
 * A browser that blocks site data refuses the write; the page still renders (and shows Not
 * linked, since no token can be kept), instead of stopping blank on the throw.
 */
export function captureToken(): void {
  const token = new URLSearchParams(window.location.hash.replace(/^#/, "")).get("token");
  if (!token) return;
  try {
    window.localStorage.setItem(TOKEN_KEY, token);
  } catch {
    return;   // storage blocked: leave the link as it is, so the token is not lost from the address bar
  }
  // the entry keeps its state (its in-app depth and scroll positions, router.tsx)
  window.history.replaceState(window.history.state, "", window.location.pathname + window.location.search);
}

function storedToken(): string | null {
  try {
    return window.localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export class ApiError extends Error {
  readonly status: number;
  /** The answer's `detail`, when it has one: the brain's full text behind a shorter `error` (Verify's 409). */
  readonly detail: string | null;
  /** The answer's whole JSON object, when it was one: a refusal's other fields (Notes' 409 `ids`). */
  readonly body: Record<string, unknown> | null;

  constructor(status: number, message: string, detail: string | null = null, body: Record<string, unknown> | null = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
    this.body = body;
  }
}

function errorParts(text: string, res: Response): { message: string; detail: string | null; body: Record<string, unknown> | null } {
  try {
    const body: unknown = JSON.parse(text);
    if (body && typeof body === "object" && "error" in body && typeof body.error === "string") {
      return { message: body.error, detail: "detail" in body && typeof body.detail === "string" ? body.detail : null, body: body as Record<string, unknown> };
    }
  } catch {
    // not JSON: the server's plain-text answers (403, 503) are one line
  }
  return { message: text.trim() || `${res.status} ${res.statusText}`.trim(), detail: null, body: null };
}

type Method = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";

/** fetch with the token header; a network failure or a non-2xx answer is an ApiError. */
async function send(method: Method, path: string, headers: Record<string, string>, body?: BodyInit): Promise<Response> {
  const token = storedToken();
  if (token) headers[TOKEN_HEADER] = token;
  const init: RequestInit = { method, credentials: "same-origin", headers };
  if (body !== undefined) init.body = body;
  let res: Response;
  try {
    res = await fetch(path, init);
  } catch (err) {
    throw new ApiError(0, `server unreachable: ${err instanceof Error ? err.message : String(err)}`);
  }
  if (!res.ok) {
    const { message, detail, body: answer } = errorParts(await res.text(), res);
    throw new ApiError(res.status, message, detail, answer);
  }
  return res;
}

async function parsed<T>(res: Response, method: Method, path: string): Promise<T> {
  const text = await res.text();
  try {
    return JSON.parse(text) as T;
  } catch {
    throw new ApiError(res.status, `${method} ${path}: the answer is not JSON`);
  }
}

async function request<T>(method: Method, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const res = await send(method, path, headers, body === undefined ? undefined : JSON.stringify(body));
  return parsed<T>(res, method, path);
}

export function apiGet<T>(path: string): Promise<T> {
  return request<T>("GET", path);
}

export function apiPost<T>(path: string, body: unknown): Promise<T> {
  return request<T>("POST", path, body);
}

export function apiPut<T>(path: string, body: unknown): Promise<T> {
  return request<T>("PUT", path, body);
}

export function apiPatch<T>(path: string, body: unknown): Promise<T> {
  return request<T>("PATCH", path, body);
}

export function apiDelete<T>(path: string): Promise<T> {
  return request<T>("DELETE", path);
}

/**
 * POST a file's own bytes as the body (not JSON, not multipart), with its own Content-Type and any
 * extra headers; the answer is JSON. POST /api/captures takes an image this way.
 */
export async function apiPostBytes<T>(path: string, body: Blob, headers: Record<string, string> = {}): Promise<T> {
  const res = await send("POST", path, { Accept: "application/json", "Content-Type": body.type || "application/octet-stream", ...headers }, body);
  return parsed<T>(res, "POST", path);
}

/** PUT a file's own bytes as the body, like apiPostBytes; PUT /api/issues/:id/pinned-image takes a PNG this way. */
export async function apiPutBytes<T>(path: string, body: Blob, headers: Record<string, string> = {}): Promise<T> {
  const res = await send("PUT", path, { Accept: "application/json", "Content-Type": body.type || "application/octet-stream", ...headers }, body);
  return parsed<T>(res, "PUT", path);
}

/** GET an answer that is not JSON (an image) as a Blob, with the token header like every /api read. */
export async function apiGetBlob(path: string): Promise<Blob> {
  const res = await send("GET", path, {});
  return res.blob();
}

/**
 * PUT that survives the page going away (fetch keepalive), for a last save on pagehide. The
 * answer is not read: the page may be gone by then.
 */
export function apiPutKeepalive(path: string, body: unknown): void {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  const token = storedToken();
  if (token) headers[TOKEN_HEADER] = token;
  try {
    void fetch(path, { method: "PUT", credentials: "same-origin", headers, body: JSON.stringify(body), keepalive: true }).catch(() => undefined);
  } catch {
    // a page being torn down may refuse the request; nothing more can be done
  }
}

export interface PollState<T> {
  /** The last good answer; kept while a later poll fails. */
  data: T | null;
  /** The last poll's failure, or null once a poll succeeds. */
  error: ApiError | null;
  /** Poll now instead of waiting for the next tick. */
  refresh: () => void;
  /**
   * When the request `data` answers was sent (Date.now()), or null before the first answer: a
   * screen holding its own newer copy of a row can tell an answer sent after its write from an
   * older one.
   */
  startedAt: number | null;
}

/**
 * GET `path` now, then again `ms` milliseconds after each answer, so a hook's own timer never
 * overlaps itself. refresh() or a new path starts a fresh run at once; an answer still in
 * flight from the old run is discarded, not waited for. A null path polls nothing (data null).
 */
export function usePoll<T>(path: string | null, ms = 5000): PollState<T> {
  const [data, setData] = useState<T | null>(null);
  const [startedAt, setStartedAt] = useState<number | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [tick, setTick] = useState(0);
  const refresh = useCallback(() => setTick((n) => n + 1), []);
  const pathRef = useRef(path);

  useEffect(() => {
    if (pathRef.current !== path) {
      pathRef.current = path;
      setData(null);
      setStartedAt(null);
      setError(null);
    }
    if (path === null) return undefined;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const run = async () => {
      try {
        const sent = Date.now();
        const next = await apiGet<T>(path);
        if (cancelled) return;
        setData(next);
        setStartedAt(sent);
        setError(null);
      } catch (err) {
        if (cancelled) return;
        setError(err instanceof ApiError ? err : new ApiError(0, String(err)));
      }
      timer = setTimeout(run, ms);
    };
    void run();
    return () => {
      cancelled = true;
      if (timer !== undefined) clearTimeout(timer);
    };
  }, [path, ms, tick]);

  return { data, error, refresh, startedAt };
}
