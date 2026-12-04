import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { DndContext } from "@dnd-kit/core";
import { App } from "../App";
import type { Project, Ticket, TicketStatus } from "../api/types";
import { COLUMN_SORTS } from "./BoardScreen";
import { asksStillBroken, LEAVING_LINE, LEAVING_NOTE, needsWords, useCardDrag, WORDS_LINE } from "./boardDrag";
import { TOAST_MS } from "../shell/toast";

// The Board's drag (DASH-D1-035, rulings memories #408 and #410): a drop shows the card in its new
// column at once and PATCHes /api/tickets/:id with the status only; a 409 puts it back and shows the
// brain's text; a guarded close asks the user's words first; the keyboard moves a card too; a merged
// ticket never drags. And the card meta: captures, attempts, tokens, origin, Going in circles?, with
// the Attempts and Tokens sorts and the Origin and Going in circles chips in the URL.

interface Call { method: string; path: string; body: unknown }

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

const PROJECTS: Project[] = [
  { name: "simplex_mind", path: "/p/simplex_mind", prefix: "SIMP", branch: "develop", active: false, checklists_enabled: true, path_exists: true,
    created_at: "2026-06-01T00:00:00Z", modified_at: "2026-10-16T12:00:00Z", dates_estimated: false },
];

const DAY = 86400000;
const ago = (days: number) => new Date(Date.now() - days * DAY).toISOString().slice(0, 19).replace("T", " ");

function ticket(id: string, status: TicketStatus, over: Partial<Ticket> = {}): Ticket {
  return {
    id, ticket_type: "task", status, priority: "medium", title: "Title of " + id, description: null, project: "simplex_mind", how_discovered: null,
    created_at: ago(30), updated_at: ago(1), resolved_at: status === "done" || status === "wont_fix" ? ago(1) : null, notes: null, origin: "agent_found",
    split_from: null, user_facing: 0, checklist: null, subject: null, epic: null, merged_into: null, checklist_project: null, checklist_path_rel: null,
    findings_total: 0, findings_open: 0, captures: 0, attempts: 0, tokens: 0, main_tokens: 0, subagent_tokens: 0, circling: false, ...over,
  };
}

const BOARD: Ticket[] = [
  ticket("T-TASK", "open", { captures: 2, attempts: 1, tokens: 12345, created_at: ago(20) }),
  ticket("T-BUG", "open", { ticket_type: "bug", origin: "user_report", attempts: 3, tokens: 90000, main_tokens: 90000, circling: true, created_at: ago(10) }),
  ticket("T-NULL", "in_progress", { ticket_type: "bug", origin: null, tokens: 500, created_at: ago(5) }),
  ticket("T-UF", "blocked", { ticket_type: "feature", origin: null, user_facing: 1, attempts: 2, tokens: 3000 }),
  ticket("T-FEAT", "pending_user_verification", { ticket_type: "feature", origin: "user_report", attempts: 2, tokens: 3000, created_at: ago(9) }),
  ticket("T-AUTO", "pending_user_verification", { origin: "automated", attempts: 5, tokens: 100, created_at: ago(8) }),
  ticket("T-DONE", "done", { origin: "checklist_review", circling: true, attempts: 4 }),
];

let tickets: Ticket[] = BOARD;
/** The server's answer to a PATCH it accepts: the stored row changes, as tickets.db would. */
function serverMove(id: string, body: { status: TicketStatus }): Response {
  const closed = body.status === "done" || body.status === "wont_fix";
  tickets = tickets.map((t) => (t.id === id ? { ...t, status: body.status, updated_at: ago(0), resolved_at: closed ? ago(0) : null } : t));
  return json(tickets.find((t) => t.id === id));
}
let patchAnswer: (id: string, body: { status: TicketStatus }) => Response | Promise<Response> = serverMove;
let spendError: string | null = null;

function stubFetch(): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const body = typeof init?.body === "string" ? JSON.parse(init.body) : undefined;
    calls.push({ method, path, body });
    if (path === "/api/health") return json({ ok: true, version: "0.1.0", brain_root: "/b", brain_found: true });
    if (path === "/api/projects") return json(PROJECTS);
    if (path === "/api/overview") return json({ open: 0, awaiting_you: 0, pending_checklists: 0, memories_active: 0, resume_line: null, distill_pending: 0, sweep_pending: 0, per_project: [] });
    if (method === "PATCH" && path.startsWith("/api/tickets/")) return patchAnswer(decodeURIComponent(path.slice(13)), body);
    if (path.startsWith("/api/tickets?")) return json({ tickets, total: tickets.length, findings_summary: { open: 0, tickets: 0, top: [], closed_looking: [] }, spend_error: spendError });
    if (path.startsWith("/api/tickets/")) return json({ ...(tickets.find((t) => "/api/tickets/" + t.id === path) as Ticket), findings: [] });
    if (path.startsWith("/api/rounds")) return json({ rounds: [] });
    return json({ error: "not found" }, 404);
  }));
  return calls;
}

