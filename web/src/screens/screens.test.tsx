import { afterEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import * as api from "../api";
import { App } from "../App";
import type { MemoryEntryFull, Overview, Project, Ticket, TicketStatus } from "../api/types";
import { SEARCH_DEBOUNCE_MS } from "./MemoryScreen";
import { splitNotes } from "./BoardScreen";
import { keepProductName } from "../shell/productName";

// The write calls of api.ts are spies, so a test can prove a screen never makes one; the reads go
// through the real apiGet/usePoll to the fetch stub below.
vi.mock("../api", async (importOriginal) => {
  const real = await importOriginal<typeof import("../api")>();
  return { ...real, apiPost: vi.fn(), apiPut: vi.fn(), apiPutKeepalive: vi.fn() };
});

interface Call { method: string; path: string }

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

const PROJECTS: Project[] = [
  { name: "simplex_mind", path: "/home/u/projects/simplex_mind", prefix: "SIMP", branch: "master", active: false, checklists_enabled: true, path_exists: true },
  { name: "alpha", path: "/home/u/projects/alpha", prefix: "ALPH", branch: "alpha-branch", active: true, checklists_enabled: true, path_exists: true },
  { name: "gone", path: "/home/u/projects/gone", prefix: "GONE", branch: "gone-branch", active: false, checklists_enabled: true, path_exists: false },
];

function overview(over: Partial<Overview> = {}): Overview {
  return {
    open: 7, awaiting_you: 3, pending_checklists: 2, memories_active: 41,
    per_project: [{ name: "simplex_mind", open: 5, awaiting_you: 2, pending_checklists: 1 }, { name: "alpha", open: 2, awaiting_you: 1, pending_checklists: 1 }],
    resume_line: null, distill_pending: 0, sweep_pending: 0, ...over,
  };
}

/** A fetch stub: `answer(path)` gives the JSON (or a Response, or undefined for a 404); every call is recorded. */
function stubFetch(answer: (path: string) => unknown, ov: Overview = overview()): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
    calls.push({ method: init?.method ?? "GET", path });
    if (path === "/api/health") return json({ ok: true, version: "0.1.0", brain_root: "/b", brain_found: true });
    if (path === "/api/projects") return json(PROJECTS);
    if (path === "/api/overview") return json(ov);
    const got = answer(path);
    if (got === undefined) return json({ error: "not found" }, 404);
    return got instanceof Response ? got : json(got);
  }));
  return calls;
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.mocked(api.apiPost).mockClear();
  vi.mocked(api.apiPut).mockClear();
  window.history.replaceState(null, "", "/");
});

function stat(label: string): string {
  const el = screen.getByText(label).closest(".spx-stat");
  return el?.querySelector(".spx-stat__value")?.textContent ?? "";
}

