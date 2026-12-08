import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { App } from "../App";
import { TOKEN_KEY } from "../api";
import type { Doc, Issue, IssueList, IssueProject } from "../api/types";
import { goBack, parentOf } from "../shell/back";
import { attachBlocked, attachedTo, docReadPath, normDocPath, splitDocId } from "./model";
import { hideComments, parseInline, parseMarkdown } from "./markdownParse";
import { NO_ISSUE_LINE, PICK_DOC, SEARCH_DEBOUNCE_MS } from "./DocsScreen";
import { SETTINGS_UNREADABLE } from "../screens/states";

// Review › Docs & notes (DASH-D1-032). The api module is the real one: reads and writes go through
// fetch to the stub below, a small fake server holding the docs index, the docs' text and the issues.

interface Call { method: string; path: string; body: unknown }

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function issue(id: string, over: Partial<Issue> = {}): Issue {
  return {
    id, project: "alpha", title: "Title of " + id, severity: "minor", priority: "medium", status: "open", origin: "user_report", area: "", expected: "", actual: "",
    repro: [], capture: null, capture_path: null, pins: [], pins_fingerprint: "fp", docs: [], pinned_image_path: null,
    created_at: "2026-10-10 10:00:00", updated_at: "2026-10-10 10:00:00", notes: null, ...over,
  };
}

function doc(project: string, pathRel: string, title: string, updated: string, group: Doc["group"]): Doc {
  return { id: project + ":" + pathRel, project, group, title, path_rel: pathRel, updated };
}

const PROJECTS: IssueProject[] = [{ name: "simplex_mind", branch: "develop", commit: "aaa1111" }, { name: "alpha", branch: "feat/x", commit: "a41c9e2" }];

// the index in the server's order (group, then newest first); the texts by id
const DOCS: Doc[] = [
  doc("alpha", "docs/specs/pass-panel.md", "Pass panel layout", "2026-10-14T09:00:00Z", "Specs"),
  doc("alpha", "docs/elevation.md", "Elevation chart", "2026-10-09T09:00:00Z", "Specs"),
  doc("alpha", "notes/todo.md", "Todo", "2026-10-16T09:00:00Z", "Notes"),
  doc("simplex_mind", "README.md", "simplex_mind", "2026-10-15T09:00:00Z", "Records"),
  doc("alpha", "CHANGELOG.md", "Changelog", "2026-10-01T09:00:00Z", "Records"),
  doc("alpha", "sessions/2026-10-17.md", "Session of the 17th", "2026-10-17T09:00:00Z", "Session logs"),
];
const TEXTS: Record<string, string> = {
  "alpha:docs/specs/pass-panel.md": "# Pass panel layout\n\n## Layout\n\nThe header row holds the **countdown**. See [the ADR](https://example.com/adr) and [local](../x.md).\n\n- one\n- two\n\n<script>alert(1)</script>\n<!-- src: hidden note -->\n",
  "alpha:docs/elevation.md": "# Elevation chart\n\nY axis 0-90.\n",
  "alpha:notes/todo.md": "# Todo\n\nRemember the countdown.\n",
};

interface Server {
  docs: Doc[];
  issues: Issue[];
  calls: Call[];
  /** Answer POST /api/docs/open yourself (return undefined for the default: opened). */
  open?: () => Response | undefined;
  /** Hold the issues' answer until released (the Attached chips wait for it). */
  issuesHeld?: Promise<void>;
  /** GET /api/settings settings_error: why data/settings.json (doc_globs) cannot be read. */
  settingsError?: string;
}

