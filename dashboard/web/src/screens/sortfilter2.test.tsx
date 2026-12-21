import { afterEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { App } from "../App";
import type { ChecklistSummary, Finding, MemoryEntry, Overview, Project, Ticket, TicketStatus } from "../api/types";
import { COLUMN_SORTS } from "./BoardScreen";
import { ARCHIVED_SORTS, MEMORY_SORTS } from "./MemoryScreen";
import { PROJECT_FILTERS } from "./OverviewScreen";
import { CHECKLIST_FILTERS, NONE_MATCH as CHECKLISTS_NONE_MATCH } from "../checklist/ChecklistList";

// Sort and filter pass 2 (DASH-D1-020, 021, 024, 025, 026, 027): the Board's per-column sort and
// chips, the ticket panel's findings chips and notes order, Memory's server-side sort (the Archived
// view's by the archive date), the Checklists list's chips and ticket filter, and the Overview's
// project chips. Every state is in the URL, so a reload (a fresh render of the same URL) keeps it.

interface Call { method: string; path: string }

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

const PROJECTS: Project[] = [
  { name: "simplex_mind", path: "/p/simplex_mind", prefix: "SIMP", branch: "develop", active: false, checklists_enabled: true, path_exists: true,
    created_at: "2026-06-01T00:00:00Z", modified_at: "2026-10-16T12:00:00Z", dates_estimated: false },
  { name: "alpha", path: "/p/alpha", prefix: "ALPH", branch: "alpha-branch", active: true, checklists_enabled: true, path_exists: true,
    created_at: "2026-09-01T00:00:00Z", modified_at: "2026-10-01T00:00:00Z", dates_estimated: false },
  { name: "beta", path: "/p/beta", prefix: "BETA", branch: "beta-branch", active: false, checklists_enabled: true, path_exists: true,
    created_at: "2026-08-01T00:00:00Z", modified_at: "2026-10-10T00:00:00Z", dates_estimated: false },
  { name: "gone", path: "/p/gone", prefix: "GONE", branch: "gone-branch", active: false, checklists_enabled: true, path_exists: false,
    created_at: null, modified_at: null, dates_estimated: false },
];

const OVERVIEW: Overview = {
  open: 0, awaiting_you: 3, pending_checklists: 4, memories_active: 0, resume_line: null, distill_pending: 0, sweep_pending: 0,
  per_project: [
    { name: "simplex_mind", open: 1, awaiting_you: 2, pending_checklists: 1 },
    { name: "alpha", open: 1, awaiting_you: 1, pending_checklists: 0 },
    { name: "beta", open: 0, awaiting_you: 0, pending_checklists: 3 },
  ],
};

function stubFetch(answer: (path: string) => unknown): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
    calls.push({ method: init?.method ?? "GET", path });
    if (path === "/api/health") return json({ ok: true, version: "0.1.0", brain_root: "/b", brain_found: true });
    if (path === "/api/projects") return json(PROJECTS);
    if (path === "/api/overview") return json(OVERVIEW);
    const got = answer(path);
    return got === undefined ? json({ error: "not found" }, 404) : json(got);
  }));
  return calls;
}

