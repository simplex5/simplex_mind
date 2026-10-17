import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { App } from "../App";
import { TOKEN_KEY } from "../api";
import type { Capture, ChecklistMarks, FailedStep, Issue, IssueAfter, SpendEntry, IssueProject, IssueSpend } from "../api/types";
import { BEFORE_GONE, NO_AFTER_YET, NO_BEFORE } from "./CompareView";
import { afterOptions, ago, fixingSession, nextAfter, shortSession, sliderClip } from "./model";
import { parentOf } from "../shell/back";
import { DETAIL_EMPTY, FULL_TEXT, NO_SESSION, QUEUE_EMPTY, QUEUE_NONE_MATCH, STEPS_EMPTY, STILL_BROKEN_LABEL } from "./VerifyScreen";

interface Call { method: string; path: string; body: unknown }

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function issue(id: string, over: Partial<Issue> = {}): Issue {
  return {
    id, project: "alpha", title: "Title of " + id, severity: "minor", priority: "medium", status: "pending_user_verification", area: "", expected: "", actual: "",
    repro: [], capture: null, capture_path: null, pins: [], pins_fingerprint: "fp", docs: [], pinned_image_path: null,
    created_at: "2026-10-10 10:00:00", updated_at: "2026-10-10 10:00:00", notes: null, ...over,
  };
}

function cap(id: string, name: string, time: string, issueId: string | null = null): Capture {
  return { id, name, path: "/d/data/captures/" + id + ".png", w: 1440, h: 900, time, issue: issueId, source: null };
}

function step(project: string, date: string, name: string, id: string, title = "Step " + id): FailedStep {
  return { project, date, name, path_rel: "testing/" + date + "/" + name, step_id: id, title, seen: "it broke", issue: null };
}

function session(id: string, summary: string, files: string[], when = "2026-10-12T10:00:00Z"): SpendEntry {
  return { session: id, when, tokens: 1200, result: "worked on", summary, files };
}

const PROJECTS: IssueProject[] = [
  { name: "simplex_mind", branch: "develop", commit: "aaa1111" },
  { name: "alpha", branch: "feat/x", commit: "a41c9e2" },
];

const SHA = "a".repeat(64);
const FILE_SHA = "b".repeat(64);

interface Server {
  issues: Issue[];
  captures: Capture[];
  steps: FailedStep[];
  spend: Record<string, SpendEntry[]>;
  after: Record<string, Capture | null>;
  marks: Record<string, ChecklistMarks>;
  calls: Call[];
  /** Answer a verify POST yourself (return undefined for the default: the status changes). */
  verify?: (id: string, body: Record<string, unknown>) => Response | undefined;
}

function stub(srv: Server): void {
  vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const body = typeof init?.body === "string" ? JSON.parse(init.body) as Record<string, unknown> : undefined;
    srv.calls.push({ method, path, body });
    if (path === "/api/health") return json({ ok: true, version: "0.1.0", brain_root: "/b", brain_found: true });
    if (path === "/api/issues") return json({ issues: srv.issues, projects: PROJECTS });
    // the Issues screen reads its list with spend (DASH-D1-010): the same issues, each with the server's spend fields
    if (path === "/api/issues?spend=1") {
      return json({ issues: srv.issues.map((i) => ({ ...i, tokens: 0, main_tokens: 0, subagent_tokens: 0, attempts: 0, sessions: 0, circling: false })), projects: PROJECTS });
    }
    if (path === "/api/captures") return json(srv.captures);
    if (path === "/api/verify/failed-steps") return json(srv.steps);
    if (path === "/api/checklists") return json([]);
    let m = /^\/api\/issues\/([^/]+)\/(spend|after|verify)$/.exec(path);
    if (m) {
      const id = decodeURIComponent(m[1] as string);
      if (m[2] === "spend") {
        const history = srv.spend[id] ?? [];
        return json({ tokens: 0, main_tokens: 0, subagent_tokens: 0, attempts: 1, sessions: history.length, circling: false, limit: { attempts: 3, tokens_k: 80 }, history } satisfies IssueSpend);
      }
      if (m[2] === "after") return json({ capture: srv.after[id] ?? null, since: "2026-10-10T10:00:00Z" } satisfies IssueAfter);
      const own = srv.verify?.(id, body ?? {});
      if (own) return own;
      const status = body?.result === "verified" ? "done" : "open";
      srv.issues = srv.issues.map((i) => (i.id === id ? { ...i, status, updated_at: "2026-10-17 12:00:00" } : i));
      return json(srv.issues.find((i) => i.id === id));
    }
    m = /^\/api\/checklists\/([^/]+)\/([^/]+)\/([^/]+?)(\/marks)?$/.exec(path);
    if (m) {
      const key = m.slice(1, 4).map((p) => decodeURIComponent(p as string)).join("/");
      if (!m[4]) return json({ project: m[1], path_rel: "t", pending: true, sha256: FILE_SHA, text: "x", reviewed_text: null });
      if (method === "PUT") {
        // the server's merge (DASH-D1-010): the sent steps laid over the stored ones
        const sent = body as unknown as ChecklistMarks;
        srv.marks[key] = { ...sent, marks: { ...srv.marks[key]?.marks, ...sent.marks } };
        // the step passes now: the server lists it no more
        srv.steps = srv.steps.filter((s) => !(s.project + "/" + s.date + "/" + s.name === key && (body as unknown as ChecklistMarks).marks?.[s.step_id]?.state === "pass"));
        return json(srv.marks[key]);
      }
      return json(srv.marks[key] ?? { marks: null, sha256: null, saved_at: null });
    }
    if (path.endsWith("/image")) return new Response(new Uint8Array([0x89, 0x50, 0x4e, 0x47]), { status: 200, headers: { "Content-Type": "image/png" } });
    return json([]);
  }));
}

