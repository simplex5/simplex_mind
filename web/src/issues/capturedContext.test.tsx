import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { App } from "../App";
import { TOKEN_KEY } from "../api";
import type { Capture, CaptureContext, Issue, IssueList, IssueProject, PromptTemplate } from "../api/types";
import {
  CONSOLE_KIND_FILTER, CONSOLE_ORDER_KEY, CONTEXT_HEAD, INCLUDE_LABEL, NETWORK_ORDER_KEY, NETWORK_STATUS_FILTER, NO_CONSOLE_MATCH, NO_CONTEXT,
  NO_NETWORK_MATCH,
} from "./CapturedContext";
import { clockTime, INCLUDE_KEY, includeByDefault, isFailed, orderConsole, orderNetwork, readInclude, writeInclude } from "./context";
import { BATCH_CONTEXT_FAILED } from "./BatchDialog";
import { batchPacket, issuePacket, withTemplate } from "./packet";

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function issue(id: string, over: Partial<Issue> = {}): Issue {
  return {
    id, project: "alpha", title: "Title of " + id, severity: "minor", priority: "medium", status: "open", origin: "user_report", area: "", expected: "", actual: "",
    repro: [], capture: null, capture_path: null, pins: [], docs: [], pinned_image_path: null, pins_fingerprint: "fp",
    created_at: "2026-10-10 10:00:00", updated_at: "2026-10-10 10:00:00", notes: null, ...over,
  };
}

function cap(id: string, name: string, issueId: string | null, hasContext: boolean): Capture {
  return { id, name, path: "/d/data/captures/" + id + ".png", w: 1000, h: 500, time: "2026-10-17T14:21:07.000Z", issue: issueId, source: null, has_context: hasContext };
}

const PROJECTS: IssueProject[] = [{ name: "alpha", branch: "feat/pass-panel", commit: "a41c9e2" }];
const FIX: PromptTemplate = { id: "fix", name: "Fix this issue", intro: "Fix the issue below.", outro: "Then stop." };

// The console is posted out of time order here on purpose: the screen and the packet order it by time.
const CTX: CaptureContext = {
  capture: "c000000000001", received: "2026-10-17T14:21:09.000Z", page: { origin: "http://app.test", url: "http://app.test/passes" }, window_s: 30,
  console: [
    { time: "2026-10-17T14:21:05.000Z", kind: "warn", text: "ResizeObserver loop completed" },
    { time: "2026-10-17T14:21:02.000Z", kind: "error", text: "TypeError: x is undefined\n    at f (app.js:1)" },
    { time: "2026-10-17T14:21:06.000Z", kind: "log", text: "ready" },
    { time: "2026-10-17T14:21:07.000Z", kind: "info", text: "polling" },
  ],
  network: [
    { method: "GET", url: "/api/passes", status: 200, ms: 182 },
    { method: "PUT", url: "/api/prefs/filters", status: 409, ms: 88.4 },
    { method: "POST", url: "/api/save", status: 0, ms: 3001 },
  ],
};
/** Warnings and 2xx only: the switch's default is off. */
const QUIET: CaptureContext = { ...CTX, console: [{ time: "2026-10-17T14:21:05.000Z", kind: "warn", text: "slow" }], network: [{ method: "GET", url: "/a", status: 204, ms: 3 }] };

interface Srv { issues: Issue[]; captures: Capture[]; contexts: Record<string, CaptureContext>; paths: string[] }