afterEach(() => {
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

const search = () => Object.fromEntries(new URLSearchParams(window.location.search));

/** A reload: the page is rendered again from the URL as it stands. */
async function reload(unmount: () => void): Promise<void> {
  unmount();
  render(<App />);
}

// -- DASH-D1-020: the Board, per column

const DAY = 86400000;
const ago = (days: number) => new Date(Date.now() - days * DAY).toISOString().slice(0, 19).replace("T", " ");

function ticket(id: string, status: TicketStatus, over: Partial<Ticket> = {}): Ticket {
  return {
    id, ticket_type: "bug", status, priority: "medium", title: "Title of " + id, description: null, project: "simplex_mind", how_discovered: null,
    created_at: ago(30), updated_at: ago(1), resolved_at: null, notes: null, origin: null, split_from: null, user_facing: 0, checklist: null,
    subject: null, epic: null, merged_into: null, checklist_project: null, checklist_path_rel: null, findings_total: 0, findings_open: 0, ...over,
  };
}

// Served out of the brain's order on purpose: the column's default sort puts it back.
const BOARD: Ticket[] = [
  ticket("O-2", "open", { priority: "low", ticket_type: "feature", created_at: ago(1), updated_at: ago(1) }),
  ticket("O-4", "open", { priority: "medium", ticket_type: "task", created_at: ago(5), updated_at: ago(9) }),
  ticket("O-1", "open", { priority: "critical", ticket_type: "bug", created_at: ago(10), updated_at: ago(5) }),
  ticket("O-5", "open", { priority: "high", ticket_type: "feature", created_at: ago(15), updated_at: ago(2) }),
  ticket("O-3", "open", { priority: "high", ticket_type: "bug", created_at: ago(20), updated_at: null }),
  ticket("O-6", "open", { priority: "medium", ticket_type: "consideration", created_at: ago(3), subject: "placeholder-x" }),
  ticket("A-2", "pending_user_verification", { priority: "low", ticket_type: "task", created_at: ago(4) }),
  ticket("A-1", "pending_user_verification", { priority: "high", ticket_type: "bug", created_at: ago(3) }),
  ticket("A-3", "pending_user_verification", { priority: "high", ticket_type: "task", created_at: ago(2) }),
];

const finding = (seq: number, state: Finding["state"]): Finding => ({
  seq, state, text: "Finding " + seq, found_by: "agent", moved_to: null, merged_ticket: null, merged_status: null, moved_from: null, created_at: ago(2), resolved_at: null, resolution_note: null,
});

function board(path: string): unknown {
  if (path === "/api/tickets" || path.startsWith("/api/tickets?")) return { tickets: BOARD, total: BOARD.length, findings_summary: { open: 0, tickets: 0, top: [], closed_looking: [] } };
  if (path === "/api/tickets/A-1") return { ...BOARD[7], description: "A one.", notes: null, findings: [finding(1, "fixed")] };
  if (path === "/api/tickets/O-1") {
    return { ...BOARD[2], description: "One.", notes: "[2026-10-14 09:00:00] First\n\n[2026-10-15 09:00:00] Second\n\n[2026-10-16 09:00:00] Third",
      findings: [finding(1, "open"), finding(2, "fixed"), finding(3, "fixed"), finding(4, "accepted_limit"), finding(5, "wont_fix"), finding(6, "moved")] };
  }
  return undefined;
}

const col = (key: string) => screen.getByTestId("column-" + key);
const colIds = (key: string) => within(col(key)).queryAllByTestId(/^card-/).map((n) => n.dataset.testid?.slice(5));
const count = (key: string) => screen.getByTestId("count-" + key).textContent;

async function openBoard(url = "/board") {
  stubFetch(board);
  window.history.replaceState(null, "", url);
  const view = render(<App />);
  await screen.findByTestId("count-open");
  return view;
}

describe("Board: each column sorts and filters on its own (DASH-D1-020)", () => {
  it("every sort and direction orders the one column, under its own URL keys; the other columns keep the brain's order", async () => {
    await openBoard();
    expect(COLUMN_SORTS.map((o) => o.label)).toEqual(["Priority", "Date created", "Last updated", "Attempts", "Tokens"]);
    expect(colIds("open")).toEqual(["O-1", "O-3", "O-5", "O-4", "O-2"]);      // the brain's order: priority, then oldest
    expect(colIds("awaiting")).toEqual(["A-1", "A-3", "A-2"]);
    const dir = () => within(col("open")).getByTestId("open.sort-dir");
    expect([dir().dataset.dir, dir().getAttribute("aria-label")]).toEqual(["desc", "Critical first"]);
    fireEvent.click(dir());
    expect(search()).toEqual({ "open.dir": "asc" });
    expect(colIds("open")).toEqual(["O-2", "O-4", "O-3", "O-5", "O-1"]);      // low first; within high still oldest first
    fireEvent.change(screen.getByLabelText("Sort Open"), { target: { value: "created" } });
    expect(search()).toEqual({ "open.sort": "created" });                     // a new sort starts in its own direction
    expect(colIds("open")).toEqual(["O-2", "O-4", "O-1", "O-5", "O-3"]);      // newest first
    fireEvent.click(dir());
    expect(colIds("open")).toEqual(["O-3", "O-5", "O-1", "O-4", "O-2"]);
    fireEvent.change(screen.getByLabelText("Sort Open"), { target: { value: "updated" } });
    expect(colIds("open")).toEqual(["O-2", "O-5", "O-1", "O-4", "O-3"]);      // O-3 has no updated_at: last
    fireEvent.click(dir());
    expect(search()).toEqual({ "open.sort": "updated", "open.dir": "asc" });
    expect(colIds("open")).toEqual(["O-4", "O-1", "O-5", "O-2", "O-3"]);      // and last this way too
    expect(colIds("awaiting")).toEqual(["A-1", "A-3", "A-2"]);                // untouched
    fireEvent.change(screen.getByLabelText("Sort Awaiting you"), { target: { value: "created" } });
    expect(search()).toEqual({ "open.sort": "updated", "open.dir": "asc", "awaiting.sort": "created" });
    expect(colIds("awaiting")).toEqual(["A-3", "A-1", "A-2"]);
    expect(colIds("open")).toEqual(["O-4", "O-1", "O-5", "O-2", "O-3"]);
  });

  it("a column's chips open from its head, OR within a group and AND across, for that column only; its count and button follow", async () => {
    await openBoard();
    const toggle = within(col("awaiting")).getByTestId("column-filter-awaiting");
    expect(within(col("awaiting")).queryByTestId("filter-row")).toBeNull();   // compact: closed until asked
    expect([toggle.textContent, toggle.getAttribute("aria-expanded")]).toEqual(["", "false"]);
    fireEvent.click(toggle);
    const chips = () => within(col("awaiting"));
    fireEvent.click(chips().getByRole("button", { name: "Add Priority High" }));
    expect(search()).toEqual({ "awaiting.priority": "high" });
    expect(colIds("awaiting")).toEqual(["A-1", "A-3"]);
    expect([count("awaiting"), count("open")]).toEqual(["2", "5"]);
    expect(colIds("open")).toEqual(["O-1", "O-3", "O-5", "O-4", "O-2"]);      // the other column is not filtered
    fireEvent.click(chips().getByRole("button", { name: "Add Type Task" }));
    expect(colIds("awaiting")).toEqual(["A-3"]);                               // high AND task
    fireEvent.click(chips().getByRole("button", { name: "Add Type Bug" }));
    expect(colIds("awaiting")).toEqual(["A-1", "A-3"]);                        // high AND (task OR bug)
    expect(search()).toEqual({ "awaiting.priority": "high", "awaiting.type": "bug,task" });
    expect(toggle.textContent).toBe("3");
    expect(toggle.getAttribute("aria-label")).toBe("Filter Awaiting you · 3 set");
    fireEvent.click(toggle);                                                   // closing the row keeps the chips
    expect(within(col("awaiting")).queryByTestId("filter-row")).toBeNull();
    expect(colIds("awaiting")).toEqual(["A-1", "A-3"]);
    expect(screen.getByText(/^7 tickets · /)).toBeTruthy();                    // the toolbar counts what the columns show
  });

  it("the board-wide filter applies first, then the column's own", async () => {
    await openBoard("/board?type=task,bug&awaiting.priority=low,high&open.sort=created");
    expect(colIds("open")).toEqual(["O-4", "O-1", "O-3"]);                     // board-wide task OR bug, newest first
    expect(colIds("awaiting")).toEqual(["A-1", "A-3", "A-2"]);                // low OR high: all three, the brain's order
    fireEvent.click(screen.getByRole("button", { name: "Remove Type Bug" }));
    expect(colIds("open")).toEqual(["O-4"]);
    expect(colIds("awaiting")).toEqual(["A-3", "A-2"]);                        // task, then the column's low OR high
  });

  it("the Open column's Type Consideration chip shows the open considerations there", async () => {
    await openBoard("/board?open.type=consideration");
    expect(colIds("open")).toEqual(["O-6"]);
    expect(count("open")).toBe("1");
  });

  it("the sorts and chips are restored on a reload and on Back", async () => {
    const { unmount } = await openBoard("/board?open.sort=updated&open.dir=asc&awaiting.priority=low");
    const check = () => {
      expect(colIds("open")).toEqual(["O-4", "O-1", "O-5", "O-2", "O-3"]);
      expect(colIds("awaiting")).toEqual(["A-2"]);
      expect(count("awaiting")).toBe("1");
      expect((screen.getByLabelText("Sort Open") as HTMLSelectElement).value).toBe("updated");
      expect(within(col("open")).getByTestId("open.sort-dir").dataset.dir).toBe("asc");
      expect(within(col("awaiting")).getByTestId("column-filter-awaiting").textContent).toBe("1");
    };
    check();
    await reload(unmount);
    await screen.findByTestId("card-A-2");
    check();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: /^Memory/ })); });
    await screen.findByTestId("memory-list");
    await act(async () => { fireEvent.click(screen.getByTestId("back")); });
    await screen.findByTestId("card-A-2");
    expect(search()).toEqual({ "open.sort": "updated", "open.dir": "asc", "awaiting.priority": "low" });
    check();
  });
});