/** The server's search (server/docs.py search): every word in title, path or text; title hits, then path, then text. */
function search(docs: Doc[], q: string): Doc[] {
  const words = q.toLowerCase().split(/\s+/).filter(Boolean);
  const rank = (d: Doc): { n: number; match: NonNullable<Doc["match"]> } | null => {
    const t = d.title.toLowerCase(), p = d.path_rel.toLowerCase(), x = (TEXTS[d.id] ?? "").toLowerCase();
    if (words.every((w) => t.includes(w))) return { n: 0, match: "title" };
    if (words.every((w) => t.includes(w) || p.includes(w))) return { n: 1, match: "path" };
    if (words.every((w) => t.includes(w) || p.includes(w) || x.includes(w))) return { n: 2, match: "text" };
    return null;
  };
  const hits: { d: Doc; r: { n: number; match: NonNullable<Doc["match"]> } }[] = [];
  for (const d of docs) {
    const r = rank(d);
    if (r) hits.push({ d, r });
  }
  return hits.sort((a, b) => a.r.n - b.r.n).map((h) => ({ ...h.d, match: h.r.match }));
}

function stub(srv: Server): void {
  vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const body = typeof init?.body === "string" ? JSON.parse(init.body) as Record<string, unknown> : undefined;
    srv.calls.push({ method, path, body });
    if (path === "/api/health") return json({ ok: true, version: "0.1.0", brain_root: "/b", brain_found: true });
    if (path === "/api/projects") return json([]);
    if (path === "/api/overview") return json({ open: 0, awaiting_you: 0, pending_checklists: 0, memories_active: 0, per_project: [], resume_line: null, distill_pending: 0, sweep_pending: 0 });
    if (method === "GET" && (path === "/api/docs" || path.startsWith("/api/docs?"))) {
      const q = new URLSearchParams(path.split("?")[1] ?? "").get("q");
      return json(q ? search(srv.docs, q) : srv.docs);
    }
    const read = /^\/api\/docs\/([^/]+)\/([^/?]+)/.exec(path);
    if (method === "GET" && read) {
      const id = decodeURIComponent(read[1] as string) + ":" + decodeURIComponent(read[2] as string);
      const d = srv.docs.find((x) => x.id === id);
      return d ? json({ ...d, sha256: "a".repeat(64), text: TEXTS[id] ?? "" }) : json({ error: "not in the docs index" }, 404);
    }
    if (method === "POST" && path === "/api/docs/open") return srv.open?.() ?? json({ opened: body?.path_rel });
    if (method === "GET" && path === "/api/issues") {
      if (srv.issuesHeld) await srv.issuesHeld;
      return json({ issues: srv.issues, projects: PROJECTS } satisfies IssueList);
    }
    const one = /^\/api\/issues\/([^/?]+)$/.exec(path);
    if (one) {
      const id = decodeURIComponent(one[1] as string);
      if (method === "PATCH") srv.issues = srv.issues.map((i) => (i.id === id ? { ...i, ...(body as Partial<Issue>) } : i));
      const found = srv.issues.find((i) => i.id === id);
      return found ? json(found) : json({ error: "not found" }, 404);
    }
    if (path === "/api/captures") return json([]);
    if (path === "/api/settings") return json({ watch_folder: "/w", watch_folder_display: "/w", watch_folder_exists: true, circle_limit: {}, settings_error: srv.settingsError ?? null });
    return json([]);
  }));
}

function server(issues: Issue[] = [], docs: Doc[] = DOCS): Server {
  const srv: Server = { docs, issues, calls: [] };
  stub(srv);
  return srv;
}

function open(path: string) {
  window.history.replaceState(null, "", path);
  render(<App />);
}

const query = () => new URLSearchParams(window.location.search);
const rowIds = () => screen.queryAllByTestId(/^doc-row-/).map((r) => r.getAttribute("data-testid")?.slice("doc-row-".length));
const headings = () => screen.queryAllByTestId(/^doc-group-/).map((g) => g.getAttribute("data-testid")?.slice("doc-group-".length));
const patches = (srv: Server) => srv.calls.filter((c) => c.method === "PATCH");

beforeEach(() => {
  window.localStorage.setItem(TOKEN_KEY, "tok-9");
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  window.localStorage.clear();
  window.history.replaceState(null, "", "/");
});