function server(issues: Issue[], over: Partial<Omit<Server, "issues" | "calls">> = {}): Server {
  const srv: Server = { issues, captures: [], steps: [], spend: {}, after: {}, marks: {}, calls: [], ...over };
  stub(srv);
  return srv;
}

function open(path: string) {
  window.history.replaceState(null, "", path);
  render(<App />);
}

const query = () => new URLSearchParams(window.location.search);
const rowIds = () => screen.queryAllByTestId(/^queue-row-/).map((r) => r.getAttribute("data-testid")?.slice("queue-row-".length));
const stepIds = () => screen.queryAllByTestId(/^step-row-/).map((r) => r.getAttribute("data-testid")?.slice("step-row-".length));
const queueHead = () => within(screen.getByTestId("queue-head"));
const stepsHead = () => within(screen.getByTestId("steps-head"));
const posts = (srv: Server) => srv.calls.filter((c) => c.method === "POST" && c.path.endsWith("/verify"));

beforeEach(() => {
  window.localStorage.setItem(TOKEN_KEY, "tok-9");
  let n = 0;
  URL.createObjectURL = vi.fn(() => "blob:capture-" + ++n);
  URL.revokeObjectURL = vi.fn();
});
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.localStorage.clear();
  window.history.replaceState(null, "", "/");
});

// Three fixed issues and one open one: A fixed first, B fixed last; A reported last, C first;
// severities A minor, B blocker, C polish; projects alpha, alpha, simplex_mind.
const QUEUE = [
  issue("ALPH-T9-001", { severity: "minor", created_at: "2026-10-05 09:00:00", updated_at: "2026-10-11 09:00:00" }),
  issue("ALPH-T9-002", { severity: "blocker", created_at: "2026-10-03 09:00:00", updated_at: "2026-10-13 09:00:00" }),
  issue("SIMP-T9-003", { project: "simplex_mind", severity: "polish", created_at: "2026-10-01 09:00:00", updated_at: "2026-10-12 09:00:00" }),
  issue("ALPH-T9-004", { status: "open", updated_at: "2026-10-16 09:00:00" }),
];

describe("route, SideNav and the Review tabs", () => {
  it("is the REVIEW item after Captures and lights up at /review/verify", async () => {
    server(QUEUE);
    open("/overview");
    await act(async () => { screen.getByRole("button", { name: "Verify" }).click(); });
    expect(window.location.pathname).toBe("/review/verify");
    expect(screen.getByRole("button", { name: "Verify" }).className).toContain("spx-sidenav__item--active");
    const labels = screen.getAllByRole("button").map((b) => b.textContent);
    expect(labels.slice(0, 5)).toEqual(["Overview", "Issues", "Checklists", "Captures", "Verify"]);
    expect(screen.getByTestId("topbar-line").textContent).toBe('READY. LOAD "Review/Verify",8,1');
    await screen.findByTestId("queue-row-ALPH-T9-001");
  });

  it("the Issues screen's Verify tab counts the fixed issues and opens Verify with the chosen projects", async () => {
    server(QUEUE);
    open("/review/issues?project=alpha,simplex_mind");
    await screen.findByTestId("issue-row-ALPH-T9-001");
    const tab = screen.getByRole("tab", { name: /^Verify/ });
    expect(tab.textContent).toBe("Verify3");
    fireEvent.click(tab);
    expect(window.location.pathname + window.location.search).toBe("/review/verify?project=alpha,simplex_mind");
    await screen.findByTestId("queue-row-ALPH-T9-001");
  });
});