// -- DASH-D1-024: the ticket panel

describe("Ticket panel: findings by state and notes oldest or newest first (DASH-D1-024)", () => {
  const panel = () => screen.getByTestId("ticket-panel");
  const seqs = () => within(panel()).queryAllByTestId("finding").map((n) => n.textContent?.slice(0, 2));
  const notes = () => within(panel()).getAllByTestId("note").map((n) => n.textContent?.slice(19));

  it("chips per state with counts, OR within; notes toggle; all under keys that do not collide with the Board's", async () => {
    await openBoard();
    fireEvent.click(screen.getByTestId("card-O-1"));
    await within(await screen.findByTestId("ticket-panel")).findByText("One.");
    const row = within(panel()).getByTestId("filter-f.state");
    expect([...row.querySelectorAll("button")].map((b) => b.textContent)).toEqual(["+ Open · 1", "+ Fixed · 2", "+ Accepted limit · 1", "+ Won't fix · 1", "+ Moved · 1"]);
    expect(seqs()).toEqual(["F1", "F2", "F3", "F4", "F5", "F6"]);
    fireEvent.click(within(panel()).getByRole("button", { name: "Add State Fixed" }));
    expect(search()).toEqual({ ticket: "O-1", "f.state": "fixed" });
    expect(seqs()).toEqual(["F2", "F3"]);
    expect(within(panel()).getByText("Findings · 2 of 6")).toBeTruthy();
    fireEvent.click(within(panel()).getByRole("button", { name: "Add State Open" }));
    expect(seqs()).toEqual(["F1", "F2", "F3"]);                                // open OR fixed
    expect(search()["f.state"]).toBe("open,fixed");
    expect(colIds("open")).toEqual(["O-1", "O-3", "O-5", "O-4", "O-2"]);      // the board is not filtered by them
    expect(notes()).toEqual(["Third", "Second", "First"]);                     // newest first by default
    const dir = within(panel()).getByTestId("notes-dir");
    expect(dir.textContent).toBe("Newest first");
    fireEvent.click(dir);
    expect(search()).toEqual({ ticket: "O-1", "f.state": "open,fixed", notes: "oldest" });
    expect(notes()).toEqual(["First", "Second", "Third"]);
    expect(within(panel()).getByTestId("notes-dir").textContent).toBe("Oldest first");
    fireEvent.click(within(panel()).getByTestId("notes-dir"));
    expect(search()).toEqual({ ticket: "O-1", "f.state": "open,fixed" });
    expect(notes()).toEqual(["Third", "Second", "First"]);
    fireEvent.click(within(panel()).getByRole("button", { name: "Remove State Open" }));
    fireEvent.click(within(panel()).getByRole("button", { name: "Add State Moved" }));
    fireEvent.click(within(panel()).getByRole("button", { name: "Remove State Fixed" }));
    expect(seqs()).toEqual(["F6"]);
  });

  it("a reload keeps the findings chips and the notes order", async () => {
    const { unmount } = await openBoard("/board?ticket=O-1&f.state=accepted_limit,wont_fix&notes=oldest");
    await within(await screen.findByTestId("ticket-panel")).findByText("One.");
    expect(seqs()).toEqual(["F4", "F5"]);
    expect(notes()).toEqual(["First", "Second", "Third"]);
    await reload(unmount);
    await within(await screen.findByTestId("ticket-panel")).findByText("One.");
    expect(seqs()).toEqual(["F4", "F5"]);
    expect(notes()).toEqual(["First", "Second", "Third"]);
  });

  it("the chips stay set from one ticket to the next; a state with no findings there shows none, and says so", async () => {
    await openBoard("/board?ticket=O-1&f.state=open");
    await within(await screen.findByTestId("ticket-panel")).findByText("One.");
    expect(seqs()).toEqual(["F1"]);
    fireEvent.click(screen.getByTestId("card-A-1"));
    await within(await screen.findByTestId("ticket-panel")).findByText("A one.");
    expect(search()).toEqual({ ticket: "A-1", "f.state": "open" });
    expect(seqs()).toEqual([]);
    expect(within(panel()).getByTestId("findings-none-match").textContent).toBe("None in this state");
    expect(within(panel()).getByText("Findings · 0 of 1")).toBeTruthy();
    expect([...within(panel()).getByTestId("filter-f.state").querySelectorAll("button")].map((b) => b.textContent)).toEqual(["×", "+ Fixed · 1", "+ Accepted limit · 0", "+ Won't fix · 0", "+ Moved · 0"]);
    expect(within(panel()).getByText("Open · 0")).toBeTruthy();
  });
});

