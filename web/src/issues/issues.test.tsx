import * as React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { App } from "../App";
import { TOKEN_KEY } from "../api";
import type { ChecklistSummary, Capture, Doc, Issue, IssueList, IssuePin, IssueProject, IssueSpend, PromptTemplate } from "../api/types";
import { parentOf } from "../shell/back";
import { DICTATION_UNAVAILABLE } from "./ReproSteps";
import {
  AREA_HINT, AREA_PLACEHOLDER, NO_SCREENSHOT, PROJECT_REQUIRED, REPLACE_SHOT_TITLE, REQUIRED_LINE, SCREENSHOT_MISSING, statusOptions, TITLE_BLANK, TITLE_REQUIRED, WONT_FIX_LINE,
} from "./IssueEditor";
import { newestPending } from "./checklistProgress";
import { countLine, headerLabel, LIST_BESIDE_MIN_WIDTH, pruneSaved, SPEND_RETRY_MS, withSaved } from "./IssuesScreen";
import { HISTORY_KEY, HISTORY_RESULTS, investigateTemplate, NO_HISTORY, NO_HISTORY_MATCH, orderHistory, SPEND_REFUSED } from "./IssueSpend";
import { localTime } from "../shell/time";
import { COMPACT_LIST_KEY, DRAFT_KEY, pinAt, pinCoordinate, removePin, SPEND_TITLE, splitDictation } from "./model";
import { BATCH_TITLE, BATCH_WIDTH, batchOrder, sortBatch } from "./BatchDialog";
import { batchPacket, issuePacket, SEND_LATER, withTemplate } from "./packet";

interface Call { method: string; path: string; body: unknown; headers?: Headers }

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

/** The stub's stand-in for the server's pins fingerprint (server/issues.py pins_fingerprint). */
const fingerprint = (pins: readonly IssuePin[]) => "fp" + JSON.stringify(pins).length + ":" + JSON.stringify(pins);

function issue(id: string, over: Partial<Issue> = {}): Issue {
  return {
    id, project: "alpha", title: "Title of " + id, severity: "minor", priority: "medium", status: "open", origin: "user_report", area: "", expected: "", actual: "",
    repro: [], capture: null, capture_path: null, pins: [], docs: [], pinned_image_path: null,
    created_at: "2026-10-10 10:00:00", updated_at: "2026-10-10 10:00:00", notes: null, ...over,
    pins_fingerprint: over.pins_fingerprint ?? fingerprint(over.pins ?? []),
  };
}

function doc(project: string, pathRel: string, over: Partial<Doc> = {}): Doc {
  const group = pathRel.startsWith("docs/") ? "Specs" : pathRel.startsWith("notes/") ? "Notes" : "Records";
  return { id: project + ":" + pathRel, project, group, title: "Title of " + pathRel, path_rel: pathRel, updated: "2026-10-16T10:00:00Z", ...over };
}

function cap(id: string, name: string, issueId: string | null = null): Capture {
  return { id, name, path: "/d/data/captures/" + id + ".png", w: 1000, h: 500, time: "2026-10-17T14:21:07.000Z", issue: issueId, source: null };
}

const PROJECTS: IssueProject[] = [
  { name: "simplex_mind", branch: "develop", commit: "aaa1111" },
  { name: "alpha", branch: "feat/pass-panel", commit: "a41c9e2" },
];

interface Server {
  issues: Issue[];
  captures: Capture[];
  calls: Call[];
  /** Answer a PATCH or POST yourself (return undefined for the default). */
  write?: (method: string, path: string, body: Record<string, unknown>) => Response | undefined;
  /** Answer a PUT of a pinned image yourself (return undefined for the default: written). */
  pin?: (path: string) => Response | undefined;
  /** GET /api/issues/:id/spend by issue id; an issue not named has no spend and no history. */
  spends?: Record<string, IssueSpend>;
  /** Answer GET /api/issues?spend=1 yourself (return undefined for the default: the issues as they are). */
  listSpend?: () => Response | undefined;
  /** Set: spend=1 and every /spend answer 503 with this text (a conversation database not yet migrated). */
  spendDown?: string;
  /** Set: only the /spend route answers 503 with this text (spend=1 still answers). */
  issueSpendDown?: string;
  /** The docs index GET /api/docs answers (DASH-D1-032); `?project=` keeps that project's. */
  docs?: Doc[];
  /** The checklist rows GET /api/checklists answers (none when unset). */
  checklists?: ChecklistSummary[];
}

/** An issue less its spend fields: what GET /api/issues without spend=1 answers. */
function bare(i: Issue): Issue {
  const { tokens: _t, main_tokens: _m, subagent_tokens: _s, attempts: _a, sessions: _n, circling: _c, ...rest } = i;
  void [_t, _m, _s, _a, _n, _c];
  return rest;
}

/** Every element with `testId` added to the page while `body` runs, even one removed again before an observer runs. */
async function everShown(testId: string, body: () => Promise<void>): Promise<string[]> {
  const seen: string[] = [];
  const watch = new MutationObserver((records) => {
    for (const r of records) {
      for (const n of Array.from(r.addedNodes)) {
        if (!(n instanceof Element)) continue;
        const hits = n.matches("[data-testid='" + testId + "']") ? [n] : Array.from(n.querySelectorAll("[data-testid='" + testId + "']"));
        for (const h of hits) seen.push(h.textContent ?? "");
      }
    }
  });
  watch.observe(document.body, { childList: true, subtree: true });
  try {
    await body();
  } finally {
    watch.disconnect();
  }
  return seen;
}

/** A spend answer: zero and the default limit, with `over` laid on. */
function spendOf(over: Partial<IssueSpend> = {}): IssueSpend {
  return { tokens: 0, main_tokens: 0, subagent_tokens: 0, attempts: 0, sessions: 0, circling: false, limit: { attempts: 3, tokens_k: 80 }, history: [], ...over };
}

/** The server's four default templates (server/issues.py DEFAULT_TEMPLATES). */
const TEMPLATES: PromptTemplate[] = [
  { id: "fix", name: "Fix this issue", intro: "Fix the issue below. Keep the change as small as possible, run the tests that cover it, and tell me which files you changed.", outro: "When done, mark the issue fixed and write a one-line memory note if you learned something about this repo." },
  { id: "investigate", name: "Investigate only", intro: "Investigate the issue below. Do not change any files. Report the root cause, the files involved, and a proposed fix.", outro: "Stop after the report." },
  { id: "checklist", name: "Write a re-test checklist", intro: "Write a manual test checklist for the fix to the issue below, in the usual NN-YYYY-MM-DD_<slug>-manual-tests.md format.", outro: "Steps must be runnable in under 5 minutes. Each step needs Pass and Fail lines." },
  { id: "explain", name: "Explain the diff", intro: "Explain what the last change for this issue did and why, in plain terms, for a reviewer who has not read the code.", outro: "" },
];

let clock = 0;
function tick(): string {
  clock += 1;
  return "2026-10-17 12:00:" + String(clock).padStart(2, "0");
}

/** A fetch stub over `srv`: GET /api/issues answers srv.issues; PATCH applies the body and bumps updated_at; POST creates. */
function stub(srv: Server): void {
  vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const body = typeof init?.body === "string" ? JSON.parse(init.body) as Record<string, unknown> : undefined;
    srv.calls.push({ method, path, body: body ?? init?.body, headers: new Headers(init?.headers) });
    if (path === "/api/health") return json({ ok: true, version: "0.1.0", brain_root: "/b", brain_found: true });
    if (srv.spendDown !== undefined && method === "GET" && (path === "/api/issues?spend=1" || path.endsWith("/spend"))) return json({ error: srv.spendDown }, 503);
    if (srv.issueSpendDown !== undefined && method === "GET" && path.endsWith("/spend")) return json({ error: srv.issueSpendDown }, 503);
    if (path === "/api/issues?spend=1" && method === "GET") {
      const own = srv.listSpend?.();
      if (own) return own;
    }
    if (path === "/api/issues?spend=1" && method === "GET") return json({ issues: srv.issues, projects: PROJECTS } satisfies IssueList);
    // the bare list carries no spend fields, as the server's
    if (path === "/api/issues" && method === "GET") return json({ issues: srv.issues.map(bare), projects: PROJECTS } satisfies IssueList);
    if (method === "GET" && path.startsWith("/api/issues/") && path.endsWith("/spend")) {
      const id = decodeURIComponent(path.split("/")[3] as string);
      return json(srv.spends?.[id] ?? spendOf());
    }
    if (path === "/api/templates") return json(TEMPLATES);
    if (path === "/api/checklists") return json(srv.checklists ?? []);
    if (method === "GET" && (path === "/api/docs" || path.startsWith("/api/docs?"))) {
      const project = new URLSearchParams(path.split("?")[1] ?? "").get("project");
      return json((srv.docs ?? []).filter((d) => !project || d.project === project));
    }
    if (method === "PUT" && path.endsWith("/pinned-image")) {
      const own = srv.pin?.(path);
      if (own) return own;
      const id = decodeURIComponent(path.split("/")[3] as string);
      // the server's check: drawn for the screenshot and pins the issue has now, and it has pins
      const now = srv.issues.find((i) => i.id === id);
      const drawnFor = new Headers(init?.headers).get("X-Pinned-For");
      if (!now?.capture || now.pins.length === 0 || drawnFor !== now.capture + ":" + now.pins_fingerprint) return json({ error: "stale" }, 409);
      const written = "/d/data/issues/" + id + "-pins.png";
      srv.issues = srv.issues.map((i) => (i.id === id ? { ...i, pinned_image_path: written } : i));
      return json({ path: written });
    }
    if ((method === "PATCH" || method === "POST") && path.startsWith("/api/issues")) {
      const own = srv.write?.(method, path, body ?? {});
      if (own) return own;
      if (method === "POST") {
        const { project, ...rest } = body ?? {};
        const made = issue("ALPH-T9-0" + (10 + srv.issues.length), { ...(rest as Partial<Issue>), project: String(project), created_at: tick(), updated_at: tick() });
        srv.issues = [...srv.issues, made];
        return json(made, 201);
      }
      const id = decodeURIComponent(path.slice("/api/issues/".length));
      const { reason: _r, ...fields } = body ?? {};
      void _r;
      // the server drops the pinned copy when the capture or the pins change (R-D24)
      const stale = "pins" in fields || "capture" in fields ? { pinned_image_path: null } : {};
      srv.issues = srv.issues.map((i) => {
        if (i.id !== id) return i;
        const next = { ...i, ...(fields as Partial<Issue>), ...stale, updated_at: tick() };
        return { ...next, pins_fingerprint: fingerprint(next.pins) };
      });
      return json(srv.issues.find((i) => i.id === id));
    }
    // an upload (a paste or a drop) is stored as a new capture with no issue, named by its X-Filename
    if (method === "POST" && path === "/api/captures") {
      const made = cap("c0000000000u" + srv.captures.length, decodeURIComponent(new Headers(init?.headers).get("X-Filename") ?? ""));
      srv.captures = [made, ...srv.captures];
      return json(made);
    }
    if (path === "/api/captures") return json(srv.captures);
    if (path.endsWith("/image")) return new Response(new Uint8Array([0x89, 0x50, 0x4e, 0x47]), { status: 200, headers: { "Content-Type": "image/png" } });
    if (path === "/api/settings") return json({ watch_folder: "/w", watch_folder_display: "/w", watch_folder_exists: true, circle_limit: {} });
    return json([]);
  }));
}

function server(issues: Issue[], captures: Capture[] = []): Server {
  const srv: Server = { issues, captures, calls: [] };
  stub(srv);
  return srv;
}

function open(path: string) {
  window.history.replaceState(null, "", path);
  render(<App />);
}

/** A field of the open editor (the filter row's groups carry the same names). */
const field = (label: string) => within(screen.getByTestId("issue-editor")).getByLabelText(label);
const rowIds = () => screen.queryAllByTestId(/^issue-row-/).map((r) => r.getAttribute("data-testid")?.slice("issue-row-".length));
const patches = (srv: Server) => srv.calls.filter((c) => c.method === "PATCH");
const query = () => new URLSearchParams(window.location.search);
/** Opens the toolbar's chip groups, folded behind its Filters button (DASH-D1-043). */
const openFilters = () => fireEvent.click(screen.getByTestId("issues-filter"));

beforeEach(() => {
  clock = 0;
  window.localStorage.setItem(TOKEN_KEY, "tok-9");
  URL.createObjectURL = vi.fn(() => "blob:capture");
  URL.revokeObjectURL = vi.fn();
});
afterEach(() => {
  setWidth(1024);
  vi.useRealTimers();
  vi.unstubAllGlobals();
  window.localStorage.clear();
  window.history.replaceState(null, "", "/");
});

// Three issues: A reported first, C last; B updated last; severities A minor, B blocker, C polish.
const LIST = [
  issue("ALPH-T9-001", { severity: "minor", created_at: "2026-10-01 09:00:00", updated_at: "2026-10-02 09:00:00", area: "Charts", status: "open" }),
  issue("ALPH-T9-002", { severity: "blocker", created_at: "2026-10-03 09:00:00", updated_at: "2026-10-09 09:00:00", area: "Filters", status: "blocked", capture: "c000000000001", capture_path: "/d/c1.png" }),
  issue("SIMP-T9-003", { project: "simplex_mind", severity: "polish", created_at: "2026-10-05 09:00:00", updated_at: "2026-10-05 09:00:00", area: "Charts", status: "pending_user_verification" }),
];

describe("Issues route and shell", () => {
  it("is the first item of the SideNav's REVIEW group and lights up at /review/issues", async () => {
    server(LIST);
    open("/overview");
    await act(async () => { screen.getByRole("button", { name: "Issues" }).click(); });
    expect(window.location.pathname).toBe("/review/issues");
    expect(screen.getByRole("button", { name: "Issues" }).className).toContain("spx-sidenav__item--active");
    expect(screen.getByTestId("topbar-line").textContent).toBe('READY. LOAD "Review/Issues",8,1');
    const row = await screen.findByTestId("issue-row-ALPH-T9-001");
    expect(row.getAttribute("data-focus")).toBe("inset");   // a full-width row in a scrolling list: its focus ring is drawn inside (DASH-D1-041)
  });

  it("shows ALL PROJECTS without a project, and <project> · <branch> @ <commit> with one", async () => {
    server(LIST);
    open("/review/issues");
    await screen.findByTestId("issue-row-ALPH-T9-001");
    expect(screen.getByTestId("issues-head").textContent).toBe("All projects");
    openFilters();
    fireEvent.click(screen.getByRole("button", { name: "Add Project alpha" }));
    await waitFor(() => expect(screen.getByTestId("issues-head").textContent).toBe("alpha · feat/pass-panel @ a41c9e2"));
    expect(headerLabel(["simplex_mind"], PROJECTS)).toBe("simplex_mind · develop @ aaa1111");
    expect(headerLabel(["gone"], PROJECTS)).toBe("gone · - @ -");
    // the stats: open issues of the chosen project, no pending checklist, the unassigned captures
    const stats = screen.getByTestId("issues-stats").textContent;
    expect(stats).toContain("Open issues1");
    expect(stats).toContain("Checklist-");
  });

  it("has tabs Issues, Checklist, Verify, Captures and Docs with counts", async () => {
    const srv = server(LIST, [cap("c000000000001", "a.png", "ALPH-T9-002"), cap("c000000000002", "b.png")]);
    srv.docs = [doc("alpha", "docs/a.md"), doc("alpha", "notes/b.md"), doc("simplex_mind", "README.md")];
    open("/review/issues");
    await screen.findByTestId("issue-row-ALPH-T9-001");
    // Verify counts the issues fixed and waiting for the user (pending_user_verification: SIMP-T9-003); Docs the docs index
    await waitFor(() => expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual(["Issues3", "Checklist0", "Verify1", "Captures2", "Docs3"]));
    expect((screen.getAllByRole("tab")[4] as HTMLButtonElement).disabled).toBe(false);
    await waitFor(() => expect(screen.getByTestId("issues-stats").textContent).toContain("Inbox1new"));
    // the Docs count follows the Project chips
    openFilters();
    fireEvent.click(screen.getByRole("button", { name: "Add Project alpha" }));
    await waitFor(() => expect(screen.getAllByRole("tab")[4]?.textContent).toBe("Docs2"));
    fireEvent.click(screen.getAllByRole("tab")[3] as HTMLElement);
    expect(window.location.pathname).toBe("/review/captures");
  });

  it("the Checklist tab, which counts pending checklists, opens the Checklists list on Pending, with the one chosen project", async () => {
    server(LIST);
    open("/review/issues?project=alpha");
    await screen.findByTestId("issue-row-ALPH-T9-001");
    fireEvent.click(screen.getAllByRole("tab")[1] as HTMLElement);
    expect(window.location.pathname + window.location.search).toBe("/checklists?show=pending&project=alpha");
    cleanup();
    open("/review/issues");
    await screen.findByTestId("issue-row-ALPH-T9-001");
    fireEvent.click(screen.getAllByRole("tab")[1] as HTMLElement);
    expect(window.location.pathname + window.location.search).toBe("/checklists?show=pending");
  });

  // DASH-D1-073: a project with `checklists: false` has no pending checklists, as the overview counts them
  const checklistRow = (project: string, date: string, enabled: boolean): ChecklistSummary => ({ project, name: "01-" + date + "_x-manual-tests.md", date,
    path_rel: "testing/" + date + "/01-" + date + "_x-manual-tests.md", pending: true, ticket_ids: [], round_ticket_ids: [], verified_against: null,
    commits_since: null, cites_closed: null, reviewed_exists: false, checklists_enabled: enabled });

  it("leaves the pending checklists of a project with checklists off out of the Checklist tab and the progress readout", async () => {
    const srv = server(LIST);
    srv.checklists = [checklistRow("alpha", "2026-10-15", true), checklistRow("beta", "2026-10-18", false)];
    open("/review/issues");
    await screen.findByTestId("issue-row-ALPH-T9-001");
    await waitFor(() => expect(screen.getAllByRole("tab")[1]?.textContent).toBe("Checklist1"));
    // the readout reads the newest pending checklist: alpha's, though beta's is newer
    await waitFor(() => expect(srv.calls.some((c) => c.path.startsWith("/api/checklists/alpha/2026-10-15/"))).toBe(true));
    expect(srv.calls.some((c) => c.path.startsWith("/api/checklists/beta/"))).toBe(false);
  });

  it("counts no pending checklist and reads none when only a project with checklists off has one", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const srv = server(LIST);
    srv.checklists = [checklistRow("alpha", "2026-10-15", true)];
    open("/review/issues");
    await screen.findByTestId("issue-row-ALPH-T9-001");
    // the rows have landed: the count left its pre-load 0 (the anchor that the 0 below is an answer, not the wait for one)
    await waitFor(() => expect(screen.getAllByRole("tab")[1]?.textContent).toBe("Checklist1"));
    srv.checklists = [checklistRow("beta", "2026-10-18", false)];
    const asked = srv.calls.length;
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });   // the next poll answers beta's row only
    await waitFor(() => expect(screen.getAllByRole("tab")[1]?.textContent).toBe("Checklist0"));
    expect(srv.calls.slice(asked).some((c) => c.path === "/api/checklists")).toBe(true);
    await waitFor(() => expect(screen.getByTestId("issues-stats").textContent).toContain("Checklist-"));
    expect(srv.calls.some((c) => c.path.startsWith("/api/checklists/beta/"))).toBe(false);
  });

  it("newestPending passes over a row of a project with checklists off", () => {
    const base: ChecklistSummary = { project: "alpha", name: "01-2026-10-15_a-manual-tests.md", date: "2026-10-15", path_rel: "a", pending: true, ticket_ids: [],
      round_ticket_ids: [], verified_against: null, commits_since: null, cites_closed: null, reviewed_exists: false, checklists_enabled: true };
    const newerOff = { ...base, project: "beta", name: "01-2026-10-18_b-manual-tests.md", date: "2026-10-18", path_rel: "b", checklists_enabled: false };
    expect(newestPending([base, newerOff], [])).toBe(base);
    expect(newestPending([newerOff], ["beta"])).toBeNull();
  });

  it("the Docs tab opens Docs & notes with the projects chosen and the open issue as the current issue", async () => {
    const srv = server(LIST);
    srv.docs = [doc("alpha", "docs/a.md")];
    open("/review/issues?project=alpha&id=ALPH-T9-001");
    await screen.findByTestId("issue-editor");
    fireEvent.click(screen.getAllByRole("tab")[4] as HTMLElement);
    expect(window.location.pathname).toBe("/review/docs");
    expect(Object.fromEntries(query())).toEqual({ project: "alpha", issue: "ALPH-T9-001" });
    // no issue open: no current issue
    window.history.back();
    await waitFor(() => expect(window.location.pathname).toBe("/review/issues"));
    fireEvent.click(await screen.findByRole("button", { name: "Close" }));
    await waitFor(() => expect(query().get("id")).toBeNull());
    fireEvent.click(screen.getAllByRole("tab")[4] as HTMLElement);
    expect(window.location.pathname).toBe("/review/docs");
    expect(Object.fromEntries(query())).toEqual({ project: "alpha" });
  });

  it("Back from an open issue goes to the list with its filters (parentOf)", () => {
    expect(parentOf("/review/issues", "?status=open&id=ALPH-T9-001")).toBe("/review/issues?status=open");
    expect(parentOf("/review/issues", "?status=open")).toBeNull();
  });
});

