import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { App } from "../App";
import { TOKEN_KEY } from "../api";
import type { Capture, Issue, IssueList, IssueProject } from "../api/types";
import { parentOf } from "../shell/back";
import { DICTATION_UNAVAILABLE } from "./ReproSteps";
import { NO_SCREENSHOT, SCREENSHOT_MISSING, statusOptions, TITLE_BLANK, WONT_FIX_LINE } from "./IssueEditor";
import { headerLabel, pruneSaved, withSaved } from "./IssuesScreen";
import { DRAFT_KEY, pinAt, pinCoordinate, removePin, splitDictation } from "./model";

interface Call { method: string; path: string; body: unknown }

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function issue(id: string, over: Partial<Issue> = {}): Issue {
  return {
    id, project: "alpha", title: "Title of " + id, severity: "minor", priority: "medium", status: "open", area: "", expected: "", actual: "",
    repro: [], capture: null, capture_path: null, pins: [], docs: [], pinned_image_path: null,
    created_at: "2026-10-10 10:00:00", updated_at: "2026-10-10 10:00:00", notes: null, ...over,
  };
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
}

let clock = 0;
function tick(): string {
  clock += 1;
  return "2026-10-17 12:00:" + String(clock).padStart(2, "0");
}

/** A fetch stub over `srv`: GET /api/issues answers srv.issues; PATCH applies the body and bumps updated_at; POST creates. */
function stub(srv: Server): void {
  vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const body = init?.body ? JSON.parse(String(init.body)) as Record<string, unknown> : undefined;
    srv.calls.push({ method, path, body });
    if (path === "/api/health") return json({ ok: true, version: "0.1.0", brain_root: "/b", brain_found: true });
    if (path === "/api/issues" && method === "GET") return json({ issues: srv.issues, projects: PROJECTS } satisfies IssueList);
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
      srv.issues = srv.issues.map((i) => (i.id === id ? { ...i, ...(fields as Partial<Issue>), updated_at: tick() } : i));
      return json(srv.issues.find((i) => i.id === id));
    }
    if (path === "/api/captures") return json(srv.captures);
    if (path.endsWith("/image")) return new Response(new Uint8Array([0x89, 0x50, 0x4e, 0x47]), { status: 200, headers: { "Content-Type": "image/png" } });
    if (path === "/api/settings") return json({ watch_folder: "/w", watch_folder_display: "/w", watch_folder_exists: true });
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

beforeEach(() => {
  clock = 0;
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
    await screen.findByTestId("issue-row-ALPH-T9-001");
  });

  it("shows ALL PROJECTS without a project, and <project> · <branch> @ <commit> with one", async () => {
    server(LIST);
    open("/review/issues");
    await screen.findByTestId("issue-row-ALPH-T9-001");
    expect(screen.getByTestId("issues-head").textContent).toBe("All projects");
    fireEvent.click(screen.getByRole("button", { name: "Add Project alpha" }));
    await waitFor(() => expect(screen.getByTestId("issues-head").textContent).toBe("alpha · feat/pass-panel @ a41c9e2"));
    expect(headerLabel(["simplex_mind"], PROJECTS)).toBe("simplex_mind · develop @ aaa1111");
    expect(headerLabel(["gone"], PROJECTS)).toBe("gone · - @ -");
    // the stats: open issues of the chosen project, no pending checklist, the unassigned captures
    const stats = screen.getByTestId("issues-stats").textContent;
    expect(stats).toContain("Open issues1");
    expect(stats).toContain("Checklist-");
  });

  it("has tabs Issues, Checklist and Captures with counts, and Docs disabled", async () => {
    server(LIST, [cap("c000000000001", "a.png", "ALPH-T9-002"), cap("c000000000002", "b.png")]);
    open("/review/issues");
    await screen.findByTestId("issue-row-ALPH-T9-001");
    const tabs = screen.getAllByRole("tab");
    expect(tabs.map((t) => t.textContent)).toEqual(["Issues3", "Checklist0", "Captures2", "Docs"]);
    expect((tabs[3] as HTMLButtonElement).disabled).toBe(true);
    await waitFor(() => expect(screen.getByTestId("issues-stats").textContent).toContain("Inbox1new"));
    fireEvent.click(tabs[2] as HTMLElement);
    expect(window.location.pathname).toBe("/review/captures");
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
    fireEvent.click(screen.getByTestId("new-issue-row"));
    expect(query().get("id")).toBe("new");
    const save = screen.getByRole("button", { name: "Save" }) as HTMLButtonElement;
    expect(save.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Title"), { target: { value: "Countdown wraps" } });
    expect(save.disabled).toBe(true);   // no project yet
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