// jsdom lays nothing out: each column, card and Done half gets a rectangle of its own, columns 220 px apart.
const COLUMN_X: Record<string, number> = { open: 0, in_progress: 220, blocked: 440, awaiting: 660, done: 880 };
function columnOf(el: Element): string | null {
  for (let n: Element | null = el; n; n = n.parentElement) {
    const m = /^column-(open|in_progress|blocked|awaiting|done)$/.exec(n.getAttribute("data-testid") ?? "");
    if (m) return m[1] as string;
  }
  return null;
}
function fakeRect(this: Element): DOMRect {
  const half = this.getAttribute("data-drop");
  const col = columnOf(this);
  const at = (x: number, y: number, w: number, h: number) => ({ x, y, left: x, top: y, width: w, height: h, right: x + w, bottom: y + h, toJSON: () => ({}) }) as DOMRect;
  const overlay = this.querySelector?.("[data-testid='drag-overlay'] span")?.textContent;
  if (overlay) return document.querySelector(`[data-testid='card-${overlay}']`)?.getBoundingClientRect() ?? at(0, 0, 0, 0);   // the card under the pointer starts where its card is
  if (half === "done") return at(880, 0, 200, 200);
  if (half === "wont_fix") return at(880, 200, 200, 200);
  if (col === null) return at(0, 0, 0, 0);
  const x = COLUMN_X[col] as number;
  if ((this.getAttribute("data-testid") ?? "").startsWith("card-")) return at(x + 10, 50, 180, 60);
  if (this.getAttribute("data-testid") === "column-" + col) return at(x, 0, 200, 400);
  return at(x, 0, 0, 0);
}

