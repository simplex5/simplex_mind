import { afterEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import * as api from "../api";
import { App } from "../App";
import type { Overview, Project, Session, SessionDetail, SessionEvent, SessionEvents, SessionList } from "../api/types";
import { parentOf } from "../shell/back";
import { SESSIONS_COUNT_PATH } from "../shell/Shell";
import { clock, EVENT_KINDS, kTokens, recentPath, RUNNER_TITLE, SEARCH_DEBOUNCE_MS, sessionsPath, tabOf, tokens } from "./model";

/** The `tz=` every Sessions list path carries: this browser's offset (the Started bands are its days). */
const TZ = "tz=" + new Date().getTimezoneOffset();

// The writes are spies, so a test can prove the page never makes one; reads go to the fetch stub.
vi.mock("../api", async (importOriginal) => {
  const real = await importOriginal<typeof import("../api")>();
  return { ...real, apiPost: vi.fn(), apiPut: vi.fn(), apiPatch: vi.fn(), apiDelete: vi.fn(), apiPutKeepalive: vi.fn() };
});

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

const PROJECTS: Project[] = [
  { name: "simplex_mind", path: "/p/simplex_mind", prefix: "SIMP", branch: "master", active: false, checklists_enabled: true, path_exists: true, created_at: null, modified_at: null, dates_estimated: false },
  { name: "alpha", path: "/p/alpha", prefix: "ALPH", branch: "alpha-branch", active: true, checklists_enabled: true, path_exists: true, created_at: null, modified_at: null, dates_estimated: false },
];
const OVERVIEW: Overview = { open: 0, awaiting_you: 0, pending_checklists: 0, memories_active: 3, per_project: [], resume_line: null, distill_pending: 0, sweep_pending: 0 };

function session(id: string, over: Partial<Session> = {}): Session {
  return {
    id, project: "alpha", title: "Session " + id, header_built: true, automated: false, started: "2026-10-16T10:00:00Z", ended: "2026-10-16T11:00:00Z", status: "done",
    messages: 10, tool_calls: 3, tokens: 1000, subagent_tokens: 0, total_tokens: 5000, subagent_total_tokens: 0, subagents: 0,
    tickets: [], files: [], context: 48_200, window: 200_000, ...over,
  };
}

const S1 = session("s1-aaaaaaaa", { title: "Fix the pass panel", tokens: 2_500_000, total_tokens: 90_000_000, subagent_tokens: 400_000, subagent_total_tokens: 7_000_000, subagents: 2, started: "2026-10-16T12:00:00Z", status: "running", tickets: ["ALPH-T9-001"], context: 603_165, window: 1_000_000 });
const S2 = session("s2-bbbbbbbb", { title: "Tidy the readme", tokens: 9_000, started: "2026-10-16T09:00:00Z", project: null });
const S3 = session("s3-cccccccc", { title: "Board columns", tokens: 50_000, started: "2026-10-15T09:00:00Z", project: "simplex_mind" });

function list(sessions: Session[], over: Partial<SessionList> = {}): SessionList {
  return {
    sessions, total: sessions.length, hidden: 0, hidden_here: 0, without_header: 0, notice: null, with_subagents: 3, started: { today: 1, "7d": 5, "30d": 8, older: 2 }, automated: 17,
    projects: [{ name: "alpha", sessions: 7 }, { name: null, sessions: 2 }, { name: "simplex_mind", sessions: 1 }],
    statuses: { running: 1, done: 9 }, with_tickets: 4, ...over,
  };
}

const DETAIL: SessionDetail = {
  session: S1,
  details: {
    prompt: "Fix the pass panel please", slug: null, branch: "alpha-branch", keywords: ["panel"], summary: "Fixed the panel.", summary_source: "distiller",
    models: [{ model: "claude-opus-5-5", responses: 40 }, { model: "claude-sonnet-5", responses: 2 }],
    subagents: [{ type: "implementer", agents: 2, tokens: 900, total_tokens: 9000 }],
    files_changed: [{ path: "/r/web/src/App.tsx", edits: 3 }, { path: "/r/server/app.py", edits: 1 }],
    context: 603_165, window: 1_000_000, window_source: "The context window is not recorded in the conversation history.",
    memory_in_context: [
      { id: "ALPH-M-T9-105", type: "fact", importance: 6, first_line: "Sessions read the history" },
      { id: "9999", type: null, importance: null, first_line: null },   // recorded before the text ids, names no entry
      { id: "SIMP-M-T9-042", type: "decision", importance: 9, first_line: "The branch picks the project" },
    ],
    recall_logged_since: "2026-10-01 09:00:00", predates_recall_log: false,
    not_recorded: [{ field: "tests", why: "No test result is kept." }, { field: "diff", why: "The history keeps the path of each edit, not the text it changed." }],
  },
};

function ev(n: number, kind: SessionEvent["kind"], text: string, call: string | null = null, tool: string | null = null, result: SessionEvent["result"] = null): SessionEvent {
  return { n, at: "2026-10-16T12:00:0" + (n % 10) + "Z", kind, text, id: "u" + n, call, tool, result };
}
const EVENTS: SessionEvent[] = [
  ev(0, "user", "fix it"), ev(1, "agent", "On it."), ev(2, "tool", "[tool_use: Bash] command: pytest", "toolu_1", "Bash", "ok"),
  ev(3, "ok", "[tool_result: Bash] 3 passed", "toolu_1", "Bash"), ev(4, "error", "[tool_result ERROR: Edit] no match", "toolu_2", "Edit"),
];
/** The server's cap on one answer (server/routes/common.py LIMIT_MAX). */
const LIMIT_MAX = 2000;

/** An events answer as the server pages it: filters, order, offset, and limit capped at LIMIT_MAX (0 = the cap). */
function eventsAnswer(path: string, rows: SessionEvent[]): SessionEvents {
  const q = new URLSearchParams(path.split("?")[1]);
  const list = (k: string) => (q.get(k) ?? "").split(",").filter(Boolean);
  const call = q.get("call");
  let kept = rows.filter((e) => (!list("kind").length || list("kind").includes(e.kind)) && (!call || e.call === call)
    && (!list("tool").length || list("tool").includes(e.tool ?? "")) && (!list("result").length || list("result").includes(e.result ?? "")));
  if (q.get("sort") === "tool") kept = [...kept].sort((a, b) => (a.tool ?? "").localeCompare(b.tool ?? "") || a.n - b.n);
  if (q.get("dir") === "desc") kept = [...kept].reverse();
  const raw = Number(q.get("limit") ?? 200);
  const limit = raw === 0 || raw > LIMIT_MAX ? LIMIT_MAX : raw;
  const offset = Number(q.get("offset") ?? 0);
  const page = kept.slice(offset, offset + limit).map((e) => (call ? { ...e, raw: { uuid: e.id + "#" + call, role: "assistant", content: e.text } } : e));
  return { events: page, total: kept.length, counts: COUNTS, tools: { Bash: 1, Edit: 1 }, results: { ok: 1, error: 0, none: 0 }, offset };
}
const COUNTS = { user: 1, agent: 1, tool: 1, ok: 1, warn: 0, error: 1 };

/** Answers every read; records the paths asked for. */
function stub(answer: (path: string) => unknown = () => undefined, count: SessionList = list([S1], { total: 42 })): string[] {
  const calls: string[] = [];
  vi.stubGlobal("fetch", vi.fn(async (path: string) => {
    calls.push(path);
    if (path === "/api/health") return json({ ok: true, version: "0.1.0", brain_root: "/b", brain_found: true });
    if (path === "/api/projects") return json(PROJECTS);
    if (path === "/api/overview") return json(OVERVIEW);
    if (path === SESSIONS_COUNT_PATH) return json(count);
    const got = answer(path);
    if (got !== undefined) return json(got);
    if (path.startsWith("/api/sessions?")) return json(list([S1, S2, S3]));
    if (path.startsWith("/api/sessions/s1-aaaaaaaa/events?")) return json(eventsAnswer(path, EVENTS));
    if (path === "/api/sessions/s1-aaaaaaaa") return json(DETAIL);
    return json({ error: "not found" }, 404);
  }));
  return calls;
}

const listCalls = (calls: string[]) => calls.filter((p) => p.startsWith("/api/sessions?") && p !== SESSIONS_COUNT_PATH);

afterEach(() => {
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

function at(path: string) {
  window.history.replaceState(null, "", path);
  render(<App />);
}

describe("model", () => {
  it("formats tokens, clock times and the context in k", () => {
    expect([tokens(950), tokens(48_200), tokens(1_000), tokens(2_500_000), tokens(1_241_390_000)]).toEqual(["950", "48.2k", "1k", "2.5M", "1.24B"]);
    expect(kTokens(603_165)).toBe(603.2);
    const d = new Date("2026-10-16T12:03:04Z");
    expect(clock("2026-10-16T12:03:04Z")).toBe([d.getHours(), d.getMinutes(), d.getSeconds()].map((n) => String(n).padStart(2, "0")).join(":"));
    expect(clock(null)).toBe("-");
  });

  it("puts only what is set into the list path, and reads the tab", () => {
    const q = (s: string) => new URLSearchParams(s);
    expect(sessionsPath(q(""), 50, 0, 0)).toBe("/api/sessions?tz=0&limit=50&offset=0");
    expect(sessionsPath(q("?q=panel&project=alpha,none&status=running&started=7d,today&tickets=yes&subagents=yes&automated=show&sort=last&dir=asc&id=x"), 100, 0, -120))
      .toBe("/api/sessions?q=panel&project=alpha,none&status=running&started=today,7d&tickets=yes&subagents=yes&automated=show&sort=last&dir=asc&tz=-120&limit=100&offset=0");
    expect(sessionsPath(q("?sort=started&dir=desc&status=nope&started=week"), 50, 0, 240)).toBe("/api/sessions?tz=240&limit=50&offset=0");
    // the Overview's table sends its own project chips only: the project cards' keys are not its
    expect(recentPath(q("?rs.project=alpha&project=beta&sort=created&rs.sort=tokens"))).toBe("/api/sessions?project=alpha&limit=8&offset=0");
    expect([tabOf(q("")), tabOf(q("?tab=raw")), tabOf(q("?tab=x"))]).toEqual(["transcript", "raw", "transcript"]);
  });
});

describe("Sessions list", () => {
  it("lists the sessions with status, project and tokens, and the SideNav counts them", async () => {
    stub();
    at("/sessions");
    const row = await screen.findByTestId("session-row-s1-aaaaaaaa");
    expect(within(row).getByText("Fix the pass panel")).toBeTruthy();
    expect(within(row).getByText("Running")).toBeTruthy();
    expect(within(row).getByText("2.5M tok")).toBeTruthy();
    expect(within(screen.getByTestId("session-row-s2-bbbbbbbb")).getByText("no project")).toBeTruthy();
    const nav = screen.getByRole("button", { name: /Sessions/ });
    await waitFor(() => expect(nav.textContent).toContain("42"));
    expect(nav.className).toContain("spx-sidenav__item--active");
    expect(screen.getByTestId("no-selection").textContent).toBe("Select a session");
  });

  it("sorts on the server by Started, Tokens and Messages, each way, kept in the URL", async () => {
    const calls = stub();
    at("/sessions");
    await screen.findByTestId("session-row-s1-aaaaaaaa");
    expect(listCalls(calls).at(-1)).toBe("/api/sessions?" + TZ + "&limit=50&offset=0");
    expect(screen.getByTestId("sort-dir").textContent).toBe("Newest first");
    await act(async () => { fireEvent.change(screen.getByLabelText("Sort"), { target: { value: "tokens" } }); });
    expect(window.location.search).toBe("?sort=tokens");
    expect(listCalls(calls).at(-1)).toBe("/api/sessions?sort=tokens&" + TZ + "&limit=50&offset=0");
    expect(screen.getByTestId("sort-dir").textContent).toBe("Most first");
    await act(async () => { fireEvent.click(screen.getByTestId("sort-dir")); });
    expect(window.location.search).toBe("?sort=tokens&dir=asc");
    expect(listCalls(calls).at(-1)).toBe("/api/sessions?sort=tokens&dir=asc&" + TZ + "&limit=50&offset=0");
    await act(async () => { fireEvent.change(screen.getByLabelText("Sort"), { target: { value: "messages" } }); });
    expect(listCalls(calls).at(-1)).toBe("/api/sessions?sort=messages&" + TZ + "&limit=50&offset=0");
  });

  it("filters by Project (from the answer, with counts), Status and Has tickets chips, in the URL", async () => {
    const calls = stub();
    at("/sessions");
    await screen.findByTestId("session-row-s1-aaaaaaaa");
    const project = screen.getByTestId("filter-project");
    expect([...project.querySelectorAll("button")].map((b) => b.textContent)).toEqual(["+ alpha · 7", "+ No project · 2", "+ simplex_mind · 1"]);
    expect(within(screen.getByTestId("filter-status")).getByText("+ Running · 1")).toBeTruthy();
    expect(within(screen.getByTestId("filter-tickets")).getByText("+ Has tickets · 4")).toBeTruthy();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Add Project alpha" })); });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Add Project No project" })); });
    expect(window.location.search).toBe("?project=alpha,none");
    expect(listCalls(calls).at(-1)).toBe("/api/sessions?project=alpha,none&" + TZ + "&limit=50&offset=0");
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Add Status Running" })); });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Add Has tickets" })); });
    expect(new URLSearchParams(window.location.search).get("status")).toBe("running");
    expect(listCalls(calls).at(-1)).toBe("/api/sessions?project=alpha,none&status=running&tickets=yes&" + TZ + "&limit=50&offset=0");
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Remove Project alpha" })); });
    expect(listCalls(calls).at(-1)).toBe("/api/sessions?project=none&status=running&tickets=yes&" + TZ + "&limit=50&offset=0");
  });

  it("searches the title and keywords 300 ms after the last keystroke", async () => {
    const calls = stub();
    at("/sessions");
    await screen.findByTestId("session-row-s1-aaaaaaaa");
    const box = screen.getByLabelText("Search");
    for (const v of ["p", "pa", "panel"]) fireEvent.change(box, { target: { value: v } });
    expect(listCalls(calls)).toHaveLength(1);
    await act(async () => { await new Promise((r) => setTimeout(r, SEARCH_DEBOUNCE_MS + 100)); });
    expect(window.location.search).toBe("?q=panel");
    expect(listCalls(calls).at(-1)).toBe("/api/sessions?q=panel&" + TZ + "&limit=50&offset=0");
  });

  it("has one Clear all for its two chip rows and the search, on the second row; the sort stays (DASH-D1-064)", async () => {
    stub();
    at("/sessions?status=running&q=panel&sort=tokens");
    await screen.findByTestId("session-row-s1-aaaaaaaa");
    const clears = screen.getAllByTestId("filter-clear-all");
    expect(clears).toHaveLength(1);
    const rows = screen.getAllByTestId("filter-row");
    expect(rows.at(-1)?.contains(clears[0] as HTMLElement)).toBe(true);        // the project row, though only a first-row chip is set
    await act(async () => { fireEvent.click(clears[0] as HTMLElement); });
    expect(window.location.search).toBe("?sort=tokens");
    expect((screen.getByLabelText("Search") as HTMLInputElement).value).toBe("");
    expect(screen.queryByTestId("filter-clear-all")).toBeNull();
  });

  it("Clear all wins over a search still waiting in its debounce (DASH-D1-064)", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      stub();
      at("/sessions?status=running");
      await screen.findByTestId("session-row-s1-aaaaaaaa");
      fireEvent.change(screen.getByLabelText("Search"), { target: { value: "panel" } });
      await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Clear all filters" })); });
      await act(async () => { vi.advanceTimersByTime(SEARCH_DEBOUNCE_MS + 100); });
      expect(window.location.search).toBe("");
      expect((screen.getByLabelText("Search") as HTMLInputElement).value).toBe("");
    } finally {
      vi.useRealTimers();
    }
  });

  it("shows the server's notice when there is no conversation history", async () => {
    stub((p) => (p.startsWith("/api/sessions?") ? list([], { notice: "No conversation history yet: /b/database/conversation_history.db does not exist.", projects: [] }) : undefined));
    at("/sessions");
    expect((await screen.findByTestId("notice")).textContent).toContain("No conversation history yet");
  });
});