// -- DASH-D1-021, DASH-D1-027: Memory

/** The brain's text id of fixture entry n (SIMP-D1-180); `nOf` reads n back. */
const M = (n: number) => "SIMP-M-T9-" + String(n).padStart(3, "0");
const nOf = (id: string | undefined) => Number(id?.slice(-3));

function mem(n: number, over: Partial<MemoryEntry> = {}): MemoryEntry {
  return { id: M(n), type: "fact", importance: 5, scope: "you", content: "Memory " + n, tags: [], created_at: "2026-01-01 00:00:00", updated_at: null,
    superseded_by: null, ticket_ids: [], ...over };
}

// 60 active entries: created on day id (1..60), updated on day 61 - id (none for every 7th), importance id % 10 + 1.
const pad = (n: number) => String(n).padStart(2, "0");
const day = (n: number) => `2026-${pad(Math.floor((n - 1) / 28) + 1)}-${pad(((n - 1) % 28) + 1)} 10:00:00`;
const ACTIVE = Array.from({ length: 60 }, (_, i) => mem(i + 1, { created_at: day(i + 1), updated_at: (i + 1) % 7 === 0 ? null : day(61 - (i + 1)), importance: ((i + 1) % 10) + 1, type: i % 2 ? "fact" : "decision" }));
const ARCHIVED = [
  mem(101, { retired_at: "2026-05-01", retired_reason: "a", created_at: day(3) }),
  mem(102, { retired_at: null, retired_reason: null, created_at: day(2) }),
  mem(103, { retired_at: "2026-06-01", retired_reason: "b", created_at: day(1) }),
];

/** A small server: sorts the whole list by `sort` and `dir` (the defaults as the real one's), then pages. */
function memoryServer(path: string): unknown {
  if (!path.startsWith("/api/memory?")) return undefined;
  const p = new URLSearchParams(path.split("?")[1]);
  const archived = p.get("archived") === "1";
  const sort = p.get("sort") ?? (archived ? "archived" : "created");
  const desc = (p.get("dir") ?? "desc") === "desc";
  const key = (m: MemoryEntry): string | number | null => (sort === "archived" ? m.retired_at ?? null : sort === "updated" ? m.updated_at : sort === "importance" ? m.importance : m.created_at);
  const rows = (archived ? ARCHIVED : ACTIVE).filter((m) => !p.get("type") || m.type === p.get("type"));
  const have = rows.filter((m) => key(m) !== null).sort((a, b) => {
    const x = key(a) as string | number;
    const y = key(b) as string | number;
    const c = x < y ? -1 : x > y ? 1 : a.id.localeCompare(b.id);
    return desc ? -c : c;
  });
  const sorted = [...have, ...rows.filter((m) => key(m) === null)];
  const offset = Number(p.get("offset"));
  const limit = Number(p.get("limit")) || 2000;
  return { entries: sorted.slice(offset, offset + limit), total: sorted.length };
}

const memoryCalls = (calls: Call[]) => calls.filter((c) => c.path.startsWith("/api/memory?")).map((c) => c.path);
const memRows = () => screen.queryAllByTestId(/^memory-row-/).map((n) => nOf(n.dataset.testid));

async function openMemory(url: string) {
  const calls = stubFetch(memoryServer);
  window.history.replaceState(null, "", url);
  const view = render(<App />);
  await waitFor(() => expect(memRows().length).toBeGreaterThan(0));
  return { calls, ...view };
}