describe("the issue queue: sorts and chips in the URL (DASH-D1-028)", () => {
  it("lists the fixed issues only, Last updated newest first by default, each with updated <time> ago", async () => {
    vi.spyOn(Date, "now").mockReturnValue(Date.parse("2026-10-13T12:00:00Z"));
    server(QUEUE);
    open("/review/verify");
    await screen.findByTestId("queue-row-ALPH-T9-001");
    expect(rowIds()).toEqual(["ALPH-T9-002", "SIMP-T9-003", "ALPH-T9-001"]);
    expect(within(screen.getByTestId("queue-row-ALPH-T9-002")).getByTestId("updated-ago").textContent).toBe("updated 3h ago");
    expect(within(screen.getByTestId("queue-row-SIMP-T9-003")).getByTestId("updated-ago").textContent).toBe("updated 27h ago");
    expect(within(screen.getByTestId("queue-row-ALPH-T9-001")).getByTestId("updated-ago").textContent).toBe("updated 2d ago");
    expect(within(screen.getByTestId("queue-row-SIMP-T9-003")).getByText("simplex_mind")).toBeTruthy();
    expect(screen.getByTestId("queue-head").textContent).toContain("Fixed · waiting for you · 3");
    // no ?id=: the first of the queue as sorted is open, and written to the URL in place of the entry
    expect(screen.getByTestId("queue-row-ALPH-T9-002").getAttribute("aria-current")).toBe("true");
    await waitFor(() => expect(query().get("id")).toBe("ALPH-T9-002"));
    expect(window.history.state?.depth ?? 0).toBe(0);
    expect(await screen.findByText("Title of ALPH-T9-002", { selector: "h2" })).toBeTruthy();
  });

  it("a poll that re-sorts the queue does not move the open issue or lose the typed text", async () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"], shouldAdvanceTime: true });
    const srv = server(QUEUE);
    open("/review/verify");
    await screen.findByText("Title of ALPH-T9-002", { selector: "h2" });
    await waitFor(() => expect(query().get("id")).toBe("ALPH-T9-002"));
    fireEvent.change(screen.getByLabelText(STILL_BROKEN_LABEL), { target: { value: "half typed" } });
    // a note on another parked ticket bumps its updated_at: it now sorts first
    srv.issues = srv.issues.map((i) => (i.id === "ALPH-T9-001" ? { ...i, updated_at: "2026-10-17 11:00:00" } : i));
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
    await waitFor(() => expect(rowIds()).toEqual(["ALPH-T9-001", "ALPH-T9-002", "SIMP-T9-003"]));
    expect(query().get("id")).toBe("ALPH-T9-002");
    expect(screen.getByText("Title of ALPH-T9-002", { selector: "h2" })).toBeTruthy();
    expect((screen.getByLabelText(STILL_BROKEN_LABEL) as HTMLInputElement).value).toBe("half typed");
    expect(screen.getByTestId("queue-row-ALPH-T9-002").getAttribute("aria-current")).toBe("true");
  });

  it("sorts by Date reported, Severity, Least recently updated and Project, each with its direction, in the URL", async () => {
    server(QUEUE);
    open("/review/verify");
    await screen.findByTestId("queue-row-ALPH-T9-001");
    const sort = queueHead().getByLabelText("Sort fixed issues");
    fireEvent.change(sort, { target: { value: "reported" } });
    expect(query().get("sort")).toBe("reported");
    expect(rowIds()).toEqual(["ALPH-T9-001", "ALPH-T9-002", "SIMP-T9-003"]);
    fireEvent.click(screen.getByTestId("sort-dir"));
    expect(query().get("dir")).toBe("asc");
    expect(rowIds()).toEqual(["SIMP-T9-003", "ALPH-T9-002", "ALPH-T9-001"]);
    fireEvent.change(sort, { target: { value: "severity" } });
    expect(query().get("dir")).toBeNull();   // a new sort starts in its own default direction
    expect(rowIds()).toEqual(["ALPH-T9-002", "ALPH-T9-001", "SIMP-T9-003"]);
    fireEvent.change(sort, { target: { value: "least-updated" } });
    expect(rowIds()).toEqual(["ALPH-T9-001", "SIMP-T9-003", "ALPH-T9-002"]);   // least recent first: updated earliest
    expect(screen.getByTestId("sort-dir").getAttribute("aria-label")).toBe("Least recent first");
    expect([...(sort as HTMLSelectElement).options].map((o) => o.textContent)).toEqual(["Last updated", "Date reported", "Severity", "Least recently updated", "Project"]);
    fireEvent.click(screen.getByTestId("sort-dir"));
    expect(rowIds()).toEqual(["ALPH-T9-002", "SIMP-T9-003", "ALPH-T9-001"]);
    fireEvent.change(sort, { target: { value: "project" } });
    expect(rowIds()).toEqual(["ALPH-T9-001", "ALPH-T9-002", "SIMP-T9-003"]);   // alpha A–Z, least recently updated first within
    expect(query().get("sort")).toBe("project");
    // re-sorting is the user's own act, but the open issue stays the one in the URL
    expect(query().get("id")).toBe("ALPH-T9-002");
  });

  it("filters by the Project and Severity chips, OR within a group, in the URL, and a reload keeps them", async () => {
    server(QUEUE);
    open("/review/verify");
    await screen.findByTestId("queue-row-ALPH-T9-001");
    fireEvent.click(screen.getByTestId("queue-head-filter"));
    fireEvent.click(queueHead().getByRole("button", { name: "Add Project alpha" }));
    expect(query().get("project")).toBe("alpha");
    expect(rowIds()).toEqual(["ALPH-T9-002", "ALPH-T9-001"]);
    fireEvent.click(queueHead().getByRole("button", { name: "Add Severity blocker" }));
    expect(rowIds()).toEqual(["ALPH-T9-002"]);
    fireEvent.click(queueHead().getByRole("button", { name: "Add Severity polish" }));
    expect(query().get("severity")).toBe("blocker,polish");
    expect(rowIds()).toEqual(["ALPH-T9-002"]);
    expect(screen.getByTestId("queue-head").textContent).toContain("Fixed · waiting for you · 1 of 3");
    expect(screen.getByTestId("queue-head-filter").getAttribute("aria-label")).toBe("Filter fixed issues · 3 set");
    fireEvent.click(queueHead().getByRole("button", { name: "Remove Project alpha" }));
    expect(rowIds()).toEqual(["ALPH-T9-002", "SIMP-T9-003"]);
    // the URL is the state: a fresh page on it shows the same queue
    cleanup();
    render(<App />);
    await screen.findByTestId("queue-row-ALPH-T9-002");
    expect(rowIds()).toEqual(["ALPH-T9-002", "SIMP-T9-003"]);
  });

  it("names a filter that leaves nothing", async () => {
    server(QUEUE);
    open("/review/verify?severity=major");
    expect(await screen.findByText(QUEUE_NONE_MATCH)).toBeTruthy();
  });
});