describe("Session", () => {
  it("opens from the list as a history step; Back returns to the list with its filters", async () => {
    stub();
    at("/sessions?status=done");
    const row = await screen.findByTestId("session-row-s1-aaaaaaaa");
    await act(async () => { fireEvent.click(row); });
    expect(window.location.search).toBe("?status=done&id=s1-aaaaaaaa");
    await screen.findByTestId("session-details");
    expect(parentOf("/sessions", "?status=done&id=s1-aaaaaaaa&call=toolu_1&tab=raw")).toBe("/sessions?status=done&tab=raw");
    expect(parentOf("/sessions", "?status=done")).toBeNull();
  });

  it("shows the details: agent, models, branch, counts, tests not recorded, the context meter and its source", async () => {
    stub();
    at("/sessions?id=s1-aaaaaaaa");
    const d = await screen.findByTestId("session-details");
    const value = (label: string) => within(d).getByText(label).nextElementSibling?.textContent;
    expect([value("Agent"), value("Subagents"), value("Model"), value("Branch"), value("Tool calls"), value("Files changed"), value("Tokens")])
      .toEqual(["Claude Code", "2", "claude-opus-5-5 +1", "alpha-branch", "3", "2", "2.5M"]);
    expect(within(d).getByTestId("not-recorded-tests").textContent).toBe("Tests: not recorded. No test result is kept.");
    expect(within(d).getByText("603.2 / 1000 k")).toBeTruthy();
    expect(within(d).getByRole("meter").getAttribute("aria-valuenow")).toBe("603.2");
    expect(within(d).getByTestId("window-source").textContent).toContain("not recorded");
    expect(within(d).getByTestId("session-summary").textContent).toBe("Fixed the panel.");
    expect(within(d).getByText("ALPH-T9-001")).toBeTruthy();
  });

  it("links each memory in context to /memory?id=", async () => {
    stub((p) => (p.startsWith("/api/memory?") ? { entries: [], total: 0 } : undefined));
    at("/sessions?id=s1-aaaaaaaa");
    const link = await screen.findByTestId("memory-link-ALPH-M-T9-105");
    expect(link.getAttribute("href")).toBe("/memory?id=ALPH-M-T9-105");
    expect(link.textContent).toBe("ALPH-M-T9-105Sessions read the history");
    expect(screen.getByTestId("memory-link-9999").textContent).toBe("9999not in memory");
    await act(async () => { fireEvent.click(link); });
    expect(window.location.pathname + window.location.search).toBe("/memory?id=ALPH-M-T9-105");
  });

  it("filters the transcript by kind chips (key t.kind) with the session's counts", async () => {
    const calls = stub();
    at("/sessions?id=s1-aaaaaaaa");
    await screen.findByText("On it.");
    expect(calls).toContain("/api/sessions/s1-aaaaaaaa/events?limit=200&offset=0");
    const chips = screen.getByTestId("filter-t.kind");
    expect([...chips.querySelectorAll("button")].map((b) => b.textContent)).toEqual(EVENT_KINDS.map((k) => "+ " + k + " · " + COUNTS[k]));
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Add Kind error" })); });
    expect(new URLSearchParams(window.location.search).get("t.kind")).toBe("error");
    expect(calls.at(-1)).toBe("/api/sessions/s1-aaaaaaaa/events?kind=error&limit=200&offset=0");
    await waitFor(() => expect(screen.queryByText("On it.")).toBeNull());
    expect(screen.getByText("[tool_result ERROR: Edit] no match")).toBeTruthy();
    const rows = document.querySelectorAll(".spx-log__row");
    expect([...rows].map((r) => r.querySelector(".spx-log__k")?.textContent)).toEqual(["error"]);
  });

  it("switches tabs in the URL: Tool calls, a call's Raw output, and the Diff's paths", async () => {
    const calls = stub();
    at("/sessions?id=s1-aaaaaaaa");
    await screen.findByTestId("session-details");
    await act(async () => { fireEvent.click(screen.getByRole("tab", { name: /Tool calls/ })); });
    expect(new URLSearchParams(window.location.search).get("tab")).toBe("tools");
    expect(calls.at(-1)).toBe("/api/sessions/s1-aaaaaaaa/events?kind=tool&limit=200&offset=0");
    const toolCall = await screen.findByTestId("tool-call-toolu_1");
    await act(async () => { fireEvent.click(toolCall); });
    const q = new URLSearchParams(window.location.search);
    expect([q.get("tab"), q.get("call")]).toEqual(["raw", "toolu_1"]);
    expect(calls.at(-1)).toBe("/api/sessions/s1-aaaaaaaa/events?call=toolu_1&limit=0&offset=0");
    const raw = await screen.findByTestId("raw-rows");
    expect(raw.textContent).toContain('"uuid": "u2#toolu_1"');
    expect(raw.textContent).toContain("[tool_result: Bash] 3 passed");
    await act(async () => { fireEvent.click(screen.getByRole("tab", { name: /Diff/ })); });
    expect(screen.getByText("/r/web/src/App.tsx")).toBeTruthy();
    expect(screen.getByText("×3")).toBeTruthy();
    expect(screen.getByTestId("diff-note").textContent).toContain("not the text it changed");
    await act(async () => { fireEvent.click(screen.getByRole("tab", { name: /Transcript/ })); });
    expect(new URLSearchParams(window.location.search).get("tab")).toBeNull();
  });

  it("raw output without a chosen call says where to choose one", async () => {
    stub();
    at("/sessions?id=s1-aaaaaaaa&tab=raw");
    expect((await screen.findByTestId("no-call")).textContent).toBe("Choose a tool call in the Tool calls tab");
  });

  it("shows the composer, Pause, Save to memory and Stop off, naming the Claude runner, and writes nothing", async () => {
    stub();
    at("/sessions?id=s1-aaaaaaaa");
    await screen.findByTestId("session-details");
    for (const name of ["Pause", "Save to memory", "Stop", "Send"]) {
      const button = screen.getByRole("button", { name }) as HTMLButtonElement;
      expect(button.disabled).toBe(true);
      expect(button.title).toBe(RUNNER_TITLE);
    }
    expect((screen.getByLabelText("Message") as HTMLInputElement).disabled).toBe(true);
    expect(RUNNER_TITLE).toContain("DASH-D1-037");
    for (const write of [api.apiPost, api.apiPut, api.apiPatch, api.apiDelete]) expect(vi.mocked(write)).not.toHaveBeenCalled();
  });
});

