import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { App } from "../App";
import { TOKEN_KEY } from "../api";
import type { GoalFile, GoalPhase, GoalPhaseStatus, GoalsAnswer, GoalWork } from "../api/types";
import { EMPTY_LINE, NO_PHASE_MATCH, NO_PHASES, NO_WORK, NO_WORK_MATCH } from "./GoalsScreen";
import { PHASE_STATUSES, PHASE_TONE, PHASE_WORD, phaseKey, toggledOpen } from "./model";
import { STATUS_TONE, statusLabel } from "../issues/model";

// Workspace › Goals (DASH-D1-076). The api module is the real one: the read goes through fetch to the
// stub below, which answers GET /api/goals with the fixture (placeholder data, not a real goal.md).

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function work(id: string, over: Partial<GoalWork> = {}): GoalWork {
  return { id, title: "Title of " + id, status: "open", priority: "medium", ticket_type: "task", created_at: "2026-10-10 10:00:00", updated_at: "2026-10-10 10:00:00", findings_open: 0, ...over };
}

function phase(index: number, title: string, status: GoalPhaseStatus, over: Partial<GoalPhase> = {}): GoalPhase {
  return { index, title, description: "", finish_line: null, epic: null, epic_ticket: null, status, done_count: 0, total_count: 0, work: [], ...over };
}

function goal(project: string, over: Partial<GoalFile> = {}): GoalFile {
  return { project, prefix: "TBOT", file: "/p/" + project + "/goal.md", worktree: "/p/" + project, branch: "develop", title: "Goal: the Ship", phases_found: true, phases: [], ...over };
}

const MAP_WORK = [
  work("TBOT-D1-061", { title: "Universe builder from EDGAR", status: "in_progress", priority: "high", ticket_type: "feature", updated_at: "2026-10-20 09:00:00" }),
  work("TBOT-D1-062", { title: "Supplier-link reader", status: "pending_user_verification", priority: "high", ticket_type: "bug", updated_at: "2026-10-12 09:00:00" }),
  work("TBOT-D1-1000", { title: "Customer notes parser", status: "done", priority: "low", ticket_type: "task", updated_at: "2026-10-25 09:00:00" }),
  work("TBOT-D1-999", { title: "Link scorer", status: "done", priority: "medium", ticket_type: "task", updated_at: "2026-10-01 09:00:00" }),
];

const ALPACA = goal("alpaca", {
  branch: "feature/TBOT-D1-053-ship",
  phases: [
    phase(0, "Phase 0, setup.", "done", { epic: "TBOT-D1-060", epic_ticket: { id: "TBOT-D1-060", title: "Setup epic", status: "done", priority: "high" }, done_count: 3, total_count: 3,
      work: [work("TBOT-D1-070", { status: "done" }), work("TBOT-D1-071", { status: "done" }), work("TBOT-D1-072", { status: "done" })] }),
    phase(1, "Phase 1, the map.", "waiting", {
      description: "Universe from EDGAR; supplier links from 10-K customer notes.", finish_line: "you spot-check 30 random links; at least 25 correct.",
      epic: "TBOT-D1-063", epic_ticket: { id: "TBOT-D1-063", title: "The map", status: "in_progress", priority: "high" }, done_count: 2, total_count: 4, work: MAP_WORK,
    }),
    phase(2, "Phase 5, weather.", "no_ticket", { description: "Later." }),
    phase(3, "Phase 6, merged.", "epic_missing", { epic: "TBOT-D1-080", epic_ticket: { id: "TBOT-D1-080", title: "Old epic", status: "merged", priority: "low" } }),
  ],
});
const BETA = goal("beta", { prefix: "BETA", branch: null, title: "Goal: beta", phases: [phase(0, "Phase 1, start.", "not_started", { epic: "BETA-D1-001", epic_ticket: { id: "BETA-D1-001", title: "Start", status: "open", priority: "medium" } })] });
const NOPHASES = goal("gamma", { title: null, phases_found: false });

interface Server { answer: () => Response; calls: string[] }