describe("the list: sort and filters in the URL", () => {
  it("sorts by Date reported newest first by default, then Last updated and Severity, each with its direction", async () => {
    server(LIST);
    open("/review/issues");
    await screen.findByTestId("issue-row-ALPH-T9-001");
    expect(rowIds()).toEqual(["SIMP-T9-003", "ALPH-T9-002", "ALPH-T9-001"]);
    fireEvent.click(screen.getByTestId("sort-dir"));
    expect(query().get("dir")).toBe("asc");
    expect(rowIds()).toEqual(["ALPH-T9-001", "ALPH-T9-002", "SIMP-T9-003"]);
    fireEvent.change(screen.getByLabelText("Sort"), { target: { value: "updated" } });
    expect(query().get("sort")).toBe("updated");
    expect(query().get("dir")).toBeNull();
    expect(rowIds()).toEqual(["ALPH-T9-002", "SIMP-T9-003", "ALPH-T9-001"]);
    fireEvent.change(screen.getByLabelText("Sort"), { target: { value: "severity" } });
    expect(rowIds()).toEqual(["ALPH-T9-002", "ALPH-T9-001", "SIMP-T9-003"]);
    expect(screen.getByTestId("sort-dir").textContent).toBe("Most severe first");
  });

  it("filters by Status, Severity, Area, Project and Has screenshot: OR within a group, AND across", async () => {
    server(LIST);
    open("/review/issues");
    await screen.findByTestId("issue-row-ALPH-T9-001");
    const add = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
    openFilters();
    add("Add Status Open");
    expect(query().get("status")).toBe("open");
    expect(rowIds()).toEqual(["ALPH-T9-001"]);
    add("Add Status Blocked");
    expect(query().get("status")).toBe("open,blocked");
    expect(rowIds()).toEqual(["ALPH-T9-002", "ALPH-T9-001"]);
    add("Add Severity blocker");
    expect(query().get("severity")).toBe("blocker");
    expect(rowIds()).toEqual(["ALPH-T9-002"]);
    fireEvent.click(screen.getByRole("button", { name: "Remove Severity blocker" }));
    fireEvent.click(screen.getByRole("button", { name: "Remove Status Open" }));
    fireEvent.click(screen.getByRole("button", { name: "Remove Status Blocked" }));
    expect(rowIds()).toHaveLength(3);
    // Area offers the areas present
    const area = screen.getByTestId("filter-area");
    expect(within(area).getAllByRole("button").map((b) => b.textContent)).toEqual(["+ Charts", "+ Filters"]);
    add("Add Area Charts");
    expect(query().get("area")).toBe("Charts");
    expect(rowIds()).toEqual(["SIMP-T9-003", "ALPH-T9-001"]);
    add("Add Project alpha");
    expect(query().get("project")).toBe("alpha");
    expect(rowIds()).toEqual(["ALPH-T9-001"]);
    fireEvent.click(screen.getByRole("button", { name: "Remove Area Charts" }));
    add("Add Has screenshot Yes");
    expect(query().get("shot")).toBe("yes");
    expect(rowIds()).toEqual(["ALPH-T9-002"]);
    add("Add Has screenshot No");
    expect(rowIds()).toEqual(["ALPH-T9-002", "ALPH-T9-001"]);
    expect(screen.getByTestId("issues-toolbar").textContent).toContain("2 of 3 issues");
  });

  it("filters by Origin, reported by you or no origin recorded: OR within, AND with the others, in the URL and counted (memory #426)", async () => {
    server([LIST[0] as Issue, { ...LIST[1] as Issue, origin: null }, { ...LIST[2] as Issue, origin: null }]);
    open("/review/issues");
    await screen.findByTestId("issue-row-ALPH-T9-001");
    const add = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
    const button = screen.getByTestId("issues-filter");
    openFilters();
    const origin = screen.getByTestId("filter-origin");
    expect(within(origin).getAllByRole("button").map((b) => b.textContent)).toEqual(["+ Reported by you", "+ No origin recorded"]);
    add("Add Origin No origin recorded");
    expect(query().get("origin")).toBe("none");
    expect(rowIds()).toEqual(["SIMP-T9-003", "ALPH-T9-002"]);
    add("Add Origin Reported by you");
    expect(query().get("origin")).toBe("reported,none");          // the table's order, whatever the clicks'
    expect(rowIds()).toEqual(["SIMP-T9-003", "ALPH-T9-002", "ALPH-T9-001"]);
    add("Add Status Open");
    expect(rowIds()).toEqual(["ALPH-T9-001"]);
    fireEvent.click(screen.getByRole("button", { name: "Remove Origin Reported by you" }));
    expect(query().get("origin")).toBe("none");
    expect(rowIds()).toEqual([]);                                   // no origin AND open: none
    expect(screen.getByText("No issues match these filters")).toBeTruthy();
    expect(button.textContent).toBe("Filters · 2");                // Status and Origin, one chip each
    expect(screen.getByTestId("issues-toolbar").textContent).toContain("0 of 3 issues · bugs you reported");
    // folded, the set chip stays as a tag; a reload keeps it
    openFilters();
    const tags = screen.getByTestId("chosen-tags");
    expect([...tags.querySelectorAll(".spx-tag")].map((t) => t.textContent)).toEqual(["Status: Open×", "Origin: No origin recorded×"]);
    cleanup();
    open("/review/issues?origin=reported");
    await screen.findByTestId("issue-row-ALPH-T9-001");
    expect(rowIds()).toEqual(["ALPH-T9-001"]);
    expect(screen.getByTestId("issues-filter").textContent).toBe("Filters · 1");
  });

  it("the count line says what the page lists: the bugs you reported", async () => {
    expect(countLine(2, 3)).toBe("2 of 3 issues · bugs you reported");
    server(LIST);
    open("/review/issues?status=open");
    await screen.findByTestId("issue-row-ALPH-T9-001");
    expect(screen.getByText("1 of 3 issues · bugs you reported")).toBeTruthy();
    cleanup();
    setWidth(960);                                                  // the compact list beside an open issue says it too
    open("/review/issues?status=open&id=ALPH-T9-001");
    const compact = await screen.findByTestId("issue-list-compact");
    expect(within(compact).getByText("1 of 3 issues · bugs you reported")).toBeTruthy();
  });

  it("folds the chip groups behind a Filters button naming how many are set, the set chips staying as removable tags (DASH-D1-043)", async () => {
    server(LIST);
    open("/review/issues?severity=blocker&project=alpha,simplex_mind");
    await screen.findByTestId("issue-row-ALPH-T9-002");
    const toolbar = screen.getByTestId("issues-toolbar");
    const button = screen.getByTestId("issues-filter");
    // folded: no chip group in the toolbar, the button counts the chips set, the tags name them
    expect(within(toolbar).queryByTestId("filter-row")).toBeNull();
    expect([button.textContent, button.getAttribute("aria-label"), button.getAttribute("aria-expanded")]).toEqual(["Filters · 3", "Filters · 3 set", "false"]);
    const tags = within(toolbar).getByTestId("chosen-tags");
    // in the table's order (the projects as the server lists them), each with its x
    expect([...tags.querySelectorAll(".spx-tag")].map((t) => t.textContent)).toEqual(["Severity: blocker×", "Project: simplex_mind×", "Project: alpha×"]);
    // a project name keeps its case in the tag as in the chip (R-D12)
    expect(tags.querySelectorAll("[data-own-case]").length).toBe(2);
    // the group name is a label, uppercase as the open groups show it (copy rule); the value is not (DASH-D1-043 F1)
    const groups = [...tags.querySelectorAll<HTMLElement>("[data-tag-group]")];
    expect(groups.map((g) => [g.textContent, g.style.textTransform])).toEqual([["Severity: ", "uppercase"], ["Project: ", "uppercase"], ["Project: ", "uppercase"]]);
    expect(groups.every((g) => !g.contains(g.parentElement?.querySelector("[data-own-case]") ?? null))).toBe(true);
    expect(rowIds()).toEqual(["ALPH-T9-002"]);
    // a tag's x removes that chip from the URL, as the chip's own x does
    fireEvent.click(within(tags).getByRole("button", { name: "Remove Severity blocker" }));
    expect(query().get("severity")).toBeNull();
    expect(query().get("project")).toBe("alpha,simplex_mind");
    expect(button.textContent).toBe("Filters · 2");
    expect(rowIds()).toEqual(["SIMP-T9-003", "ALPH-T9-002", "ALPH-T9-001"]);
    // open: the groups, with the set chips in them, and no second set of tags
    openFilters();
    expect(button.getAttribute("aria-expanded")).toBe("true");
    expect(within(toolbar).getByTestId("filter-row")).toBeTruthy();
    expect(within(toolbar).queryByTestId("chosen-tags")).toBeNull();
    expect(screen.getAllByRole("button", { name: "Remove Project alpha" })).toHaveLength(1);
    openFilters();
    expect(within(toolbar).queryByTestId("filter-row")).toBeNull();
    // none set: the bare button and no tag row
    fireEvent.click(screen.getByRole("button", { name: "Remove Project alpha" }));
    fireEvent.click(screen.getByRole("button", { name: "Remove Project simplex_mind" }));
    expect([button.textContent, button.getAttribute("aria-label")]).toEqual(["Filters", "Filters"]);
    expect(within(toolbar).queryByTestId("chosen-tags")).toBeNull();
  });

  it("reads sort and filters from the URL it opens with, and shows readable status labels", async () => {
    server(LIST);
    open("/review/issues?status=pending_user_verification,blocked&sort=severity&dir=asc");
    await screen.findByTestId("issue-row-SIMP-T9-003");
    expect(rowIds()).toEqual(["SIMP-T9-003", "ALPH-T9-002"]);
    const row = screen.getByTestId("issue-row-SIMP-T9-003");
    expect(within(row).getByText("Awaiting you")).toBeTruthy();
    expect(within(screen.getByTestId("issue-row-ALPH-T9-002")).getByText("Blocked")).toBeTruthy();
  });

  it("opens an issue as a history step and Close returns to the list as it is now (R-D17)", async () => {
    server(LIST);
    open("/review/issues");
    await screen.findByTestId("issue-row-ALPH-T9-001");
    fireEvent.click(screen.getByTestId("issue-row-ALPH-T9-001"));
    expect(query().get("id")).toBe("ALPH-T9-001");
    expect(screen.getByTestId("issue-row-ALPH-T9-001").getAttribute("aria-current")).toBe("true");
    openFilters();
    fireEvent.click(screen.getByRole("button", { name: "Add Status Open" }));
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Close" })); await new Promise((r) => setTimeout(r, 20)); });
    await waitFor(() => expect(query().get("id")).toBeNull());
    expect(query().get("status")).toBe("open");
    expect(screen.getByTestId("no-issue")).toBeTruthy();
  });
});

describe("pins", () => {
  it("places a pin at (x%, y%) rounded to one decimal, held within 0 to 100", () => {
    const rect = { left: 100, top: 50, width: 300, height: 200 };
    expect(pinAt(rect, 100 + 300 * 0.74, 50 + 200 * 0.16)).toEqual({ x: 74, y: 16, note: "" });
    expect(pinAt(rect, 100 + 100, 50 + 50)).toEqual({ x: 33.3, y: 25, note: "" });
    expect(pinAt(rect, 50, 400)).toEqual({ x: 0, y: 100, note: "" });
    expect(pinCoordinate(0.12345)).toBe(12.3);
    expect(pinCoordinate(0.12355)).toBe(12.4);
  });

  it("renumbers the pins left after one is removed", () => {
    const pins = [{ x: 1, y: 1, note: "one" }, { x: 2, y: 2, note: "two" }, { x: 3, y: 3, note: "three" }];
    expect(removePin(pins, 0).map((p) => p.note)).toEqual(["two", "three"]);
  });

  it("in pin mode a click on the screenshot places a pin, focuses its note and saves the pins; remove renumbers", async () => {
    const pinned = issue("ALPH-T9-001", { capture: "c000000000001", capture_path: "/d/c1.png", pins: [{ x: 10, y: 10, note: "first" }, { x: 20, y: 20, note: "second" }] });
    const srv = server([pinned], [cap("c000000000001", "shot.png", "ALPH-T9-001")]);
    open("/review/issues?id=ALPH-T9-001");
    const shot = await screen.findByTestId("shot");
    expect(shot.style.aspectRatio).toBe("1000 / 500");
    fireEvent.click(screen.getByRole("button", { name: "Add pin" }));
    expect(shot.style.cursor).toBe("crosshair");
    // the viewer's box inside its 2px border is where the image is drawn: 400 x 200 at (2, 2)
    shot.getBoundingClientRect = () => ({ left: 0, top: 0, width: 404, height: 204, right: 404, bottom: 204, x: 0, y: 0, toJSON: () => ({}) });
    for (const [k, v] of Object.entries({ clientLeft: 2, clientTop: 2, clientWidth: 400, clientHeight: 200 })) Object.defineProperty(shot, k, { value: v, configurable: true });
    fireEvent.click(shot, { clientX: 135, clientY: 52 });
    expect(screen.getAllByTestId("pin")).toHaveLength(3);
    const note = screen.getByLabelText("Pin 3 note");
    await waitFor(() => expect(document.activeElement).toBe(note));
    expect(shot.style.cursor).toBe("default");
    await waitFor(() => expect(patches(srv)).toHaveLength(1));
    expect(patches(srv)[0]?.body).toEqual({ pins: [{ x: 10, y: 10, note: "first" }, { x: 20, y: 20, note: "second" }, { x: 33.3, y: 25, note: "" }] });
    fireEvent.click(screen.getByRole("button", { name: "Remove pin 1" }));
    expect(screen.getAllByTestId("pin").map((p) => p.textContent)).toEqual(["1", "2"]);
    expect((screen.getByLabelText("Pin 1 note") as HTMLInputElement).value).toBe("second");
    await waitFor(() => expect(patches(srv)).toHaveLength(2));
    expect(patches(srv)[1]?.body).toEqual({ pins: [{ x: 20, y: 20, note: "second" }, { x: 33.3, y: 25, note: "" }] });
  });

  it("a pin note saves on blur", async () => {
    const pinned = issue("ALPH-T9-001", { capture: "c000000000001", capture_path: "/d/c1.png", pins: [{ x: 10, y: 10, note: "" }] });
    const srv = server([pinned], [cap("c000000000001", "shot.png", "ALPH-T9-001")]);
    open("/review/issues?id=ALPH-T9-001");
    const note = await screen.findByLabelText("Pin 1 note");
    fireEvent.focus(note);
    fireEvent.change(note, { target: { value: "clipped" } });
    await new Promise((r) => setTimeout(r, 400));
    expect(patches(srv)).toHaveLength(0);
    fireEvent.blur(note);
    await waitFor(() => expect(patches(srv)).toHaveLength(1));
    expect(patches(srv)[0]?.body).toEqual({ pins: [{ x: 10, y: 10, note: "clipped" }] });
  });

  it("does not offer a capture another open issue's write-up holds; offers one this issue's write-up holds, and one a closed issue's names (DASH-D1-009)", async () => {
    server([
      issue("ALPH-T9-001"),
      issue("ALPH-T9-002", { capture: "c000000000002", status: "in_progress" }),
      issue("ALPH-T9-003", { capture: "c000000000003", status: "wont_fix" }),
      issue("ALPH-T9-004", { capture: "c000000000004" }),
    ], [cap("c000000000001", "free.png"), cap("c000000000002", "held.png"), cap("c000000000003", "closed.png"), cap("c000000000004", "own.png")]);
    open("/review/issues?id=ALPH-T9-001");
    const select = await screen.findByLabelText("Screenshot") as HTMLSelectElement;
    await waitFor(() => expect(select.options.length).toBe(3));
    expect(Array.from(select.options).map((o) => o.textContent)).toEqual(["None attached", "free.png · new", "closed.png · new"]);
    // the INBOX readout counts the same captures as free
    await waitFor(() => expect(screen.getByTestId("issues-stats").textContent).toContain("Inbox2new"));
    cleanup();
    open("/review/issues?id=ALPH-T9-004");
    const own = await screen.findByLabelText("Screenshot") as HTMLSelectElement;
    await waitFor(() => expect(Array.from(own.options).map((o) => o.textContent)).toEqual(["None attached", "free.png · new", "closed.png · new", "own.png"]));
    expect(own.value).toBe("c000000000004");
  });

  it("offers the unassigned captures and this issue's own, and a new choice saves the capture with no pins", async () => {
    const srv = server([issue("ALPH-T9-001")], [cap("c000000000001", "mine.png", "ALPH-T9-001"), cap("c000000000002", "free.png"), cap("c000000000003", "other.png", "ALPH-T9-099")]);
    open("/review/issues?id=ALPH-T9-001");
    expect(await screen.findByText(NO_SCREENSHOT)).toBeTruthy();
    const select = screen.getByLabelText("Screenshot") as HTMLSelectElement;
    await waitFor(() => expect(select.options.length).toBe(3));
    expect(Array.from(select.options).map((o) => o.textContent)).toEqual(["None attached", "mine.png", "free.png · new"]);
    fireEvent.change(select, { target: { value: "c000000000002" } });
    await waitFor(() => expect(patches(srv)).toHaveLength(1));
    expect(patches(srv)[0]?.body).toEqual({ capture: "c000000000002", pins: [] });
  });

  it("shows SCREENSHOT MISSING for a capture that is gone, and Clear saves no capture and no pins", async () => {
    const srv = server([issue("ALPH-T9-001", { capture: "c00000000000f", capture_path: null, pins: [{ x: 1, y: 1, note: "x" }] })]);
    open("/review/issues?id=ALPH-T9-001");
    const box = await screen.findByTestId("screenshot-missing");
    expect(box.textContent).toContain(SCREENSHOT_MISSING);
    expect(screen.queryByRole("button", { name: "Add pin" })).toBeNull();
    fireEvent.click(within(box).getByRole("button", { name: "Clear" }));
    await waitFor(() => expect(patches(srv)).toHaveLength(1));
    expect(patches(srv)[0]?.body).toEqual({ capture: null, pins: [] });
    await waitFor(() => expect(screen.queryByTestId("screenshot-missing")).toBeNull());
  });
});