describe("Overview recent sessions (DASH-D1-033)", () => {
  it("lists the recent sessions with their own sort and Project chips (rs.), each a link to the session", async () => {
    const calls = stub();
    at("/overview");
    const card = await screen.findByTestId("recent-sessions");
    await within(card).findByTestId("recent-s1-aaaaaaaa");
    expect(calls).toContain("/api/sessions?limit=8&offset=0");
    const order = () => [...card.querySelectorAll("[data-testid^='recent-s']")].map((n) => n.getAttribute("data-testid"));
    expect(order()).toEqual(["recent-s1-aaaaaaaa", "recent-s2-bbbbbbbb", "recent-s3-cccccccc"]);
    const row = within(card).getByTestId("recent-s1-aaaaaaaa");
    expect(row.getAttribute("href")).toBe("/sessions?id=s1-aaaaaaaa");
    expect(within(row).getByText("alpha")).toBeTruthy();
    expect(within(row).getByText("2.5M")).toBeTruthy();
    expect(within(row).getByText("ALPH-T9-001")).toBeTruthy();
    await act(async () => { fireEvent.change(within(card).getByLabelText("Sort recent sessions"), { target: { value: "tokens" } }); });
    expect(window.location.search).toBe("?rs.sort=tokens");
    expect(order()).toEqual(["recent-s1-aaaaaaaa", "recent-s3-cccccccc", "recent-s2-bbbbbbbb"]);
    await act(async () => { fireEvent.click(within(card).getByTestId("rs.sort-dir")); });
    expect(order()).toEqual(["recent-s2-bbbbbbbb", "recent-s3-cccccccc", "recent-s1-aaaaaaaa"]);
    await act(async () => { fireEvent.change(within(card).getByLabelText("Sort recent sessions"), { target: { value: "project" } }); });
    expect(order()).toEqual(["recent-s1-aaaaaaaa", "recent-s3-cccccccc", "recent-s2-bbbbbbbb"]);   // alpha, simplex_mind, then none
    await act(async () => { fireEvent.click(within(card).getByRole("button", { name: "Add Project alpha" })); });
    expect(new URLSearchParams(window.location.search).get("rs.project")).toBe("alpha");
    expect(calls).toContain("/api/sessions?project=alpha&limit=8&offset=0");
    const again = await within(card).findByTestId("recent-s1-aaaaaaaa");
    await act(async () => { fireEvent.click(again); });
    expect(window.location.pathname + window.location.search).toBe("/sessions?id=s1-aaaaaaaa");
  });

  it("draws a context-budget meter per recent session against its window", async () => {
    stub();
    at("/overview");
    const budget = await screen.findByTestId("context-budget");
    const one = await within(budget).findByTestId("budget-s1-aaaaaaaa");
    expect(within(one).getByText("603.2 / 1000 k")).toBeTruthy();
    expect(within(one).getByText("s1-aaaaa · Fix the pass panel")).toBeTruthy();
    expect(within(within(budget).getByTestId("budget-s2-bbbbbbbb")).getByText("48.2 / 200 k")).toBeTruthy();
    expect(within(budget).getAllByRole("meter")).toHaveLength(3);
  });
});

