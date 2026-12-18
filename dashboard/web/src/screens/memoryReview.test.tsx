import { afterEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { App } from "../App";
import type { MemoryEntryFull, Overview, Project, ReviewItem } from "../api/types";
import { archiveLine, recallLine, restoreLine } from "./memoryModel";
import { CHANGE_REQUIRED, CORRECTION_REQUIRED, REVIEW_SORTS, WRONG_REASON } from "./memoryReview";

// Needs review and New memory (DASH-D1-034). The api module is the real one: every request goes through
// fetch to the stub below, a small fake brain that keeps the entries, the reviewed ids and the distiller
// candidates, so the request sent and what the screen shows after it are both checked.

interface Call { method: string; path: string; body: unknown }

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

const PROJECTS: Project[] = ["simplex_mind", "alpha", "beta"].map((name) => ({
  name, path: "/home/u/projects/" + name, prefix: name.toUpperCase().slice(0, 4), branch: name, active: name === "simplex_mind", checklists_enabled: true,
  path_exists: true, created_at: "2026-06-01T00:00:00Z", modified_at: "2026-10-16T12:00:00Z", dates_estimated: false,
}));
const OVERVIEW: Overview = { open: 0, awaiting_you: 0, pending_checklists: 0, memories_active: 3, per_project: [], resume_line: null, distill_pending: 2, sweep_pending: 0 };
const SESSION = "5e55107a-1111-2222-3333-444455556666";

/** The brain's text id of fixture entry n (SIMP-D1-180). */
const M = (n: number) => "SIMP-M-T9-" + String(n).padStart(3, "0");

function mem(n: number, over: Partial<MemoryEntryFull> = {}): MemoryEntryFull {
  return { id: M(n), type: "fact", importance: 6, scope: "simplex_mind", content: "Memory " + n, tags: [], created_at: "2026-10-16 10:00:00",
    superseded_by: null, ticket_ids: [], source: "session", confidence: null, updated_at: null, is_active: 1, expires_at: null, context: null, ...over };
}

const daysAgo = (n: number) => {
  const d = new Date(Date.now() - n * 86400000);
  return d.toISOString().slice(0, 19).replace("T", " ");
};

/** The fake server's recall judgment (the real one reads memory_recall's constants; these are its values today). */
const LIMITS = { min_importance: 6, event_max_age_days: 14 };
const judge = (importance: number, type: string, decided: string) => ({
  recall: importance < LIMITS.min_importance ? "below_importance" as const
    : type === "event" && decided < daysAgo(LIMITS.event_max_age_days) ? "old_event" as const : "eligible" as const,
  recall_limits: LIMITS,
});

/**
 * 1 a you fact from a distiller session (importance 9, written 40 days ago), 2 an alpha decision
 * (imp 4, today), 3 the user's own (never in review), 4 a beta event (imp 7, 3 days ago); two
 * candidates, c0ffee01 (alpha, imp 8) and c0ffee02 (you, imp 2).
 */
function fakeBrain(limits: typeof LIMITS | null = LIMITS) {
  const rows = new Map<string, MemoryEntryFull>([
    [M(1), mem(1, { importance: 9, scope: "you", created_at: daysAgo(40), source: "inferred", context: "distilled from session " + SESSION + " (branch alpha)", content: "You fact about recall" })],
    [M(2), mem(2, { importance: 4, type: "decision", scope: "alpha", created_at: daysAgo(0), content: "Alpha decision about the board" })],
    [M(3), mem(3, { importance: 8, source: "user", content: "The user's own preference" })],
    [M(4), mem(4, { importance: 7, type: "event", scope: "beta", created_at: daysAgo(3), content: "Beta deploy event" })],
  ]);
  const reviewed = new Set<string>();
  let candidates: ReviewItem[] = [
    { kind: "candidate", id: "c0ffee01", type: "insight", importance: 8, scope: "alpha", content: "Candidate about alpha releases", written_at: new Date(Date.now() - 86400000).toISOString().slice(0, 19) + "Z",
      session_id: "aaaabbbb-cccc-dddd-eeee-ffff00001111", source: "distiller", tags: ["release"], ticket_ids: [], branch: "alpha", dup_hint: M(2) + " (70% overlap): Alpha decision",
      ...judge(8, "insight", daysAgo(1)) },
    { kind: "candidate", id: "c0ffee02", type: "fact", importance: 2, scope: "you", content: "Candidate about screenshots", written_at: new Date(Date.now() - 20 * 86400000).toISOString().slice(0, 19) + "Z",
      session_id: "aaaabbbb-cccc-dddd-eeee-ffff00002222", source: "distiller", tags: [], ticket_ids: [], branch: null, dup_hint: null,
      ...judge(2, "fact", daysAgo(20)) },
  ];
  let next = 10;
  const needs = (e: MemoryEntryFull) => e.is_active === 1 && e.source !== "user" && !reviewed.has(e.id);
  const session = (e: MemoryEntryFull) => /distilled from session (\S+)/.exec(String(e.context ?? ""))?.[1] ?? null;
  const item = (e: MemoryEntryFull): ReviewItem => ({ kind: "memory", id: e.id, type: e.type, importance: e.importance, scope: e.scope, content: e.content,
    written_at: e.created_at.replace(" ", "T") + "Z", session_id: session(e), source: e.source, tags: e.tags, ticket_ids: e.ticket_ids,
    ...judge(e.importance, e.type, e.created_at) });
  const calls: Call[] = [];
  let refuse: string | null = null;
  vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const body = init?.body === undefined ? undefined : JSON.parse(String(init.body));
    calls.push({ method, path, body });
    if (path === "/api/health") return json({ ok: true, version: "0.1.0", brain_root: "/b", brain_found: true });
    if (path === "/api/projects") return json(PROJECTS);
    if (path === "/api/overview") return json(OVERVIEW);
    if (path === "/api/memory/review") {
      const memories = [...rows.values()].filter(needs).map(item);
      return json({ items: [...memories, ...candidates], memories: memories.length, candidates: candidates.length, candidates_error: null, recall_limits: limits });
    }
    if (path.startsWith("/api/memory?")) {
      const list = [...rows.values()].filter((e) => e.is_active === 1).map((e) => ({ ...e, needs_review: needs(e) }));
      return json({ entries: list, total: list.length });
    }
    if (path === "/api/memory" && method === "POST") {
      if (refuse) return json({ error: refuse }, 409);
      const b = body as { content: string; type: MemoryEntryFull["type"]; scope: string; importance: number };
      const e = mem(next++, { content: b.content, type: b.type, scope: b.scope, importance: b.importance, source: "user" });
      rows.set(e.id, e);
      return json({ entry: e }, 201);
    }
    const mark = /^\/api\/memory\/([^/?]+)\/reviewed$/.exec(path);
    if (mark) {
      const id = decodeURIComponent(mark[1] ?? "");
      if (method === "POST") reviewed.add(id);
      else reviewed.delete(id);
      return json({ id, reviewed: method === "POST" });
    }
    const correct = /^\/api\/memory\/([^/?]+)\/correct$/.exec(path);
    if (correct) {
      if (refuse) return json({ error: refuse }, 409);
      const old = rows.get(decodeURIComponent(correct[1] ?? "")) as MemoryEntryFull;
      const e = mem(next++, { content: (body as { content: string }).content, type: old.type, scope: old.scope, importance: old.importance, source: "user" });
      rows.set(old.id, { ...old, is_active: 0, superseded_by: e.id });
      rows.set(e.id, e);
      return json({ entry: e, superseded: old.id });
    }
    const retire = /^\/api\/memory\/([^/?]+)\/retire$/.exec(path);
    if (retire) {
      const e = rows.get(decodeURIComponent(retire[1] ?? "")) as MemoryEntryFull;
      rows.set(e.id, { ...e, is_active: 0, context: "retired 2026-10-17: " + (body as { reason?: string }).reason });
      return json({ entry: rows.get(e.id) });
    }
    const cand = /^\/api\/memory\/candidates\/(\w+)\/(approve|reject)$/.exec(path);
    if (cand && method === "POST") {
      const c = candidates.find((x) => x.id === cand[1]);
      if (!c) return json({ error: "memory candidate " + cand[1] + " is not pending" }, 404);
      if (refuse) return json({ error: refuse }, 409);
      candidates = candidates.filter((x) => x !== c);
      if (cand[2] === "reject") return json({ id: c.id });
      const e = mem(next++, { content: c.content, type: c.type, scope: c.scope, importance: c.importance, source: "inferred" });
      rows.set(e.id, e);
      reviewed.add(e.id);
      return json({ id: c.id, memory_id: e.id });
    }
    const one = /^\/api\/memory\/([^/?]+)$/.exec(path);
    if (one) {
      const e = rows.get(decodeURIComponent(one[1] ?? ""));
      if (!e) return json({ error: "not found" }, 404);
      return json({ entry: { ...e, needs_review: needs(e), session_id: session(e), ...judge(e.importance, e.type, e.created_at) }, predecessors: [], successors: [], tree_paths: [] });
    }
    return json({ error: "not found" }, 404);
  }));
  return { calls, rows, reviewed, setRefuse: (text: string | null) => { refuse = text; } };
}