describe("the failed steps queue", () => {
  const STEPS = [
    step("alpha", "2026-10-16", "02-2026-10-16_b-manual-tests.md", "A2", "**Bold** `code` title"),
    step("alpha", "2026-10-16", "02-2026-10-16_b-manual-tests.md", "A10"),
    step("simplex_mind", "2026-10-14", "01-2026-10-14_a-manual-tests.md", "B1"),
  ];
  const key = (s: FailedStep) => `${s.project}/${s.date}/${s.name}#${s.step_id}`;

  it("lists them newest checklist first in step order, sorts by step and by date both ways, and filters by Project under steps.", async () => {
    server(QUEUE, { steps: STEPS });
    open("/review/verify");
    await screen.findByTestId("step-row-" + key(STEPS[0] as FailedStep));
    expect(stepIds()).toEqual(STEPS.map(key));
    expect(screen.getByText("Bold code title")).toBeTruthy();
    expect(screen.getByTestId("steps-head").textContent).toContain("Failed steps to re-run · 3");
    fireEvent.click(screen.getByTestId("steps.sort-dir"));
    expect(query().get("steps.dir")).toBe("asc");
    expect(stepIds()).toEqual([STEPS[2], STEPS[0], STEPS[1]].map((s) => key(s as FailedStep)));   // oldest checklist first, steps still in order
    fireEvent.change(stepsHead().getByLabelText("Sort failed steps"), { target: { value: "step" } });
    expect(query().get("steps.sort")).toBe("step");
    expect(stepIds()).toEqual([STEPS[0], STEPS[1], STEPS[2]].map((s) => key(s as FailedStep)));   // A2 < A10 < B1
    fireEvent.click(screen.getByTestId("steps.sort-dir"));
    expect(stepIds()).toEqual([STEPS[2], STEPS[1], STEPS[0]].map((s) => key(s as FailedStep)));
    fireEvent.click(screen.getByTestId("steps-head-filter"));
    fireEvent.click(stepsHead().getByRole("button", { name: "Add Project simplex_mind" }));
    expect(query().get("steps.project")).toBe("simplex_mind");
    expect(stepIds()).toEqual([key(STEPS[2] as FailedStep)]);
    // the issue queue's own keys are untouched
    expect(query().get("project")).toBeNull();
    expect(rowIds()).toEqual(["ALPH-T9-002", "SIMP-T9-003", "ALPH-T9-001"]);
  });

  it("Passes now PUTs the mark as pass with its fp, evidence and issue kept and the checklist's sha256, then refreshes", async () => {
    const s = STEPS[0] as FailedStep;
    const marksKey = `${s.project}/${s.date}/${s.name}`;
    const stored: ChecklistMarks = { sha256: SHA, saved_at: 5000, marks: {
      A1: { state: "pass", seen: "", fp: "f1" },
      A2: { state: "fail", seen: "it broke", fp: "f2", issue: "ALPH-T9-001" },
      A10: { state: "fail", seen: "", fp: "f10" },
    } };
    const srv = server(QUEUE, { steps: [...STEPS], marks: { [marksKey]: stored } });
    open("/review/verify");
    const row = await screen.findByTestId("step-row-" + key(s));
    const before = srv.calls.filter((c) => c.path === "/api/verify/failed-steps").length;
    await act(async () => { within(row).getByRole("button", { name: "Passes now" }).click(); });
    const put = srv.calls.find((c) => c.method === "PUT");
    expect(put?.path).toBe("/api/checklists/alpha/2026-10-16/02-2026-10-16_b-manual-tests.md/marks");
    const body = put?.body as ChecklistMarks & { merge: boolean };
    // that one step alone, merged on the server (DASH-D1-010): no other step's mark is written
    expect(body.marks).toEqual({ A2: { state: "pass", seen: "it broke", fp: "f2", issue: "ALPH-T9-001", saved_at: body.saved_at } });
    expect(body.merge).toBe(true);
    expect(body.sha256).toBe(FILE_SHA);
    expect(body.saved_at).toBeGreaterThan(5000);
    expect(srv.marks[marksKey]?.marks).toEqual({ ...stored.marks, A2: body.marks?.A2 });
    await waitFor(() => expect(screen.queryByTestId("step-row-" + key(s))).toBeNull());
    expect(srv.calls.filter((c) => c.path === "/api/verify/failed-steps").length).toBeGreaterThan(before);
    expect(screen.getByText("A2 now passes")).toBeTruthy();
  });

  it("Passes now on a step no longer marked fail writes nothing and says so", async () => {
    const s = STEPS[1] as FailedStep;
    const srv = server(QUEUE, { steps: [s], marks: { [`${s.project}/${s.date}/${s.name}`]: { sha256: SHA, saved_at: 1, marks: { A10: { state: null, seen: "", fp: "f10" } } } } });
    open("/review/verify");
    const row = await screen.findByTestId("step-row-" + key(s));
    await act(async () => { within(row).getByRole("button", { name: "Passes now" }).click(); });
    expect(srv.calls.some((c) => c.method === "PUT")).toBe(false);
    expect(await screen.findByText("A10: not marked fail any more")).toBeTruthy();
  });

  it("Open step opens the runner of its checklist naming the step", async () => {
    server(QUEUE, { steps: [STEPS[0] as FailedStep] });
    open("/review/verify");
    const row = await screen.findByTestId("step-row-" + key(STEPS[0] as FailedStep));
    fireEvent.click(within(row).getByRole("button", { name: "Open step" }));
    expect(window.location.pathname).toBe("/checklists/alpha/2026-10-16/02-2026-10-16_b-manual-tests.md");
    expect(query().get("step")).toBe("A2");
  });

  it("says when there is no failed step", async () => {
    server(QUEUE);
    open("/review/verify");
    expect(await screen.findByText(STEPS_EMPTY)).toBeTruthy();
  });
});

