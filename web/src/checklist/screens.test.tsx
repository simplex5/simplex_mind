import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { App } from "../App";
import type { ChecklistSummary } from "../api/types";
import { CHANGED_TEXT, REPLACE_QUESTION, SAVE_DELAY_MS } from "./ChecklistRunner";
import { ADD_FINDING, CHOOSE_TICKET, findingFromStep, NO_TICKET_LINE } from "./finding";
import { issueHref, NO_SHOT } from "./StepCard";
import { CHECKLIST_SORTS, countsAsPending, groupChecklists } from "./ChecklistList";
import { sortItems } from "../screens/sort";
import { EVIDENCE_LINE, exportReviewed, SEEN_LINE } from "./export";
import { stepFingerprints } from "./marks";
import { type ChecklistItem, parseChecklist } from "./parse";

const NAME = "03-2026-10-16_runner-manual-tests.md";
const PATH = `/checklists/alpha/2026-10-16/${NAME}`;
const API = `/api/checklists/alpha/2026-10-16/${NAME}`;
const TEXT = [
  "# Runner - manual tests (DASH-D1-004)",
  "",
  "**Verified against:** abc1234",
  "",
  "## Prerequisites",
  "",
  "- [ ] `git branch --show-current` prints `develop`.",
  "",
  "## A. Steps",
  "",
  "- [ ] **A1. The first step.**",
  "      Pass: it works.",
  "- [ ] **A2. The second step.**",
  "      Pass: it works too.",
  "",
].join("\n");

const SHA = "a".repeat(64);
const FPS = stepFingerprints(TEXT, parseChecklist(TEXT));
const fp = (id: string): string => FPS.get(id) as string;

interface Call { method: string; path: string; body: unknown; init?: RequestInit }

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

/** A fetch stub: `answer(method, path, body)` gives the JSON (or a Response); every call is recorded. */
function stubFetch(answer: (method: string, path: string, body: unknown) => unknown): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ method, path, body, init });
    if (path === "/api/health") return json({ ok: true, version: "0.1.0", brain_root: "/b", brain_found: true });
    if (path === "/api/projects") return json([]);
    const got = await answer(method, path, body);
    return got instanceof Response ? got : json(got);
  }));
  return calls;
}

function file(over: Record<string, unknown> = {}) {
  return { project: "alpha", path_rel: `testing/2026-10-16/${NAME}`, pending: true, sha256: SHA, text: TEXT, reviewed_text: null, ...over };
}

const step = (id: string) => screen.getByTestId("step-" + id);
const toggle = (id: string, label: "Pass" | "Fail") => within(step(id)).getByRole("button", { name: label });

// RTL's cleanup unmounts after this file's afterEach, and an unmount flushes a waiting save (which
// writes a draft); so storage is also cleared before each test.
beforeEach(() => window.localStorage.clear());

afterEach(() => {
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
  window.localStorage.clear();
  setVisibility("visible");
});

/** jsdom's document.visibilityState is read-only; tests set it to fake a tab switch. */
function setVisibility(v: "visible" | "hidden"): void {
  Object.defineProperty(document, "visibilityState", { configurable: true, get: () => v });
}

const DRAFT_KEY = `sm_marks_draft:alpha/2026-10-16/${NAME}`;
/** The marks with any per-step time (DASH-D1-010), for comparing a save's body. */
const timed = (marks: Record<string, object>) => Object.fromEntries(Object.entries(marks).map(([k, m]) => [k, { ...m, saved_at: expect.any(Number) }]));
const draftIn = () => { const raw = window.localStorage.getItem(DRAFT_KEY); return raw ? JSON.parse(raw) : null; };