describe("Overview", () => {
  it("keeps simplex_mind lowercase inside the uppercase header label (R-D12)", async () => {
    stubFetch(() => undefined);
    window.history.replaceState(null, "", "/overview");
    render(<App />);
    const label = screen.getByTestId("overview-label");
    await waitFor(() => expect(label.textContent).toBe("simplex_mind · alpha"));
    const name = label.querySelector("[data-product-name]") as HTMLElement;
    expect(name.textContent).toBe("simplex_mind");
    expect(getComputedStyle(name).textTransform).toBe("none");
    expect(getComputedStyle(label).textTransform).toBe("uppercase");
  });

  it("draws a card per registered project; a missing folder is a dashed FOLDER MISSING card without counts or links (R-D13)", async () => {
    stubFetch(() => undefined);
    window.history.replaceState(null, "", "/overview");
    render(<App />);
    const gone = await screen.findByTestId("project-card-gone");
    expect(screen.getAllByTestId(/^project-card-/).map((n) => n.dataset.testid)).toEqual(["project-card-simplex_mind", "project-card-alpha", "project-card-gone"]);
    expect(screen.getByText("Projects · 3")).toBeTruthy();
    expect(gone.style.borderStyle).toBe("dashed");
    expect(within(gone).getByText("Folder missing")).toBeTruthy();
    expect(within(gone).getByText("/home/u/projects/gone")).toBeTruthy();
    expect(within(gone).queryByTestId("project-counts")).toBeNull();
    expect(within(gone).queryByRole("link")).toBeNull();
    const alpha = screen.getByTestId("project-card-alpha");
    expect(alpha.style.borderStyle).toBe("");
    expect(within(alpha).queryByText("Folder missing")).toBeNull();
    expect([...within(alpha).getByTestId("project-counts").querySelectorAll(".spx-stat__value")].map((n) => n.textContent)).toEqual(["2", "1", "1"]);
  });

  it("renders the four counts, the project cards and the nav counts", async () => {
    stubFetch(() => undefined);
    window.history.replaceState(null, "", "/overview");
    render(<App />);
    await screen.findByText("Open tickets");
    expect([stat("Open tickets"), stat("Memories")]).toEqual(["7", "41"]);
    expect(within(screen.getByText("Today").closest(".spx-card") as HTMLElement).getAllByText("Awaiting you")).toHaveLength(1);
    const today = screen.getByText("Today").closest(".spx-card") as HTMLElement;
    expect([...today.querySelectorAll(".spx-stat__value")].map((n) => n.textContent)).toEqual(["7", "3", "2", "41"]);
    const label = screen.getByTestId("overview-label");
    await waitFor(() => expect(label.textContent).toBe("simplex_mind · alpha"));
    const alpha = screen.getByTestId("project-card-alpha");
    expect(within(alpha).getByText("Active")).toBeTruthy();
    expect(within(screen.getByTestId("project-card-simplex_mind")).queryByText("Active")).toBeNull();
    expect(within(alpha).getByText("Board →").getAttribute("href")).toBe("/board?project=alpha");
    expect(within(alpha).getByText("Checklists →").getAttribute("href")).toBe("/checklists?project=alpha");
    expect(screen.getByRole("button", { name: /^Board/ }).textContent).toBe("Board3");
    expect(screen.getByRole("button", { name: /^Memory/ }).textContent).toBe("Memory41");
  });

  it("shows the RESUME well only when the line is set", async () => {
    stubFetch(() => undefined);
    window.history.replaceState(null, "", "/overview");
    const { unmount } = render(<App />);
    await screen.findByText("Open tickets");
    expect(screen.queryByTestId("resume")).toBeNull();
    unmount();
    vi.unstubAllGlobals();
    stubFetch(() => undefined, overview({ resume_line: "RESUME: ALPH-T9-001 (alpha high), noted 2026-10-16 10:00 UTC: P3 is next" }));
    render(<App />);
    const well = await screen.findByTestId("resume");
    expect(well.textContent).toBe("ResumeRESUME: ALPH-T9-001 (alpha high), noted 2026-10-16 10:00 UTC: P3 is next");
  });

  it("shows a queue badge and its command only for a queue above 0", async () => {
    stubFetch(() => undefined, overview({ distill_pending: 2, sweep_pending: 0 }));
    window.history.replaceState(null, "", "/overview");
    const { unmount } = render(<App />);
    const queues = await screen.findByTestId("queues");
    expect(within(queues).getByText("Memory candidates · 2")).toBeTruthy();
    expect(within(queues).getByText("simplex distill --review")).toBeTruthy();
    expect(within(queues).getByRole("button", { name: "Copy simplex distill --review" })).toBeTruthy();
    expect(screen.queryByText(/Retire candidates/)).toBeNull();
    expect(screen.queryByText("simplex memory sweep --review")).toBeNull();
    unmount();
    vi.unstubAllGlobals();
    stubFetch(() => undefined, overview({ distill_pending: 0, sweep_pending: null }));
    render(<App />);
    await screen.findByText("Open tickets");
    expect(screen.queryByTestId("queues")).toBeNull();
  });

  it("copies a queue command and says Command copied only once the clipboard confirms; a refused write says Copy failed (F12)", async () => {
    const writeText = vi.fn<(t: string) => Promise<void>>();
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText } });
    try {
      stubFetch(() => undefined, overview({ distill_pending: 2 }));
      window.history.replaceState(null, "", "/overview");
      render(<App />);
      const button = await screen.findByRole("button", { name: "Copy simplex distill --review" });
      writeText.mockRejectedValueOnce(new DOMException("Document is not focused.", "NotAllowedError"));
      await act(async () => { fireEvent.click(button); });
      expect(writeText).toHaveBeenLastCalledWith("simplex distill --review");
      expect(await screen.findByText("Copy failed")).toBeTruthy();
      expect(screen.queryByText("Command copied")).toBeNull();
      writeText.mockResolvedValueOnce(undefined);
      await act(async () => { fireEvent.click(button); });
      expect(await screen.findByText("Command copied")).toBeTruthy();
    } finally {
      Reflect.deleteProperty(navigator, "clipboard");
    }
  });

  it("says Copy failed when the page has no clipboard API (an insecure origin)", async () => {
    expect("clipboard" in navigator && navigator.clipboard).toBeFalsy();
    stubFetch(() => undefined, overview({ sweep_pending: 1 }));
    window.history.replaceState(null, "", "/overview");
    render(<App />);
    const button = await screen.findByRole("button", { name: "Copy simplex memory sweep --review" });
    await act(async () => { fireEvent.click(button); });
    expect(await screen.findByText("Copy failed")).toBeTruthy();
  });

  it("the Projects header shows no count while /api/projects loads or fails (F7)", async () => {
    let fail = false;
    vi.stubGlobal("fetch", vi.fn(async (path: string) => {
      if (path === "/api/projects") return fail ? json({ error: "projects.yaml unreadable" }, 500) : new Promise<Response>(() => undefined);
      if (path === "/api/overview") return json(overview());
      return json({ ok: true });
    }));
    window.history.replaceState(null, "", "/overview");
    const { unmount } = render(<App />);
    await screen.findByText("Open tickets");
    expect(within(screen.getByRole("main")).getByText("Projects")).toBeTruthy();
    expect(screen.queryByText(/^Projects · /)).toBeNull();
    expect(screen.getByText("Loading projects…")).toBeTruthy();
    unmount();
    fail = true;
    render(<App />);
    await screen.findByText("projects.yaml unreadable");
    expect(within(screen.getByRole("main")).getByText("Projects")).toBeTruthy();
    expect(screen.queryByText(/^Projects · /)).toBeNull();
  });

  it("shows the API error on a danger badge", async () => {
    vi.stubGlobal("fetch", vi.fn(async (path: string) => (path === "/api/overview" ? json({ error: "database is locked" }, 500) : json(path === "/api/projects" ? [] : { ok: true }))));
    window.history.replaceState(null, "", "/overview");
    render(<App />);
    const note = await screen.findByTestId("error-note");
    expect(within(note).getByText("database is locked")).toBeTruthy();
  });
});