function server(issues: Issue[], captures: Capture[], contexts: Record<string, CaptureContext> = {}): Srv {
  const srv: Srv = { issues, captures, contexts, paths: [] };
  vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    srv.paths.push(method + " " + path);
    if (path === "/api/health") return json({ ok: true, version: "0.1.0", brain_root: "/b", brain_found: true });
    if (path === "/api/issues?spend=1" || path === "/api/issues") return json({ issues: srv.issues, projects: PROJECTS } satisfies IssueList);
    if (path.endsWith("/spend")) return json({ tokens: 0, main_tokens: 0, subagent_tokens: 0, attempts: 0, sessions: 0, circling: false, limit: { attempts: 3, tokens_k: 80 }, history: [] });
    if (path === "/api/templates") return json([FIX]);
    if (path === "/api/captures") return json(srv.captures);
    const ctx = /^\/api\/captures\/([^/]+)\/context$/.exec(path);
    if (ctx) {
      const got = srv.contexts[decodeURIComponent(ctx[1] as string)];
      return got ? json(got) : json({ error: "no context for this capture" }, 404);
    }
    if (path.endsWith("/image")) return new Response(new Uint8Array([0x89, 0x50, 0x4e, 0x47]), { status: 200, headers: { "Content-Type": "image/png" } });
    if (path === "/api/settings") return json({ watch_folder: "/w", watch_folder_display: "/w", watch_folder_exists: true, circle_limit: {} });
    if (method === "PATCH") return json(srv.issues[0]);
    return json([]);
  }));
  return srv;
}

function open(path: string) {
  window.history.replaceState(null, "", path);
  render(<App />);
}

const query = () => new URLSearchParams(window.location.search);
const section = () => screen.getByTestId("captured-context");
/** The console rows as `kind text`, in the order shown. */
const consoleRows = () => Array.from(screen.getByTestId("context-console").querySelectorAll(".spx-log__row"))
  .map((r) => (r.querySelector(".spx-log__k")?.textContent ?? "") + " " + (r.querySelector(".spx-log__m")?.textContent ?? ""));
const networkRows = () => screen.queryAllByTestId("network-row").map((r) => r.textContent);

const SHOT = issue("ALPH-T9-001", { capture: "c000000000001", capture_path: "/d/data/captures/c000000000001.png", pins: [{ x: 10, y: 20, note: "here" }] });

beforeEach(() => {
  window.localStorage.setItem(TOKEN_KEY, "tok-9");
  URL.createObjectURL = vi.fn(() => "blob:capture");
  URL.revokeObjectURL = vi.fn();
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  window.localStorage.clear();
  window.history.replaceState(null, "", "/");
});