beforeEach(() => {
  tickets = BOARD;
  spendError = null;
  patchAnswer = serverMove;
  vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(fakeRect);
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

const search = () => Object.fromEntries(new URLSearchParams(window.location.search));
const col = (key: string) => screen.getByTestId("column-" + key);
const colIds = (key: string) => within(col(key)).queryAllByTestId(/^card-/).map((n) => n.dataset.testid?.slice(5));
const card = (id: string) => screen.getByTestId("card-" + id);
const patches = (calls: Call[]) => calls.filter((c) => c.method === "PATCH").map((c) => [c.path, c.body]);

async function openBoard(url = "/board"): Promise<{ calls: Call[]; unmount: () => void }> {
  const calls = stubFetch();
  window.history.replaceState(null, "", url);
  const { unmount } = render(<App />);
  await screen.findByTestId("card-T-TASK");
  return { calls, unmount };
}

/**
 * A pointer drag of a card to (x, y): down on its centre, past the 5 px start, then up there; with
 * `click`, the click a browser sends right after the pointer goes up, on the card.
 */
async function pointerDrag(id: string, x: number, y: number, click = false): Promise<void> {
  const c = card(id);
  const r = c.getBoundingClientRect();
  const from = { clientX: r.left + r.width / 2, clientY: r.top + r.height / 2 };
  await act(async () => { fireEvent.pointerDown(c, { ...from, isPrimary: true, button: 0 }); });
  await act(async () => { fireEvent.pointerMove(document, { clientX: from.clientX + 20, clientY: from.clientY }); });
  await act(async () => { fireEvent.pointerMove(document, { clientX: x, clientY: y }); });
  await act(async () => {
    fireEvent.pointerUp(document, { clientX: x, clientY: y });
    if (click) fireEvent.click(c);
  });
}

/** Past the 50 ms the pointer sensor swallows clicks for after a drag. */
const settle = () => act(async () => { await new Promise((r) => setTimeout(r, 60)); });
const tick = () => act(async () => { await new Promise((r) => setTimeout(r, 0)); });

/** Space on the focused card, the arrow keys, then `end` (Space drops, Escape cancels). */
async function keyboardMove(id: string, keys: string[], end = "Space"): Promise<void> {
  const c = card(id);
  c.focus();
  await act(async () => { fireEvent.keyDown(c, { code: "Space", key: " " }); });
  await tick();   // the sensor listens for the next keys from the next tick on
  for (const code of keys) await act(async () => { fireEvent.keyDown(c, { code, key: code }); });
  await act(async () => { fireEvent.keyDown(c, { code: end, key: end === "Space" ? " " : end }); });
}

describe("Board drag (DASH-D1-035)", () => {
  it("a drop moves the card at once and PATCHes the status alone; the poll then shows the stored row", async () => {
    let release: (r: Response) => void = () => undefined;
    patchAnswer = (id, body) => new Promise<Response>((r) => { release = r; void id; void body; });
    const { calls } = await openBoard();
    expect(colIds("open")).toEqual(["T-TASK", "T-BUG"]);
    await pointerDrag("T-TASK", 320, 200, true);
    expect(screen.queryByTestId("ticket-panel")).toBeNull();                   // the click the drag ends with opens nothing
    expect(patches(calls)).toEqual([["/api/tickets/T-TASK", { status: "in_progress" }]]);
    expect(colIds("open")).toEqual(["T-BUG"]);                                  // moved before the answer
    expect(colIds("in_progress")).toContain("T-TASK");
    tickets = BOARD.map((t) => (t.id === "T-TASK" ? { ...t, status: "in_progress" } : t));
    await act(async () => { release(json({ ...BOARD[0], status: "in_progress", updated_at: ago(0) })); });
    await waitFor(() => expect(screen.getByText("T-TASK → In progress")).toBeTruthy());
    await waitFor(() => expect(calls.filter((c) => c.path === "/api/tickets?meta=1").length).toBeGreaterThan(1));   // refreshed
    expect(colIds("in_progress")).toContain("T-TASK");
    await act(async () => { fireEvent.click(card("T-TASK")); });             // a click of its own still opens it
    expect(search()).toEqual({ ticket: "T-TASK" });
  });

  it("while a card is dragged the Done column shows its two halves; each sends its own status", async () => {
    const { calls } = await openBoard();
    expect(screen.queryByTestId("done-halves")).toBeNull();
    const c = card("T-AUTO");
    const r = c.getBoundingClientRect();
    await act(async () => { fireEvent.pointerDown(c, { clientX: r.left + 90, clientY: r.top + 30, isPrimary: true, button: 0 }); });
    await act(async () => { fireEvent.pointerMove(document, { clientX: r.left + 110, clientY: r.top + 30 }); });
    await act(async () => { fireEvent.pointerMove(document, { clientX: 980, clientY: 300 }); });
    const halves = screen.getByTestId("done-halves");
    expect(within(halves).getByTestId("drop-done").textContent).toBe("Done");
    expect(within(halves).getByTestId("drop-wont_fix").textContent).toBe("Won't fix");
    expect(screen.getByTestId("drop-wont_fix").dataset.over).toBe("true");
    expect(screen.getByTestId("drop-wont_fix").style.border).toBe("2px dashed var(--phosphor)");   // the hand-off's drop highlight
    expect(screen.getByTestId("drop-done").dataset.over).toBeUndefined();
    await act(async () => { fireEvent.pointerUp(document, { clientX: 980, clientY: 300 }); });
    expect(screen.queryByTestId("done-halves")).toBeNull();
    await pointerDrag("T-TASK", 980, 100);
    expect(patches(calls)).toEqual([["/api/tickets/T-AUTO", { status: "wont_fix" }], ["/api/tickets/T-TASK", { status: "done" }]]);
    expect(colIds("done")).toEqual(expect.arrayContaining(["T-AUTO", "T-TASK"]));
  });

  it("a column being dragged over has the dashed phosphor border", async () => {
    await openBoard();
    const c = card("T-TASK");
    await act(async () => { fireEvent.pointerDown(c, { clientX: 100, clientY: 80, isPrimary: true, button: 0 }); });
    await act(async () => { fireEvent.pointerMove(document, { clientX: 120, clientY: 80 }); });
    await act(async () => { fireEvent.pointerMove(document, { clientX: 540, clientY: 200 }); });
    expect(col("blocked").style.border).toBe("2px dashed var(--phosphor)");
    expect(col("open").style.border).toBe("2px solid var(--border-hair)");
    await act(async () => { fireEvent.pointerUp(document, { clientX: 100, clientY: 80 }); });   // back on its own column: nothing sent
  });

  it("a refusal puts the card back and keeps the brain's text, line breaks and all, under the toolbar past the toast", async () => {
    // the guard's rule-3 denial: a header, a line per finding, the exits (ticket_db._closure_guard)
    const text = "[closure-guard] DENIED: T-UF has 2 open finding(s):\n  F1 (agent): still slow\n  F2 (reviewer): clips at 1100px\n" +
      "Exits, per finding: --resolve-finding N --as fixed | --as accepted_limit --finding-note \"...\" | --promote-finding N";
    patchAnswer = () => json({ error: text }, 409);
    const { calls } = await openBoard();
    vi.useFakeTimers({ shouldAdvanceTime: true });   // the toast's TOAST_MS on the fake clock, not in real time (DASH-D1-035 F5)
    await pointerDrag("T-UF", 760, 200);
    expect(patches(calls)).toEqual([["/api/tickets/T-UF", { status: "pending_user_verification" }]]);
    const line = await screen.findByTestId("move-refused");
    expect(within(line).getByTestId("move-refused-head").textContent).toBe("T-UF · Blocked → Awaiting you refused");
    const kept = within(line).getByTestId("move-refused-text");
    expect(kept.textContent).toBe(text);                                       // the brain's own text, its \n kept
    expect(kept.style.whiteSpace).toBe("pre-wrap");                            // and drawn as line breaks
    expect(colIds("blocked")).toEqual(["T-UF"]);
    expect(colIds("awaiting")).not.toContain("T-UF");
    const toasts = screen.getByTestId("toasts");
    expect(within(toasts).getByText("T-UF → Awaiting you refused: the reason is under the toolbar")).toBeTruthy();
    expect(toasts.textContent).not.toContain("F1");                            // the toast is the short notice only
    await act(async () => { await vi.advanceTimersByTimeAsync(TOAST_MS + 100); });
    expect(toasts.textContent).toBe("");
    expect(screen.getByTestId("move-refused-text").textContent).toBe(text);    // the line outlives it
    fireEvent.click(within(screen.getByTestId("move-refused")).getByRole("button", { name: "Dismiss the refusal" }));
    expect(screen.queryByTestId("move-refused")).toBeNull();
  });

  it("the refusal line stays until the next move succeeds, and a newer refusal replaces it", async () => {
    patchAnswer = (id) => json({ error: "[closure-guard] DENIED: " + id + " refused" }, 409);
    await openBoard();
    await pointerDrag("T-UF", 760, 200);
    expect((await screen.findByTestId("move-refused-text")).textContent).toBe("[closure-guard] DENIED: T-UF refused");
    await pointerDrag("T-AUTO", 540, 200);
    await waitFor(() => expect(screen.getByTestId("move-refused-head").textContent).toBe("T-AUTO · Awaiting you → Blocked refused"));
    patchAnswer = serverMove;
    await pointerDrag("T-TASK", 320, 200);                                    // another ticket's move succeeds
    await waitFor(() => expect(screen.queryByTestId("move-refused")).toBeNull());
  });

  it("the answer to a move sent before the refused one leaves the refusal line; a move sent after it clears it (DASH-D1-035 F5)", async () => {
    let release: (r: Response) => void = () => undefined;
    patchAnswer = (id, body) => (id === "T-TASK" ? new Promise<Response>((r) => { release = r; })
      : id === "T-UF" ? json({ error: "[closure-guard] DENIED: T-UF refused" }, 409) : serverMove(id, body));
    await openBoard();
    await pointerDrag("T-TASK", 320, 200);                                    // sent first, answered last
    await pointerDrag("T-UF", 760, 200);                                      // sent second, refused
    expect((await screen.findByTestId("move-refused-text")).textContent).toBe("[closure-guard] DENIED: T-UF refused");
    await act(async () => { release(serverMove("T-TASK", { status: "in_progress" })); });
    await waitFor(() => expect(screen.getByText("T-TASK → In progress")).toBeTruthy());
    expect(screen.getByTestId("move-refused-text").textContent).toBe("[closure-guard] DENIED: T-UF refused");
    await pointerDrag("T-BUG", 320, 200);                                     // sent after the refusal
    await waitFor(() => expect(screen.queryByTestId("move-refused")).toBeNull());
  });

  it("a refused second move puts the card back where the first, answered move left it, before the poll catches up", async () => {
    let hold = false;
    await openBoard();
    const fetchStub = globalThis.fetch as unknown as { getMockImplementation: () => (p: string, i?: RequestInit) => Promise<Response> };
    const real = fetchStub.getMockImplementation();
    vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
      // the refresh poll after the first move never answers: only the moves' own answers say where the card is
      if (hold && path.startsWith("/api/tickets?")) return new Promise<Response>(() => undefined);
      return real(path, init);
    }));
    hold = true;
    await pointerDrag("T-TASK", 320, 200);                                    // open -> in_progress, accepted
    await waitFor(() => expect(screen.getByText("T-TASK → In progress")).toBeTruthy());
    patchAnswer = () => json({ error: "[closure-guard] DENIED: no" }, 409);
    await pointerDrag("T-TASK", 540, 200);                                    // in_progress -> blocked, refused
    await screen.findByTestId("move-refused");
    expect(colIds("in_progress")).toContain("T-TASK");                        // not back in Open, which it had left
    expect(colIds("open")).not.toContain("T-TASK");
    expect(screen.getByTestId("move-refused-head").textContent).toBe("T-TASK · In progress → Blocked refused");
  });

  it("asks the user's words exactly before a guarded close; Cancel sends nothing and the card stays", async () => {
    const { calls } = await openBoard();
    // no Dialog: a non-closing move of a user-reported bug, a close of an agent-found task
    await pointerDrag("T-BUG", 320, 200);
    await pointerDrag("T-AUTO", 980, 100);
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(patches(calls)).toEqual([["/api/tickets/T-BUG", { status: "in_progress" }], ["/api/tickets/T-AUTO", { status: "done" }]]);
    // the Dialog: a user-reported bug to done, a bug with no origin to wont_fix, a user-facing ticket, a user-reported feature
    for (const [id, x, y, title] of [["T-BUG", 980, 100, "Done · T-BUG"], ["T-NULL", 980, 300, "Won't fix · T-NULL"],
      ["T-UF", 980, 100, "Done · T-UF"], ["T-FEAT", 980, 300, "Won't fix · T-FEAT"]] as const) {
      const before = colIds("done");
      await pointerDrag(id, x, y);
      await settle();
      const dialog = screen.getByRole("dialog", { name: title });
      expect(within(dialog).getByText(WORDS_LINE)).toBeTruthy();
      const confirm = within(dialog).getByRole("button", { name: /^Move to / });
      expect((confirm as HTMLButtonElement).disabled).toBe(true);                // the words are required
      fireEvent.change(within(dialog).getByLabelText("Your confirmation"), { target: { value: "   " } });
      expect((confirm as HTMLButtonElement).disabled).toBe(true);
      fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
      expect(screen.queryByRole("dialog")).toBeNull();
      expect(colIds("done")).toEqual(before);
      expect(colIds("done")).not.toContain(id);
    }
    expect(patches(calls)).toHaveLength(2);                                     // Cancel sent nothing
  });

  it("an issue dropped out of Awaiting you asks Still broken or Just move it; each sends its own body; Cancel sends nothing (ruling memory #412)", async () => {
    const issue = ticket("T-ISSUE", "pending_user_verification", { ticket_type: "bug", origin: "user_report", attempts: 1 });
    for (const [x, to, label] of [[100, "open", "Open"], [540, "blocked", "Blocked"]] as const) {
      tickets = [...BOARD, issue];
      const { calls, unmount } = await openBoard();
      // Cancel: nothing sent, the card stays in Awaiting you
      await pointerDrag("T-ISSUE", x, 200);
      await settle();
      let dialog = screen.getByRole("dialog", { name: label + " · T-ISSUE" });
      expect(within(dialog).getByText(LEAVING_LINE)).toBeTruthy();
      fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
      expect(screen.queryByRole("dialog")).toBeNull();
      expect(patches(calls)).toEqual([]);
      expect(colIds("awaiting")).toContain("T-ISSUE");
      // Still broken: what the user saw goes with the status, and the card lands where it was dropped
      await pointerDrag("T-ISSUE", x, 200);
      await settle();
      dialog = screen.getByRole("dialog", { name: label + " · T-ISSUE" });
      fireEvent.change(within(dialog).getByLabelText(LEAVING_NOTE), { target: { value: "  still clips at 1100px  " } });
      fireEvent.click(within(dialog).getByRole("button", { name: "Still broken" }));
      expect(patches(calls)).toEqual([["/api/tickets/T-ISSUE", { status: to, still_broken: "still clips at 1100px" }]]);
      expect(colIds(to)).toContain("T-ISSUE");
      await waitFor(() => expect(screen.getByText("T-ISSUE → " + label + " · still broken")).toBeTruthy());
      unmount();
      // Just move it: the plain status move
      tickets = [...BOARD, issue];
      const again = await openBoard();
      await pointerDrag("T-ISSUE", x, 200);
      await settle();
      fireEvent.click(within(screen.getByRole("dialog", { name: label + " · T-ISSUE" })).getByRole("button", { name: "Just move it" }));
      expect(patches(again.calls)).toEqual([["/api/tickets/T-ISSUE", { status: to }]]);
      expect(colIds(to)).toContain("T-ISSUE");
      again.unmount();
    }
  });

  it("a Still broken whose note could not be written after the status change shows the server's warning as a warn toast (DASH-D1-050)", async () => {
    const issue = ticket("T-ISSUE", "pending_user_verification", { ticket_type: "bug", origin: "user_report", attempts: 1 });
    tickets = [...BOARD, issue];
    const warning = "T-ISSUE is open, but its Still broken history entry could not be written to the ticket's notes; the attempt count will not include this round";
    patchAnswer = async (id, body) => json({ ...(await serverMove(id, body).json()), warning });
    const { calls } = await openBoard();
    await pointerDrag("T-ISSUE", 100, 200);
    await settle();
    const dialog = screen.getByRole("dialog", { name: "Open · T-ISSUE" });
    fireEvent.change(within(dialog).getByLabelText(LEAVING_NOTE), { target: { value: "still clips" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Still broken" }));
    expect(patches(calls)).toEqual([["/api/tickets/T-ISSUE", { status: "open", still_broken: "still clips" }]]);
    const shown = await screen.findByText(warning);
    const toast = shown.closest("[role='status']") as HTMLElement;
    expect((toast.querySelector(".spx-toast__dot") as HTMLElement).style.background).toBe("rgb(226, 182, 77)");   // warn, not ok
    expect(screen.getByText("T-ISSUE → Open · still broken")).toBeTruthy();       // the move itself went through
    expect(colIds("open")).toContain("T-ISSUE");
    expect(screen.queryByText(/refused/)).toBeNull();
  });

  it("a ticket that is not an issue leaves Awaiting you with no Dialog, and an issue asks only out of Awaiting you", async () => {
    const { calls } = await openBoard();
    await pointerDrag("T-FEAT", 100, 200);                                     // a user-reported feature: not an issue
    await pointerDrag("T-AUTO", 540, 200);                                     // an automated task
    await settle();
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(patches(calls)).toEqual([["/api/tickets/T-FEAT", { status: "open" }], ["/api/tickets/T-AUTO", { status: "blocked" }]]);
    const issue = { ticket_type: "bug" as const, origin: "user_report" };
    expect(asksStillBroken({ ...issue, status: "pending_user_verification" }, "in_progress")).toBe(true);
    expect(asksStillBroken({ ...issue, status: "pending_user_verification" }, "done")).toBe(false);   // a close asks the words instead
    expect(asksStillBroken({ ...issue, status: "open" }, "blocked")).toBe(false);
    expect(asksStillBroken({ ticket_type: "bug", origin: "agent_found", status: "pending_user_verification" }, "open")).toBe(false);
  });

  it("asksStillBroken is routes/issues.py is_issue: a bug with origin user_report or none recorded (memory #426)", () => {
    const parked = (over: Partial<Ticket>) => ({ ticket_type: "bug" as const, origin: "user_report", status: "pending_user_verification" as const, ...over });
    expect(asksStillBroken(parked({}), "open")).toBe(true);
    expect(asksStillBroken(parked({ origin: null }), "open")).toBe(true);
    expect(asksStillBroken(parked({ origin: null }), "blocked")).toBe(true);
    expect(asksStillBroken(parked({ origin: null }), "done")).toBe(false);
    expect(asksStillBroken(parked({ origin: null, status: "open" }), "blocked")).toBe(false);
    expect(asksStillBroken(parked({ origin: null, ticket_type: "feature" }), "open")).toBe(false);
    for (const origin of ["agent_found", "checklist_review", "automated"]) expect(asksStillBroken(parked({ origin }), "open")).toBe(false);
  });

  it("a bug with no origin recorded dropped out of Awaiting you asks Still broken, as an issue does", async () => {
    tickets = [...BOARD, ticket("T-OLD", "pending_user_verification", { ticket_type: "bug", origin: null, attempts: 1 })];
    const { calls } = await openBoard();
    await pointerDrag("T-OLD", 100, 200);
    await settle();
    const dialog = screen.getByRole("dialog", { name: "Open · T-OLD" });
    expect(within(dialog).getByText(LEAVING_LINE)).toBeTruthy();
    fireEvent.click(within(dialog).getByRole("button", { name: "Still broken" }));
    expect(patches(calls)).toEqual([["/api/tickets/T-OLD", { status: "open", still_broken: "" }]]);
  });

  it("the confirmed words go with the status", async () => {
    const { calls } = await openBoard();
    await pointerDrag("T-BUG", 980, 300);
    await settle();
    const dialog = screen.getByRole("dialog", { name: "Won't fix · T-BUG" });
    fireEvent.change(within(dialog).getByLabelText("Your confirmation"), { target: { value: "  Not a bug, it was my config  " } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Move to Won't fix" }));
    expect(patches(calls)).toEqual([["/api/tickets/T-BUG", { status: "wont_fix", confirmed: "Not a bug, it was my config" }]]);
    expect(colIds("done")).toContain("T-BUG");
  });

  it("needsWords is the brain's closure guard rule: origin user_report, a bug with no origin, or user-facing; to done or wont_fix only", () => {
    const t = (over: Partial<Ticket>) => ({ ticket_type: "task" as const, origin: "agent_found", user_facing: 0, ...over });
    expect(needsWords(t({ ticket_type: "bug", origin: "user_report" }), "done")).toBe(true);
    expect(needsWords(t({ origin: "user_report" }), "wont_fix")).toBe(true);
    expect(needsWords(t({ ticket_type: "bug", origin: null }), "done")).toBe(true);
    expect(needsWords(t({ user_facing: 1 }), "done")).toBe(true);
    expect(needsWords(t({ ticket_type: "bug" }), "done")).toBe(false);
    expect(needsWords(t({ origin: null }), "done")).toBe(false);
    for (const s of ["open", "in_progress", "blocked", "pending_user_verification"] as const) {
      expect(needsWords(t({ ticket_type: "bug", origin: "user_report", user_facing: 1 }), s)).toBe(false);
    }
  });

  it("the keyboard moves a card: Space, the arrows column by column, Space; to each Done half; Escape puts it back", async () => {
    const { calls } = await openBoard();
    await keyboardMove("T-TASK", ["ArrowRight", "ArrowRight"]);
    expect(patches(calls)).toEqual([["/api/tickets/T-TASK", { status: "blocked" }]]);
    expect(colIds("blocked")).toContain("T-TASK");
    await keyboardMove("T-AUTO", ["ArrowRight"]);                               // Awaiting you -> the Done half
    await keyboardMove("T-NULL", ["ArrowRight", "ArrowRight", "ArrowRight", "ArrowRight", "ArrowLeft", "ArrowRight"]);   // past Done to Won't fix
    expect(patches(calls).slice(1)).toEqual([["/api/tickets/T-AUTO", { status: "done" }]]);
    expect(screen.getByRole("dialog", { name: "Won't fix · T-NULL" })).toBeTruthy();   // a bug with no origin: the words first
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await keyboardMove("T-BUG", ["ArrowRight"], "Escape");
    expect(patches(calls)).toHaveLength(2);
    expect(colIds("open")).toEqual(["T-BUG"]);
    // Enter still opens the card
    await act(async () => { fireEvent.keyDown(card("T-BUG"), { code: "Enter", key: "Enter" }); });
    expect(search()).toEqual({ ticket: "T-BUG" });
  });

  it("Space on a card's Open checklist button does not pick the card up; on the card it does", async () => {
    tickets = [...BOARD, ticket("T-LIST", "pending_user_verification", { checklist: "testing/2026-10-16/01-2026-10-16_x-manual-tests.md",
      checklist_project: "simplex_mind", checklist_path_rel: "testing/2026-10-16/01-2026-10-16_x-manual-tests.md" })];
    const { calls } = await openBoard();
    const button = within(card("T-LIST")).getByRole("button", { name: "Open checklist" });
    button.focus();
    await act(async () => { fireEvent.keyDown(button, { code: "Space", key: " " }); });
    await tick();
    await act(async () => { fireEvent.keyDown(button, { code: "ArrowRight", key: "ArrowRight" }); });
    await act(async () => { fireEvent.keyDown(button, { code: "Space", key: " " }); });
    expect(screen.queryByTestId("done-halves")).toBeNull();                    // no drag started
    expect(patches(calls)).toEqual([]);
    expect(colIds("awaiting")).toContain("T-LIST");
    await keyboardMove("T-LIST", ["ArrowRight"]);                              // the card itself still picks up
    expect(patches(calls)).toEqual([["/api/tickets/T-LIST", { status: "done" }]]);
  });

  it("a merged ticket does not drag", () => {
    const seen: Record<string, unknown>[] = [];
    function Probe({ t }: { t: Ticket }) {
      const { attributes, listeners } = useCardDrag(t);
      seen.push({ disabled: attributes["aria-disabled"], listeners: listeners === undefined ? "none" : Object.keys(listeners).length });
      return null;
    }
    render(<DndContext><Probe t={ticket("M-1", "merged")} /><Probe t={ticket("O-1", "open")} /></DndContext>);
    expect(seen.slice(0, 2)).toEqual([{ disabled: true, listeners: "none" }, { disabled: false, listeners: 2 }]);
  });
});

describe("Board card meta (DASH-D1-035)", () => {
  it("the meta row: project, captures, attempts, tokens in warn when circling, origin; the badge while circling and not done", async () => {
    await openBoard();
    const meta = (id: string) => within(card(id)).getByTestId("meta-row");
    expect(meta("T-TASK").textContent).toBe("simplex_mind2112.3kagent_found");
    expect(within(meta("T-TASK")).getByTestId("meta-tokens").dataset.tone).toBe("faint");
    expect(within(meta("T-BUG")).getByTestId("meta-tokens").style.color).toBe("var(--warn)");
    expect(within(meta("T-NULL")).getByTestId("meta-origin").textContent).toBe("none");
    expect(within(card("T-BUG")).getByTestId("circling-badge").textContent).toBe("Going in circles?");
    expect(within(card("T-DONE")).queryByTestId("circling-badge")).toBeNull();   // circling, but done
    expect(within(card("T-TASK")).queryByTestId("circling-badge")).toBeNull();
    expect(screen.getByTestId("board-count").textContent).toBe("7 tickets · 108.9k tokens · drag cards between columns");
  });

  it("a closed ticket is not going in circles: the badge hides on done and on wont_fix, not on the open statuses", async () => {
    tickets = (["open", "in_progress", "blocked", "pending_user_verification", "done", "wont_fix"] as const).map((s, i) =>
      ticket(i === 0 ? "T-TASK" : "C-" + s, s, { circling: true, attempts: 3, tokens: 90000, main_tokens: 90000 }));
    await openBoard();
    const badge = (id: string) => within(card(id)).queryByTestId("circling-badge");
    for (const id of ["T-TASK", "C-in_progress", "C-blocked", "C-pending_user_verification"]) expect(badge(id)?.textContent).toBe("Going in circles?");
    expect(badge("C-done")).toBeNull();
    expect(badge("C-wont_fix")).toBeNull();
    // the warn colour follows the badge: a closed card's tokens are faint (the Board checklist author, DASH-D1-035)
    for (const id of ["C-done", "C-wont_fix"]) {
      const tokens = within(card(id)).getByTestId("meta-tokens");
      expect([tokens.dataset.tone, tokens.style.color]).toEqual(["faint", ""]);
    }
    expect(within(card("C-blocked")).getByTestId("meta-tokens").dataset.tone).toBe("warn");
  });

  it("the count line reads one ticket in the singular (the Board checklist author, DASH-D1-035)", async () => {
    tickets = [ticket("T-TASK", "open", { tokens: 1500 })];
    await openBoard();
    expect(screen.getByTestId("board-count").textContent).toBe("1 ticket · 1.5k tokens · drag cards between columns");
    // none shown is plural again
    fireEvent.change(screen.getByLabelText("Filter"), { target: { value: "nothing matches this" } });
    expect(screen.getByTestId("board-count").textContent).toBe("0 tickets · 0k tokens · drag cards between columns");
  });

  it("an old conversation history: no tokens on the cards, the brain's text, and the Board still drags", async () => {
    spendError = "this conversation_history.db was last written before the token measure. Run `simplex history ingest` once, then ask again.";
    tickets = BOARD.map((t) => ({ ...t, tokens: null, main_tokens: null, subagent_tokens: null }));
    const { calls } = await openBoard();
    expect(screen.getByTestId("spend-error").textContent).toBe(spendError);
    expect(within(card("T-TASK")).queryByTestId("meta-tokens")).toBeNull();
    expect(screen.getByTestId("board-count").textContent).toBe("7 tickets · drag cards between columns");
    await pointerDrag("T-TASK", 320, 200);
    expect(patches(calls)).toHaveLength(1);
  });

  it("each column sorts by Attempts and Tokens, most first by default, in the URL", async () => {
    await openBoard("/board?awaiting.sort=attempts");
    expect(COLUMN_SORTS.map((o) => o.value)).toEqual(["priority", "created", "updated", "attempts", "tokens"]);
    expect(colIds("awaiting")).toEqual(["T-AUTO", "T-FEAT"]);
    fireEvent.click(within(col("awaiting")).getByTestId("awaiting.sort-dir"));
    expect(colIds("awaiting")).toEqual(["T-FEAT", "T-AUTO"]);
    fireEvent.change(screen.getByLabelText("Sort Awaiting you"), { target: { value: "tokens" } });
    expect(search()).toEqual({ "awaiting.sort": "tokens" });
    expect(colIds("awaiting")).toEqual(["T-FEAT", "T-AUTO"]);                    // 3000 before 100
    fireEvent.change(screen.getByLabelText("Sort Open"), { target: { value: "tokens" } });
    expect(colIds("open")).toEqual(["T-BUG", "T-TASK"]);
    fireEvent.change(screen.getByLabelText("Sort Open"), { target: { value: "attempts" } });
    fireEvent.click(within(col("open")).getByTestId("open.sort-dir"));
    expect(search()).toEqual({ "awaiting.sort": "tokens", "open.sort": "attempts", "open.dir": "asc" });
    expect(colIds("open")).toEqual(["T-TASK", "T-BUG"]);
  });

  it("the Origin chips in the brain's own values and the Going in circles chip, kept in the URL across a reload", async () => {
    const { unmount } = await openBoard();
    const row = screen.getAllByTestId("filter-row")[0] as HTMLElement;
    fireEvent.click(within(row).getByRole("button", { name: "Add Origin user_report" }));
    fireEvent.click(within(row).getByRole("button", { name: "Add Origin none" }));
    expect(search()).toEqual({ origin: "user_report,none" });
    const shown = () => ["open", "in_progress", "blocked", "awaiting", "done"].flatMap(colIds);
    expect(shown()).toEqual(["T-BUG", "T-NULL", "T-UF", "T-FEAT"]);
    fireEvent.click(within(row).getByRole("button", { name: "Add Going in circles" }));
    expect(search()).toEqual({ origin: "user_report,none", circling: "yes" });
    expect(shown()).toEqual(["T-BUG"]);
    unmount();
    render(<App />);
    await screen.findByTestId("card-T-BUG");
    expect(shown()).toEqual(["T-BUG"]);
    fireEvent.click(screen.getByRole("button", { name: "Remove Origin user_report" }));
    expect(shown()).toEqual([]);
    fireEvent.click(screen.getByRole("button", { name: "Remove Going in circles" }));
    expect(shown()).toEqual(["T-NULL", "T-UF"]);
    expect(search()).toEqual({ origin: "none" });
  });
});

describe("Board ticket size (DASH-D1-079)", () => {
  // the brain's size (SIMP-D1-200): M set, null when unsized, absent on a brain older than ticket migration v6
  const SIZED: Ticket[] = [
    ticket("T-TASK", "open", { size: "M", created_at: ago(20) }),
    ticket("T-NULL", "open", { size: null, created_at: ago(10) }),
    ticket("T-OLD", "in_progress"),
    ticket("T-L", "blocked", { size: "L" }),
  ];
  const shown = () => ["open", "in_progress", "blocked", "awaiting", "done"].flatMap(colIds);

  it("a sized card shows Size M on its second meta row; a null or absent size shows nothing", async () => {
    tickets = SIZED;
    expect("size" in (SIZED[2] as Ticket)).toBe(false);
    await openBoard();
    expect(within(card("T-TASK")).getByTestId("meta-size").textContent).toBe("Size M");
    expect(within(card("T-L")).getByTestId("meta-size").textContent).toBe("Size L");
    expect(within(card("T-NULL")).queryByTestId("meta-size")).toBeNull();
    expect(within(card("T-OLD")).queryByTestId("meta-size")).toBeNull();
    // not on the hand-off's meta row
    expect(within(within(card("T-TASK")).getByTestId("meta-row")).queryByTestId("meta-size")).toBeNull();
  });

  it("the panel has a Size badge only for a sized ticket", async () => {
    tickets = SIZED;
    await openBoard("/board?ticket=T-TASK");
    const panel = await screen.findByTestId("ticket-panel");
    expect((await within(panel).findByTestId("panel-size")).textContent).toBe("Size M");
    fireEvent.click(card("T-NULL"));
    await waitFor(() => expect(within(screen.getByTestId("ticket-panel")).getByRole("heading").textContent).toBe("Title of T-NULL"));
    expect(within(screen.getByTestId("ticket-panel")).queryByTestId("panel-size")).toBeNull();
    fireEvent.click(card("T-OLD"));
    await waitFor(() => expect(within(screen.getByTestId("ticket-panel")).getByRole("heading").textContent).toBe("Title of T-OLD"));
    expect(within(screen.getByTestId("ticket-panel")).queryByTestId("panel-size")).toBeNull();
  });

  it("?size= keeps the chosen sizes; none matches a null size and an absent one", async () => {
    tickets = SIZED;
    const { unmount } = await openBoard("/board?size=M");
    expect(shown()).toEqual(["T-TASK"]);
    unmount();
    window.history.replaceState(null, "", "/board?size=none");
    const second = render(<App />);
    await screen.findByTestId("card-T-NULL");
    expect(shown()).toEqual(["T-NULL", "T-OLD"]);
    second.unmount();
    window.history.replaceState(null, "", "/board?size=M,none");
    render(<App />);
    await screen.findByTestId("card-T-TASK");
    expect(shown()).toEqual(["T-TASK", "T-NULL", "T-OLD"]);
  });

  it("the Size chips are S, M, L and none; clicking M puts size=M in the URL", async () => {
    tickets = SIZED;
    await openBoard();
    const row = screen.getAllByTestId("filter-row")[0] as HTMLElement;
    for (const v of ["S", "M", "L", "none"]) expect(within(row).getByRole("button", { name: "Add Size " + v })).toBeTruthy();
    fireEvent.click(within(row).getByRole("button", { name: "Add Size M" }));
    expect(search()).toEqual({ size: "M" });
    expect(shown()).toEqual(["T-TASK"]);
  });
});

describe("Board big ticket window (DASH-D2-005)", () => {
  const LONG = "Screen: a race\nWhere: the finish line\nThe problem:\n- not counted";
  const windowOf = () => screen.getByTestId("ticket-window");

  it("a double-click opens the whole ticket in the big window over the board, beside the panel", async () => {
    tickets = [...BOARD.filter((t) => t.id !== "T-TASK"), ticket("T-TASK", "open", { description: LONG, created_at: ago(20) })];
    await openBoard();
    fireEvent.click(card("T-TASK"));
    fireEvent.click(card("T-TASK"));
    fireEvent.doubleClick(card("T-TASK"));
    const win = await screen.findByTestId("ticket-window");
    expect(search()).toEqual({ ticket: "T-TASK", big: "1" });
    await waitFor(() => expect(within(win).getByRole("heading").textContent).toBe("Title of T-TASK"));
    const desc = within(win).getByTestId("ticket-description");
    expect(desc.textContent).toBe(LONG);                                   // line breaks kept, the whole text
    expect(desc.style.fontSize).toBe("16px");                              // bigger than the panel's 13.5
    expect(within(screen.getByTestId("ticket-panel")).getByTestId("ticket-description").style.fontSize).toBe("13.5px");
  });

  it("Esc closes the window and leaves the panel open", async () => {
    await openBoard("/board?ticket=T-TASK&big=1");
    await screen.findByTestId("ticket-window");
    fireEvent.keyDown(window, { key: "Escape" });
    await waitFor(() => expect(screen.queryByTestId("ticket-window")).toBeNull());
    expect(screen.getByTestId("ticket-panel")).toBeTruthy();
    expect(search()).toEqual({ ticket: "T-TASK" });
  });

  it("the window's X closes it; a single click on another card opens only its panel", async () => {
    await openBoard("/board?ticket=T-TASK&big=1");
    fireEvent.click(within(windowOf().closest(".spx-dialog") as HTMLElement).getByRole("button", { name: "Close" }));
    await waitFor(() => expect(screen.queryByTestId("ticket-window")).toBeNull());
    fireEvent.click(card("T-BUG"));
    await waitFor(() => expect(search().ticket).toBe("T-BUG"));
    expect(screen.queryByTestId("ticket-window")).toBeNull();
  });

  it("closing the panel while the window is open drops both", async () => {
    await openBoard("/board?ticket=T-TASK&big=1");
    await screen.findByTestId("ticket-window");
    fireEvent.click(within(screen.getByTestId("ticket-panel")).getByRole("button", { name: "Close" }));
    await waitFor(() => expect(screen.queryByTestId("ticket-panel")).toBeNull());
    expect(screen.queryByTestId("ticket-window")).toBeNull();
    expect(search()).toEqual({});
  });
});