describe("Memory sort (DASH-D1-021)", () => {
  it("Date created (newest first) by default; every sort and direction is sent to the server and the rows come in its order", async () => {
    const { calls } = await openMemory("/memory");
    expect(MEMORY_SORTS.map((o) => o.label)).toEqual(["Date created", "Last updated", "Importance"]);
    expect(memoryCalls(calls)).toEqual(["/api/memory?limit=50&offset=0"]);   // the default sends no sort: it is the server's own
    expect(memRows().slice(0, 3)).toEqual([60, 59, 58]);
    expect(screen.getByTestId("sort-dir").textContent).toBe("Newest first");
    await act(async () => { fireEvent.click(screen.getByTestId("sort-dir")); });
    expect(search()).toEqual({ dir: "asc" });
    await waitFor(() => expect(memRows().slice(0, 3)).toEqual([1, 2, 3]));
    expect(memoryCalls(calls).at(-1)).toBe("/api/memory?dir=asc&limit=50&offset=0");
    await act(async () => { fireEvent.change(screen.getByLabelText("Sort"), { target: { value: "updated" } }); });
    expect(search()).toEqual({ sort: "updated" });
    expect(memoryCalls(calls).at(-1)).toBe("/api/memory?sort=updated&limit=50&offset=0");
    await waitFor(() => expect(memRows().slice(0, 3)).toEqual([1, 2, 3]));   // updated on day 60, 59, 58
    expect(screen.getByTestId("updated-" + M(1)).textContent).toBe("updated " + day(60).slice(0, 10));
    await act(async () => { fireEvent.click(screen.getByTestId("sort-dir")); });
    expect(memoryCalls(calls).at(-1)).toBe("/api/memory?sort=updated&dir=asc&limit=50&offset=0");
    await waitFor(() => expect(memRows().slice(0, 3)).toEqual([60, 59, 58]));
    await act(async () => { fireEvent.change(screen.getByLabelText("Sort"), { target: { value: "importance" } }); });
    expect(memoryCalls(calls).at(-1)).toBe("/api/memory?sort=importance&limit=50&offset=0");
    await waitFor(() => expect(memRows().slice(0, 3)).toEqual([59, 49, 39]));   // importance 10, newest first
    expect(screen.queryByTestId("updated-" + M(59))).toBeNull();                   // the updated date shows only under its sort
    await act(async () => { fireEvent.click(screen.getByTestId("sort-dir")); });
    expect(memoryCalls(calls).at(-1)).toBe("/api/memory?sort=importance&dir=asc&limit=50&offset=0");
    await waitFor(() => expect(memRows().slice(0, 3)).toEqual([10, 20, 30]));
    await act(async () => { fireEvent.change(screen.getByLabelText("Sort"), { target: { value: "created" } }); });
    expect(memoryCalls(calls).at(-1)).toBe("/api/memory?limit=50&offset=0");
  });

  it("sorts the whole list: Load more asks the server for the next page in the same sort", async () => {
    const { calls } = await openMemory("/memory?sort=updated&dir=asc");
    expect(memoryCalls(calls)).toEqual(["/api/memory?sort=updated&dir=asc&limit=50&offset=0"]);
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Load more" })); });
    await waitFor(() => expect(memRows()).toHaveLength(60));
    expect(memoryCalls(calls).at(-1)).toBe("/api/memory?sort=updated&dir=asc&limit=50&offset=50");
    const rows = memRows();
    // every entry with an updated date, oldest first across both pages, then the eight without one
    expect(rows.slice(0, 52)).toEqual(ACTIVE.filter((m) => m.updated_at).map((m) => nOf(m.id)).sort((a, b) => b - a));
    expect(rows.slice(52)).toEqual([7, 14, 21, 28, 35, 42, 49, 56]);
  });

  it("works with the type and importance chips: the whole read carries the sort", async () => {
    const { calls } = await openMemory("/memory?type=fact,decision&imp=9-10&sort=importance&dir=asc");
    expect(memoryCalls(calls)).toEqual(["/api/memory?sort=importance&dir=asc&limit=0&offset=0"]);
    expect(memRows().slice(0, 4)).toEqual([8, 18, 28, 38]);                  // importance 9 before 10
  });

  it("a reload keeps the sort and its direction", async () => {
    const { calls, unmount } = await openMemory("/memory?sort=importance&dir=asc");
    expect((screen.getByLabelText("Sort") as HTMLSelectElement).value).toBe("importance");
    await reload(unmount);
    await waitFor(() => expect(memRows().slice(0, 3)).toEqual([10, 20, 30]));
    expect((screen.getByLabelText("Sort") as HTMLSelectElement).value).toBe("importance");
    expect(screen.getByTestId("sort-dir").dataset.dir).toBe("asc");
    expect(memoryCalls(calls).at(-1)).toBe("/api/memory?sort=importance&dir=asc&limit=50&offset=0");
  });
});

describe("Archived memories sort (DASH-D1-027)", () => {
  it("sorts by the date archived by default, newest first, an entry without one last; the memory sorts apply too", async () => {
    const { calls } = await openMemory("/memory?view=archived");
    expect(ARCHIVED_SORTS.map((o) => o.label)).toEqual(["Date archived", "Date created", "Last updated", "Importance"]);
    expect(memoryCalls(calls)).toEqual(["/api/memory?archived=1&limit=50&offset=0"]);
    expect((screen.getByLabelText("Sort") as HTMLSelectElement).value).toBe("archived");
    expect(memRows()).toEqual([103, 101, 102]);
    await act(async () => { fireEvent.click(screen.getByTestId("sort-dir")); });
    expect(memoryCalls(calls).at(-1)).toBe("/api/memory?archived=1&dir=asc&limit=50&offset=0");
    await waitFor(() => expect(memRows()).toEqual([101, 103, 102]));         // without a date: still last
    await act(async () => { fireEvent.change(screen.getByLabelText("Sort"), { target: { value: "created" } }); });
    expect(memoryCalls(calls).at(-1)).toBe("/api/memory?archived=1&sort=created&limit=50&offset=0");
    await waitFor(() => expect(memRows()).toEqual([101, 102, 103]));
  });

  it("the archive sort is the Archived view's only: in Active the same URL falls back to Date created", async () => {
    const { calls } = await openMemory("/memory?view=archived&sort=archived&dir=asc");
    expect(memRows()).toEqual([101, 103, 102]);
    await act(async () => { fireEvent.click(screen.getByRole("tab", { name: "All entries" })); });
    await waitFor(() => expect(memRows()[0]).toBe(1));
    expect(memoryCalls(calls).at(-1)).toBe("/api/memory?dir=asc&limit=50&offset=0");
    expect((screen.getByLabelText("Sort") as HTMLSelectElement).value).toBe("created");
  });
});

// -- DASH-D1-025: the Checklists list