describe("the markdown reader (a small safe one)", () => {
  it("reads headings, paragraphs, lists, code, quotes, tables and rules; comments are left out", () => {
    const blocks = parseMarkdown([
      "# Title", "", "Para one", "goes on.", "<!-- a note -->", "", "## Sub ##", "- a", "  more of a", "* b", "", "3. three", "4) four", "",
      "```", "# not a heading", "<b>raw</b>", "```", "> quoted", "> on", "", "| A | B |", "|---|---|", "| 1 | x \\| y |", "", "---", "after",
    ].join("\n"));
    expect(blocks).toEqual([
      { type: "h", level: 1, text: "Title" },
      { type: "p", text: "Para one goes on." },
      { type: "h", level: 2, text: "Sub" },
      { type: "ul", items: ["a more of a", "b"] },
      { type: "ol", start: 3, items: ["three", "four"] },
      { type: "code", text: "# not a heading\n<b>raw</b>" },
      { type: "quote", text: "quoted on" },
      { type: "table", rows: [["A", "B"], ["1", "x | y"]] },
      { type: "hr" },
      { type: "p", text: "after" },
    ]);
  });

  it("keeps a comment marker in inline code: CLAUDE.md's checklist-protocol src line (review F1)", () => {
    // ~/projects/simplex_mind/CLAUDE.md, Checklist Authoring Protocol rule 4, as it stands
    const claude = [
      "4. **Quoted output comes from code**, cited `<!-- src: File.py symbol -->` beside it — never",
      "   from memory of what the tool used to print.",
    ].join("\n");
    const blocks = parseMarkdown(claude);
    expect(blocks).toEqual([{ type: "ol", start: 4, items: ["**Quoted output comes from code**, cited `<!-- src: File.py symbol -->` beside it — never from memory of what the tool used to print."] }]);
    const item = (blocks[0] as { items: string[] }).items[0] as string;
    expect(parseInline(item).find((p) => p.kind === "code")).toEqual({ kind: "code", text: "<!-- src: File.py symbol -->" });
    expect(parseMarkdown("cited `<!-- src: File.py symbol -->` beside it")).toEqual([{ type: "p", text: "cited `<!-- src: File.py symbol -->` beside it" }]);
  });

  it("reads code spans the CommonMark way, as the checklist runner does (DASH-D1-051)", () => {
    expect(parseInline("a `one` b")).toEqual([{ kind: "text", text: "a " }, { kind: "code", text: "one" }, { kind: "text", text: " b" }]);
    expect(parseInline("a ``two`` b")).toEqual([{ kind: "text", text: "a " }, { kind: "code", text: "two" }, { kind: "text", text: " b" }]);
    // a span holding a backtick, and one holding <!--
    expect(parseInline("run `` ` `` here")).toEqual([{ kind: "text", text: "run " }, { kind: "code", text: "`" }, { kind: "text", text: " here" }]);
    expect(parseInline("``echo '<!--'`` and **bold**")).toEqual([{ kind: "code", text: "echo '<!--'" }, { kind: "text", text: " and " }, { kind: "strong", text: "bold" }]);
    // an unmatched run is text
    expect(parseInline("a ``b` c")).toEqual([{ kind: "text", text: "a ``b` c" }]);
  });

  it("an unclosed <!-- in inline code or prose hides nothing: the rest of the doc is shown (review F1)", () => {
    expect(parseMarkdown("Intro\n\nStart a comment with `<!--` in HTML.\n\n## Next section\n\nMore text.")).toEqual([
      { type: "p", text: "Intro" },
      { type: "p", text: "Start a comment with `<!--` in HTML." },
      { type: "h", level: 2, text: "Next section" },
      { type: "p", text: "More text." },
    ]);
    // in prose, not closed before its paragraph ends: shown as written
    expect(parseMarkdown("A <!-- never closed\nstill this paragraph\n\n# After\nthen --> here")).toEqual([
      { type: "p", text: "A <!-- never closed still this paragraph" },
      { type: "h", level: 1, text: "After" },
      { type: "p", text: "then --> here" },
    ]);
  });

  it("a comment at a line's start runs to its --> whatever the blank lines, as server/docs.py reads it (DASH-D1-032 F3)", () => {
    const block = ["<!--", "# Old title", "", "Old paragraph", "", "```", "old code", "```", "--> kept", "# Real title"];
    expect(hideComments(block)).toEqual([null, null, null, null, null, null, null, null, " kept", "# Real title"]);
    expect(parseMarkdown(block.join("\n"))).toEqual([{ type: "p", text: "kept" }, { type: "h", level: 1, text: "Real title" }]);
    expect(hideComments(["   <!-- three spaces", "", "-->", "x"])).toEqual([null, null, null, "x"]);
    // not at the line's start (four spaces is code; text before it): its paragraph only, as before
    expect(hideComments(["    <!-- a", "", "-->"])).toEqual(["    <!-- a", "", "-->"]);
    expect(hideComments(["A <!-- b", "", "-->"])).toEqual(["A <!-- b", "", "-->"]);
    // with no --> after it at all it hides nothing
    expect(hideComments(["<!-- never closed", "", "# Real title"])).toEqual(["<!-- never closed", "", "# Real title"]);
  });

  it("comment lines inside a ~~~ or ``` fence stay; a comment closed later in its paragraph is hidden (review F1)", () => {
    expect(parseMarkdown("~~~html\n<!-- a\nb -->\n<p>x</p>\n~~~")).toEqual([{ type: "code", text: "<!-- a\nb -->\n<p>x</p>", lang: "html" }]);
    expect(parseMarkdown("```\n<!-- c -->\n```")).toEqual([{ type: "code", text: "<!-- c -->" }]);
    expect(parseMarkdown("Before <!-- one\ntwo\nthree --> after\nnext line")).toEqual([{ type: "p", text: "Before after next line" }]);
    expect(hideComments(["x <!-- a --> y <!-- b --> z", "<!-- whole line -->", "`<!--` and <!-- c -->"])).toEqual(["x  y  z", null, "`<!--` and"]);
  });

  it("makes links only of http, https and mailto; an image or any other target is its text", () => {
    expect(parseInline("see [ADR](https://x.io/a) and [me](mailto:a@b.c)")).toEqual([
      { kind: "text", text: "see " }, { kind: "link", text: "ADR", href: "https://x.io/a" }, { kind: "text", text: " and " }, { kind: "link", text: "me", href: "mailto:a@b.c" },
    ]);
    const parts = parseInline("[bad](javascript:void) [rel](../a.md) ![img](https://x.io/i.png)");
    expect(parts.every((p) => p.kind === "text")).toBe(true);
    expect(parts.map((p) => p.text).join("")).toBe("bad rel img");
    expect(parseInline("`a*b*` **bold** *em* snake_case_name a*b")).toEqual([
      { kind: "code", text: "a*b*" }, { kind: "text", text: " " }, { kind: "strong", text: "bold" }, { kind: "text", text: " " }, { kind: "em", text: "em" },
      { kind: "text", text: " snake_case_name a*b" },
    ]);
  });
});