describe("repro steps and Dictate", () => {
  it("splits a dictated result on the word then anywhere, an and before it going with it (R-D26)", () => {
    expect(splitDictation("open the pass panel then resize to 1280")).toEqual(["Open the pass panel", "Resize to 1280"]);
    expect(splitDictation("Click save, and then reload")).toEqual(["Click save", "Reload"]);
    expect(splitDictation("open it and then close it then look")).toEqual(["Open it", "Close it", "Look"]);
    expect(splitDictation("then open the menu")).toEqual(["Open the menu"]);
    expect(splitDictation("strengthen the authentication")).toEqual(["Strengthen the authentication"]);
  });

  it("splits on next only where it opens the result or follows and, so the next button stays one step (R-D26)", () => {
    expect(splitDictation("click the next button")).toEqual(["Click the next button"]);
    expect(splitDictation("go to the next page then save")).toEqual(["Go to the next page", "Save"]);
    expect(splitDictation("next open the menu")).toEqual(["Open the menu"]);
    expect(splitDictation("Next, open the menu")).toEqual(["Open the menu"]);
    expect(splitDictation("open the menu and next pick a file")).toEqual(["Open the menu", "Pick a file"]);
    expect(splitDictation("open the nextgen panel")).toEqual(["Open the nextgen panel"]);
  });

  it("adds dictated steps through the Web Speech API and saves them", async () => {
    let made: { onresult: ((e: unknown) => void) | null; onend: (() => void) | null; start: () => void } | null = null;
    class FakeRecognizer {
      continuous = false; interimResults = true; onresult = null; onend = null; onerror = null;
      constructor() { made = this as never; }
      start() { /* listening */ }
      stop() { (this as unknown as { onend: (() => void) | null }).onend?.(); }
      abort() { /* nothing */ }
    }
    vi.stubGlobal("SpeechRecognition", FakeRecognizer);
    const srv = server([issue("ALPH-T9-001", { repro: ["Open the app"] })]);
    open("/review/issues?id=ALPH-T9-001");
    fireEvent.click(await screen.findByRole("button", { name: "Dictate" }));
    expect(screen.getByRole("button", { name: "Stop dictation" })).toBeTruthy();
    // two final results: the second, said after a pause, opens with "next"
    act(() => {
      made?.onresult?.({ resultIndex: 0, results: [
        { isFinal: true, 0: { transcript: "open the panel then click the next button" } },
        { isFinal: true, 0: { transcript: " next look at the header" } },
      ] });
    });
    expect(screen.getAllByTestId("repro-step").map((s) => s.textContent)).toEqual(["1.Open the app", "2.Open the panel", "3.Click the next button", "4.Look at the header"]);
    await waitFor(() => expect(patches(srv)).toHaveLength(1));
    expect(patches(srv)[0]?.body).toEqual({ repro: ["Open the app", "Open the panel", "Click the next button", "Look at the header"] });
    fireEvent.click(screen.getByRole("button", { name: "Stop dictation" }));
    expect(screen.getByRole("button", { name: "Dictate" })).toBeTruthy();
  });

  it("toasts a warning when the browser has no speech recognition", async () => {
    server([issue("ALPH-T9-001")]);
    open("/review/issues?id=ALPH-T9-001");
    fireEvent.click(await screen.findByRole("button", { name: "Dictate" }));
    expect(await screen.findByText(DICTATION_UNAVAILABLE)).toBeTruthy();
  });

  it("adds, moves and removes steps, saving each change", async () => {
    const srv = server([issue("ALPH-T9-001", { repro: ["One", "Two"] })]);
    open("/review/issues?id=ALPH-T9-001");
    const input = await screen.findByLabelText("New step");
    fireEvent.change(input, { target: { value: "  Three  " } });
    fireEvent.keyDown(input, { key: "Enter" });
    fireEvent.click(screen.getByRole("button", { name: "Move step 3 up" }));
    fireEvent.click(screen.getByRole("button", { name: "Remove step 1" }));
    expect(screen.getAllByTestId("repro-step").map((s) => s.textContent)).toEqual(["1.Three", "2.Two"]);
    // three changes inside the delay: one request with the latest list
    await waitFor(() => expect(patches(srv)).toHaveLength(1));
    expect(patches(srv)[0]?.body).toEqual({ repro: ["Three", "Two"] });
  });
});

describe("editing a step in place", () => {
  it("click a step's text, edit it, Enter saves; Escape puts the old text back; leaving the field saves", async () => {
    const srv = server([issue("ALPH-T9-001", { repro: ["Open the app", "Click the next"] })]);
    open("/review/issues?id=ALPH-T9-001");
    fireEvent.click(await screen.findByRole("button", { name: "Edit step 2" }));
    const edit = screen.getByLabelText("Step 2") as HTMLInputElement;
    expect(edit.value).toBe("Click the next");
    expect(document.activeElement).toBe(edit);
    fireEvent.change(edit, { target: { value: "Click the next button " } });
    fireEvent.keyDown(edit, { key: "Enter" });
    expect(screen.getAllByTestId("repro-step").map((s) => s.textContent)).toEqual(["1.Open the app", "2.Click the next button"]);
    await waitFor(() => expect(patches(srv)).toHaveLength(1));
    expect(patches(srv)[0]?.body).toEqual({ repro: ["Open the app", "Click the next button"] });
    // Escape cancels
    fireEvent.click(screen.getByRole("button", { name: "Edit step 1" }));
    fireEvent.change(screen.getByLabelText("Step 1"), { target: { value: "Something else" } });
    fireEvent.keyDown(screen.getByLabelText("Step 1"), { key: "Escape" });
    expect(screen.queryByLabelText("Step 1")).toBeNull();
    expect(screen.getAllByTestId("repro-step").map((s) => s.textContent)).toEqual(["1.Open the app", "2.Click the next button"]);
    // blur saves
    fireEvent.click(screen.getByRole("button", { name: "Edit step 1" }));
    fireEvent.change(screen.getByLabelText("Step 1"), { target: { value: "Open the dashboard" } });
    fireEvent.blur(screen.getByLabelText("Step 1"));
    await waitFor(() => expect(patches(srv)).toHaveLength(2));
    expect(patches(srv)[1]?.body).toEqual({ repro: ["Open the dashboard", "Click the next button"] });
    await new Promise((r) => setTimeout(r, 400));
    expect(patches(srv)).toHaveLength(2);
  });

  it("a poll does not change the steps while one is being edited", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const srv = server([issue("ALPH-T9-001", { repro: ["One", "Two"] })]);
    open("/review/issues?id=ALPH-T9-001");
    fireEvent.click(await screen.findByRole("button", { name: "Edit step 1" }));
    srv.issues = [issue("ALPH-T9-001", { repro: ["Changed elsewhere"], updated_at: "2026-10-17 13:00:00" })];
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
    expect((screen.getByLabelText("Step 1") as HTMLInputElement).value).toBe("One");
    expect(screen.getAllByTestId("repro-step")).toHaveLength(2);
  });
});

describe("saving", () => {
  it("PATCHes one text field on blur with that field only", async () => {
    const srv = server([issue("ALPH-T9-001", { expected: "old" })]);
    open("/review/issues?id=ALPH-T9-001");
    const expected = await screen.findByLabelText("Expected");
    fireEvent.focus(expected);
    fireEvent.change(expected, { target: { value: "Countdown stays on one row" } });
    await new Promise((r) => setTimeout(r, 400));
    expect(patches(srv)).toHaveLength(0);
    fireEvent.blur(expected);
    await waitFor(() => expect(patches(srv)).toHaveLength(1));
    expect(patches(srv)[0]?.path).toBe("/api/issues/ALPH-T9-001");
    expect(patches(srv)[0]?.body).toEqual({ expected: "Countdown stays on one row" });
    // a blur with nothing changed sends nothing
    fireEvent.focus(expected);
    fireEvent.blur(expected);
    await new Promise((r) => setTimeout(r, 400));
    expect(patches(srv)).toHaveLength(1);
  });

  it("saves a select at once, and the list row shows the answer", async () => {
    setWidth(LIST_BESIDE_MIN_WIDTH);   // the full list's row, with its severity (below it a compact list stands beside the editor)
    const srv = server([issue("ALPH-T9-001")]);
    open("/review/issues?id=ALPH-T9-001");
    await screen.findByTestId("issue-editor");
    fireEvent.change(field("Severity"), { target: { value: "blocker" } });
    await waitFor(() => expect(patches(srv)).toHaveLength(1));
    expect(patches(srv)[0]?.body).toEqual({ severity: "blocker" });
    await waitFor(() => expect(within(screen.getByTestId("issue-row-ALPH-T9-001")).getByText("blocker")).toBeTruthy());
  });

  it("sends one request at a time; a change made while one is in flight goes next with the latest value", async () => {
    let release: () => void = () => undefined;
    const srv = server([issue("ALPH-T9-001")]);
    const inner = globalThis.fetch;
    let held = true;
    vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
      if (init?.method === "PATCH" && held) {
        held = false;
        await new Promise<void>((r) => { release = r; });
      }
      return inner(path, init);
    }));
    open("/review/issues?id=ALPH-T9-001");
    await screen.findByTestId("issue-editor");
    const sev = field("Severity");
    fireEvent.change(sev, { target: { value: "major" } });
    await new Promise((r) => setTimeout(r, 400));
    fireEvent.change(sev, { target: { value: "polish" } });
    fireEvent.change(sev, { target: { value: "blocker" } });
    await new Promise((r) => setTimeout(r, 400));
    // the first is in flight (its call is recorded once it is released); nothing else was sent
    expect(patches(srv)).toHaveLength(0);
    await act(async () => { release(); });
    await waitFor(() => expect(patches(srv)).toHaveLength(2));
    expect(patches(srv).map((c) => c.body)).toEqual([{ severity: "major" }, { severity: "blocker" }]);
    await waitFor(() => expect((field("Severity") as HTMLSelectElement).value).toBe("blocker"));
  });

  it("a failed save toasts danger, keeps the text through the next poll, and shows NOT SAVED with Retry until it lands", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const srv = server([issue("ALPH-T9-001", { expected: "old" })]);
    let down = true;
    srv.write = () => (down ? json({ error: "server unreachable: Failed to fetch" }, 503) : undefined);
    open("/review/issues?id=ALPH-T9-001");
    await screen.findByTestId("issue-editor");
    expect(screen.getByTestId("save-badge").textContent).toBe("Saved");
    const expected = field("Expected") as HTMLTextAreaElement;
    fireEvent.focus(expected);
    fireEvent.change(expected, { target: { value: "My words" } });
    fireEvent.blur(expected);
    expect(await screen.findByText("server unreachable: Failed to fetch")).toBeTruthy();
    await waitFor(() => expect(screen.getByTestId("save-badge").textContent).toBe("Not saved"));
    // the toast fades; the badge stays, and the next poll leaves the text alone
    await act(async () => { await vi.advanceTimersByTimeAsync(5200); });
    expect(screen.queryByText("server unreachable: Failed to fetch")).toBeNull();
    expect(screen.getByTestId("save-badge").textContent).toBe("Not saved");
    expect(expected.value).toBe("My words");
    down = false;
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(screen.getByTestId("save-badge").textContent).toBe("Saved"));
    expect(patches(srv).map((c) => c.body)).toEqual([{ expected: "My words" }, { expected: "My words" }]);
    expect(srv.issues[0]?.expected).toBe("My words");
    expect(screen.queryByRole("button", { name: "Retry" })).toBeNull();
  });

  it("an unsaved change goes again with the next change", async () => {
    const srv = server([issue("ALPH-T9-001", { repro: ["One"] })]);
    let down = true;
    srv.write = () => (down ? json({ error: "boom" }, 500) : undefined);
    open("/review/issues?id=ALPH-T9-001");
    const input = await screen.findByLabelText("New step");
    fireEvent.change(input, { target: { value: "Two" } });
    fireEvent.keyDown(input, { key: "Enter" });
    await waitFor(() => expect(screen.getByTestId("save-badge").textContent).toBe("Not saved"));
    expect(screen.getAllByTestId("repro-step")).toHaveLength(2);
    down = false;
    fireEvent.change(field("Severity"), { target: { value: "major" } });
    await waitFor(() => expect(screen.getByTestId("save-badge").textContent).toBe("Saved"));
    expect(patches(srv).at(-1)?.body).toEqual({ repro: ["One", "Two"], severity: "major" });
  });

  it("leaving the issue sends every unsaved change, not only the focused field", async () => {
    const srv = server([issue("ALPH-T9-001", { pins: [], capture: "c000000000001", capture_path: "/d/c1.png" })], [cap("c000000000001", "s.png", "ALPH-T9-001")]);
    let down = true;
    srv.write = () => (down ? json({ error: "boom" }, 500) : undefined);
    open("/review/issues?id=ALPH-T9-001");
    const shot = await screen.findByTestId("shot");
    fireEvent.click(screen.getByRole("button", { name: "Add pin" }));
    for (const [k, v] of Object.entries({ clientLeft: 0, clientTop: 0, clientWidth: 100, clientHeight: 100 })) Object.defineProperty(shot, k, { value: v, configurable: true });
    fireEvent.click(shot, { clientX: 50, clientY: 50 });
    await waitFor(() => expect(screen.getByTestId("save-badge").textContent).toBe("Not saved"));
    const actual = field("Actual");
    fireEvent.focus(actual);
    fireEvent.change(actual, { target: { value: "Typed, not blurred" } });
    down = false;
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Close" })); await new Promise((r) => setTimeout(r, 20)); });
    await waitFor(() => expect(query().get("id")).toBeNull());
    await waitFor(() => expect(srv.issues[0]?.actual).toBe("Typed, not blurred"));
    expect(srv.issues[0]?.pins).toEqual([{ x: 50, y: 50, note: "" }]);
    expect(patches(srv).at(-1)?.body).toEqual({ pins: [{ x: 50, y: 50, note: "" }], actual: "Typed, not blurred" });
  });

  it("a blank title is not sent: it is kept, toasted and marked NOT SAVED", async () => {
    const srv = server([issue("ALPH-T9-001", { title: "Old title" })]);
    open("/review/issues?id=ALPH-T9-001");
    await screen.findByTestId("issue-editor");
    const title = field("Title") as HTMLInputElement;
    fireEvent.focus(title);
    fireEvent.change(title, { target: { value: "  " } });
    fireEvent.blur(title);
    expect(await screen.findByText(TITLE_BLANK)).toBeTruthy();
    expect(screen.getByTestId("save-badge").textContent).toBe("Not saved");
    expect(title.value).toBe("  ");
    // a later change goes without the blank title; typing a title and leaving the field sends it
    fireEvent.change(field("Severity"), { target: { value: "major" } });
    await waitFor(() => expect(patches(srv)).toHaveLength(1));
    expect(patches(srv)[0]?.body).toEqual({ severity: "major" });
    fireEvent.focus(title);
    fireEvent.change(title, { target: { value: "New title" } });
    fireEvent.blur(title);
    await waitFor(() => expect(patches(srv)).toHaveLength(2));
    expect(patches(srv)[1]?.body).toEqual({ title: "New title" });
    await waitFor(() => expect(screen.getByTestId("save-badge").textContent).toBe("Saved"));
  });

  it("a choice the server refuses goes back to the server's value and is not kept unsaved", async () => {
    const srv = server([issue("ALPH-T9-001")], [cap("c000000000002", "free.png")]);
    srv.write = () => json({ error: "capture is attached to ALPH-T9-009" }, 409);
    open("/review/issues?id=ALPH-T9-001");
    await screen.findByTestId("issue-editor");
    const select = field("Screenshot") as HTMLSelectElement;
    await waitFor(() => expect(select.options.length).toBe(2));
    fireEvent.change(select, { target: { value: "c000000000002" } });
    expect(await screen.findByText("capture is attached to ALPH-T9-009")).toBeTruthy();
    await waitFor(() => expect(select.value).toBe(""));
    expect(screen.getByTestId("save-badge").textContent).toBe("Saved");
  });

  it("a save answered 404 says the issue is gone and leaves the editor", async () => {
    const srv = server([issue("ALPH-T9-001"), issue("ALPH-T9-002")]);
    srv.write = () => json({ error: "ALPH-T9-001 is merged into ALPH-T9-002" }, 404);
    open("/review/issues?status=open");
    fireEvent.click(await screen.findByTestId("issue-row-ALPH-T9-001"));
    srv.issues = [issue("ALPH-T9-002")];   // merged elsewhere
    fireEvent.change(field("Severity"), { target: { value: "major" } });
    expect(await screen.findByText("ALPH-T9-001 is gone, nothing more is saved to it: ALPH-T9-001 is merged into ALPH-T9-002")).toBeTruthy();
    await waitFor(() => expect(query().get("id")).toBeNull());
    expect(query().get("status")).toBe("open");
    await waitFor(() => expect(rowIds()).toEqual(["ALPH-T9-002"]));
    expect(patches(srv)).toHaveLength(1);
  });

  it("Status offers Open, In progress, Blocked and Won't fix...; Awaiting you and Done only as the current status, unchosen", () => {
    expect(statusOptions("open")).toEqual([
      { value: "open", label: "Open" }, { value: "in_progress", label: "In progress" }, { value: "blocked", label: "Blocked" },
      { value: "wont_fix", label: "Won't fix..." },
    ]);
    expect(statusOptions("pending_user_verification")).toContainEqual({ value: "pending_user_verification", label: "Awaiting you", disabled: true });
    expect(statusOptions("done")).toContainEqual({ value: "done", label: "Done", disabled: true });
    expect(statusOptions("wont_fix")).toContainEqual({ value: "wont_fix", label: "Won't fix", disabled: true });
  });

  it("Won't fix... asks for a reason (required) and sends {status: wont_fix, reason}; a refusal stays in the dialog", async () => {
    const srv = server([issue("ALPH-T9-001")]);
    let refuse = true;
    srv.write = () => {
      if (!refuse) return undefined;
      refuse = false;
      return json({ error: "ALPH-T9-001 has open findings: F1" }, 409);
    };
    open("/review/issues?id=ALPH-T9-001");
    await screen.findByTestId("issue-editor");
    const status = field("Status") as HTMLSelectElement;
    fireEvent.change(status, { target: { value: "wont_fix" } });
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText(WONT_FIX_LINE)).toBeTruthy();
    expect(status.value).toBe("open");
    const confirm = within(dialog).getByRole("button", { name: "Won't fix" }) as HTMLButtonElement;
    expect(confirm.disabled).toBe(true);
    fireEvent.change(within(dialog).getByLabelText("Reason"), { target: { value: "  Works as designed  " } });
    expect(confirm.disabled).toBe(false);
    fireEvent.click(confirm);
    expect(await within(dialog).findByText("ALPH-T9-001 has open findings: F1")).toBeTruthy();
    expect(screen.getByRole("dialog")).toBeTruthy();
    fireEvent.click(confirm);
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(patches(srv).map((c) => c.body)).toEqual([
      { status: "wont_fix", reason: "Works as designed" }, { status: "wont_fix", reason: "Works as designed" },
    ]);
    await waitFor(() => expect((field("Status") as HTMLSelectElement).value).toBe("wont_fix"));
  });

  it("+ Attach doc is a select over this project's docs not attached yet, by group; choosing one attaches it (DASH-D1-032)", async () => {
    const srv = server([issue("ALPH-T9-001", { docs: ["./docs/old.md"] })]);
    srv.docs = [doc("alpha", "docs/old.md"), doc("alpha", "docs/spec.md", { title: "Pass panel" }), doc("alpha", "notes/n.md"), doc("simplex_mind", "README.md")];
    open("/review/issues?id=ALPH-T9-001");
    fireEvent.click(await screen.findByRole("button", { name: "+ Attach doc" }));
    // the typed path stays, as the fallback
    expect(screen.getByLabelText("Doc path")).toBeTruthy();
    const select = await screen.findByLabelText("Doc") as HTMLSelectElement;
    expect(srv.calls.some((c) => c.path === "/api/docs?project=alpha")).toBe(true);
    // docs/old.md is attached already (written ./docs/old.md); README.md is another project's
    expect(Array.from(select.querySelectorAll("optgroup")).map((g) => g.label)).toEqual(["Specs", "Notes"]);
    expect(Array.from(select.options).map((o) => o.value)).toEqual(["", "docs/spec.md", "notes/n.md"]);
    expect(select.options[1]?.textContent).toBe("Pass panel · docs/spec.md");
    fireEvent.change(select, { target: { value: "docs/spec.md" } });
    await waitFor(() => expect(patches(srv).at(-1)?.body).toEqual({ docs: ["./docs/old.md", "docs/spec.md"] }));
    await waitFor(() => expect(screen.getAllByTestId("doc").map((d) => d.textContent)).toEqual(["./docs/old.md×", "docs/spec.md×"]));
    expect(screen.queryByLabelText("Doc")).toBeNull();
  });

  it("+ Attach doc without a docs index for the project shows the path field alone", async () => {
    const srv = server([issue("ALPH-T9-001")]);
    srv.docs = [doc("simplex_mind", "README.md")];
    open("/review/issues?id=ALPH-T9-001");
    fireEvent.click(await screen.findByRole("button", { name: "+ Attach doc" }));
    await waitFor(() => expect(srv.calls.some((c) => c.path === "/api/docs?project=alpha")).toBe(true));
    await new Promise((r) => setTimeout(r, 20));
    expect(screen.queryByLabelText("Doc")).toBeNull();
    expect(screen.getByLabelText("Doc path")).toBeTruthy();
  });

  it("attaches a doc; a refused path shows the server's message in its own case and adds no tag", async () => {
    const srv = server([issue("ALPH-T9-001")]);
    srv.write = (_m, _p, body) => {
      const docs = body.docs as string[] | undefined;
      return docs?.includes("Docs/Missing.md") ? json({ error: "doc Docs/Missing.md is not a file inside the project's folder /home/u/Alpha" }, 400) : undefined;
    };
    open("/review/issues?id=ALPH-T9-001");
    fireEvent.click(await screen.findByRole("button", { name: "+ Attach doc" }));
    const path = screen.getByLabelText("Doc path");
    fireEvent.change(path, { target: { value: "Docs/Missing.md" } });
    fireEvent.keyDown(path, { key: "Enter" });
    const message = "doc Docs/Missing.md is not a file inside the project's folder /home/u/Alpha";
    await waitFor(() => expect(screen.getAllByText(message).some((e) => e.closest(".spx-field__hint--error"))).toBe(true));
    // shown once, under the field: no toast as well
    expect(screen.getAllByText(message)).toHaveLength(1);
    expect(document.querySelector(".spx-toast")).toBeNull();
    const inline = screen.getByText(message);
    expect(inline.style.textTransform).toBe("none");
    expect(screen.queryAllByTestId("doc")).toHaveLength(0);
    fireEvent.change(path, { target: { value: "docs/spec.md" } });
    fireEvent.keyDown(path, { key: "Enter" });
    await waitFor(() => expect(screen.getAllByTestId("doc").map((d) => d.textContent)).toEqual(["docs/spec.md×"]));
    expect(patches(srv).at(-1)?.body).toEqual({ docs: ["docs/spec.md"] });
    fireEvent.click(screen.getByRole("button", { name: "Remove docs/spec.md" }));
    await waitFor(() => expect(patches(srv).at(-1)?.body).toEqual({ docs: [] }));
  });
});

