import { afterEach, describe, expect, it, vi } from "vitest";
import { act, renderHook, waitFor } from "@testing-library/react";
import { POLL_MS } from "./model";
import { usePages } from "./usePages";

function json(body: unknown): Response {
  return new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
}

interface Answer { rows: string[]; total: number }

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("usePages", () => {
  it("reads every loaded page again while live, so a running list's new rows show, each row once", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let rows = ["c", "b", "a"];                               // newest first
    const calls: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (path: string) => {
      calls.push(path);
      const q = new URLSearchParams(path.split("?")[1]);
      const offset = Number(q.get("offset"));
      return json({ rows: rows.slice(offset, offset + Number(q.get("limit"))), total: rows.length } satisfies Answer);
    }));
    const { result } = renderHook(() => usePages<string, Answer>((o, l) => `/x?limit=${l}&offset=${o}`, "k", 2, true, (a) => ({ items: a.rows, total: a.total }), (r) => r));
    await waitFor(() => expect(result.current.items).toEqual(["c", "b"]));
    act(() => result.current.loadMore());
    await waitFor(() => expect(result.current.items).toEqual(["c", "b", "a"]));
    rows = ["e", "d", "c", "b", "a"];                         // two new rows arrive at the top
    await act(async () => { await vi.advanceTimersByTimeAsync(POLL_MS + 10); });
    await waitFor(() => expect(result.current.items).toEqual(["e", "d", "c", "b"]));
    expect(result.current.total).toBe(5);
    expect(calls.slice(-2)).toEqual(["/x?limit=2&offset=0", "/x?limit=2&offset=2"]);   // both loaded pages, by offset
    act(() => result.current.loadMore());                     // the next offset is past the rows loaded
    await waitFor(() => expect(result.current.items).toEqual(["e", "d", "c", "b", "a"]));
    expect(calls.at(-1)).toBe("/x?limit=2&offset=4");
  });

  it("a live re-read that started before a Load more which finished first does not take the loaded page away (DASH-D1-030 F6)", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const rows = ["f", "e", "d", "c", "b", "a"];
    const calls: string[] = [];
    let release: () => void = () => {};
    const held = new Promise<void>((resolve) => { release = resolve; });
    vi.stubGlobal("fetch", vi.fn(async (path: string) => {
      calls.push(path);
      const q = new URLSearchParams(path.split("?")[1]);
      const offset = Number(q.get("offset"));
      if (calls.length > 1 && offset === 0) await held;     // the live re-read of the first page is slow
      return json({ rows: rows.slice(offset, offset + Number(q.get("limit"))), total: rows.length } satisfies Answer);
    }));
    const { result } = renderHook(() => usePages<string, Answer>((o, l) => `/x?limit=${l}&offset=${o}`, "k", 2, true, (a) => ({ items: a.rows, total: a.total }), (r) => r));
    await waitFor(() => expect(result.current.items).toEqual(["f", "e"]));
    await act(async () => { await vi.advanceTimersByTimeAsync(POLL_MS + 10); });
    expect(calls.at(-1)).toBe("/x?limit=2&offset=0");        // the live re-read is waiting
    act(() => result.current.loadMore());
    await waitFor(() => expect(result.current.items).toEqual(["f", "e", "d", "c"]));
    await act(async () => { release(); await Promise.resolve(); });
    await act(async () => { await vi.advanceTimersByTimeAsync(10); });
    expect(result.current.items).toEqual(["f", "e", "d", "c"]);
    // the next live round reads both pages
    await act(async () => { await vi.advanceTimersByTimeAsync(POLL_MS + 10); });
    await waitFor(() => expect(calls.slice(-2)).toEqual(["/x?limit=2&offset=0", "/x?limit=2&offset=2"]));
    expect(result.current.items).toEqual(["f", "e", "d", "c"]);
  });

  // A fetch stub over six rows, newest first, whose answers wait while `hold` says so (DASH-D1-049).
  function heldFetch(hold: (offset: number, call: number) => Promise<void> | null) {
    let rows = ["f", "e", "d", "c", "b", "a"];
    const calls: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (path: string) => {
      calls.push(path);
      const q = new URLSearchParams(path.split("?")[1]);
      const offset = Number(q.get("offset"));
      const wait = hold(offset, calls.length);
      if (wait) await wait;
      return json({ rows: rows.slice(offset, offset + Number(q.get("limit"))), total: rows.length } satisfies Answer);
    }));
    return { calls, setRows: (r: string[]) => { rows = r; } };
  }
  function gate(): { wait: Promise<void>; open: () => void } {
    let open: () => void = () => {};
    const wait = new Promise<void>((resolve) => { open = resolve; });
    return { wait, open };
  }
  const hook = () => renderHook(() => usePages<string, Answer>((o, l) => `/x?limit=${l}&offset=${o}`, "k", 2, true, (a) => ({ items: a.rows, total: a.total }), (r) => r));

  it("a live re-read that starts while a Load more is loading and ends after it does not take the loaded page away (DASH-D1-049)", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const more = gate();
    const reread = gate();
    const { calls } = heldFetch((offset, call) => (offset === 2 ? more.wait : call > 1 ? reread.wait : null));
    const { result } = hook();
    await waitFor(() => expect(result.current.items).toEqual(["f", "e"]));
    act(() => result.current.loadMore());                     // the Load more is held open
    expect(calls.at(-1)).toBe("/x?limit=2&offset=2");
    await act(async () => { await vi.advanceTimersByTimeAsync(POLL_MS + 10); });
    expect(calls.at(-1)).toBe("/x?limit=2&offset=0");        // a re-read of the one page shown began during it
    await act(async () => { more.open(); await vi.advanceTimersByTimeAsync(10); });
    expect(result.current.items).toEqual(["f", "e", "d", "c"]);
    await act(async () => { reread.open(); await vi.advanceTimersByTimeAsync(10); });
    expect(result.current.items).toEqual(["f", "e", "d", "c"]);   // the one-page answer came last and is dropped
    await act(async () => { await vi.advanceTimersByTimeAsync(POLL_MS + 10); });
    await waitFor(() => expect(calls.slice(-2)).toEqual(["/x?limit=2&offset=0", "/x?limit=2&offset=2"]));
    expect(result.current.items).toEqual(["f", "e", "d", "c"]);
  });

  it("a live re-read that ends while a Load more is still loading leaves the Load more its page (DASH-D1-049)", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const more = gate();
    const reread = gate();
    const { calls } = heldFetch((offset, call) => (offset === 2 ? more.wait : call > 1 ? reread.wait : null));
    const { result } = hook();
    await waitFor(() => expect(result.current.items).toEqual(["f", "e"]));
    await act(async () => { await vi.advanceTimersByTimeAsync(POLL_MS + 10); });
    expect(calls.at(-1)).toBe("/x?limit=2&offset=0");        // the re-read began first, and is held
    act(() => result.current.loadMore());
    await act(async () => { reread.open(); await vi.advanceTimersByTimeAsync(10); });
    expect(result.current.items).toEqual(["f", "e"]);
    expect(result.current.loading).toBe(true);
    await act(async () => { more.open(); await vi.advanceTimersByTimeAsync(10); });
    expect(result.current.items).toEqual(["f", "e", "d", "c"]);
    expect(result.current.loading).toBe(false);
  });

  it("a plain live re-read with no Load more about is still applied (DASH-D1-049)", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { setRows } = heldFetch(() => null);
    const { result } = hook();
    await waitFor(() => expect(result.current.items).toEqual(["f", "e"]));
    setRows(["h", "g", "f", "e", "d", "c", "b", "a"]);
    await act(async () => { await vi.advanceTimersByTimeAsync(POLL_MS + 10); });
    await waitFor(() => expect(result.current.items).toEqual(["h", "g"]));
    expect(result.current.total).toBe(8);
  });

  it("does not poll a list that is not live, and starts again on a new key", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const calls: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (path: string) => { calls.push(path); return json({ rows: [path], total: 1 }); }));
    const { result, rerender } = renderHook(({ k }) => usePages<string, Answer>((o, l) => `/${k}?limit=${l}&offset=${o}`, k, 2, false, (a) => ({ items: a.rows, total: a.total }), (r) => r), { initialProps: { k: "one" } });
    await waitFor(() => expect(result.current.items).toEqual(["/one?limit=2&offset=0"]));
    await act(async () => { await vi.advanceTimersByTimeAsync(3 * POLL_MS); });
    expect(calls).toEqual(["/one?limit=2&offset=0"]);
    rerender({ k: "two" });
    await waitFor(() => expect(result.current.items).toEqual(["/two?limit=2&offset=0"]));
  });
});
