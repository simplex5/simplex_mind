import { afterEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import * as api from "../api";
import { App } from "../App";
import type { MemoryEntryFull, Overview, Project, Ticket, TicketStatus } from "../api/types";
import { SEARCH_DEBOUNCE_MS } from "./MemoryScreen";
import { splitNotes } from "./BoardScreen";
import { PROJECT_SORTS } from "./OverviewScreen";
import { IMPORTANCE_BANDS } from "./MemoryScreen";
import { keepProductName } from "../shell/productName";
import type { IssueProject, RoundsTicket, SessionList } from "../api/types";
import { FilterRow, type FilterVariable } from "./filters";
import { issueFilters } from "../issues/model";
import { queueFilters, stepFilters } from "../verify/model";
import { captureFilters } from "../captures/model";
import { pickerFilters, roundFilters, type RoundView } from "../rounds/model";
import { projectFilter } from "../sessions/model";
import { projectFilter as notesProjectFilter } from "../notes/model";
import { docFilters } from "../docs/model";
import { reviewFilters } from "./memoryReview";
import type { ReviewItem } from "../api/types";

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
  { name: "simplex_mind", path: "/home/u/projects/simplex_mind", prefix: "SIMP", branch: "master", active: false, checklists_enabled: true, path_exists: true,
    created_at: "2026-06-01T00:00:00Z", modified_at: "2026-10-16T12:00:00Z", dates_estimated: false },
  { name: "alpha", path: "/home/u/projects/alpha", prefix: "ALPH", branch: "alpha-branch", active: true, checklists_enabled: true, path_exists: true,
    created_at: "2026-09-01T00:00:00Z", modified_at: "2026-10-01T00:00:00Z", dates_estimated: false },
  { name: "gone", path: "/home/u/projects/gone", prefix: "GONE", branch: "gone-branch", active: false, checklists_enabled: true, path_exists: false,
    created_at: null, modified_at: null, dates_estimated: false },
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
    const label = await screen.findByTestId("overview-label");
    await waitFor(() => expect(label.textContent).toBe("simplex_mind · alpha"));
    const name = label.querySelector("[data-product-name]") as HTMLElement;
    expect(name.textContent).toBe("simplex_mind");
    // The label's uppercase is an inline style, which jsdom does inherit in getComputedStyle: with the
    // span's own style removed this reads "uppercase" and fails (checked, F14). A Badge's uppercase is
    // a CSS class, which vitest does not load; there only the inline style can prove it (captures.test).
    expect(name.style.textTransform).toBe("none");
    expect(getComputedStyle(name).textTransform).toBe("none");
    expect(getComputedStyle(label).textTransform).toBe("uppercase");
  });

  it("draws a card per registered project; a missing folder is a dashed FOLDER MISSING card without counts or links (R-D13)", async () => {
    stubFetch(() => undefined);
    window.history.replaceState(null, "", "/overview");
    render(<App />);
    const gone = await screen.findByTestId("project-card-gone");
    // the default sort is Name (A–Z), DASH-D1-015
    expect(screen.getAllByTestId(/^project-card-/).map((n) => n.dataset.testid)).toEqual(["project-card-alpha", "project-card-gone", "project-card-simplex_mind"]);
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
  // a project ticket whose checklist the brain accepted under its own root (cross-project case, R-D15)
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
  if (path === "/api/tickets/SIMP-D1-004") return { ...TICKETS[3], description: "Four.", notes: null, findings: [] };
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
    expect(screen.getByText(/^9 tickets · 0k tokens · drag cards between columns$/)).toBeTruthy();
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
    stubFetch((path) => (path === "/api/tickets?meta=1" ? { tickets: TICKETS, total: 2312, findings_summary: { open: 0, tickets: 0, top: [], closed_looking: [] } } : undefined));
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
    await act(async () => { fireEvent.click(within(panel).getByRole("button", { name: "Close" })); });
    await waitFor(() => expect(screen.queryByTestId("ticket-panel")).toBeNull());   // a step back (F15)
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
    await waitFor(() => expect(calls.some((c) => c.path === "/api/tickets?project=x&meta=1")).toBe(true));
    expect(calls.some((c) => c.path === "/api/tickets?meta=1")).toBe(false);
  });

  it("the project select and a PROJECTS nav item both set ?project= and the API call follows", async () => {
    const calls = stubFetch(tickets);
    window.history.replaceState(null, "", "/board");
    render(<App />);
    await screen.findByTestId("card-SIMP-D1-001");
    await act(async () => { fireEvent.change(screen.getByLabelText("Project"), { target: { value: "alpha" } }); });
    expect(window.location.search).toBe("?project=alpha");
    await waitFor(() => expect(calls.some((c) => c.path === "/api/tickets?project=alpha&meta=1")).toBe(true));
    window.history.replaceState(null, "", "/overview");
    await act(async () => { window.dispatchEvent(new PopStateEvent("popstate")); });
    const item = await screen.findByRole("button", { name: /^simplex_mind/ });
    await act(async () => { fireEvent.click(item); });
    expect(window.location.pathname + window.location.search).toBe("/board?project=simplex_mind");
    await waitFor(() => expect(calls.some((c) => c.path === "/api/tickets?project=simplex_mind&meta=1")).toBe(true));
  });

  it("an Overview card's Checklists link opens the list filtered to that project", async () => {
    stubFetch((path) => (path === "/api/checklists" ? [
      { project: "alpha", name: "01-2026-10-16_a-manual-tests.md", date: "2026-10-16", path_rel: "testing/2026-10-16/01-2026-10-16_a-manual-tests.md", pending: true, ticket_ids: [], round_ticket_ids: [], verified_against: null, commits_since: null, cites_closed: null, reviewed_exists: false, checklists_enabled: true },
      { project: "simplex_mind", name: "02-2026-10-16_b-manual-tests.md", date: "2026-10-16", path_rel: "testing/2026-10-16/02-2026-10-16_b-manual-tests.md", pending: true, ticket_ids: [], round_ticket_ids: [], verified_against: null, commits_since: null, cites_closed: null, reviewed_exists: false, checklists_enabled: true },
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

/** The brain's text id of fixture entry n (SIMP-D1-180). */
const M = (n: number) => "SIMP-M-T9-" + String(n).padStart(3, "0");

function mem(n: number, over: Partial<MemoryEntryFull> = {}): MemoryEntryFull {
  return { id: M(n), type: "decision", importance: 8, scope: "you", content: "Memory " + n + " first line\nsecond line", tags: ["project:x", "SIMP-D1-0" + n], created_at: "2026-10-16 10:00:00",
    superseded_by: null, ticket_ids: ["SIMP-D1-0" + n], source: "session", confidence: null, updated_at: null, is_active: 1, expires_at: null, has_embedding: true, ...over };
}

function memory(path: string): unknown {
  if (path.startsWith("/api/memory?")) {
    const p = new URLSearchParams(path.split("?")[1]);
    const offset = Number(p.get("offset"));
    const page = Array.from({ length: Math.max(0, Math.min(51, offset + Number(p.get("limit"))) - offset) }, (_, i) => mem(offset + i + 1));
    return { entries: page, total: 51 };
  }
  if (path === "/api/memory/" + M(5)) return { entry: mem(5, { is_active: 1 }), predecessors: [mem(3, { is_active: 0, superseded_by: M(5) })], successors: [mem(7)], tree_paths: [] };
  if (path === "/api/memory/" + M(7)) return { entry: mem(7, { content: "Seven is here", has_embedding: undefined }), predecessors: [mem(5)], successors: [], tree_paths: ["simplex_mind/ui"] };
  return undefined;
}

const memoryCalls = (calls: Call[]) => calls.filter((c) => c.path.startsWith("/api/memory?")).map((c) => c.path);

describe("Memory", () => {
  it("searches once, 300 ms after the last keystroke", async () => {
    const calls = stubFetch(memory);
    window.history.replaceState(null, "", "/memory");
    render(<App />);
    await screen.findByTestId("memory-row-" + M(1));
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
    await screen.findByTestId("memory-row-" + M(1));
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

  it("maps the scope select and one type chip to scope= and type=, in the URL too", async () => {
    const calls = stubFetch(memory);
    window.history.replaceState(null, "", "/memory");
    render(<App />);
    await screen.findByTestId("memory-row-" + M(1));
    await waitFor(() => expect(screen.getByRole("option", { name: "alpha" })).toBeTruthy());
    await act(async () => { fireEvent.change(screen.getByLabelText("Scope"), { target: { value: "you" } }); });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Add Type decision" })); });
    expect(memoryCalls(calls).slice(-2)).toEqual(["/api/memory?scope=you&limit=50&offset=0", "/api/memory?scope=you&type=decision&limit=50&offset=0"]);
    expect(window.location.search).toBe("?scope=you&type=decision");
    await act(async () => { fireEvent.change(screen.getByLabelText("Scope"), { target: { value: "*" } }); });
    expect(memoryCalls(calls).at(-1)).toBe("/api/memory?type=decision&limit=50&offset=0");
  });

  it("opens an entry from the list, then a chain row loads that id", async () => {
    const calls = stubFetch(memory);
    window.history.replaceState(null, "", "/memory");
    render(<App />);
    const row = await screen.findByTestId("memory-row-" + M(5));
    expect(row.getAttribute("data-focus")).toBe("inset");   // a full-width row in a scrolling list: its focus ring is drawn inside (DASH-D1-041)
    await act(async () => { fireEvent.click(row); });
    expect(window.location.search).toBe("?id=" + M(5));
    const detail = await screen.findByTestId("memory-detail");
    expect(within(detail).getByTestId("memory-content").textContent).toBe("Memory 5 first line\nsecond line");
    expect(within(detail).getByText("Unfiled")).toBeTruthy();
    expect(within(detail).getByText("Embedding").nextElementSibling?.textContent).toBe("yes");
    expect(within(detail).getByTestId("chain-" + M(3)).textContent).toBe(M(3) + "Memory 3 first line");
    await act(async () => { fireEvent.click(within(detail).getByTestId("chain-" + M(7))); });
    expect(window.location.search).toBe("?id=" + M(7));
    expect(await screen.findByText("Seven is here")).toBeTruthy();
    expect(screen.getByText("simplex_mind/ui")).toBeTruthy();
    expect(screen.getByText("Embedding").nextElementSibling?.textContent).toBe("no");   // no has_embedding key: none stored
    // Needs review's count (DASH-D1-034) is read on its own path; the details are read once each
    expect(calls.filter((c) => c.path.startsWith("/api/memory/") && c.path !== "/api/memory/review").map((c) => c.path)).toEqual(["/api/memory/" + M(5), "/api/memory/" + M(7)]);
    expect(api.apiPost).not.toHaveBeenCalled();
  });

  it("loads the next 50 with offset", async () => {
    const calls = stubFetch(memory);
    window.history.replaceState(null, "", "/memory");
    render(<App />);
    await screen.findByTestId("memory-row-" + M(50));
    expect(screen.getByText("51 entries")).toBeTruthy();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Load more" })); });
    expect(await screen.findByTestId("memory-row-" + M(51))).toBeTruthy();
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
      if (path === "/api/tickets?meta=1") return fail ? json({ error: "tickets.db is locked" }, 500) : new Promise<Response>(() => undefined);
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
    expect(spans.map((s) => [s.textContent, s.style.textTransform, getComputedStyle(s).textTransform])).toEqual([["simplex_mind", "none", "none"], ["simplex_mind", "none", "none"]]);
    expect(container.textContent).toBe("simplex_mind · cannot load simplex_mind/x");
    expect(keepProductName("no name here")).toBe("no name here");
  });
});

describe("Project chips keep the project's own case (DASH-D1-045, R-D12)", () => {
  const projects: IssueProject[] = [{ name: "simplex_mind", branch: null, commit: null }];
  const tables: [string, readonly FilterVariable<never>[]][] = [
    ["Issues", issueFilters([], projects) as FilterVariable<never>[]],
    ["Verify queue", queueFilters([], projects) as FilterVariable<never>[]],
    ["Verify steps", stepFilters([], projects) as FilterVariable<never>[]],
    ["Captures", captureFilters([], projects, new Date()) as FilterVariable<never>[]],
    ["Rounds", roundFilters([{ project: "simplex_mind" } as RoundView]) as FilterVariable<never>[]],
    ["Rounds picker", pickerFilters([{ project: "simplex_mind" } as RoundsTicket]) as FilterVariable<never>[]],
    ["Sessions", [projectFilter({ projects: [{ name: "simplex_mind" }, { name: null }] } as SessionList, new URLSearchParams())] as FilterVariable<never>[]],
    ["Notes", [notesProjectFilter(["simplex_mind"])] as FilterVariable<never>[]],
    ["Docs", docFilters([], ["simplex_mind"], true) as FilterVariable<never>[]],
  ];
  it.each(tables)("%s: the chip reads simplex_mind inside the uppercase chip style, chosen or not", (_screen, variables) => {
    const key = variables.find((v) => v.label === "Project")?.key as string;
    const { container, unmount } = render(<FilterRow variables={variables} query={new URLSearchParams()} />);
    const add = screen.getByRole("button", { name: "Add Project simplex_mind" });
    const own = add.querySelector("[data-own-case]") as HTMLElement | null;
    // The `+ value` chip is kitMono, an inline uppercase that jsdom inherits: without the own-case
    // span the chip's text node takes it and this reads "uppercase".
    expect(getComputedStyle(add).textTransform).toBe("uppercase");
    expect(own?.textContent).toBe("+ simplex_mind");
    expect(getComputedStyle(own as HTMLElement).textTransform).toBe("none");
    unmount();
    render(<FilterRow variables={variables} query={new URLSearchParams({ [key]: "simplex_mind" })} />);
    const tag = container.ownerDocument.querySelector("[data-chosen] [data-own-case]") as HTMLElement | null;
    expect(tag?.textContent).toBe("simplex_mind");
  });

  it("Needs review: a project scope chip keeps its case, you keeps the uppercase style", () => {
    const items = [{ scope: "simplex_mind" }, { scope: "you" }] as ReviewItem[];
    render(<FilterRow variables={reviewFilters(items, new URLSearchParams(), new Date())} query={new URLSearchParams()} />);
    expect(screen.getByRole("button", { name: "Add Scope simplex_mind" }).querySelector("[data-own-case]")?.textContent).toBe("+ simplex_mind");
    expect(screen.getByRole("button", { name: "Add Scope you" }).querySelector("[data-own-case]")).toBeNull();
  });

  it("leaves a chip that is not a name in the uppercase style (Sessions' No project, an Issues severity)", () => {
    render(<FilterRow variables={[projectFilter({ projects: [{ name: null }] } as SessionList, new URLSearchParams())]} query={new URLSearchParams()} />);
    expect(screen.getByRole("button", { name: "Add Project No project" }).querySelector("[data-own-case]")).toBeNull();
    render(<FilterRow variables={issueFilters([], projects)} query={new URLSearchParams()} />);
    expect(screen.getByRole("button", { name: "Add Severity blocker" }).querySelector("[data-own-case]")).toBeNull();
  });
});

// -- navigation (DASH-D1-005 F13, memory #381): the view is in the URL, Back returns to it

const search = () => Object.fromEntries(new URLSearchParams(window.location.search));
const cardIds = () => screen.queryAllByTestId(/^card-/).map((n) => n.dataset.testid?.slice(5));
const back = () => screen.getByTestId("back");

/** The Board of the user's scenario: alpha, a search, X's panel open, scrolled down. */
async function boardInScenario(): Promise<void> {
  stubFetch(tickets);
  window.history.replaceState(null, "", "/board");
  render(<App />);
  await screen.findByTestId("card-SIMP-D1-001");
  await act(async () => { fireEvent.change(screen.getByLabelText("Project"), { target: { value: "alpha" } }); });
  for (const v of ["d", "d1", "d1-", "d1-0", "d1-00"]) fireEvent.change(screen.getByLabelText("Filter"), { target: { value: v } });
  await screen.findByTestId("card-SIMP-D1-004");
  screen.getByTestId("board").scrollTop = 240;
  fireEvent.click(screen.getByTestId("card-SIMP-D1-004"));
  const panel = await screen.findByTestId("ticket-panel");
  await act(async () => { fireEvent.click(await within(panel).findByRole("button", { name: "Open checklist" })); });
  expect(window.location.pathname).toBe("/checklists/simplex_mind/2026-10-16/01-2026-10-16_x-manual-tests.md");
  expect(screen.queryByTestId("board")).toBeNull();
}

async function expectScenarioBoard(): Promise<void> {
  await waitFor(() => expect(window.location.pathname).toBe("/board"));
  expect(search()).toEqual({ project: "alpha", q: "d1-00", ticket: "SIMP-D1-004" });
  expect((screen.getByLabelText("Project") as HTMLSelectElement).value).toBe("alpha");
  expect((screen.getByLabelText("Filter") as HTMLInputElement).value).toBe("d1-00");
  expect(within(await screen.findByTestId("ticket-panel")).getByText("SIMP-D1-004")).toBeTruthy();
  await waitFor(() => expect(screen.getByTestId("board").scrollTop).toBe(240));   // restored once the tickets rendered
  expect(cardIds()).toContain("SIMP-D1-004");
  expect(cardIds().every((id) => id?.toLowerCase().includes("d1-00"))).toBe(true);
}

describe("Back navigation", () => {
  it("the user's scenario: Board on alpha with a search, a ticket's panel, Open checklist, Back - all as it was, scroll too", async () => {
    await boardInScenario();
    await act(async () => { fireEvent.click(back()); });
    await expectScenarioBoard();
  });

  it("the browser's own back (popstate) restores the same state as the button", async () => {
    await boardInScenario();
    await act(async () => { window.history.back(); });
    await expectScenarioBoard();
  });

  it("typing five characters in the search adds no history entry; opening a ticket adds one", async () => {
    stubFetch(tickets);
    window.history.replaceState(null, "", "/board");
    render(<App />);
    await screen.findByTestId("card-SIMP-D1-001");
    // jsdom shares one session history across tests, so entries are counted as pushes
    const pushes = vi.spyOn(window.history, "pushState");
    for (const v of ["t", "ti", "tit", "titl", "title"]) fireEvent.change(screen.getByLabelText("Filter"), { target: { value: v } });
    expect(search()).toEqual({ q: "title" });
    expect(pushes).toHaveBeenCalledTimes(0);
    expect(screen.queryByTestId("back")).toBeNull();          // nothing to go back to, and no subsection
    fireEvent.click(screen.getByTestId("card-SIMP-D1-001"));
    expect(pushes).toHaveBeenCalledTimes(1);
    expect(window.history.state.depth).toBe(1);
    expect(search()).toEqual({ q: "title", ticket: "SIMP-D1-001" });
    expect(screen.getByTestId("back")).toBeTruthy();
    fireEvent.click(screen.getByTestId("card-SIMP-D1-001"));  // the panel already open: no second entry
    expect(pushes).toHaveBeenCalledTimes(1);
    pushes.mockRestore();
    await act(async () => { fireEvent.click(back()); });
    await waitFor(() => expect(screen.queryByTestId("ticket-panel")).toBeNull());
    expect(search()).toEqual({ q: "title" });
  });

  it("Back with no in-app history goes to the parent in place, the filters kept", async () => {
    stubFetch(tickets);
    window.history.replaceState(null, "", "/board?project=alpha&q=simp&priority=critical,low&ticket=SIMP-D1-001");
    render(<App />);
    expect(await screen.findByTestId("ticket-panel")).toBeTruthy();
    const pushes = vi.spyOn(window.history, "pushState");
    const backs = vi.spyOn(window.history, "back");
    await act(async () => { fireEvent.click(back()); });
    expect(window.location.pathname + window.location.search).toBe("/board?project=alpha&q=simp&priority=critical,low");
    expect([pushes.mock.calls.length, backs.mock.calls.length]).toEqual([0, 0]);   // the parent replaced the deep link
    pushes.mockRestore();
    backs.mockRestore();
    expect(screen.queryByTestId("ticket-panel")).toBeNull();
    expect(screen.queryByTestId("back")).toBeNull();
    expect(cardIds()).toEqual(["SIMP-D1-001", "SIMP-D1-003"]);
  });

  it("a deep link to a checklist goes Back to that project's checklist list", async () => {
    stubFetch(() => undefined);
    window.history.replaceState(null, "", "/checklists/alpha/2026-10-16/01-2026-10-16_x-manual-tests.md");
    render(<App />);
    await act(async () => { fireEvent.click(back()); });
    expect(window.location.pathname + window.location.search).toBe("/checklists?project=alpha");
  });

  it("Memory: open an entry, then Back - the list with its filters, the selection cleared", async () => {
    stubFetch(memory);
    window.history.replaceState(null, "", "/memory?scope=you&type=decision");
    render(<App />);
    fireEvent.click(await screen.findByTestId("memory-row-" + M(5)));
    expect(search()).toEqual({ scope: "you", type: "decision", id: M(5) });
    expect(await screen.findByTestId("memory-detail")).toBeTruthy();
    screen.getByTestId("memory-list").scrollTop = 300;
    // a chain link followed from inside 5 is a step of its own (F19): Back shows 5, Back again the list
    await act(async () => { fireEvent.click(await screen.findByTestId("chain-" + M(7))); });
    expect(search()).toEqual({ scope: "you", type: "decision", id: M(7) });
    expect(await screen.findByText("Seven is here")).toBeTruthy();
    await act(async () => { fireEvent.click(back()); });
    await waitFor(() => expect(search()).toEqual({ scope: "you", type: "decision", id: M(5) }));
    expect(within(await screen.findByTestId("memory-detail")).getByTestId("memory-content").textContent).toBe("Memory 5 first line\nsecond line");
    await act(async () => { fireEvent.click(back()); });
    await waitFor(() => expect(search()).toEqual({ scope: "you", type: "decision" }));
    expect(await screen.findByTestId("no-selection")).toBeTruthy();
    expect((screen.getByLabelText("Scope") as HTMLSelectElement).value).toBe("you");
    expect(within(screen.getByTestId("filter-type")).getAllByText("decision")).toHaveLength(1);
  });

  it("Memory: a search still waiting on its debounce is in the list entry Back returns to", async () => {
    stubFetch(memory);
    window.history.replaceState(null, "", "/memory");
    render(<App />);
    await screen.findByTestId("memory-row-" + M(5));
    fireEvent.change(screen.getByLabelText("Search"), { target: { value: "first" } });
    fireEvent.click(screen.getByTestId("memory-row-" + M(5)));      // before the 300 ms are up
    expect(search()).toEqual({ q: "first", id: M(5) });
    await act(async () => { fireEvent.click(back()); });
    await waitFor(() => expect(search()).toEqual({ q: "first" }));
  });

  it("restores the Memory list's scroll on Back from another screen", async () => {
    stubFetch(memory);
    window.history.replaceState(null, "", "/memory?q=line");
    render(<App />);
    await screen.findByTestId("memory-row-" + M(40));
    screen.getByTestId("memory-list").scrollTop = 410;
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: /^Board/ })); });
    await screen.findByTestId("board");
    await act(async () => { fireEvent.click(back()); });
    await screen.findByTestId("memory-row-" + M(40));
    await waitFor(() => expect(screen.getByTestId("memory-list").scrollTop).toBe(410));
    expect(search()).toEqual({ q: "line" });
  });
});

describe("Board filters by variables (DASH-D1-013)", () => {
  it("chips set and clear their URL params, in the table's order", async () => {
    stubFetch(tickets);
    window.history.replaceState(null, "", "/board");
    render(<App />);
    await screen.findByTestId("card-SIMP-D1-001");
    const pushes = vi.spyOn(window.history, "pushState");
    fireEvent.click(screen.getByRole("button", { name: "Add Priority Low" }));
    fireEvent.click(screen.getByRole("button", { name: "Add Priority Critical" }));
    fireEvent.click(screen.getByRole("button", { name: "Add Type Bug" }));
    expect(window.location.search).toBe("?priority=critical,low&type=bug");
    expect(pushes).toHaveBeenCalledTimes(0);
    pushes.mockRestore();
    fireEvent.click(screen.getByRole("button", { name: "Remove Priority Critical" }));
    expect(window.location.search).toBe("?priority=low&type=bug");
    fireEvent.click(screen.getByRole("button", { name: "Remove Priority Low" }));
    fireEvent.click(screen.getByRole("button", { name: "Remove Type Bug" }));
    expect(window.location.search).toBe("");
  });

  it("OR within a group, AND across groups; the column counts follow", async () => {
    stubFetch((path) => (path === "/api/tickets?meta=1" ? { tickets: [
      ticket("T-1", "open", { priority: "critical", ticket_type: "bug" }),
      ticket("T-2", "open", { priority: "high", ticket_type: "feature" }),
      ticket("T-3", "in_progress", { priority: "high", ticket_type: "bug" }),
      ticket("T-4", "open", { priority: "low", ticket_type: "bug" }),
      ticket("T-5", "blocked", { priority: "medium", ticket_type: "task" }),
    ], total: 5, findings_summary: { open: 0, tickets: 0, top: [], closed_looking: [] } } : undefined));
    window.history.replaceState(null, "", "/board?priority=critical,high");
    render(<App />);
    await screen.findByTestId("card-T-1");
    expect(cardIds()).toEqual(["T-1", "T-2", "T-3"]);                     // critical OR high
    expect(screen.getByTestId("count-open").textContent).toBe("2");
    fireEvent.click(screen.getByRole("button", { name: "Add Type Bug" }));
    expect(cardIds()).toEqual(["T-1", "T-3"]);                            // (critical OR high) AND bug
    expect([screen.getByTestId("count-open").textContent, screen.getByTestId("count-in_progress").textContent, screen.getByTestId("count-blocked").textContent]).toEqual(["1", "1", "0"]);
    expect(screen.getByText(/^2 tickets · /)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Add Type Task" }));
    expect(cardIds()).toEqual(["T-1", "T-3"]);                            // bug OR task, still AND the priority
    fireEvent.click(screen.getByRole("button", { name: "Remove Priority Critical" }));
    fireEvent.click(screen.getByRole("button", { name: "Remove Priority High" }));
    expect(cardIds()).toEqual(["T-1", "T-4", "T-3", "T-5"]);              // bug OR task, any priority (Open, In progress, Blocked)
  });

  it("choosing type Consideration shows them without the toggle", async () => {
    stubFetch(tickets);
    window.history.replaceState(null, "", "/board");
    render(<App />);
    await screen.findByTestId("card-SIMP-D1-001");
    expect(screen.getByTestId("considerations-toggle")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Add Type Consideration" }));
    expect(cardIds()).toEqual(["SIMP-D1-010"]);
    expect(screen.queryByTestId("considerations-toggle")).toBeNull();
  });

  it("the considerations toggle is in the URL (considerations=1), so Back and a reload keep it", async () => {
    stubFetch(tickets);
    window.history.replaceState(null, "", "/board");
    const { unmount } = render(<App />);
    await screen.findByTestId("card-SIMP-D1-001");
    fireEvent.click(screen.getByTestId("considerations-toggle"));
    expect(search()).toEqual({ considerations: "1" });
    unmount();
    render(<App />);                                                       // a reload reads the same URL
    expect(await screen.findByTestId("card-SIMP-D1-010")).toBeTruthy();
  });

  it("the filters survive Back and a reload", async () => {
    stubFetch(tickets);
    window.history.replaceState(null, "", "/board");
    const { unmount } = render(<App />);
    await screen.findByTestId("card-SIMP-D1-001");
    fireEvent.click(screen.getByRole("button", { name: "Add Priority Low" }));
    fireEvent.click(screen.getByRole("button", { name: "Add Priority Critical" }));
    expect(cardIds()).toEqual(["SIMP-D1-001", "SIMP-D1-003"]);
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: /^Memory/ })); });
    await screen.findByTestId("memory-list");
    await act(async () => { fireEvent.click(back()); });
    await screen.findByTestId("card-SIMP-D1-001");
    expect(window.location.search).toBe("?priority=critical,low");
    expect(cardIds()).toEqual(["SIMP-D1-001", "SIMP-D1-003"]);
    expect(within(screen.getByTestId("filter-priority")).getAllByText(/^(Critical|Low)$/).map((n) => n.closest("[data-chosen]") !== null)).toEqual([true, true]);
    unmount();
    render(<App />);
    await screen.findByTestId("card-SIMP-D1-001");
    expect(cardIds()).toEqual(["SIMP-D1-001", "SIMP-D1-003"]);
  });
});