const checklist = (name: string, over: Partial<ChecklistSummary> = {}): ChecklistSummary => ({
  project: "alpha", name, date: "2026-10-15", path_rel: "testing/2026-10-15/" + name, pending: true,
  ticket_ids: [], round_ticket_ids: [], verified_against: null, commits_since: null, cites_closed: null, reviewed_exists: false, checklists_enabled: true, ...over,
});
const CHECKLISTS = [
  checklist("01-2026-10-15_one-manual-tests.md", { commits_since: 2, cites_closed: false, reviewed_exists: true, ticket_ids: ["ALPH-T9-001"] }),
  checklist("02-2026-10-15_two-manual-tests.md", { commits_since: 0, cites_closed: true, ticket_ids: ["ALPH-T9-002", "SIMP-D1-010"] }),
  checklist("03-2026-10-15_three-manual-tests.md"),
  checklist("04-2026-10-15_four-manual-tests.md", { commits_since: 5, cites_closed: true, ticket_ids: ["SIMP-D1-011"] }),
  checklist("05-2026-10-15_five-manual-tests.md", { pending: false, reviewed_exists: true, ticket_ids: ["ALPH-T9-003"] }),
];
const slugs = () => screen.queryAllByTestId("checklist-row").map((n) => /_(.+?)-manual-tests/.exec(n.getAttribute("title") ?? "")?.[1]);

describe("Checklists list: chips and the ticket filter (DASH-D1-025)", () => {
  it("Stale, Cites closed and Reviewed returned: OR within a group, AND across; the URL keys", async () => {
    stubFetch((path) => (path === "/api/checklists" ? CHECKLISTS : undefined));
    window.history.replaceState(null, "", "/checklists?show=all");
    render(<App />);
    await screen.findByTestId("group-alpha");
    expect(CHECKLIST_FILTERS.map((v) => v.key)).toEqual(["stale", "closed", "reviewed", "others"]);
    expect(slugs()).toEqual(["four", "three", "two", "one", "five"]);      // date, then round, highest first; done last
    fireEvent.click(screen.getByRole("button", { name: "Add Stale" }));
    expect(search()).toEqual({ show: "all", stale: "yes" });
    expect(slugs()).toEqual(["four", "one"]);                               // commits_since > 0
    fireEvent.click(screen.getByRole("button", { name: "Add Cites closed" }));
    expect(slugs()).toEqual(["four"]);                                      // stale AND cites closed
    fireEvent.click(screen.getByRole("button", { name: "Remove Stale" }));
    expect(slugs()).toEqual(["four", "two"]);
    fireEvent.click(screen.getByRole("button", { name: "Remove Cites closed" }));
    fireEvent.click(screen.getByRole("button", { name: "Add Reviewed returned Yes" }));
    expect(search()).toEqual({ show: "all", reviewed: "yes" });
    expect(slugs()).toEqual(["one", "five"]);
    fireEvent.click(screen.getByRole("button", { name: "Add Reviewed returned No" }));
    expect(slugs()).toEqual(["four", "three", "two", "one", "five"]);      // yes OR no
    fireEvent.click(screen.getByRole("button", { name: "Remove Reviewed returned Yes" }));
    expect(slugs()).toEqual(["four", "three", "two"]);
    fireEvent.click(screen.getByRole("button", { name: "Add Stale" }));
    expect(slugs()).toEqual(["four"]);                                      // not returned AND stale
    expect(search()).toEqual({ show: "all", reviewed: "no", stale: "yes" });
  });

  it("the ticket filter matches part of a ticket id, case-blind, and works with the chips, the sort and the tab counts", async () => {
    stubFetch((path) => (path === "/api/checklists" ? CHECKLISTS : undefined));
    window.history.replaceState(null, "", "/checklists?show=all");
    render(<App />);
    await screen.findByTestId("group-alpha");
    fireEvent.change(screen.getByLabelText("Ticket"), { target: { value: "simp-d1" } });
    expect(search()).toEqual({ show: "all", ticket: "simp-d1" });
    expect(slugs()).toEqual(["four", "two"]);
    fireEvent.change(screen.getByLabelText("Ticket"), { target: { value: "T9-00" } });
    expect(slugs()).toEqual(["two", "one", "five"]);
    fireEvent.change(screen.getByLabelText("Sort"), { target: { value: "round" } });
    fireEvent.click(screen.getByTestId("sort-dir"));
    expect(slugs()).toEqual(["one", "two", "five"]);                        // round, lowest first; done after pending
    expect(screen.getByRole("tab", { name: /All/ }).textContent).toContain("3");
    expect(screen.getByRole("tab", { name: /Pending/ }).textContent).toContain("2");
    fireEvent.click(screen.getByRole("button", { name: "Add Stale" }));
    expect(slugs()).toEqual(["one"]);
    fireEvent.change(screen.getByLabelText("Ticket"), { target: { value: "" } });
    expect(search()).toEqual({ show: "all", sort: "round", dir: "asc", stale: "yes" });
  });

  it("says nothing matches when the filters hide every checklist, and that there are none when there are none (DASH-D1-025 F1)", async () => {
    stubFetch((path) => (path === "/api/checklists" ? CHECKLISTS : undefined));
    window.history.replaceState(null, "", "/checklists");
    const { unmount } = render(<App />);
    await screen.findByTestId("group-alpha");
    expect(CHECKLISTS_NONE_MATCH).toBe("No checklists match these filters");
    fireEvent.change(screen.getByLabelText("Ticket"), { target: { value: "NOPE-1" } });
    expect(slugs()).toEqual([]);
    expect(screen.getByTestId("checklists-empty").textContent).toBe(CHECKLISTS_NONE_MATCH);
    fireEvent.change(screen.getByLabelText("Ticket"), { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: "Add Stale" }));
    fireEvent.click(screen.getByRole("button", { name: "Add Reviewed returned Yes" }));
    expect(slugs()).toEqual(["one"]);
    fireEvent.click(screen.getByRole("button", { name: "Add Cites closed" }));     // stale, returned AND cites closed: none
    expect(slugs()).toEqual([]);
    expect(screen.getByTestId("checklists-empty").textContent).toBe(CHECKLISTS_NONE_MATCH);
    unmount();
    // no checklist at all, or none pending: the plain wording
    stubFetch((path) => (path === "/api/checklists" ? [CHECKLISTS[4]] : undefined));
    window.history.replaceState(null, "", "/checklists?show=pending");
    render(<App />);
    expect((await screen.findByTestId("checklists-empty")).textContent).toBe("No pending checklists");
  });

  it("a reload keeps the chips and the ticket filter", async () => {
    stubFetch((path) => (path === "/api/checklists" ? CHECKLISTS : undefined));
    window.history.replaceState(null, "", "/checklists?closed=yes&ticket=SIMP");
    const { unmount } = render(<App />);
    await screen.findByTestId("group-alpha");
    expect(slugs()).toEqual(["four", "two"]);
    await reload(unmount);
    await screen.findByTestId("group-alpha");
    expect(slugs()).toEqual(["four", "two"]);
    expect((screen.getByLabelText("Ticket") as HTMLInputElement).value).toBe("SIMP");
    expect(within(screen.getByTestId("filter-closed")).getByText("Cites closed").closest("[data-chosen]")).not.toBeNull();
  });
});