describe("checklist runner", () => {
  it("marks steps, saves 600 ms after the last change, and sends back after the replace question", async () => {
    let posts = 0;
    const calls = stubFetch((method, path, body) => {
      if (method === "GET" && path === API) return file();
      if (method === "GET" && path === API + "/marks") return { marks: null };
      if (method === "PUT" && path === API + "/marks") return body;
      if (method === "POST" && path === API + "/reviewed") {
        posts += 1;
        if (posts === 1) return json({ error: "reviewed twin exists", path_rel: "testing/x" }, 409);
        return { path_abs: "/p/alpha/testing/2026-10-16/r_reviewed.md", path_rel: "testing/2026-10-16/r_reviewed.md", line_for_claude: "reviewed: /p/alpha/testing/2026-10-16/r_reviewed.md" };
      }
      return json({ error: "not found" }, 404);
    });
    window.history.replaceState(null, "", PATH);
    render(<App />);
    expect(await screen.findByText("Runner - manual tests (DASH-D1-004)")).toBeTruthy();
    expect(screen.getByText("Round 03")).toBeTruthy();
    expect(screen.getByTestId("save-state").textContent).toBe("Saved");

    fireEvent.click(toggle("A1", "Pass"));
    fireEvent.click(toggle("PRE1", "Pass"));
    fireEvent.click(toggle("A2", "Fail"));
    fireEvent.change(within(step("A2")).getByLabelText("What you saw"), { target: { value: "it broke" } });
    expect(toggle("A1", "Pass").getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByText("3 of 3 marked · 1 failed")).toBeTruthy();
    expect(screen.getByTestId("save-state").textContent).toBe("Saving");
    expect(calls.filter((c) => c.method === "PUT")).toHaveLength(0);

    await waitFor(() => expect(screen.getByTestId("save-state").textContent).toBe("Saved"), { timeout: SAVE_DELAY_MS + 1000 });
    const puts = calls.filter((c) => c.method === "PUT");
    expect(puts).toHaveLength(1);       // one save for the four changes
    const marks = { A1: { state: "pass", seen: "", fp: fp("A1") }, PRE1: { state: "pass", seen: "", fp: fp("PRE1") }, A2: { state: "fail", seen: "it broke", fp: fp("A2") } };
    // the steps this tab changed, each with the time of its change, merged on the server (DASH-D1-010)
    const sentMarks = (puts[0]?.body as { marks: Record<string, { saved_at: number }> }).marks;
    expect(puts[0]?.body).toEqual({ marks: timed(marks), sha256: SHA, saved_at: Math.max(...Object.values(sentMarks).map((m) => m.saved_at)), merge: true });
    expect(draftIn()).toBeNull();            // the confirmed save cleared its draft

    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Send back" })); });
    expect(await screen.findByText(REPLACE_QUESTION)).toBeTruthy();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Replace" })); });
    expect(await screen.findByText("reviewed: /p/alpha/testing/2026-10-16/r_reviewed.md")).toBeTruthy();
    expect(screen.getByText("Reviewed file written")).toBeTruthy();
    const sent = calls.filter((c) => c.method === "POST");
    const text = exportReviewed(TEXT, parseChecklist(TEXT), marks as never);
    expect(sent.map((c) => c.body)).toEqual([{ text, overwrite: false, sha256: SHA }, { text, overwrite: true, sha256: SHA }]);
    expect(text).toContain("- [x] **A1.");
    expect(text).toContain("- [x] `git branch");
    expect(text).toContain(SEEN_LINE + "\n      ```\n      it broke\n      ```");
  });

  it("shows the evidence box on every step with no click: Evidence when unmarked or passed, What you saw on FAIL (memory #415)", async () => {
    stubFetch((_method, path) => (path === API ? file() : path === API + "/marks" ? { marks: null } : {}));
    window.history.replaceState(null, "", PATH);
    render(<App />);
    await screen.findByText("Runner - manual tests (DASH-D1-004)");
    for (const id of ["PRE1", "A1", "A2"]) {
      const box = within(step(id)).getByLabelText("Evidence") as HTMLTextAreaElement;
      expect(box.tagName).toBe("TEXTAREA");
      expect(box.rows).toBe(2);                              // compact while the step is not failed
      expect(box.placeholder).toBe("Paste the output or describe it");
    }
    fireEvent.click(toggle("A1", "Pass"));
    expect(within(step("A1")).getByLabelText("Evidence")).toBeTruthy();
    fireEvent.click(toggle("A2", "Fail"));
    expect(within(step("A2")).getByLabelText("What you saw")).toBeTruthy();
    expect(within(step("A2")).queryByLabelText("Evidence")).toBeNull();
    expect(screen.queryByText("+ Add evidence")).toBeNull();
    // the box grows with the lines typed
    fireEvent.change(within(step("PRE1")).getByLabelText("Evidence"), { target: { value: "one\ntwo\nthree" } });
    expect((within(step("PRE1")).getByLabelText("Evidence") as HTMLTextAreaElement).rows).toBe(3);
  });

  it("typing on an unmarked step saves a mark with no state; a fresh mount shows the text and the step is still unmarked", async () => {
    let stored: Record<string, unknown> | null = null;
    const calls = stubFetch((method, path, body) => {
      if (method === "GET" && path === API) return file();
      if (method === "GET" && path === API + "/marks") return stored ? { marks: stored, sha256: SHA, saved_at: 1 } : { marks: null, sha256: null, saved_at: null };
      if (method === "PUT" && path === API + "/marks") {
        stored = { ...(stored ?? {}), ...(body as { marks: Record<string, unknown> }).marks };
        return { marks: stored, sha256: SHA, saved_at: 1 };
      }
      return json({ error: "not found" }, 404);
    });
    window.history.replaceState(null, "", PATH);
    const first = render(<App />);
    await screen.findByText("Runner - manual tests (DASH-D1-004)");
    fireEvent.change(within(step("A1")).getByLabelText("Evidence"), { target: { value: "noted 42" } });
    await waitFor(() => expect(screen.getByTestId("save-state").textContent).toBe("Saved"), { timeout: SAVE_DELAY_MS + 1000 });
    const puts = calls.filter((c) => c.method === "PUT");
    expect(puts).toHaveLength(1);
    expect((puts[0]?.body as { marks: unknown }).marks).toEqual(timed({ A1: { state: null, seen: "noted 42", fp: fp("A1") } }));
    expect(screen.getByText("0 of 3 marked")).toBeTruthy();
    first.unmount();

    render(<App />);
    await screen.findByText("Runner - manual tests (DASH-D1-004)");
    expect((within(step("A1")).getByLabelText("Evidence") as HTMLTextAreaElement).value).toBe("noted 42");
    expect(toggle("A1", "Pass").getAttribute("aria-pressed")).toBe("false");
    expect(toggle("A1", "Fail").getAttribute("aria-pressed")).toBe("false");
    expect(screen.getByText("0 of 3 marked")).toBeTruthy();
    expect(within(screen.getByTestId("filter-steps")).getByText(/Unmarked · 3/)).toBeTruthy();
    // and the twin carries it as an Evidence block, the box still unticked (R-D40)
    expect(exportReviewed(TEXT, parseChecklist(TEXT), stored as never)).toContain("      Pass: it works.\n\n" + EVIDENCE_LINE + "\n      ```\n      noted 42\n      ```\n- [ ] **A2.");
  });

  it("emptying an unmarked step's box saves it with no text", async () => {
    const calls = stubFetch((method, path, body) => (method === "PUT" ? { ...(body as object), saved_at: 1 } : path === API ? file()
      : path === API + "/marks" ? { marks: { A1: { state: null, seen: "old note", fp: fp("A1"), saved_at: 1 } }, sha256: SHA, saved_at: 1 } : {}));
    window.history.replaceState(null, "", PATH);
    render(<App />);
    await screen.findByText("Runner - manual tests (DASH-D1-004)");
    expect((within(step("A1")).getByLabelText("Evidence") as HTMLTextAreaElement).value).toBe("old note");
    fireEvent.change(within(step("A1")).getByLabelText("Evidence"), { target: { value: "" } });
    await waitFor(() => expect(calls.filter((c) => c.method === "PUT")).toHaveLength(1), { timeout: SAVE_DELAY_MS + 1000 });
    expect((calls.find((c) => c.method === "PUT")?.body as { marks: unknown }).marks).toEqual(timed({ A1: { state: null, seen: "", fp: fp("A1") } }));
  });

  it("read only, the box shows only on a step with evidence or a failed one", async () => {
    const twin = TEXT.replace("      Pass: it works too.", "      Pass: it works too.\n\n" + EVIDENCE_LINE + "\n      ```\n      a noted value\n      ```");
    stubFetch((_method, path) => (path === API ? file({ pending: false, reviewed_text: twin }) : {}));
    window.history.replaceState(null, "", PATH);
    render(<App />);
    await screen.findByText("Done · read only");
    expect(within(step("A1")).queryByRole("textbox")).toBeNull();
    const box = within(step("A2")).getByLabelText("Evidence") as HTMLTextAreaElement;
    expect([box.value, box.readOnly]).toEqual(["a noted value", true]);
    expect(toggle("A2", "Fail").getAttribute("aria-pressed")).toBe("false");      // an Evidence block is no fail
    expect(screen.getByText("0 of 3 marked")).toBeTruthy();
  });

  it("takes the marks from the reviewed twin when there is no marks file", async () => {
    const twin = TEXT.replace("- [ ] **A1.", "- [x] **A1.").replace("      Pass: it works too.", "      Pass: it works too.\n\n" + SEEN_LINE + "\n      ```\n      nope\n      ```");
    stubFetch((_method, path) => (path === API ? file({ reviewed_text: twin }) : path === API + "/marks" ? { marks: null } : {}));
    window.history.replaceState(null, "", PATH);
    render(<App />);
    await screen.findByText("Runner - manual tests (DASH-D1-004)");
    expect(toggle("A1", "Pass").getAttribute("aria-pressed")).toBe("true");
    expect(toggle("A2", "Fail").getAttribute("aria-pressed")).toBe("true");
    expect((within(step("A2")).getByLabelText("What you saw") as HTMLTextAreaElement).value).toBe("nope");
  });

  it("prefers a saved marks file over the twin", async () => {
    const twin = TEXT.replace("- [ ] **A1.", "- [x] **A1.");
    stubFetch((_method, path) => (path === API ? file({ reviewed_text: twin }) : path === API + "/marks" ? { marks: {} } : {}));
    window.history.replaceState(null, "", PATH);
    render(<App />);
    await screen.findByText("Runner - manual tests (DASH-D1-004)");
    expect(toggle("A1", "Pass").getAttribute("aria-pressed")).toBe("false");
  });

  it("opens a completed checklist read only, without Send back, from its twin and never its marks file", async () => {
    const twin = TEXT.replace("- [ ] **A2.", "- [x] **A2.");
    const calls = stubFetch((_method, path) => (path === API ? file({ pending: false, reviewed_text: twin })
      : path === API + "/marks" ? { marks: { A1: { state: "pass", seen: "unscrubbed /home/someone", fp: fp("A1") } }, sha256: SHA } : {}));
    window.history.replaceState(null, "", PATH);
    render(<App />);
    await screen.findByText("Runner - manual tests (DASH-D1-004)");
    expect(screen.getByText("Done · read only")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Send back" })).toBeNull();
    expect((toggle("A1", "Pass") as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(toggle("A1", "Pass"));
    expect(toggle("A1", "Pass").getAttribute("aria-pressed")).toBe("false");
    expect(calls.some((c) => c.method !== "GET")).toBe(false);
    expect(calls.some((c) => c.path.endsWith("/marks"))).toBe(false);      // F4: the marks file is never read
    expect(toggle("A2", "Pass").getAttribute("aria-pressed")).toBe("true");  // the twin's tick
    expect(screen.queryByText(/unscrubbed/)).toBeNull();
  });

  it("keeps saved marks only on unchanged steps and names the dropped ones (R-D10)", async () => {
    const saved = {
      A1: { state: "pass", seen: "", fp: fp("A1") },
      A2: { state: "fail", seen: "x", fp: "00000000000000" },          // its step's text changed since
      PRE1: { state: "pass", seen: "", fp: fp("A2") },                  // a fingerprint of another step
      Z9: { state: "pass", seen: "", fp: "11111111111111" },            // its step is gone
      PRE9: { state: null, seen: "", fp: "22222222222222" },            // said nothing: not named
    };
    stubFetch((_method, path) => (path === API ? file() : path === API + "/marks" ? { marks: saved, sha256: "b".repeat(64) } : {}));
    window.history.replaceState(null, "", PATH);
    render(<App />);
    expect((await screen.findByTestId("marks-dropped")).textContent).toBe("Checklist changed · 3 marks dropped: A2, PRE1, Z9");
    expect(toggle("A1", "Pass").getAttribute("aria-pressed")).toBe("true");
    expect(toggle("A2", "Fail").getAttribute("aria-pressed")).toBe("false");
    expect(toggle("PRE1", "Pass").getAttribute("aria-pressed")).toBe("false");
  });

  it("shows no banner when every saved mark still fits its step", async () => {
    stubFetch((_method, path) => (path === API ? file() : path === API + "/marks" ? { marks: { A1: { state: "pass", seen: "", fp: fp("A1") } }, sha256: SHA } : {}));
    window.history.replaceState(null, "", PATH);
    render(<App />);
    await screen.findByText("Runner - manual tests (DASH-D1-004)");
    expect(screen.queryByTestId("marks-dropped")).toBeNull();
  });

  it("a Send back refused because the checklist changed on disk offers Reload, which loads the new text", async () => {
    let fileGets = 0;
    const changedText = TEXT.replace("# Runner - manual tests", "# Runner v2 - manual tests");
    const calls = stubFetch((method, path) => {
      if (method === "GET" && path === API) return ++fileGets === 1 ? file() : file({ text: changedText, sha256: "c".repeat(64) });
      if (method === "GET" && path === API + "/marks") return { marks: null, sha256: null };
      if (method === "POST") return json({ error: "checklist changed on disk", sha256: "c".repeat(64) }, 409);
      return {};
    });
    window.history.replaceState(null, "", PATH);
    render(<App />);
    await screen.findByText("Runner - manual tests (DASH-D1-004)");
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Send back" })); });
    expect(await screen.findByText(CHANGED_TEXT)).toBeTruthy();
    expect(screen.queryByText(REPLACE_QUESTION)).toBeNull();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Reload" })); });
    expect(await screen.findByText("Runner v2 - manual tests (DASH-D1-004)")).toBeTruthy();
    expect(fileGets).toBe(2);
    expect(calls.filter((c) => c.method === "POST")[0]?.body).toMatchObject({ sha256: SHA });
  });

  it("a 422 says the text does not match the checklist and to reload", async () => {
    stubFetch((method, path) => (method === "POST" ? json({ error: "reviewed text is not the checklist with marks" }, 422)
      : path === API ? file() : path === API + "/marks" ? { marks: null, sha256: null } : {}));
    window.history.replaceState(null, "", PATH);
    render(<App />);
    await screen.findByText("Runner - manual tests (DASH-D1-004)");
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Send back" })); });
    expect(await screen.findByText("Not sent: the reviewed text does not match the checklist on disk. Reload the page.")).toBeTruthy();
  });

  it("flushes a waiting save on pagehide with fetch keepalive, the token header, and a draft (F3, F5)", async () => {
    window.localStorage.setItem("sm_token", "tok-123");
    const calls = stubFetch((_method, path) => (path === API ? file() : path === API + "/marks" ? { marks: null, sha256: null } : {}));
    window.history.replaceState(null, "", PATH);
    render(<App />);
    await screen.findByText("Runner - manual tests (DASH-D1-004)");
    fireEvent.click(toggle("A1", "Pass"));
    expect(calls.filter((c) => c.method === "PUT")).toHaveLength(0);
    act(() => { window.dispatchEvent(new Event("pagehide")); });
    const puts = calls.filter((c) => c.method === "PUT");
    expect(puts).toHaveLength(1);
    expect(puts[0]?.init?.keepalive).toBe(true);
    expect((puts[0]?.init?.headers as Record<string, string>)["X-SM-Token"]).toBe("tok-123");
    const marks = { A1: { state: "pass", seen: "", fp: fp("A1") } };
    expect(puts[0]?.body).toEqual({ marks: timed(marks), sha256: SHA, saved_at: expect.any(Number), merge: true });
    const sent = puts[0]?.body as { saved_at: number; marks: unknown };
    expect(draftIn()).toEqual({ sha256: SHA, saved_at: sent.saved_at, marks: sent.marks });
    await new Promise((r) => setTimeout(r, SAVE_DELAY_MS + 100));
    expect(calls.filter((c) => c.method === "PUT")).toHaveLength(1);      // the timer was cancelled, not sent twice
  });

  it("an unload with a body over 60 KiB sends no keepalive request and keeps the marks as a draft (F5)", async () => {
    const calls = stubFetch((_method, path) => (path === API ? file() : path === API + "/marks" ? { marks: null, sha256: null, saved_at: null } : {}));
    window.history.replaceState(null, "", PATH);
    render(<App />);
    await screen.findByText("Runner - manual tests (DASH-D1-004)");
    fireEvent.click(toggle("A1", "Fail"));
    const log = "x".repeat(70 * 1024);
    fireEvent.change(within(step("A1")).getByLabelText("What you saw"), { target: { value: log } });
    act(() => { window.dispatchEvent(new Event("pagehide")); });
    expect(calls.filter((c) => c.method === "PUT")).toHaveLength(0);
    expect(draftIn()).toMatchObject({ sha256: SHA, marks: { A1: { state: "fail", seen: log, fp: fp("A1") } } });
  });

  it("a tab switch sends the waiting change with the normal save and the badge shows SAVED (F5)", async () => {
    const calls = stubFetch((method, path, body) => (method === "PUT" ? body : path === API ? file() : path === API + "/marks" ? { marks: null, sha256: null, saved_at: null } : {}));
    window.history.replaceState(null, "", PATH);
    render(<App />);
    await screen.findByText("Runner - manual tests (DASH-D1-004)");
    fireEvent.click(toggle("A1", "Pass"));
    expect(screen.getByTestId("save-state").textContent).toBe("Saving");
    setVisibility("hidden");
    await act(async () => { document.dispatchEvent(new Event("visibilitychange")); });
    const puts = calls.filter((c) => c.method === "PUT");
    expect(puts).toHaveLength(1);
    expect(puts[0]?.init?.keepalive).toBeUndefined();
    await waitFor(() => expect(screen.getByTestId("save-state").textContent).toBe("Saved"));
    expect(draftIn()).toBeNull();
  });

  it("a failed tab-switch save shows NOT SAVED and keeps the draft (F5)", async () => {
    stubFetch((method, path) => (method === "PUT" ? json({ error: "server restarted" }, 500) : path === API ? file() : path === API + "/marks" ? { marks: null, sha256: null, saved_at: null } : {}));
    window.history.replaceState(null, "", PATH);
    render(<App />);
    await screen.findByText("Runner - manual tests (DASH-D1-004)");
    fireEvent.click(toggle("A1", "Pass"));
    setVisibility("hidden");
    await act(async () => { document.dispatchEvent(new Event("visibilitychange")); });
    await waitFor(() => expect(screen.getByTestId("save-state").textContent).toBe("Not saved"));
    expect(draftIn()).toMatchObject({ sha256: SHA, marks: { A1: { state: "pass" } } });
  });

  it("leaving the runner inside the app sends the waiting change with the normal save, not keepalive (F5)", async () => {
    const calls = stubFetch((method, path, body) => (method === "PUT" ? body : path === API ? file() : path === API + "/marks" ? { marks: null, sha256: null, saved_at: null } : {}));
    window.history.replaceState(null, "", PATH);
    render(<App />);
    await screen.findByText("Runner - manual tests (DASH-D1-004)");
    fireEvent.click(toggle("A1", "Pass"));
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Board" })); });
    expect(window.location.pathname).toBe("/board");
    const puts = calls.filter((c) => c.method === "PUT");
    expect(puts).toHaveLength(1);
    expect(puts[0]?.init?.keepalive).toBeUndefined();
    await waitFor(() => expect(draftIn()).toBeNull());
  });

  it("restores a draft newer than the server's marks, saves it normally, then clears it (F5, F6)", async () => {
    window.localStorage.setItem(DRAFT_KEY, JSON.stringify({ sha256: SHA, saved_at: 2000, marks: { A1: { state: "pass", seen: "from the draft", fp: fp("A1") }, A2: { state: "fail", seen: "", fp: "stale-fp" } } }));
    const calls = stubFetch((method, path, body) => (method === "PUT" ? body : path === API ? file()
      : path === API + "/marks" ? { marks: { PRE1: { state: "pass", seen: "", fp: fp("PRE1") } }, sha256: SHA, saved_at: 1000 } : {}));
    window.history.replaceState(null, "", PATH);
    render(<App />);
    await screen.findByText("Runner - manual tests (DASH-D1-004)");
    expect(toggle("A1", "Pass").getAttribute("aria-pressed")).toBe("true");
    // step by step (DASH-D1-010): the server's PRE1, which the draft has no newer change for, is kept
    expect(toggle("PRE1", "Pass").getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByTestId("marks-dropped").textContent).toBe("Checklist changed · 1 mark dropped: A2");
    await waitFor(() => expect(calls.filter((c) => c.method === "PUT")).toHaveLength(1));
    expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ marks: { A1: { state: "pass", seen: "from the draft", fp: fp("A1"), saved_at: 2000 } }, sha256: SHA, saved_at: 2000, merge: true });
    await waitFor(() => expect(draftIn()).toBeNull());
  });

  // The checklist corrected on disk after the draft was written: A2's text changed, A1's did not.
  const CORRECTED = TEXT.replace("      Pass: it works too.", "      Pass: it works too, now checked twice.");
  const NEW_SHA = "e".repeat(64);
  const NEW_FPS = stepFingerprints(CORRECTED, parseChecklist(CORRECTED));

  it("a draft-only mark survives a correction of another step: the fingerprint rule, not the sha256, decides (F8)", async () => {
    const log = "x".repeat(70 * 1024);
    expect(NEW_FPS.get("A1")).toBe(fp("A1"));
    expect(NEW_FPS.get("A2")).not.toBe(fp("A2"));
    window.localStorage.setItem(DRAFT_KEY, JSON.stringify({ sha256: SHA, saved_at: 2000, marks: { A1: { state: "pass", seen: log, fp: fp("A1") } } }));
    const calls = stubFetch((method, path, body) => (method === "PUT" ? body : path === API ? file({ text: CORRECTED, sha256: NEW_SHA })
      : path === API + "/marks" ? { marks: { A1: { state: "pass", seen: "", fp: fp("A1") } }, sha256: SHA, saved_at: 1000 } : {}));
    window.history.replaceState(null, "", PATH);
    render(<App />);
    await screen.findByText("Runner - manual tests (DASH-D1-004)");
    expect(toggle("A1", "Pass").getAttribute("aria-pressed")).toBe("true");
    expect(screen.queryByTestId("marks-dropped")).toBeNull();
    await waitFor(() => expect(calls.filter((c) => c.method === "PUT")).toHaveLength(1));
    expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ marks: { A1: { state: "pass", seen: log, fp: fp("A1"), saved_at: 2000 } }, sha256: NEW_SHA, saved_at: 2000, merge: true });
    await waitFor(() => expect(draftIn()).toBeNull());             // cleared by the save's success, not before
  });

  it("a draft mark on a corrected step is dropped and named, though the server has a mark for it (F8)", async () => {
    window.localStorage.setItem(DRAFT_KEY, JSON.stringify({ sha256: SHA, saved_at: 2000, marks: {
      A1: { state: "pass", seen: "", fp: fp("A1") }, A2: { state: "fail", seen: "newer evidence", fp: fp("A2") } } }));
    const calls = stubFetch((method, path, body) => (method === "PUT" ? body : path === API ? file({ text: CORRECTED, sha256: NEW_SHA })
      : path === API + "/marks" ? { marks: { A2: { state: "fail", seen: "older", fp: fp("A2") } }, sha256: SHA, saved_at: 1000 } : {}));
    window.history.replaceState(null, "", PATH);
    render(<App />);
    await screen.findByText("Runner - manual tests (DASH-D1-004)");
    expect(screen.getByTestId("marks-dropped").textContent).toBe("Checklist changed · 1 mark dropped: A2");
    expect(toggle("A2", "Fail").getAttribute("aria-pressed")).toBe("false");
    expect(toggle("A1", "Pass").getAttribute("aria-pressed")).toBe("true");
    await waitFor(() => expect(calls.filter((c) => c.method === "PUT")).toHaveLength(1));
    expect(calls.find((c) => c.method === "PUT")?.body).toMatchObject({ marks: { A1: { state: "pass" } }, sha256: NEW_SHA });
  });

  it("a cancelled load leaves the draft in place (F8)", async () => {
    const draft = { sha256: SHA, saved_at: 2000, marks: { A1: { state: "pass", seen: "keep me", fp: fp("A1") } } };
    window.localStorage.setItem(DRAFT_KEY, JSON.stringify(draft));
    let answerMarks: (r: Response) => void = () => undefined;
    const calls: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
      calls.push((init?.method ?? "GET") + " " + path);
      if (path === "/api/health") return json({ ok: true, version: "0.1.0", brain_root: "/b", brain_found: true });
      if (path === "/api/projects") return json([]);
      if (path === API) return json(file());
      if (path === API + "/marks") return new Promise<Response>((r) => { answerMarks = r; });
      return json({});
    }));
    window.history.replaceState(null, "", PATH);
    render(<App />);
    await waitFor(() => expect(calls).toContain("GET " + API + "/marks"));
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Board" })); });   // leave: the load is cancelled
    // the server answers with marks newer than the draft, which a live load would treat as superseding it
    await act(async () => { answerMarks(json({ marks: {}, sha256: SHA, saved_at: 9000 })); });
    await new Promise((r) => setTimeout(r, 50));
    expect(draftIn()).toEqual(draft);
    expect(calls.some((c) => c.startsWith("PUT"))).toBe(false);
  });

  it("opening a completed checklist removes its draft (F9)", async () => {
    window.localStorage.setItem(DRAFT_KEY, JSON.stringify({ sha256: SHA, saved_at: 2000, marks: { A1: { state: "pass", seen: "evidence", fp: fp("A1") } } }));
    stubFetch((_method, path) => (path === API ? file({ pending: false }) : {}));
    window.history.replaceState(null, "", PATH);
    render(<App />);
    await screen.findByText("Done · read only");
    expect(toggle("A1", "Pass").getAttribute("aria-pressed")).toBe("false");    // the draft is not shown either
    expect(draftIn()).toBeNull();
  });

  it("a Send back after a failed save keeps the draft, so the change survives a reload (F11)", async () => {
    stubFetch((method, path) => (method === "POST" ? { path_abs: "/p/r_reviewed.md", path_rel: "r", line_for_claude: "reviewed: /p/r_reviewed.md" }
      : method === "PUT" ? json({ error: "server down" }, 500) : path === API ? file() : path === API + "/marks" ? { marks: null, sha256: null, saved_at: null } : {}));
    window.history.replaceState(null, "", PATH);
    render(<App />);
    await screen.findByText("Runner - manual tests (DASH-D1-004)");
    fireEvent.click(toggle("A1", "Pass"));
    setVisibility("hidden");
    await act(async () => { document.dispatchEvent(new Event("visibilitychange")); });
    await waitFor(() => expect(screen.getByTestId("save-state").textContent).toBe("Not saved"));
    expect(draftIn()).not.toBeNull();                                          // the failed save left a draft
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Send back" })); });
    expect(await screen.findByText("reviewed: /p/r_reviewed.md")).toBeTruthy();
    expect(draftIn()).toMatchObject({ sha256: SHA, marks: { A1: { state: "pass" } } });   // still the only copy of A1's mark
  });

  it("a Send back after the last save landed removes the draft (F9)", async () => {
    stubFetch((method, path, body) => (method === "POST" ? { path_abs: "/p/r_reviewed.md", path_rel: "r", line_for_claude: "reviewed: /p/r_reviewed.md" }
      : method === "PUT" ? body : path === API ? file() : path === API + "/marks" ? { marks: null, sha256: null, saved_at: null } : {}));
    window.history.replaceState(null, "", PATH);
    render(<App />);
    await screen.findByText("Runner - manual tests (DASH-D1-004)");
    fireEvent.click(toggle("A1", "Pass"));
    setVisibility("hidden");
    await act(async () => { document.dispatchEvent(new Event("visibilitychange")); });
    await waitFor(() => expect(screen.getByTestId("save-state").textContent).toBe("Saved"));
    // a draft left by an earlier unload, not cleared since: Send back removes it once the marks file holds everything
    window.localStorage.setItem(DRAFT_KEY, JSON.stringify({ sha256: SHA, saved_at: 1, marks: {} }));
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Send back" })); });
    expect(await screen.findByText("reviewed: /p/r_reviewed.md")).toBeTruthy();
    expect(draftIn()).toBeNull();
  });

  it("a step that lost the merge to a newer change elsewhere is taken from the save's answer: SAVED, toast, draft cleared (F12, DASH-D1-010)", async () => {
    // the server's merge kept another window's newer A1; its answer is the whole file (no 409 since the merge)
    const theirs = { state: "fail", seen: "their newer evidence", fp: fp("A1"), saved_at: Date.now() + 60_000 };
    stubFetch((method, path) => (method === "PUT" ? { marks: { A1: theirs }, sha256: SHA, saved_at: theirs.saved_at }
      : path === API ? file() : path === API + "/marks" ? { marks: null, sha256: null, saved_at: null } : {}));
    window.history.replaceState(null, "", PATH);
    render(<App />);
    await screen.findByText("Runner - manual tests (DASH-D1-004)");
    fireEvent.click(toggle("A1", "Pass"));
    setVisibility("hidden");
    await act(async () => { document.dispatchEvent(new Event("visibilitychange")); });
    await waitFor(() => expect(toggle("A1", "Fail").getAttribute("aria-pressed")).toBe("true"));
    expect((within(step("A1")).getByLabelText("What you saw") as HTMLTextAreaElement).value).toBe("their newer evidence");
    expect(screen.getByText("A1 updated from another window")).toBeTruthy();
    expect(screen.getByTestId("save-state").textContent).toBe("Saved");
    expect(draftIn()).toBeNull();
  });

  it("an older save answered after a newer one of this page reverts nothing: SAVED, draft cleared (F10, DASH-D1-010)", async () => {
    let answerFirst: (r: Response) => void = () => undefined;
    let puts = 0;
    let firstBody: { marks: Record<string, unknown>; saved_at: number } | undefined;
    stubFetch((method, path, body) => {
      if (method === "PUT") {
        puts += 1;
        if (puts === 1) {
          firstBody = body as typeof firstBody;
          return new Promise<Response>((r) => { answerFirst = r; });   // held until the second has landed
        }
        return body;
      }
      return path === API ? file() : path === API + "/marks" ? { marks: null, sha256: null, saved_at: null } : {};
    });
    window.history.replaceState(null, "", PATH);
    render(<App />);
    await screen.findByText("Runner - manual tests (DASH-D1-004)");
    fireEvent.click(toggle("A1", "Pass"));
    setVisibility("hidden");
    await act(async () => { document.dispatchEvent(new Event("visibilitychange")); });   // save 1 (A1 pass), in flight
    setVisibility("visible");
    fireEvent.click(toggle("A1", "Fail"));
    fireEvent.click(toggle("A2", "Pass"));
    setVisibility("hidden");
    await act(async () => { document.dispatchEvent(new Event("visibilitychange")); });   // save 2 (A1 fail, A2 pass), lands
    expect(puts).toBe(2);
    // the first answer is the file as it stood then: A1 pass at save 1's time, no A2
    await act(async () => { answerFirst(json({ marks: firstBody?.marks, sha256: SHA, saved_at: firstBody?.saved_at })); });
    await waitFor(() => expect(screen.getByTestId("save-state").textContent).toBe("Saved"));
    expect(toggle("A1", "Fail").getAttribute("aria-pressed")).toBe("true");
    expect(toggle("A2", "Pass").getAttribute("aria-pressed")).toBe("true");
    expect(screen.queryByText(/updated from another window/)).toBeNull();
    expect(draftIn()).toBeNull();
  });

  it("prefers the server's marks over an older draft and clears the draft (F6)", async () => {
    window.localStorage.setItem(DRAFT_KEY, JSON.stringify({ sha256: SHA, saved_at: 1000, marks: { A1: { state: "fail", seen: "old", fp: fp("A1") } } }));
    const calls = stubFetch((_method, path) => (path === API ? file()
      : path === API + "/marks" ? { marks: { A1: { state: "pass", seen: "", fp: fp("A1") } }, sha256: SHA, saved_at: 3000 } : {}));
    window.history.replaceState(null, "", PATH);
    render(<App />);
    await screen.findByText("Runner - manual tests (DASH-D1-004)");
    expect(toggle("A1", "Pass").getAttribute("aria-pressed")).toBe("true");
    expect(draftIn()).toBeNull();
    expect(calls.some((c) => c.method === "PUT")).toBe(false);
  });

  it("shows NOT SAVED when the save fails", async () => {
    stubFetch((method, path) => {
      if (method === "PUT") return json({ error: "disk full" }, 500);
      return path === API ? file() : path === API + "/marks" ? { marks: null } : {};
    });
    window.history.replaceState(null, "", PATH);
    render(<App />);
    await screen.findByText("Runner - manual tests (DASH-D1-004)");
    fireEvent.click(toggle("A1", "Pass"));
    await waitFor(() => expect(screen.getByTestId("save-state").textContent).toBe("Not saved"), { timeout: SAVE_DELAY_MS + 1000 });
  });
});

