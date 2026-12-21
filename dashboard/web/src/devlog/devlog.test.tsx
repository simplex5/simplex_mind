import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { App } from "../App";
import { TOKEN_KEY } from "../api";
import type { DevlogAnswer, DevlogChange, DevlogTicket, ProjectDevlog } from "../api/types";
import { devlogMarkdown, inputToMark, markdownHtml, markToInput } from "./model";
import { NO_CHANGES, NO_MARK } from "./DevlogScreen";
import { NO_MATCH } from "./KnownIssuesScreen";

// Devlog and Known issues (DASH-D2-003). The fixture is placeholder data shaped like GET /api/devlog.

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function ticket(id: string, over: Partial<DevlogTicket> = {}): DevlogTicket {
  return { id, title: "Title of " + id, ticket_type: "bug", status: "open", priority: "medium", subject: null, origin: null,
    created_at: "2026-11-15 10:00:00", updated_at: "2026-11-16 10:00:00", resolved_at: null, player_line: null, ...over };
}
function change(id: string, state: DevlogChange["state"], over: Partial<DevlogChange> = {}): DevlogChange {
  return { ...ticket(id, { status: state === "confirmed" ? "done" : "pending_user_verification" }), changed_at: "2026-11-17 08:00:00", state, ...over };
}

const RUN: ProjectDevlog = {
  project: "runner", prefix: "RUN", build_mark: "2026-11-16 01:46:00",
  changes: [
    change("RUN-D2-040", "confirmed", { title: "Power-up pick on left, up, right", changed_at: "2026-11-17 09:22:49" }),
    change("RUN-D2-035", "waiting", { title: "New running wind", ticket_type: "feature", changed_at: "2026-11-17 09:01:00" }),
    change("RUN-D2-031", "confirmed", { title: "The mouse keeps turning the camera", changed_at: "2026-11-17 08:01:54" }),
  ],
  known: [
    ticket("RUN-D2-037", { title: "Resolution is not a drop-down", ticket_type: "improvement" }),
    ticket("RUN-D2-038", { title: "Controller not detected in one test", priority: "high" }),
  ],
};
const QUIET: ProjectDevlog = { project: "quiet", prefix: "QT", build_mark: null, changes: [], known: [] };
const OTHER: ProjectDevlog = { project: "other", prefix: "OTH", build_mark: null, changes: [], known: [ticket("OTH-D1-001", { status: "blocked", priority: "critical" })] };
const ANSWER: DevlogAnswer = { projects: [RUN, QUIET, OTHER], errors: [] };

describe("the paste text", () => {
  it("puts fixes and other changes under their headings, then the known issues, without ids", () => {
    expect(devlogMarkdown(RUN.changes, RUN.known, false)).toBe([
      "## Changes since the last build", "",
      "### Fixed", "- Power-up pick on left, up, right", "- The mouse keeps turning the camera", "",
      "### New and changed", "- New running wind", "",
      "## Known issues", "- Resolution is not a drop-down", "- Controller not detected in one test", "",
    ].join("\n"));
  });

  it("with ids names each ticket and its state", () => {
    const text = devlogMarkdown(RUN.changes, RUN.known, true);
    expect(text).toContain("- New running wind (RUN-D2-035, waiting)");
    expect(text).toContain("- The mouse keeps turning the camera (RUN-D2-031, confirmed)");
    expect(text).toContain("- Controller not detected in one test (RUN-D2-038, open)");
  });

  it("uses the player line in place of the title when one is written", () => {
    const withLine = change("RUN-D2-031", "confirmed", { title: "Packaged build: mouse stops being detected", player_line: "The mouse keeps turning the camera in every race." });
    const text = devlogMarkdown([withLine], [], true);
    expect(text).toContain("- The mouse keeps turning the camera in every race. (RUN-D2-031, confirmed)");
    expect(text).not.toContain("Packaged build");
  });

  it("leaves out an empty part and says so when there is nothing", () => {
    expect(devlogMarkdown([], RUN.known, false)).not.toContain("Changes since");
    expect(devlogMarkdown([], [], false)).toBe("No changes since the last build and no known issues.\n");
  });

  it("turns into plain HTML with escaped text", () => {
    const html = markdownHtml("## Fixed\n- a <b> & **c**\n");
    expect(html).toBe("<h2>Fixed</h2>\n<ul><li>a &lt;b&gt; &amp; <strong>c</strong></li></ul>");
  });

  it("round-trips a build mark through the time input", () => {
    const mark = "2026-11-16 01:46:00";
    expect(inputToMark(markToInput(mark))).toBe(mark);
    expect(markToInput(null)).toBe("");
    expect(inputToMark("not a time")).toBeNull();
  });
});

interface Server { calls: { path: string; init?: RequestInit }[] }

function server(answer: DevlogAnswer): Server {
  const srv: Server = { calls: [] };
  vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
    srv.calls.push({ path, init });
    if (path === "/api/health") return json({ ok: true, version: "0.1.0", brain_root: "/b", brain_found: true });
    if (path === "/api/projects") return json([]);
    if (path === "/api/overview") return json({ open: 0, awaiting_you: 0, pending_checklists: 0, memories_active: 0, per_project: [], resume_line: null, distill_pending: 0, sweep_pending: 0 });
    if (path.startsWith("/api/sessions")) return json({ sessions: [], total: 0 });
    if (path === "/api/devlog") return json(answer);
    if (path === "/api/devlog/build") return json(RUN);
    return json({ error: "not stubbed: " + path }, 404);
  }));
  return srv;
}

