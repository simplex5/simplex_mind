// The runner's step filter (DASH-D1-023) and its Open .md and Preview reviewed.md actions (DASH-D1-036).
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { App } from "../App";
import { exportReviewed, type Marks } from "./export";
import { ADD_FINDING, NO_TICKET_LINE } from "./finding";
import { LOCAL_SEND_TITLE, KNOWN_LINE } from "./local";
import { marksFromReviewed, stepFingerprints } from "./marks";
import { parseChecklist } from "./parse";
import { PREVIEW_RAW } from "./preview";
import { STEP_FILTER, stepRows } from "./stepFilter";
import { STEP_KEY } from "./ChecklistRunner";
import { INDEX_GAP_PX, JUMP_GAP_PX, markCounts, OPEN_MD, PREVIEW_MD, reviewedName } from "./view";

const NAME = "05-2026-10-17_toolbar-manual-tests.md";
const PATH = `/checklists/alpha/2026-10-17/${NAME}`;
const API = `/api/checklists/alpha/2026-10-17/${NAME}`;
const TEXT = [
  "# Toolbar - manual tests (DASH-D1-023)",
  "",
  "**Verified against:** abc1234",
  "",
  "## Prerequisites",
  "",
  "- [ ] `git branch --show-current` prints `develop`.",
  "",
  "## A. Steps",
  "",
  "A note before the steps.",
  "",
  "- [ ] **A1. The first step.**",
  "      Pass: it works.",
  "- [ ] **A2. The second step.**",
  "      Pass: it works too.",
  "",
  "## B. More",
  "",
  "- [ ] **B1. The last step.**",
  "      Pass: done.",
  "",
  "## Known limits",
  "",
  "- Nothing is covered past B1.",
  "",
].join("\n");
const SHA = "b".repeat(64);
const FPS = stepFingerprints(TEXT, parseChecklist(TEXT));
const fp = (id: string): string => FPS.get(id) as string;
/** A1 passed, A2 failed with evidence; PRE1 and B1 unmarked. */
const SAVED: Marks = { A1: { state: "pass", seen: "", fp: fp("A1") }, A2: { state: "fail", seen: "it broke", fp: fp("A2") } };

interface Call { method: string; path: string; body: unknown }

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function stubFetch(answer: (method: string, path: string, body: unknown) => unknown): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ method, path, body });
    if (path === "/api/health") return json({ ok: true, version: "0.1.0", brain_root: "/b", brain_found: true });
    if (path === "/api/projects") return json([]);
    const got = await answer(method, path, body);
    return got instanceof Response ? got : json(got);
  }));
  return calls;
}

function file(over: Record<string, unknown> = {}) {
  return { project: "alpha", path_rel: `testing/2026-10-17/${NAME}`, pending: true, sha256: SHA, text: TEXT, reviewed_text: null, ...over };
}

/** The runner over TEXT with SAVED as the server's marks; POST /reviewed answers written. */
function stubRunner(extra: (method: string, path: string) => unknown = () => json({ error: "not found" }, 404)): Call[] {
  return stubFetch((method, path, body) => {
    if (method === "GET" && path === API) return file();
    if (method === "GET" && path === API + "/marks") return { marks: SAVED, sha256: SHA, saved_at: 1 };
    if (method === "PUT" && path === API + "/marks") return body;
    if (method === "POST" && path === API + "/reviewed") return { path_abs: "/p/r_reviewed.md", path_rel: "testing/r_reviewed.md", line_for_claude: "reviewed: /p/r_reviewed.md" };
    return extra(method, path);
  });
}

const step = (id: string) => screen.getByTestId("step-" + id);
const shownSteps = () => screen.queryAllByTestId(/^step-/).map((e) => (e.getAttribute("data-testid") as string).slice(5));
const toggle = (id: string, label: "Pass" | "Fail") => within(step(id)).getByRole("button", { name: label });
const filterRow = () => screen.getByTestId("filter-steps");
const chipTexts = () => [...filterRow().querySelectorAll("[data-testid='filter-all-steps'], .spx-tag, button[aria-label^='Add']")].map((e) => (e.textContent as string).replace(/×$/, ""));
const setWidth = (w: number) => Object.defineProperty(window, "innerWidth", { configurable: true, writable: true, value: w });