describe("a new issue", () => {
  it("is created on the first Save once it has a title and a project, then opens by its ticket id; the draft is kept until then", async () => {
    const srv = server(LIST);
    open("/review/issues");
    await screen.findByTestId("issue-row-ALPH-T9-001");
    expect(screen.getByTestId("new-issue-row").getAttribute("data-focus")).toBe("inset");   // flush with the scrolling list's edge (DASH-D1-041)
    fireEvent.click(screen.getByTestId("new-issue-row"));
    expect(query().get("id")).toBe("new");
    fireEvent.change(screen.getByLabelText("Title"), { target: { value: "Countdown wraps" } });
    fireEvent.change(within(screen.getByTestId("issue-editor")).getByLabelText("Project"), { target: { value: "alpha" } });
    fireEvent.change(screen.getByLabelText("Actual"), { target: { value: "It wraps at 1280px" } });
    fireEvent.change(field("Severity"), { target: { value: "major" } });
    expect(JSON.parse(window.localStorage.getItem(DRAFT_KEY) ?? "{}")).toMatchObject({ project: "alpha", title: "Countdown wraps", actual: "It wraps at 1280px", severity: "major" });
    // closing keeps the draft; + NEW ISSUE again restores it
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Close" })); await new Promise((r) => setTimeout(r, 20)); });
    await waitFor(() => expect(query().get("id")).toBeNull());
    fireEvent.click(screen.getByRole("button", { name: "New issue" }));
    expect((screen.getByLabelText("Title") as HTMLInputElement).value).toBe("Countdown wraps");
    expect((screen.getByLabelText("Actual") as HTMLTextAreaElement).value).toBe("It wraps at 1280px");
    // nothing was sent while it was a draft
    expect(srv.calls.filter((c) => c.method !== "GET")).toHaveLength(0);
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(query().get("id")).toBe("ALPH-T9-013"));
    const post = srv.calls.find((c) => c.method === "POST");
    expect(post?.path).toBe("/api/issues");
    expect(post?.body).toEqual({ project: "alpha", title: "Countdown wraps", severity: "major", area: "", expected: "", actual: "It wraps at 1280px", repro: [], capture: null, pins: [], docs: [] });
    expect(window.localStorage.getItem(DRAFT_KEY)).toBeNull();
    expect(await screen.findByTestId("issue-row-ALPH-T9-013")).toBeTruthy();
    expect(screen.getByTestId("editor-label").textContent).toBe("ALPH-T9-013 · alpha");
    expect(srv.calls.filter((c) => c.method === "POST")).toHaveLength(1);
  });

  it("takes the one chosen project, and a failed create toasts and keeps the form and the draft", async () => {
    const srv = server([]);
    srv.write = () => json({ error: "project alpha's folder /x does not exist" }, 409);
    open("/review/issues?project=alpha&id=new");
    const editor = await screen.findByTestId("issue-editor");
    expect((within(editor).getByLabelText("Project") as HTMLSelectElement).value).toBe("alpha");
    fireEvent.change(screen.getByLabelText("Title"), { target: { value: "Broken" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("project alpha's folder /x does not exist")).toBeTruthy();
    expect(query().get("id")).toBe("new");
    expect((screen.getByLabelText("Title") as HTMLInputElement).value).toBe("Broken");
    expect(window.localStorage.getItem(DRAFT_KEY)).toContain("Broken");
  });
});

describe("a new issue from a capture (?id=new&capture=, DASH-D1-009)", () => {
  it("opens the stored draft with the URL's screenshot instead of its own, its pins dropped, and its project kept", async () => {
    window.localStorage.setItem(DRAFT_KEY, JSON.stringify({ project: "alpha", title: "Half written", severity: "major", area: "", expected: "", actual: "",
      repro: ["Open it"], capture: "c000000000007", pins: [{ x: 5, y: 5, note: "here" }], docs: [] }));
    server([], [cap("c000000000001", "fresh.png"), cap("c000000000007", "older.png")]);
    open("/review/issues?id=new&capture=c000000000001");
    const editor = await screen.findByTestId("issue-editor");
    await waitFor(() => expect(window.location.search).toBe("?id=new"));
    expect((within(editor).getByLabelText("Screenshot") as HTMLSelectElement).value).toBe("c000000000001");
    expect((within(editor).getByLabelText("Title") as HTMLInputElement).value).toBe("Half written");
    expect((within(editor).getByLabelText("Project") as HTMLSelectElement).value).toBe("alpha");
    expect(within(editor).queryAllByTestId("pin-row")).toHaveLength(0);
    expect(JSON.parse(window.localStorage.getItem(DRAFT_KEY) ?? "{}")).toMatchObject({ title: "Half written", capture: "c000000000001", pins: [], repro: ["Open it"] });
  });

  it("reads the screenshot once: a choice made after it is what the draft keeps, and a reload does not choose it again", async () => {
    const srv = server([], [cap("c000000000001", "fresh.png"), cap("c000000000002", "other.png")]);
    open("/review/issues?id=new&capture=c000000000001");
    const editor = await screen.findByTestId("issue-editor");
    await waitFor(() => expect(window.location.search).toBe("?id=new"));
    expect((within(editor).getByLabelText("Project") as HTMLSelectElement).value).toBe("");   // still to choose
    fireEvent.change(within(editor).getByLabelText("Screenshot"), { target: { value: "c000000000002" } });
    expect(JSON.parse(window.localStorage.getItem(DRAFT_KEY) ?? "{}").capture).toBe("c000000000002");
    cleanup();
    open(window.location.pathname + window.location.search);
    const again = await screen.findByTestId("issue-editor");
    expect((within(again).getByLabelText("Screenshot") as HTMLSelectElement).value).toBe("c000000000002");
    // a draft only: nothing was sent
    expect(srv.calls.filter((c) => c.method !== "GET")).toHaveLength(0);
  });

  it("does not choose a capture the inbox does not have, or one that belongs to an issue, and says why; the key still leaves the URL", async () => {
    const cases: [string, string][] = [
      ["c0000000000zz", "No capture c0000000000zz in the inbox: the new issue opens without a screenshot"],
      ["c000000000002", "held.png is attached to ALPH-T9-001: the new issue opens without it, a capture belongs to one issue"],
      ["c000000000003", "named.png is attached to ALPH-T9-002: the new issue opens without it, a capture belongs to one issue"],
    ];
    for (const [id, line] of cases) {
      window.localStorage.removeItem(DRAFT_KEY);
      server([issue("ALPH-T9-001", { capture: "c000000000002" }), issue("ALPH-T9-002", { capture: "c000000000003" })],
        [cap("c000000000001", "free.png"), cap("c000000000002", "held.png", "ALPH-T9-001"), cap("c000000000003", "named.png")]);
      open("/review/issues?id=new&capture=" + id);
      const editor = await screen.findByTestId("issue-editor");
      await waitFor(() => expect(window.location.search).toBe("?id=new"));
      expect(screen.getByTestId("preselect-note").textContent).toBe(line);
      expect((within(editor).getByLabelText("Screenshot") as HTMLSelectElement).value).toBe("");
      expect(window.localStorage.getItem(DRAFT_KEY)).toBeNull();
      cleanup();
    }
  });

  it("the note stays on the form after the key leaves the URL and goes when the form is closed", async () => {
    server([], [cap("c000000000001", "free.png")]);
    open("/review/issues?id=new&capture=nope");
    await screen.findByTestId("issue-editor");
    await waitFor(() => expect(window.location.search).toBe("?id=new"));
    expect(screen.getByTestId("preselect-note")).toBeTruthy();
    fireEvent.click(within(screen.getByTestId("issue-editor")).getByRole("button", { name: "Close" }));
    await waitFor(() => expect(query().get("id")).toBeNull());
    fireEvent.click(screen.getByRole("button", { name: "New issue" }));
    await screen.findByTestId("issue-editor");
    expect(screen.queryByTestId("preselect-note")).toBeNull();
  });

  it("Save creates the issue with the chosen screenshot", async () => {
    const srv = server([], [cap("c000000000001", "fresh.png")]);
    open("/review/issues?id=new&capture=c000000000001");
    const editor = await screen.findByTestId("issue-editor");
    fireEvent.change(within(editor).getByLabelText("Project"), { target: { value: "alpha" } });
    fireEvent.change(within(editor).getByLabelText("Title"), { target: { value: "From the inbox" } });
    fireEvent.click(within(editor).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(srv.calls.some((c) => c.method === "POST")).toBe(true));
    expect(srv.calls.find((c) => c.method === "POST")?.body).toMatchObject({ project: "alpha", title: "From the inbox", capture: "c000000000001", pins: [] });
  });
});

describe("polling", () => {
  it("a poll answer never overwrites the field being edited, and updates the others", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const srv = server([issue("ALPH-T9-001", { title: "Before", actual: "server text" })]);
    open("/review/issues?id=ALPH-T9-001");
    const actual = await screen.findByLabelText("Actual") as HTMLTextAreaElement;
    fireEvent.focus(actual);
    fireEvent.change(actual, { target: { value: "my unsaved words" } });
    srv.issues = [issue("ALPH-T9-001", { title: "Renamed by Claude", actual: "changed elsewhere", updated_at: "2026-10-17 13:00:00" })];
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
    await waitFor(() => expect((screen.getByLabelText("Title") as HTMLInputElement).value).toBe("Renamed by Claude"));
    expect(actual.value).toBe("my unsaved words");
    fireEvent.blur(actual);
    await act(async () => { await vi.advanceTimersByTimeAsync(400); });
    await waitFor(() => expect(patches(srv)).toHaveLength(1));
    expect(patches(srv)[0]?.body).toEqual({ actual: "my unsaved words" });
  });

  it("lays this page's save answers over the poll only until a poll sent after them answers (withSaved, pruneSaved)", () => {
    const row = issue("A", { title: "old", updated_at: "2026-10-17 10:00:05" });
    const mine = { issue: issue("A", { title: "new", updated_at: "2026-10-17 10:00:05" }), at: 1000 };
    const created = { issue: issue("B", { updated_at: "2026-10-17 10:00:06" }), at: 1000 };
    // an equal timestamp is the same second: the page's own answer is the later one
    expect(withSaved([row], { A: mine, B: created }).map((i) => i.title)).toEqual(["new", "Title of B"]);
    const later = issue("A", { title: "later", updated_at: "2026-10-17 10:01:00" });
    expect(withSaved([later], { A: mine }).map((i) => i.title)).toEqual(["later"]);
    // a poll sent before the answers arrived keeps them; one sent after drops them
    expect(Object.keys(pruneSaved({ A: mine, B: created }, 999))).toEqual(["A", "B"]);
    expect(pruneSaved({ A: mine, B: created }, 1000)).toEqual({});
    expect(Object.keys(pruneSaved({ A: mine }, null))).toEqual(["A"]);
  });

  it("an issue this page saved leaves the list once a later poll no longer has it (merged elsewhere)", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const srv = server([issue("ALPH-T9-001"), issue("ALPH-T9-002")]);
    open("/review/issues?id=ALPH-T9-001");
    await screen.findByTestId("issue-editor");
    fireEvent.change(field("Severity"), { target: { value: "major" } });
    await waitFor(() => expect(patches(srv)).toHaveLength(1));
    await waitFor(() => expect(screen.getByTestId("save-badge").textContent).toBe("Saved"));
    srv.issues = srv.issues.filter((i) => i.id !== "ALPH-T9-001");
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
    await waitFor(() => expect(rowIds()).toEqual(["ALPH-T9-002"]));
    expect(screen.getByTestId("issues-toolbar").textContent).toContain("1 of 1 issues");
    expect(screen.getByTestId("issue-not-found")).toBeTruthy();
  });
});

describe("the packet (packet.ts)", () => {
  // DATA_MODEL.md's sample packet, its header lines adapted (no reviews: project @ branch (commit))
  const SAMPLE = issue("ALPH-T9-001", {
    title: "Pass panel clips countdown at 1280px", severity: "major", area: "Pass panel",
    expected: "Countdown stays on the same row as the pass name at every width from 1024px up.",
    actual: "At 1280px the header takes the full row, the countdown wraps underneath and is clipped by the panel edge.",
    capture: "c1a2b3c4d5e6f", capture_path: "/d/data/captures/c1a2b3c4d5e6f.png",
    pins: [{ x: 74, y: 16, note: "Countdown clipped by panel edge" }, { x: 28, y: 16, note: "Header spans the full row" }],
    docs: ["docs/specs/pass-panel.md", "docs/decisions/ADR-007-grid-panels.md"],
  });
  const SAMPLE_TEXT = [
    "## ALPH-T9-001 · Pass panel clips countdown at 1280px",
    "alpha @ feat/pass-panel (a41c9e2)",
    "Severity: major · Area: Pass panel",
    "",
    "Expected",
    "Countdown stays on the same row as the pass name at every width from 1024px up.",
    "",
    "Actual",
    "At 1280px the header takes the full row, the countdown wraps underneath and is clipped by the panel edge.",
    "",
    "Screenshot: /d/data/captures/c1a2b3c4d5e6f.png",
    "  [1] at 74%, 16% - Countdown clipped by panel edge",
    "  [2] at 28%, 16% - Header spans the full row",
    "",
    "Context",
    "  docs/specs/pass-panel.md",
    "  docs/decisions/ADR-007-grid-panels.md",
  ].join("\n");
  const alpha = PROJECTS[1];

  it("writes the DATA_MODEL sample exactly, with plain hyphens", () => {
    expect(issuePacket(SAMPLE, alpha)).toBe(SAMPLE_TEXT);
    expect(issuePacket(SAMPLE, alpha)).not.toMatch(/[–—]/);
  });

  it("adds the repro steps numbered after Actual, and the pinned copy after the pins", () => {
    const text = issuePacket({ ...SAMPLE, repro: ["Open the pass panel", "Resize to 1280px"], pinned_image_path: "/d/data/issues/ALPH-T9-001-pins.png" }, alpha);
    expect(text).toContain("clipped by the panel edge.\n\nRepro steps\n  1. Open the pass panel\n  2. Resize to 1280px\n\nScreenshot: /d/data/captures/c1a2b3c4d5e6f.png\n");
    expect(text).toContain("  [2] at 28%, 16% - Header spans the full row\nPinned copy: /d/data/issues/ALPH-T9-001-pins.png\n\nContext\n");
  });

  it("leaves out a blank Area, and each section with nothing in it", () => {
    const bare = issue("ALPH-T9-002", { title: "Bare", severity: "minor" });
    expect(issuePacket(bare, alpha)).toBe("## ALPH-T9-002 · Bare\nalpha @ feat/pass-panel (a41c9e2)\nSeverity: minor");
    expect(issuePacket({ ...bare, area: "  " }, alpha)).toBe(issuePacket(bare, alpha));
    expect(issuePacket({ ...bare, expected: "E" }, alpha)).toBe(issuePacket(bare, alpha) + "\n\nExpected\nE");
    expect(issuePacket({ ...bare, actual: "A" }, alpha)).toBe(issuePacket(bare, alpha) + "\n\nActual\nA");
    expect(issuePacket({ ...bare, repro: ["One"] }, alpha)).toBe(issuePacket(bare, alpha) + "\n\nRepro steps\n  1. One");
    expect(issuePacket({ ...bare, docs: ["a.md"] }, alpha)).toBe(issuePacket(bare, alpha) + "\n\nContext\n  a.md");
    // a screenshot with no pins; a pin with no note has no " - "; a decimal stays one decimal
    expect(issuePacket({ ...bare, capture: "c000000000001", capture_path: "/c1.png" }, alpha)).toBe(issuePacket(bare, alpha) + "\n\nScreenshot: /c1.png");
    expect(issuePacket({ ...bare, capture: "c000000000001", capture_path: "/c1.png", pins: [{ x: 28.5, y: 0, note: "" }] }, alpha))
      .toBe(issuePacket(bare, alpha) + "\n\nScreenshot: /c1.png\n  [1] at 28.5%, 0%");
    // no pinned copy line without the pinned file, nor while the screenshot itself is gone
    expect(issuePacket({ ...bare, capture: "c000000000001", capture_path: null, pins: [{ x: 1, y: 2, note: "n" }], pinned_image_path: "/p.png" }, alpha))
      .toBe(issuePacket(bare, alpha) + "\n\nScreenshot: c000000000001 (file missing)\n  [1] at 1%, 2% - n");
    // a pinned file left on disk with no pins to see is never named (6c review)
    expect(issuePacket({ ...bare, capture: "c000000000001", capture_path: "/c1.png", pins: [], pinned_image_path: "/p.png" }, alpha))
      .toBe(issuePacket(bare, alpha) + "\n\nScreenshot: /c1.png");
    // an untitled issue, and a project the list has no branch for
    expect(issuePacket({ ...bare, title: " " }, undefined)).toBe("## ALPH-T9-002 · Untitled issue\nalpha @ - (-)\nSeverity: minor");
  });

  it("wraps a packet in a template: intro, blank line, packet, and the outro only when there is one", () => {
    const fix = TEMPLATES[0] as PromptTemplate;
    const explain = TEMPLATES[3] as PromptTemplate;
    expect(withTemplate(fix, "BODY")).toBe(fix.intro + "\n\nBODY\n\n" + fix.outro);
    expect(withTemplate(explain, "BODY")).toBe(explain.intro + "\n\nBODY");
  });

  it("batches issues: the intro, the fix-in-order line, each packet with --- between, the outro", () => {
    const fix = TEMPLATES[0] as PromptTemplate;
    const other = issue("SIMP-T9-003", { project: "simplex_mind", title: "Second", severity: "blocker" });
    expect(batchPacket(fix, [SAMPLE, other], PROJECTS)).toBe([
      fix.intro, "", "Fix these in order. Finish and test each one before starting the next.", "",
      SAMPLE_TEXT, "", "---", "",
      "## SIMP-T9-003 · Second\nsimplex_mind @ develop (aaa1111)\nSeverity: blocker", "",
      fix.outro,
    ].join("\n"));
  });
});

/** navigator.clipboard.writeText, recorded. */
function clipboard(): ReturnType<typeof vi.fn> {
  const writeText = vi.fn(async () => undefined);
  Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText } });
  return writeText;
}

function setWidth(w: number): void {
  Object.defineProperty(window, "innerWidth", { configurable: true, writable: true, value: w });
}