describe("the detail: compare view and the after screenshot", () => {
  const BEFORE = cap("c0000000000b1", "before.png", "2026-10-10T09:00:00Z", "ALPH-T9-002");
  const AUTO = cap("c0000000000a1", "after-auto.png", "2026-10-13T10:00:00Z");
  const OTHER = cap("c0000000000o1", "other.png", "2026-10-12T10:00:00Z", "ALPH-T9-001");
  const withBefore = QUEUE.map((i) => (i.id === "ALPH-T9-002" ? { ...i, capture: BEFORE.id, capture_path: BEFORE.path } : i));

  it("labels · new only a capture no issue holds: one another open issue's write-up names, with no link, is not new (heldBy)", async () => {
    const NAMED = cap("c0000000000n1", "named.png", "2026-10-12T11:00:00Z");
    const queue = withBefore.map((i) => (i.id === "ALPH-T9-001" ? { ...i, capture: NAMED.id, capture_path: NAMED.path } : i));
    server(queue, { captures: [AUTO, NAMED, BEFORE], after: { "ALPH-T9-002": AUTO } });
    open("/review/verify?id=ALPH-T9-002");
    await waitFor(() => expect((screen.getByLabelText("After screenshot") as HTMLSelectElement).value).toBe(AUTO.id));
    const labels = [...(screen.getByLabelText("After screenshot") as HTMLSelectElement).options].map((o) => (o.textContent ?? "").replace(/^\d{4}-\d\d-\d\d \d\d:\d\d · /, ""));
    expect(labels.slice(1)).toEqual(["after-auto.png · new", "named.png"]);
  });

  it("shows BEFORE and the server's after pick by default; the select lists every other capture, the unassigned ones · new", async () => {
    server(withBefore, { captures: [AUTO, OTHER, BEFORE], after: { "ALPH-T9-002": AUTO } });
    open("/review/verify?id=ALPH-T9-002");
    await waitFor(() => expect((screen.getByLabelText("After screenshot") as HTMLSelectElement).value).toBe(AUTO.id));
    const select = screen.getByLabelText("After screenshot") as HTMLSelectElement;
    const labels = [...select.options].map((o) => o.textContent ?? "");
    expect(labels[0]).toBe("None yet");
    expect(labels.slice(1).map((l) => l.replace(/^\d{4}-\d\d-\d\d \d\d:\d\d · /, ""))).toEqual(["after-auto.png · new", "other.png"]);
    expect(await screen.findByAltText("Before: before.png")).toBeTruthy();
    expect(await screen.findByAltText("After: after-auto.png")).toBeTruthy();
    expect(screen.getByTestId("pane-before").style.border).toContain("var(--purple)");
    expect(screen.getByTestId("pane-after").style.border).toContain("var(--phosphor)");
    expect(screen.getByTestId("pane-before").style.aspectRatio).toBe("1440 / 900");
    fireEvent.change(select, { target: { value: OTHER.id } });
    expect(await screen.findByAltText("After: other.png")).toBeTruthy();
    fireEvent.change(select, { target: { value: "" } });
    expect(screen.getByTestId("missing-after").textContent).toBe(NO_AFTER_YET);
  });

  it("Slider clips AFTER by inset(0 0 0 X%) with a divider at X, through ?view=slider", async () => {
    server(withBefore, { captures: [AUTO, BEFORE], after: { "ALPH-T9-002": AUTO } });
    open("/review/verify?id=ALPH-T9-002");
    await screen.findByTestId("pane-before");
    fireEvent.click(screen.getByRole("button", { name: "Slider" }));
    expect(query().get("view")).toBe("slider");
    expect(screen.getByTestId("after-clip").style.clipPath).toBe("inset(0 0 0 50%)");
    const range = screen.getByLabelText("Compare position");
    expect(range.style.cursor).toBe("ew-resize");
    fireEvent.change(range, { target: { value: "30" } });
    expect(screen.getByTestId("after-clip").style.clipPath).toBe("inset(0 0 0 30%)");
    expect(screen.getByTestId("divider").style.left).toBe("30%");
    expect(screen.getByTestId("divider").style.borderLeft).toBe("2px solid var(--phosphor)");
    fireEvent.click(screen.getByRole("button", { name: "Side by side" }));
    expect(query().get("view")).toBeNull();
    expect(screen.getByTestId("pane-after")).toBeTruthy();
  });

  it("names a missing before and a missing after in dashed boxes, and a gone before", async () => {
    const gone = QUEUE.map((i) => (i.id === "ALPH-T9-001" ? { ...i, capture: "c0000000000g1", capture_path: null } : i));
    server(gone);
    open("/review/verify?id=ALPH-T9-002");
    await screen.findByTestId("pane-before");
    expect(screen.getByTestId("missing-before").textContent).toBe(NO_BEFORE);
    await waitFor(() => expect(screen.getByTestId("missing-after").textContent).toBe(NO_AFTER_YET));
    fireEvent.click(screen.getByTestId("queue-row-ALPH-T9-001"));
    await waitFor(() => expect(screen.getByTestId("missing-before").textContent).toBe(BEFORE_GONE));
  });

  it("says fixed in the newest session, with its summary and files; without one, No session recorded", async () => {
    server(QUEUE, { spend: { "ALPH-T9-002": [
      { session: null, when: "2026-10-13T09:00:00Z", tokens: 0, result: "still broken", summary: "still wraps", files: [] },
      session("3f2a9c1e-1111-2222-3333-444455556666", "Moved the filter into the store", ["src/store/filters.ts", "src/layout/Tabs.tsx"]),
      session("00000000-old", "older", []),
    ] } });
    open("/review/verify?id=ALPH-T9-002");
    await waitFor(() => expect(screen.getByTestId("fixed-in").textContent).toBe("ALPH-T9-002 · fixed in 3f2a9c1e"));
    const changed = within(screen.getByTestId("changed-card"));
    expect(changed.getByText("Moved the filter into the store")).toBeTruthy();
    expect(changed.getByText("src/layout/Tabs.tsx")).toBeTruthy();
    fireEvent.click(screen.getByTestId("queue-row-ALPH-T9-001"));
    await waitFor(() => expect(within(screen.getByTestId("changed-card")).getByText(NO_SESSION)).toBeTruthy());
    expect(screen.getByTestId("fixed-in").textContent).toBe("ALPH-T9-001 · fixed");
  });

  it("shows expected and the repro steps, and Open issue goes to the issue", async () => {
    server(QUEUE.map((i) => (i.id === "ALPH-T9-002" ? { ...i, expected: "The header stays on one line", repro: ["Open at 1280", "Look"] } : i)));
    open("/review/verify?id=ALPH-T9-002");
    const card = within(await screen.findByTestId("expected-card"));
    expect(card.getByText("The header stays on one line")).toBeTruthy();
    expect(card.getAllByRole("listitem").map((l) => l.textContent)).toEqual(["Open at 1280", "Look"]);
    fireEvent.click(screen.getByRole("button", { name: "Open issue" }));
    expect(window.location.pathname + window.location.search).toBe("/review/issues?id=ALPH-T9-002");
  });
});