/** Every Blob handed to URL.createObjectURL (Download), in order. */
let blobs: Blob[] = [];
beforeEach(() => {
  window.localStorage.clear();
  blobs = [];
  URL.createObjectURL = vi.fn((b: Blob) => { blobs.push(b); return "blob:x" + blobs.length; });
  URL.revokeObjectURL = vi.fn();
  HTMLAnchorElement.prototype.click = vi.fn();
  setWidth(1024);
});
afterEach(() => {
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
  window.localStorage.clear();
  setWidth(1024);
});

async function openRunner(search = ""): Promise<void> {
  window.history.replaceState(null, "", PATH + search);
  render(<App />);
  await screen.findByText("Toolbar - manual tests (DASH-D1-023)");
}

describe("step filter (DASH-D1-023)", () => {
  it("stepRows reads every step's mark, none when unmarked; the variable is one group under ?steps=", () => {
    expect(stepRows(parseChecklist(TEXT), SAVED)).toEqual([
      { id: "PRE1", state: "none" }, { id: "A1", state: "pass" }, { id: "A2", state: "fail" }, { id: "B1", state: "none" },
    ]);
    expect(STEP_FILTER.key).toBe("steps");
    expect(STEP_FILTER.values.map((v) => v.label)).toEqual(["Unmarked", "Failed", "Passed"]);
  });

  it("shows All, Unmarked, Failed, Passed with counts in the toolbar, in the hand-off's order of actions", async () => {
    stubRunner();
    await openRunner();
    const bar = screen.getByTestId("runner-toolbar");
    expect(within(bar).getAllByRole("button").map((b) => b.textContent).filter((t) => !/^\+|·/.test(t ?? ""))).toEqual([OPEN_MD, PREVIEW_MD, "Download", "Send back"]);
    expect(within(bar).getByText("2 of 4 marked · 1 failed")).toBeTruthy();
    expect(chipTexts()).toEqual(["All · 4", "+ Unmarked · 2", "+ Failed · 1", "+ Passed · 1"]);
    expect(screen.getByTestId("filter-all-steps").hasAttribute("data-chosen")).toBe(true);
    expect(shownSteps()).toEqual(["PRE1", "A1", "A2", "B1"]);
  });

  it("Failed writes ?steps=fail; the steps, the index and the sections follow; the marks, the meter and the saves do not", async () => {
    setWidth(1300);
    const calls = stubRunner();
    await openRunner();
    const nav = screen.getByRole("navigation", { name: "Steps" });
    expect(within(nav).getAllByRole("button").map((b) => b.textContent?.slice(0, 4))).toEqual(["PRE1", "A1Th", "A2Th", "B1Th"]);

    fireEvent.click(screen.getByRole("button", { name: "Add Steps Failed" }));
    expect(window.location.search).toBe("?steps=fail");
    expect(shownSteps()).toEqual(["A2"]);
    expect(within(nav).getAllByRole("button").map((b) => b.textContent?.slice(0, 2))).toEqual(["A2"]);
    // a section with no matching step collapses to its title, in the page and in the index
    const sections = [0, 1, 2, 3].map((i) => screen.getByTestId("section-" + i));
    expect(sections.map((s) => s.hasAttribute("data-collapsed"))).toEqual([true, false, true, false]);
    expect(sections[0]?.textContent).toBe("Prerequisites");
    expect(sections[2]?.textContent).toBe("B. More");
    expect(within(sections[1] as HTMLElement).getByText("A note before the steps.")).toBeTruthy();
    expect(within(sections[3] as HTMLElement).getByText("Nothing is covered past B1.")).toBeTruthy();   // no steps: shown whole
    expect(screen.getByTestId("index-section-0").textContent).toBe("Prerequisites");
    expect(screen.getByText("2 of 4 marked · 1 failed")).toBeTruthy();
    expect(screen.getByTestId("filter-all-steps").hasAttribute("data-chosen")).toBe(false);

    fireEvent.click(screen.getByRole("button", { name: "Add Steps Unmarked" }));
    expect(window.location.search).toBe("?steps=none,fail");
    expect(shownSteps()).toEqual(["PRE1", "A2", "B1"]);

    fireEvent.click(screen.getByRole("button", { name: "Show Steps All" }));
    expect(window.location.search).toBe("");
    expect(shownSteps()).toEqual(["PRE1", "A1", "A2", "B1"]);
    expect(toggle("A1", "Pass").getAttribute("aria-pressed")).toBe("true");
    expect(toggle("A2", "Fail").getAttribute("aria-pressed")).toBe("true");
    expect((within(step("A2")).getByLabelText("What you saw") as HTMLTextAreaElement).value).toBe("it broke");
    await new Promise((r) => setTimeout(r, 700));   // past SAVE_DELAY_MS: filtering saved nothing
    expect(calls.filter((c) => c.method !== "GET")).toEqual([]);
  });

  it("a kept step does not come back when an earlier chip set is chosen again (review round 1, finding 1)", async () => {
    setWidth(1300);
    stubRunner();
    await openRunner("?steps=fail");
    expect(shownSteps()).toEqual(["A2"]);
    fireEvent.click(toggle("A2", "Fail"));                     // clear A2's Fail: it stays shown while the chips stay
    expect(toggle("A2", "Fail").getAttribute("aria-pressed")).toBe("false");
    expect(shownSteps()).toEqual(["A2"]);
    fireEvent.click(screen.getByRole("button", { name: "Show Steps All" }));
    expect(shownSteps()).toEqual(["PRE1", "A1", "A2", "B1"]);
    fireEvent.click(screen.getByRole("button", { name: "Add Steps Failed" }));
    expect(window.location.search).toBe("?steps=fail");
    expect(shownSteps()).toEqual([]);
    expect(within(screen.getByRole("navigation", { name: "Steps" })).queryAllByRole("button")).toEqual([]);
    // the same through a direct switch between two chip sets: Failed -> Failed + Passed -> Failed
    fireEvent.click(screen.getByRole("button", { name: "Show Steps All" }));
    fireEvent.click(toggle("A1", "Fail"));
    fireEvent.click(screen.getByRole("button", { name: "Add Steps Failed" }));
    expect(shownSteps()).toEqual(["A1"]);
    fireEvent.click(toggle("A1", "Pass"));                     // A1 is kept although it now passes
    expect(shownSteps()).toEqual(["A1"]);
    fireEvent.click(screen.getByRole("button", { name: "Add Steps Passed" }));
    fireEvent.click(within(filterRow()).getByRole("button", { name: "Remove Steps Passed" }));
    expect(window.location.search).toBe("?steps=fail");
    expect(shownSteps()).toEqual([]);
  });

  it("markCounts gives the meter's numbers", () => {
    expect(markCounts(parseChecklist(TEXT), SAVED)).toEqual({ total: 4, marked: 2, failed: 1 });
    expect(markCounts(parseChecklist(TEXT), {})).toEqual({ total: 4, marked: 0, failed: 0 });
  });

  it("the index sticks, and a jump lands, below the toolbar's measured height as it changes (review round 1, finding 2)", async () => {
    setWidth(1300);
    let toolbarH = 140;
    const observers: (() => void)[] = [];
    vi.stubGlobal("ResizeObserver", class { constructor(cb: () => void) { observers.push(cb); } observe() {} disconnect() {} });
    const rect = vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function (this: Element) {
      const h = this.getAttribute("data-testid") === "runner-toolbar" ? toolbarH : 0;
      const top = this.id === "cl-B1" ? 500 : 0;
      return { x: 0, y: top, top, left: 0, right: 0, bottom: top + h, width: 0, height: h, toJSON: () => ({}) } as DOMRect;
    });
    const scrollTo = vi.fn();
    const had = Object.getOwnPropertyDescriptor(HTMLElement.prototype, "scrollTo");
    Object.defineProperty(HTMLElement.prototype, "scrollTo", { configurable: true, writable: true, value: scrollTo });
    try {
      stubRunner();
      await openRunner();
      const nav = screen.getByRole("navigation", { name: "Steps" });
      expect(nav.style.top).toBe(140 + INDEX_GAP_PX + "px");
      toolbarH = 180;                                           // the chip row wrapped to another line
      act(() => observers.forEach((cb) => cb()));
      expect(nav.style.top).toBe(180 + INDEX_GAP_PX + "px");
      fireEvent.click(within(nav).getAllByRole("button")[3] as HTMLElement);   // B1
      expect(scrollTo).toHaveBeenLastCalledWith({ top: 500 - 180 - JUMP_GAP_PX, behavior: "smooth" });
    } finally {
      rect.mockRestore();
      if (had) Object.defineProperty(HTMLElement.prototype, "scrollTo", had);
      else delete (HTMLElement.prototype as { scrollTo?: unknown }).scrollTo;
    }
  });

  it("a reload with ?steps=fail,pass in the address opens filtered", async () => {
    stubRunner();
    await openRunner("?steps=fail,pass");
    expect(shownSteps()).toEqual(["A1", "A2"]);
    expect(chipTexts()).toEqual(["All · 4", "Unmarked · 2", "Failed · 1", "Passed · 1"].map((t, i) => (i === 1 ? "+ " + t : t)));
  });

  it("a step marked under the filter stays on the page until the chips change; the counts follow at once", async () => {
    stubRunner();
    await openRunner("?steps=none");
    expect(shownSteps()).toEqual(["PRE1", "B1"]);
    fireEvent.click(toggle("B1", "Fail"));
    fireEvent.change(within(step("B1")).getByLabelText("What you saw"), { target: { value: "B1 broke" } });
    expect(shownSteps()).toEqual(["PRE1", "B1"]);
    expect(chipTexts()).toEqual(["All · 4", "Unmarked · 1", "+ Failed · 2", "+ Passed · 1"]);
    fireEvent.click(screen.getByRole("button", { name: "Add Steps Passed" }));
    expect(shownSteps()).toEqual(["PRE1", "A1"]);
  });

  it("the twin is byte-identical with and without a filter: Download and Send back", async () => {
    const calls = stubRunner();
    await openRunner();
    const want = exportReviewed(TEXT, parseChecklist(TEXT), SAVED);
    fireEvent.click(screen.getByRole("button", { name: "Download" }));
    fireEvent.click(screen.getByRole("button", { name: "Add Steps Passed" }));
    expect(shownSteps()).toEqual(["A1"]);
    fireEvent.click(screen.getByRole("button", { name: "Download" }));
    const [plain, filtered] = await Promise.all(blobs.map((b) => b.text()));
    expect(plain).toBe(want);
    expect(filtered).toBe(want);
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Send back" })); });
    await screen.findByText("reviewed: /p/r_reviewed.md");
    expect(calls.filter((c) => c.method === "POST").map((c) => (c.body as { text: string }).text)).toEqual([want]);
  });
});

