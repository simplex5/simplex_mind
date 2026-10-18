// Two writers of one checklist's marks (DASH-D1-010): runner tabs and Verify's Passes now. The fetch
// stub is a marks file that merges step by step as server/routes/checklist_write.py does (the real
// merge is tested in server/tests/test_checklist_write.py); here the runner's side is under test:
// what it sends, what it adopts from a poll or a save's answer, and what it keeps.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, waitFor, within } from "@testing-library/react";
import { App } from "../App";
import type { ChecklistMarks, StepMark } from "../api/types";
import { navigate } from "../router";
import { passNow } from "../verify/model";
import { MARKS_POLL_MS, SAVE_DELAY_MS, TWIN_TIME, updatedElsewhere } from "./ChecklistRunner";
import { exportReviewed, type Marks, SEEN_LINE } from "./export";
import { stepFingerprints } from "./marks";
import { parseChecklist } from "./parse";

const NAME = "04-2026-10-17_sync-manual-tests.md";
const PATH = `/checklists/alpha/2026-10-17/${NAME}`;
const API = `/api/checklists/alpha/2026-10-17/${NAME}`;
const TEXT = [
  "# Sync - manual tests (DASH-D1-010)",
  "",
  "## A. Steps",
  "",
  "- [ ] **A1. The first step.**",
  "      Pass: it works.",
  "- [ ] **A2. The second step.**",
  "      Pass: it works too.",
  "",
].join("\n");
const SHA = "c".repeat(64);
const FPS = stepFingerprints(TEXT, parseChecklist(TEXT));
const fp = (id: string): string => FPS.get(id) as string;

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

interface Put { body: ChecklistMarks & { merge?: boolean } }

/** The marks file behind the stub: GET fills each step's time from the file's, PUT with merge keeps the newer of each step. */
function marksServer(marks: Record<string, StepMark> | null, savedAt: number | null, over: { twin?: string } = {}) {
  const srv = {
    file: { marks, sha256: SHA, saved_at: savedAt } as ChecklistMarks, puts: [] as Put[], failPuts: false,
    twin: over.twin ?? null as string | null, posts: [] as { text: string; overwrite: boolean }[],
    /** While set, a PUT is held (not applied, not answered) until release() is called. */
    hold: false, held: [] as (() => void)[],
  };
  const read = (): ChecklistMarks => {
    const f = structuredClone(srv.file);
    if (f.marks) for (const m of Object.values(f.marks)) m.saved_at ??= f.saved_at ?? 0;
    return f;
  };
  vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    if (path === "/api/health") return json({ ok: true, version: "0.1.0", brain_root: "/b", brain_found: true });
    if (path === API) return json({ project: "alpha", path_rel: `testing/2026-10-17/${NAME}`, pending: true, sha256: SHA, text: TEXT, reviewed_text: srv.twin });
    if (path === API + "/reviewed" && method === "POST") {
      srv.posts.push(body);
      if (srv.twin !== null && !body.overwrite) return json({ error: "reviewed twin exists", path_rel: "t" }, 409);
      srv.twin = body.text;
      return json({ path_abs: "/p/t_reviewed.md", path_rel: "t", line_for_claude: "reviewed: /p/t_reviewed.md" });
    }
    if (path === API + "/marks" && method === "GET") return json(read());
    if (path === API + "/marks" && method === "PUT") {
      srv.puts.push({ body });
      if (srv.failPuts) return json({ error: "server restarted" }, 500);
      if (srv.hold) await new Promise<void>((r) => srv.held.push(r));
      const cur = read();
      const merged: Record<string, StepMark> = { ...(cur.marks ?? {}) };
      for (const [id, m] of Object.entries(body.marks as Record<string, StepMark>)) {
        const have = merged[id];
        if (!have || (m.saved_at ?? body.saved_at) >= (have.saved_at ?? 0)) merged[id] = m;
      }
      srv.file = { marks: merged, sha256: body.sha256, saved_at: Math.max(body.saved_at, cur.saved_at ?? 0) };
      return json(read());
    }
    if (path === "/api/projects" || path === "/api/captures") return json([]);
    return json({});
  }));
  /** Another window's save of one step, written straight into the file, later than anything in it. */
  const elsewhere = (id: string, m: Omit<StepMark, "fp" | "saved_at">) => {
    const cur = read();
    const at = Math.max(Date.now(), cur.saved_at ?? 0, ...Object.values(cur.marks ?? {}).map((x) => x.saved_at ?? 0)) + 1000;
    srv.file = { ...cur, marks: { ...cur.marks, [id]: { ...m, fp: fp(id), saved_at: at } }, saved_at: Math.max(at, cur.saved_at ?? 0) };
  };
  return { srv, read, elsewhere };
}