// Memory entries 1..12: the types in turn, importance 1..12 capped at 10.
const KINDS = ["fact", "preference", "event", "insight", "task", "relationship", "decision"] as const;
const VARIED = Array.from({ length: 12 }, (_, i) => mem(i + 1, { type: KINDS[i % 7], importance: Math.min(i + 1, 10) }));

function variedMemory(path: string): unknown {
  if (path.startsWith("/api/memory?")) {
    const p = new URLSearchParams(path.split("?")[1]);
    const rows = VARIED.filter((m) => !p.get("type") || m.type === p.get("type"));
    return { entries: rows.slice(Number(p.get("offset"))), total: rows.length };
  }
  return memory(path);
}

describe("Memory filters by variables (DASH-D1-014)", () => {
  it("several types and importance bands filter here: OR within a group, AND across", async () => {
    const calls = stubFetch(variedMemory);
    window.history.replaceState(null, "", "/memory");
    render(<App />);
    await screen.findByTestId("memory-row-" + M(12));
    const rows = () => screen.queryAllByTestId(/^memory-row-/).map((n) => Number(n.dataset.testid?.slice(-3)));   // the n of M(n)
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Add Type fact" })); });
    await waitFor(() => expect(rows()).toEqual([1, 8]));                   // one type: the server's type=
    expect(memoryCalls(calls).at(-1)).toBe("/api/memory?type=fact&limit=50&offset=0");
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Add Type decision" })); });
    await waitFor(() => expect(rows()).toEqual([1, 7, 8]));                // fact OR decision, filtered here
    expect(memoryCalls(calls).at(-1)).toBe("/api/memory?limit=0&offset=0");
    expect(window.location.search).toBe("?type=fact,decision");
    expect(screen.getByText("3 entries")).toBeTruthy();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Add Importance 7-8" })); });
    await waitFor(() => expect(rows()).toEqual([7, 8]));                   // AND importance 7-8
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Add Importance 1-3" })); });
    await waitFor(() => expect(rows()).toEqual([1, 7, 8]));                // 1-3 OR 7-8
    expect(window.location.search).toBe("?type=fact,decision&imp=1-3,7-8");
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Remove Type fact" })); });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Remove Type decision" })); });
    await waitFor(() => expect(rows()).toEqual([1, 2, 3, 7, 8]));          // a band alone is filtered here too
    expect(memoryCalls(calls).at(-1)).toBe("/api/memory?limit=0&offset=0");
    expect(IMPORTANCE_BANDS.map((b) => b.value)).toEqual(["1-3", "4-6", "7-8", "9-10"]);
  });

  it("filtered here, Load more shows the next 50 of what is left; the search still goes to the server", async () => {
    const many = Array.from({ length: 120 }, (_, i) => mem(i + 1, { type: i % 2 ? "fact" : "decision", importance: 8 }));
    const calls = stubFetch((path) => {
      if (!path.startsWith("/api/memory?")) return undefined;
      const p = new URLSearchParams(path.split("?")[1]);
      return { entries: many.slice(Number(p.get("offset"))), total: many.length };
    });
    window.history.replaceState(null, "", "/memory?q=line&type=fact,decision&imp=7-8");
    render(<App />);
    await screen.findByTestId("memory-row-" + M(50));
    expect(screen.queryByTestId("memory-row-" + M(51))).toBeNull();
    expect(screen.getByText("120 entries")).toBeTruthy();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Load more" })); });
    expect(screen.getByTestId("memory-row-" + M(100))).toBeTruthy();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Load more" })); });
    expect(screen.getByTestId("memory-row-" + M(120))).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Load more" })).toBeNull();
    expect(memoryCalls(calls)).toEqual(["/api/memory?q=line&limit=0&offset=0"]);
  });

  it("the filters survive Back", async () => {
    stubFetch(variedMemory);
    window.history.replaceState(null, "", "/memory?type=decision,preference&imp=7-8,9-10");
    render(<App />);
    await waitFor(() => expect(screen.queryAllByTestId(/^memory-row-/).map((n) => n.dataset.testid)).toEqual(["memory-row-" + M(7), "memory-row-" + M(9)]));
    fireEvent.click(screen.getByTestId("memory-row-" + M(9)));
    expect(search()).toEqual({ type: "decision,preference", imp: "7-8,9-10", id: M(9) });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: /^Board/ })); });
    await screen.findByTestId("board");
    await act(async () => { fireEvent.click(back()); });
    await waitFor(() => expect(search()).toEqual({ type: "decision,preference", imp: "7-8,9-10", id: M(9) }));
    await act(async () => { fireEvent.click(back()); });
    await waitFor(() => expect(search()).toEqual({ type: "decision,preference", imp: "7-8,9-10" }));
    expect(screen.queryAllByTestId(/^memory-row-/).map((n) => n.dataset.testid)).toEqual(["memory-row-" + M(7), "memory-row-" + M(9)]);
  });
});