const DAY = 86400000;
/** A tickets.db timestamp `days` ago (UTC, `YYYY-MM-DD HH:MM:SS`). */
function ago(days: number): string {
  return new Date(Date.now() - days * DAY).toISOString().slice(0, 19).replace("T", " ");
}

function ticket(id: string, status: TicketStatus, over: Partial<Ticket> = {}): Ticket {
  return {
    id, ticket_type: "bug", status, priority: "medium", title: "Title of " + id, description: null, project: "simplex_mind", how_discovered: null,
    created_at: ago(30), updated_at: ago(1), resolved_at: null, notes: null, origin: null, split_from: null, user_facing: 0, checklist: null,
    subject: null, epic: null, merged_into: null, checklist_project: null, checklist_path_rel: null, findings_total: 0, findings_open: 0, ...over,
  };
}

const CHECKLIST = "testing/2026-10-16/01-2026-10-16_x-manual-tests.md";
const SHARED = "testing/2026-10-15/01-2026-10-15_scratch-folder-in-repo-manual-tests.md";
const TICKETS: Ticket[] = [
  ticket("SIMP-D1-001", "open", { priority: "critical", findings_total: 2, findings_open: 1 }),
  ticket("ALPH-D1-002", "in_progress", { priority: "high", findings_total: 2, findings_open: 0, user_facing: 1, subject: "mob-combat" }),
  ticket("SIMP-D1-003", "blocked", { priority: "low" }),
  ticket("SIMP-D1-004", "pending_user_verification", { checklist: CHECKLIST, project: "alpha", checklist_project: "simplex_mind", checklist_path_rel: CHECKLIST }),
  ticket("ALPH-D1-005", "pending_user_verification", { checklist: "testing/x-manual-tests.md", project: "simplex_mind", checklist_project: "alpha", checklist_path_rel: "testing/x-manual-tests.md" }),
  // a project ticket whose checklist the brain accepted under its own root (SHOP-D1-363's case, R-D15)
  ticket("ALPH-D1-011", "pending_user_verification", { checklist: SHARED, project: "alpha", checklist_project: "simplex_mind", checklist_path_rel: SHARED }),
  // a recorded checklist the server found in no testing tree
  ticket("ALPH-D1-012", "pending_user_verification", { checklist: "testing/2026-10-15/02-2026-10-15_gone-manual-tests.md" }),
  ticket("SIMP-D1-006", "done", { resolved_at: ago(3) }),
  ticket("SIMP-D1-007", "done", { resolved_at: ago(20), updated_at: ago(20) }),
  ticket("SIMP-D1-008", "wont_fix", { resolved_at: null, updated_at: ago(2) }),
  ticket("SIMP-D1-009", "merged", { merged_into: "SIMP-D1-001" }),
  ticket("SIMP-D1-010", "open", { ticket_type: "consideration", subject: "placeholder-mobs" }),
];

function tickets(path: string): unknown {
  if (path === "/api/tickets" || path.startsWith("/api/tickets?")) return { tickets: TICKETS, total: TICKETS.length, findings_summary: { open: 1, tickets: 1, top: [], closed_looking: [] } };
  if (path === "/api/tickets/SIMP-D1-001") {
    return { ...TICKETS[0], description: "The whole description.",
      notes: "[2026-10-15 09:00:00] First note\n\nwith a blank line inside\n\n[2026-10-16 10:30:00] HAND-OVER: second note",
      findings: [{ seq: 1, state: "open", text: "Chase stalls on slopes", found_by: "agent", moved_to: null, merged_ticket: null, merged_status: null, moved_from: null, created_at: ago(2), resolved_at: null, resolution_note: null },
        { seq: 2, state: "accepted_limit", text: "Over 40 degrees", found_by: "agent", moved_to: null, merged_ticket: null, merged_status: null, moved_from: null, created_at: ago(2), resolved_at: ago(1), resolution_note: "Slopes over 40 degrees still stall" }] };
  }
  return undefined;
}