describe("the footer: Verified and Still broken (R-D29)", () => {
  async function opened(srv: Server, id = "SIMP-T9-003") {
    open("/review/verify?id=" + id);
    await screen.findByTestId("verify-footer");
    return srv;
  }

  it("Verified without text sends no note, the issue leaves the queue and the next one opens", async () => {
    const srv = await opened(server(QUEUE));
    await act(async () => { screen.getByRole("button", { name: "Verified" }).click(); });
    expect(posts(srv).map((c) => [c.path, c.body])).toEqual([["/api/issues/SIMP-T9-003/verify", { result: "verified" }]]);
    // the queue was B, S, A (Last updated newest first): the one after S opens
    await waitFor(() => expect(query().get("id")).toBe("ALPH-T9-001"));
    expect(rowIds()).toEqual(["ALPH-T9-002", "ALPH-T9-001"]);
    expect(screen.getByText("SIMP-T9-003 verified")).toBeTruthy();
    expect(await screen.findByText("Title of ALPH-T9-001", { selector: "h2" })).toBeTruthy();
  });

  it("Verified sends the typed text as the note", async () => {
    const srv = await opened(server(QUEUE));
    fireEvent.change(screen.getByLabelText(STILL_BROKEN_LABEL), { target: { value: "  Looks right at 1280  " } });
    await act(async () => { screen.getByRole("button", { name: "Verified" }).click(); });
    expect(posts(srv)[0]?.body).toEqual({ result: "verified", note: "Looks right at 1280" });
  });

  it("Still broken sends the text, or nothing when blank, and the last issue opens the one before it", async () => {
    const srv = await opened(server(QUEUE), "ALPH-T9-001");
    fireEvent.change(screen.getByLabelText(STILL_BROKEN_LABEL), { target: { value: "Countdown still wraps" } });
    await act(async () => { screen.getByRole("button", { name: "Still broken" }).click(); });
    expect(posts(srv)[0]?.body).toEqual({ result: "still broken", note: "Countdown still wraps" });
    await waitFor(() => expect(query().get("id")).toBe("SIMP-T9-003"));
    expect(screen.getByText("ALPH-T9-001 reopened")).toBeTruthy();
    // the input starts empty on the next issue; blank Still broken sends no note
    expect((screen.getByLabelText(STILL_BROKEN_LABEL) as HTMLInputElement).value).toBe("");
    await act(async () => { screen.getByRole("button", { name: "Still broken" }).click(); });
    expect(posts(srv)[1]?.body).toEqual({ result: "still broken" });
  });

  it("a 409 shows the sentence in place, the brain's full text under a disclosure, and changes nothing", async () => {
    const refusal = "SIMP-T9-003 has an open finding F1: resolve it first: fixed, accepted as a limit, or moved to its own ticket (ask Claude), then verify again";
    const detail = "[closure-guard] SIMP-T9-003 has 1 open finding(s) — 'done' is denied until each one is resolved (SIMP-D2-155):\n  F1 still clips\nExits, per finding: --resolve-finding N --as fixed";
    const srv = server(QUEUE);
    srv.verify = () => json({ error: refusal, detail }, 409);
    await opened(srv);
    await act(async () => { screen.getByRole("button", { name: "Verified" }).click(); });
    expect(screen.getByTestId("verify-refusal-message").textContent).toBe(refusal);
    const disclosure = screen.getByTestId("verify-refusal-detail") as HTMLDetailsElement;
    expect(disclosure.open).toBe(false);
    expect(within(disclosure).getByText(FULL_TEXT).tagName).toBe("SUMMARY");
    expect(disclosure.querySelector("pre")?.textContent).toBe(detail);
    expect(query().get("id")).toBe("SIMP-T9-003");
    expect(rowIds()).toEqual(["ALPH-T9-002", "SIMP-T9-003", "ALPH-T9-001"]);
    expect((screen.getByRole("button", { name: "Verified" }) as HTMLButtonElement).disabled).toBe(false);
  });

  it("a refusal without detail shows its text alone", async () => {
    const srv = server(QUEUE);
    srv.verify = () => json({ error: "[closure-guard] SIMP-T9-003 is user-facing and has no checklist recorded" }, 409);
    await opened(srv);
    await act(async () => { screen.getByRole("button", { name: "Verified" }).click(); });
    expect(screen.getByTestId("verify-refusal-message").textContent).toBe("[closure-guard] SIMP-T9-003 is user-facing and has no checklist recorded");
    expect(screen.queryByTestId("verify-refusal-detail")).toBeNull();
  });

  it("a status written without its note shows the server's warning", async () => {
    const srv = server(QUEUE);
    srv.verify = (id) => json({ ...(srv.issues.find((i) => i.id === id) as Issue), status: "done", warning: id + " is done, but its Verified history entry could not be written to the ticket's notes" });
    await opened(srv);
    await act(async () => { screen.getByRole("button", { name: "Verified" }).click(); });
    expect(await screen.findByText(/its Verified history entry could not be written/)).toBeTruthy();
    expect(query().get("id")).toBe("ALPH-T9-001");
  });
});