describe("Memory: Clear all filters (DASH-D1-064)", () => {
  it("drops the chips, the search and the scope; the sort, the view and the open entry stay", async () => {
    stubFetch(memory);
    window.history.replaceState(null, "", "/memory?q=line&scope=alpha&type=fact&imp=7-8&sort=importance&dir=asc&id=" + M(5));
    render(<App />);
    await screen.findByTestId("memory-list");
    expect((screen.getByLabelText("Search") as HTMLInputElement).value).toBe("line");
    expect(screen.getAllByTestId("filter-clear-all")).toHaveLength(1);
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Clear all filters" })); });
    expect(search()).toEqual({ sort: "importance", dir: "asc", id: M(5) });
    expect((screen.getByLabelText("Search") as HTMLInputElement).value).toBe("");
    expect((screen.getByLabelText("Scope") as HTMLSelectElement).selectedOptions[0]?.textContent).toBe("All scopes");
    expect(screen.queryByTestId("filter-clear-all")).toBeNull();
    await act(async () => { await new Promise((r) => setTimeout(r, SEARCH_DEBOUNCE_MS + 50)); });
    expect(search()).toEqual({ sort: "importance", dir: "asc", id: M(5) });        // the emptied box sends no search back
  });

  it("wins over a search still waiting in its debounce: the box empties and the search is never written", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      stubFetch(memory);
      window.history.replaceState(null, "", "/memory?type=fact");
      render(<App />);
      await screen.findByTestId("memory-list");
      fireEvent.change(screen.getByLabelText("Search"), { target: { value: "dash" } });
      await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Clear all filters" })); });
      expect((screen.getByLabelText("Search") as HTMLInputElement).value).toBe("");
      await act(async () => { vi.advanceTimersByTime(SEARCH_DEBOUNCE_MS + 100); });   // past the debounce
      expect(search()).toEqual({});
      expect((screen.getByLabelText("Search") as HTMLInputElement).value).toBe("");
    } finally {
      vi.useRealTimers();
    }
  });

  it("Needs review: drops its own chips and the search, and stays on the view with its sort", async () => {
    stubFetch(memory);
    window.history.replaceState(null, "", "/memory?view=review&q=line&r.type=fact&r.sort=importance&scope=alpha");
    render(<App />);
    await screen.findByTestId("review-list");
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Clear all filters" })); });
    // the All view's scope select is not shown here and does not filter this list: it is left as it is
    expect(search()).toEqual({ view: "review", "r.sort": "importance", scope: "alpha" });
  });
});