const column = (key: string) => screen.getByTestId("column-" + key);

describe("Board", () => {
  it("puts each status in its column, leaves out merged and done older than 14 days", async () => {
    stubFetch(tickets);
    window.history.replaceState(null, "", "/board");
    render(<App />);
    await screen.findByTestId("card-SIMP-D1-001");
    const ids = (key: string) => within(column(key)).queryAllByTestId(/^card-/).map((n) => n.dataset.testid?.slice(5));
    expect(ids("open")).toEqual(["SIMP-D1-001"]);
    expect(ids("in_progress")).toEqual(["ALPH-D1-002"]);
    expect(ids("blocked")).toEqual(["SIMP-D1-003"]);
    expect(ids("awaiting")).toEqual(["SIMP-D1-004", "ALPH-D1-005", "ALPH-D1-011", "ALPH-D1-012"]);
    expect(ids("done")).toEqual(["SIMP-D1-006", "SIMP-D1-008"]);
    expect(screen.queryByTestId("card-SIMP-D1-007")).toBeNull();
    expect(screen.queryByTestId("card-SIMP-D1-009")).toBeNull();
    expect(within(column("awaiting")).getByTestId("count-awaiting").textContent).toBe("4");
    expect(screen.getByText(/^9 tickets · Read only · status changes go through Claude$/)).toBeTruthy();
  });

  it("shows the findings meta in warn only when a finding is open, and the UF and subject meta", async () => {
    stubFetch(tickets);
    window.history.replaceState(null, "", "/board");
    render(<App />);
    const open = within(await screen.findByTestId("card-SIMP-D1-001")).getByTestId("findings-meta");
    const none = within(screen.getByTestId("card-ALPH-D1-002")).getByTestId("findings-meta");
    expect([open.textContent, open.dataset.tone, open.style.color]).toEqual(["1/2 findings", "warn", "var(--warn)"]);
    expect([none.textContent, none.dataset.tone, none.style.color]).toEqual(["0/2 findings", "faint", ""]);
    expect(within(screen.getByTestId("card-SIMP-D1-003")).queryByTestId("findings-meta")).toBeNull();
    expect(within(screen.getByTestId("card-ALPH-D1-002")).getByText("UF")).toBeTruthy();
    expect(within(screen.getByTestId("card-ALPH-D1-002")).getByText("mob-combat")).toBeTruthy();
    expect(within(screen.getByTestId("card-SIMP-D1-001")).queryByText("UF")).toBeNull();
  });

  it("links an awaiting card's checklist through the project the server found it in; a path without a day folder or a file found nowhere has no button", async () => {
    stubFetch(tickets);
    window.history.replaceState(null, "", "/board");
    render(<App />);
    const card = await screen.findByTestId("card-SIMP-D1-004");
    await waitFor(() => expect(within(card).getByRole("button", { name: "Open checklist" })).toBeTruthy());
    const noDay = screen.getByTestId("card-ALPH-D1-005");
    expect(within(noDay).queryByRole("button", { name: "Open checklist" })).toBeNull();
    expect(within(noDay).getByTestId("checklist-path").textContent).toBe("testing/x-manual-tests.md");
    expect(within(screen.getByTestId("card-SIMP-D1-001")).queryByRole("button", { name: "Open checklist" })).toBeNull();
    const nowhere = screen.getByTestId("card-ALPH-D1-012");
    expect(within(nowhere).queryByRole("button", { name: "Open checklist" })).toBeNull();
    expect(within(nowhere).getByTestId("checklist-path").textContent).toBe("testing/2026-10-15/02-2026-10-15_gone-manual-tests.md");
    await act(async () => { fireEvent.click(within(card).getByRole("button", { name: "Open checklist" })); });
    expect(window.location.pathname).toBe("/checklists/simplex_mind/2026-10-16/01-2026-10-16_x-manual-tests.md");
    expect(screen.queryByTestId("ticket-panel")).toBeNull();   // the button does not also open the card
  });

  it("a project ticket whose checklist lives under the brain root links to the brain's runner (R-D15)", async () => {
    stubFetch(tickets);
    window.history.replaceState(null, "", "/board");
    render(<App />);
    const card = await screen.findByTestId("card-ALPH-D1-011");
    await act(async () => { fireEvent.click(within(card).getByRole("button", { name: "Open checklist" })); });
    expect(window.location.pathname).toBe("/checklists/simplex_mind/2026-10-15/01-2026-10-15_scratch-folder-in-repo-manual-tests.md");
  });

  it("says SHOWING N OF M when the answer stops short of its total, and nothing when it does not (F11)", async () => {
    stubFetch((path) => (path === "/api/tickets" ? { tickets: TICKETS, total: 2312, findings_summary: { open: 0, tickets: 0, top: [], closed_looking: [] } } : undefined));
    window.history.replaceState(null, "", "/board");
    const { unmount } = render(<App />);
    expect((await screen.findByTestId("capped")).textContent).toBe("Showing " + TICKETS.length + " of 2312");
    unmount();
    vi.unstubAllGlobals();
    stubFetch(tickets);
    render(<App />);
    await screen.findByTestId("card-SIMP-D1-001");
    expect(screen.queryByTestId("capped")).toBeNull();
  });

  it("opens the detail panel with findings and the notes newest first", async () => {
    stubFetch(tickets);
    window.history.replaceState(null, "", "/board");
    render(<App />);
    fireEvent.click(await screen.findByTestId("card-SIMP-D1-001"));
    const panel = await screen.findByTestId("ticket-panel");
    expect(await within(panel).findByText("The whole description.")).toBeTruthy();
    expect(within(panel).getAllByTestId("finding").map((n) => n.textContent)).toEqual(["F1openChase stalls on slopes", "F2accepted_limitOver 40 degreesSlopes over 40 degrees still stall"]);
    expect(within(panel).getAllByTestId("note").map((n) => n.textContent)).toEqual(["2026-10-16 10:30:00HAND-OVER: second note", "2026-10-15 09:00:00First note\n\nwith a blank line inside"]);
    fireEvent.click(within(panel).getByRole("button", { name: "Close" }));
    expect(screen.queryByTestId("ticket-panel")).toBeNull();
  });

  it("has nothing draggable and never calls apiPost while it is used", async () => {
    const calls = stubFetch(tickets);
    window.history.replaceState(null, "", "/board");
    const { container } = render(<App />);
    fireEvent.click(await screen.findByTestId("card-SIMP-D1-001"));
    await screen.findByText("The whole description.");
    fireEvent.click(screen.getByTestId("card-SIMP-D1-006"));
    fireEvent.change(screen.getByLabelText("Filter"), { target: { value: "D1-00" } });
    await act(async () => { fireEvent.change(screen.getByLabelText("Project"), { target: { value: "alpha" } }); });
    await screen.findByTestId("card-SIMP-D1-001");
    for (const el of [...container.querySelectorAll("*")]) fireEvent.keyDown(el, { key: "Enter" });
    expect(container.querySelectorAll("[draggable]").length).toBe(0);
    expect(api.apiPost).not.toHaveBeenCalled();
    expect(api.apiPut).not.toHaveBeenCalled();
    expect(calls.filter((c) => c.method !== "GET")).toEqual([]);
  });

  it("leaves open considerations out of Open; the toolbar toggle names how many and shows them with a badge (R-D14)", async () => {
    stubFetch(tickets);
    window.history.replaceState(null, "", "/board");
    render(<App />);
    await screen.findByTestId("card-SIMP-D1-001");
    const toggle = screen.getByTestId("considerations-toggle");
    expect([toggle.textContent, toggle.getAttribute("aria-pressed")]).toEqual(["Considerations · 1 hidden", "false"]);
    expect(toggle.className).toContain("spx-btn--secondary");          // looks like a button before it is pressed (F8)
    expect(screen.queryByTestId("card-SIMP-D1-010")).toBeNull();
    expect(screen.getByTestId("count-open").textContent).toBe("1");
    fireEvent.click(toggle);
    expect([toggle.textContent, toggle.getAttribute("aria-pressed")]).toEqual(["Considerations · 1 shown", "true"]);
    expect(toggle.className).toContain("spx-btn--secondary");
    expect(toggle.style.borderColor).toBe("var(--border-chosen)");
    const card = within(column("open")).getByTestId("card-SIMP-D1-010");
    expect(within(card).getByText("Consideration")).toBeTruthy();
    expect(within(screen.getByTestId("card-SIMP-D1-001")).queryByText("Consideration")).toBeNull();
    expect(screen.getByTestId("count-open").textContent).toBe("2");
    expect(screen.getByText(/^10 tickets · /)).toBeTruthy();
    fireEvent.click(toggle);
    expect(screen.queryByTestId("card-SIMP-D1-010")).toBeNull();
  });

  it("closes the ticket panel on a project switch", async () => {
    stubFetch(tickets);
    window.history.replaceState(null, "", "/board");
    render(<App />);
    fireEvent.click(await screen.findByTestId("card-SIMP-D1-001"));
    expect(await screen.findByTestId("ticket-panel")).toBeTruthy();
    await act(async () => { fireEvent.change(screen.getByLabelText("Project"), { target: { value: "alpha" } }); });
    expect(screen.queryByTestId("ticket-panel")).toBeNull();
    fireEvent.click(await screen.findByTestId("card-SIMP-D1-001"));
    expect(await screen.findByTestId("ticket-panel")).toBeTruthy();   // and opens again on the new board
  });

  it("sets the column minimum to 200 px (R-D14)", async () => {
    stubFetch(tickets);
    window.history.replaceState(null, "", "/board");
    render(<App />);
    const grid = (await screen.findByTestId("column-open")).parentElement as HTMLElement;
    expect(grid.style.gridTemplateColumns).toBe("repeat(5,minmax(200px,1fr))");
  });

  it("filters by id or title on the page", async () => {
    stubFetch(tickets);
    window.history.replaceState(null, "", "/board");
    render(<App />);
    await screen.findByTestId("card-SIMP-D1-001");
    fireEvent.change(screen.getByLabelText("Filter"), { target: { value: "alph-d1" } });
    expect(screen.queryAllByTestId(/^card-/).map((n) => n.dataset.testid)).toEqual(["card-ALPH-D1-002", "card-ALPH-D1-005", "card-ALPH-D1-011", "card-ALPH-D1-012"]);
    fireEvent.change(screen.getByLabelText("Filter"), { target: { value: "title of simp-d1-003" } });
    expect(screen.queryAllByTestId(/^card-/).map((n) => n.dataset.testid)).toEqual(["card-SIMP-D1-003"]);
  });
});