function server(answer: GoalsAnswer | (() => Response)): Server {
  const srv: Server = { answer: typeof answer === "function" ? answer : () => json(answer), calls: [] };
  vi.stubGlobal("fetch", vi.fn(async (path: string) => {
    srv.calls.push(path);
    if (path === "/api/health") return json({ ok: true, version: "0.1.0", brain_root: "/b", brain_found: true });
    if (path === "/api/projects") return json([]);
    if (path === "/api/overview") return json({ open: 0, awaiting_you: 0, pending_checklists: 0, memories_active: 0, per_project: [], resume_line: null, distill_pending: 0, sweep_pending: 0 });
    if (path === "/api/goals") return srv.answer();
    if (path.startsWith("/api/tickets/")) return json({ error: "not found" }, 404);
    if (path.startsWith("/api/tickets")) return json({ tickets: [], total: 0 });
    return json([]);
  }));
  return srv;
}

function open(path: string) {
  window.history.replaceState(null, "", path);
  render(<App />);
}

const query = () => new URLSearchParams(window.location.search);
const fileOf = (project: string) => "/p/" + project + "/goal.md";
const card = (project: string, file = fileOf(project)) => screen.getByTestId("goal-" + file);
const phaseRow = (project: string, index: number, file = fileOf(project)) => screen.getByTestId("phase-" + phaseKey(project, file, index));
const AL = (index: number) => phaseKey("alpaca", fileOf("alpaca"), index);
/** Open the FILTER WORK controls (closed by default). */
const openWork = () => fireEvent.click(screen.getByTestId("work-controls-toggle"));
const workIds = () => screen.queryAllByTestId(/^work-[A-Z]/).map((r) => r.getAttribute("data-testid")?.slice("work-".length));

beforeEach(() => {
  window.localStorage.setItem(TOKEN_KEY, "tok-9");
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.localStorage.clear();
  window.history.replaceState(null, "", "/");
});