describe("Overview sort (DASH-D1-015)", () => {
  const cards = () => screen.getAllByTestId(/^project-card-/).map((n) => n.dataset.testid?.slice(13));

  it("sorts the cards by name, date created and last modified, each way; a project without dates is last", async () => {
    stubFetch(() => undefined);
    window.history.replaceState(null, "", "/overview");
    render(<App />);
    await screen.findByTestId("project-card-gone");
    expect(cards()).toEqual(["alpha", "gone", "simplex_mind"]);            // Name (A–Z) by default
    expect(screen.getByTestId("sort-dir").textContent).toBe("A–Z");
    fireEvent.click(screen.getByTestId("sort-dir"));
    expect(window.location.search).toBe("?dir=desc");
    expect(cards()).toEqual(["simplex_mind", "gone", "alpha"]);
    fireEvent.change(screen.getByLabelText("Sort"), { target: { value: "created" } });
    expect(window.location.search).toBe("?sort=created");                  // a new sort starts in its own direction
    expect(screen.getByTestId("sort-dir").textContent).toBe("Newest first");
    expect(cards()).toEqual(["alpha", "simplex_mind", "gone"]);            // created 09-01, 06-01, none
    fireEvent.click(screen.getByTestId("sort-dir"));
    expect(cards()).toEqual(["simplex_mind", "alpha", "gone"]);            // oldest first; no date still last
    fireEvent.change(screen.getByLabelText("Sort"), { target: { value: "modified" } });
    fireEvent.click(screen.getByTestId("sort-dir"));
    fireEvent.click(screen.getByTestId("sort-dir"));
    expect(window.location.search).toBe("?sort=modified&dir=desc");
    expect(cards()).toEqual(["simplex_mind", "alpha", "gone"]);            // modified 10-16, 10-01, none
    fireEvent.click(screen.getByTestId("sort-dir"));
    expect(cards()).toEqual(["alpha", "simplex_mind", "gone"]);
    expect(PROJECT_SORTS.map((o) => o.label)).toEqual(["Name (A–Z)", "Date created", "Last modified"]);
  });
});