describe("the packet column", () => {
  afterEach(() => setWidth(1024));

  it("shows the open issue's packet in the chosen template, Send disabled with its title, and Copy copies it", async () => {
    const writeText = clipboard();
    const one = issue("ALPH-T9-001", { title: "Clipped", severity: "major", expected: "Fits" });
    server([one]);
    open("/review/issues?id=ALPH-T9-001");
    const card = await screen.findByTestId("packet-card");
    expect(within(card).getByText("Draft")).toBeTruthy();
    const body = issuePacket(one, PROJECTS[1]);
    await waitFor(() => expect(screen.getByTestId("packet").textContent).toBe(withTemplate(TEMPLATES[0] as PromptTemplate, body)));
    const send = within(card).getByRole("button", { name: "Send to Claude Code" }) as HTMLButtonElement;
    expect(send.disabled).toBe(true);
    expect(send.title).toBe(SEND_LATER);
    expect(SEND_LATER).toBe("Sending arrives with the Claude runner (DASH-D1-037)");
    fireEvent.change(within(card).getByLabelText("Template"), { target: { value: "explain" } });
    expect(screen.getByTestId("packet").textContent).toBe(withTemplate(TEMPLATES[3] as PromptTemplate, body));
    fireEvent.click(within(card).getByRole("button", { name: "Copy" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(withTemplate(TEMPLATES[3] as PromptTemplate, body)));
    expect(await screen.findByText("Packet copied")).toBeTruthy();
  });

  it("says Copy failed when the clipboard refuses", async () => {
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText: vi.fn(async () => { throw new Error("denied"); }) } });
    server([issue("ALPH-T9-001")]);
    open("/review/issues?id=ALPH-T9-001");
    fireEvent.click(within(await screen.findByTestId("packet-card")).getByRole("button", { name: "Copy" }));
    expect(await screen.findByText("Copy failed")).toBeTruthy();
  });

  it("follows the form as it is typed, before the field is left", async () => {
    server([issue("ALPH-T9-001", { actual: "old" })]);
    open("/review/issues?id=ALPH-T9-001");
    await screen.findByTestId("packet-card");
    const actual = field("Actual");
    fireEvent.focus(actual);
    fireEvent.change(actual, { target: { value: "It wraps" } });
    expect(screen.getByTestId("packet").textContent).toContain("Actual\nIt wraps");
  });

  it("is a 360px sticky column beside the editor from 1480px, and under it below", async () => {
    setWidth(1500);
    server([issue("ALPH-T9-001")]);
    open("/review/issues?id=ALPH-T9-001");
    const column = await screen.findByTestId("packet-column");
    expect(column.style.position).toBe("sticky");
    expect((column.parentElement as HTMLElement).style.gridTemplateColumns).toBe("minmax(0,1fr) 360px");
    act(() => { setWidth(1479); window.dispatchEvent(new Event("resize")); });
    expect(column.style.position).toBe("static");
    expect((column.parentElement as HTMLElement).style.gridTemplateColumns).toBe("minmax(0,1fr)");
  });
});

describe("Send open to Claude: the batch dialog", () => {
  const OPEN = [
    issue("ALPH-T9-001", { title: "Minor one", severity: "minor", created_at: "2026-10-01 09:00:00" }),
    issue("ALPH-T9-002", { title: "Blocker", severity: "blocker", created_at: "2026-10-02 09:00:00" }),
    issue("ALPH-T9-003", { title: "Major", severity: "major", created_at: "2026-10-03 09:00:00" }),
    issue("ALPH-T9-004", { title: "Blocked one", severity: "blocker", status: "blocked", created_at: "2026-10-04 09:00:00" }),
    issue("SIMP-T9-005", { project: "simplex_mind", title: "Other project", severity: "polish", created_at: "2026-10-05 09:00:00" }),
  ];
  const rows = () => screen.getAllByTestId("batch-row").map((r) => r.getAttribute("data-id"));
  const numbers = () => screen.getAllByTestId("batch-number").map((n) => n.textContent);

  it("lists the shown list's open issues by severity, includes, reorders and numbers them, and copies them in that order", async () => {
    const writeText = clipboard();
    server(OPEN);
    open("/review/issues?project=alpha");
    await screen.findByTestId("issue-row-ALPH-T9-001");
    const go = screen.getByRole("button", { name: "Send open to Claude" }) as HTMLButtonElement;
    expect(go.disabled).toBe(false);
    fireEvent.click(go);
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText(BATCH_TITLE)).toBeTruthy();
    // open only (not the blocked one), the shown project only, most severe first
    expect(rows()).toEqual(["ALPH-T9-002", "ALPH-T9-003", "ALPH-T9-001"]);
    expect(numbers()).toEqual(["1.", "2.", "3."]);
    const send = within(dialog).getByRole("button", { name: "Send 3 in this order" }) as HTMLButtonElement;
    expect(send.disabled).toBe(true);
    expect(send.title).toBe(SEND_LATER);
    fireEvent.click(within(dialog).getByLabelText("Include ALPH-T9-003"));
    expect(numbers()).toEqual(["1.", "-", "2."]);
    expect(within(dialog).getByRole("button", { name: "Send 2 in this order" })).toBeTruthy();
    fireEvent.click(within(dialog).getByRole("button", { name: "Move ALPH-T9-001 up" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Move ALPH-T9-001 up" }));
    expect(rows()).toEqual(["ALPH-T9-001", "ALPH-T9-002", "ALPH-T9-003"]);
    expect(numbers()).toEqual(["1.", "2.", "-"]);
    fireEvent.click(within(dialog).getByRole("button", { name: "Move ALPH-T9-002 down" }));
    expect(rows()).toEqual(["ALPH-T9-001", "ALPH-T9-003", "ALPH-T9-002"]);
    fireEvent.change(within(dialog).getByLabelText("Template"), { target: { value: "investigate" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Copy 2 in this order" }));
    const chosen = [OPEN[0], OPEN[1]] as Issue[];   // 001 then 002; 003 left out
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(batchPacket(TEMPLATES[1] as PromptTemplate, chosen, PROJECTS)));
    expect(await screen.findByText("Packet of 2 issues copied")).toBeTruthy();
  });

  it("with nothing included Copy is disabled; Cancel closes it", async () => {
    server(OPEN);
    open("/review/issues?project=alpha");
    await screen.findByTestId("issue-row-ALPH-T9-001");
    fireEvent.click(screen.getByRole("button", { name: "Send open to Claude" }));
    const dialog = screen.getByRole("dialog");
    for (const id of ["ALPH-T9-001", "ALPH-T9-002", "ALPH-T9-003"]) fireEvent.click(within(dialog).getByLabelText("Include " + id));
    expect((within(dialog).getByRole("button", { name: "Copy 0 in this order" }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("is wide enough for Cancel, Copy and Send side by side (R-D28), in the footer in that order", async () => {
    server(OPEN);
    open("/review/issues?project=alpha");
    await screen.findByTestId("issue-row-ALPH-T9-001");
    fireEvent.click(screen.getByRole("button", { name: "Send open to Claude" }));
    const dialog = screen.getByRole("dialog");
    expect(dialog.style.width).toBe(BATCH_WIDTH);
    const foot = dialog.querySelector(".spx-dialog__foot") as HTMLElement;
    expect(within(foot).getAllByRole("button").map((b) => b.textContent)).toEqual(["Cancel", "Copy 3 in this order", "Send 3 in this order"]);
  });

  it("Sort re-sorts once by Severity or Date reported, keeping what is included; up and down reorder after it (R-D28)", async () => {
    const writeText = clipboard();
    server(OPEN);
    open("/review/issues?project=alpha");
    await screen.findByTestId("issue-row-ALPH-T9-001");
    fireEvent.click(screen.getByRole("button", { name: "Send open to Claude" }));
    const dialog = screen.getByRole("dialog");
    const sort = within(dialog).getByLabelText("Sort") as HTMLSelectElement;
    expect(sort.value).toBe("severity");
    expect(Array.from(sort.options).map((o) => o.textContent)).toEqual(["Severity", "Date reported"]);
    fireEvent.click(within(dialog).getByLabelText("Include ALPH-T9-002"));
    fireEvent.change(sort, { target: { value: "reported" } });
    // newest reported first: 003 (10-03), 002 (10-02), 001 (10-01); 002 stays left out
    expect(rows()).toEqual(["ALPH-T9-003", "ALPH-T9-002", "ALPH-T9-001"]);
    expect(numbers()).toEqual(["1.", "-", "2."]);
    fireEvent.click(within(dialog).getByRole("button", { name: "Move ALPH-T9-001 up" }));
    expect(rows()).toEqual(["ALPH-T9-003", "ALPH-T9-001", "ALPH-T9-002"]);
    fireEvent.change(sort, { target: { value: "severity" } });
    expect(rows()).toEqual(["ALPH-T9-002", "ALPH-T9-003", "ALPH-T9-001"]);
    fireEvent.click(within(dialog).getByRole("button", { name: "Move ALPH-T9-001 up" }));
    expect(rows()).toEqual(["ALPH-T9-002", "ALPH-T9-001", "ALPH-T9-003"]);
    fireEvent.click(within(dialog).getByRole("button", { name: "Copy 2 in this order" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(batchPacket(TEMPLATES[0] as PromptTemplate, [OPEN[0], OPEN[2]] as Issue[], PROJECTS)));
  });

  it("keeps the Issues list's filters: a status filter that hides an open issue leaves it out", async () => {
    server(OPEN);
    open("/review/issues?project=alpha&severity=major,minor");
    await screen.findByTestId("issue-row-ALPH-T9-001");
    fireEvent.click(screen.getByRole("button", { name: "Send open to Claude" }));
    expect(rows()).toEqual(["ALPH-T9-003", "ALPH-T9-001"]);
  });

  it("sortBatch keeps the present order among equals", () => {
    const byId = new Map((OPEN as Issue[]).map((i) => [i.id, i]));
    expect(sortBatch(["ALPH-T9-001", "ALPH-T9-003", "ALPH-T9-002"], byId, "severity")).toEqual(["ALPH-T9-002", "ALPH-T9-003", "ALPH-T9-001"]);
    expect(sortBatch(["ALPH-T9-001", "ALPH-T9-002", "ALPH-T9-003"], byId, "reported")).toEqual(["ALPH-T9-003", "ALPH-T9-002", "ALPH-T9-001"]);
    const same = new Map([["A", issue("A", { created_at: "2026-10-01 09:00:00" })], ["B", issue("B", { created_at: "2026-10-01 09:00:00" })]]);
    expect(sortBatch(["B", "A"], same, "reported")).toEqual(["B", "A"]);
  });

  it("keeps the list's order within a severity (batchOrder)", () => {
    expect(batchOrder([OPEN[0] as Issue, OPEN[2] as Issue, OPEN[1] as Issue, issue("X-1", { severity: null }), issue("X-2", { severity: "minor" })]))
      .toEqual(["ALPH-T9-002", "ALPH-T9-003", "ALPH-T9-001", "X-2", "X-1"]);
  });
});

describe("the pinned copy (R-D24)", () => {
  interface FakeCtx { calls: string[]; [k: string]: unknown }
  let ctx: FakeCtx;
  let canvases: HTMLCanvasElement[];
  beforeEach(() => {
    ctx = { calls: [] };
    for (const m of ["beginPath", "arc", "fill", "stroke", "drawImage"]) ctx[m] = (...a: unknown[]) => { ctx.calls.push(m + "(" + a.map((x) => (typeof x === "number" ? Math.round(x) : typeof x === "object" ? "img" : x)).join(",") + ")"); };
    ctx.fillText = (t: string) => { ctx.calls.push("fillText(" + t + ")"); };
    canvases = [];
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockImplementation(function (this: HTMLCanvasElement) { canvases.push(this); return ctx as unknown as CanvasRenderingContext2D; } as never);
    vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation((cb: BlobCallback) => { cb(new Blob([new Uint8Array([0x89, 0x50, 0x4e, 0x47])], { type: "image/png" })); });
    vi.stubGlobal("createImageBitmap", vi.fn(async () => ({ width: 1000, height: 500, close: vi.fn() })));
  });
  afterEach(() => vi.restoreAllMocks());

  const puts = (srv: Server) => srv.calls.filter((c) => c.method === "PUT");

  it("after a pin save draws the screenshot at its natural size with the pins numbered, PUTs the PNG, and the packet names it", async () => {
    const pinned = issue("ALPH-T9-001", { capture: "c000000000001", capture_path: "/d/c1.png", pins: [{ x: 10, y: 20, note: "first" }] });
    const srv = server([pinned], [cap("c000000000001", "shot.png", "ALPH-T9-001")]);
    open("/review/issues?id=ALPH-T9-001");
    const shot = await screen.findByTestId("shot");
    fireEvent.click(screen.getByRole("button", { name: "Add pin" }));
    for (const [k, v] of Object.entries({ clientLeft: 0, clientTop: 0, clientWidth: 100, clientHeight: 100 })) Object.defineProperty(shot, k, { value: v, configurable: true });
    fireEvent.click(shot, { clientX: 50, clientY: 50 });
    await waitFor(() => expect(puts(srv)).toHaveLength(1));
    // the PUT follows the save that changed the pins
    const order = srv.calls.filter((c) => c.method !== "GET" || c.path.endsWith("/image")).map((c) => c.method + " " + c.path);
    expect(order.slice(-3)).toEqual(["PATCH /api/issues/ALPH-T9-001", "GET /api/captures/c000000000001/image", "PUT /api/issues/ALPH-T9-001/pinned-image"]);
    const body = puts(srv)[0]?.body as Blob;
    expect(body.type).toBe("image/png");
    // it says what it was drawn for: the screenshot and the pins of the save answer
    const saved = srv.issues[0] as Issue;
    expect(puts(srv)[0]?.headers?.get("X-Pinned-For")).toBe("c000000000001:" + saved.pins_fingerprint);
    expect(canvases[0]?.width).toBe(1000);
    expect(canvases[0]?.height).toBe(500);
    expect(ctx.calls[0]).toBe("drawImage(img,0,0)");
    expect(ctx.calls.filter((c) => c.startsWith("fillText"))).toEqual(["fillText(1)", "fillText(2)"]);
    // pin 2 at 50%, 50% of 1000 x 500, radius 14 (1000 * 0.014), with its rings
    expect(ctx.calls).toContain("arc(500,250,14,0,6)");
    expect(ctx.calls.filter((c) => c.startsWith("arc(500,250,"))).toHaveLength(3);
    await waitFor(() => expect(screen.getByTestId("packet").textContent).toContain("Pinned copy: /d/data/issues/ALPH-T9-001-pins.png"));
    expect(screen.getByTestId("save-badge").textContent).toBe("Saved");
  });

  it("a failed upload is a warn toast and leaves the save SAVED; an issue left with no pins uploads nothing", async () => {
    const pinned = issue("ALPH-T9-001", { capture: "c000000000001", capture_path: "/d/c1.png", pins: [{ x: 10, y: 20, note: "a" }, { x: 30, y: 40, note: "b" }] });
    const srv = server([pinned], [cap("c000000000001", "shot.png", "ALPH-T9-001")]);
    srv.pin = () => json({ error: "not a PNG image" }, 415);
    open("/review/issues?id=ALPH-T9-001");
    await screen.findByTestId("shot");
    fireEvent.click(screen.getByRole("button", { name: "Remove pin 2" }));
    expect(await screen.findByText("Pinned copy not saved for ALPH-T9-001: not a PNG image")).toBeTruthy();
    expect(screen.getByTestId("save-badge").textContent).toBe("Saved");
    expect(screen.getByTestId("packet").textContent).not.toContain("Pinned copy");
    srv.pin = undefined;
    fireEvent.click(screen.getByRole("button", { name: "Remove pin 1" }));
    await waitFor(() => expect(patches(srv)).toHaveLength(2));
    await new Promise((r) => setTimeout(r, 50));
    expect(puts(srv)).toHaveLength(1);
  });

  it("an upload drawn for pins a later save changed is refused (409) and dropped without a word (6c review)", async () => {
    const pinned = issue("ALPH-T9-001", { capture: "c000000000001", capture_path: "/d/c1.png", pins: [{ x: 10, y: 20, note: "a" }] });
    const srv = server([pinned], [cap("c000000000001", "shot.png", "ALPH-T9-001")]);
    const inner = globalThis.fetch;
    vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
      // while the screenshot is being drawn, another tab removes every pin
      if (path.endsWith("/image")) srv.issues = srv.issues.map((i) => ({ ...i, pins: [], pins_fingerprint: "fp2:[]", pinned_image_path: null, updated_at: "2026-10-17 13:00:00" }));
      return inner(path, init);
    }));
    open("/review/issues?id=ALPH-T9-001");
    await screen.findByTestId("shot");
    fireEvent.change(screen.getByLabelText("Pin 1 note"), { target: { value: "moved" } });
    fireEvent.focus(screen.getByLabelText("Pin 1 note"));
    fireEvent.change(screen.getByLabelText("Pin 1 note"), { target: { value: "moved" } });
    fireEvent.blur(screen.getByLabelText("Pin 1 note"));
    await waitFor(() => expect(puts(srv)).toHaveLength(1));
    await new Promise((r) => setTimeout(r, 50));
    expect(document.querySelector(".spx-toast")).toBeNull();
    expect(srv.issues[0]?.pinned_image_path).toBeNull();
    expect(screen.getByTestId("packet").textContent).not.toContain("Pinned copy");
  });

  it("a new issue created with a screenshot and pins gets its pinned copy", async () => {
    const srv = server([], [cap("c000000000002", "free.png")]);
    srv.write = (method, _path, body) => {
      if (method !== "POST") return undefined;
      const made = issue("ALPH-T9-020", { ...(body as Partial<Issue>), project: "alpha", capture_path: "/d/c2.png" });
      srv.issues = [made];
      return json(made, 201);
    };
    open("/review/issues?project=alpha&id=new");
    await screen.findByTestId("issue-editor");
    fireEvent.change(screen.getByLabelText("Title"), { target: { value: "Pinned" } });
    const select = field("Screenshot") as HTMLSelectElement;
    await waitFor(() => expect(select.options.length).toBe(2));
    fireEvent.change(select, { target: { value: "c000000000002" } });
    const shot = await screen.findByTestId("shot");
    fireEvent.click(screen.getByRole("button", { name: "Add pin" }));
    for (const [k, v] of Object.entries({ clientLeft: 0, clientTop: 0, clientWidth: 100, clientHeight: 100 })) Object.defineProperty(shot, k, { value: v, configurable: true });
    fireEvent.click(shot, { clientX: 25, clientY: 75 });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(puts(srv)).toHaveLength(1));
    expect(puts(srv)[0]?.path).toBe("/api/issues/ALPH-T9-020/pinned-image");
  });
});

describe("the save path, continued (DASH-D1-009 F15-F18)", () => {
  it("F18: leaving a text field without typing takes the poll's value and sends nothing", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const srv = server([issue("ALPH-T9-001", { actual: "mine", title: "Old" })]);
    open("/review/issues?id=ALPH-T9-001");
    const actual = await screen.findByLabelText("Actual") as HTMLTextAreaElement;
    const title = field("Title") as HTMLInputElement;
    fireEvent.focus(actual);
    fireEvent.focus(title);
    srv.issues = [issue("ALPH-T9-001", { actual: "changed by the CLI", title: "Renamed elsewhere", updated_at: "2026-10-17 13:00:00" })];
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
    // both held while focused (title is the focused one now; actual took the poll when focus moved)
    fireEvent.blur(title);
    fireEvent.focus(actual);
    fireEvent.blur(actual);
    await act(async () => { await vi.advanceTimersByTimeAsync(400); });
    expect(patches(srv)).toHaveLength(0);
    expect(actual.value).toBe("changed by the CLI");
    expect(title.value).toBe("Renamed elsewhere");
    expect(srv.issues[0]?.actual).toBe("changed by the CLI");
  });

  it("F18: a pin note left without typing does not undo a remote pin change", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const pinned = issue("ALPH-T9-001", { capture: "c000000000001", capture_path: "/d/c1.png", pins: [{ x: 10, y: 10, note: "a" }] });
    const srv = server([pinned], [cap("c000000000001", "s.png", "ALPH-T9-001")]);
    open("/review/issues?id=ALPH-T9-001");
    const note = await screen.findByLabelText("Pin 1 note");
    fireEvent.focus(note);
    srv.issues = [{ ...pinned, pins: [{ x: 10, y: 10, note: "a" }, { x: 50, y: 50, note: "from another tab" }], updated_at: "2026-10-17 13:00:00" }];
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
    fireEvent.blur(note);
    await act(async () => { await vi.advanceTimersByTimeAsync(400); });
    expect(patches(srv)).toHaveLength(0);
    expect(screen.getAllByTestId("pin")).toHaveLength(2);
  });

  it("F18: leaving the issue sends the focused field only when the user typed in it", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const srv = server([issue("ALPH-T9-001", { expected: "mine" })]);
    open("/review/issues");
    fireEvent.click(await screen.findByTestId("issue-row-ALPH-T9-001"));
    const expected = await screen.findByLabelText("Expected");
    fireEvent.focus(expected);
    srv.issues = [issue("ALPH-T9-001", { expected: "remote", updated_at: "2026-10-17 13:00:00" })];
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Close" })); await vi.advanceTimersByTimeAsync(400); });
    await waitFor(() => expect(query().get("id")).toBeNull());
    expect(patches(srv)).toHaveLength(0);
    expect(srv.issues[0]?.expected).toBe("remote");
  });

  it("F15: a step being edited is kept when the issue is left with keyboard Back (no blur)", async () => {
    const srv = server([issue("ALPH-T9-001", { repro: ["One", "Two"] })]);
    open("/review/issues");
    fireEvent.click(await screen.findByTestId("issue-row-ALPH-T9-001"));
    fireEvent.click(await screen.findByRole("button", { name: "Edit step 2" }));
    fireEvent.change(screen.getByLabelText("Step 2"), { target: { value: "Two, edited " } });
    // Alt+Left: the browser goes back; no blur reaches the field
    await act(async () => { window.history.back(); await new Promise((r) => setTimeout(r, 50)); });
    await waitFor(() => expect(query().get("id")).toBeNull());
    await waitFor(() => expect(srv.issues[0]?.repro).toEqual(["One", "Two, edited"]));
    expect(patches(srv).at(-1)?.body).toEqual({ repro: ["One", "Two, edited"] });
  });

  it("F15: Escape still drops the edit, and leaving afterwards sends nothing", async () => {
    const srv = server([issue("ALPH-T9-001", { repro: ["One"] })]);
    open("/review/issues");
    fireEvent.click(await screen.findByTestId("issue-row-ALPH-T9-001"));
    fireEvent.click(await screen.findByRole("button", { name: "Edit step 1" }));
    fireEvent.change(screen.getByLabelText("Step 1"), { target: { value: "Changed" } });
    fireEvent.keyDown(screen.getByLabelText("Step 1"), { key: "Escape" });
    await act(async () => { window.history.back(); await new Promise((r) => setTimeout(r, 50)); });
    await waitFor(() => expect(query().get("id")).toBeNull());
    await new Promise((r) => setTimeout(r, 50));
    expect(patches(srv)).toHaveLength(0);
  });

  it("F15: on the new issue form the step as typed is in the draft, and Escape puts the old one back", async () => {
    server([]);
    open("/review/issues?project=alpha&id=new");
    const input = await screen.findByLabelText("New step");
    fireEvent.change(input, { target: { value: "First" } });
    fireEvent.keyDown(input, { key: "Enter" });
    fireEvent.click(screen.getByRole("button", { name: "Edit step 1" }));
    fireEvent.change(screen.getByLabelText("Step 1"), { target: { value: "First, typed" } });
    expect(JSON.parse(window.localStorage.getItem(DRAFT_KEY) ?? "{}").repro).toEqual(["First, typed"]);
    fireEvent.keyDown(screen.getByLabelText("Step 1"), { key: "Escape" });
    expect(JSON.parse(window.localStorage.getItem(DRAFT_KEY) ?? "{}").repro).toEqual(["First"]);
  });

  it("F16: Retry with only a blank title unsaved says the title is needed", async () => {
    const srv = server([issue("ALPH-T9-001", { title: "Old title" })]);
    open("/review/issues?id=ALPH-T9-001");
    await screen.findByTestId("issue-editor");
    const title = field("Title");
    fireEvent.focus(title);
    fireEvent.change(title, { target: { value: " " } });
    fireEvent.blur(title);
    await waitFor(() => expect(screen.getAllByText(TITLE_BLANK)).toHaveLength(1));
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(screen.getAllByText(TITLE_BLANK)).toHaveLength(2));
    expect(patches(srv)).toHaveLength(0);
    expect(screen.getByTestId("save-badge").textContent).toBe("Not saved");
  });

  /** fetch that holds the first PATCH until release() is called. */
  function holdFirstPatch(): () => void {
    let release: () => void = () => undefined;
    const inner = globalThis.fetch;
    let held = true;
    vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
      if (init?.method === "PATCH" && held) {
        held = false;
        await new Promise<void>((r) => { release = r; });
      }
      return inner(path, init);
    }));
    return () => release();
  }

  it("F17: a doc change never shares a request with another change; a refused doc shows once, under the doc field", async () => {
    const srv = server([issue("ALPH-T9-001")]);
    srv.write = (_m, _p, body) => ((body.docs as string[] | undefined)?.includes("nope.md") ? json({ error: "doc nope.md is not a file inside the project's folder /home/u/Alpha" }, 400) : undefined);
    const release = holdFirstPatch();
    open("/review/issues?id=ALPH-T9-001");
    await screen.findByTestId("issue-editor");
    fireEvent.change(field("Severity"), { target: { value: "major" } });
    await new Promise((r) => setTimeout(r, 400));   // the first request is in flight, held
    fireEvent.change(field("Severity"), { target: { value: "blocker" } });
    fireEvent.click(screen.getByRole("button", { name: "+ Attach doc" }));
    fireEvent.change(screen.getByLabelText("Doc path"), { target: { value: "nope.md" } });
    fireEvent.keyDown(screen.getByLabelText("Doc path"), { key: "Enter" });
    await act(async () => { release(); });
    const message = "doc nope.md is not a file inside the project's folder /home/u/Alpha";
    await waitFor(() => expect(screen.getAllByText(message).some((e) => e.closest(".spx-field__hint--error"))).toBe(true));
    // the user's severity and the doc went in requests of their own, in order
    expect(patches(srv).map((c) => c.body)).toEqual([{ severity: "major" }, { severity: "blocker" }, { docs: ["nope.md"] }]);
    expect(screen.getAllByText(message)).toHaveLength(1);
    expect(document.querySelector(".spx-toast")).toBeNull();
    await waitFor(() => expect(screen.getByTestId("save-badge").textContent).toBe("Saved"));
    expect(srv.issues[0]?.severity).toBe("blocker");
    expect(screen.queryAllByTestId("doc")).toHaveLength(0);
  });

  it("F17: a refused status change waiting beside a doc is toasted, never shown under the doc field", async () => {
    const srv = server([issue("ALPH-T9-001")]);
    const refusal = "ALPH-T9-001 has open findings: F1";
    srv.write = (_m, _p, body) => ("status" in body ? json({ error: refusal }, 409) : undefined);
    open("/review/issues?id=ALPH-T9-001");
    await screen.findByTestId("issue-editor");
    // a status choice inside its 300 ms delay, then a doc attached at once
    fireEvent.change(field("Status"), { target: { value: "blocked" } });
    fireEvent.click(screen.getByRole("button", { name: "+ Attach doc" }));
    fireEvent.change(screen.getByLabelText("Doc path"), { target: { value: "docs/spec.md" } });
    fireEvent.keyDown(screen.getByLabelText("Doc path"), { key: "Enter" });
    expect(await screen.findByText(refusal)).toBeTruthy();
    expect(screen.getByText(refusal).closest(".spx-toast")).not.toBeNull();
    expect(screen.getAllByText(refusal)).toHaveLength(1);
    await waitFor(() => expect(screen.getAllByTestId("doc").map((d) => d.textContent)).toEqual(["docs/spec.md×"]));
    expect(document.querySelector(".spx-field__hint--error")).toBeNull();
    expect(patches(srv).map((c) => c.body)).toEqual([{ status: "blocked" }, { docs: ["docs/spec.md"] }]);
    // a refused choice goes back to the server's value (6b's rule)
    await waitFor(() => expect((field("Status") as HTMLSelectElement).value).toBe("open"));
  });
});

