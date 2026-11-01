import { afterEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { App } from "../App";
import type { MemoryEntryFull, Overview, Project } from "../api/types";
import { goBack } from "../shell/back";

// Archive and restore (DASH-D1-012). The api module is the real one: the writes go through fetch to
// the stub below, a small fake brain that keeps each entry's state, so the request sent and what the
// screen shows after it are both checked.

interface Call { method: string; path: string; body: unknown }

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

const PROJECTS: Project[] = [
  { name: "simplex_mind", path: "/home/u/projects/simplex_mind", prefix: "SIMP", branch: "master", active: true, checklists_enabled: true, path_exists: true,
    created_at: "2026-06-01T00:00:00Z", modified_at: "2026-10-16T12:00:00Z", dates_estimated: false },
];
const OVERVIEW: Overview = { open: 0, awaiting_you: 0, pending_checklists: 0, memories_active: 3, per_project: [], resume_line: null, distill_pending: 0, sweep_pending: 0 };

/** The brain's text id of fixture entry n (SIMP-D1-180). */
const M = (n: number) => "SIMP-M-T9-" + String(n).padStart(3, "0");

function mem(n: number, over: Partial<MemoryEntryFull> = {}): MemoryEntryFull {
  return { id: M(n), type: "fact", importance: 9 - n, scope: "simplex_mind", content: "Memory " + n, tags: [], created_at: "2026-10-16 10:00:00",
    superseded_by: null, ticket_ids: [], source: "session", confidence: null, updated_at: null, is_active: 1, expires_at: null, context: null, ...over };
}

/** What the server's resolve_id makes of the id entry 2 had before the text ids (SIMP-D1-180). */
const OLD_IDS: Record<string, string> = { "471": M(2), "#471": M(2), [M(1).toLowerCase()]: M(1) };

/** 1, 2 active; 3 superseded by 4, which is active; 6 archived with a reason. */
function fakeBrain() {
  const rows = new Map<string, MemoryEntryFull>([
    [M(1), mem(1)], [M(2), mem(2)], [M(3), mem(3, { is_active: 0, superseded_by: M(4) })], [M(4), mem(4)],
    [M(6), mem(6, { is_active: 0, context: "retired 2026-10-10: out of date" })],
  ]);
  const archivedOf = (e: MemoryEntryFull) => !e.is_active && !e.superseded_by;
  const withRetirement = (e: MemoryEntryFull) => {
    if (!archivedOf(e)) return e;
    const m = /retired (\d{4}-\d{2}-\d{2}): ([^;]*)$/.exec(String(e.context ?? ""));
    return { ...e, retired_at: m ? m[1] : null, retired_reason: m ? m[2] : null };
  };
  const calls: Call[] = [];
  vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    calls.push({ method, path, body: init?.body === undefined ? undefined : JSON.parse(String(init.body)) });
    if (path === "/api/health") return json({ ok: true, version: "0.1.0", brain_root: "/b", brain_found: true });
    if (path === "/api/projects") return json(PROJECTS);
    if (path === "/api/overview") return json(OVERVIEW);
    if (path.startsWith("/api/memory?")) {
      const archived = new URLSearchParams(path.split("?")[1]).get("archived") === "1";
      const list = [...rows.values()].filter((e) => (archived ? archivedOf(e) : e.is_active === 1)).map(withRetirement);
      return json({ entries: list, total: list.length });
    }
    const write = /^\/api\/memory\/([^/?]+)\/(retire|restore)$/.exec(path);
    if (write && method === "POST") {
      const e = rows.get(decodeURIComponent(write[1] ?? ""));
      if (!e) return json({ error: "Memory entry " + write[1] + " not found" }, 404);
      const reason = (JSON.parse(String(init?.body)) as { reason?: string }).reason;
      if (write[2] === "retire") {
        if (!e.is_active) return json({ error: "Memory entry " + e.id + " is already inactive" }, 409);
        rows.set(e.id, { ...e, is_active: 0, context: "retired 2026-10-17: " + (reason ?? "archived by the user in the dashboard") });
      } else {
        if (e.is_active) return json({ error: "Memory entry " + e.id + " is already active" }, 409);
        rows.set(e.id, { ...e, is_active: 1, context: "restored" });
      }
      return json({ entry: withRetirement(rows.get(e.id) as MemoryEntryFull) });
    }
    const one = /^\/api\/memory\/([^/?]+)$/.exec(path);
    if (one) {
      const given = decodeURIComponent(one[1] ?? "");
      const e = rows.get(OLD_IDS[given] ?? given);   // the server resolves an old id (memory_db.resolve_id)
      if (!e) return json({ error: "not found" }, 404);
      const successors = e.superseded_by ? [rows.get(e.superseded_by) as MemoryEntryFull] : [];
      const predecessors = [...rows.values()].filter((p) => p.superseded_by === e.id);
      const recall = e.importance < 6 ? "below_importance" : "eligible";   // the server's judgment, as recall's floor 6 gives it
      return json({ entry: { ...withRetirement(e), recall, recall_limits: { min_importance: 6, event_max_age_days: 14 } }, predecessors, successors, tree_paths: [] });
    }
    return json({ error: "not found" }, 404);
  }));
  return { calls, rows };
}