// -- DASH-D1-064: Clear all on every list (ruling R-D46)

describe("Clear all filters (DASH-D1-064)", () => {
  it("Board toolbar: drops its chips, the text filter, the project and the considerations toggle; a column's keys and the open ticket stay", async () => {
    await openBoard("/board?priority=high&type=bug&q=O-&project=alpha&considerations=1&open.priority=critical&open.sort=created&ticket=O-1");
    await screen.findByTestId("ticket-panel");
    expect(colIds("open")).toEqual([]);                                        // high AND bug AND "O-", then the column's critical
    const clears = screen.getAllByTestId("filter-clear-all");
    expect(clears).toHaveLength(1);                                            // the toolbar's; the column row is closed, the panel has no chip set
    fireEvent.click(clears[0] as HTMLElement);
    expect(search()).toEqual({ "open.priority": "critical", "open.sort": "created", ticket: "O-1" });
    expect((screen.getByLabelText("Project") as HTMLSelectElement).value).toBe("");
    expect((screen.getByLabelText("Filter") as HTMLInputElement).value).toBe("");
    await screen.findByTestId("card-O-1");                                     // the project went: the board is read again
    expect(colIds("open")).toEqual(["O-1"]);                                   // the column's own chip still applies
    expect(colIds("awaiting")).toEqual(["A-1", "A-3", "A-2"]);
    expect(screen.queryByTestId("card-O-6")).toBeNull();                       // considerations hidden again
    expect(screen.queryByTestId("filter-clear-all")).toBeNull();
  });

  it("Board column: its own Clear all drops that column's chips only; its sort and the board-wide chips stay, its count goes to 0", async () => {
    await openBoard("/board?awaiting.priority=high&awaiting.type=task&awaiting.sort=created&priority=high");
    const toggle = within(col("awaiting")).getByTestId("column-filter-awaiting");
    expect(toggle.textContent).toBe("2");
    fireEvent.click(toggle);
    fireEvent.click(within(col("awaiting")).getByRole("button", { name: "Clear all filters" }));
    expect(search()).toEqual({ "awaiting.sort": "created", priority: "high" });
    expect([toggle.textContent, toggle.getAttribute("aria-label")]).toEqual(["", "Filter Awaiting you"]);
    expect(colIds("awaiting")).toEqual(["A-3", "A-1"]);                        // board-wide high, newest first
    expect(within(col("awaiting")).queryByTestId("filter-clear-all")).toBeNull();
    expect(screen.getAllByTestId("filter-clear-all")).toHaveLength(1);         // the toolbar's, for priority=high
  });

  it("Ticket panel: its Clear all drops the findings chips, not the notes order", async () => {
    await openBoard("/board?ticket=O-1&f.state=fixed&notes=oldest");
    await within(await screen.findByTestId("ticket-panel")).findByText("One.");
    fireEvent.click(within(screen.getByTestId("ticket-panel")).getByRole("button", { name: "Clear all filters" }));
    expect(search()).toEqual({ ticket: "O-1", notes: "oldest" });
    expect(within(screen.getByTestId("ticket-panel")).queryAllByTestId("finding")).toHaveLength(6);
  });

  it("Checklists: drops the chips, the project and the ticket filter; the All/Pending tab and the sort stay", async () => {
    stubFetch((path) => (path === "/api/checklists" ? CHECKLISTS : undefined));
    window.history.replaceState(null, "", "/checklists?show=pending&project=alpha&ticket=SIMP&stale=yes&sort=round");
    render(<App />);
    await screen.findByTestId("group-alpha");
    expect(slugs()).toEqual(["four"]);
    fireEvent.click(screen.getByRole("button", { name: "Clear all filters" }));
    expect(search()).toEqual({ show: "pending", sort: "round" });
    expect((screen.getByLabelText("Ticket") as HTMLInputElement).value).toBe("");
    expect((screen.getByLabelText("Project") as HTMLSelectElement).value).toBe("");
    expect(slugs()).toHaveLength(4);                                           // every pending checklist
    expect(screen.queryByTestId("filter-clear-all")).toBeNull();
  });
});