describe("spend, circling and session history (DASH-D1-010, DASH-D1-019)", () => {
  const SPENT: Issue[] = [
    issue("ALPH-T9-001", { created_at: "2026-10-10 10:00:00", tokens: 47634, main_tokens: 30000, subagent_tokens: 17634, attempts: 1, sessions: 2, circling: false }),
    issue("ALPH-T9-002", { created_at: "2026-10-11 10:00:00", tokens: 120400, main_tokens: 95000, subagent_tokens: 25400, attempts: 3, sessions: 1, circling: true }),
    issue("ALPH-T9-003", { created_at: "2026-10-12 10:00:00", tokens: 0, main_tokens: 0, subagent_tokens: 0, attempts: 2, sessions: 0, circling: false }),
  ];
  const HISTORY = [
    { session: "s-new", when: "2026-10-16T14:36:00Z", tokens: 12500, result: "worked on" as const, summary: "Moved the filter into the store", files: ["filters.ts", "Tabs.tsx"] },
    { session: null, when: "2026-10-15T09:00:00Z", tokens: 0, result: "still broken" as const, summary: "Still resets", files: [] },
    { session: null, when: "2026-10-17T08:00:00Z", tokens: 0, result: "verified" as const, summary: "Holds now", files: [] },
    { session: "s-old", when: "2026-10-14T11:48:00Z", tokens: 9000, result: "worked on" as const, summary: "First look", files: [] },
  ];

  it("asks the list with spend=1; a row reads <N>k tokens · <N> sessions, warn-coloured with · circling over the limit", async () => {
    const srv = server(SPENT);
    open("/review/issues");
    await screen.findByTestId("issue-row-ALPH-T9-001");
    expect(srv.calls.some((c) => c.method === "GET" && c.path === "/api/issues?spend=1")).toBe(true);
    const line = (id: string) => within(screen.getByTestId("issue-row-" + id)).getByTestId("issue-spend-line");
    expect(line("ALPH-T9-001").textContent).toBe("47.6k tokens · 2 sessions");
    expect(line("ALPH-T9-001").style.color).toBe("var(--text-faint)");
    expect(line("ALPH-T9-001").title).toBe(SPEND_TITLE);
    expect(line("ALPH-T9-002").textContent).toBe("120.4k tokens · 1 session· circling");
    expect(line("ALPH-T9-002").style.color).toBe("var(--warn)");
    expect(line("ALPH-T9-002").getAttribute("data-circling")).toBe("true");
    expect(line("ALPH-T9-003").textContent).toBe("0k tokens · 0 sessions");
  });

  it("sorts by Spend and Attempts with their direction, and filters by the Circling chips, all in the URL", async () => {
    server(SPENT);
    open("/review/issues");
    await screen.findByTestId("issue-row-ALPH-T9-001");
    fireEvent.change(screen.getByLabelText("Sort"), { target: { value: "spend" } });
    expect(query().get("sort")).toBe("spend");
    expect(rowIds()).toEqual(["ALPH-T9-002", "ALPH-T9-001", "ALPH-T9-003"]);
    expect(screen.getByTestId("sort-dir").textContent).toBe("Most first");
    fireEvent.click(screen.getByTestId("sort-dir"));
    expect(query().get("dir")).toBe("asc");
    expect(rowIds()).toEqual(["ALPH-T9-003", "ALPH-T9-001", "ALPH-T9-002"]);
    fireEvent.change(screen.getByLabelText("Sort"), { target: { value: "attempts" } });
    expect(query().get("sort")).toBe("attempts");
    expect(query().get("dir")).toBeNull();
    expect(rowIds()).toEqual(["ALPH-T9-002", "ALPH-T9-003", "ALPH-T9-001"]);
    fireEvent.click(screen.getByTestId("sort-dir"));
    expect(screen.getByTestId("sort-dir").textContent).toBe("Fewest first");
    expect(rowIds()).toEqual(["ALPH-T9-001", "ALPH-T9-003", "ALPH-T9-002"]);
    openFilters();
    fireEvent.click(screen.getByRole("button", { name: "Add Circling Circling" }));
    expect(query().get("circling")).toBe("yes");
    expect(rowIds()).toEqual(["ALPH-T9-002"]);
    fireEvent.click(screen.getByRole("button", { name: "Add Circling Not circling" }));
    expect(query().get("circling")).toBe("yes,no");
    expect(rowIds()).toHaveLength(3);
    fireEvent.click(screen.getByRole("button", { name: "Remove Circling Circling" }));
    expect(query().get("circling")).toBe("no");
    expect(rowIds()).toEqual(["ALPH-T9-001", "ALPH-T9-003"]);
  });

  it("opens with sort=spend and circling=no from the URL", async () => {
    server(SPENT);
    open("/review/issues?sort=spend&circling=no");
    await screen.findByTestId("issue-row-ALPH-T9-001");
    expect(rowIds()).toEqual(["ALPH-T9-001", "ALPH-T9-003"]);
  });

  it("a 503 on spend=1 falls back to the bare list with one line giving the brain's message; Circling waits", async () => {
    const brain = "this conversation_history.db was last written before the token measure and has no per-response count yet. Run `simplex history ingest` once, then ask again.";
    const srv = server([issue("ALPH-T9-001")]);
    srv.listSpend = () => json({ error: brain }, 503);
    open("/review/issues");
    await screen.findByTestId("issue-row-ALPH-T9-001");
    expect(srv.calls.some((c) => c.path === "/api/issues")).toBe(true);
    expect(screen.getByTestId("spend-refused").textContent).toBe(SPEND_REFUSED + brain);
    expect(screen.queryByTestId("issue-spend-line")).toBeNull();
    openFilters();
    expect(screen.getByTestId("filter-pending-circling").textContent).toBe("Needs spend");
    expect(screen.queryByTestId("error-note")).toBeNull();
  });

  it("a 503 on spend=1 never renders Cannot load issues, not even for one render", async () => {
    const srv = server([issue("ALPH-T9-001")]);
    srv.listSpend = () => json({ error: "not ready. Run `simplex history ingest` once, then ask again." }, 503);
    const seen = await everShown("error-note", async () => {
      open("/review/issues");
      await screen.findByTestId("issue-row-ALPH-T9-001");
      await screen.findByTestId("spend-refused");
    });
    expect(seen).toEqual([]);
  });


  it("an issue opened during the fallback shows the same line, never polls spend, and recovers with the list after the slow retry", async () => {
    setWidth(LIST_BESIDE_MIN_WIDTH);   // the full list's rows carry the spend line
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const brain = "not ready. Run `simplex history ingest` once, then ask again.";
    const srv = server(SPENT);
    srv.spendDown = brain;
    srv.spends = { "ALPH-T9-001": spendOf({ tokens: 47634, main_tokens: 30000, subagent_tokens: 17634, sessions: 2 }) };
    const errors = await everShown("error-note", async () => {
      open("/review/issues?id=ALPH-T9-001");
      expect((await screen.findByTestId("issue-spend-refused")).textContent).toBe(SPEND_REFUSED + brain);
      expect(screen.getByTestId("spend-refused").textContent).toBe(SPEND_REFUSED + brain);
      await act(async () => { await vi.advanceTimersByTimeAsync(15_000); });
      expect(srv.calls.filter((c) => c.path.endsWith("/spend"))).toHaveLength(0);
      const retries = () => srv.calls.filter((c) => c.path === "/api/issues?spend=1").length;
      const before = retries();
      expect(before).toBe(1);   // the first read, which answered 503
      // still refused at the first retry: the line stays
      await act(async () => { await vi.advanceTimersByTimeAsync(SPEND_RETRY_MS - 15_000); });
      expect(retries()).toBe(2);
      expect(screen.getByTestId("issue-spend-refused")).toBeTruthy();
      // the ingest ran: the next retry answers, and the list and the panel read spend together
      srv.spendDown = undefined;
      await act(async () => { await vi.advanceTimersByTimeAsync(SPEND_RETRY_MS); });
      await waitFor(() => expect(screen.queryByTestId("spend-refused")).toBeNull());
      await waitFor(() => expect(within(screen.getByTestId("issue-spend")).getByTestId("spend-total").textContent).toBe("47.6k tokens in all · 17.6k by subagents · 2 sessions"));
      expect(screen.queryByTestId("issue-spend-refused")).toBeNull();
      expect(within(screen.getByTestId("issue-row-ALPH-T9-001")).getByTestId("issue-spend-line").textContent).toBe("47.6k tokens · 2 sessions");
    });
    expect(errors).toEqual([]);
  });

  it("a 503 on the open issue's own spend becomes the screen's state: the list falls back too, with no error", async () => {
    setWidth(LIST_BESIDE_MIN_WIDTH);   // the full list's rows carry the spend line
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const srv = server(SPENT);
    open("/review/issues?id=ALPH-T9-001");
    await screen.findByTestId("spend-total");
    expect(screen.getAllByTestId("issue-spend-line").length).toBe(3);
    const errors = await everShown("error-note", async () => {
      // only the open issue's route refuses: the list's own spend=1 still answers, so the fallback comes from the panel
      srv.issueSpendDown = "not ready";
      await act(async () => { await vi.advanceTimersByTimeAsync(5200); });
      await waitFor(() => expect(screen.getByTestId("issue-spend-refused").textContent).toBe(SPEND_REFUSED + "not ready"));
      await waitFor(() => expect(screen.getByTestId("spend-refused")).toBeTruthy());
      await waitFor(() => expect(screen.queryAllByTestId("issue-spend-line")).toHaveLength(0));
      expect(srv.calls.some((c) => c.path === "/api/issues")).toBe(true);
    });
    expect(errors).toEqual([]);
  });

  it("the open editor stays mounted, keeps focus and its typed text, across both spend switches, with no loading flash", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const srv = server(SPENT);
    open("/review/issues?id=ALPH-T9-001");
    await screen.findByTestId("spend-total");
    const editor = screen.getByTestId("issue-editor");
    const title = field("Title") as HTMLInputElement;
    title.focus();
    fireEvent.change(title, { target: { value: "Half-typ" } });
    const loadingSeen = await everShown("loading", async () => {
      // switch 1: the open issue's spend refuses, the list moves to the bare path
      srv.issueSpendDown = "not ready";
      await act(async () => { await vi.advanceTimersByTimeAsync(5200); });
      await waitFor(() => expect(screen.getByTestId("spend-refused")).toBeTruthy());
      await act(async () => { await vi.advanceTimersByTimeAsync(5200); });
      expect(srv.calls.some((c) => c.path === "/api/issues")).toBe(true);
      expect(screen.getByTestId("issue-editor")).toBe(editor);
      expect(document.activeElement).toBe(title);
      expect(title.value).toBe("Half-typ");
      // switch 2: spend comes back at the slow retry, the list moves back to spend=1
      srv.issueSpendDown = undefined;
      await act(async () => { await vi.advanceTimersByTimeAsync(SPEND_RETRY_MS); });
      await waitFor(() => expect(screen.queryByTestId("spend-refused")).toBeNull());
      await waitFor(() => expect(screen.getByTestId("spend-total")).toBeTruthy());
      await act(async () => { await vi.advanceTimersByTimeAsync(5200); });
      expect(screen.getByTestId("issue-editor")).toBe(editor);
      expect(document.activeElement).toBe(title);
      expect(title.value).toBe("Half-typ");
    });
    expect(loadingSeen).toEqual([]);
    // nothing was saved for the user: the title was never left
    expect(patches(srv)).toHaveLength(0);
  });

  it("an open Won't fix dialog stays open across both spend switches", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const srv = server(SPENT);
    open("/review/issues?id=ALPH-T9-001");
    await screen.findByTestId("spend-total");
    fireEvent.change(field("Status"), { target: { value: "wont_fix" } });
    const dialog = screen.getByRole("dialog", { name: "Won't fix ALPH-T9-001" });
    fireEvent.change(within(dialog).getByLabelText("Reason"), { target: { value: "dup" } });
    srv.issueSpendDown = "not ready";
    await act(async () => { await vi.advanceTimersByTimeAsync(5200); });
    await waitFor(() => expect(screen.getByTestId("spend-refused")).toBeTruthy());
    await act(async () => { await vi.advanceTimersByTimeAsync(5200); });
    expect(screen.getByRole("dialog")).toBe(dialog);
    srv.issueSpendDown = undefined;
    await act(async () => { await vi.advanceTimersByTimeAsync(SPEND_RETRY_MS); });
    await waitFor(() => expect(screen.queryByTestId("spend-refused")).toBeNull());
    await act(async () => { await vi.advanceTimersByTimeAsync(5200); });
    expect(screen.getByRole("dialog")).toBe(dialog);
    expect((within(dialog).getByLabelText("Reason") as HTMLInputElement).value).toBe("dup");
  });

  it("an open Limit dialog stays open while spend is refused, and after it comes back", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const srv = server(SPENT);
    open("/review/issues?id=ALPH-T9-001");
    fireEvent.click(await screen.findByTestId("limit-control"));
    const dialog = screen.getByRole("dialog", { name: "Circle limit · alpha" });
    fireEvent.change(within(dialog).getByLabelText("Attempts"), { target: { value: "7" } });
    srv.issueSpendDown = "not ready";
    await act(async () => { await vi.advanceTimersByTimeAsync(5200); });
    await waitFor(() => expect(screen.getByTestId("issue-spend-refused")).toBeTruthy());
    expect(screen.getByRole("dialog")).toBe(dialog);
    srv.issueSpendDown = undefined;
    await act(async () => { await vi.advanceTimersByTimeAsync(SPEND_RETRY_MS); });
    await waitFor(() => expect(screen.queryByTestId("issue-spend-refused")).toBeNull());
    await act(async () => { await vi.advanceTimersByTimeAsync(5200); });
    expect(screen.getByRole("dialog")).toBe(dialog);
    expect((within(dialog).getByLabelText("Attempts") as HTMLInputElement).value).toBe("7");
  });

  it("the meter is red once the raw main tokens reach the limit (the server's token rule), not on attempts alone", async () => {
    const srv = server(SPENT);
    srv.spends = {
      // 80,020 reads 80, which is not over 80 by the rounded number, but the raw count has reached 80,000
      "ALPH-T9-001": spendOf({ main_tokens: 80020, attempts: 1, circling: true }),
      // circling on attempts alone: the box shows it, the token meter stays calm below its mark
      "ALPH-T9-003": spendOf({ main_tokens: 79999, attempts: 3, circling: true }),
    };
    open("/review/issues?id=ALPH-T9-001");
    await screen.findByTestId("circling-box");
    const fill = () => within(screen.getByTestId("issue-spend")).getByRole("meter").firstElementChild as HTMLElement;
    expect(within(screen.getByTestId("issue-spend")).getByRole("meter").getAttribute("aria-valuenow")).toBe("80");
    expect(fill().className).toContain("spx-meter__fill--over");
    cleanupAndOpen("/review/issues?id=ALPH-T9-003");
    await screen.findByTestId("circling-box");
    expect(fill().className).not.toContain("spx-meter__fill--over");
  });


  it("the session history's URL keys are its own, prefixed hist.", () => {
    expect(HISTORY_KEY).toBe("hist.order");
    expect(HISTORY_RESULTS.key).toBe("hist.result");
  });

  it("the editor's meter shows the main tokens against the dashed limit mark, with the total and subagent part beside it", async () => {
    const srv = server(SPENT);
    srv.spends = { "ALPH-T9-001": spendOf({ tokens: 47634, main_tokens: 30000, subagent_tokens: 17634, attempts: 1, sessions: 2, limit: { attempts: 3, tokens_k: 60 } }) };
    open("/review/issues?id=ALPH-T9-001");
    const panel = await screen.findByTestId("session-history").then(() => screen.getByTestId("issue-spend"));
    expect(srv.calls.some((c) => c.path === "/api/issues/ALPH-T9-001/spend")).toBe(true);
    const meter = within(panel).getByRole("meter");
    expect(meter.getAttribute("aria-valuenow")).toBe("30");
    expect(meter.getAttribute("aria-valuemax")).toBe("120");
    expect(panel.textContent).toContain("Spend on this issue · 1 attempt");
    expect(panel.textContent).toContain("30 / 120 k main tokens");
    const mark = meter.querySelector(".spx-meter__mark") as HTMLElement;
    expect(mark.style.left).toBe("50%");
    expect(within(panel).getByTestId("spend-total").textContent).toBe("47.6k tokens in all · 17.6k by subagents · 2 sessions");
    expect(within(panel).getByTestId("spend-total").title).toBe(SPEND_TITLE);
    expect(within(panel).getByTestId("limit-control").textContent).toBe("Limit: 3 attempts · 60k tokens");
    expect(within(panel).queryByTestId("circling-box")).toBeNull();
  });

  it("a limit above 120k stretches the meter so its mark stays on the track", async () => {
    const srv = server(SPENT);
    srv.spends = { "ALPH-T9-001": spendOf({ main_tokens: 100000, limit: { attempts: 3, tokens_k: 200 } }) };
    open("/review/issues?id=ALPH-T9-001");
    await screen.findByTestId("session-history");
    const meter = within(screen.getByTestId("issue-spend")).getByRole("meter");
    expect(meter.getAttribute("aria-valuemax")).toBe("200");
    expect((meter.querySelector(".spx-meter__mark") as HTMLElement).style.left).toBe("100%");
  });

  it("over the limit shows Going in circles?, whose button picks Investigate only in the packet's Template select", async () => {
    const srv = server(SPENT);
    srv.spends = { "ALPH-T9-002": spendOf({ tokens: 120400, main_tokens: 95000, subagent_tokens: 25400, attempts: 3, sessions: 1, circling: true }) };
    open("/review/issues?id=ALPH-T9-002");
    const box = await screen.findByTestId("circling-box");
    expect(box.style.border).toBe("2px dashed var(--warn)");
    expect(box.textContent).toContain("Going in circles?");
    expect(box.textContent).toContain("3 attempts and 95k main tokens. Try “Investigate only” before another fix.");
    const card = screen.getByTestId("packet-card");
    await waitFor(() => expect((within(card).getByLabelText("Template") as HTMLSelectElement).value).toBe("fix"));
    fireEvent.click(within(box).getByRole("button", { name: "Use Investigate only" }));
    expect((within(card).getByLabelText("Template") as HTMLSelectElement).value).toBe("investigate");
    expect(screen.getByTestId("packet").textContent?.startsWith((TEMPLATES[1] as PromptTemplate).intro)).toBe(true);
  });

  it("finds Investigate only by name when templates.json gives it another id, and is disabled when there is none", () => {
    const named = { list: [{ id: "look", name: "Investigate only", intro: "", outro: "" }], error: null };
    expect(investigateTemplate(named)).toBe("look");
    expect(investigateTemplate({ list: [TEMPLATES[0] as PromptTemplate], error: null })).toBeNull();
    expect(investigateTemplate({ list: null, error: null })).toBeNull();
  });

  it("draws the session history newest first with node colours and dashed purple connectors; the toggle turns it round in the URL", async () => {
    const srv = server(SPENT);
    srv.spends = { "ALPH-T9-001": spendOf({ history: HISTORY }) };
    open("/review/issues?id=ALPH-T9-001");
    const hist = await screen.findByTestId("session-history");
    await waitFor(() => expect(within(hist).getAllByTestId("history-entry")).toHaveLength(4));
    expect(hist.textContent).toContain("Session history · 4");
    const order = () => within(hist).getAllByTestId("history-entry").map((e) => e.getAttribute("data-result") + ":" + within(e).getByTestId("history-session").textContent);
    expect(order()).toEqual(["verified:Verify", "worked on:s-new", "still broken:Verify", "worked on:s-old"]);
    const nodes = within(hist).getAllByTestId("history-node").map((n) => n.style.background);
    expect(nodes).toEqual(["var(--phosphor)", "var(--lavender)", "var(--danger)", "var(--lavender)"]);
    expect(nodes.every(Boolean)).toBe(true);
    const nodeStyle = within(hist).getAllByTestId("history-node")[0] as HTMLElement;
    expect([nodeStyle.style.width, nodeStyle.style.height]).toEqual(["10px", "10px"]);
    const connectors = within(hist).getAllByTestId("history-connector");
    expect(connectors).toHaveLength(3);
    expect(connectors[0]?.style.borderLeft).toBe("2px dashed var(--purple)");
    // an entry: session id (not a link), time, tokens, result badge, summary, file chips
    const newest = within(hist).getAllByTestId("history-entry")[1] as HTMLElement;
    expect(within(newest).queryByRole("link")).toBeNull();
    expect(newest.textContent).toContain(localTime("2026-10-16T14:36:00Z") + " · 12.5k");
    expect(newest.textContent).toContain("Moved the filter into the store");
    expect(within(newest).getByText("filters.ts")).toBeTruthy();
    expect(within(newest).getByText("Tabs.tsx")).toBeTruthy();
    expect(within(newest).getByText("worked on")).toBeTruthy();
    fireEvent.click(within(hist).getByTestId("history-dir"));
    expect(query().get(HISTORY_KEY)).toBe("asc");
    expect(order()).toEqual(["worked on:s-old", "still broken:Verify", "worked on:s-new", "verified:Verify"]);
    fireEvent.click(within(hist).getByTestId("history-dir"));
    expect(query().get(HISTORY_KEY)).toBeNull();
    expect(order()[0]).toBe("verified:Verify");
  });

  it("filters the session history by the Result chips, each counting every entry, in the URL beside the toggle", async () => {
    const srv = server(SPENT);
    srv.spends = { "ALPH-T9-001": spendOf({ history: HISTORY }) };
    open("/review/issues?id=ALPH-T9-001");
    const hist = await screen.findByTestId("session-history");
    await waitFor(() => expect(within(hist).getAllByTestId("history-entry")).toHaveLength(4));
    const group = within(hist).getByTestId("filter-hist.result");
    expect(within(group).getAllByRole("button").map((b) => b.textContent)).toEqual(["+ worked on · 2", "+ verified · 1", "+ still broken · 1"]);
    const results = () => within(hist).queryAllByTestId("history-entry").map((e) => e.getAttribute("data-result"));
    fireEvent.click(within(hist).getByRole("button", { name: "Add Result worked on" }));
    expect(query().get(HISTORY_RESULTS.key)).toBe("worked on");
    expect(results()).toEqual(["worked on", "worked on"]);
    fireEvent.click(within(hist).getByRole("button", { name: "Add Result still broken" }));
    expect(query().get(HISTORY_RESULTS.key)).toBe("worked on,still broken");
    expect(results()).toEqual(["worked on", "still broken", "worked on"]);
    // the counts count every entry, not the ones shown
    expect(within(group).getByRole("button", { name: "Add Result verified" }).textContent).toBe("+ verified · 1");
    fireEvent.click(within(hist).getByTestId("history-dir"));
    expect(results()).toEqual(["worked on", "still broken", "worked on"].reverse());
    fireEvent.click(within(hist).getByRole("button", { name: "Remove Result worked on" }));
    fireEvent.click(within(hist).getByRole("button", { name: "Remove Result still broken" }));
    expect(query().get(HISTORY_RESULTS.key)).toBeNull();
    expect(results()).toHaveLength(4);
  });

  it("opens with hist.result=verified from the URL, and says when no entry matches", async () => {
    const srv = server(SPENT);
    srv.spends = { "ALPH-T9-001": spendOf({ history: HISTORY.filter((e) => e.result !== "verified") }) };
    open("/review/issues?id=ALPH-T9-001&hist.result=verified");
    expect((await screen.findByTestId("no-history-match")).textContent).toBe(NO_HISTORY_MATCH);
    expect(screen.queryAllByTestId("history-entry")).toHaveLength(0);
    expect(screen.queryByTestId("no-history")).toBeNull();
  });

  it("opens with hist.order=asc oldest first, and says so when no session has touched the issue", async () => {
    const srv = server(SPENT);
    srv.spends = { "ALPH-T9-001": spendOf({ history: HISTORY }) };
    open("/review/issues?id=ALPH-T9-001&hist.order=asc");
    const hist = await screen.findByTestId("session-history");
    await waitFor(() => expect(within(hist).getAllByTestId("history-entry")[0]?.textContent).toContain("s-old"));
    cleanupAndOpen("/review/issues?id=ALPH-T9-003");
    expect((await screen.findByTestId("no-history")).textContent).toBe(NO_HISTORY);
  });

  it("orderHistory sorts by time either way and puts an unknown time last", () => {
    const e = (when: string | null) => ({ session: "s", when, tokens: 0, result: "worked on" as const, summary: "", files: [] });
    const got = orderHistory([e(null), e("2026-10-01T00:00:00Z"), e("2026-10-03T00:00:00Z")], "desc").map((x) => x.when);
    expect(got).toEqual(["2026-10-03T00:00:00Z", "2026-10-01T00:00:00Z", null]);
    expect(orderHistory([e(null), e("2026-10-03T00:00:00Z"), e("2026-10-01T00:00:00Z")], "asc").map((x) => x.when)).toEqual(["2026-10-01T00:00:00Z", "2026-10-03T00:00:00Z", null]);
  });

  it("the Limit control opens a Dialog that PUTs this project's circle_limit, then reads spend and the list again", async () => {
    const srv = server(SPENT);
    srv.spends = { "ALPH-T9-001": spendOf() };
    open("/review/issues?id=ALPH-T9-001");
    fireEvent.click(await screen.findByTestId("limit-control"));
    const dialog = screen.getByRole("dialog", { name: "Circle limit · alpha" });
    fireEvent.change(within(dialog).getByLabelText("Attempts"), { target: { value: "0" } });
    expect((within(dialog).getByRole("button", { name: "Save" }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.change(within(dialog).getByLabelText("Attempts"), { target: { value: "5" } });
    fireEvent.change(within(dialog).getByLabelText("Tokens"), { target: { value: "150" } });
    srv.spends = { "ALPH-T9-001": spendOf({ limit: { attempts: 5, tokens_k: 150 } }) };
    const before = srv.calls.length;
    await act(async () => { fireEvent.click(within(dialog).getByRole("button", { name: "Save" })); await new Promise((r) => setTimeout(r, 20)); });
    const put = srv.calls.find((c) => c.method === "PUT" && c.path === "/api/settings");
    expect(put?.body).toEqual({ circle_limit: { alpha: { attempts: 5, tokens_k: 150 } } });
    expect(screen.queryByRole("dialog")).toBeNull();
    const after = srv.calls.slice(before);
    expect(after.some((c) => c.path === "/api/issues/ALPH-T9-001/spend")).toBe(true);
    expect(after.some((c) => c.path === "/api/issues?spend=1")).toBe(true);
    await waitFor(() => expect(screen.getByTestId("limit-control").textContent).toBe("Limit: 5 attempts · 150k tokens"));
  });

  it("a refused limit stays in the dialog with the server's words", async () => {
    const srv = server(SPENT);
    const stubbed = globalThis.fetch as unknown as (p: string, i?: RequestInit) => Promise<Response>;
    vi.stubGlobal("fetch", vi.fn(async (p: string, i?: RequestInit) => (p === "/api/settings" && i?.method === "PUT"
      ? json({ error: "circle_limit: unknown project(s) alpha" }, 400) : stubbed(p, i))));
    void srv;
    open("/review/issues?id=ALPH-T9-001");
    fireEvent.click(await screen.findByTestId("limit-control"));
    const dialog = screen.getByRole("dialog");
    await act(async () => { fireEvent.click(within(dialog).getByRole("button", { name: "Save" })); await new Promise((r) => setTimeout(r, 20)); });
    expect(within(screen.getByRole("dialog")).getByTestId("limit-error").textContent).toBe("circle_limit: unknown project(s) alpha");
  });

  it("a save's answer keeps the row's spend until the next poll (withSaved)", () => {
    const row = SPENT[0] as Issue;
    const answer = issue("ALPH-T9-001", { title: "Saved", updated_at: "2026-10-18 00:00:00" });
    const [got] = withSaved([row], { "ALPH-T9-001": { issue: answer, at: 1 } });
    expect(got?.title).toBe("Saved");
    expect(got?.tokens).toBe(47634);
    expect(got?.circling).toBe(false);
  });
});

function cleanupAndOpen(path: string) {
  cleanup();
  open(path);
}

describe("a new issue's required fields (DASH-D1-059, R-D42)", () => {
  const editor = () => screen.getByTestId("issue-editor");
  const errorLines = () => Array.from(editor().querySelectorAll(".spx-field__hint--error")).map((e) => e.textContent);

  it("Save is always usable: pressed with nothing filled it sends nothing, says what is required under each field and focuses the first", async () => {
    const srv = server(LIST);
    open("/review/issues?id=new");
    await screen.findByTestId("issue-editor");
    const project = within(editor()).getByLabelText("Project") as HTMLSelectElement;
    const title = within(editor()).getByLabelText("Title") as HTMLInputElement;
    // both carry the star and aria-required
    expect(project.getAttribute("aria-required")).toBe("true");
    expect(title.getAttribute("aria-required")).toBe("true");
    expect((project.closest("label") as HTMLElement).querySelector("[data-testid='required-mark']")?.textContent).toBe("*(required)");
    expect(within(screen.getByTestId("title-field")).getByTestId("required-mark")).toBeTruthy();
    expect(within(editor()).getAllByTestId("required-mark")).toHaveLength(2);
    const save = within(editor()).getByRole("button", { name: "Save" }) as HTMLButtonElement;
    expect(save.disabled).toBe(false);
    expect(screen.getByTestId("save-line").textContent).toBe(REQUIRED_LINE);
    expect(errorLines()).toEqual([]);
    fireEvent.click(save);
    expect(errorLines()).toEqual([PROJECT_REQUIRED, TITLE_REQUIRED]);
    expect(document.activeElement).toBe(project);
    await new Promise((r) => setTimeout(r, 20));
    expect(srv.calls.filter((c) => c.method !== "GET")).toHaveLength(0);
    // a filled field's line goes at once; the other stays
    fireEvent.change(project, { target: { value: "alpha" } });
    expect(errorLines()).toEqual([TITLE_REQUIRED]);
    expect(screen.getByTestId("save-line").textContent).toBe(REQUIRED_LINE);
    fireEvent.click(save);
    expect(document.activeElement).toBe(title);
    expect(srv.calls.filter((c) => c.method !== "GET")).toHaveLength(0);
    fireEvent.change(title, { target: { value: "Countdown wraps" } });
    expect(errorLines()).toEqual([]);
    expect(screen.getByTestId("save-line").textContent).toBe("Save creates a bug ticket in alpha");
    fireEvent.click(save);
    await waitFor(() => expect(srv.calls.filter((c) => c.method === "POST")).toHaveLength(1));
    expect(srv.calls.find((c) => c.method === "POST")?.body).toMatchObject({ project: "alpha", title: "Countdown wraps" });
  });

  it("a blank title counts as empty; with the project chosen only the title is asked for", async () => {
    const srv = server(LIST);
    open("/review/issues?project=alpha&id=new");
    await screen.findByTestId("issue-editor");
    const title = within(editor()).getByLabelText("Title") as HTMLInputElement;
    fireEvent.change(title, { target: { value: "   " } });
    expect(screen.getByTestId("save-line").textContent).toBe(REQUIRED_LINE);
    fireEvent.click(within(editor()).getByRole("button", { name: "Save" }));
    expect(errorLines()).toEqual([TITLE_REQUIRED]);
    expect(document.activeElement).toBe(title);
    await new Promise((r) => setTimeout(r, 20));
    expect(srv.calls.filter((c) => c.method !== "GET")).toHaveLength(0);
  });

  it("an existing issue's editor has no stars (it saves as it goes, with no Save)", async () => {
    server([issue("ALPH-T9-001")]);
    open("/review/issues?id=ALPH-T9-001");
    await screen.findByTestId("issue-editor");
    expect(within(editor()).queryAllByTestId("required-mark")).toHaveLength(0);
    expect(within(editor()).queryByRole("button", { name: "Save" })).toBeNull();
  });
});

describe("Area says what belongs in it (DASH-D1-060)", () => {
  it("has the hint line and the placeholder on a new issue and an existing one", async () => {
    expect(AREA_HINT).toBe("Optional · the part of the app the problem is in, e.g. Captures, Board, Checklist runner. Used to group and filter issues.");
    expect(AREA_PLACEHOLDER).toBe("e.g. Captures");
    server([issue("ALPH-T9-001", { area: "Board" })]);
    for (const at of ["/review/issues?id=new", "/review/issues?id=ALPH-T9-001"]) {
      open(at);
      const area = within(await screen.findByTestId("issue-editor")).getByLabelText("Area") as HTMLInputElement;
      expect(area.placeholder).toBe("e.g. Captures");
      expect(within(area.closest("label") as HTMLElement).getByText(AREA_HINT)).toBeTruthy();
      cleanup();
    }
  });
});

/**
 * A drag event on the window carrying one file from outside the browser, as the capture tests' own.
 * `during`: the shape a browser gives while dragging, the type on dataTransfer.items and no files yet.
 */
function fileDrag(type: "dragenter" | "dragleave" | "drop", name = "shot.png", opts: { mime?: string; during?: boolean } = {}) {
  const mime = opts.mime ?? "image/png";
  const ev = new Event(type, { bubbles: true, cancelable: true });
  const files = opts.during ? [] : [new File([new Uint8Array([0x89, 0x50, 0x4e, 0x47])], name, { type: mime })];
  Object.defineProperty(ev, "dataTransfer", { value: { types: ["Files"], files, items: [{ kind: "file", type: mime }] } });
  act(() => { window.dispatchEvent(ev); });
  return ev;
}

describe("a screenshot dropped on the page with an issue open (DASH-D1-057)", () => {
  const capturePosts = (srv: Server) => srv.calls.filter((c) => c.method === "POST" && c.path === "/api/captures");

  it("shows the Screenshot area as the drop target while files are dragged, then attaches the drop to the open issue", async () => {
    const srv = server([issue("ALPH-T9-001")]);
    open("/review/issues?id=ALPH-T9-001");
    const editor = await screen.findByTestId("issue-editor");
    expect(screen.queryByTestId("drop-target")).toBeNull();
    fileDrag("dragenter");
    expect(within(editor).getByTestId("drop-target").textContent).toBe("Drop to attach to ALPH-T9-001");
    // moving onto a child (enter before leave) keeps it; leaving the window takes it away
    fileDrag("dragenter");
    fileDrag("dragleave");
    expect(screen.getByTestId("drop-target")).toBeTruthy();
    fileDrag("dragleave");
    expect(screen.queryByTestId("drop-target")).toBeNull();
    fileDrag("dragenter");
    expect(fileDrag("drop", "dropped.png").defaultPrevented).toBe(true);
    expect(screen.queryByTestId("drop-target")).toBeNull();
    await waitFor(() => expect(patches(srv)).toHaveLength(1));
    expect(capturePosts(srv)).toHaveLength(1);
    const made = srv.captures[0] as Capture;
    expect(made.name).toBe("dropped.png");
    expect(patches(srv)[0]?.body).toEqual({ capture: made.id, pins: [] });
    expect(await screen.findByText("dropped.png attached to ALPH-T9-001")).toBeTruthy();
    expect(screen.queryByText("dropped.png captured")).toBeNull();
    expect((within(editor).getByLabelText("Screenshot") as HTMLSelectElement).value).toBe(made.id);
    expect(within(editor).queryByTestId("no-screenshot")).toBeNull();
  });

  it("on the new issue form the drop goes into the draft's screenshot, with no missing flash and nothing else sent", async () => {
    const srv = server([]);
    open("/review/issues?id=new");
    const editor = await screen.findByTestId("issue-editor");
    fileDrag("dragenter");
    expect(within(editor).getByTestId("drop-target").textContent).toBe("Drop to attach to the new issue");
    const flashes = await everShown("screenshot-missing", async () => {
      fileDrag("drop", "fresh.png");
      expect(await screen.findByText("fresh.png attached to the new issue")).toBeTruthy();
    });
    expect(flashes).toEqual([]);
    const made = srv.captures[0] as Capture;
    expect((within(editor).getByLabelText("Screenshot") as HTMLSelectElement).value).toBe(made.id);
    expect(JSON.parse(window.localStorage.getItem(DRAFT_KEY) ?? "{}")).toMatchObject({ capture: made.id, pins: [] });
    expect(srv.calls.filter((c) => c.method !== "GET").map((c) => c.method + " " + c.path)).toEqual(["POST /api/captures"]);
    expect(screen.queryByText("fresh.png captured")).toBeNull();
  });

  it("a refused attach says why as a danger toast, keeps the issue's screenshot, and the image stays in Captures", async () => {
    const srv = server([issue("ALPH-T9-001")]);
    srv.write = (method) => (method === "PATCH" ? json({ error: "capture is attached to ALPH-T9-002" }, 409) : undefined);
    open("/review/issues?id=ALPH-T9-001");
    const editor = await screen.findByTestId("issue-editor");
    fileDrag("drop", "held.png");
    const toast = await screen.findByText("held.png is not attached to ALPH-T9-001: capture is attached to ALPH-T9-002. It is in Captures.");
    expect(toast.closest(".spx-toast")?.querySelector(".spx-toast__dot")?.getAttribute("style")).toContain("rgb(232, 106, 84)");   // the danger dot
    expect(srv.captures.map((c) => c.name)).toEqual(["held.png"]);
    await waitFor(() => expect((within(editor).getByLabelText("Screenshot") as HTMLSelectElement).value).toBe(""));
  });

  it("a drop on an issue with a screenshot and pins asks first; Replace swaps it and drops the pins", async () => {
    const srv = server([issue("ALPH-T9-001", { capture: "c000000000001", capture_path: "/d/c1.png", pins: [{ x: 10, y: 10, note: "a" }, { x: 20, y: 20, note: "b" }] })],
      [cap("c000000000001", "old.png", "ALPH-T9-001")]);
    open("/review/issues?id=ALPH-T9-001");
    const editor = await screen.findByTestId("issue-editor");
    await waitFor(() => expect(within(editor).getAllByTestId("pin-row")).toHaveLength(2));
    fileDrag("drop", "new.png");
    const dialog = await screen.findByRole("dialog", { name: REPLACE_SHOT_TITLE });
    expect(within(dialog).getByTestId("replace-shot-line").textContent).toBe("Replace old.png? Its 2 pins are removed.");
    await new Promise((r) => setTimeout(r, 400));
    expect(patches(srv)).toHaveLength(0);   // nothing is sent while it asks
    expect((within(editor).getByLabelText("Screenshot") as HTMLSelectElement).value).toBe("c000000000001");
    const made = srv.captures.find((c) => c.name === "new.png") as Capture;
    fireEvent.click(within(dialog).getByRole("button", { name: "Replace" }));
    expect(screen.queryByRole("dialog", { name: REPLACE_SHOT_TITLE })).toBeNull();
    await waitFor(() => expect(patches(srv)).toHaveLength(1));
    expect(patches(srv)[0]?.body).toEqual({ capture: made.id, pins: [] });
    expect(await screen.findByText("new.png attached to ALPH-T9-001")).toBeTruthy();
    expect((within(editor).getByLabelText("Screenshot") as HTMLSelectElement).value).toBe(made.id);
    expect(within(editor).queryAllByTestId("pin-row")).toHaveLength(0);
  });

  it("Cancel keeps the screenshot and its pins, sends nothing, and the dropped image stays in Captures unassigned", async () => {
    const srv = server([issue("ALPH-T9-001", { capture: "c000000000001", capture_path: "/d/c1.png" })], [cap("c000000000001", "old.png", "ALPH-T9-001")]);
    open("/review/issues?id=ALPH-T9-001");
    const editor = await screen.findByTestId("issue-editor");
    await waitFor(() => expect(within(editor).getByLabelText("Screenshot").textContent).toContain("old.png"));
    fileDrag("drop", "new.png");
    const dialog = await screen.findByRole("dialog", { name: REPLACE_SHOT_TITLE });
    expect(within(dialog).getByTestId("replace-shot-line").textContent).toBe("Replace old.png?");
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog", { name: REPLACE_SHOT_TITLE })).toBeNull();
    expect(await screen.findByText("new.png kept in Captures")).toBeTruthy();
    await new Promise((r) => setTimeout(r, 400));
    expect(patches(srv)).toHaveLength(0);
    expect((within(editor).getByLabelText("Screenshot") as HTMLSelectElement).value).toBe("c000000000001");
    expect(srv.captures.find((c) => c.name === "new.png")?.issue).toBeNull();
    expect(screen.queryByText("new.png attached to ALPH-T9-001")).toBeNull();
  });

  it("the new issue form asks too when its draft has a screenshot, and Cancel keeps the draft's", async () => {
    window.localStorage.setItem(DRAFT_KEY, JSON.stringify({ project: "alpha", title: "", severity: "minor", area: "", expected: "", actual: "",
      repro: [], capture: "c000000000001", pins: [{ x: 5, y: 5, note: "here" }], docs: [] }));
    const srv = server([], [cap("c000000000001", "draft.png")]);
    open("/review/issues?id=new");
    await screen.findByTestId("issue-editor");
    fileDrag("drop", "new.png");
    const dialog = await screen.findByRole("dialog", { name: REPLACE_SHOT_TITLE });
    expect(within(dialog).getByTestId("replace-shot-line").textContent).toBe("Replace draft.png? Its 1 pin is removed.");
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(await screen.findByText("new.png kept in Captures")).toBeTruthy();
    expect(JSON.parse(window.localStorage.getItem(DRAFT_KEY) ?? "{}")).toMatchObject({ capture: "c000000000001", pins: [{ x: 5, y: 5, note: "here" }] });
    expect(srv.calls.filter((c) => c.method !== "GET").map((c) => c.method + " " + c.path)).toEqual(["POST /api/captures"]);
  });

  it("while an image is dragged the whole issue pane shows a thin edge, gone on drag leave and on drop; the Screenshot box keeps its line", async () => {
    server([issue("ALPH-T9-001")]);
    open("/review/issues?id=ALPH-T9-001");
    await screen.findByTestId("issue-editor");
    const pane = screen.getByTestId("issue-pane");
    expect(pane.hasAttribute("data-drop")).toBe(false);
    expect(pane.style.outline).toBe("");
    fileDrag("dragenter", "", { during: true });
    expect(pane.hasAttribute("data-drop")).toBe(true);
    expect(pane.style.outline).toBe("2px solid var(--focus-ring)");
    expect(pane.style.outlineOffset).toBe("-2px");
    expect(screen.getByTestId("drop-target").textContent).toBe("Drop to attach to ALPH-T9-001");
    fileDrag("dragleave", "", { during: true });
    expect(pane.hasAttribute("data-drop")).toBe(false);
    expect(pane.style.outline).toBe("");
    fileDrag("dragenter", "", { during: true });
    expect(pane.hasAttribute("data-drop")).toBe(true);
    fileDrag("drop", "shot.png");
    expect(pane.hasAttribute("data-drop")).toBe(false);
    expect(pane.style.outline).toBe("");
    // a drag of other files shows no edge, and nor does a drag with no issue open
    fileDrag("dragenter", "", { during: true, mime: "application/pdf" });
    expect(pane.hasAttribute("data-drop")).toBe(false);
    fileDrag("dragleave", "", { during: true, mime: "application/pdf" });
    cleanup();
    server(LIST);
    open("/review/issues");
    await screen.findByTestId("issue-row-ALPH-T9-001");
    fileDrag("dragenter", "", { during: true });
    expect(screen.getByTestId("issue-pane").hasAttribute("data-drop")).toBe(false);
  });

  it("lights up for an image while it is dragged (its type on dataTransfer.items), never for other files, which upload as before", async () => {
    const srv = server([issue("ALPH-T9-001")]);
    open("/review/issues?id=ALPH-T9-001");
    await screen.findByTestId("issue-editor");
    fileDrag("dragenter", "", { during: true });
    expect(screen.getByTestId("drop-target")).toBeTruthy();
    fileDrag("dragleave", "", { during: true });
    expect(screen.queryByTestId("drop-target")).toBeNull();
    fileDrag("dragenter", "", { during: true, mime: "application/pdf" });
    expect(screen.queryByTestId("drop-target")).toBeNull();
    expect(fileDrag("drop", "notes.pdf", { mime: "application/pdf" }).defaultPrevented).toBe(true);
    expect(await screen.findByText("notes.pdf captured")).toBeTruthy();   // the stub stores it; the real server answers 415, toasted as before
    await new Promise((r) => setTimeout(r, 400));
    expect(patches(srv)).toHaveLength(0);
  });

  it("a second drop while Replace is asked says once (StrictMode too) that the first is kept in Captures, and asks about the second", async () => {
    server([issue("ALPH-T9-001", { capture: "c000000000001", capture_path: "/d/c1.png" })], [cap("c000000000001", "old.png", "ALPH-T9-001")]);
    window.history.replaceState(null, "", "/review/issues?id=ALPH-T9-001");
    render(<React.StrictMode><App /></React.StrictMode>);
    await screen.findByTestId("issue-editor");
    fileDrag("drop", "first.png");
    await screen.findByRole("dialog", { name: REPLACE_SHOT_TITLE });
    fileDrag("drop", "second.png");
    expect(await screen.findByText("first.png kept in Captures")).toBeTruthy();
    await new Promise((r) => setTimeout(r, 50));
    expect(screen.getAllByText("first.png kept in Captures")).toHaveLength(1);
    expect(screen.getAllByRole("dialog", { name: REPLACE_SHOT_TITLE })).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: "Replace" }));
    expect(await screen.findByText("second.png attached to ALPH-T9-001")).toBeTruthy();
  });

  it("with no issue open a drop is uploaded and toasted as captured, as before, and no drop target shows", async () => {
    const srv = server(LIST);
    open("/review/issues");
    await screen.findByTestId("issue-row-ALPH-T9-001");
    fileDrag("dragenter");
    expect(screen.queryByTestId("drop-target")).toBeNull();
    fileDrag("drop", "loose.png");
    expect(await screen.findByText("loose.png captured")).toBeTruthy();
    expect(capturePosts(srv)).toHaveLength(1);
    expect(patches(srv)).toHaveLength(0);
  });

  it("a drag that started in the page is not an upload and shows no drop target", async () => {
    const srv = server([issue("ALPH-T9-001")]);
    open("/review/issues?id=ALPH-T9-001");
    await screen.findByTestId("issue-editor");
    act(() => { window.dispatchEvent(new Event("dragstart", { bubbles: true })); });
    fileDrag("dragenter");
    expect(screen.queryByTestId("drop-target")).toBeNull();
    expect(fileDrag("drop").defaultPrevented).toBe(false);
    await new Promise((r) => setTimeout(r, 20));
    expect(capturePosts(srv)).toHaveLength(0);
    expect(patches(srv)).toHaveLength(0);
  });
});