const writes = (calls: Call[]) => calls.filter((c) => c.method !== "GET").map((c) => ({ method: c.method, path: c.path, body: c.body }));
const dialog = () => screen.queryByRole("dialog");

afterEach(() => {
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

describe("Archive a memory (DASH-D1-012)", () => {
  it("Archive opens the dialog; Cancel sends nothing; Archive sends the reason, the entry leaves the list, a toast says so, the detail shows it archived", async () => {
    const { calls } = fakeBrain();
    window.history.replaceState(null, "", "/memory?id=" + M(2));
    render(<App />);
    const detail = await screen.findByTestId("memory-detail");
    await screen.findByTestId("memory-row-" + M(2));
    expect(within(detail).getByText("Active")).toBeTruthy();
    expect(within(detail).queryByRole("button", { name: "Restore" })).toBeNull();

    fireEvent.click(within(detail).getByRole("button", { name: "Archive" }));
    expect(within(dialog() as HTMLElement).getByText("Archive memory " + M(2) + "?")).toBeTruthy();
    // 2 is importance 7, which recall may bring in: archiving stops it being recalled
    expect(within(dialog() as HTMLElement).getByText("It stops being recalled into Claude's sessions. Nothing is deleted; you can restore it from Archived.")).toBeTruthy();
    fireEvent.click(within(dialog() as HTMLElement).getByRole("button", { name: "Cancel" }));
    expect(dialog()).toBeNull();
    expect(writes(calls)).toEqual([]);

    fireEvent.click(within(screen.getByTestId("memory-detail")).getByRole("button", { name: "Archive" }));
    fireEvent.change(screen.getByLabelText("Reason"), { target: { value: "  a duplicate of #1 " } });
    await act(async () => { fireEvent.click(within(dialog() as HTMLElement).getByRole("button", { name: "Archive" })); });
    expect(writes(calls)).toEqual([{ method: "POST", path: "/api/memory/" + M(2) + "/retire", body: { reason: "a duplicate of #1" } }]);
    await waitFor(() => expect(screen.queryByTestId("memory-row-" + M(2))).toBeNull());
    expect(screen.getByTestId("memory-row-" + M(1))).toBeTruthy();
    expect(dialog()).toBeNull();
    const toast = await screen.findByRole("status");
    expect(toast.textContent).toContain(M(2) + " archived");
    const after = await screen.findByTestId("memory-detail");
    await waitFor(() => expect(within(after).getByText("Archived")).toBeTruthy());
    expect(within(after).getByTestId("retired-detail").textContent).toBe("Archived 2026-10-17 · a duplicate of #1");
    expect(within(after).queryByRole("button", { name: "Archive" })).toBeNull();
    expect(within(after).getByRole("button", { name: "Restore" })).toBeTruthy();
  });

  it("an empty reason sends an empty body, so the server's default reason is used", async () => {
    const { calls } = fakeBrain();
    window.history.replaceState(null, "", "/memory?id=" + M(1));
    render(<App />);
    fireEvent.click(within(await screen.findByTestId("memory-detail")).getByRole("button", { name: "Archive" }));
    fireEvent.change(screen.getByLabelText("Reason"), { target: { value: "   " } });
    await act(async () => { fireEvent.click(within(dialog() as HTMLElement).getByRole("button", { name: "Archive" })); });
    expect(writes(calls)).toEqual([{ method: "POST", path: "/api/memory/" + M(1) + "/retire", body: {} }]);
  });

  it("Undo on the toast calls restore, and the entry is back in the list", async () => {
    const { calls } = fakeBrain();
    window.history.replaceState(null, "", "/memory?id=" + M(2));
    render(<App />);
    fireEvent.click(within(await screen.findByTestId("memory-detail")).getByRole("button", { name: "Archive" }));
    await act(async () => { fireEvent.click(within(dialog() as HTMLElement).getByRole("button", { name: "Archive" })); });
    await waitFor(() => expect(screen.queryByTestId("memory-row-" + M(2))).toBeNull());
    const toast = await screen.findByRole("status");
    await act(async () => { fireEvent.click(within(toast).getByRole("button", { name: "Undo" })); });
    expect(writes(calls)).toEqual([
      { method: "POST", path: "/api/memory/" + M(2) + "/retire", body: {} },
      { method: "POST", path: "/api/memory/" + M(2) + "/restore", body: {} },
    ]);
    expect(await screen.findByTestId("memory-row-" + M(2))).toBeTruthy();
    await waitFor(() => expect(screen.getAllByRole("status").map((t) => t.textContent)).toEqual([expect.stringContaining(M(2) + " restored")]));
    await waitFor(() => expect(within(screen.getByTestId("memory-detail")).getByText("Active")).toBeTruthy());
  });

  it("a refused archive (409) is a danger toast with the brain's text, and the detail is read again", async () => {
    const { calls, rows } = fakeBrain();
    window.history.replaceState(null, "", "/memory?id=" + M(1));
    render(<App />);
    fireEvent.click(within(await screen.findByTestId("memory-detail")).getByRole("button", { name: "Archive" }));
    rows.set(M(1), { ...(rows.get(M(1)) as MemoryEntryFull), is_active: 0, context: "retired 2026-10-17: elsewhere" });   // archived meanwhile
    await act(async () => { fireEvent.click(within(dialog() as HTMLElement).getByRole("button", { name: "Archive" })); });
    expect((await screen.findByRole("status")).textContent).toContain("Memory entry " + M(1) + " is already inactive");
    await waitFor(() => expect(within(screen.getByTestId("memory-detail")).getByText("Archived")).toBeTruthy());
    expect(calls.filter((c) => c.path === "/api/memory/" + M(1))).toHaveLength(2);
  });
});

describe("An old id in the URL (SIMP-D1-180)", () => {
  it("?id=%23471 asks the server for #471, encoded, and shows the entry by its text id, with no #", async () => {
    const { calls } = fakeBrain();
    window.history.replaceState(null, "", "/memory?id=%23471");
    render(<App />);
    const detail = await screen.findByTestId("memory-detail");
    expect(calls.map((c) => c.path)).toContain("/api/memory/%23471");
    expect(within(detail).getByText(M(2) + " · fact")).toBeTruthy();
    expect(detail.textContent).not.toContain("#");
    // the URL takes the stored id in the same history entry: the crumb names it, its row is highlighted
    await waitFor(() => expect(window.location.search).toBe("?id=" + M(2)));
    expect(screen.getByTestId("topbar-line").textContent).toBe('READY. LOAD "Memory/' + M(2) + '",8,1');
    expect((await screen.findByTestId("memory-row-" + M(2))).style.borderLeft).toContain("var(--accent)");
    expect(screen.getByTestId("memory-row-" + M(1)).style.borderLeft).not.toContain("var(--accent)");
  });

  it("an id in another letter case is shown, and highlighted, as the stored id", async () => {
    fakeBrain();
    window.history.replaceState(null, "", "/memory?id=" + M(1).toLowerCase());
    render(<App />);
    await waitFor(() => expect(window.location.search).toBe("?id=" + M(1)));
    expect(screen.getByTestId("topbar-line").textContent).toBe('READY. LOAD "Memory/' + M(1) + '",8,1');
    expect((await screen.findByTestId("memory-row-" + M(1))).style.borderLeft).toContain("var(--accent)");
  });
});

describe("The Archived view (DASH-D1-012)", () => {
  it("the toggle is ?view=archived in the URL; the list asks for archived=1 and shows each entry's date and reason", async () => {
    const { calls } = fakeBrain();
    window.history.replaceState(null, "", "/memory");
    render(<App />);
    await screen.findByTestId("memory-row-" + M(1));
    expect(screen.getByRole("tab", { name: "All entries" }).getAttribute("aria-selected")).toBe("true");
    const before = window.history.length;
    await act(async () => { fireEvent.click(screen.getByRole("tab", { name: "Archived" })); });
    expect(window.location.search).toBe("?view=archived");
    expect(window.history.length).toBe(before);              // a toggle swaps the entry, as the filters do
    expect(await screen.findByTestId("memory-row-" + M(6))).toBeTruthy();
    expect(screen.queryByTestId("memory-row-" + M(1))).toBeNull();
    expect(screen.getByTestId("retired-" + M(6)).textContent).toBe("Archived 2026-10-10 · out of date");
    expect(screen.getByText("1 archived entry")).toBeTruthy();             // one: "entry" (DASH-D1-012 F3)
    expect(calls.filter((c) => c.path.startsWith("/api/memory?")).map((c) => c.path).at(-1)).toBe("/api/memory?archived=1&limit=50&offset=0");
    expect(screen.getByRole("tab", { name: "Archived" }).getAttribute("aria-selected")).toBe("true");

    // opening an archived entry is a step; Back returns to the Archived view
    await act(async () => { fireEvent.click(screen.getByTestId("memory-row-" + M(6))); });
    expect(window.location.search).toBe("?view=archived&id=" + M(6));
    await screen.findByTestId("retired-detail");
    await act(async () => { goBack(); });
    await waitFor(() => expect(window.location.search).toBe("?view=archived"));
    expect(await screen.findByTestId("no-selection")).toBeTruthy();
    expect(screen.getByRole("tab", { name: "Archived" }).getAttribute("aria-selected")).toBe("true");

    await act(async () => { fireEvent.click(screen.getByRole("tab", { name: "All entries" })); });
    expect(window.location.search).toBe("");
    expect(await screen.findByTestId("memory-row-" + M(1))).toBeTruthy();
  });

  it("a reload on ?view=archived opens the Archived view", async () => {
    fakeBrain();
    window.history.replaceState(null, "", "/memory?view=archived&id=" + M(6));
    render(<App />);
    expect(await screen.findByTestId("memory-row-" + M(6))).toBeTruthy();
    expect(screen.getByRole("tab", { name: "Archived" }).getAttribute("aria-selected")).toBe("true");
  });

  it("Restore asks with an optional reason, sends it, and the entry leaves the Archived list with a toast", async () => {
    const { calls } = fakeBrain();
    window.history.replaceState(null, "", "/memory?view=archived&id=" + M(6));
    render(<App />);
    const detail = await screen.findByTestId("memory-detail");
    await screen.findByTestId("memory-row-" + M(6));
    fireEvent.click(within(detail).getByRole("button", { name: "Restore" }));
    expect(within(dialog() as HTMLElement).getByText("Restore memory " + M(6) + "?")).toBeTruthy();
    // 6 is importance 3: the line reads the server's judgment, not "recalled into Claude's sessions again"
    expect(within(dialog() as HTMLElement).getByText("It is active and searchable again. Recall does not bring it in on its own at importance 3 (the floor is 6).")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Reason"), { target: { value: "still true" } });
    await act(async () => { fireEvent.click(within(dialog() as HTMLElement).getByRole("button", { name: "Restore" })); });
    expect(writes(calls)).toEqual([{ method: "POST", path: "/api/memory/" + M(6) + "/restore", body: { reason: "still true" } }]);
    await waitFor(() => expect(screen.queryByTestId("memory-row-" + M(6))).toBeNull());
    expect((await screen.findByRole("status")).textContent).toContain(M(6) + " restored");
    await waitFor(() => expect(within(screen.getByTestId("memory-detail")).getByText("Active")).toBeTruthy());
  });
});

describe("A superseded entry (DASH-D1-012)", () => {
  it("shows neither button, and names the entry that replaced it", async () => {
    const { calls } = fakeBrain();
    window.history.replaceState(null, "", "/memory?id=" + M(3));
    render(<App />);
    const detail = await screen.findByTestId("memory-detail");
    expect(within(detail).getByText("Superseded")).toBeTruthy();
    expect(within(detail).queryByRole("button", { name: "Archive" })).toBeNull();
    expect(within(detail).queryByRole("button", { name: "Restore" })).toBeNull();
    expect(within(detail).getByTestId("replaced-by").textContent).toBe("Replaced by " + M(4) + ": archive that one instead");
    expect(within(detail).queryByTestId("retired-detail")).toBeNull();
    // its successor is active and has the Archive button
    await act(async () => { fireEvent.click(within(detail).getByTestId("chain-" + M(4))); });
    expect(await within(await screen.findByTestId("memory-detail")).findByRole("button", { name: "Archive" })).toBeTruthy();
    expect(writes(calls)).toEqual([]);
  });

  it("names restore, not archive, when the entry that replaced it is archived itself (DASH-D1-012 F2)", async () => {
    const { rows } = fakeBrain();
    rows.set(M(4), { ...(rows.get(M(4)) as MemoryEntryFull), is_active: 0, context: "retired 2026-10-12: gone" });
    window.history.replaceState(null, "", "/memory?id=" + M(3));
    render(<App />);
    const detail = await screen.findByTestId("memory-detail");
    await waitFor(() => expect(within(detail).getByTestId("replaced-by").textContent).toBe("Replaced by " + M(4) + ": restore that one instead"));
    // and 4 offers just that
    await act(async () => { fireEvent.click(within(detail).getByTestId("chain-" + M(4))); });
    expect(await within(await screen.findByTestId("memory-detail")).findByRole("button", { name: "Restore" })).toBeTruthy();
  });
});