describe("the captured context section", () => {
  it("shows below the pins: console lines in the inverse LogStream oldest first, and the network table with failed requests as danger badges", async () => {
    server([SHOT], [cap("c000000000001", "shot.png", SHOT.id, true)], { c000000000001: CTX });
    open("/review/issues?id=ALPH-T9-001");
    await screen.findByTestId("context-console");
    const pin = screen.getByTestId("pin-row");
    expect(pin.compareDocumentPosition(section()) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(within(section()).getByText(CONTEXT_HEAD)).toBeTruthy();
    expect(screen.getByTestId("context-console").querySelector(".spx-log--inverse")).not.toBeNull();
    expect(consoleRows()).toEqual(["error TypeError: x is undefined\n    at f (app.js:1)", "warn ResizeObserver loop completed", "log ready", "info polling"]);
    const times = Array.from(screen.getByTestId("context-console").querySelectorAll(".spx-log__t")).map((t) => t.textContent);
    expect(times).toEqual([CTX.console[1], CTX.console[0], CTX.console[2], CTX.console[3]].map((l) => clockTime(l?.time ?? "")));
    expect(networkRows()).toEqual(["GET/api/passes200182ms", "PUT/api/prefs/filters40988ms", "POST/api/save03001ms"]);
    const rows = screen.getAllByTestId("network-row");
    expect(rows.map((r) => r.hasAttribute("data-failed"))).toEqual([false, true, true]);
    expect(within(rows[1] as HTMLElement).getByText("409").className).toContain("spx-badge");
    expect(within(rows[2] as HTMLElement).getByText("0").className).toContain("spx-badge");
    expect(within(rows[0] as HTMLElement).getByText("200").className).not.toContain("spx-badge");
  });

  it("filters the console by Kind chips and the network by Status chips, in the URL under ctx., with counts", async () => {
    server([SHOT], [cap("c000000000001", "shot.png", SHOT.id, true)], { c000000000001: CTX });
    open("/review/issues?id=ALPH-T9-001");
    await screen.findByTestId("context-console");
    const kinds = within(screen.getByTestId("context-console")).getByTestId("filter-ctx.kind");
    expect(kinds.textContent).toContain("+ error · 1");
    fireEvent.click(within(kinds).getByRole("button", { name: "Add Kind error" }));
    expect(query().get("ctx.kind")).toBe("error");
    fireEvent.click(within(kinds).getByRole("button", { name: "Add Kind warn" }));
    expect(query().get("ctx.kind")).toBe("error,warn");
    await waitFor(() => expect(consoleRows()).toEqual(["error TypeError: x is undefined\n    at f (app.js:1)", "warn ResizeObserver loop completed"]));
    const status = within(screen.getByTestId("context-network")).getByTestId("filter-ctx.status");
    expect(status.textContent).toContain("+ failed · 2");
    expect(status.textContent).toContain("+ ok · 1");
    fireEvent.click(within(status).getByRole("button", { name: "Add Status failed" }));
    expect(query().get("ctx.status")).toBe("failed");
    await waitFor(() => expect(networkRows()).toEqual(["PUT/api/prefs/filters40988ms", "POST/api/save03001ms"]));
    fireEvent.click(within(status).getByRole("button", { name: "Remove Status failed" }));
    fireEvent.click(within(status).getByRole("button", { name: "Add Status ok" }));
    await waitFor(() => expect(networkRows()).toEqual(["GET/api/passes200182ms"]));
  });

  it("each list has its own order toggle in the URL: ctx.console.order and ctx.network.order", async () => {
    server([SHOT], [cap("c000000000001", "shot.png", SHOT.id, true)], { c000000000001: CTX });
    open("/review/issues?id=ALPH-T9-001");
    await screen.findByTestId("context-console");
    const consoleDir = screen.getByTestId("context-console-dir");
    expect(consoleDir.textContent).toBe("Oldest first");
    fireEvent.click(consoleDir);
    expect(query().get(CONSOLE_ORDER_KEY)).toBe("desc");
    expect(query().get(NETWORK_ORDER_KEY)).toBeNull();
    await waitFor(() => expect(consoleRows()[0]).toBe("info polling"));
    expect(networkRows()[0]).toBe("GET/api/passes200182ms");
    fireEvent.click(screen.getByTestId("context-network-dir"));
    expect(query().get(NETWORK_ORDER_KEY)).toBe("desc");
    await waitFor(() => expect(networkRows()).toEqual(["POST/api/save03001ms", "PUT/api/prefs/filters40988ms", "GET/api/passes200182ms"]));
    fireEvent.click(screen.getByTestId("context-console-dir"));
    expect(query().get(CONSOLE_ORDER_KEY)).toBeNull();
    await waitFor(() => expect(consoleRows()[0]).toBe("error TypeError: x is undefined\n    at f (app.js:1)"));
  });

  it("opens with its chips and orders from the URL, and says when a filter leaves a list empty", async () => {
    server([SHOT], [cap("c000000000001", "shot.png", SHOT.id, true)], { c000000000001: QUIET });
    open("/review/issues?id=ALPH-T9-001&ctx.kind=error&ctx.status=failed&ctx.console.order=desc");
    expect(await screen.findByText(NO_CONSOLE_MATCH)).toBeTruthy();
    expect(screen.getByText(NO_NETWORK_MATCH)).toBeTruthy();
    expect(within(screen.getByTestId("filter-ctx.kind")).getByRole("button", { name: "Remove Kind error" })).toBeTruthy();
  });

  it("the URL keys are the section's own, prefixed ctx.", () => {
    expect(CONSOLE_KIND_FILTER.key).toBe("ctx.kind");
    expect(NETWORK_STATUS_FILTER.key).toBe("ctx.status");
    expect(CONSOLE_ORDER_KEY).toBe("ctx.console.order");
    expect(NETWORK_ORDER_KEY).toBe("ctx.network.order");
  });

  it("shows the dashed empty state for a screenshot without a context, and reads nothing for it", async () => {
    const srv = server([SHOT], [cap("c000000000001", "shot.png", SHOT.id, false)]);
    open("/review/issues?id=ALPH-T9-001");
    const empty = await screen.findByTestId("no-context");
    expect(empty.textContent).toBe(NO_CONTEXT);
    expect(NO_CONTEXT).toBe("No console or network capture with this screenshot");
    expect(empty.style.border).toContain("dashed");
    expect(screen.queryByRole("switch", { name: INCLUDE_LABEL })).toBeNull();
    expect(srv.paths.some((p) => p.endsWith("/context"))).toBe(false);
  });

  it("a context with nothing in it, or one gone (404), is the empty state too; no screenshot, no section", async () => {
    server([SHOT], [cap("c000000000001", "shot.png", SHOT.id, true)], { c000000000001: { ...CTX, console: [], network: [] } });
    open("/review/issues?id=ALPH-T9-001");
    expect((await screen.findByTestId("no-context")).textContent).toBe(NO_CONTEXT);
    cleanup();
    server([SHOT], [cap("c000000000001", "shot.png", SHOT.id, true)], {});
    open("/review/issues?id=ALPH-T9-001");
    expect((await screen.findByTestId("no-context")).textContent).toBe(NO_CONTEXT);
    cleanup();
    server([issue("ALPH-T9-001")], [cap("c000000000001", "shot.png", null, true)], { c000000000001: CTX });
    open("/review/issues?id=ALPH-T9-001");
    await screen.findByTestId("no-screenshot");
    expect(screen.queryByTestId("captured-context")).toBeNull();
  });

  it("shows on the new issue form for its chosen screenshot, without the Include in packet switch", async () => {
    server([], [cap("c000000000001", "shot.png", null, true)], { c000000000001: CTX });
    open("/review/issues?id=new");
    const editor = await screen.findByTestId("issue-editor");
    await waitFor(() => expect(within(editor).getByLabelText("Screenshot").querySelectorAll("option").length).toBe(2));
    fireEvent.change(within(editor).getByLabelText("Screenshot"), { target: { value: "c000000000001" } });
    await screen.findByTestId("context-console");
    expect(screen.queryByRole("switch", { name: INCLUDE_LABEL })).toBeNull();
  });
});

describe("while the capture list is not known", () => {
  /** The stub with GET /api/captures held (never answered) or failing with a 500. */
  function listHeld(mode: "pending" | "failed", issues: Issue[]) {
    const srv = server(issues, [cap("c000000000001", "shot.png", SHOT.id, true)], { c000000000001: CTX });
    const inner = globalThis.fetch;
    vi.stubGlobal("fetch", vi.fn((path: string, init?: RequestInit) => {
      if (path === "/api/captures") return mode === "pending" ? new Promise<Response>(() => undefined) : Promise.resolve(json({ error: "boom" }, 500));
      return inner(path, init);
    }));
    return srv;
  }

  for (const mode of ["pending", "failed"] as const) {
    it("the editor shows loading, not the empty state (" + mode + ")", async () => {
      listHeld(mode, [SHOT]);
      open("/review/issues?id=ALPH-T9-001");
      await screen.findByTestId("pin-row");
      expect(await screen.findByTestId("context-loading")).toBeTruthy();
      await act(async () => { await new Promise((r) => setTimeout(r, 30)); });
      expect(screen.getByTestId("context-loading")).toBeTruthy();
      expect(screen.queryByTestId("no-context")).toBeNull();
    });
  }

  it("the batch Copy waits for it", async () => {
    listHeld("pending", [SHOT]);
    open("/review/issues");
    await screen.findByTestId("issue-row-" + SHOT.id);
    fireEvent.click(screen.getByRole("button", { name: "Send open to Claude" }));
    const copy = await screen.findByRole("button", { name: "Copy 1 in this order" }) as HTMLButtonElement;
    await act(async () => { await new Promise((r) => setTimeout(r, 30)); });
    expect(copy.disabled).toBe(true);
    expect(screen.getByTestId("batch-context-loading")).toBeTruthy();
  });

  it("a batch of issues without screenshots does not wait for it", async () => {
    listHeld("pending", [issue("ALPH-T9-001")]);
    open("/review/issues");
    await screen.findByTestId("issue-row-ALPH-T9-001");
    fireEvent.click(screen.getByRole("button", { name: "Send open to Claude" }));
    const copy = await screen.findByRole("button", { name: "Copy 1 in this order" }) as HTMLButtonElement;
    expect(copy.disabled).toBe(false);
  });
});

describe("Include in packet", () => {
  it("is on by default when the context has an error or a failed request, and the packet gets Console and Failed requests", async () => {
    server([SHOT], [cap("c000000000001", "shot.png", SHOT.id, true)], { c000000000001: CTX });
    open("/review/issues?id=ALPH-T9-001");
    const toggle = await screen.findByRole("switch", { name: INCLUDE_LABEL }) as HTMLInputElement;
    expect(toggle.checked).toBe(true);
    await waitFor(() => expect(screen.getByTestId("packet").textContent).toBe(withTemplate(FIX, issuePacket(SHOT, PROJECTS[0], CTX))));
    expect(screen.getByTestId("packet").textContent).toContain("Console\n  [" + clockTime("2026-10-17T14:21:02.000Z") + "] error: TypeError");
  });

  it("turned off leaves the sections out, is remembered per issue in localStorage, and holds after a reload", async () => {
    server([SHOT], [cap("c000000000001", "shot.png", SHOT.id, true)], { c000000000001: CTX });
    open("/review/issues?id=ALPH-T9-001");
    const toggle = await screen.findByRole("switch", { name: INCLUDE_LABEL });
    fireEvent.click(toggle);
    expect((toggle as HTMLInputElement).checked).toBe(false);
    expect(screen.getByTestId("packet").textContent).toBe(withTemplate(FIX, issuePacket(SHOT, PROJECTS[0])));
    expect(screen.getByTestId("packet").textContent).not.toContain("Failed requests");
    expect(JSON.parse(window.localStorage.getItem(INCLUDE_KEY) ?? "{}")).toEqual({ "ALPH-T9-001": false });
    cleanup();
    server([SHOT], [cap("c000000000001", "shot.png", SHOT.id, true)], { c000000000001: CTX });
    open("/review/issues?id=ALPH-T9-001");
    expect((await screen.findByRole("switch", { name: INCLUDE_LABEL }) as HTMLInputElement).checked).toBe(false);
    await waitFor(() => expect(screen.getByTestId("packet").textContent).toBe(withTemplate(FIX, issuePacket(SHOT, PROJECTS[0]))));
  });

  it("is off by default for warnings and successful requests only, and turned on adds what there is", async () => {
    server([SHOT], [cap("c000000000001", "shot.png", SHOT.id, true)], { c000000000001: QUIET });
    open("/review/issues?id=ALPH-T9-001");
    const toggle = await screen.findByRole("switch", { name: INCLUDE_LABEL }) as HTMLInputElement;
    expect(toggle.checked).toBe(false);
    expect(screen.getByTestId("packet").textContent).not.toContain("Console");
    fireEvent.click(toggle);
    expect(screen.getByTestId("packet").textContent).toContain("\n\nConsole\n  [" + clockTime("2026-10-17T14:21:05.000Z") + "] warn: slow");
    expect(screen.getByTestId("packet").textContent).not.toContain("Failed requests");
    expect(readInclude("ALPH-T9-001")).toBe(true);
  });

  it("includeByDefault, isFailed, and storage that refuses", () => {
    expect(includeByDefault(CTX)).toBe(true);
    expect(includeByDefault(QUIET)).toBe(false);
    expect(includeByDefault({ ...QUIET, network: [{ method: "GET", url: "/x", status: 0, ms: 1 }] })).toBe(true);
    expect([399, 400, 0, 200, 500].map((status) => isFailed({ status }))).toEqual([false, true, true, false, true]);
    expect(readInclude("X")).toBeNull();
    writeInclude("X", true);
    writeInclude("Y", false);
    expect([readInclude("X"), readInclude("Y")]).toEqual([true, false]);
    window.localStorage.setItem(INCLUDE_KEY, "not json");
    expect(readInclude("X")).toBeNull();
    const set = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new Error("full"); });
    const get = vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => { throw new Error("blocked"); });
    expect(() => writeInclude("X", true)).not.toThrow();
    expect(readInclude("X")).toBeNull();
    set.mockRestore();
    get.mockRestore();
  });
});