describe("?step= from Review › Verify's Open step (DASH-D1-010)", () => {
  const TOOLBAR_H = 150;
  let scrollTo: ReturnType<typeof vi.fn>;
  let restore: () => void;
  beforeEach(() => {
    const rect = vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function (this: Element) {
      const h = this.getAttribute("data-testid") === "runner-toolbar" ? TOOLBAR_H : 0;
      const top = this.id === "cl-A2" ? 400 : this.id === "cl-B1" ? 700 : 0;
      return { x: 0, y: top, top, left: 0, right: 0, bottom: top + h, width: 0, height: h, toJSON: () => ({}) } as DOMRect;
    });
    scrollTo = vi.fn();
    const had = Object.getOwnPropertyDescriptor(HTMLElement.prototype, "scrollTo");
    Object.defineProperty(HTMLElement.prototype, "scrollTo", { configurable: true, writable: true, value: scrollTo });
    restore = () => {
      rect.mockRestore();
      if (had) Object.defineProperty(HTMLElement.prototype, "scrollTo", had);
      else delete (HTMLElement.prototype as { scrollTo?: unknown }).scrollTo;
    };
  });
  afterEach(() => restore());
  const q = () => new URLSearchParams(window.location.search);

  it("scrolls to the step below the toolbar's measured height once it has rendered, then drops the key", async () => {
    stubRunner();
    await openRunner("?step=B1");
    await waitFor(() => expect(scrollTo).toHaveBeenCalledWith({ top: 700 - TOOLBAR_H - JUMP_GAP_PX, behavior: "smooth" }));
    expect(q().get(STEP_KEY)).toBeNull();
    expect(window.location.pathname).toBe(PATH);
  });

  it("clears a step filter that hides the step, and keeps one that shows it", async () => {
    stubRunner();
    await openRunner("?steps=pass&step=A2");   // A2 failed: Passed hides it
    await waitFor(() => expect(scrollTo).toHaveBeenCalledWith({ top: 400 - TOOLBAR_H - JUMP_GAP_PX, behavior: "smooth" }));
    expect(q().get("steps")).toBeNull();
    expect(q().get(STEP_KEY)).toBeNull();
    expect(shownSteps()).toContain("A2");
    cleanup();
    scrollTo.mockClear();
    await openRunner("?steps=fail&step=A2");
    await waitFor(() => expect(scrollTo).toHaveBeenCalledWith({ top: 400 - TOOLBAR_H - JUMP_GAP_PX, behavior: "smooth" }));
    expect(q().get("steps")).toBe("fail");
    expect(shownSteps()).toEqual(["A2"]);
  });

  it("a step the checklist does not have drops the key and scrolls nowhere", async () => {
    stubRunner();
    await openRunner("?steps=fail&step=Z9");
    await waitFor(() => expect(q().get(STEP_KEY)).toBeNull());
    expect(q().get("steps")).toBe("fail");
    expect(scrollTo).not.toHaveBeenCalled();
  });
});

