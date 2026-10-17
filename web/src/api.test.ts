import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, TOKEN_KEY, apiGet, apiPost, captureToken } from "./api";

beforeEach(() => {
  window.localStorage.clear();
});
afterEach(() => {
  vi.unstubAllGlobals();
  window.localStorage.clear();
  window.history.replaceState(null, "", "/");
});

function headersOf(fetchMock: ReturnType<typeof vi.fn>): Record<string, string> {
  const init = fetchMock.mock.calls[0]?.[1] as RequestInit | undefined;
  return (init?.headers ?? {}) as Record<string, string>;
}

describe("api", () => {
  it("throws ApiError carrying the server's status and {error} message", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ error: "not found" }), { status: 404, headers: { "Content-Type": "application/json" } })));
    const err = await apiGet("/api/nope").catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).status).toBe(404);
    expect((err as ApiError).message).toBe("not found");
  });

  it("uses the plain-text line when the answer is not JSON", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("forbidden: Origin does not match this server\n", { status: 403 })));
    const err = await apiGet("/api/health").catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).status).toBe(403);
    expect((err as ApiError).message).toBe("forbidden: Origin does not match this server");
  });

  it("sends same-origin JSON and parses the JSON answer", async () => {
    const fetchMock = vi.fn(async (_path: string, _init?: RequestInit) => new Response(JSON.stringify({ saved: true }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    await expect(apiPost<{ saved: boolean }>("/api/marks", { step: "A1" })).resolves.toEqual({ saved: true });
    const [path, init] = fetchMock.mock.calls[0] ?? [];
    expect(path).toBe("/api/marks");
    expect(init?.method).toBe("POST");
    expect(init?.credentials).toBe("same-origin");
    expect(init?.body).toBe('{"step":"A1"}');
    expect(headersOf(fetchMock)["Content-Type"]).toBe("application/json");
  });

  it("sends the stored token as X-SM-Token, and no header when there is none", async () => {
    const fetchMock = vi.fn(async (_path: string, _init?: RequestInit) => new Response("[]", { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    await apiGet("/api/projects");
    expect(headersOf(fetchMock)["X-SM-Token"]).toBeUndefined();
    window.localStorage.setItem(TOKEN_KEY, "tok-123");
    fetchMock.mockClear();
    await apiGet("/api/projects");
    expect(headersOf(fetchMock)["X-SM-Token"]).toBe("tok-123");
  });
});

describe("captureToken", () => {
  it("moves #token= into localStorage and removes the hash", () => {
    window.history.replaceState(null, "", "/overview?x=1#token=abc_DEF-123");
    captureToken();
    expect(window.localStorage.getItem(TOKEN_KEY)).toBe("abc_DEF-123");
    expect(window.location.hash).toBe("");
    expect(window.location.pathname + window.location.search).toBe("/overview?x=1");
  });

  it("leaves a stored token alone when the URL has none", () => {
    window.localStorage.setItem(TOKEN_KEY, "kept");
    window.history.replaceState(null, "", "/board#other");
    captureToken();
    expect(window.localStorage.getItem(TOKEN_KEY)).toBe("kept");
    expect(window.location.hash).toBe("#other");
  });

  it("does not throw when the browser blocks site data (DASH-D1-002 F8)", () => {
    const setItem = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new DOMException("blocked", "SecurityError"); });
    try {
      window.history.replaceState(null, "", "/overview#token=abc");
      expect(() => captureToken()).not.toThrow();
      expect(setItem).toHaveBeenCalledWith(TOKEN_KEY, "abc");
      expect(window.location.hash).toBe("#token=abc");   // the link is left as printed
    } finally {
      setItem.mockRestore();
    }
  });
});