// -- fix round 1: F15 (no dead Back presses), F16 / R-D17 (closing returns to the list as it is now), F18

/** Overview, then the Board through the SideNav: one in-app entry behind the Board. */
async function boardFromOverview(): Promise<void> {
  stubFetch(tickets);
  window.history.replaceState(null, "", "/overview");
  render(<App />);
  await act(async () => { fireEvent.click(await screen.findByRole("button", { name: /^Board/ })); });
  await screen.findByTestId("card-SIMP-D1-001");
}

describe("Closing an item (F15, R-D17)", () => {
  it("open, Close, then Back leaves the screen at once, and repeated cycles leave no dead press", async () => {
    await boardFromOverview();
    const backs = vi.spyOn(window.history, "back");
    for (const id of ["SIMP-D1-001", "SIMP-D1-003", "SIMP-D1-006"]) {
      fireEvent.click(screen.getByTestId("card-" + id));
      const panel = await screen.findByTestId("ticket-panel");
      await act(async () => { fireEvent.click(within(panel).getByRole("button", { name: "Close" })); });
      await waitFor(() => expect(screen.queryByTestId("ticket-panel")).toBeNull());
      expect(window.history.state.depth).toBe(1);                       // the Close stepped back
    }
    expect(backs).toHaveBeenCalledTimes(3);
    backs.mockRestore();
    await act(async () => { fireEvent.click(back()); });
    await waitFor(() => expect(window.location.pathname).toBe("/overview"));   // one press, not four
  });

  it("switching from one open ticket to another swaps the entry, so one Back returns to the board", async () => {
    await boardFromOverview();
    fireEvent.click(screen.getByTestId("card-SIMP-D1-001"));
    fireEvent.click(screen.getByTestId("card-SIMP-D1-003"));
    expect(search()).toEqual({ ticket: "SIMP-D1-003" });
    expect(window.history.state.depth).toBe(2);
    await act(async () => { fireEvent.click(back()); });
    await waitFor(() => expect(screen.queryByTestId("ticket-panel")).toBeNull());
    await act(async () => { fireEvent.click(back()); });
    await waitFor(() => expect(window.location.pathname).toBe("/overview"));
  });

  it("Close on a ticket reached by a direct URL closes it in place", async () => {
    stubFetch(tickets);
    window.history.replaceState(null, "", "/board?q=simp&ticket=SIMP-D1-001");
    render(<App />);
    const panel = await screen.findByTestId("ticket-panel");
    const backs = vi.spyOn(window.history, "back");
    await act(async () => { fireEvent.click(within(panel).getByRole("button", { name: "Close" })); });
    expect(backs).not.toHaveBeenCalled();
    backs.mockRestore();
    expect(window.location.pathname + window.location.search).toBe("/board?q=simp");
    expect(screen.queryByTestId("ticket-panel")).toBeNull();
  });

  it("the Memory entry behaves the same: open, Back, Back leaves Memory; repeated cycles leave no dead press", async () => {
    stubFetch(memory);
    window.history.replaceState(null, "", "/overview");
    render(<App />);
    await act(async () => { fireEvent.click(await screen.findByRole("button", { name: /^Memory/ })); });
    await screen.findByTestId("memory-row-" + M(5));
    for (const id of [5, 7, 9]) {
      fireEvent.click(screen.getByTestId("memory-row-" + M(id)));
      expect(search()).toEqual({ id: M(id) });
      await act(async () => { fireEvent.click(back()); });
      await waitFor(() => expect(search()).toEqual({}));
      expect(await screen.findByTestId("no-selection")).toBeTruthy();
    }
    await act(async () => { fireEvent.click(back()); });
    await waitFor(() => expect(window.location.pathname).toBe("/overview"));
  });

  it("clicking the section already open adds no entry", async () => {
    await boardFromOverview();
    const pushes = vi.spyOn(window.history, "pushState");
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: /^Board/ })); });
    expect(pushes).not.toHaveBeenCalled();
    pushes.mockRestore();
    await act(async () => { fireEvent.click(back()); });
    await waitFor(() => expect(window.location.pathname).toBe("/overview"));
  });

  it("a search, a chip and the scroll changed while a panel is open are kept when Back closes it", async () => {
    await boardFromOverview();
    fireEvent.change(screen.getByLabelText("Filter"), { target: { value: "simp" } });
    fireEvent.click(screen.getByTestId("card-SIMP-D1-001"));
    await screen.findByTestId("ticket-panel");
    for (const v of ["simp-d", "simp-d1"]) fireEvent.change(screen.getByLabelText("Filter"), { target: { value: v } });
    fireEvent.click(screen.getByRole("button", { name: "Add Priority Critical" }));
    screen.getByTestId("board").scrollTop = 330;
    await act(async () => { fireEvent.click(back()); });
    await waitFor(() => expect(screen.queryByTestId("ticket-panel")).toBeNull());
    expect(search()).toEqual({ q: "simp-d1", priority: "critical" });
    expect((screen.getByLabelText("Filter") as HTMLInputElement).value).toBe("simp-d1");
    expect(cardIds()).toEqual(["SIMP-D1-001"]);
    expect(screen.getByTestId("board").scrollTop).toBe(330);
    expect(window.history.state.scroll.board.top).toBe(330);           // kept in the entry, not only on screen
    await act(async () => { fireEvent.click(back()); });
    await waitFor(() => expect(window.location.pathname).toBe("/overview"));
  });

  it("Close keeps them the same way, and the browser's back does too", async () => {
    await boardFromOverview();
    fireEvent.click(screen.getByTestId("card-SIMP-D1-001"));
    const panel = await screen.findByTestId("ticket-panel");
    fireEvent.change(screen.getByLabelText("Filter"), { target: { value: "d1-00" } });
    screen.getByTestId("board").scrollTop = 120;
    await act(async () => { fireEvent.click(within(panel).getByRole("button", { name: "Close" })); });
    await waitFor(() => expect(screen.queryByTestId("ticket-panel")).toBeNull());
    expect([search(), screen.getByTestId("board").scrollTop]).toEqual([{ q: "d1-00" }, 120]);
    fireEvent.click(screen.getByTestId("card-SIMP-D1-003"));
    await screen.findByTestId("ticket-panel");
    fireEvent.change(screen.getByLabelText("Filter"), { target: { value: "d1-003" } });
    await act(async () => { window.history.back(); });
    await waitFor(() => expect(screen.queryByTestId("ticket-panel")).toBeNull());
    expect(search()).toEqual({ q: "d1-003" });
  });

  it("a project switch with a panel open closes it in place; Back then returns to the earlier project", async () => {
    await boardFromOverview();
    fireEvent.click(screen.getByTestId("card-SIMP-D1-001"));
    await screen.findByTestId("ticket-panel");
    await act(async () => { fireEvent.change(screen.getByLabelText("Project"), { target: { value: "alpha" } }); });
    expect(search()).toEqual({ project: "alpha" });
    await act(async () => { fireEvent.click(back()); });
    await waitFor(() => expect(search()).toEqual({}));                     // a real step: the board before the switch
    expect(window.location.pathname).toBe("/board");
  });

  it("leaving to another screen and coming back still restores the screen as it was left", async () => {
    await boardFromOverview();
    fireEvent.change(screen.getByLabelText("Filter"), { target: { value: "simp" } });
    screen.getByTestId("board").scrollTop = 90;
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: /^Memory/ })); });
    await screen.findByTestId("memory-list");
    await act(async () => { fireEvent.click(back()); });
    await waitFor(() => expect(search()).toEqual({ q: "simp" }));
    await waitFor(() => expect(screen.getByTestId("board").scrollTop).toBe(90));
  });
});