describe("model", () => {
  it("splits an id, builds the read path as one segment, and normalises a doc path", () => {
    expect(splitDocId("alpha:docs/a:b.md")).toEqual({ project: "alpha", path_rel: "docs/a:b.md" });
    expect(splitDocId("nocolon")).toBeNull();
    expect(docReadPath("alpha", "docs/specs/a b.md")).toBe("/api/docs/alpha/docs%2Fspecs%2Fa%20b.md");
    expect(normDocPath("./docs//x/../a.md")).toBe("docs/a.md");
  });

  it("an issue names a doc of its own project only, however the path is written", () => {
    const d = { project: "alpha", path_rel: "docs/a.md" };
    expect(attachedTo(d, [issue("A-1", { docs: ["./docs/a.md"] }), issue("A-2", { docs: ["docs/b.md"] }), issue("S-1", { project: "simplex_mind", docs: ["docs/a.md"] })])).toEqual(["A-1"]);
  });

  it("says why Attach cannot run", () => {
    const d = { project: "alpha", path_rel: "docs/a.md" };
    expect(attachBlocked(d, null, null, true)).toContain("No current issue");
    expect(attachBlocked(d, "A-9", null, false)).toBe("Loading A-9");
    expect(attachBlocked(d, "A-9", null, true)).toBe("No issue A-9");
    expect(attachBlocked(d, "S-1", issue("S-1", { project: "simplex_mind" }), true)).toBe("S-1 is in simplex_mind; this doc is in alpha");
    expect(attachBlocked(d, "A-1", issue("A-1"), true)).toBeNull();
  });

  it("Back from an open doc goes to the list with its search and filters (parentOf)", () => {
    expect(parentOf("/review/docs", "?q=pass&group=specs&doc=alpha%3Adocs%2Fa.md")).toBe("/review/docs?q=pass&group=specs");
    expect(parentOf("/review/docs", "?q=pass")).toBeNull();
  });
});