function open(path: string) {
  window.history.replaceState(null, "", path);
  render(<App />);
}

beforeEach(() => {
  localStorage.setItem(TOKEN_KEY, "t");
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe("the Devlog screen", () => {
  it("shows a card per project with something in it, its changes newest first", async () => {
    server(ANSWER);
    open("/devlog");
    const card = await screen.findByTestId("devlog-runner");
    expect(screen.queryByTestId("devlog-quiet")).toBeNull();
    expect(screen.getByTestId("devlog-other")).toBeTruthy();
    const ids = within(card).getAllByTestId(/^change-RUN/).map((e) => e.dataset.testid);
    expect(ids).toEqual(["change-RUN-D2-040", "change-RUN-D2-035", "change-RUN-D2-031"]);
    expect(within(screen.getByTestId("devlog-other")).getByTestId("no-changes").textContent).toBe(NO_CHANGES);
    expect(within(screen.getByTestId("devlog-other")).getByTestId("no-mark").textContent).toBe(NO_MARK);
    expect(within(card).getByTestId("known-link").getAttribute("href")).toBe("/known-issues?project=runner");
  });

  it("filters the changes by state from the URL", async () => {
    server(ANSWER);
    open("/devlog?state=waiting");
    const card = await screen.findByTestId("devlog-runner");
    expect(within(card).getAllByTestId(/^change-RUN/).map((e) => e.dataset.testid)).toEqual(["change-RUN-D2-035"]);
  });

  it("Build now sends the mark for the project", async () => {
    const srv = server(ANSWER);
    open("/devlog");
    const card = await screen.findByTestId("devlog-runner");
    await act(async () => { fireEvent.click(within(card).getByTestId("build-mark-now")); });
    await waitFor(() => expect(srv.calls.some((c) => c.path === "/api/devlog/build")).toBe(true));
    const put = srv.calls.find((c) => c.path === "/api/devlog/build");
    expect(put?.init?.method).toBe("PUT");
    expect(JSON.parse(String(put?.init?.body))).toEqual({ project: "runner", at: "now" });
  });

  it("Copy for itch.io writes HTML and plain text without ids", async () => {
    server(ANSWER);
    const written: Record<string, string> = {};
    class Item { constructor(public items: Record<string, Blob>) {} }
    vi.stubGlobal("ClipboardItem", Item);
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: {
      write: vi.fn(async (items: Item[]) => { for (const [k, b] of Object.entries(items[0]!.items)) written[k] = await b.text(); }),
      writeText: vi.fn(),
    } });
    open("/devlog");
    const card = await screen.findByTestId("devlog-runner");
    await act(async () => { fireEvent.click(within(card).getByTestId("copy-paste")); });
    await waitFor(() => expect(written["text/plain"]).toBeDefined());
    expect(written["text/plain"]).toContain("- New running wind\n");
    expect(written["text/plain"]).not.toContain("RUN-D2");
    expect(written["text/html"]).toContain("<h3>Fixed</h3>");
  });
});

describe("the Known issues screen", () => {
  it("lists every project's known issues, critical first, and filters by project", async () => {
    server(ANSWER);
    open("/known-issues");
    await screen.findByTestId("issue-OTH-D1-001");
    expect(screen.getAllByTestId(/^issue-[A-Z]+-/).map((e) => e.dataset.testid)).toEqual(["issue-OTH-D1-001", "issue-RUN-D2-038", "issue-RUN-D2-037"]);
    cleanup();
    open("/known-issues?project=runner");
    await screen.findByTestId("issue-RUN-D2-038");
    expect(screen.queryByTestId("issue-OTH-D1-001")).toBeNull();
  });

  it("shows the player line with the title under it, and filters the rows with no line", async () => {
    const lined: DevlogAnswer = { projects: [{ ...RUN, known: [ticket("RUN-D2-037", { title: "Settings: resolution button", ticket_type: "improvement", player_line: "Resolution is not a drop-down." }), RUN.known[1]!] }], errors: [] };
    server(lined);
    open("/known-issues");
    const row = await screen.findByTestId("issue-RUN-D2-037");
    expect(within(row).getByTestId("line-text").textContent).toBe("Resolution is not a drop-down.");
    expect(within(row).getByTestId("line-title").textContent).toBe("Settings: resolution button");
    expect(within(screen.getByTestId("issue-RUN-D2-038")).getByTestId("no-line")).toBeTruthy();
    cleanup();
    open("/known-issues?line=missing");
    await screen.findByTestId("issue-RUN-D2-038");
    expect(screen.queryByTestId("issue-RUN-D2-037")).toBeNull();
  });

  it("says when no issue matches the chips", async () => {
    server(ANSWER);
    open("/known-issues?status=in_progress");
    expect((await screen.findByTestId("none-match")).textContent).toBe(NO_MATCH);
  });
});