describe("Memory rows loaded past the first page (F18)", () => {
  it("Back from another screen loads as many rows as were shown before it puts the scroll back", async () => {
    const calls = stubFetch(memory);
    window.history.replaceState(null, "", "/memory");
    render(<App />);
    await screen.findByTestId("memory-row-" + M(50));
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Load more" })); });
    await screen.findByTestId("memory-row-" + M(51));
    expect(window.history.state.values.memoryRows.rows).toBe(51);
    const list = screen.getByTestId("memory-list");
    list.scrollTop = 5000;
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: /^Board/ })); });
    await screen.findByTestId("board");
    const before = memoryCalls(calls).length;
    await act(async () => { fireEvent.click(back()); });
    await waitFor(() => expect(screen.getByTestId("memory-list").scrollTop).toBe(5000));
    expect(screen.getByTestId("memory-row-" + M(51))).toBeTruthy();             // the rows were there when it was restored
    expect(memoryCalls(calls).slice(before)).toEqual(["/api/memory?limit=51&offset=0"]);   // one call for both pages
    expect(screen.queryByRole("button", { name: "Load more" })).toBeNull();
  });

  it("a filter change starts again at one page", async () => {
    const calls = stubFetch(memory);
    window.history.replaceState(null, "", "/memory");
    render(<App />);
    await screen.findByTestId("memory-row-" + M(50));
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Load more" })); });
    await screen.findByTestId("memory-row-" + M(51));
    await act(async () => { fireEvent.change(screen.getByLabelText("Scope"), { target: { value: "you" } }); });
    expect(memoryCalls(calls).at(-1)).toBe("/api/memory?scope=you&limit=50&offset=0");
  });
});