describe("empty states", () => {
  it("an empty queue says so on the list and in the detail", async () => {
    server([issue("ALPH-T9-009", { status: "open" })]);
    open("/review/verify");
    expect(await screen.findByText(QUEUE_EMPTY)).toBeTruthy();
    expect(screen.getByTestId("detail-empty").textContent).toBe(DETAIL_EMPTY);
  });

  it("Back from an open Verify issue goes to the queues with their filters (parentOf)", () => {
    expect(parentOf("/review/verify", "?severity=major&id=ALPH-T9-001")).toBe("/review/verify?severity=major");
    expect(parentOf("/review/verify", "?severity=major")).toBeNull();
  });

  it("a reload of /review/verify?id= shows the Back button", async () => {
    server(QUEUE);
    open("/review/verify?id=ALPH-T9-001");
    await screen.findByText("Title of ALPH-T9-001", { selector: "h2" });
    fireEvent.click(screen.getByTestId("back"));
    expect(window.location.pathname).toBe("/review/verify");
    // the queues without an id: the first of the queue opens again, as on entering the screen
    await waitFor(() => expect(query().get("id")).toBe("ALPH-T9-002"));
  });

  it("an ?id= that is not waiting says so", async () => {
    server(QUEUE);
    open("/review/verify?id=ALPH-T9-004");
    expect((await screen.findByTestId("not-waiting")).textContent).toBe("ALPH-T9-004 is not waiting for your check");
  });
});