describe("checklist list", () => {
  const row = (over: Partial<ChecklistSummary>): ChecklistSummary => ({
    project: "alpha", name: NAME, date: "2026-10-16", path_rel: `testing/2026-10-16/${NAME}`, pending: true,
    ticket_ids: ["ALPH-T9-001"], round_ticket_ids: [], verified_against: "abc", commits_since: 0, cites_closed: false, reviewed_exists: false, checklists_enabled: true, ...over,
  });
  const rows = [
    row({ project: "simplex_mind", name: "01-2026-10-15_old-manual-tests.md", date: "2026-10-15", path_rel: "a", pending: false, commits_since: null, cites_closed: null }),
    row({ project: "simplex_mind", name: "02-2026-10-16_new-manual-tests.md", path_rel: "b", commits_since: 3, cites_closed: true, reviewed_exists: true }),
    row({ path_rel: "c" }),
  ];

  it("groups by project with pending first, shows the badges, filters, and opens a row", async () => {
    stubFetch((_method, path) => (path === "/api/checklists" ? rows : path === API ? file() : path === API + "/marks" ? { marks: null } : {}));
    window.history.replaceState(null, "", "/checklists?show=pending");
    render(<App />);
    const brain = await screen.findByTestId("group-simplex_mind");
    expect(within(brain).getAllByTestId("checklist-row")).toHaveLength(1);       // Pending: the done one is hidden
    const r = within(brain).getByTestId("checklist-row");
    expect(r.getAttribute("data-focus")).toBe("inset");     // a full-width row in a scrolling list: its focus ring is drawn inside (DASH-D1-041)
    for (const t of ["2026-10-16", "Round 02", "new", "ALPH-T9-001", "Stale · 3 commits", "Cites closed", "Reviewed", "Pending"]) expect(within(r).getByText(t)).toBeTruthy();
    fireEvent.click(screen.getByRole("tab", { name: /All/ }));
    expect(window.location.search).toBe("");                                      // All is the default: no key
    const all = within(screen.getByTestId("group-simplex_mind")).getAllByTestId("checklist-row");
    expect(all.map((n) => within(n).queryByText("Done") !== null)).toEqual([false, true]);   // pending before done
    fireEvent.change(screen.getByLabelText("Project"), { target: { value: "alpha" } });
    expect(screen.queryByTestId("group-simplex_mind")).toBeNull();
    await act(async () => { fireEvent.click(within(screen.getByTestId("group-alpha")).getByTestId("checklist-row")); });
    expect(window.location.pathname).toBe(PATH);
  });

  // DASH-D1-056, ruling R-D41: finished rounds stay in sight, so the list opens on All
  const brainDone = () => within(screen.getByTestId("group-simplex_mind")).getAllByTestId("checklist-row").map((n) => within(n).queryByText("Done") !== null);

  it("opens on All with no show key: the completed row is listed with Done, after the pending one, and the All tab leads with the total", async () => {
    stubFetch((_method, path) => (path === "/api/checklists" ? rows : {}));
    window.history.replaceState(null, "", "/checklists");
    render(<App />);
    await screen.findByTestId("group-simplex_mind");
    expect(brainDone()).toEqual([false, true]);                                 // the done one shows, pending first
    expect(within(screen.getByTestId("group-simplex_mind")).getAllByTestId("checklist-row")[1]?.title).toBe("a");
    const tabs = screen.getAllByRole("tab");
    expect(tabs.map((t) => t.textContent)).toEqual(["All3", "Pending2"]);
    expect(tabs[0]?.getAttribute("aria-selected")).toBe("true");
    fireEvent.click(screen.getByRole("tab", { name: /Pending/ }));
    expect(window.location.search).toBe("?show=pending");
    expect(brainDone()).toEqual([false]);
  });

  it("?show=pending hides the completed rows; ?show=all from an older link still shows them", async () => {
    stubFetch((_method, path) => (path === "/api/checklists" ? rows : {}));
    window.history.replaceState(null, "", "/checklists?show=pending");
    const { unmount } = render(<App />);
    await screen.findByTestId("group-simplex_mind");
    expect(brainDone()).toEqual([false]);
    expect(screen.getByRole("tab", { name: /Pending/ }).getAttribute("aria-selected")).toBe("true");
    unmount();
    window.history.replaceState(null, "", "/checklists?show=all");
    render(<App />);
    await screen.findByTestId("group-simplex_mind");
    expect(brainDone()).toEqual([false, true]);
    expect(screen.getByRole("tab", { name: /All/ }).getAttribute("aria-selected")).toBe("true");
  });

  it("says No checklists on All when there are none, and lists a project's only, finished checklist", async () => {
    stubFetch((_method, path) => (path === "/api/checklists" ? [] : {}));
    window.history.replaceState(null, "", "/checklists");
    const { unmount } = render(<App />);
    expect((await screen.findByTestId("checklists-empty")).textContent).toBe("No checklists");
    unmount();
    stubFetch((_method, path) => (path === "/api/checklists" ? [rows[0]] : {}));
    render(<App />);
    await screen.findByTestId("group-simplex_mind");
    expect(brainDone()).toEqual([true]);
    expect(screen.queryByTestId("checklists-empty")).toBeNull();
  });

  // DASH-D1-061: at half width the row's badges and Rounds buttons wrap under the name instead of squeezing it
  it("lets the badges and the Rounds buttons wrap: the row and its button wrap, the name keeps a 180 px basis", async () => {
    stubFetch((_method, path) => (path === "/api/checklists" ? [row({ path_rel: "w", commits_since: 20, cites_closed: true, round_ticket_ids: ["ALPH-T9-001", "ALPH-T9-002"] })] : {}));
    window.history.replaceState(null, "", "/checklists");
    render(<App />);
    const line = within(await screen.findByTestId("group-alpha")).getByTestId("checklist-row-line");
    const button = within(line).getByTestId("checklist-row");
    const name = within(button).getByTestId("checklist-name");
    const badges = within(button).getByTestId("checklist-badges");
    const roundsGroup = within(line).getByTestId("row-rounds-group");
    expect(line.style.flexWrap).toBe("wrap");                   // the Rounds buttons go under the button
    expect(roundsGroup.parentElement).toBe(line);
    expect(within(roundsGroup).getAllByTestId("row-rounds")).toHaveLength(2);
    expect(button.style.display).toBe("flex");
    expect(button.style.flexWrap).toBe("wrap");                 // the badges go under the name
    expect(button.style.flexBasis).toBe("500px");
    expect(name.style.flexBasis).toBe("180px");
    expect(name.style.flexGrow).toBe("1");
    expect(badges.style.marginLeft).toBe("auto");               // right-aligned on either line
    expect(badges.style.flexWrap).toBe("wrap");
    expect(within(badges).getAllByText(/Stale · 20 commits|Cites closed|Pending/)).toHaveLength(3);
  });

  // DASH-D1-073: a project with `checklists: false` has no pending checklists, as the overview counts them
  it("leaves a pending row of a project with checklists off out of Pending and its count, lists it on All after the pending ones, with a Checklists off badge", async () => {
    const off = row({ project: "beta", name: "03-2026-10-17_off-manual-tests.md", date: "2026-10-17", path_rel: "off", checklists_enabled: false });
    const offDone = row({ project: "beta", name: "01-2026-10-14_offdone-manual-tests.md", date: "2026-10-14", path_rel: "offdone", pending: false, checklists_enabled: false });
    stubFetch((_method, path) => (path === "/api/checklists" ? [...rows, off, offDone] : {}));
    window.history.replaceState(null, "", "/checklists");
    render(<App />);
    const beta = await screen.findByTestId("group-beta");
    expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual(["All5", "Pending2"]);
    const [offRow, doneRow] = within(beta).getAllByTestId("checklist-row");
    expect(within(offRow as HTMLElement).getByText("Checklists off")).toBeTruthy();
    expect(within(offRow as HTMLElement).queryByText("Pending")).toBeNull();
    expect(within(doneRow as HTMLElement).getByText("Done")).toBeTruthy();       // a completed one is Done, as before
    expect(within(doneRow as HTMLElement).queryByText("Checklists off")).toBeNull();
    fireEvent.click(screen.getByRole("tab", { name: /Pending/ }));
    expect(screen.queryByTestId("group-beta")).toBeNull();
    expect(screen.getByTestId("group-simplex_mind")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Project"), { target: { value: "beta" } });
    expect(screen.getByTestId("checklists-empty").textContent).toBe("No checklists match these filters");
  });

  it("groups a checklists-off pending row after a pending one of its project", () => {
    const on = row({ path_rel: "on", date: "2026-10-10" });
    const off = row({ path_rel: "off", checklists_enabled: false });
    const done = row({ path_rel: "done", pending: false });
    expect(groupChecklists([off, done, on])).toEqual([{ project: "alpha", rows: [on, off, done] }]);
  });
});

describe("countsAsPending (DASH-D1-073)", () => {
  const base: ChecklistSummary = { project: "alpha", name: NAME, date: "2026-10-16", path_rel: "p", pending: true, ticket_ids: [], round_ticket_ids: [],
    verified_against: null, commits_since: null, cites_closed: null, reviewed_exists: false, checklists_enabled: true };
  it("is pending in a project with checklists on, and nothing else", () => {
    expect(countsAsPending(base)).toBe(true);
    expect(countsAsPending({ ...base, checklists_enabled: false })).toBe(false);
    expect(countsAsPending({ ...base, pending: false })).toBe(false);
    expect(countsAsPending({ ...base, pending: false, checklists_enabled: false })).toBe(false);
  });
});

describe("checklist list: the view in the URL (DASH-D1-005 F13) and the sorts (DASH-D1-017)", () => {
  const row = (name: string, date: string | null, over: Partial<ChecklistSummary> = {}): ChecklistSummary => ({
    project: "alpha", name, date, path_rel: "testing/" + (date ?? "x") + "/" + name, pending: true,
    ticket_ids: [], round_ticket_ids: [], verified_against: null, commits_since: null, cites_closed: null, reviewed_exists: false, checklists_enabled: true, ...over,
  });
  const ROWS = [
    row("01-2026-10-15_a-manual-tests.md", "2026-10-15"),
    row("03-2026-10-14_b-manual-tests.md", "2026-10-14"),
    row("2026-10-15_unnumbered-manual-tests.md", "2026-10-15"),
    row("02-2026-10-15_c-manual-tests.md", "2026-10-15"),
    row("10-2026-10-13_d-manual-tests.md", "2026-10-13"),
    row("2026-10-12_old-manual-tests.md", "2026-10-12"),
  ];
  const order = (q: string) => sortItems(ROWS, new URLSearchParams(q), CHECKLIST_SORTS).map((r) => nameSlug(r.name));
  const nameSlug = (n: string) => /_(.+?)-manual-tests/.exec(n)?.[1];

  it("Date sorts by the day folder, then the round; an unnumbered file goes after the numbered ones of its day", () => {
    expect(order("")).toEqual(["c", "a", "unnumbered", "b", "d", "old"]);                    // newest first by default
    expect(order("sort=date&dir=asc")).toEqual(["old", "d", "b", "a", "c", "unnumbered"]);
  });

  it("Round sorts by the NN- prefix, then the day; the unnumbered files go last both ways", () => {
    expect(order("sort=round")).toEqual(["d", "b", "c", "a", "unnumbered", "old"]);           // highest first by default
    expect(order("sort=round&dir=asc")).toEqual(["a", "c", "b", "d", "old", "unnumbered"]);
  });

  it("the Sort select and the direction write ?sort= and ?dir=, and the rows follow inside the project group", async () => {
    stubFetch((_m, path) => (path === "/api/checklists" ? ROWS : {}));
    window.history.replaceState(null, "", "/checklists");
    render(<App />);
    const group = await screen.findByTestId("group-alpha");
    const slugs = () => within(group).getAllByTestId("checklist-row").map((n) => n.textContent ?? "").map((t) => /(?:Round \d+)?([a-z]+)/.exec(t.replace(/^[\d-]+/, ""))?.[1]);
    expect(slugs()).toEqual(["c", "a", "unnumbered", "b", "d", "old"]);
    fireEvent.change(screen.getByLabelText("Sort"), { target: { value: "round" } });
    expect(window.location.search).toBe("?sort=round");
    expect(screen.getByTestId("sort-dir").textContent).toBe("Highest first");
    fireEvent.click(screen.getByTestId("sort-dir"));
    expect(window.location.search).toBe("?sort=round&dir=asc");
    expect(slugs()).toEqual(["a", "c", "b", "d", "old", "unnumbered"]);
  });

  it("show=pending, the project, the sort and the scroll survive opening a checklist and leaving it with Back", async () => {
    const rows = [...ROWS, row("05-2026-10-11_done-manual-tests.md", "2026-10-11", { pending: false }), row("01-2026-10-15_brain-manual-tests.md", "2026-10-15", { project: "simplex_mind" })];
    stubFetch((_m, path) => (path === "/api/checklists" ? rows : path.endsWith("/marks") ? { marks: null } : path.startsWith("/api/checklists/") ? file() : {}));
    window.history.replaceState(null, "", "/checklists");
    render(<App />);
    await screen.findByTestId("group-alpha");
    expect(within(screen.getByTestId("group-alpha")).getAllByTestId("checklist-row")).toHaveLength(7);   // All by default: the done one too
    fireEvent.click(screen.getByRole("tab", { name: /Pending/ }));
    expect(window.location.search).toBe("?show=pending");
    await act(async () => { fireEvent.change(screen.getByLabelText("Project"), { target: { value: "alpha" } }); });
    fireEvent.change(screen.getByLabelText("Sort"), { target: { value: "round" } });
    expect(window.location.search).toBe("?show=pending&project=alpha&sort=round");
    screen.getByTestId("checklist-list").scrollTop = 180;
    await act(async () => { fireEvent.click(within(screen.getByTestId("group-alpha")).getAllByTestId("checklist-row")[0] as HTMLElement); });
    expect(window.location.pathname).toBe("/checklists/alpha/2026-10-13/10-2026-10-13_d-manual-tests.md");
    await act(async () => { fireEvent.click(screen.getByTestId("back")); });
    await waitFor(() => expect(window.location.pathname + window.location.search).toBe("/checklists?show=pending&project=alpha&sort=round"));
    await screen.findByTestId("group-alpha");
    expect(screen.getByRole("tab", { name: /Pending/ }).getAttribute("aria-selected")).toBe("true");
    expect(within(screen.getByTestId("group-alpha")).getAllByTestId("checklist-row")).toHaveLength(6);   // the done one hidden
    expect(screen.queryByTestId("group-simplex_mind")).toBeNull();
    await waitFor(() => expect(screen.getByTestId("checklist-list").scrollTop).toBe(180));
  });
});

describe("Add finding with screenshot, from a failed step (DASH-D1-009 F29, R-D51)", () => {
  const capture = (id: string, name: string, issue: string | null = null) => ({ id, name, path: "/d/data/captures/" + id + ".png", w: 10, h: 10, time: "2026-10-17T10:00:00.000Z", issue, source: null });
  // newest first, as /api/captures answers; the newest one is held by an issue already
  const CAPTURES = [capture("c00000000000a", "held.png", "ALPH-T9-001"), capture("c00000000000b", "newest free.png"), capture("c00000000000c", "older free.png")];
  const ADDED = { ticket: "DASH-D1-004", seq: 2, warning: null, capture: "c00000000000b" };

  function runner(over: { marks?: Record<string, unknown> | null; tickets?: string[]; post?: (body: unknown) => unknown; issues?: unknown[] } = {}) {
    let stored: unknown = over.marks === undefined ? null : over.marks;
    const calls = stubFetch((method, path, body) => {
      if (method === "GET" && path === API) return file({ finding_tickets: over.tickets ?? ["DASH-D1-004"] });
      if (method === "GET" && path === API + "/marks") return { marks: stored, sha256: SHA, saved_at: 1 };
      if (method === "PUT" && path === API + "/marks") {
        stored = { ...(stored as object | null), ...(body as { marks: object }).marks };   // the merge, step by step
        return { marks: stored, sha256: SHA, saved_at: (body as { saved_at: number }).saved_at };
      }
      if (method === "GET" && path === "/api/captures") return CAPTURES;
      if (method === "POST" && path === API + "/finding") return over.post ? over.post(body) : json(ADDED, 201);
      if (path === "/api/issues") return { issues: over.issues ?? [], projects: [] };
      if (path === "/api/checklists" || path === "/api/templates") return [];
      return {};
    });
    window.history.replaceState(null, "", PATH);
    render(<App />);
    return calls;
  }
  const button = (id: string) => within(step(id)).getByRole("button", { name: ADD_FINDING }) as HTMLButtonElement;
  const lastPutMark = (calls: Call[], id: string) => (calls.filter((c) => c.method === "PUT").at(-1)?.body as { marks: Record<string, unknown> } | undefined)?.marks[id];

  it("adds the finding to the checklist's ticket with the newest unassigned capture, keeps ticket and number on the mark, and stays", async () => {
    const calls = runner();
    await screen.findByText("Runner - manual tests (DASH-D1-004)");
    expect(within(step("A2")).queryByRole("button", { name: ADD_FINDING })).toBeNull();   // not before a fail
    fireEvent.click(toggle("A2", "Fail"));
    fireEvent.change(within(step("A2")).getByLabelText("What you saw"), { target: { value: "it broke" } });
    const shot = await within(step("A2")).findByLabelText("Screenshot for A2") as HTMLSelectElement;
    await waitFor(() => expect(Array.from(shot.options).map((o) => o.textContent)).toEqual([NO_SHOT, "newest free.png", "older free.png"]));
    expect(shot.value).toBe("c00000000000b");
    expect(within(step("A2")).getByTestId("finding-target").textContent).toBe("To DASH-D1-004, the checklist's ticket");
    await act(async () => { fireEvent.click(button("A2")); });
    expect(await screen.findByText("F2 added to DASH-D1-004")).toBeTruthy();
    expect(window.location.pathname).toBe(PATH);   // the runner stays on the checklist
    const posts = calls.filter((c) => c.method === "POST");
    expect(posts.map((c) => [c.path, c.body])).toEqual([[API + "/finding", {
      step: "A2", ticket: "DASH-D1-004", title: "The second step.", expected: "it works too.", actual: "it broke", capture: "c00000000000b",
    }]]);   // and never POST /api/issues: no new ticket
    await waitFor(() => expect(lastPutMark(calls, "A2")).toEqual({ state: "fail", seen: "it broke", fp: fp("A2"), issue: "DASH-D1-004", finding: 2, saved_at: expect.any(Number) }));
    expect(calls.findIndex((c) => c.method === "PUT" && JSON.stringify(c.body).includes("finding"))).toBeGreaterThan(calls.findIndex((c) => c.method === "POST"));
    // the chip opens the ticket on the Board
    const chip = within(step("A2")).getByRole("link", { name: "Open ticket DASH-D1-004" });
    expect(chip.textContent).toBe("DASH-D1-004 · F2");
    expect(chip.getAttribute("href")).toBe("/board?ticket=DASH-D1-004");
    expect(within(step("A2")).queryByRole("button", { name: ADD_FINDING })).toBeNull();
  });

  it("a parked ticket's warning makes the toast say it stays parked", async () => {
    runner({ post: () => json({ ...ADDED, seq: 1, warning: "DASH-D1-004 is parked at pending_user_verification with an open finding" }, 201) });
    await screen.findByText("Runner - manual tests (DASH-D1-004)");
    fireEvent.click(toggle("A1", "Fail"));
    await act(async () => { fireEvent.click(button("A1")); });
    expect(await screen.findByText("F1 added to DASH-D1-004 · DASH-D1-004 is parked; it stays parked until F1 is resolved")).toBeTruthy();
  });

  it("with several tickets and none named, the button stays off until one is chosen in the Ticket select", async () => {
    const calls = runner({ tickets: ["DASH-D1-004", "DASH-D1-043"] });
    await screen.findByText("Runner - manual tests (DASH-D1-004)");
    fireEvent.click(toggle("A2", "Fail"));
    const pick = within(step("A2")).getByLabelText("Ticket for A2") as HTMLSelectElement;
    expect(Array.from(pick.options).map((o) => o.textContent)).toEqual([CHOOSE_TICKET, "DASH-D1-004", "DASH-D1-043"]);
    expect(pick.value).toBe("");
    expect(within(step("A2")).queryByTestId("finding-target")).toBeNull();
    expect(button("A2").disabled).toBe(true);
    fireEvent.change(pick, { target: { value: "DASH-D1-043" } });
    expect(button("A2").disabled).toBe(false);
    await act(async () => { fireEvent.click(button("A2")); });
    expect((calls.find((c) => c.method === "POST")?.body as { ticket: string }).ticket).toBe("DASH-D1-043");
  });

  it("a checklist that names no ticket has the button off and says so", async () => {
    const calls = runner({ tickets: [] });
    await screen.findByText("Runner - manual tests (DASH-D1-004)");
    fireEvent.click(toggle("A2", "Fail"));
    expect(within(step("A2")).getByTestId("finding-target").textContent).toBe(NO_TICKET_LINE);
    expect(button("A2").disabled).toBe(true);
    fireEvent.click(button("A2"));
    expect(calls.some((c) => c.method === "POST")).toBe(false);
  });

  it("No screenshot sends no capture; a refused finding toasts the brain's text, saves nothing on the mark and keeps the button", async () => {
    const refusal = "DASH-D1-004 is done — a finding belongs to a ticket being worked.";
    const calls = runner({ post: () => json({ error: refusal }, 409) });
    await screen.findByText("Runner - manual tests (DASH-D1-004)");
    fireEvent.click(toggle("A1", "Fail"));
    const shot = await within(step("A1")).findByLabelText("Screenshot for A1");
    await waitFor(() => expect((shot as HTMLSelectElement).options.length).toBe(3));
    fireEvent.change(shot, { target: { value: "" } });
    await act(async () => { fireEvent.click(button("A1")); });
    expect(await screen.findByText(refusal)).toBeTruthy();
    expect((calls.find((c) => c.method === "POST")?.body as { capture: unknown }).capture).toBeNull();
    await waitFor(() => expect(screen.getByTestId("save-state").textContent).toBe("Saved"), { timeout: SAVE_DELAY_MS + 1000 });
    expect(calls.filter((c) => c.method === "PUT").some((c) => JSON.stringify(c.body).includes("issue"))).toBe(false);
    expect(window.location.pathname).toBe(PATH);
    expect(button("A1")).toBeTruthy();
  });

  it("does not offer a capture an open issue's write-up holds with no link, and offers one a done issue's names (heldBy)", async () => {
    const writeup = (id: string, captureId: string, status: string) => ({ id, project: "alpha", status, capture: captureId });
    runner({ issues: [writeup("ALPH-T9-002", "c00000000000b", "blocked"), writeup("ALPH-T9-003", "c00000000000c", "done")] });
    await screen.findByText("Runner - manual tests (DASH-D1-004)");
    fireEvent.click(toggle("A2", "Fail"));
    const shot = await within(step("A2")).findByLabelText("Screenshot for A2") as HTMLSelectElement;
    await waitFor(() => expect(Array.from(shot.options).map((o) => o.textContent)).toEqual([NO_SHOT, "older free.png"]));
    expect(shot.value).toBe("c00000000000c");
  });

  it("a mark with a finding shows <ticket> · F<n> to the Board; an issue logged before F29 keeps its chip to the Issues screen", async () => {
    runner({ marks: { A1: { state: "fail", seen: "x", fp: fp("A1"), issue: "DASH-D1-043", finding: 4 }, A2: { state: "fail", seen: "x", fp: fp("A2"), issue: "ALPH-T9-050" } } });
    await screen.findByText("Runner - manual tests (DASH-D1-004)");
    const old = within(step("A2")).getByRole("link", { name: "Open issue ALPH-T9-050" });
    expect(old.textContent).toBe("ALPH-T9-050");
    expect(old.getAttribute("href")).toBe(issueHref("alpha", "ALPH-T9-050"));
    expect(issueHref("alpha", "ALPH-T9-050")).toBe("/review/issues?project=alpha&id=ALPH-T9-050");
    expect(within(step("A2")).queryByRole("button", { name: ADD_FINDING })).toBeNull();
    const chip = within(step("A1")).getByRole("link", { name: "Open ticket DASH-D1-043" });
    expect(chip.textContent).toBe("DASH-D1-043 · F4");
    fireEvent.click(chip);
    expect(window.location.pathname + window.location.search).toBe("/board?ticket=DASH-D1-043");
  });

  it("builds the finding from the step's text without its inline marks (findingFromStep)", () => {
    const doc = parseChecklist("- [ ] **B1. Run `simplex doctor`**\n      Pass: prints **ok**.\n      Pass: and `exit 0`.\n");
    expect(findingFromStep(doc.items[0] as ChecklistItem, "ALPH-T9-001", "seen", null)).toEqual({
      step: "B1", ticket: "ALPH-T9-001", title: "Run simplex doctor", expected: "prints ok.\nand exit 0.", actual: "seen", capture: null,
    });
  });

  it("the twin export is byte-identical with and without issue and finding on a mark (R-D6)", () => {
    const doc = parseChecklist(TEXT);
    const marks = { A1: { state: "pass" as const, seen: "", fp: fp("A1") }, A2: { state: "fail" as const, seen: "it broke", fp: fp("A2") } };
    const linked = { ...marks, A2: { ...marks.A2, issue: "ALPH-T9-050", finding: 7 } };
    expect(exportReviewed(TEXT, doc, linked)).toBe(exportReviewed(TEXT, doc, marks));
    expect(exportReviewed(TEXT, doc, linked)).not.toContain("ALPH-T9-050");
  });
});