describe("Router", () => {
  it("/board?project=x passes the project to the API call", async () => {
    const calls = stubFetch(tickets);
    window.history.replaceState(null, "", "/board?project=x");
    render(<App />);
    await waitFor(() => expect(calls.some((c) => c.path === "/api/tickets?project=x")).toBe(true));
    expect(calls.some((c) => c.path === "/api/tickets")).toBe(false);
  });

  it("the project select and a PROJECTS nav item both set ?project= and the API call follows", async () => {
    const calls = stubFetch(tickets);
    window.history.replaceState(null, "", "/board");
    render(<App />);
    await screen.findByTestId("card-SIMP-D1-001");
    await act(async () => { fireEvent.change(screen.getByLabelText("Project"), { target: { value: "alpha" } }); });
    expect(window.location.search).toBe("?project=alpha");
    await waitFor(() => expect(calls.some((c) => c.path === "/api/tickets?project=alpha")).toBe(true));
    window.history.replaceState(null, "", "/overview");
    await act(async () => { window.dispatchEvent(new PopStateEvent("popstate")); });
    const item = await screen.findByRole("button", { name: /^simplex_mind/ });
    await act(async () => { fireEvent.click(item); });
    expect(window.location.pathname + window.location.search).toBe("/board?project=simplex_mind");
    await waitFor(() => expect(calls.some((c) => c.path === "/api/tickets?project=simplex_mind")).toBe(true));
  });

  it("an Overview card's Checklists link opens the list filtered to that project", async () => {
    stubFetch((path) => (path === "/api/checklists" ? [
      { project: "alpha", name: "01-2026-10-16_a-manual-tests.md", date: "2026-10-16", path_rel: "testing/2026-10-16/01-2026-10-16_a-manual-tests.md", pending: true, ticket_ids: [], verified_against: null, commits_since: null, cites_closed: null, reviewed_exists: false },
      { project: "simplex_mind", name: "02-2026-10-16_b-manual-tests.md", date: "2026-10-16", path_rel: "testing/2026-10-16/02-2026-10-16_b-manual-tests.md", pending: true, ticket_ids: [], verified_against: null, commits_since: null, cites_closed: null, reviewed_exists: false },
    ] : undefined));
    window.history.replaceState(null, "", "/overview");
    render(<App />);
    const link = within(await screen.findByTestId("project-card-alpha")).getByText("Checklists →");
    await act(async () => { fireEvent.click(link); });
    expect(window.location.pathname + window.location.search).toBe("/checklists?project=alpha");
    await screen.findByTestId("group-alpha");
    expect(screen.queryByTestId("group-simplex_mind")).toBeNull();
  });
});