const writes = (calls: Call[]) => calls.filter((c) => c.method !== "GET").map((c) => ({ method: c.method, path: c.path, body: c.body }));
const reviewRows = () => screen.queryAllByTestId(/^review-row-/).map((n) => (n.getAttribute("data-testid") as string).slice("review-row-".length));
const dialog = () => screen.getByRole("dialog");

async function openReview(url = "/memory?view=review") {
  const brain = fakeBrain();
  window.history.replaceState(null, "", url);
  render(<App />);
  await waitFor(() => expect(screen.queryAllByRole("tab").some((t) => /^Needs review\d/.test(t.textContent ?? ""))).toBe(true));
  return brain;
}

function cleanupAll() {
  cleanup();
  vi.unstubAllGlobals();
}

afterEach(() => {
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

describe("Memory tabs (DASH-D1-034)", () => {
  it("All entries, Needs review with its count, Archived; the REVIEW badge on unreviewed rows only", async () => {
    fakeBrain();
    window.history.replaceState(null, "", "/memory");
    render(<App />);
    await screen.findByTestId("memory-row-" + M(1));
    await waitFor(() => expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual(["All entries", "Needs review5", "Archived"]));
    expect(screen.getByRole("tab", { name: "All entries" }).getAttribute("aria-selected")).toBe("true");
    expect(screen.getByTestId("review-badge-" + M(1)).textContent).toBe("Review");
    expect(screen.getByTestId("review-badge-" + M(2))).toBeTruthy();
    expect(screen.queryByTestId("review-badge-" + M(3))).toBeNull();   // the user's own
    await act(async () => { fireEvent.click(screen.getByRole("tab", { name: "Needs review5" })); });
    expect(window.location.search).toBe("?view=review");
    await waitFor(() => expect(reviewRows()).toEqual([M(2), "c-c0ffee01", M(4), "c-c0ffee02", M(1)]));
    expect(screen.queryByTestId("memory-list")).toBeNull();
    expect(screen.queryByRole("combobox", { name: "Scope" })).toBeNull();   // the scope is a chip group here
    expect(screen.getByRole("group", { name: "Scope" })).toBeTruthy();
    await act(async () => { fireEvent.click(screen.getByRole("tab", { name: "All entries" })); });
    expect(window.location.search).toBe("");
  });
});

describe("Needs review list (DASH-D1-034)", () => {
  it("sorts by date written, newest first by default, and by importance; both in the URL under r.", async () => {
    await openReview();
    expect(REVIEW_SORTS.map((o) => o.label)).toEqual(["Date written", "Importance"]);
    expect((screen.getByLabelText("Sort") as HTMLSelectElement).value).toBe("written");
    expect(reviewRows()).toEqual([M(2), "c-c0ffee01", M(4), "c-c0ffee02", M(1)]);
    await act(async () => { fireEvent.click(screen.getByTestId("r.sort-dir")); });
    expect(window.location.search).toBe("?view=review&r.dir=asc");
    expect(reviewRows()).toEqual([M(1), "c-c0ffee02", M(4), "c-c0ffee01", M(2)]);
    await act(async () => { fireEvent.change(screen.getByLabelText("Sort"), { target: { value: "importance" } }); });
    expect(window.location.search).toBe("?view=review&r.sort=importance");
    expect(reviewRows()).toEqual([M(1), "c-c0ffee01", M(4), M(2), "c-c0ffee02"]);
    await act(async () => { fireEvent.click(screen.getByTestId("r.sort-dir")); });
    expect(reviewRows()).toEqual(["c-c0ffee02", M(2), M(4), "c-c0ffee01", M(1)]);
  });

  it("the chips filter by source, type, scope, importance band and date written, OR within a group, AND across, kept in the URL", async () => {
    await openReview();
    const add = (name: string) => act(async () => { fireEvent.click(screen.getByRole("button", { name: "Add " + name })); });
    await add("Source Distiller candidate");
    expect(window.location.search).toBe("?view=review&r.source=candidate");
    expect(reviewRows()).toEqual(["c-c0ffee01", "c-c0ffee02"]);
    await add("Source Memory");
    expect(reviewRows()).toEqual([M(2), "c-c0ffee01", M(4), "c-c0ffee02", M(1)]);
    await add("Scope alpha");
    expect(reviewRows()).toEqual([M(2), "c-c0ffee01"]);
    await add("Importance 7-8");
    expect(reviewRows()).toEqual(["c-c0ffee01"]);
    expect(window.location.search).toBe("?view=review&r.source=memory,candidate&r.scope=alpha&r.imp=7-8");
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Remove Importance 7-8" })); });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Remove Scope alpha" })); });
    await add("Date written Last 7 days");
    expect(reviewRows()).toEqual([M(2), "c-c0ffee01", M(4)]);
    await add("Type event");
    expect(reviewRows()).toEqual([M(4)]);
    // the chips count the whole list
    expect(screen.getByRole("button", { name: "Add Scope beta" }).textContent).toBe("+ beta · 1");
    expect(screen.getByRole("button", { name: "Add Date written Older" }).textContent).toBe("+ Older · 1");
  });

  it("the search box filters the list by text", async () => {
    await openReview("/memory?view=review&q=candidate");
    await waitFor(() => expect(reviewRows()).toEqual(["c-c0ffee01", "c-c0ffee02"]));
  });

  it("the Scope chips are you and the scopes the list holds; a chosen scope with no item left stays, to be taken off", async () => {
    await openReview();
    const scopes = () => [...screen.getByTestId("filter-r.scope").querySelectorAll("button, .spx-tag")].map((n) => n.textContent);
    expect(scopes()).toEqual(["+ you · 2", "+ alpha · 2", "+ beta · 1"]);   // no chip for a project with nothing to review
    cleanupAll();
    await openReview("/memory?view=review&r.scope=zeta");
    expect(screen.getByTestId("filter-r.scope").textContent).toContain("zeta");
    expect(screen.getByRole("button", { name: "Remove Scope zeta" })).toBeTruthy();
    expect(screen.getByTestId("empty").textContent).toBe("Nothing matches");
  });

  it("a reload with the chips and sort in the URL shows the same list", async () => {
    await openReview("/memory?view=review&r.type=fact,insight&r.sort=importance&r.dir=asc");
    expect(reviewRows()).toEqual(["c-c0ffee02", "c-c0ffee01", M(1)]);
  });
});

