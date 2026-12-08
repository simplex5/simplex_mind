import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { App } from "../App";
import type { Doc } from "../api/types";
import { CONCEPT_LIST_COLLAPSED_KEY } from "../concepts/ConceptsScreen";
import { NO_RESEARCH, PICK_FILE, READER_MAX_WIDTH, RESEARCH_LIST_COLLAPSED_KEY } from "./ResearchScreen";
import { FRAME_POLICY, framedHtml, researchReadPath } from "./model";

// Research (DASH-D1-082), and the collapsible list it shares with Concepts. The api module is the real
// one: reads go through fetch to the stub below, a small fake server holding the indexes and the texts.

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function doc(project: string, pathRel: string, title: string, updated: string): Doc {
  return { id: project + ":" + pathRel, project, group: "Records", title, path_rel: pathRel, updated };
}

const FILES: Doc[] = [
  doc("start_business", "research/money.md", "Money", "2026-11-19T04:09:00Z"),
  doc("start_business", "research/entity-options.html", "LLC, S-corp and the other options", "2026-11-18T23:23:00Z"),
  doc("florida_property_tax", "research/background/ballot.md", "Ballot history", "2026-10-01T10:00:00Z"),
];
const PAGE = "<!DOCTYPE html><html><head><title>LLC</title><script>alert(1)</script></head><body><h1>Options</h1></body></html>";
const TEXTS: Record<string, string> = {
  "start_business:research/money.md": "# Money\n\nBanks and cards.\n",
  "start_business:research/entity-options.html": PAGE,
};
const CONCEPTS: Doc[] = [doc("start_business", "concepts/roles.md", "Company roles", "2026-11-19T04:00:00Z")];

function stub(files: Doc[]): string[] {
  const calls: string[] = [];
  vi.stubGlobal("fetch", vi.fn(async (path: string) => {
    calls.push(path);
    if (path === "/api/health") return json({ ok: true, version: "0.1.0", brain_root: "/b", brain_found: true });
    if (path === "/api/overview") return json({ open: 0, awaiting_you: 0, pending_checklists: 0, memories_active: 0, per_project: [], resume_line: null, distill_pending: 0, sweep_pending: 0 });
    if (path === "/api/research") return json(files);
    if (path === "/api/concepts") return json(CONCEPTS);
    const read = /^\/api\/(research|concepts)\/([^/]+)\/([^/?]+)/.exec(path);
    if (read) {
      const id = decodeURIComponent(read[2] as string) + ":" + decodeURIComponent(read[3] as string);
      const d = [...files, ...CONCEPTS].find((x) => x.id === id);
      return d ? json({ ...d, sha256: "a".repeat(64), text: TEXTS[id] ?? "# " + d.title + "\n" }) : json({ error: "not in the research index" }, 404);
    }
    return json([]);
  }));
  return calls;
}

const setWidth = (w: number) => Object.defineProperty(window, "innerWidth", { configurable: true, writable: true, value: w });

function open(path: string, width = 1500) {
  setWidth(width);
  window.history.replaceState(null, "", path);
  render(<App />);
}

const rowIds = () => screen.queryAllByTestId(/^research-row-/).map((r) => r.getAttribute("data-testid")?.slice("research-row-".length));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.localStorage.clear();
});