describe("the Goals screen (DASH-D1-076)", () => {
  it("renders a card per goal file and a row per phase with its status word and progress", async () => {
    server({ goals: [ALPACA, BETA], errors: [] });
    open("/goals");
    const alpaca = await screen.findByTestId("goal-" + fileOf("alpaca"));
    expect(alpaca.textContent).toContain("alpaca - Goal: the Ship");
    expect(within(alpaca).getByTestId("goal-where").textContent).toBe("goal.md on feature/TBOT-D1-053-ship");
    // no branch: the file path
    expect(within(card("beta")).getByTestId("goal-where").textContent).toBe("/p/beta/goal.md");
    const words = within(alpaca).getAllByTestId("phase-status").map((b) => b.textContent);
    expect(words).toEqual(["DONE", "AWAITING YOU", "NO TICKET YET", "EPIC NOT FOUND"]);
    expect(within(phaseRow("alpaca", 0)).getByTestId("phase-count").textContent).toBe("3 of 3 done");
    expect(within(phaseRow("alpaca", 1)).getByTestId("phase-count").textContent).toBe("2 of 4 done");
    expect(within(phaseRow("alpaca", 1)).getByRole("progressbar").getAttribute("aria-valuenow")).toBe("2");
    // no work that counts: no count and no bar
    expect(within(phaseRow("alpaca", 2)).queryByTestId("phase-count")).toBeNull();
    expect(within(phaseRow("alpaca", 2)).queryByRole("progressbar")).toBeNull();
    // a merged epic (contract rule 2b): EPIC NOT FOUND with the id beside it
    expect(within(phaseRow("alpaca", 3)).getByTestId("phase-epic").textContent).toBe("TBOT-D1-080");
    // the dropdowns start closed
    expect(screen.queryAllByTestId("phase-detail")).toHaveLength(0);
    expect(screen.getAllByTestId("phase-toggle").every((b) => b.getAttribute("aria-expanded") === "false")).toBe(true);
  });

  it("maps every phase status to its word and tone", () => {
    expect(PHASE_STATUSES.map((s) => [s, PHASE_WORD[s], PHASE_TONE[s]])).toEqual([
      ["no_ticket", "NO TICKET YET", "neutral"], ["epic_missing", "EPIC NOT FOUND", "danger"], ["done", "DONE", "ok"], ["dropped", "WON'T FIX", "neutral"],
      ["waiting", "AWAITING YOU", "info"], ["blocked", "BLOCKED", "warn"], ["in_progress", "IN PROGRESS", "purple"], ["not_started", "NOT STARTED", "neutral"],
    ]);
    // one state, one word and one colour on the screen (review F7, F15): a phase dropped, waiting, blocked or in progress reads as a work row's ticket in that state
    expect([PHASE_WORD.waiting, PHASE_TONE.waiting]).toEqual([statusLabel("pending_user_verification").toUpperCase(), STATUS_TONE.pending_user_verification]);
    expect([PHASE_WORD.blocked, PHASE_TONE.blocked]).toEqual([statusLabel("blocked").toUpperCase(), STATUS_TONE.blocked]);
    expect([PHASE_WORD.dropped, PHASE_TONE.dropped]).toEqual([statusLabel("wont_fix").toUpperCase(), STATUS_TONE.wont_fix]);
    expect([PHASE_WORD.in_progress, PHASE_TONE.in_progress]).toEqual([statusLabel("in_progress").toUpperCase(), STATUS_TONE.in_progress]);
  });

  it("shows each status's word on the screen", async () => {
    server({ goals: [goal("alpaca", { phases: PHASE_STATUSES.map((s, i) => phase(i, "Phase " + i + ".", s)) })], errors: [] });
    open("/goals");
    await screen.findByTestId("goal-" + fileOf("alpaca"));
    const shown = screen.getAllByTestId("phase-status").map((b) => [b.getAttribute("data-status"), b.textContent]);
    expect(shown).toEqual(PHASE_STATUSES.map((s) => [s, PHASE_WORD[s]]));
  });

  it("a phase's toggle opens and closes its dropdown and keeps it in the URL", async () => {
    server({ goals: [ALPACA], errors: [] });
    open("/goals");
    await screen.findByTestId("goal-" + fileOf("alpaca"));
    const row = phaseRow("alpaca", 1);
    const toggle = within(row).getByTestId("phase-toggle");
    fireEvent.click(toggle);
    expect(query().get("open")).toBe(AL(1));
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    const detail = within(row).getByTestId("phase-detail");
    expect(detail.textContent).toContain("Universe from EDGAR; supplier links from 10-K customer notes.");
    expect(within(detail).getByTestId("finish-line").textContent).toBe("Finish lineyou spot-check 30 random links; at least 25 correct.");
    expect(within(detail).getByTestId("ticket-link-TBOT-D1-063").getAttribute("href")).toBe("/board?ticket=TBOT-D1-063");
    // the work rows, in the server's order (priority, then id), each with its status, id, title and priority
    expect(workIds()).toEqual(["TBOT-D1-061", "TBOT-D1-062", "TBOT-D1-999", "TBOT-D1-1000"]);
    const first = screen.getByTestId("work-TBOT-D1-062");
    expect(within(first).getByTestId("work-status").textContent).toBe("Awaiting you");
    expect(first.textContent).toContain("Supplier-link reader");
    expect(within(first).getByTestId("work-priority").textContent).toBe("high");
    // a second phase opens beside it
    fireEvent.click(within(phaseRow("alpaca", 2)).getByTestId("phase-toggle"));
    expect(query().get("open")).toBe(AL(1) + "," + AL(2));
    const weather = within(phaseRow("alpaca", 2)).getByTestId("phase-detail");
    expect(within(weather).queryByTestId("finish-line")).toBeNull();   // finish_line null: left out
    expect(weather.textContent).toContain(NO_WORK);
    // closing: gone from the URL and the screen
    fireEvent.click(toggle);
    expect(query().get("open")).toBe(AL(2));
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    expect(within(row).queryByTestId("phase-detail")).toBeNull();
    fireEvent.click(within(phaseRow("alpaca", 2)).getByTestId("phase-toggle"));
    expect(query().has("open")).toBe(false);
  });

  it("a reload with open= in the URL shows those dropdowns open; a work id opens the ticket on the Board", async () => {
    server({ goals: [ALPACA], errors: [] });
    open("/goals?open=" + AL(1));
    const detail = await screen.findByTestId("phase-detail");
    expect(within(phaseRow("alpaca", 1)).getByTestId("phase-toggle").getAttribute("aria-expanded")).toBe("true");
    await act(async () => {
      fireEvent.click(within(detail).getByTestId("ticket-link-TBOT-D1-061"));
    });
    expect(window.location.pathname).toBe("/board");
    expect(query().get("ticket")).toBe("TBOT-D1-061");
  });

  it("the phase chips filter cards by project and phases by status, in the URL", async () => {
    server({ goals: [ALPACA, BETA], errors: [] });
    open("/goals");
    await screen.findByTestId("goal-" + fileOf("alpaca"));
    fireEvent.click(screen.getByRole("button", { name: "Add Project beta" }));
    expect(query().get("project")).toBe("beta");
    expect(screen.queryByTestId("goal-" + fileOf("alpaca"))).toBeNull();
    expect(card("beta")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Remove Project beta" }));
    fireEvent.click(screen.getByRole("button", { name: "Add Phase status AWAITING YOU" }));
    fireEvent.click(screen.getByRole("button", { name: "Add Phase status DONE" }));
    expect(query().get("phase")).toBe("done,waiting");
    expect(within(card("alpaca")).getAllByTestId("phase-status").map((b) => b.textContent)).toEqual(["DONE", "AWAITING YOU"]);
    // a card none of whose phases match says so
    expect(card("beta").textContent).toContain(NO_PHASE_MATCH);
    // Clear all drops the phase list's chips, project included
    fireEvent.click(screen.getByRole("button", { name: "Add Project alpaca" }));
    const clear = screen.getAllByTestId("filter-clear-all");
    expect(clear).toHaveLength(1);
    fireEvent.click(clear[0] as HTMLElement);
    expect(query().has("phase")).toBe(false);
    expect(query().has("project")).toBe(false);
    expect(within(card("alpaca")).getAllByTestId("phase-status")).toHaveLength(4);
  });

  it("the work chips filter the rows inside every dropdown, in the URL; a phase with none left still shows", async () => {
    server({ goals: [ALPACA], errors: [] });
    open("/goals?open=" + AL(0) + "," + AL(1));
    await screen.findAllByTestId("phase-detail");
    // behind FILTER WORK, closed while the URL sets none
    expect(screen.getByTestId("work-controls-toggle").getAttribute("aria-expanded")).toBe("false");
    expect(screen.queryByRole("button", { name: "Add Status In progress" })).toBeNull();
    openWork();
    expect(screen.getByTestId("work-controls-toggle").getAttribute("aria-expanded")).toBe("true");
    // chips only for the values the work has: no Critical, no Documentation, no Blocked
    expect(screen.queryByRole("button", { name: "Add Priority Critical" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Add Type Documentation" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Add Status Blocked" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Add Status In progress" }));
    expect(query().get("work.status")).toBe("in_progress");
    expect(workIds()).toEqual(["TBOT-D1-061"]);
    // Phase 0's work is all done: the phase stays, with the line
    expect(within(phaseRow("alpaca", 0)).getByTestId("work-none-match").textContent).toBe(NO_WORK_MATCH);
    fireEvent.click(screen.getByRole("button", { name: "Remove Status In progress" }));
    fireEvent.click(screen.getByRole("button", { name: "Add Priority High" }));
    fireEvent.click(screen.getByRole("button", { name: "Add Type Bug" }));
    expect(query().get("work.priority")).toBe("high");
    expect(query().get("work.type")).toBe("bug");
    expect(workIds()).toEqual(["TBOT-D1-062"]);
    expect(screen.getByTestId("work-controls-toggle").textContent).toBe("Filter work · 2");
    // closing hides the controls; the chips stay set
    openWork();
    expect(screen.queryByTestId("work-controls")).toBeNull();
    expect(workIds()).toEqual(["TBOT-D1-062"]);
  });

  it("the work controls open on their own when the URL sets a work chip or a sort other than the default", async () => {
    server({ goals: [ALPACA], errors: [] });
    open("/goals?work.type=bug");
    await screen.findByTestId("goal-" + fileOf("alpaca"));
    expect(screen.getByTestId("work-controls")).toBeTruthy();
    cleanup();
    open("/goals?work.sort=updated");
    await screen.findByTestId("goal-" + fileOf("alpaca"));
    expect(screen.getByTestId("work-controls")).toBeTruthy();
    cleanup();
    open("/goals?work.dir=asc");
    await screen.findByTestId("goal-" + fileOf("alpaca"));
    expect(screen.getByTestId("work-controls")).toBeTruthy();
    cleanup();
    open("/goals?work.sort=priority&work.dir=desc");   // the default, written out
    await screen.findByTestId("goal-" + fileOf("alpaca"));
    expect(screen.queryByTestId("work-controls")).toBeNull();
  });

  it("the always-visible row holds only the phase filters and the sorts", async () => {
    server({ goals: [ALPACA, BETA], errors: [] });
    open("/goals");
    const row = await screen.findByTestId("phase-controls");
    expect(within(row).getAllByRole("group").map((g) => g.getAttribute("aria-label"))).toEqual(["Project", "Phase status"]);
    // only the statuses the phases have: no BLOCKED, DROPPED or IN PROGRESS chip
    expect(within(row).getAllByRole("button", { name: /^Add Phase status / }).map((b) => b.getAttribute("aria-label"))).toEqual([
      "Add Phase status NO TICKET YET", "Add Phase status EPIC NOT FOUND", "Add Phase status DONE", "Add Phase status AWAITING YOU", "Add Phase status NOT STARTED",
    ]);
    expect(within(row).getByRole("combobox", { name: "Sort phases" })).toBeTruthy();
    expect(within(row).getByRole("combobox", { name: "Sort cards" })).toBeTruthy();
    expect(screen.queryByRole("combobox", { name: "Sort work" })).toBeNull();
  });

  it("the phase sort keeps goal.md order by default, and sorts by status or progress, in the URL", async () => {
    const phases = [
      phase(0, "P-a.", "done", { done_count: 2, total_count: 2 }), phase(1, "P-b.", "blocked", { done_count: 1, total_count: 4 }),
      phase(2, "P-c.", "no_ticket"), phase(3, "P-d.", "waiting", { done_count: 3, total_count: 4 }),
    ];
    server({ goals: [goal("alpaca", { phases })], errors: [] });
    open("/goals");
    await screen.findByTestId("goal-" + fileOf("alpaca"));
    const titles = () => screen.getAllByTestId("phase-toggle").map((b) => b.textContent);
    expect(titles()).toEqual(["P-a.", "P-b.", "P-c.", "P-d."]);
    const select = screen.getByRole("combobox", { name: "Sort phases" }) as HTMLSelectElement;
    expect(select.value).toBe("order");
    fireEvent.click(screen.getByTestId("phase.sort-dir"));
    expect(query().get("phase.dir")).toBe("desc");
    expect(titles()).toEqual(["P-d.", "P-c.", "P-b.", "P-a."]);
    fireEvent.change(select, { target: { value: "status" } });
    expect(query().get("phase.sort")).toBe("status");
    expect(titles()).toEqual(["P-d.", "P-b.", "P-c.", "P-a."]);   // awaiting you, blocked, no ticket yet, done
    fireEvent.change(select, { target: { value: "progress" } });
    expect(titles()).toEqual(["P-a.", "P-d.", "P-b.", "P-c."]);   // most done first; no work that counts last
    fireEvent.click(screen.getByTestId("phase.sort-dir"));
    expect(titles()).toEqual(["P-b.", "P-d.", "P-a.", "P-c."]);   // least done first; still last
  });

  it("the goal cards sort by project by default, or by title, in the URL", async () => {
    const zed = goal("zed", { title: "Goal: Alpha" });
    const ant = goal("ant", { title: "Goal: Zulu" });
    const bee = goal("bee", { title: null });
    server({ goals: [zed, ant, bee], errors: [] });
    open("/goals");
    await screen.findByTestId("goal-" + fileOf("zed"));
    const cards = () => screen.getAllByTestId(/^goal-\/p\//).map((c) => c.getAttribute("data-testid"));
    expect(cards()).toEqual(["goal-/p/ant/goal.md", "goal-/p/bee/goal.md", "goal-/p/zed/goal.md"]);
    fireEvent.click(screen.getByTestId("cards.sort-dir"));
    expect(query().get("cards.dir")).toBe("desc");
    expect(cards()).toEqual(["goal-/p/zed/goal.md", "goal-/p/bee/goal.md", "goal-/p/ant/goal.md"]);
    fireEvent.change(screen.getByRole("combobox", { name: "Sort cards" }), { target: { value: "title" } });
    expect(query().get("cards.sort")).toBe("title");
    expect(cards()).toEqual(["goal-/p/zed/goal.md", "goal-/p/ant/goal.md", "goal-/p/bee/goal.md"]);   // no title last
  });

  it("the work sort orders the rows by priority, status, updated or id, with the direction, in the URL", async () => {
    server({ goals: [ALPACA], errors: [] });
    open("/goals?open=" + AL(1));
    await screen.findByTestId("phase-detail");
    openWork();
    const select = screen.getByRole("combobox", { name: "Sort work" }) as HTMLSelectElement;
    expect(select.value).toBe("priority");
    fireEvent.click(screen.getByTestId("work.sort-dir"));
    expect(query().get("work.dir")).toBe("asc");
    expect(workIds()).toEqual(["TBOT-D1-1000", "TBOT-D1-999", "TBOT-D1-061", "TBOT-D1-062"]);
    fireEvent.change(select, { target: { value: "updated" } });
    expect(query().get("work.sort")).toBe("updated");
    expect(query().has("work.dir")).toBe(false);   // a new sort starts in its own direction: newest first
    expect(workIds()).toEqual(["TBOT-D1-1000", "TBOT-D1-061", "TBOT-D1-062", "TBOT-D1-999"]);
    fireEvent.change(select, { target: { value: "status" } });
    expect(workIds()).toEqual(["TBOT-D1-061", "TBOT-D1-062", "TBOT-D1-999", "TBOT-D1-1000"]);
    fireEvent.change(select, { target: { value: "id" } });
    expect(workIds()).toEqual(["TBOT-D1-061", "TBOT-D1-062", "TBOT-D1-999", "TBOT-D1-1000"]);
    fireEvent.click(screen.getByTestId("work.sort-dir"));
    expect(workIds()).toEqual(["TBOT-D1-1000", "TBOT-D1-999", "TBOT-D1-062", "TBOT-D1-061"]);
  });

  it("a phase's epic id is a link only when the ticket exists; a merged epic keeps its link (review F12)", async () => {
    const phases = [
      phase(0, "Phase 0, gone.", "epic_missing", { epic: "TBOT-D1-404" }),
      phase(1, "Phase 1, merged.", "epic_missing", { epic: "TBOT-D1-080", epic_ticket: { id: "TBOT-D1-080", title: "Old epic", status: "merged", priority: "low" } }),
    ];
    server({ goals: [goal("alpaca", { phases })], errors: [] });
    open("/goals?open=" + AL(0) + "," + AL(1));
    await screen.findAllByTestId("phase-detail");
    const gone = within(phaseRow("alpaca", 0)).getByTestId("phase-detail");
    expect(within(gone).getByTestId("epic-id").textContent).toBe("TBOT-D1-404");
    expect(within(gone).queryByRole("link")).toBeNull();
    expect(within(gone).queryByTestId("ticket-link-TBOT-D1-404")).toBeNull();
    const merged = within(phaseRow("alpaca", 1)).getByTestId("phase-detail");
    expect(within(merged).getByTestId("ticket-link-TBOT-D1-080").getAttribute("href")).toBe("/board?ticket=TBOT-D1-080");
    expect(within(merged).queryByTestId("epic-id")).toBeNull();
  });

  it("a value chosen in the URL that the data does not have stays a chip and keeps filtering (review F13)", async () => {
    server({ goals: [ALPACA, BETA], errors: [] });
    open("/goals?phase=blocked&open=" + AL(1) + "&work.priority=critical");
    await screen.findByTestId("goal-" + fileOf("alpaca"));
    // no phase is blocked: the chip stays, chosen, and no phase shows
    expect(screen.getByRole("button", { name: "Remove Phase status BLOCKED" })).toBeTruthy();
    expect(card("alpaca").textContent).toContain(NO_PHASE_MATCH);
    expect(card("beta").textContent).toContain(NO_PHASE_MATCH);
    // an unchosen value the data lacks is still no chip
    expect(screen.queryByRole("button", { name: "Add Phase status DROPPED" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Remove Phase status BLOCKED" }));
    expect(query().has("phase")).toBe(false);
    // no work is critical: the work chip stays and filters every row out
    expect(screen.getByRole("button", { name: "Remove Priority Critical" })).toBeTruthy();
    expect(within(phaseRow("alpaca", 1)).getByTestId("work-none-match").textContent).toBe(NO_WORK_MATCH);
    expect(workIds()).toEqual([]);
    cleanup();
    // a project gone from the answer: its chip stays and no card shows
    open("/goals?project=zeta");
    await screen.findByTestId("phase-controls");
    await waitFor(() => expect(screen.getByRole("button", { name: "Remove Project zeta" })).toBeTruthy());
    expect(screen.queryByTestId("goal-" + fileOf("alpaca"))).toBeNull();
    expect(screen.queryByTestId("goal-" + fileOf("beta"))).toBeNull();
  });

  it("the Filter work button's choice is in the URL, so a reload keeps it (review F14)", async () => {
    server({ goals: [ALPACA], errors: [] });
    open("/goals");
    await screen.findByTestId("goal-" + fileOf("alpaca"));
    openWork();
    expect(query().get("work")).toBe("open");
    expect(screen.getByTestId("work-controls")).toBeTruthy();
    openWork();
    expect(query().get("work")).toBe("closed");
    expect(screen.queryByTestId("work-controls")).toBeNull();
    cleanup();
    open("/goals?work=open");
    await screen.findByTestId("goal-" + fileOf("alpaca"));
    expect(screen.getByTestId("work-controls")).toBeTruthy();
    cleanup();
    // closed by the user, with a work chip set: stays closed, the count on the button
    open("/goals?work=closed&work.type=bug");
    await screen.findByTestId("goal-" + fileOf("alpaca"));
    expect(screen.queryByTestId("work-controls")).toBeNull();
    expect(screen.getByTestId("work-controls-toggle").textContent).toBe("Filter work · 1");
  });

  it("a goal.md with no Phases section says so instead of rows", async () => {
    server({ goals: [NOPHASES], errors: [] });
    open("/goals");
    const gamma = await screen.findByTestId("goal-" + fileOf("gamma"));
    expect(within(gamma).getByTestId("no-phases").textContent).toBe(NO_PHASES);
    expect(within(gamma).queryAllByTestId("phase-toggle")).toHaveLength(0);
  });

  it("shows the empty note when no project has a goal.md", async () => {
    server({ goals: [], errors: [] });
    open("/goals");
    expect((await screen.findByTestId("empty")).textContent).toBe(EMPTY_LINE);
  });

  it("shows the error note when the read fails", async () => {
    server(() => json({ error: "brain not found" }, 500));
    open("/goals");
    const note = await screen.findByTestId("error-note");
    expect(note.textContent).toContain("Cannot load goals");
    expect(note.textContent).toContain("brain not found");
  });

  it("shows each errors entry as a short line above the cards, the other cards still shown", async () => {
    server({ goals: [ALPACA], errors: [{ project: "beta", error: "/p/beta-wt/goal.md: PermissionError: denied" }, { project: "gamma", error: "/p/gamma: OSError: gone" }] });
    open("/goals");
    await screen.findByTestId("goal-" + fileOf("alpaca"));
    expect(screen.getAllByTestId("goal-error").map((e) => e.textContent)).toEqual(["beta: /p/beta-wt/goal.md: PermissionError: denied", "gamma: /p/gamma: OSError: gone"]);
    expect(screen.queryByTestId("empty")).toBeNull();
  });

  it("with no goal file and a read error, the error line shows and no none-found note under it", async () => {
    server({ goals: [], errors: [{ project: "beta", error: "/p/beta/goal.md: PermissionError: denied" }] });
    open("/goals");
    expect((await screen.findByTestId("goal-error")).textContent).toBe("beta: /p/beta/goal.md: PermissionError: denied");
    expect(screen.queryByTestId("empty")).toBeNull();
    expect(screen.queryByText(EMPTY_LINE)).toBeNull();
  });

  it("open dropdowns are keyed by the goal file, so another file arriving first moves none", async () => {
    const other = goal("alpaca", { file: "/p/alpaca-wt/goal.md", branch: "other", phases: [phase(0, "Phase 0, other.", "not_started")] });
    const srv = server({ goals: [ALPACA, other], errors: [] });
    open("/goals");
    await screen.findByTestId("goal-/p/alpaca-wt/goal.md");
    fireEvent.click(within(phaseRow("alpaca", 0, "/p/alpaca-wt/goal.md")).getByTestId("phase-toggle"));
    expect(query().get("open")).toBe("alpaca:0:/p/alpaca-wt/goal.md");
    expect(within(phaseRow("alpaca", 0)).queryByTestId("phase-detail")).toBeNull();
    // the next answer lists the worktree's file first and the folder's after it: the same phase stays open
    srv.answer = () => json({ goals: [other, ALPACA], errors: [] });
    cleanup();
    open("/goals?open=alpaca:0:/p/alpaca-wt/goal.md");
    await screen.findByTestId("goal-/p/alpaca-wt/goal.md");
    expect(within(phaseRow("alpaca", 0, "/p/alpaca-wt/goal.md")).getByTestId("phase-detail")).toBeTruthy();
    expect(within(phaseRow("alpaca", 0)).queryByTestId("phase-detail")).toBeNull();
  });

  it("a comma or percent in a goal file's path keeps its key whole in the open list", () => {
    const key = phaseKey("alpaca", "/p/a,b%c/goal.md", 2);
    expect(key).toBe("alpaca:2:/p/a%2Cb%25c/goal.md");
    const value = toggledOpen(new URLSearchParams(), key) as string;
    const two = toggledOpen(new URLSearchParams({ open: value }), "beta:0:/p/beta/goal.md") as string;
    expect(two.split(",")).toEqual([key, "beta:0:/p/beta/goal.md"]);
    expect(toggledOpen(new URLSearchParams({ open: two }), key)).toBe("beta:0:/p/beta/goal.md");
  });

  it("has a Goals item in the Workspace nav that opens the screen", async () => {
    server({ goals: [ALPACA], errors: [] });
    open("/overview");
    await act(async () => {
      screen.getByRole("button", { name: "Goals" }).click();
    });
    expect(window.location.pathname).toBe("/goals");
    await screen.findByTestId("goal-" + fileOf("alpaca"));
    expect(screen.getByRole("button", { name: "Goals" }).className).toContain("spx-sidenav__item--active");
    await waitFor(() => expect(screen.getByTestId("topbar-line").textContent).toBe('READY. LOAD "Goals",8,1'));
  });
});