type Tab = ReturnType<typeof within>;
const card = (tab: Tab, id: string) => within(tab.getByTestId("step-" + id));
const pressed = (tab: Tab, id: string, label: "Pass" | "Fail") => card(tab, id).getByRole("button", { name: label }).getAttribute("aria-pressed") === "true";
const click = (tab: Tab, id: string, label: "Pass" | "Fail") => fireEvent.click(card(tab, id).getByRole("button", { name: label }));
const tick = async (ms: number) => { await act(async () => { await vi.advanceTimersByTimeAsync(ms); }); };

async function openTab(): Promise<Tab> {
  const { container } = render(<App />);
  const tab = within(container);
  await tab.findByText("Sync - manual tests (DASH-D1-010)");
  return tab;
}

beforeEach(() => {
  window.localStorage.clear();
  window.history.replaceState(null, "", PATH);
  vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"], shouldAdvanceTime: true });
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
  window.localStorage.clear();
});

describe("marks saved elsewhere (DASH-D1-010)", () => {
  it("a tab opened before Passes now keeps the step passed: its next save sends only its own step, and its poll adopts the pass", async () => {
    const { srv, read } = marksServer({ A1: { state: null, seen: "", fp: fp("A1") }, A2: { state: "fail", seen: "it broke", fp: fp("A2"), issue: "ALPH-T9-001" } }, 1000);
    const tab = await openTab();
    expect(pressed(tab, "A2", "Fail")).toBe(true);
    // Verify's Passes now, through the real function, while the tab is open
    await act(async () => { await passNow({ project: "alpha", date: "2026-10-17", name: NAME, step_id: "A2" }); });
    expect(srv.puts[0]?.body.marks).toEqual({ A2: expect.objectContaining({ state: "pass", seen: "it broke", issue: "ALPH-T9-001" }) });
    expect(srv.puts[0]?.body.merge).toBe(true);
    // the tab's next save, of another step
    click(tab, "A1", "Pass");
    await tick(SAVE_DELAY_MS);
    await waitFor(() => expect(srv.puts).toHaveLength(2));
    expect(Object.keys(srv.puts[1]?.body.marks ?? {})).toEqual(["A1"]);
    expect(srv.puts[1]?.body.merge).toBe(true);
    expect(read().marks?.A2?.state).toBe("pass");                              // in the file
    expect(read().marks?.A1?.state).toBe("pass");
    // the save's answer is the whole file: the tab adopts the pass at once, with the quiet toast
    await waitFor(() => expect(pressed(tab, "A2", "Pass")).toBe(true));
    expect(tab.getByText(updatedElsewhere(["A2"]))).toBeTruthy();
    await tick(MARKS_POLL_MS);
    expect(pressed(tab, "A2", "Pass")).toBe(true);                             // and after its next poll
    expect(pressed(tab, "A1", "Pass")).toBe(true);
    // a later save from this tab still leaves A2 passed
    click(tab, "A1", "Fail");
    await tick(SAVE_DELAY_MS);
    await waitFor(() => expect(srv.puts).toHaveLength(3));
    expect(Object.keys(srv.puts[2]?.body.marks ?? {})).toEqual(["A1"]);
    expect(read().marks?.A2?.state).toBe("pass");
  });

  it("a poll adopts a step another window saved, with one quiet toast naming the steps", async () => {
    const { elsewhere } = marksServer({ A1: { state: "fail", seen: "", fp: fp("A1") } }, 1000);
    const tab = await openTab();
    elsewhere("A1", { state: "pass", seen: "" });
    elsewhere("A2", { state: "fail", seen: "from the other tab" });
    await tick(MARKS_POLL_MS);
    await waitFor(() => expect(pressed(tab, "A1", "Pass")).toBe(true));
    expect(pressed(tab, "A2", "Fail")).toBe(true);
    expect((card(tab, "A2").getByLabelText("What you saw") as HTMLTextAreaElement).value).toBe("from the other tab");
    expect(tab.getAllByText(updatedElsewhere(["A1", "A2"]))).toHaveLength(1);
    expect(tab.getByTestId("save-state").textContent).toBe("Saved");             // adopting is not a change of this tab
    await tick(MARKS_POLL_MS);                                                   // nothing new: no second toast (the first is gone by now)
    expect(tab.queryByText(updatedElsewhere(["A1", "A2"]))).toBeNull();
  });

  it("two tabs editing different steps keep both", async () => {
    const { srv, read } = marksServer(null, null);
    const one = await openTab();
    const two = await openTab();
    click(one, "A1", "Pass");
    click(two, "A2", "Fail");
    await tick(SAVE_DELAY_MS);
    await waitFor(() => expect(srv.puts).toHaveLength(2));
    expect(srv.puts.map((p) => Object.keys(p.body.marks ?? {}))).toEqual([["A1"], ["A2"]]);
    expect({ A1: read().marks?.A1?.state, A2: read().marks?.A2?.state }).toEqual({ A1: "pass", A2: "fail" });
    await tick(MARKS_POLL_MS);
    await waitFor(() => expect(pressed(one, "A2", "Fail")).toBe(true));
    expect(pressed(one, "A1", "Pass")).toBe(true);
    expect(pressed(two, "A1", "Pass")).toBe(true);
    expect(pressed(two, "A2", "Fail")).toBe(true);
  });

  it("the same step edited in two tabs keeps the newer change, in the file and in both tabs", async () => {
    const { srv, read } = marksServer(null, null);
    const one = await openTab();
    const two = await openTab();
    click(one, "A1", "Pass");                 // the older change
    click(two, "A1", "Fail");                 // the newer change
    await tick(SAVE_DELAY_MS - 200);
    click(one, "A2", "Pass");                 // tab one's save waits again, so the newer save lands first
    await tick(200);
    await waitFor(() => expect(srv.puts).toHaveLength(1));
    expect(srv.puts[0]?.body.marks?.A1?.state).toBe("fail");
    await tick(SAVE_DELAY_MS);
    await waitFor(() => expect(srv.puts).toHaveLength(2));
    expect(srv.puts[1]?.body.marks?.A1?.state).toBe("pass");              // the older change, sent after it
    expect(read().marks?.A1?.state).toBe("fail");                          // the file keeps the newer
    await waitFor(() => expect(pressed(one, "A1", "Fail")).toBe(true));    // tab one adopts it from its save's answer
    // (no toast asserted here: two Apps in one test page share the record of what "this page" sent,
    // so tab two's value counts as this page's; two real tabs are two pages. The toast for another
    // window's value is asserted in the poll tests, and was seen across real tabs in the browser.)
    await tick(MARKS_POLL_MS);
    await waitFor(() => expect(pressed(two, "A2", "Pass")).toBe(true));
    expect(pressed(two, "A1", "Fail")).toBe(true);
  });

  it("a step whose evidence field is focused, or with a change not yet saved, is not overwritten by a poll", async () => {
    const { srv, elsewhere } = marksServer({ A1: { state: "fail", seen: "mine", fp: fp("A1") } }, 1000);
    const tab = await openTab();
    const field = card(tab, "A1").getByLabelText("What you saw") as HTMLTextAreaElement;
    act(() => { field.focus(); });
    elsewhere("A1", { state: "fail", seen: "theirs" });
    await tick(MARKS_POLL_MS);
    expect(field.value).toBe("mine");
    expect(tab.queryByText(updatedElsewhere(["A1"]))).toBeNull();
    act(() => { field.blur(); });
    await tick(MARKS_POLL_MS);
    await waitFor(() => expect(field.value).toBe("theirs"));
    // an unsaved change (its save failing) keeps the local value through a poll too
    srv.failPuts = true;
    click(tab, "A1", "Pass");
    await tick(SAVE_DELAY_MS);
    await waitFor(() => expect(tab.getByTestId("save-state").textContent).toBe("Not saved"));
    elsewhere("A1", { state: "fail", seen: "theirs again" });
    await tick(MARKS_POLL_MS);
    expect(pressed(tab, "A1", "Pass")).toBe(true);
    // the next save sends it again with the newer step (A2) and the server keeps the newer A1
    srv.failPuts = false;
    click(tab, "A2", "Pass");
    await tick(SAVE_DELAY_MS);
    await waitFor(() => expect(tab.getByTestId("save-state").textContent).toBe("Saved"));
    expect(Object.keys(srv.puts.at(-1)?.body.marks ?? {}).sort()).toEqual(["A1", "A2"]);
    await waitFor(() => expect(pressed(tab, "A1", "Fail")).toBe(true));   // the answer showed the other window's newer A1
  });

  it("a change to a mark adopted from a window whose clock is ahead is still the newer one", async () => {
    const { srv, elsewhere, read } = marksServer(null, null);
    const tab = await openTab();
    elsewhere("A1", { state: "fail", seen: "theirs" });                      // stamped a second ahead of this tab's clock
    await tick(MARKS_POLL_MS);
    await waitFor(() => expect(pressed(tab, "A1", "Fail")).toBe(true));
    const theirs = read().marks?.A1?.saved_at as number;
    expect(theirs).toBeGreaterThan(Date.now());
    click(tab, "A1", "Pass");
    await tick(SAVE_DELAY_MS);
    await waitFor(() => expect(srv.puts).toHaveLength(1));
    expect(srv.puts[0]?.body.marks?.A1?.saved_at).toBeGreaterThan(theirs);
    expect(read().marks?.A1?.state).toBe("pass");
    expect(pressed(tab, "A1", "Pass")).toBe(true);
  });

  it("an old marks file without per-step times reads as its saved_at: polls adopt nothing and nothing is saved", async () => {
    const { srv } = marksServer({ A1: { state: "pass", seen: "", fp: fp("A1") } }, 1000);
    const tab = await openTab();
    await tick(MARKS_POLL_MS);
    await tick(MARKS_POLL_MS);
    expect(pressed(tab, "A1", "Pass")).toBe(true);
    expect(tab.queryByText(/updated from another window/)).toBeNull();
    expect(srv.puts).toHaveLength(0);
  });

  it("a mark saved elsewhere on a step whose text changed is not adopted (R-D10)", async () => {
    const { srv, elsewhere } = marksServer(null, null);
    const tab = await openTab();
    elsewhere("A1", { state: "pass", seen: "" });
    (srv.file.marks as Record<string, StepMark>).A1 = { ...(srv.file.marks?.A1 as StepMark), fp: "another-text" };
    await tick(MARKS_POLL_MS);
    expect(pressed(tab, "A1", "Pass")).toBe(false);
  });

  it("marks read from a returned twin reach the marks file with the first save: a reopen shows them all, and Replace keeps them", async () => {
    const twin = TEXT.replace("- [ ] **A1.", "- [x] **A1.");
    const { srv, read } = marksServer(null, null, { twin });
    const first = render(<App />);
    let tab = within(first.container);
    await tab.findByText("Sync - manual tests (DASH-D1-010)");
    expect(pressed(tab, "A1", "Pass")).toBe(true);
    await tick(MARKS_POLL_MS);
    expect(srv.puts).toHaveLength(0);                                       // nothing is saved on load
    click(tab, "A2", "Fail");
    fireEvent.change(card(tab, "A2").getByLabelText("What you saw"), { target: { value: "typed now" } });
    await tick(SAVE_DELAY_MS);
    await waitFor(() => expect(srv.puts).toHaveLength(1));
    expect(Object.keys(srv.puts[0]?.body.marks ?? {}).sort()).toEqual(["A1", "A2"]);   // the twin's A1 rides with the change
    expect(srv.puts[0]?.body.marks?.A1?.saved_at).toBe(TWIN_TIME);                      // at a time before any real change
    expect({ A1: read().marks?.A1?.state, A2: read().marks?.A2?.state }).toEqual({ A1: "pass", A2: "fail" });
    await waitFor(() => expect(tab.getByTestId("save-state").textContent).toBe("Saved"));
    first.unmount();
    // reopened: the marks file is read now, not the twin, and holds both
    tab = within(render(<App />).container);
    await tab.findByText("Sync - manual tests (DASH-D1-010)");
    expect(pressed(tab, "A1", "Pass")).toBe(true);
    expect(pressed(tab, "A2", "Fail")).toBe(true);
    await act(async () => { fireEvent.click(tab.getByRole("button", { name: "Send back" })); });
    await act(async () => { fireEvent.click(await within(document.body).findByRole("button", { name: "Replace" })); });
    await waitFor(() => expect(srv.posts).toHaveLength(2));
    expect(srv.posts[1]?.overwrite).toBe(true);
    expect(srv.twin).toContain("- [x] **A1.");
    expect(srv.twin).toContain(SEEN_LINE + "\n      ```\n      typed now\n      ```");
  });

  // A returned twin with no marks file yet, open in two windows (I1): the twin's marks are carried by
  // a tab's first save but are no change of that tab's, so another window's real change wins.
  const TWIN = TEXT.replace("- [ ] **A1.", "- [x] **A1.");

  it("two windows on a twin: tab B's change is adopted by tab A, and A's later save and a Replace Send back keep it", async () => {
    const { srv, read } = marksServer(null, null, { twin: TWIN });
    const a = await openTab();
    const b = await openTab();
    expect(pressed(a, "A1", "Pass") && pressed(b, "A1", "Pass")).toBe(true);
    click(b, "A1", "Fail");
    // both tabs share this test's document, and every step now has its box: tab B's label points at
    // tab A's #seen-A1, the first in the document, so B's box is found by its role in B's card
    expect(card(b, "A1").getByText("What you saw")).toBeTruthy();
    fireEvent.change(card(b, "A1").getByRole("textbox"), { target: { value: "B saw this" } });
    await tick(SAVE_DELAY_MS);
    await waitFor(() => expect(srv.puts).toHaveLength(1));
    expect(read().marks?.A1).toMatchObject({ state: "fail", seen: "B saw this" });
    // tab A has made no change: its twin A1 is not held, so its poll takes B's
    await tick(MARKS_POLL_MS);
    await waitFor(() => expect(pressed(a, "A1", "Fail")).toBe(true));
    expect((card(a, "A1").getByLabelText("What you saw") as HTMLTextAreaElement).value).toBe("B saw this");
    // A's later save, of another step, keeps B's A1 in the file
    click(a, "A2", "Pass");
    await tick(SAVE_DELAY_MS);
    await waitFor(() => expect(srv.puts).toHaveLength(2));
    expect(read().marks?.A1).toMatchObject({ state: "fail", seen: "B saw this" });
    expect(read().marks?.A2?.state).toBe("pass");
    // and A's Replace Send back writes B's A1 into the twin
    await act(async () => { fireEvent.click(a.getByRole("button", { name: "Send back" })); });
    await act(async () => { fireEvent.click(await within(document.body).findByRole("button", { name: "Replace" })); });
    await waitFor(() => expect(srv.posts).toHaveLength(2));
    expect(srv.twin).toContain("- [ ] **A1.");
    expect(srv.twin).toContain(SEEN_LINE + "\n      ```\n      B saw this\n      ```");
    expect(srv.twin).toContain("- [x] **A2.");
  });

  it("two windows on a twin: tab A's first save, landing after tab B's change, does not put the twin's value back", async () => {
    const { srv, read } = marksServer(null, null, { twin: TWIN });
    const a = await openTab();
    const b = await openTab();
    click(b, "A1", "Fail");                    // B's change is made first and lands first
    await tick(SAVE_DELAY_MS - 300);
    click(a, "A2", "Pass");                    // A's first save carries the twin's A1 (pass) and lands after
    await tick(300);
    await waitFor(() => expect(srv.puts).toHaveLength(1));
    await tick(SAVE_DELAY_MS);
    await waitFor(() => expect(srv.puts).toHaveLength(2));
    expect(srv.puts[1]?.body.marks?.A1).toMatchObject({ state: "pass", saved_at: TWIN_TIME });
    expect(read().marks?.A1?.state).toBe("fail");                          // B's real change wins
    await waitFor(() => expect(pressed(a, "A1", "Fail")).toBe(true));       // and A takes it from its answer
    expect(pressed(b, "A1", "Fail")).toBe(true);
  });

  it("a value this page saved itself, brought back late by a poll, is adopted quietly; another window's is toasted", async () => {
    const { srv, elsewhere } = marksServer(null, null);
    // storage blocked: no draft, so the reopened runner does not know the change its last save carries
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new Error("blocked"); });
    let tab = within(render(<App />).container);
    await tab.findByText("Sync - manual tests (DASH-D1-010)");
    srv.hold = true;
    click(tab, "A1", "Pass");
    await act(async () => { navigate("/board"); });                       // leaving sends the change; the server is slow
    await waitFor(() => expect(srv.puts).toHaveLength(1));
    srv.hold = false;
    await act(async () => { navigate(PATH); });
    tab = within(document.body);
    await tab.findByText("Sync - manual tests (DASH-D1-010)");
    expect(pressed(tab, "A1", "Pass")).toBe(false);                        // the save has not landed yet
    await act(async () => { srv.held.forEach((r) => r()); });
    await tick(MARKS_POLL_MS);
    await waitFor(() => expect(pressed(tab, "A1", "Pass")).toBe(true));
    expect(tab.queryByText(/updated from another window/)).toBeNull();
    elsewhere("A2", { state: "fail", seen: "" });
    await tick(MARKS_POLL_MS);
    await waitFor(() => expect(pressed(tab, "A2", "Fail")).toBe(true));
    expect(tab.getByText(updatedElsewhere(["A2"]))).toBeTruthy();
  });

  it("the twin is byte-identical with and without per-step times on the marks (R-D6)", () => {
    const doc = parseChecklist(TEXT);
    const marks: Marks = { A1: { state: "pass", seen: "", fp: fp("A1") }, A2: { state: "fail", seen: "it broke", fp: fp("A2") } };
    const timedMarks: Marks = { A1: { ...marks.A1!, saved_at: 1 }, A2: { ...marks.A2!, saved_at: 2, issue: "ALPH-T9-001" } };
    expect(exportReviewed(TEXT, doc, timedMarks)).toBe(exportReviewed(TEXT, doc, marks));
    expect(exportReviewed(TEXT, doc, timedMarks)).not.toContain("saved_at");
  });
});