describe("Research", () => {
  it("is in the side bar and lists every project's research files, newest first", async () => {
    stub(FILES);
    open("/research");
    await waitFor(() => expect(rowIds()).toHaveLength(3));
    expect(rowIds()).toEqual(["start_business:research/money.md", "start_business:research/entity-options.html", "florida_property_tax:research/background/ballot.md"]);
    expect(screen.getByText("Research", { selector: "h1" })).toBeTruthy();
    expect(screen.getByRole("button", { name: /^Research/ })).toBeTruthy();   // the side bar item
    expect(screen.getByTestId("no-research").textContent).toContain(PICK_FILE);
    expect(screen.getByTestId("research-count").textContent).toBe("3 of 3 files");
  });

  it("filters projects out from the URL, and the chips count each project's files", async () => {
    stub(FILES);
    open("/research?project=florida_property_tax");
    await waitFor(() => expect(rowIds()).toEqual(["florida_property_tax:research/background/ballot.md"]));
    expect(screen.getByTestId("research-count").textContent).toBe("1 of 3 files");
    expect(screen.getAllByTestId("research-path").map((p) => p.textContent?.startsWith("research/background/ballot.md"))).toEqual([true]);
    expect(screen.getByRole("button", { name: /Project start_business/ }).textContent).toContain("2");
  });

  it("filters by format and sorts by project from the URL", async () => {
    stub(FILES);
    open("/research?format=md&sort=project&dir=asc");
    await waitFor(() => expect(rowIds()).toHaveLength(2));
    expect(rowIds()).toEqual(["florida_property_tax:research/background/ballot.md", "start_business:research/money.md"]);
  });

  it("opens a Markdown file into the URL and reads it", async () => {
    const calls = stub(FILES);
    open("/research");
    await waitFor(() => expect(rowIds()).toHaveLength(3));
    fireEvent.click(screen.getByTestId("research-row-start_business:research/money.md"));
    expect(new URLSearchParams(window.location.search).get("file")).toBe("start_business:research/money.md");
    const reader = await screen.findByTestId("research-reader");
    await waitFor(() => expect(within(reader).getByText("Banks and cards.")).toBeTruthy());
    expect(reader.style.maxWidth).toBe(READER_MAX_WIDTH + "px");
    expect(calls.some((c) => c.startsWith(researchReadPath("start_business", "research/money.md")))).toBe(true);
  });

  it("shows a web page in a sandboxed frame with no scripts, a policy that fetches nothing, and links to new tabs", async () => {
    stub(FILES);
    open("/research?file=" + encodeURIComponent("start_business:research/entity-options.html"));
    const frame = await screen.findByTestId("research-frame");
    expect(frame.getAttribute("sandbox")).toBe("allow-popups allow-popups-to-escape-sandbox");
    expect(frame.getAttribute("sandbox")).not.toMatch(/allow-scripts|allow-same-origin|allow-forms|allow-top-navigation/);
    const srcdoc = frame.getAttribute("srcdoc") ?? "";
    expect(srcdoc.indexOf("Content-Security-Policy")).toBeLessThan(srcdoc.indexOf("<script>"));
    expect(srcdoc).toContain(FRAME_POLICY);
    expect(srcdoc.indexOf('<base target="_blank">')).toBeLessThan(srcdoc.indexOf("<title>"));
    expect(screen.getByTestId("research-reader").style.maxWidth).toBe("none");
  });

  it("says where research comes from when there is none", async () => {
    stub([]);
    open("/research");
    await waitFor(() => expect(screen.getByText(NO_RESEARCH)).toBeTruthy());
  });
});

describe("framedHtml", () => {
  it("puts the policy first in the head, or first of all when there is no head", () => {
    expect(framedHtml("<html><HEAD lang=x><title>t</title></HEAD></html>")).toMatch(/^<html><HEAD lang=x><meta http-equiv="Content-Security-Policy"[^>]+><base target="_blank"><title>/);
    expect(framedHtml("<p>bare</p>")).toMatch(/^<meta http-equiv="Content-Security-Policy"[^>]+><base target="_blank"><p>bare<\/p>$/);
    expect(framedHtml("<header>not a head</header>")).toMatch(/^<meta /);
  });
});

describe("the collapsible list (Research and Concepts)", () => {
  it.each([
    ["/research", "research-list", RESEARCH_LIST_COLLAPSED_KEY, "Hide the research files list"],
    ["/concepts", "concept-list", CONCEPT_LIST_COLLAPSED_KEY, "Hide the concepts list"],
  ])("%s: the toggle collapses the list to a rail and back, saving each choice", async (path, list, key, hide) => {
    stub(FILES);
    open(path);
    await waitFor(() => expect(screen.getByTestId(list).children.length).toBeGreaterThan(0));
    const toggle = screen.getByRole("button", { name: hide });
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    fireEvent.click(toggle);
    expect(screen.getByTestId(list).hidden).toBe(true);
    expect(window.localStorage.getItem(key)).toBe("1");
    const show = screen.getByRole("button", { name: hide.replace("Hide", "Show") });
    expect(show.getAttribute("aria-expanded")).toBe("false");
    fireEvent.click(show);
    expect(screen.getByTestId(list).hidden).toBe(false);
    expect(window.localStorage.getItem(key)).toBe("0");
  });

  it("starts collapsed after a reload, and the open reader then takes the full width", async () => {
    window.localStorage.setItem(CONCEPT_LIST_COLLAPSED_KEY, "1");
    stub(FILES);
    open("/concepts?concept=" + encodeURIComponent("start_business:concepts/roles.md"));
    const reader = await screen.findByTestId("concept-reader");
    expect(screen.getByTestId("concept-list").hidden).toBe(true);
    expect(screen.getByTestId("concept-list-panel").getAttribute("data-collapsed")).toBe("true");
    expect(reader.style.maxWidth).toBe("none");
  });

  it("stacked above the reader on a narrow window, it collapses to its head row", async () => {
    stub(FILES);
    open("/research", 900);
    await waitFor(() => expect(rowIds()).toHaveLength(3));
    fireEvent.click(screen.getByRole("button", { name: "Hide the research files list" }));
    expect(screen.getByTestId("research-list").hidden).toBe(true);
    expect(screen.getByText("Research files")).toBeTruthy();   // the head row keeps its name
  });
});