describe("Preview reviewed.md (DASH-D1-036)", () => {
  it("shows the twin Send back would write, rendered and raw, and writes nothing", async () => {
    const calls = stubRunner();
    await openRunner();
    fireEvent.change(within(step("A2")).getByLabelText("What you saw"), { target: { value: "it broke\nbadly" } });
    const before = calls.length;
    fireEvent.click(screen.getByRole("button", { name: PREVIEW_MD }));
    const dialog = screen.getByRole("dialog", { name: "Preview reviewed.md" });
    expect(within(dialog).getByTestId("twin-name").textContent).toBe("05-2026-10-17_toolbar-manual-tests_reviewed.md");
    // rendered: the runner's own cards, read only, with the marks the twin carries
    expect(within(within(dialog).getByTestId("twin-step-A1")).getByRole("button", { name: "Pass" }).getAttribute("aria-pressed")).toBe("true");
    const a2 = within(dialog).getByTestId("twin-step-A2");
    expect(within(a2).getByRole("button", { name: "Fail" }).getAttribute("aria-pressed")).toBe("true");
    expect((within(a2).getByLabelText("What you saw") as HTMLTextAreaElement).value).toBe("it broke\nbadly");
    expect((within(a2).getByRole("button", { name: "Fail" }) as HTMLButtonElement).disabled).toBe(true);
    expect(dialog.querySelector("[id^='cl-']")).toBeNull();   // the page's steps keep their anchors
    fireEvent.click(within(dialog).getByRole("switch"));
    const raw = within(dialog).getByTestId("twin-raw").textContent as string;
    expect(within(dialog).getByText(PREVIEW_RAW)).toBeTruthy();
    fireEvent.click(within(dialog.querySelector(".spx-dialog__foot") as HTMLElement).getByRole("button", { name: "Close" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(calls.slice(before).filter((c) => c.method !== "GET")).toEqual([]);   // the preview wrote nothing

    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Send back" })); });
    await screen.findByText("reviewed: /p/r_reviewed.md");
    const sent = (calls.find((c) => c.method === "POST")?.body as { text: string }).text;
    expect(raw).toBe(sent);
    expect(marksFromReviewed(sent).A2).toEqual({ state: "fail", seen: "it broke\nbadly" });
  });

  it("is offered on a completed checklist too, from its twin's marks", async () => {
    const twin = TEXT.replace("- [ ] **B1.", "- [x] **B1.");
    stubFetch((_m, path) => (path === API ? file({ pending: false, reviewed_text: twin }) : {}));
    await openRunner();
    fireEvent.click(screen.getByRole("button", { name: PREVIEW_MD }));
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("switch"));
    expect(screen.getByTestId("twin-raw").textContent).toBe(twin);
  });
});

describe("Open .md (DASH-D1-036)", () => {
  const LOCAL_NAME = "07-2026-10-17_local-manual-tests.md";
  const LOCAL = TEXT.replace("Toolbar - manual tests", "Local - manual tests");

  it("names the twin <stem>_reviewed.md, or <name>_reviewed.md without .md, as the server does (review round 1, minor 4)", () => {
    expect(reviewedName("a-manual-tests.md")).toBe("a-manual-tests_reviewed.md");
    expect(reviewedName("A.MD")).toBe("A_reviewed.md");
    expect(reviewedName("notes.txt")).toBe("notes.txt_reviewed.md");
    expect(reviewedName("x_reviewed.md")).toBe("x_reviewed_reviewed.md");
  });

  it("a picked file without .md downloads its twin as <name>_reviewed.md, never under its own name", async () => {
    stubRunner((_m, path) => (path === "/api/checklists" ? [] : json({ error: "not found" }, 404)));
    await openRunner();
    await pick("notes.txt", LOCAL);
    fireEvent.click(screen.getByRole("button", { name: "Download" }));
    const a = vi.mocked(HTMLAnchorElement.prototype.click).mock.contexts[0] as HTMLAnchorElement;
    expect(a.download).toBe("notes.txt_reviewed.md");
  });

  async function pick(name: string, text: string): Promise<void> {
    const input = screen.getByTestId("open-md-input") as HTMLInputElement;
    await act(async () => { fireEvent.change(input, { target: { files: [new File([text], name, { type: "text/markdown" })] } }); });
    await screen.findByTestId("local-file");
  }

  it("runs a picked file in the page: marks are not saved, Send back is disabled, Download gives its twin", async () => {
    const calls = stubRunner((_m, path) => (path === "/api/checklists" ? [] : json({ error: "not found" }, 404)));
    await openRunner("?steps=none");
    await pick(LOCAL_NAME, LOCAL);
    expect(screen.getByText("Local - manual tests (DASH-D1-023)")).toBeTruthy();
    expect(screen.getByTestId("local-file").textContent).toContain("read in this browser, never uploaded");
    expect(shownSteps()).toEqual(["PRE1", "A1", "A2", "B1"]);   // ?steps=none: nothing is marked in a fresh local file
    expect(chipTexts()).toEqual(["All · 4", "Unmarked · 4", "+ Failed · 0", "+ Passed · 0"]);
    fireEvent.click(screen.getByRole("button", { name: "Show Steps All" }));
    const before = calls.length;
    fireEvent.click(toggle("A1", "Pass"));
    fireEvent.click(toggle("B1", "Fail"));
    fireEvent.change(within(step("B1")).getByLabelText("What you saw"), { target: { value: "local evidence" } });
    expect(screen.getByText("2 of 4 marked · 1 failed")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Add Steps Failed" }));
    expect(shownSteps()).toEqual(["B1"]);                      // the filter applies to a local file too
    const send = screen.getByRole("button", { name: "Send back" }) as HTMLButtonElement;
    expect(send.disabled).toBe(true);
    expect(send.title).toBe(LOCAL_SEND_TITLE);
    fireEvent.click(screen.getByRole("button", { name: "Download" }));
    const marks: Marks = { A1: { state: "pass", seen: "" }, B1: { state: "fail", seen: "local evidence" } };
    expect(await (blobs[0] as Blob).text()).toBe(exportReviewed(LOCAL, parseChecklist(LOCAL), marks));
    const a = vi.mocked(HTMLAnchorElement.prototype.click).mock.contexts[0] as HTMLAnchorElement;
    expect(a.download).toBe("07-2026-10-17_local-manual-tests_reviewed.md");
    fireEvent.click(screen.getByRole("button", { name: PREVIEW_MD }));
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("switch"));
    expect(screen.getByTestId("twin-raw").textContent).toBe(exportReviewed(LOCAL, parseChecklist(LOCAL), marks));
    await new Promise((r) => setTimeout(r, 700));   // past SAVE_DELAY_MS
    expect(calls.slice(before)).toEqual([]);                    // no marks PUT, no POST, nothing read
    expect(window.localStorage.length).toBe(0);                 // and no draft

    fireEvent.click(screen.getByRole("dialog").querySelector("[aria-label='Close']") as HTMLElement);
    fireEvent.click(screen.getByRole("button", { name: "Close local file" }));
    expect(screen.queryByTestId("local-file")).toBeNull();
    expect(screen.getByText("Toolbar - manual tests (DASH-D1-023)")).toBeTruthy();
    expect(window.location.search).toBe("?steps=fail");                // the address's filter is the runner's
    fireEvent.click(screen.getByRole("button", { name: "Show Steps All" }));
    expect(toggle("A2", "Fail").getAttribute("aria-pressed")).toBe("true");   // the project checklist's marks as they were
    expect(toggle("B1", "Fail").getAttribute("aria-pressed")).toBe("false");
  });

  it("a failed step of a picked file has Add finding off: the file names no ticket to add it to (DASH-D1-009 F29)", async () => {
    const calls = stubRunner((_m, path) => (path === "/api/checklists" ? [] : json({ error: "not found" }, 404)));
    await openRunner();
    await pick(LOCAL_NAME, LOCAL);
    fireEvent.click(toggle("B1", "Fail"));
    const add = within(step("B1")).getByRole("button", { name: ADD_FINDING }) as HTMLButtonElement;
    expect(add.disabled).toBe(true);
    expect(within(step("B1")).getByTestId("finding-target").textContent).toBe(NO_TICKET_LINE);
    fireEvent.click(add);
    expect(calls.some((c) => c.method === "POST")).toBe(false);
  });

  it("offers the project checklist with the same name and text, and only that one", async () => {
    const OTHER = `/api/checklists/beta/2026-10-17/${NAME}`;
    const GAMMA = `/api/checklists/gamma/2026-10-15/${NAME}`;
    const rows = [
      { project: "alpha", name: NAME, date: "2026-10-17", path_rel: `testing/2026-10-17/${NAME}`, pending: true, ticket_ids: [], round_ticket_ids: [], verified_against: null, commits_since: null, cites_closed: null, reviewed_exists: false, checklists_enabled: true },
      { project: "beta", name: NAME, date: "2026-10-17", path_rel: `testing/2026-10-17/${NAME}`, pending: true, ticket_ids: [], round_ticket_ids: [], verified_against: null, commits_since: null, cites_closed: null, reviewed_exists: false, checklists_enabled: true },
      { project: "gamma", name: NAME, date: "2026-10-15", path_rel: `testing/2026-10-15/completed/${NAME}`, pending: false, ticket_ids: [], round_ticket_ids: [], verified_against: null, commits_since: null, cites_closed: null, reviewed_exists: true, checklists_enabled: true },
      { project: "alpha", name: "other.md", date: "2026-10-17", path_rel: "testing/2026-10-17/other.md", pending: true, ticket_ids: [], round_ticket_ids: [], verified_against: null, commits_since: null, cites_closed: null, reviewed_exists: false, checklists_enabled: true },
    ];
    const calls = stubRunner((_m, path) => {
      if (path === "/api/checklists") return rows;
      if (path === OTHER) return file({ project: "beta", text: TEXT + "changed\n" });
      if (path === GAMMA) return file({ project: "gamma", pending: false, path_rel: rows[2]?.path_rel });
      return json({ error: "not found" }, 404);
    });
    await openRunner();
    await pick(NAME, TEXT);
    await waitFor(() => expect(screen.getAllByTestId("known-checklist")).toHaveLength(2));
    expect(screen.getAllByTestId("known-checklist").map((k) => k.textContent)).toEqual([
      KNOWN_LINE + `alpha · testing/2026-10-17/${NAME}. Open that one to save marks and send it back.`,
      KNOWN_LINE + `gamma · testing/2026-10-15/completed/${NAME}. Open that one to save marks and send it back.`,
    ]);
    expect(calls.some((c) => c.path.includes("other.md"))).toBe(false);   // only same-name rows are read
    // the one this runner already shows: the link closes the local view
    fireEvent.click(within(screen.getAllByTestId("known-checklist")[0] as HTMLElement).getByRole("link"));
    expect(screen.queryByTestId("local-file")).toBeNull();
    expect(window.location.pathname).toBe(PATH);
    // another one: the link opens it
    await pick(NAME, TEXT);
    await waitFor(() => expect(screen.getAllByTestId("known-checklist")).toHaveLength(2));
    fireEvent.click(within(screen.getAllByTestId("known-checklist")[1] as HTMLElement).getByRole("link"));
    expect(window.location.pathname).toBe(`/checklists/gamma/2026-10-15/${NAME}`);
  });

  it("offers no link when the name matches but the text does not", async () => {
    stubRunner((_m, path) => (path === "/api/checklists"
      ? [{ project: "alpha", name: NAME, date: "2026-10-17", path_rel: `testing/2026-10-17/${NAME}`, pending: true, ticket_ids: [], round_ticket_ids: [], verified_against: null, commits_since: null, cites_closed: null, reviewed_exists: false, checklists_enabled: true }]
      : json({ error: "not found" }, 404)));
    await openRunner();
    await pick(NAME, TEXT.replace("\n", "\r\n"));
    await new Promise((r) => setTimeout(r, 50));
    expect(screen.queryByTestId("known-checklist")).toBeNull();
  });
});