describe("the packet's context sections (packet.ts)", () => {
  const BASE = issue("ALPH-T9-001", { title: "Clipped", severity: "major", actual: "It wraps", repro: ["Open the panel"], capture: "c000000000001", capture_path: "/d/c1.png" });

  it("adds Console (errors and warnings, oldest first) and Failed requests after Repro steps, exactly", () => {
    const t = (iso: string) => clockTime(iso);
    expect(issuePacket(BASE, PROJECTS[0], CTX)).toBe([
      "## ALPH-T9-001 · Clipped",
      "alpha @ feat/pass-panel (a41c9e2)",
      "Severity: major",
      "",
      "Actual",
      "It wraps",
      "",
      "Repro steps",
      "  1. Open the panel",
      "",
      "Console",
      "  [" + t("2026-10-17T14:21:02.000Z") + "] error: TypeError: x is undefined",
      "        at f (app.js:1)",
      "  [" + t("2026-10-17T14:21:05.000Z") + "] warn: ResizeObserver loop completed",
      "",
      "Failed requests",
      "  PUT /api/prefs/filters -> 409 (88 ms)",
      "  POST /api/save -> 0 (3001 ms)",
      "",
      "Screenshot: /d/c1.png",
    ].join("\n"));
  });

  it("leaves out a section with nothing in it, and both without a context", () => {
    expect(issuePacket(BASE, PROJECTS[0], null)).toBe(issuePacket(BASE, PROJECTS[0]));
    expect(issuePacket(BASE, PROJECTS[0], { ...CTX, console: [], network: [] })).toBe(issuePacket(BASE, PROJECTS[0]));
    const onlyFailed = issuePacket(BASE, PROJECTS[0], { ...CTX, console: [{ time: "t", kind: "log", text: "x" }] });
    expect(onlyFailed).not.toContain("Console");
    expect(onlyFailed).toContain("  1. Open the panel\n\nFailed requests\n  PUT /api/prefs/filters -> 409 (88 ms)\n  POST /api/save -> 0 (3001 ms)\n\nScreenshot:");
    const onlyConsole = issuePacket(BASE, PROJECTS[0], { ...CTX, network: [{ method: "GET", url: "/a", status: 200, ms: 1 }] });
    expect(onlyConsole).not.toContain("Failed requests");
    expect(onlyConsole).toContain("\n\nConsole\n");
  });

  it("orders by time with an unreadable time last, and the network by when the requests were made", () => {
    const lines = [{ time: "x", kind: "log" as const, text: "a" }, { time: "2026-10-17T14:00:02Z", kind: "log" as const, text: "b" }, { time: "2026-10-17T14:00:01Z", kind: "log" as const, text: "c" }];
    expect(orderConsole(lines, "asc").map((l) => l.text)).toEqual(["c", "b", "a"]);
    expect(orderConsole(lines, "desc").map((l) => l.text)).toEqual(["b", "c", "a"]);
    expect(orderNetwork(CTX.network, "desc").map((r) => r.status)).toEqual([0, 409, 200]);
    expect(clockTime("not a time")).toBe("not a time");
    expect(clockTime("")).toBe("");
  });
});