describe("Rulings of 2026-10-17", () => {
  it("adds the Last activity sort, Has subagents and Started chips, with counts, in the URL", async () => {
    const calls = stub();
    at("/sessions");
    await screen.findByTestId("session-row-s1-aaaaaaaa");
    await act(async () => { fireEvent.change(screen.getByLabelText("Sort"), { target: { value: "last" } }); });
    expect(window.location.search).toBe("?sort=last");
    expect(screen.getByTestId("sort-dir").textContent).toBe("Newest first");
    expect(listCalls(calls).at(-1)).toBe("/api/sessions?sort=last&" + TZ + "&limit=50&offset=0");
    expect(within(screen.getByTestId("filter-subagents")).getByText("+ Has subagents · 3")).toBeTruthy();
    expect([...screen.getByTestId("filter-started").querySelectorAll("button")].map((b) => b.textContent))
      .toEqual(["+ Today · 1", "+ Last 7 days · 5", "+ Last 30 days · 8", "+ Older · 2"]);
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Add Has subagents" })); });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Add Started Older" })); });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Add Started Today" })); });
    expect(window.location.search).toBe("?sort=last&subagents=yes&started=today,older");
    expect(listCalls(calls).at(-1)).toBe("/api/sessions?started=today,older&subagents=yes&sort=last&" + TZ + "&limit=50&offset=0");
  });

  it("hides automated sessions behind an Automated chip, off by default, and says how many are hidden", async () => {
    const calls = stub((p) => (p.startsWith("/api/sessions?") && !p.includes("automated=show") ? list([S1, S2], { hidden: 17, total: 2 }) : undefined));
    at("/sessions");
    expect((await screen.findByTestId("hidden-automated")).textContent).toBe("17 automated hidden · the Automated chip shows them");
    expect(listCalls(calls).every((p) => !p.includes("automated"))).toBe(true);
    expect(within(screen.getByTestId("filter-automated")).getByText("+ Automated · 17")).toBeTruthy();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Add Automated" })); });
    expect(window.location.search).toBe("?automated=show");
    expect(listCalls(calls).at(-1)).toBe("/api/sessions?automated=show&" + TZ + "&limit=50&offset=0");
    await waitFor(() => expect(screen.queryByTestId("hidden-automated")).toBeNull());
  });

  it("shows fresh tokens as the figure and the total with cache reads as a labelled second figure and in titles", async () => {
    stub();
    at("/sessions?id=s1-aaaaaaaa");
    const d = await screen.findByTestId("session-details");
    const cell = (label: string) => within(d).getByText(label).nextElementSibling as HTMLElement;
    expect(cell("Tokens").textContent).toBe("2.5M");
    expect(cell("With cache reads").textContent).toBe("90M");
    expect(cell("Subagent tokens").textContent).toBe("400k");
    expect((cell("Tokens").firstElementChild as HTMLElement).title).toContain("With cache reads: 90,000,000");
    const row = await screen.findByTestId("session-row-s1-aaaaaaaa");
    const tok = within(row).getByText("2.5M tok");
    expect(tok.title).toBe("Fresh tokens (input + cache write + output): 2,500,000. With cache reads: 90,000,000.");
  });

  it("says when a session predates recall logging", async () => {
    stub((p) => (p === "/api/sessions/s1-aaaaaaaa" ? { ...DETAIL, details: { ...DETAIL.details, memory_in_context: [], predates_recall_log: true } } : undefined));
    at("/sessions?id=s1-aaaaaaaa");
    const note = await screen.findByTestId("predates-recall");
    expect(note.textContent).toMatch(/^This session predates recall logging \(it begins 2026-10-0\d \d\d:\d\d\): what recall put into its context is not recorded\.$/);
  });

  it("does not say so when the session is covered by the recall log", async () => {
    stub();
    at("/sessions?id=s1-aaaaaaaa");
    await screen.findByTestId("memory-link-ALPH-M-T9-105");
    expect(screen.queryByTestId("predates-recall")).toBeNull();
  });

  it("leaves automated sessions out of the Overview's recent table and counts them", async () => {
    const calls = stub((p) => (p.startsWith("/api/sessions?project") || p === "/api/sessions?limit=8&offset=0" ? list([S1], { hidden: 108, hidden_here: 5 }) : undefined));
    at("/overview");
    // the automated sessions among these rows (hidden_here), not the 108 of the whole history
    expect((await screen.findByTestId("recent-hidden")).textContent).toBe("5 automated sessions (no user prompt) left out among these");
    expect(calls.filter((p) => p.includes("limit=8")).every((p) => !p.includes("automated"))).toBe(true);
    expect(within(screen.getByTestId("recent-s1-aaaaaaaa")).getByText("2.5M").title).toContain("With cache reads: 90,000,000");
  });
});