describe("The warn box (DASH-D1-034)", () => {
  it("names the session it was saved in, linked to the Sessions page, and the scope recall may bring it into", async () => {
    await openReview("/memory?view=review&id=" + M(1));
    const box = await screen.findByTestId("review-box");
    expect(within(box).getByTestId("review-line").textContent).toBe("The agent saved this in 5e55107a. Recall may bring it into any session when a prompt matches it, after the session's project's own memories. Is it right?");
    const link = within(box).getByTestId("review-session");
    expect(link.getAttribute("href")).toBe("/sessions?id=" + SESSION);
    expect(link.getAttribute("title")).toBe(SESSION);
    await act(async () => { fireEvent.click(link); });
    expect(window.location.pathname + window.location.search).toBe("/sessions?id=" + SESSION);
  });

  it("says 'a session' when the brain recorded none; an entry below recall's floor says recall does not bring it in", async () => {
    await openReview("/memory?view=review&id=" + M(2));
    const box = await screen.findByTestId("review-box");
    expect(within(box).getByTestId("review-line").textContent).toBe("The agent saved this in a session. Recall does not bring it in on its own at importance 4 (the floor is 6); it stays searchable. Is it right?");
    expect(within(box).queryByTestId("review-session")).toBeNull();
    expect(within(box).getAllByRole("button").map((b) => b.textContent)).toEqual(["Correct", "Fix it", "Wrong"]);
  });

  it("names a project scope when recall may bring the entry in", async () => {
    await openReview("/memory?view=review&id=" + M(4));
    const box = await screen.findByTestId("review-box");
    expect(within(box).getByTestId("review-line").textContent).toBe("The agent saved this in a session. Recall may bring it into beta sessions when a prompt matches it; elsewhere only if a prompt names beta or matches very strongly. Is it right?");
  });

  it("says recall stops showing an event older than its limit", async () => {
    const brain = await openReview();
    brain.rows.set(M(4), { ...(brain.rows.get(M(4)) as MemoryEntryFull), created_at: daysAgo(30) });
    await act(async () => { fireEvent.click(screen.getByTestId("review-row-" + M(4))); });
    const box = await screen.findByTestId("review-box");
    expect(within(box).getByTestId("review-line").textContent).toBe("The agent saved this in a session. Recall stops showing events after 14 days, and this one is older; it stays searchable. Is it right?");
  });

  it("is not shown for the user's own entry", async () => {
    fakeBrain();
    window.history.replaceState(null, "", "/memory?id=" + M(3));
    render(<App />);
    await screen.findByTestId("memory-detail");
    expect(screen.queryByTestId("review-box")).toBeNull();
  });
});