describe("the issue list beside a narrow editor (DASH-D1-058)", () => {
  it("below 1100px with an issue open, a compact list of the filtered issues stands beside the editor, the open one highlighted", async () => {
    setWidth(960);
    server(LIST);
    open("/review/issues?status=open,blocked&id=ALPH-T9-001");
    const compact = await screen.findByTestId("issue-list-compact");
    await within(compact).findByTestId("issue-row-ALPH-T9-001");
    expect(screen.queryByTestId("issue-list")).toBeNull();
    expect(rowIds()).toEqual(["ALPH-T9-002", "ALPH-T9-001"]);   // newest reported first, SIMP-T9-003 filtered out
    const row = screen.getByTestId("issue-row-ALPH-T9-001");
    expect(row.hasAttribute("data-compact")).toBe(true);
    expect(row.getAttribute("aria-current")).toBe("true");
    expect(within(row).getByText("Title of ALPH-T9-001")).toBeTruthy();
    expect(within(row).getByText("Open")).toBeTruthy();
    expect(within(row).getByTestId("compact-title").style.textOverflow).toBe("ellipsis");
    expect(screen.getByTestId("issue-row-ALPH-T9-002").getAttribute("aria-current")).toBeNull();
    expect((compact.parentElement as HTMLElement).style.gridTemplateColumns).toBe("260px minmax(0,1fr)");
    // a click opens another issue, as the full list's
    fireEvent.click(screen.getByTestId("issue-row-ALPH-T9-002"));
    expect(query().get("id")).toBe("ALPH-T9-002");
    expect(query().get("status")).toBe("open,blocked");
    expect(await within(screen.getByTestId("issue-editor")).findByText("ALPH-T9-002 · alpha")).toBeTruthy();
    expect(screen.getByTestId("issue-row-ALPH-T9-002").getAttribute("aria-current")).toBe("true");
  });

  it("stands beside the new issue form too", async () => {
    setWidth(960);
    server(LIST);
    open("/review/issues?id=new");
    const compact = await screen.findByTestId("issue-list-compact");
    await waitFor(() => expect(within(compact).getAllByTestId(/^issue-row-/)).toHaveLength(3));
  });

  it("Hide gives the editor the width and is remembered in this browser; Show brings it back", async () => {
    setWidth(960);
    server(LIST);
    open("/review/issues?id=ALPH-T9-001");
    await screen.findByTestId("issue-list-compact");
    fireEvent.click(screen.getByRole("button", { name: "Hide the issue list" }));
    expect(screen.queryByTestId("issue-list-compact")).toBeNull();
    const rail = screen.getByTestId("issue-list-rail");
    expect((rail.parentElement as HTMLElement).style.gridTemplateColumns).toBe("40px minmax(0,1fr)");
    expect(window.localStorage.getItem(COMPACT_LIST_KEY)).toBe("hidden");
    cleanup();
    open("/review/issues?id=ALPH-T9-001");
    await screen.findByTestId("issue-editor");
    expect(screen.getByTestId("issue-list-rail")).toBeTruthy();
    expect(screen.queryByTestId("issue-list-compact")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Show the issue list" }));
    expect(screen.getByTestId("issue-list-compact")).toBeTruthy();
    expect(window.localStorage.getItem(COMPACT_LIST_KEY)).toBe("shown");
  });

  it("the stacked list keeps its place: scrolled, an issue opened (the list leaves the page) and closed, it comes back where it was (R-D17)", async () => {
    setWidth(960);
    server(LIST);
    open("/review/issues");
    await screen.findByTestId("issue-row-ALPH-T9-001");
    screen.getByTestId("issue-list").scrollTop = 150;
    fireEvent.click(screen.getByTestId("issue-row-ALPH-T9-001"));
    await screen.findByTestId("issue-list-compact");
    expect(screen.queryByTestId("issue-list")).toBeNull();
    await act(async () => { fireEvent.click(within(screen.getByTestId("issue-editor")).getByRole("button", { name: "Close" })); await new Promise((r) => setTimeout(r, 20)); });
    await waitFor(() => expect(query().get("id")).toBeNull());
    const back = await screen.findByTestId("issue-list");
    await waitFor(() => expect(back.scrollTop).toBe(150));
    // and it is remembered again from there: a second round trip keeps the new place
    back.scrollTop = 60;
    fireEvent.click(screen.getByTestId("issue-row-ALPH-T9-002"));
    await screen.findByTestId("issue-list-compact");
    await act(async () => { fireEvent.click(within(screen.getByTestId("issue-editor")).getByRole("button", { name: "Close" })); await new Promise((r) => setTimeout(r, 20)); });
    await waitFor(() => expect(screen.getByTestId("issue-list").scrollTop).toBe(60));
  });

  it("the compact list, first shown after a row is clicked, is remembered: away to another screen and Back, it is where it was", async () => {
    setWidth(960);
    server(LIST);
    open("/review/issues");
    await screen.findByTestId("issue-row-ALPH-T9-001");
    fireEvent.click(screen.getByTestId("issue-row-ALPH-T9-001"));
    const compactRows = () => (screen.getByTestId("issue-list-compact").lastElementChild as HTMLElement);
    await screen.findByTestId("issue-list-compact");
    compactRows().scrollTop = 40;
    await act(async () => { fireEvent.click(screen.getByRole("tab", { name: /Captures/ })); });
    expect(window.location.pathname).toBe("/review/captures");
    await act(async () => { window.history.back(); await new Promise((r) => setTimeout(r, 20)); });
    await waitFor(() => expect(query().get("id")).toBe("ALPH-T9-001"));
    await screen.findByTestId("issue-list-compact");
    await waitFor(() => expect(compactRows().scrollTop).toBe(40));
  });

  it("from 1100px the full list stands beside the editor as before, and below it with no issue open the list stacks above", async () => {
    setWidth(LIST_BESIDE_MIN_WIDTH);
    server(LIST);
    open("/review/issues?id=ALPH-T9-001");
    const list = await screen.findByTestId("issue-list");
    await within(list).findByTestId("issue-row-ALPH-T9-001");
    expect(screen.queryByTestId("issue-list-compact")).toBeNull();
    expect(screen.getByTestId("issue-row-ALPH-T9-001").hasAttribute("data-compact")).toBe(false);
    expect((list.parentElement as HTMLElement).style.gridTemplateColumns).toBe("260px minmax(0,1fr)");
    cleanup();
    setWidth(960);
    open("/review/issues");
    const stacked = await screen.findByTestId("issue-list");
    expect(stacked.style.maxHeight).toBe("220px");
    expect(screen.queryByTestId("issue-list-compact")).toBeNull();
  });
});