function mem(id: number, over: Partial<MemoryEntryFull> = {}): MemoryEntryFull {
  return { id, type: "decision", importance: 8, scope: "global", content: "Memory " + id + " first line\nsecond line", tags: ["project:x", "SIMP-D1-0" + id], created_at: "2026-10-16 10:00:00",
    superseded_by: null, ticket_ids: ["SIMP-D1-0" + id], source: "session", confidence: null, updated_at: null, is_active: 1, expires_at: null, has_embedding: true, ...over };
}

function memory(path: string): unknown {
  if (path.startsWith("/api/memory?")) {
    const offset = Number(new URLSearchParams(path.split("?")[1]).get("offset"));
    const page = Array.from({ length: offset === 0 ? 50 : 1 }, (_, i) => mem(offset + i + 1));
    return { entries: page, total: 51 };
  }
  if (path === "/api/memory/5") return { entry: mem(5, { is_active: 1 }), predecessors: [mem(3, { is_active: 0, superseded_by: 5 })], successors: [mem(7)], tree_paths: [] };
  if (path === "/api/memory/7") return { entry: mem(7, { content: "Seven is here", has_embedding: undefined }), predecessors: [mem(5)], successors: [], tree_paths: ["global/ui"] };
  return undefined;
}

const memoryCalls = (calls: Call[]) => calls.filter((c) => c.path.startsWith("/api/memory?")).map((c) => c.path);

