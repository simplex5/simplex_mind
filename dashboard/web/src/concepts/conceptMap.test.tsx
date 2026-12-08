import { afterEach, describe, expect, it } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { Markdown } from "../docs/Markdown";
import { parseMarkdown } from "../docs/markdownParse";
import { BAND_H, layoutConceptMap, NODE_GAP, NODE_W, parseConceptMap } from "./conceptMap";

// The concept node map (DASH-D1-080, the user's correction of 2026-11-18): the line format, the
// layout, and the reader drawing it while Docs keeps showing the block as code.

afterEach(cleanup);

const MAP = [
  "# a comment",
  "[you] You | person | ruled",
  "  - Sole member",
  "---",
  "[llc] The LLC | company | ruled, verified",
  "---",
  "[a] Asset A | asset",
  "[b] Asset B | asset | open",
  "---",
  "[far] Far away | later",
  "you -> llc : owns",
  "llc -> you : profit",
  "llc -> a",
  "b -> llc : reports",
  "a -> b : feeds",
  "you -> far : someday",
  "note warn: **Gap:** a thing",
  "note: plain note",
].join("\n");

describe("parseConceptMap", () => {
  it("reads rows, nodes, lines, kinds, badges, edges and notes", () => {
    const m = parseConceptMap(MAP);
    expect(m).not.toBeNull();
    if (!m) return;
    expect(m.rows.map((r) => r.map((n) => n.id))).toEqual([["you"], ["llc"], ["a", "b"], ["far"]]);
    expect(m.rows[0]?.[0]).toMatchObject({ title: "You", kind: "person", badges: ["ruled"], lines: ["Sole member"], row: 0, index: 0 });
    expect(m.rows[1]?.[0]?.badges).toEqual(["ruled", "verified"]);
    expect(m.edges).toHaveLength(6);
    expect(m.edges[2]).toEqual({ from: "llc", to: "a", label: "" });
    expect(m.notes).toEqual([{ kind: "warn", text: "**Gap:** a thing" }, { kind: "info", text: "plain note" }]);
  });

  it("draws an unknown kind as plain", () => {
    expect(parseConceptMap("[x] X | spaceship")?.rows[0]?.[0]?.kind).toBe("plain");
  });

  it.each([
    ["an unknown line", "[x] X\nthis is not a map line"],
    ["a line before any node", "- orphan\n[x] X"],
    ["a repeated id", "[x] X\n[x] Again"],
    ["an arrow to a missing node", "[x] X\nx -> y"],
    ["an arrow to itself", "[x] X\nx -> x"],
    ["no node at all", "# only a comment"],
    ["an ASCII drawing", "+-----+\n| YOU |\n+-----+"],
  ])("is null for %s", (_what, text) => {
    expect(parseConceptMap(text)).toBeNull();
  });
});

describe("layoutConceptMap", () => {
  const m = parseConceptMap(MAP);
  if (!m) throw new Error("map");
  const l = layoutConceptMap(m);
  const slot = NODE_W + NODE_GAP;

  it("centres each row in the widest row's width", () => {
    expect(l.width).toBe(2 * NODE_W + NODE_GAP);
    expect(l.rowOffset).toEqual([slot / 2, slot / 2, 0, slot / 2]);
    expect(l.left).toMatchObject({ you: slot / 2, a: 0, b: slot });
  });

  it("runs neighbouring rows' arrows in the band between them, two between one pair side by side", () => {
    const band0 = l.bands[0] ?? [];
    expect(band0.map((e) => [e.edge.label, e.down])).toEqual([["owns", true], ["profit", false]]);
    expect(band0[0]?.x1).not.toBe(band0[1]?.x1);
    const band1 = l.bands[1] ?? [];
    expect(band1.map((e) => [e.edge.to, e.down])).toEqual([["a", true], ["llc", false]]);
    // the end at a sits over a's centre, b's over b's
    expect(band1[0]?.x2).toBe(NODE_W / 2);
    expect(band1[1]?.x2).toBe(slot + NODE_W / 2);
  });

  it("draws a same-row arrow between the two plates and lists a row-skipping one on its source", () => {
    expect(l.rowEdges[2]).toEqual([{ edge: { from: "a", to: "b", label: "feeds" }, x1: NODE_W, x2: slot }]);
    expect(l.far.you).toEqual([{ edge: { from: "you", to: "far", label: "someday" }, targetTitle: "Far away" }]);
    expect(BAND_H).toBeGreaterThan(0);
  });
});

describe("Markdown with a concept-map block", () => {
  const doc = "# T\n\n```concept-map\n" + MAP + "\n```\n";

  it("keeps the fence's language on the code block, and none when there is none", () => {
    expect(parseMarkdown("```bash\necho\n```\n")).toEqual([{ type: "code", text: "echo", lang: "bash" }]);
    expect(parseMarkdown("```\necho\n```\n")).toEqual([{ type: "code", text: "echo" }]);
  });

  it("draws the map in the Concepts reader: plates, arrows, labels, legend, callouts", () => {
    render(<Markdown text={doc} title="T" diagrams />);
    expect(screen.getByTestId("concept-map")).toBeTruthy();
    expect(screen.getByTestId("map-node-llc").getAttribute("data-kind")).toBe("company");
    expect(screen.getAllByTestId("map-row")).toHaveLength(4);
    expect(screen.getAllByTestId("map-edge")).toHaveLength(5);
    expect(screen.getAllByTestId("map-edge-label").map((e) => e.textContent)).toEqual(["owns", "profit", "reports", "feeds"]);
    expect(screen.getByTestId("map-far-edge").textContent).toBe("someday: Far away");
    expect(screen.getByTestId("map-legend").textContent).toContain("your decision");
    expect(screen.getByTestId("map-note-warn").textContent).toBe("Gap: a thing");
    expect(screen.getByTestId("map-note-info").textContent).toBe("plain note");
    expect(screen.getByTestId("doc-body").querySelector("pre")).toBeNull();
  });

  it("shows the block as code on Docs (no diagrams prop)", () => {
    render(<Markdown text={doc} title="T" />);
    expect(screen.queryByTestId("concept-map")).toBeNull();
    expect(screen.getByTestId("doc-body").querySelector("pre")?.textContent).toContain("[llc] The LLC");
  });

  it("shows a map that breaks the format as code, never hiding the text", () => {
    render(<Markdown text={"```concept-map\n[x] X\nnot a line\n```\n"} diagrams />);
    expect(screen.queryByTestId("concept-map")).toBeNull();
    expect(screen.getByTestId("doc-body").querySelector("pre")?.textContent).toBe("[x] X\nnot a line");
  });
});