describe("Correct, Fix it, Wrong (DASH-D1-034)", () => {
  it("Correct marks it reviewed: it leaves the list and the box goes; Undo on the toast takes the mark back", async () => {
    const { calls } = await openReview("/memory?view=review&id=" + M(2));
    const box = await screen.findByTestId("review-box");
    await act(async () => { fireEvent.click(within(box).getByRole("button", { name: "Correct" })); });
    expect(writes(calls)).toEqual([{ method: "POST", path: "/api/memory/" + M(2) + "/reviewed", body: {} }]);
    await waitFor(() => expect(reviewRows()).toEqual(["c-c0ffee01", M(4), "c-c0ffee02", M(1)]));
    await waitFor(() => expect(screen.queryByTestId("review-box")).toBeNull());
    expect(screen.getByRole("tab", { name: "Needs review4" })).toBeTruthy();
    const toast = await screen.findByRole("status");
    expect(toast.textContent).toContain(M(2) + " marked correct");
    await act(async () => { fireEvent.click(within(toast).getByRole("button", { name: "Undo" })); });
    expect(writes(calls).at(-1)).toEqual({ method: "DELETE", path: "/api/memory/" + M(2) + "/reviewed", body: undefined });
    await waitFor(() => expect(reviewRows()).toContain(M(2)));
    await screen.findByTestId("review-box");
  });

  it("Fix it opens the inline editor with the text; Save correction sends it; a refusal stays in the editor; a correction opens the new entry", async () => {
    const brain = await openReview("/memory?view=review&id=" + M(4));
    await act(async () => { fireEvent.click(within(await screen.findByTestId("review-box")).getByRole("button", { name: "Fix it" })); });
    const editor = screen.getByTestId("fix-editor");
    expect(screen.queryByTestId("review-box")).toBeNull();
    expect(screen.queryByTestId("memory-content")).toBeNull();
    const area = within(editor).getByLabelText("Correction") as HTMLTextAreaElement;
    expect(area.value).toBe("Beta deploy event");
    expect(area.style.fontFamily).toBe("var(--font-mono)");
    brain.setRefuse("Duplicate content already exists: " + M(3));
    fireEvent.change(area, { target: { value: "Beta deploy event, on Thursdays" } });
    await act(async () => { fireEvent.click(within(editor).getByRole("button", { name: "Save correction" })); });
    expect(writes(brain.calls)).toEqual([{ method: "POST", path: "/api/memory/" + M(4) + "/correct", body: { content: "Beta deploy event, on Thursdays" } }]);
    expect((await screen.findByTestId("fix-refusal")).textContent).toBe("Duplicate content already exists: " + M(3));
    expect((screen.getByLabelText("Correction") as HTMLTextAreaElement).value).toBe("Beta deploy event, on Thursdays");
    brain.setRefuse(null);
    await act(async () => { fireEvent.click(within(screen.getByTestId("fix-editor")).getByRole("button", { name: "Save correction" })); });
    await waitFor(() => expect(window.location.search).toBe("?view=review&id=" + M(10)));
    expect((await screen.findByRole("status")).textContent).toContain(M(4) + " corrected: now " + M(10));
    await waitFor(() => expect(screen.getByTestId("memory-content").textContent).toBe("Beta deploy event, on Thursdays"));
    expect(screen.queryByTestId("review-box")).toBeNull();
    await waitFor(() => expect(reviewRows()).not.toContain(M(4)));
  });

  it("Save correction with the text unchanged or empty sends nothing, says what it needs under the starred box and focuses it; changing it removes the line (R-D45)", async () => {
    const { calls } = await openReview("/memory?view=review&id=" + M(4));
    await act(async () => { fireEvent.click(within(await screen.findByTestId("review-box")).getByRole("button", { name: "Fix it" })); });
    const editor = screen.getByTestId("fix-editor");
    const area = within(editor).getByLabelText("Correction") as HTMLTextAreaElement;
    expect(area.getAttribute("aria-required")).toBe("true");
    expect(within(editor).getByTestId("required-mark").textContent).toBe("*(required)");
    const save = within(editor).getByRole("button", { name: "Save correction" }) as HTMLButtonElement;
    expect(save.disabled).toBe(false);
    expect(within(editor).queryByTestId("fix-required")).toBeNull();
    // the text as it is, only spaces added: nothing to correct
    fireEvent.change(area, { target: { value: "  Beta deploy event " } });
    save.focus();
    await act(async () => { fireEvent.click(save); });
    expect(within(editor).getByTestId("fix-required").textContent).toBe(CHANGE_REQUIRED);
    expect(CHANGE_REQUIRED).toBe("Required: change the text");
    expect(document.activeElement).toBe(area);
    fireEvent.change(area, { target: { value: "" } });
    expect(within(editor).getByTestId("fix-required").textContent).toBe(CORRECTION_REQUIRED);   // still asked: now for a text
    save.focus();
    await act(async () => { fireEvent.click(save); });
    expect(within(editor).getByTestId("fix-required").textContent).toBe(CORRECTION_REQUIRED);
    expect(CORRECTION_REQUIRED).toBe("Required: write the correction");
    expect(document.activeElement).toBe(area);
    expect(writes(calls)).toEqual([]);
    fireEvent.change(area, { target: { value: "Beta deploy event, weekly" } });
    expect(within(editor).queryByTestId("fix-required")).toBeNull();
    // emptied again after it was filled: no line until Save is pressed again
    fireEvent.change(area, { target: { value: "" } });
    expect(within(editor).queryByTestId("fix-required")).toBeNull();
  });

  it("Cancel leaves the editor without a write", async () => {
    const { calls } = await openReview("/memory?view=review&id=" + M(4));
    await act(async () => { fireEvent.click(within(await screen.findByTestId("review-box")).getByRole("button", { name: "Fix it" })); });
    fireEvent.click(within(screen.getByTestId("fix-editor")).getByRole("button", { name: "Cancel" }));
    expect(screen.getByTestId("review-box")).toBeTruthy();
    expect(writes(calls)).toEqual([]);
  });

  it("Wrong is Archive with its reason dialog; no reason given archives with the Wrong reason", async () => {
    const { calls } = await openReview("/memory?view=review&id=" + M(4));
    await act(async () => { fireEvent.click(within(await screen.findByTestId("review-box")).getByRole("button", { name: "Wrong" })); });
    expect(within(dialog()).getByText("Archive memory " + M(4) + "?")).toBeTruthy();
    await act(async () => { fireEvent.click(within(dialog()).getByRole("button", { name: "Archive" })); });
    expect(writes(calls)).toEqual([{ method: "POST", path: "/api/memory/" + M(4) + "/retire", body: { reason: WRONG_REASON } }]);
    await waitFor(() => expect(reviewRows()).not.toContain(M(4)));
    expect((await screen.findByRole("status")).textContent).toContain(M(4) + " archived");
  });

  it("Wrong sends the reason the user typed", async () => {
    const { calls } = await openReview("/memory?view=review&id=" + M(2));
    await act(async () => { fireEvent.click(within(await screen.findByTestId("review-box")).getByRole("button", { name: "Wrong" })); });
    fireEvent.change(screen.getByLabelText("Reason"), { target: { value: "never decided" } });
    await act(async () => { fireEvent.click(within(dialog()).getByRole("button", { name: "Archive" })); });
    expect(writes(calls)).toEqual([{ method: "POST", path: "/api/memory/" + M(2) + "/retire", body: { reason: "never decided" } }]);
  });
});