describe("Memory", () => {
  it("searches once, 300 ms after the last keystroke", async () => {
    const calls = stubFetch(memory);
    window.history.replaceState(null, "", "/memory");
    render(<App />);
    await screen.findByTestId("memory-row-1");
    expect(memoryCalls(calls)).toEqual(["/api/memory?limit=50&offset=0"]);
    const box = screen.getByLabelText("Search");
    for (const v of ["d", "da", "das", "dash"]) fireEvent.change(box, { target: { value: v } });
    expect(memoryCalls(calls)).toHaveLength(1);
    await act(async () => { await new Promise((r) => setTimeout(r, SEARCH_DEBOUNCE_MS / 2)); });
    expect(memoryCalls(calls)).toHaveLength(1);           // still waiting at 150 ms
    await act(async () => { await new Promise((r) => setTimeout(r, SEARCH_DEBOUNCE_MS / 2 + 100)); });
    expect(memoryCalls(calls)).toEqual(["/api/memory?limit=50&offset=0", "/api/memory?q=dash&limit=50&offset=0"]);
    expect(window.location.search).toBe("?q=dash");
  });

  it("keeps a typed space through the debounce, so 'memory recall' searches both words", async () => {
    const calls = stubFetch(memory);
    window.history.replaceState(null, "", "/memory");
    render(<App />);
    await screen.findByTestId("memory-row-1");
    const box = screen.getByLabelText("Search") as HTMLInputElement;
    for (const v of ["m", "me", "memory", "memory "]) fireEvent.change(box, { target: { value: v } });
    await act(async () => { await new Promise((r) => setTimeout(r, SEARCH_DEBOUNCE_MS + 100)); });
    expect(window.location.search).toBe("?q=memory");
    expect(box.value).toBe("memory ");                      // the pause did not eat the space
    for (const v of ["memory r", "memory re", "memory recall"]) fireEvent.change(box, { target: { value: v } });
    await act(async () => { await new Promise((r) => setTimeout(r, SEARCH_DEBOUNCE_MS + 100)); });
    expect(box.value).toBe("memory recall");
    expect(memoryCalls(calls)).toEqual(["/api/memory?limit=50&offset=0", "/api/memory?q=memory&limit=50&offset=0", "/api/memory?q=memory+recall&limit=50&offset=0"]);
    expect(new URLSearchParams(window.location.search).get("q")).toBe("memory recall");
  });

  it("maps the scope and type selects to scope= and type=, in the URL too", async () => {
    const calls = stubFetch(memory);
    window.history.replaceState(null, "", "/memory");
    render(<App />);
    await screen.findByTestId("memory-row-1");
    await waitFor(() => expect(screen.getByRole("option", { name: "alpha" })).toBeTruthy());
    await act(async () => { fireEvent.change(screen.getByLabelText("Scope"), { target: { value: "global" } }); });
    await act(async () => { fireEvent.change(screen.getByLabelText("Type"), { target: { value: "decision" } }); });
    expect(memoryCalls(calls).slice(-2)).toEqual(["/api/memory?scope=global&limit=50&offset=0", "/api/memory?scope=global&type=decision&limit=50&offset=0"]);
    expect(window.location.search).toBe("?scope=global&type=decision");
    await act(async () => { fireEvent.change(screen.getByLabelText("Scope"), { target: { value: "*" } }); });
    expect(memoryCalls(calls).at(-1)).toBe("/api/memory?type=decision&limit=50&offset=0");
  });

  it("opens an entry from the list, then a chain row loads that id", async () => {
    const calls = stubFetch(memory);
    window.history.replaceState(null, "", "/memory");
    render(<App />);
    const row = await screen.findByTestId("memory-row-5");
    await act(async () => { fireEvent.click(row); });
    expect(window.location.search).toBe("?id=5");
    const detail = await screen.findByTestId("memory-detail");
    expect(within(detail).getByTestId("memory-content").textContent).toBe("Memory 5 first line\nsecond line");
    expect(within(detail).getByText("Unfiled")).toBeTruthy();
    expect(within(detail).getByText("Embedding").nextElementSibling?.textContent).toBe("yes");
    expect(within(detail).getByTestId("chain-3").textContent).toBe("#3Memory 3 first line");
    await act(async () => { fireEvent.click(within(detail).getByTestId("chain-7")); });
    expect(window.location.search).toBe("?id=7");
    expect(await screen.findByText("Seven is here")).toBeTruthy();
    expect(screen.getByText("global/ui")).toBeTruthy();
    expect(screen.getByText("Embedding").nextElementSibling?.textContent).toBe("no");   // no has_embedding key: none stored
    expect(calls.filter((c) => c.path.startsWith("/api/memory/")).map((c) => c.path)).toEqual(["/api/memory/5", "/api/memory/7"]);
    expect(api.apiPost).not.toHaveBeenCalled();
  });

  it("loads the next 50 with offset", async () => {
    const calls = stubFetch(memory);
    window.history.replaceState(null, "", "/memory");
    render(<App />);
    await screen.findByTestId("memory-row-50");
    expect(screen.getByText("51 entries")).toBeTruthy();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Load more" })); });
    expect(await screen.findByTestId("memory-row-51")).toBeTruthy();
    expect(memoryCalls(calls)).toEqual(["/api/memory?limit=50&offset=0", "/api/memory?limit=50&offset=50"]);
    expect(screen.queryByRole("button", { name: "Load more" })).toBeNull();
  });
});