// -- DASH-D1-026: the Overview's project cards

const cards = () => screen.queryAllByTestId(/^project-card-/).map((n) => n.dataset.testid?.slice(13));

describe("Overview: project card chips (DASH-D1-026)", () => {
  it("each chip filters the cards, two chips mean both, and they work with the sort", async () => {
    stubFetch(() => undefined);
    window.history.replaceState(null, "", "/overview");
    render(<App />);
    await screen.findByTestId("project-card-gone");
    expect(PROJECT_FILTERS.map((v) => v.values[0]?.label)).toEqual(["Has tickets awaiting you", "Has pending checklists", "Active project only", "Hide missing folders"]);
    expect(cards()).toEqual(["alpha", "beta", "gone", "simplex_mind"]);
    fireEvent.click(screen.getByRole("button", { name: "Add Has tickets awaiting you" }));
    expect(search()).toEqual({ awaiting: "yes" });
    expect(cards()).toEqual(["alpha", "simplex_mind"]);
    expect(screen.getByText("Projects · 2")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Add Has pending checklists" }));
    expect(cards()).toEqual(["simplex_mind"]);                              // awaiting AND pending
    fireEvent.click(screen.getByRole("button", { name: "Remove Has tickets awaiting you" }));
    expect(cards()).toEqual(["beta", "simplex_mind"]);
    fireEvent.click(screen.getByRole("button", { name: "Remove Has pending checklists" }));
    fireEvent.click(screen.getByRole("button", { name: "Add Active project only" }));
    expect(search()).toEqual({ active: "yes" });
    expect(cards()).toEqual(["alpha"]);
    fireEvent.click(screen.getByRole("button", { name: "Remove Active project only" }));
    fireEvent.click(screen.getByRole("button", { name: "Add Hide missing folders" }));
    expect(search()).toEqual({ missing: "hide" });
    expect(cards()).toEqual(["alpha", "beta", "simplex_mind"]);
    fireEvent.change(screen.getByLabelText("Sort"), { target: { value: "modified" } });
    expect(cards()).toEqual(["simplex_mind", "beta", "alpha"]);            // modified 10-16, 10-10, 10-01
    fireEvent.click(screen.getByRole("button", { name: "Add Active project only" }));
    expect(cards()).toEqual(["alpha"]);
    fireEvent.click(screen.getByRole("button", { name: "Add Has pending checklists" }));
    expect(cards()).toEqual([]);                                            // the active project has none pending
    expect(screen.getByTestId("empty").textContent).toBe("No projects match the filters");
  });

  it("a reload keeps the chips", async () => {
    stubFetch(() => undefined);
    window.history.replaceState(null, "", "/overview?missing=hide&pending=yes&sort=name&dir=desc");
    const { unmount } = render(<App />);
    await waitFor(() => expect(cards()).toEqual(["simplex_mind", "beta"]));
    await reload(unmount);
    await waitFor(() => expect(cards()).toEqual(["simplex_mind", "beta"]));
    expect(within(screen.getByTestId("filter-missing")).getByText("Hide missing folders").closest("[data-chosen]")).not.toBeNull();
  });
});

// -- DASH-D2-001: other machines' checklists

describe("Checklists list: other machines' checklists (DASH-D2-001)", () => {
  const MIXED = [
    checklist("01-2026-10-15_one-manual-tests.md", { ticket_ids: ["ALPH-T9-001"], machines: ["T9"], this_machine: true }),
    checklist("02-2026-10-15_two-manual-tests.md", { ticket_ids: ["SIMP-D1-010"], machines: ["D1"], this_machine: false }),
    checklist("03-2026-10-15_three-manual-tests.md", { ticket_ids: ["SIMP-L3-004"], machines: ["L3"], this_machine: false }),
    checklist("04-2026-10-15_four-manual-tests.md"),   // a server without the field: this machine's
  ];

  it("hides them by default, says how many, and leaves them out of the tab counts", async () => {
    stubFetch((path) => (path === "/api/checklists" ? MIXED : undefined));
    window.history.replaceState(null, "", "/checklists?show=all");
    render(<App />);
    await screen.findByTestId("group-alpha");
    expect(slugs()).toEqual(["four", "one"]);
    expect(screen.getByTestId("checklists-other-machines").textContent).toBe(
      "2 checklists of other machines' tickets hidden · their tickets live on those machines");
    expect(screen.getByRole("tab", { name: /All/ }).textContent).toContain("2");
    expect(screen.getByRole("tab", { name: /Pending/ }).textContent).toContain("2");
  });

  it("the Other machines chip shows them with their machine and keeps them out of Pending", async () => {
    stubFetch((path) => (path === "/api/checklists" ? MIXED : undefined));
    window.history.replaceState(null, "", "/checklists?show=all");
    render(<App />);
    await screen.findByTestId("group-alpha");
    fireEvent.click(screen.getByRole("button", { name: "Add Other machines" }));
    expect(search()).toEqual({ show: "all", others: "yes" });
    expect(screen.queryByTestId("checklists-other-machines")).toBeNull();
    expect(slugs()).toEqual(["four", "one", "three", "two"]);              // this machine's pending first
    const badges = screen.getAllByTestId("checklist-badges").map((n) => n.textContent);
    expect(badges).toEqual(["Pending", "Pending", "Machine · L3", "Machine · D1"]);
    expect(screen.getByRole("tab", { name: /All/ }).textContent).toContain("4");
    expect(screen.getByRole("tab", { name: /Pending/ }).textContent).toContain("2");
    fireEvent.click(screen.getByRole("button", { name: "Remove Other machines" }));
    expect(slugs()).toEqual(["four", "one"]);
  });
});