describe("model", () => {
  it("ago reads minutes, hours under two days, then days", () => {
    const now = Date.parse("2026-10-17T12:00:00Z");
    expect(ago("2026-10-17 11:55:00", now)).toBe("5m");
    expect(ago("2026-10-16 13:00:00", now)).toBe("23h");
    expect(ago("2026-10-15 12:00:01", now)).toBe("47h");
    expect(ago("2026-10-14 12:00:00", now)).toBe("3d");
    expect(ago(null, now)).toBeNull();
  });

  it("nextAfter takes the one after, else the one before, else none", () => {
    const l = [{ id: "a" }, { id: "b" }, { id: "c" }];
    expect(nextAfter(l, "a")).toBe("b");
    expect(nextAfter(l, "c")).toBe("b");
    expect(nextAfter([{ id: "a" }], "a")).toBeNull();
    expect(nextAfter(l, "gone")).toBe("a");
  });

  it("fixingSession is the newest entry with a session; shortSession keeps 8 characters", () => {
    const notes: SpendEntry = { session: null, when: null, tokens: 0, result: "verified", summary: "", files: [] };
    expect(fixingSession([notes, session("s-new", "n", []), session("s-old", "o", [])])?.summary).toBe("n");
    expect(fixingSession([notes])).toBeNull();
    expect(fixingSession(null)).toBeNull();
    expect(shortSession("3f2a9c1e-1111")).toBe("3f2a9c1e");
  });

  it("afterOptions leaves out the before screenshot and labels the unassigned · new; sliderClip", () => {
    const o = afterOptions([cap("x", "x.png", "bad time"), cap("y", "y.png", "bad time", "I-1")], "y");
    expect(o).toEqual([{ value: "", label: "None yet" }, { value: "x", label: "bad time · x.png · new" }]);
    // · new reads who holds a capture (heldBy): an open issue's write-up holds it with no link, a done one's does not
    const named = (id: string, captureId: string, status: Issue["status"]) => ({ id, status, capture: captureId }) as Issue;
    const z = cap("z", "z.png", "bad time");
    expect(afterOptions([z], null, [named("I-2", "z", "in_progress")])[1]?.label).toBe("bad time · z.png");
    expect(afterOptions([z], null, [named("I-2", "z", "done")])[1]?.label).toBe("bad time · z.png · new");
    expect(sliderClip(12.5)).toBe("inset(0 0 0 12.5%)");
  });
});