describe("A distiller candidate (DASH-D1-034)", () => {
  it("opens as a candidate: the box says proposed, the text, the near-duplicate hint; Approve sends approve and opens the new entry", async () => {
    const { calls } = await openReview();
    await act(async () => { fireEvent.click(screen.getByTestId("review-row-c-c0ffee01")); });
    expect(window.location.search).toBe("?view=review&id=c-c0ffee01");
    const card = screen.getByTestId("candidate-detail");
    expect(within(card).getByTestId("review-line").textContent).toBe("The agent proposed this in aaaabbbb. Approved, recall may bring it into alpha sessions when a prompt matches it; elsewhere only if a prompt names alpha or matches very strongly. Is it right?");
    expect(within(card).getByTestId("candidate-content").textContent).toBe("Candidate about alpha releases");
    expect(within(card).getByTestId("candidate-dup").textContent).toBe("Near-duplicate of " + M(2) + " (70% overlap): Alpha decision");
    expect(within(card).getAllByRole("button").map((b) => b.textContent)).toEqual(["Approve", "Reject"]);
    expect(writes(calls)).toEqual([]);
    await act(async () => { fireEvent.click(within(card).getByRole("button", { name: "Approve" })); });
    expect(writes(calls)).toEqual([{ method: "POST", path: "/api/memory/candidates/c0ffee01/approve", body: {} }]);
    await waitFor(() => expect(window.location.search).toBe("?view=review&id=" + M(10)));
    expect((await screen.findByRole("status")).textContent).toContain("Candidate c0ffee01 approved as " + M(10));
    await waitFor(() => expect(reviewRows()).not.toContain("c-c0ffee01"));
    expect(reviewRows()).not.toContain(M(10));   // approved: the dashboard marks it reviewed
    expect((await screen.findByTestId("memory-content")).textContent).toBe("Candidate about alpha releases");
  });

  it("a candidate below recall's floor says so in its box", async () => {
    await openReview();
    await act(async () => { fireEvent.click(screen.getByTestId("review-row-c-c0ffee02")); });
    const card = screen.getByTestId("candidate-detail");
    expect(within(card).getByTestId("review-line").textContent).toBe("The agent proposed this in aaaabbbb. Approved, recall does not bring it in on its own at importance 2 (the floor is 6); it stays searchable. Is it right?");
  });

  it("Reject sends reject, closes the item and the candidate leaves the list", async () => {
    const { calls } = await openReview();
    await act(async () => { fireEvent.click(screen.getByTestId("review-row-c-c0ffee02")); });
    await act(async () => { fireEvent.click(within(screen.getByTestId("candidate-detail")).getByRole("button", { name: "Reject" })); });
    expect(writes(calls)).toEqual([{ method: "POST", path: "/api/memory/candidates/c0ffee02/reject", body: {} }]);
    await waitFor(() => expect(window.location.search).toBe("?view=review"));
    await waitFor(() => expect(reviewRows()).not.toContain("c-c0ffee02"));
    expect((await screen.findByRole("status")).textContent).toContain("Candidate c0ffee02 rejected");
  });

  it("a refused approval is a danger toast with the brain's text, and the candidate stays", async () => {
    const brain = await openReview("/memory?view=review&id=c-c0ffee01");
    brain.setRefuse("ERROR: c0ffee01: Duplicate content already exists");
    await act(async () => { fireEvent.click(within(await screen.findByTestId("candidate-detail")).getByRole("button", { name: "Approve" })); });
    expect((await screen.findByRole("status")).textContent).toContain("ERROR: c0ffee01: Duplicate content already exists");
    expect(window.location.search).toBe("?view=review&id=c-c0ffee01");
    expect(reviewRows()).toContain("c-c0ffee01");
  });

  it("an approval the brain refuses for its date (SIMP-D1-106) shows the brain's own text", async () => {
    const brain = await openReview("/memory?view=review&id=c-c0ffee01");
    const refusal = "ERROR: c0ffee01: Invalid authored_at: unrecognised date '2026-10-17T16:09:01.219Z' — use YYYY-MM-DD or YYYY-MM-DD HH:MM:SS";
    brain.setRefuse(refusal);
    await act(async () => { fireEvent.click(within(await screen.findByTestId("candidate-detail")).getByRole("button", { name: "Approve" })); });
    expect((await screen.findByRole("status")).textContent).toContain(refusal);
    expect(reviewRows()).toContain("c-c0ffee01");
  });

  it("a candidate no longer pending says so", async () => {
    await openReview("/memory?view=review&id=c-deadbeef");
    expect((await screen.findByTestId("candidate-gone")).textContent).toBe("Candidate deadbeef is no longer pending");
  });
});