describe("the batch packet (Send open to Claude)", () => {
  const A = issue("ALPH-T9-001", { severity: "blocker", capture: "c000000000001", capture_path: "/d/c1.png" });   // error: on by default
  const B = issue("ALPH-T9-002", { severity: "major", capture: "c000000000002", capture_path: "/d/c2.png" });     // quiet: off by default
  const C = issue("ALPH-T9-003", { severity: "minor", capture: "c000000000003", capture_path: "/d/c3.png" });     // quiet, but switched on
  const D = issue("ALPH-T9-004", { severity: "polish", capture: "c000000000004", capture_path: "/d/c4.png" });    // error, but switched off
  const E = issue("ALPH-T9-005", { severity: "polish", capture: "c000000000005", capture_path: "/d/c5.png" });    // no context
  const CAPS = [cap("c000000000001", "a.png", A.id, true), cap("c000000000002", "b.png", B.id, true), cap("c000000000003", "c.png", C.id, true),
    cap("c000000000004", "d.png", D.id, true), cap("c000000000005", "e.png", E.id, false)];

  function clipboard(): ReturnType<typeof vi.fn> {
    const writeText = vi.fn(async () => undefined);
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText } });
    return writeText;
  }

  it("carries each issue's captured context when its switch is on, the same sections as its own packet", async () => {
    const writeText = clipboard();
    writeInclude(C.id, true);
    writeInclude(D.id, false);
    const srv = server([A, B, C, D, E], CAPS, { c000000000001: CTX, c000000000002: QUIET, c000000000003: QUIET, c000000000004: CTX });
    open("/review/issues");
    await screen.findByTestId("issue-row-" + A.id);
    await waitFor(() => expect(srv.paths).toContain("GET /api/captures"));
    fireEvent.click(screen.getByRole("button", { name: "Send open to Claude" }));
    const copy = await screen.findByRole("button", { name: "Copy 5 in this order" }) as HTMLButtonElement;
    await waitFor(() => expect(copy.disabled).toBe(false));
    fireEvent.click(copy);
    const want = batchPacket(FIX, [A, B, C, D, E], PROJECTS, { [A.id]: CTX, [C.id]: QUIET });
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(want));
    expect(want).toContain(issuePacket(A, PROJECTS[0], CTX));
    expect(want).toContain(issuePacket(C, PROJECTS[0], QUIET));
    expect(want).toContain(issuePacket(B, PROJECTS[0]) + "\n\n---");
    expect(want).toContain(issuePacket(D, PROJECTS[0]) + "\n\n---");
    expect(want.match(/\nFailed requests\n/g)).toHaveLength(1);
    // the screenshot without a context is never read
    expect(srv.paths.filter((p) => p.includes("c000000000005/context"))).toEqual([]);
  });

  it("waits for the contexts before Copy, and names an issue whose context could not be read", async () => {
    const writeText = clipboard();
    let release: () => void = () => undefined;
    const gate = new Promise<void>((r) => { release = r; });
    server([A, B], CAPS.slice(0, 2), { c000000000001: CTX });
    const inner = globalThis.fetch;
    vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
      if (path.endsWith("c000000000001/context")) { await gate; return inner(path, init); }
      if (path.endsWith("c000000000002/context")) return json({ error: "boom" }, 500);
      return inner(path, init);
    }));
    open("/review/issues");
    await screen.findByTestId("issue-row-" + A.id);
    await waitFor(() => expect(screen.getByRole("button", { name: "Send open to Claude" })).toBeTruthy());
    await act(async () => { await new Promise((r) => setTimeout(r, 20)); });
    fireEvent.click(screen.getByRole("button", { name: "Send open to Claude" }));
    const copy = await screen.findByRole("button", { name: "Copy 2 in this order" }) as HTMLButtonElement;
    await waitFor(() => expect(screen.getByTestId("batch-context-failed").textContent).toBe(BATCH_CONTEXT_FAILED + B.id));
    expect(copy.disabled).toBe(true);
    expect(screen.getByTestId("batch-context-loading")).toBeTruthy();
    await act(async () => { release(); });
    await waitFor(() => expect(copy.disabled).toBe(false));
    fireEvent.click(copy);
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(batchPacket(FIX, [A, B], PROJECTS, { [A.id]: CTX })));
  });
});

describe("the Captures grid", () => {
  it("shows a CONTEXT badge on a card whose capture has a context", async () => {
    server([], [cap("c000000000001", "with.png", null, true), cap("c000000000002", "without.png", null, false)]);
    open("/review/captures");
    await screen.findAllByTestId("capture-card");
    const cards = screen.getAllByTestId("capture-card");
    const of = (name: string) => cards.find((c) => c.textContent?.includes(name)) as HTMLElement;
    expect(within(of("with.png")).getByTestId("context-badge").textContent).toBe("Context");
    expect(within(of("without.png")).queryByTestId("context-badge")).toBeNull();
    await act(async () => undefined);
  });
});