describe("Docs & notes: the list", () => {
  it("is in the SideNav's REVIEW group and lights up at /review/docs", async () => {
    server();
    open("/overview");
    await act(async () => { screen.getByRole("button", { name: "Docs & notes" }).click(); });
    expect(window.location.pathname).toBe("/review/docs");
    expect(screen.getByRole("button", { name: "Docs & notes" }).className).toContain("spx-sidenav__item--active");
    expect(screen.getByTestId("topbar-line").textContent).toBe('READY. LOAD "Review/Docs & notes",8,1');
    await screen.findByTestId("doc-row-alpha:notes/todo.md");
    expect(screen.getByTestId("no-doc").textContent).toBe(PICK_DOC);
    expect(screen.getByTestId("docs-head").textContent).toBe(NO_ISSUE_LINE);
  });

  it("groups SPECS, NOTES, RECORDS, SESSION LOGS, each row its title and path, newest first by default", async () => {
    server();
    open("/review/docs");
    await screen.findByTestId("doc-row-alpha:notes/todo.md");
    expect(headings()).toEqual(["Specs", "Notes", "Records", "Session logs"]);
    expect(rowIds()).toEqual([
      "alpha:docs/specs/pass-panel.md", "alpha:docs/elevation.md", "alpha:notes/todo.md", "simplex_mind:README.md", "alpha:CHANGELOG.md", "alpha:sessions/2026-10-17.md",
    ]);
    const row = screen.getByTestId("doc-row-alpha:docs/elevation.md");
    expect(row.textContent).toBe("Elevation chartalpha · docs/elevation.md");
    expect(screen.getByTestId("docs-toolbar").textContent).toContain("6 of 6 docs");
  });

  it("says when data/settings.json cannot be read: every project's docs are then indexed by the defaults (slice 3 review M1)", async () => {
    const srv = server();
    open("/review/docs");
    await screen.findByTestId("doc-row-alpha:notes/todo.md");
    await waitFor(() => expect(srv.calls.some((c) => c.path === "/api/settings")).toBe(true));
    expect(screen.queryByTestId("settings-error")).toBeNull();
    cleanup();
    const reason = "/d/data/settings.json is not valid JSON (Expecting value): fix it by hand or remove it; until then the dashboard uses the defaults and saves nothing to it";
    server().settingsError = reason;
    open("/review/docs");
    expect((await screen.findByTestId("settings-error")).textContent).toBe(SETTINGS_UNREADABLE + reason);
  });

  it("sorts by Title and Path, each way, in the URL", async () => {
    server();
    open("/review/docs");
    await screen.findByTestId("doc-row-alpha:notes/todo.md");
    fireEvent.change(screen.getByLabelText("Sort"), { target: { value: "title" } });
    expect(query().get("sort")).toBe("title");
    await waitFor(() => expect(rowIds().slice(0, 2)).toEqual(["alpha:docs/elevation.md", "alpha:docs/specs/pass-panel.md"]));
    expect(rowIds().slice(3, 5)).toEqual(["alpha:CHANGELOG.md", "simplex_mind:README.md"]);
    fireEvent.click(screen.getByTestId("sort-dir"));
    expect(query().get("dir")).toBe("desc");
    await waitFor(() => expect(rowIds().slice(0, 2)).toEqual(["alpha:docs/specs/pass-panel.md", "alpha:docs/elevation.md"]));
    fireEvent.change(screen.getByLabelText("Sort"), { target: { value: "path" } });
    expect(query().get("dir")).toBeNull();   // a new sort starts in its own direction
    await waitFor(() => expect(rowIds().slice(3, 5)).toEqual(["alpha:CHANGELOG.md", "simplex_mind:README.md"]));
    fireEvent.change(screen.getByLabelText("Sort"), { target: { value: "updated" } });
    fireEvent.click(screen.getByTestId("sort-dir"));
    expect(query().get("dir")).toBe("asc");
    await waitFor(() => expect(rowIds().slice(0, 2)).toEqual(["alpha:docs/elevation.md", "alpha:docs/specs/pass-panel.md"]));
  });

  it("filters by Group, Project and Attached, in the URL; Attached waits for the issues", async () => {
    let release = () => {};
    const srv = server([issue("ALPH-1", { docs: ["docs/elevation.md"] })]);
    srv.issuesHeld = new Promise((r) => { release = r; });
    open("/review/docs");
    await screen.findByTestId("doc-row-alpha:notes/todo.md");
    expect(screen.getByTestId("filter-pending-attached").textContent).toBe("Waiting for the issues");
    fireEvent.click(screen.getByRole("button", { name: "Add Group Specs" }));
    expect(query().get("group")).toBe("specs");
    fireEvent.click(screen.getByRole("button", { name: "Add Group Session logs" }));
    expect(query().get("group")).toBe("specs,sessions");
    await waitFor(() => expect(headings()).toEqual(["Specs", "Session logs"]));
    fireEvent.click(screen.getByRole("button", { name: "Add Project simplex_mind" }));
    await waitFor(() => expect(rowIds()).toEqual([]));
    expect(screen.getByTestId("empty").textContent).toBe("No docs match these filters");
    fireEvent.click(screen.getByRole("button", { name: "Remove Project simplex_mind" }));
    fireEvent.click(screen.getByRole("button", { name: "Add Project alpha" }));
    expect(query().get("project")).toBe("alpha");
    // one project chosen: the rows drop the project name
    await waitFor(() => expect(screen.getByTestId("doc-row-alpha:docs/elevation.md").textContent).toBe("Elevation chartdocs/elevation.md"));
    await act(async () => { release(); });
    fireEvent.click(await screen.findByRole("button", { name: "Add Attached To an issue" }));
    expect(query().get("attached")).toBe("yes");
    await waitFor(() => expect(rowIds()).toEqual(["alpha:docs/elevation.md"]));
    fireEvent.click(screen.getByRole("button", { name: "Remove Attached To an issue" }));
    fireEvent.click(screen.getByRole("button", { name: "Add Attached Not attached" }));
    await waitFor(() => expect(rowIds()).toEqual(["alpha:docs/specs/pass-panel.md", "alpha:sessions/2026-10-17.md"]));
  });

  it("Clear all wins over a search still waiting in its debounce (DASH-D1-064)", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    server();
    open("/review/docs?attached=no&sort=updated");
    await screen.findByTestId("doc-list");
    fireEvent.change(screen.getByLabelText("Search docs"), { target: { value: "countdown" } });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Clear all filters" })); });
    await act(async () => { vi.advanceTimersByTime(SEARCH_DEBOUNCE_MS + 100); });
    expect(Object.fromEntries(query())).toEqual({ sort: "updated" });
    expect((screen.getByLabelText("Search docs") as HTMLInputElement).value).toBe("");
  });

  it("searches on the server after a pause, ?q= in the URL; title hits come first whatever the sort", async () => {
    const old = doc("alpha", "docs/panels/old.md", "Old", "2026-01-01T00:00:00Z", "Specs");
    const srv = server([], [...DOCS, old]);
    open("/review/docs?sort=updated&dir=asc");
    await screen.findByTestId("doc-row-alpha:notes/todo.md");
    // oldest first: old.md leads the Specs group
    expect(rowIds()[0]).toBe("alpha:docs/panels/old.md");
    fireEvent.change(screen.getByLabelText("Search docs"), { target: { value: "countdown" } });
    expect(query().get("q")).toBeNull();
    await waitFor(() => expect(query().get("q")).toBe("countdown"), { timeout: SEARCH_DEBOUNCE_MS + 1000 });
    expect(srv.calls.some((c) => c.path === "/api/docs?q=countdown")).toBe(true);
    await waitFor(() => expect(rowIds()).toEqual(["alpha:docs/specs/pass-panel.md", "alpha:notes/todo.md"]));
    // "panel": pass-panel.md is a title hit, old.md a path hit; the title hit leads although old.md is older
    fireEvent.change(screen.getByLabelText("Search docs"), { target: { value: "panel" } });
    await waitFor(() => expect(query().get("q")).toBe("panel"), { timeout: SEARCH_DEBOUNCE_MS + 1000 });
    await waitFor(() => expect(rowIds()).toEqual(["alpha:docs/specs/pass-panel.md", "alpha:docs/panels/old.md"]));
    expect(query().get("sort")).toBe("updated");
    expect(query().get("dir")).toBe("asc");
    fireEvent.change(screen.getByLabelText("Search docs"), { target: { value: "nothing-here" } });
    await waitFor(() => expect(screen.getByTestId("empty").textContent).toBe("No docs match nothing-here"), { timeout: SEARCH_DEBOUNCE_MS + 1000 });
  });
});