describe("Sessions without a stored header", () => {
  it("names the brain command that builds them, and nothing when every header is there", async () => {
    stub((p) => (p.startsWith("/api/sessions?") && p.includes("started=older") ? list([S3], { without_header: 301 }) : undefined));
    at("/sessions");
    await screen.findByTestId("session-row-s1-aaaaaaaa");
    expect(screen.queryByTestId("without-header")).toBeNull();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Add Started Older" })); });
    expect((await screen.findByTestId("without-header")).textContent)
      .toBe("301 without a stored header (ingested before headers existed): no title, tickets or files until simplex history ingest --rebuild-headers runs once");
  });
});

describe("Fix round 1: paging by offset, and sort and filter on every list", () => {
  it("reaches every row of a transcript longer than the server's cap, a page at a time by offset", async () => {
    const big = Array.from({ length: LIMIT_MAX + 150 }, (_, k) => ev(k, "user", "line " + k));
    const calls = stub((p) => (p.startsWith("/api/sessions/s1-aaaaaaaa/events?") ? eventsAnswer(p, big) : undefined));
    at("/sessions?id=s1-aaaaaaaa");
    await screen.findByText("line 199");
    expect(screen.queryByText("line 200")).toBeNull();
    for (let k = 1; k <= 10; k++) {
      const more = await screen.findByRole("button", { name: /^Load more · \d+ left$/ });
      await act(async () => { fireEvent.click(more); });
      await screen.findByText("line " + Math.min(k * 200 + 199, LIMIT_MAX + 149));
    }
    expect(screen.getByText("line " + (LIMIT_MAX + 149))).toBeTruthy();
    expect(screen.queryByRole("button", { name: /^Load more/ })).toBeNull();
    const pages = calls.filter((p) => p.startsWith("/api/sessions/s1-aaaaaaaa/events?"));
    expect(pages.every((p) => p.includes("limit=200"))).toBe(true);
    expect(pages.at(-1)).toBe("/api/sessions/s1-aaaaaaaa/events?limit=200&offset=2000");
    expect(document.querySelectorAll(".spx-log__row")).toHaveLength(LIMIT_MAX + 150);
  });

  it("orders the transcript newest first with t.dir=desc", async () => {
    const calls = stub();
    at("/sessions?id=s1-aaaaaaaa");
    await screen.findByText("On it.");
    expect(screen.getByTestId("t.sort-dir").textContent).toBe("Oldest first");
    await act(async () => { fireEvent.click(screen.getByTestId("t.sort-dir")); });
    expect(new URLSearchParams(window.location.search).get("t.dir")).toBe("desc");
    expect(calls.at(-1)).toBe("/api/sessions/s1-aaaaaaaa/events?dir=desc&limit=200&offset=0");
    await waitFor(() => expect(document.querySelector(".spx-log__row .spx-log__m")?.textContent).toBe("[tool_result ERROR: Edit] no match"));
    await act(async () => { fireEvent.click(screen.getByTestId("t.sort-dir")); });
    expect(new URLSearchParams(window.location.search).get("t.dir")).toBeNull();
  });

  it("pages the session list by offset", async () => {
    const many = Array.from({ length: 120 }, (_, k) => session("s-" + String(k).padStart(3, "0"), { title: "Session number " + k }));
    const calls = stub((p) => {
      if (!p.startsWith("/api/sessions?") || p === SESSIONS_COUNT_PATH) return undefined;
      const q = new URLSearchParams(p.split("?")[1]);
      const offset = Number(q.get("offset"));
      return list(many.slice(offset, offset + Number(q.get("limit"))), { total: 120 });
    });
    at("/sessions");
    await screen.findByTestId("session-row-s-049");
    expect(screen.queryByTestId("session-row-s-050")).toBeNull();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Load more" })); });
    await screen.findByTestId("session-row-s-099");
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Load more" })); });
    await screen.findByTestId("session-row-s-119");
    expect(screen.queryByRole("button", { name: "Load more" })).toBeNull();
    expect(listCalls(calls).slice(-2)).toEqual([
      "/api/sessions?" + TZ + "&limit=50&offset=50", "/api/sessions?" + TZ + "&limit=50&offset=100"]);
    expect(screen.getAllByTestId(/^session-row-/)).toHaveLength(120);
  });

  it("filters the tool calls by tool and result and sorts them by time or tool, keys c.", async () => {
    const calls = stub();
    at("/sessions?id=s1-aaaaaaaa&tab=tools");
    await screen.findByTestId("tool-call-toolu_1");
    expect([...screen.getByTestId("filter-c.tool").querySelectorAll("button")].map((b) => b.textContent)).toEqual(["+ Bash · 1", "+ Edit · 1"]);
    expect([...screen.getByTestId("filter-c.result").querySelectorAll("button")].map((b) => b.textContent)).toEqual(["+ OK · 1", "+ Error · 0", "+ No result · 0"]);
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Add Tool Edit" })); });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Add Result Error" })); });
    expect(window.location.search).toBe("?id=s1-aaaaaaaa&tab=tools&c.tool=Edit&c.result=error");
    expect(calls.at(-1)).toBe("/api/sessions/s1-aaaaaaaa/events?kind=tool&tool=Edit&result=error&limit=200&offset=0");
    await act(async () => { fireEvent.change(screen.getByLabelText("Sort tool calls"), { target: { value: "tool" } }); });
    expect(new URLSearchParams(window.location.search).get("c.sort")).toBe("tool");
    expect(calls.at(-1)).toBe("/api/sessions/s1-aaaaaaaa/events?kind=tool&tool=Edit&result=error&sort=tool&limit=200&offset=0");
    await act(async () => { fireEvent.click(screen.getByTestId("c.sort-dir")); });
    expect(calls.at(-1)).toBe("/api/sessions/s1-aaaaaaaa/events?kind=tool&tool=Edit&result=error&sort=tool&dir=desc&limit=200&offset=0");
  });

  it("filters the files changed by top folder and extension and sorts them by path or edits, keys d.", async () => {
    stub();
    at("/sessions?id=s1-aaaaaaaa&tab=diff");
    await screen.findByText("/r/web/src/App.tsx");
    const paths = () => [...document.querySelectorAll(".spx-log__m")].map((n) => n.textContent);
    expect(paths()).toEqual(["/r/server/app.py", "/r/web/src/App.tsx"]);                 // path A–Z
    expect([...screen.getByTestId("filter-d.folder").querySelectorAll("button")].map((b) => b.textContent)).toEqual(["+ server · 1", "+ web · 1"]);
    expect([...screen.getByTestId("filter-d.ext").querySelectorAll("button")].map((b) => b.textContent)).toEqual(["+ py · 1", "+ tsx · 1"]);
    await act(async () => { fireEvent.change(screen.getByLabelText("Sort files"), { target: { value: "edits" } }); });
    expect(paths()).toEqual(["/r/web/src/App.tsx", "/r/server/app.py"]);                 // 3 edits, then 1
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Add Extension py" })); });
    expect(paths()).toEqual(["/r/server/app.py"]);
    expect(window.location.search).toBe("?id=s1-aaaaaaaa&tab=diff&d.sort=edits&d.ext=py");
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Add Folder web" })); });
    expect(screen.getByTestId("empty").textContent).toBe("No files match");               // AND across groups
  });

  it("filters memory in context by type and sorts it by id or importance, keys m.", async () => {
    stub();
    at("/sessions?id=s1-aaaaaaaa");
    const box = await screen.findByTestId("memory-in-context");
    const ids = () => [...box.querySelectorAll("a")].map((a) => a.getAttribute("data-testid"));
    expect(ids()).toEqual(["memory-link-9999", "memory-link-ALPH-M-T9-105", "memory-link-SIMP-M-T9-042"]);      // id, A-Z as text
    await act(async () => { fireEvent.change(screen.getByLabelText("Sort memories"), { target: { value: "importance" } }); });
    expect(ids()).toEqual(["memory-link-SIMP-M-T9-042", "memory-link-ALPH-M-T9-105", "memory-link-9999"]);      // 9, 6, then none
    await act(async () => { fireEvent.click(screen.getByTestId("m.sort-dir")); });
    expect(ids()).toEqual(["memory-link-ALPH-M-T9-105", "memory-link-SIMP-M-T9-042", "memory-link-9999"]);      // least first; none still last
    expect([...screen.getByTestId("filter-m.type").querySelectorAll("button")].map((b) => b.textContent))
      .toEqual(["+ fact · 1", "+ decision · 1", "+ not in memory · 1"]);
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Add Type decision" })); });
    expect(ids()).toEqual(["memory-link-SIMP-M-T9-042"]);
    expect(window.location.search).toBe("?id=s1-aaaaaaaa&m.sort=importance&m.dir=asc&m.type=decision");
  });
});