describe("New memory (DASH-D1-034)", () => {
  it("has the brain's seven types, you and every project (simplex_mind among them) as the scope, importance 6 by default, the text; no pin switch", async () => {
    fakeBrain();
    window.history.replaceState(null, "", "/memory?scope=beta");
    render(<App />);
    await screen.findByTestId("memory-row-" + M(1));
    fireEvent.click(screen.getByRole("button", { name: "New memory" }));
    const d = dialog();
    expect(within(d).getByText("New memory")).toBeTruthy();
    expect(within(d).getAllByRole("radio").map((r) => (r as HTMLInputElement).value)).toEqual(["fact", "preference", "event", "insight", "task", "relationship", "decision"]);
    expect((within(d).getByRole("radio", { name: "fact" }) as HTMLInputElement).checked).toBe(true);
    const scope = within(d).getByLabelText("Scope") as HTMLSelectElement;
    expect([...scope.options].map((o) => o.value)).toEqual(["you", "simplex_mind", "alpha", "beta"]);   // SIMP-D1-180: no global
    expect(scope.value).toBe("beta");   // the list's scope
    expect((within(d).getByLabelText("Importance") as HTMLSelectElement).value).toBe("6");
    expect(within(d).getByText("Recall may bring in entries of 6 or more by itself.")).toBeTruthy();
    expect(within(d).queryByRole("checkbox")).toBeNull();
    expect(within(d).queryByText(/pin/i)).toBeNull();
    expect((within(d).getByRole("button", { name: "Write entry" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("from the list filtered to simplex_mind, starts at simplex_mind and sends it: the brain's own scope (SIMP-D1-180)", async () => {
    const brain = fakeBrain();
    window.history.replaceState(null, "", "/memory?scope=simplex_mind");
    render(<App />);
    await screen.findByTestId("memory-row-" + M(1));
    fireEvent.click(screen.getByRole("button", { name: "New memory" }));
    const d = dialog();
    const scope = within(d).getByLabelText("Scope") as HTMLSelectElement;
    expect(scope.value).toBe("simplex_mind");
    expect([...scope.options].map((o) => o.value)).not.toContain("global");
    fireEvent.change(within(d).getByLabelText("Memory"), { target: { value: "The brain keeps its hooks in one file" } });
    await act(async () => { fireEvent.click(within(d).getByRole("button", { name: "Write entry" })); });
    expect(writes(brain.calls)).toEqual([{ method: "POST", path: "/api/memory", body: { content: "The brain keeps its hooks in one file", type: "fact", scope: "simplex_mind", importance: 6 } }]);
  });

  it("from an old ?scope=global link, starts at simplex_mind and sends it, never global (the server refuses global on a write)", async () => {
    const brain = fakeBrain();
    window.history.replaceState(null, "", "/memory?scope=global");
    render(<App />);
    await screen.findByTestId("memory-row-" + M(1));
    fireEvent.click(screen.getByRole("button", { name: "New memory" }));
    const d = dialog();
    expect((within(d).getByLabelText("Scope") as HTMLSelectElement).value).toBe("simplex_mind");
    fireEvent.change(within(d).getByLabelText("Memory"), { target: { value: "An old link opened this list" } });
    await act(async () => { fireEvent.click(within(d).getByRole("button", { name: "Write entry" })); });
    expect(writes(brain.calls)).toEqual([{ method: "POST", path: "/api/memory", body: { content: "An old link opened this list", type: "fact", scope: "simplex_mind", importance: 6 } }]);
  });

  it("Write entry sends type, scope, importance and the text; a refusal stays in the dialog; a write opens the entry", async () => {
    const brain = fakeBrain();
    window.history.replaceState(null, "", "/memory");
    render(<App />);
    await screen.findByTestId("memory-row-" + M(1));
    fireEvent.click(screen.getByRole("button", { name: "New memory" }));
    const d = dialog();
    fireEvent.click(within(d).getByRole("radio", { name: "decision" }));
    fireEvent.change(within(d).getByLabelText("Scope"), { target: { value: "alpha" } });
    fireEvent.change(within(d).getByLabelText("Importance"), { target: { value: "8" } });
    fireEvent.change(within(d).getByLabelText("Memory"), { target: { value: "Alpha ships on Fridays" } });
    brain.setRefuse("Refused: near-duplicate of " + M(2) + " (90% of this entry's words are already in it, scope alpha)");
    await act(async () => { fireEvent.click(within(d).getByRole("button", { name: "Write entry" })); });
    expect(writes(brain.calls)).toEqual([{ method: "POST", path: "/api/memory", body: { content: "Alpha ships on Fridays", type: "decision", scope: "alpha", importance: 8 } }]);
    expect((await within(dialog()).findByTestId("new-memory-refusal")).textContent).toContain("Refused: near-duplicate of " + M(2));
    expect((within(dialog()).getByLabelText("Memory") as HTMLTextAreaElement).value).toBe("Alpha ships on Fridays");
    brain.setRefuse(null);
    fireEvent.change(within(dialog()).getByLabelText("Memory"), { target: { value: "Alpha ships on Fridays after the review" } });
    await act(async () => { fireEvent.click(within(dialog()).getByRole("button", { name: "Write entry" })); });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(window.location.search).toBe("?id=" + M(10));
    expect((await screen.findByRole("status")).textContent).toContain(M(10) + " written to memory");
    expect((await screen.findByTestId("memory-content")).textContent).toBe("Alpha ships on Fridays after the review");
    expect(screen.queryByTestId("review-box")).toBeNull();
  });

  it("takes recall's floor from the server: its hint, its default and what is sent", async () => {
    const brain = fakeBrain({ min_importance: 8, event_max_age_days: 14 });
    window.history.replaceState(null, "", "/memory");
    render(<App />);
    await screen.findByTestId("memory-row-" + M(1));
    await waitFor(() => expect(screen.getByRole("tab", { name: /^Needs review/ }).textContent).toMatch(/\d/));
    fireEvent.click(screen.getByRole("button", { name: "New memory" }));
    const d = dialog();
    expect(within(d).getByText("Recall may bring in entries of 8 or more by itself.")).toBeTruthy();
    expect((within(d).getByLabelText("Importance") as HTMLSelectElement).value).toBe("8");
    fireEvent.change(within(d).getByLabelText("Memory"), { target: { value: "Gamma exports at three" } });
    await act(async () => { fireEvent.click(within(d).getByRole("button", { name: "Write entry" })); });
    expect(writes(brain.calls)).toEqual([{ method: "POST", path: "/api/memory", body: { content: "Gamma exports at three", type: "fact", scope: "simplex_mind", importance: 8 } }]);
  });

  it("with no floor from the server it names none, shows no importance and sends none, so the server takes the brain's", async () => {
    const brain = fakeBrain(null);
    window.history.replaceState(null, "", "/memory");
    render(<App />);
    await screen.findByTestId("memory-row-" + M(1));
    fireEvent.click(screen.getByRole("button", { name: "New memory" }));
    const d = dialog();
    expect(within(d).getByText("Recall may bring in entries at or above its importance floor by itself.")).toBeTruthy();
    const imp = within(d).getByLabelText("Importance") as HTMLSelectElement;
    expect(imp.value).toBe("");
    expect(imp.options[0]?.textContent).toBe("—");
    fireEvent.change(within(d).getByLabelText("Memory"), { target: { value: "Gamma exports at three" } });
    await act(async () => { fireEvent.click(within(d).getByRole("button", { name: "Write entry" })); });
    expect(writes(brain.calls)).toEqual([{ method: "POST", path: "/api/memory", body: { content: "Gamma exports at three", type: "fact", scope: "simplex_mind" } }]);
  });

  it("Cancel writes nothing", async () => {
    const { calls } = fakeBrain();
    window.history.replaceState(null, "", "/memory");
    render(<App />);
    await screen.findByTestId("memory-row-" + M(1));
    fireEvent.click(screen.getByRole("button", { name: "New memory" }));
    fireEvent.change(within(dialog()).getByLabelText("Memory"), { target: { value: "x" } });
    fireEvent.click(within(dialog()).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(writes(calls)).toEqual([]);
  });
});

describe("The recall wording (DASH-D1-034, ruling memory #409)", () => {
  const limits = { min_importance: 6, event_max_age_days: 14 };
  it("the warn box sentence, one per state, with the numbers the server sent", () => {
    expect(recallLine({ recall: "eligible", recall_limits: limits, importance: 7, scope: "you" })).toBe("Recall may bring it into any session when a prompt matches it, after the session's project's own memories.");
    expect(recallLine({ recall: "eligible", recall_limits: limits, importance: 7, scope: "alpha" }, true)).toBe("Approved, recall may bring it into alpha sessions when a prompt matches it; elsewhere only if a prompt names alpha or matches very strongly.");
    // SIMP-D1-180: a project's entry reaches other projects only when named or matched very strongly
    expect(recallLine({ recall: "eligible", recall_limits: limits, importance: 7, scope: "simplex_mind" })).toBe("Recall may bring it into simplex_mind sessions when a prompt matches it; elsewhere only if a prompt names simplex_mind or matches very strongly.");
    expect(recallLine({ recall: "below_importance", recall_limits: { min_importance: 8, event_max_age_days: 14 }, importance: 7, scope: "alpha" }))
      .toBe("Recall does not bring it in on its own at importance 7 (the floor is 8); it stays searchable.");
    expect(recallLine({ recall: "old_event", recall_limits: { min_importance: 6, event_max_age_days: 30 }, importance: 9, scope: "alpha" }))
      .toBe("Recall stops showing events after 30 days, and this one is older; it stays searchable.");
    expect(recallLine({ importance: 7, scope: "alpha" })).toBe("");
  });

  it("the Archive line, one per state: only an entry recall may bring in stops being recalled", () => {
    const kept = " Nothing is deleted; you can restore it from Archived.";
    expect(archiveLine({ recall: "eligible", recall_limits: limits, importance: 7, scope: "alpha" })).toBe("It stops being recalled into agent sessions." + kept);
    expect(archiveLine({ recall: "below_importance", recall_limits: limits, importance: 4, scope: "alpha" }))
      .toBe("Recall already leaves it out at importance 4 (the floor is 6); archiving takes it off the active list." + kept);
    expect(archiveLine({ recall: "old_event", recall_limits: { min_importance: 6, event_max_age_days: 30 }, importance: 8, scope: "alpha" }))
      .toBe("Recall already leaves it out, as an event older than 30 days; archiving takes it off the active list." + kept);
    expect(archiveLine({ importance: 7, scope: "alpha" })).toBe("It comes off the active list." + kept);
  });

  it("Wrong on an entry below the floor asks with the below-floor Archive line", async () => {
    await openReview("/memory?view=review&id=" + M(2));
    fireEvent.click(within(await screen.findByTestId("review-box")).getByRole("button", { name: "Wrong" }));
    expect(within(dialog()).getByText("Recall already leaves it out at importance 4 (the floor is 6); archiving takes it off the active list. Nothing is deleted; you can restore it from Archived.")).toBeTruthy();
  });

  it("the Restore line, one per state; never every session", () => {
    expect(restoreLine({ recall: "eligible", recall_limits: limits, importance: 7, scope: "beta" })).toBe("It is active again. Recall may bring it into beta sessions when a prompt matches it; elsewhere only if a prompt names beta or matches very strongly.");
    expect(restoreLine({ recall: "below_importance", recall_limits: limits, importance: 3, scope: "you" }))
      .toBe("It is active and searchable again. Recall does not bring it in on its own at importance 3 (the floor is 6).");
    expect(restoreLine({ recall: "old_event", recall_limits: limits, importance: 8, scope: "simplex_mind" }))
      .toBe("It is active and searchable again. Recall stops showing events after 14 days, and this one is older.");
    expect(restoreLine({ importance: 7, scope: "alpha" })).toBe("It is active again.");
  });
});