describe("Docs & notes: the reader", () => {
  it("opens a doc as a history step: path, updated, group, attached, title and the rendered markdown; Back returns to the list", async () => {
    server([issue("ALPH-1", { docs: ["docs/specs/pass-panel.md"] }), issue("ALPH-2", { docs: ["./docs/specs/pass-panel.md"] })]);
    open("/review/docs?group=specs");
    fireEvent.click(await screen.findByTestId("doc-row-alpha:docs/specs/pass-panel.md"));
    expect(query().get("doc")).toBe("alpha:docs/specs/pass-panel.md");
    expect(query().get("group")).toBe("specs");
    const reader = await screen.findByTestId("doc-reader");
    expect(within(reader).getByText("docs/specs/pass-panel.md").style.textTransform).toBe("none");
    expect(screen.getByTestId("doc-updated").textContent).toMatch(/^Updated 2026-10-1[45] \d\d:\d\d$/);
    expect(screen.getByTestId("doc-group").textContent).toBe("Specs");
    await waitFor(() => expect(screen.getByTestId("doc-attached").textContent).toBe("Attached to ALPH-1, ALPH-2"));
    expect(within(reader).getByRole("heading", { level: 2 }).textContent).toBe("Pass panel layout");
    const body = screen.getByTestId("doc-body");
    // the title heading is shown once, above; the body's ## Layout is a heading of its own
    expect(within(body).queryByText("Pass panel layout")).toBeNull();
    expect(within(body).getByText("Layout")).toBeTruthy();
    expect(within(body).getByText("countdown").tagName).toBe("STRONG");
    const link = within(body).getByRole("link", { name: "the ADR" }) as HTMLAnchorElement;
    expect(link.getAttribute("href")).toBe("https://example.com/adr");
    expect(link.target).toBe("_blank");
    expect(link.rel).toBe("noopener noreferrer");
    expect(within(body).queryByRole("link", { name: "local" })).toBeNull();
    expect(body.querySelectorAll("li")).toHaveLength(2);
    // raw HTML is text, never markup; a comment is not shown
    expect(body.querySelector("script")).toBeNull();
    expect(body.textContent).toContain("<script>alert(1)</script>");
    expect(body.textContent).not.toContain("hidden note");
    await act(async () => { goBack(); });
    await waitFor(() => expect(query().get("doc")).toBeNull());
    expect(query().get("group")).toBe("specs");
    expect(screen.getByTestId("no-doc")).toBeTruthy();
  });

  it("Attach is disabled with a title when there is no current issue, and for an issue of another project", async () => {
    server([issue("SIMP-1", { project: "simplex_mind" })]);
    open("/review/docs?doc=alpha%3Adocs%2Felevation.md");
    const attach = await screen.findByTestId("attach") as HTMLButtonElement;
    expect(attach.textContent).toBe("Attach to issue");
    expect(attach.disabled).toBe(true);
    expect(attach.title).toContain("No current issue");
    expect(screen.getByTestId("doc-attached").textContent).toBe("Not attached");
    act(() => { window.history.replaceState(null, "", "/review/docs?doc=alpha%3Adocs%2Felevation.md&issue=SIMP-1"); window.dispatchEvent(new PopStateEvent("popstate")); });
    await waitFor(() => expect((screen.getByTestId("attach") as HTMLButtonElement).title).toBe("SIMP-1 is in simplex_mind; this doc is in alpha"));
    expect((screen.getByTestId("attach") as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByTestId("docs-head").textContent).toBe("Current issue SIMP-1 · Title of SIMP-1");
  });

  it("Attach to <issue> adds the doc to the issue's Context through its PATCH, keeping the docs it has", async () => {
    const srv = server([issue("ALPH-1", { docs: ["docs/old.md"] })]);
    open("/review/docs?issue=ALPH-1&doc=alpha%3Anotes%2Ftodo.md");
    const attach = await screen.findByTestId("attach") as HTMLButtonElement;
    await waitFor(() => expect(attach.disabled).toBe(false));
    expect(attach.textContent).toBe("Attach to ALPH-1");
    // the issue changed since the last poll: the PATCH builds on the issue as stored now
    srv.issues = [issue("ALPH-1", { docs: ["docs/old.md", "docs/newer.md"] })];
    fireEvent.click(attach);
    await waitFor(() => expect(patches(srv).map((c) => [c.path, c.body])).toEqual([["/api/issues/ALPH-1", { docs: ["docs/old.md", "docs/newer.md", "notes/todo.md"] }]]));
    expect(await screen.findByText("notes/todo.md attached to ALPH-1")).toBeTruthy();
    await waitFor(() => expect(screen.getByTestId("doc-attached").textContent).toBe("Attached to ALPH-1"));
    expect(screen.getByRole("button", { name: "Attached to ALPH-1" })).toHaveProperty("disabled", true);
    // nothing else was written: no write but the one PATCH
    expect(srv.calls.filter((c) => c.method !== "GET")).toHaveLength(1);
  });

  it("Open in editor posts the project and path; a refusal (501 off Linux) is a danger toast with the server's words", async () => {
    const srv = server();
    open("/review/docs?doc=alpha%3Adocs%2Felevation.md");
    fireEvent.click(await screen.findByRole("button", { name: "Open in editor" }));
    await waitFor(() => expect(srv.calls.filter((c) => c.method === "POST").map((c) => [c.path, c.body])).toEqual([["/api/docs/open", { project: "alpha", path_rel: "docs/elevation.md" }]]));
    expect(await screen.findByText("Opening docs/elevation.md")).toBeTruthy();
    srv.open = () => json({ error: "Open in editor runs xdg-open, which this machine (darwin) does not have" }, 501);
    fireEvent.click(screen.getByRole("button", { name: "Open in editor" }));
    expect(await screen.findByText("Open in editor runs xdg-open, which this machine (darwin) does not have")).toBeTruthy();
  });

  it("a doc not in the index shows the server's refusal", async () => {
    server();
    open("/review/docs?doc=alpha%3Asrc%2Fx.md");
    expect((await screen.findByTestId("error-note")).textContent).toContain("not in the docs index");
  });
});
