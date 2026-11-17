import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { App } from "../App";
import type { Doc } from "../api/types";
import { NO_CONCEPTS, PICK_CONCEPT } from "./ConceptsScreen";
import { conceptReadPath } from "./model";

// Concepts (DASH-D1-080). The api module is the real one: reads go through fetch to the stub below,
// a small fake server holding the concept index and the concepts' text.

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function concept(project: string, pathRel: string, title: string, updated: string): Doc {
  return { id: project + ":" + pathRel, project, group: "Records", title, path_rel: pathRel, updated };
}

const CONCEPTS: Doc[] = [
  concept("start_business", "concepts/business-structure.md", "Business structure", "2026-11-17T10:00:00Z"),
  concept("alpha", "concepts/pricing.md", "Pricing idea", "2026-11-10T10:00:00Z"),
  concept("alpha", "concepts/zz-old.md", "An older idea", "2026-10-01T10:00:00Z"),
];
const DIAGRAM = "+-------+\n|  YOU  |      a long line that must not wrap ----------------------------------------\n+---+---+";
const TEXTS: Record<string, string> = {
  "start_business:concepts/business-structure.md": "# Business structure\n\n- **Owner:** you\n\n```\n" + DIAGRAM + "\n```\n",
};

function stub(concepts: Doc[]): string[] {
  const calls: string[] = [];
  vi.stubGlobal("fetch", vi.fn(async (path: string) => {
    calls.push(path);
    if (path === "/api/health") return json({ ok: true, version: "0.1.0", brain_root: "/b", brain_found: true });
    if (path === "/api/overview") return json({ open: 0, awaiting_you: 0, pending_checklists: 0, memories_active: 0, per_project: [], resume_line: null, distill_pending: 0, sweep_pending: 0 });
    if (path === "/api/concepts") return json(concepts);
    const read = /^\/api\/concepts\/([^/]+)\/([^/?]+)/.exec(path);
    if (read) {
      const id = decodeURIComponent(read[1] as string) + ":" + decodeURIComponent(read[2] as string);
      const c = concepts.find((x) => x.id === id);
      return c ? json({ ...c, sha256: "a".repeat(64), text: TEXTS[id] ?? "# " + c.title + "\n" }) : json({ error: "not in the concepts index" }, 404);
    }
    return json([]);
  }));
  return calls;
}

function open(path: string) {
  window.history.replaceState(null, "", path);
  render(<App />);
}

const rowIds = () => screen.queryAllByTestId(/^concept-row-/).map((r) => r.getAttribute("data-testid")?.slice("concept-row-".length));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("Concepts", () => {
  it("is in the side bar and lists every project's concepts, newest first", async () => {
    stub(CONCEPTS);
    open("/concepts");
    await waitFor(() => expect(rowIds()).toHaveLength(3));
    expect(rowIds()).toEqual(["start_business:concepts/business-structure.md", "alpha:concepts/pricing.md", "alpha:concepts/zz-old.md"]);
    expect(screen.getByText("Concepts", { selector: "h1" })).toBeTruthy();
    expect(screen.getAllByText("Concepts").length).toBeGreaterThan(1);   // the heading and the side bar item
    expect(screen.getByTestId("no-concept").textContent).toContain(PICK_CONCEPT);
    expect(screen.getByTestId("concepts-count").textContent).toBe("3 of 3 concepts");
  });

  it("filters by project from the URL", async () => {
    stub(CONCEPTS);
    open("/concepts?project=alpha");
    await waitFor(() => expect(rowIds()).toEqual(["alpha:concepts/pricing.md", "alpha:concepts/zz-old.md"]));
    expect(screen.getByTestId("concepts-count").textContent).toBe("2 of 3 concepts");
    // one project chosen: the rows leave its name out
    expect(screen.getAllByTestId("concept-path").map((p) => p.textContent)).toEqual(["concepts/pricing.md", "concepts/zz-old.md"]);
  });

  it("sorts by title from the URL", async () => {
    stub(CONCEPTS);
    open("/concepts?sort=title&dir=asc");
    await waitFor(() => expect(rowIds()).toHaveLength(3));
    expect(rowIds()).toEqual(["alpha:concepts/zz-old.md", "start_business:concepts/business-structure.md", "alpha:concepts/pricing.md"]);
  });

  it("opens a concept into the URL and shows its diagram unwrapped", async () => {
    const calls = stub(CONCEPTS);
    open("/concepts");
    await waitFor(() => expect(rowIds()).toHaveLength(3));
    fireEvent.click(screen.getByTestId("concept-row-start_business:concepts/business-structure.md"));
    expect(new URLSearchParams(window.location.search).get("concept")).toBe("start_business:concepts/business-structure.md");
    const reader = await screen.findByTestId("concept-reader");
    const pre = await waitFor(() => {
      const el = reader.querySelector("pre");
      expect(el).toBeTruthy();
      return el as HTMLElement;
    });
    expect(pre.textContent).toBe(DIAGRAM);
    expect(pre.style.whiteSpace).toBe("pre");
    expect(within(reader).getByText("Business structure", { selector: "h2" })).toBeTruthy();
    expect(calls.some((c) => c.startsWith(conceptReadPath("start_business", "concepts/business-structure.md")))).toBe(true);
  });

  it("says where concepts come from when there are none", async () => {
    stub([]);
    open("/concepts");
    await waitFor(() => expect(screen.getByText(NO_CONCEPTS)).toBeTruthy());
  });
});