describe("Links between items (F19)", () => {
  it("list row A, then list row B, then Back shows the list", async () => {
    stubFetch(memory);
    window.history.replaceState(null, "", "/overview");
    render(<App />);
    await act(async () => { fireEvent.click(await screen.findByRole("button", { name: /^Memory/ })); });
    fireEvent.click(await screen.findByTestId("memory-row-" + M(5)));
    fireEvent.click(screen.getByTestId("memory-row-" + M(9)));
    expect(search()).toEqual({ id: M(9) });
    await act(async () => { fireEvent.click(back()); });
    await waitFor(() => expect(search()).toEqual({}));
    expect(await screen.findByTestId("no-selection")).toBeTruthy();
    await act(async () => { fireEvent.click(back()); });
    await waitFor(() => expect(window.location.pathname).toBe("/overview"));
  });

  it("5 -> chain 7 -> Back shows 5 with a filter changed on 7 kept; Forward shows 7 again", async () => {
    stubFetch(memory);
    window.history.replaceState(null, "", "/overview");
    render(<App />);
    await act(async () => { fireEvent.click(await screen.findByRole("button", { name: /^Memory/ })); });
    fireEvent.click(await screen.findByTestId("memory-row-" + M(5)));
    const chain = await screen.findByTestId("chain-" + M(7));   // found outside act: findBy inside act(async) never resolves here
    await act(async () => { fireEvent.click(chain); });
    await screen.findByText("Seven is here");
    expect(window.history.state.depth).toBe(3);                            // Overview, Memory, 5, 7
    await act(async () => { fireEvent.change(screen.getByLabelText("Scope"), { target: { value: "you" } }); });
    await act(async () => { window.history.back(); });                    // the browser's back, as the button
    await waitFor(() => expect(search()).toEqual({ id: M(5), scope: "you" }));
    expect(within(await screen.findByTestId("memory-detail")).getByTestId("memory-content").textContent).toBe("Memory 5 first line\nsecond line");
    await act(async () => { window.history.forward(); });
    await waitFor(() => expect(search().id).toBe(M(7)));
    expect(await screen.findByText("Seven is here")).toBeTruthy();
    await act(async () => { fireEvent.click(back()); });
    await waitFor(() => expect(search().id).toBe(M(5)));
    await act(async () => { fireEvent.click(back()); });
    await waitFor(() => expect(search().id).toBeUndefined());
    await act(async () => { fireEvent.click(back()); });
    await waitFor(() => expect(window.location.pathname).toBe("/overview"));
  });
});