describe("splitNotes", () => {
  it("splits on the separator append_note writes, keeps a blank line inside a note, newest first", () => {
    expect(splitNotes("[2026-10-15 09:00:00] a\n\nb\n\n[2026-10-16 10:30:00] c")).toEqual([{ at: "2026-10-16 10:30:00", text: "c" }, { at: "2026-10-15 09:00:00", text: "a\n\nb" }]);
    expect(splitNotes(null)).toEqual([]);
    expect(splitNotes("legacy note without a stamp")).toEqual([{ at: null, text: "legacy note without a stamp" }]);
  });
});

describe("list states", () => {
  it("Board: a dashed loading card, then the error badge with the API message; Memory: a 401 shows Not linked", async () => {
    let fail = false;
    vi.stubGlobal("fetch", vi.fn(async (path: string) => {
      if (path === "/api/projects") return json(PROJECTS);
      if (path === "/api/tickets") return fail ? json({ error: "tickets.db is locked" }, 500) : new Promise<Response>(() => undefined);
      if (path.startsWith("/api/memory")) return json({ error: "not linked: open the URL the server printed at start" }, 401);
      return json(overview());
    }));
    window.history.replaceState(null, "", "/board");
    const { unmount } = render(<App />);
    expect((await screen.findByTestId("loading")).textContent).toBe("Loading tickets…");
    unmount();
    fail = true;
    render(<App />);
    const note = await screen.findByTestId("error-note");
    expect(within(note).getByText("tickets.db is locked")).toBeTruthy();
    expect(screen.queryByTestId("loading")).toBeNull();
    expect(screen.queryByTestId("empty")).toBeNull();
    await act(async () => { window.history.replaceState(null, "", "/memory"); window.dispatchEvent(new PopStateEvent("popstate")); });
    const memNote = await screen.findByTestId("error-note");
    expect(within(memNote).getByText("Not linked · open the URL the server printed")).toBeTruthy();
    expect(screen.queryByTestId("empty")).toBeNull();
  });

  it("Board: an answer with no tickets shows the dashed empty card", async () => {
    stubFetch((path) => (path.startsWith("/api/tickets") ? { tickets: [], total: 0, findings_summary: { open: 0, tickets: 0, top: [], closed_looking: [] } } : undefined));
    window.history.replaceState(null, "", "/board?project=alpha");
    render(<App />);
    expect((await screen.findByTestId("empty")).textContent).toBe("No tickets in alpha");
  });
});

describe("keepProductName", () => {
  it("wraps every simplex_mind in a no-uppercase span and leaves other text as it is", () => {
    const { container } = render(<div style={{ textTransform: "uppercase" }}>{keepProductName("simplex_mind · cannot load simplex_mind/x")}</div>);
    const spans = [...container.querySelectorAll("[data-product-name]")] as HTMLElement[];
    expect(spans.map((s) => [s.textContent, getComputedStyle(s).textTransform])).toEqual([["simplex_mind", "none"], ["simplex_mind", "none"]]);
    expect(container.textContent).toBe("simplex_mind · cannot load simplex_mind/x");
    expect(keepProductName("no name here")).toBe("no name here");
  });
});
