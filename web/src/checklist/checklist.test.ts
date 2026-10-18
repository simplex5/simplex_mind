import { describe, expect, it } from "vitest";
import { EVIDENCE_LINE, exportReviewed, NOTHING_PASTED, SEEN_LINE, seenFence, type Marks } from "./export";
import { applySavedMarks, marksFromReviewed, stepFingerprints, withFingerprints } from "./marks";
import { type Block, clInline, codeSpanAt, parseChecklist, visibleLines } from "./parse";
import { checklistRoute } from "./route";

// Eight real checklists copied from simplex_mind/testing/ (one with prerequisite boxes, one with
// tables, one with `>` callouts, one with column-0 and step fences, two completed/ ones and a
// completed twin, one with wrapped bold titles) and two synthetic ones: CRLF, no final newline.
// server/tests/test_checklist_write.py reads this same folder.
const FIXTURES = import.meta.glob("./__fixtures__/*.md", { query: "?raw", import: "default", eager: true }) as Record<string, string>;
const fixture = (part: string): string => {
  const key = Object.keys(FIXTURES).find((k) => k.includes(part));
  if (!key) throw new Error("no fixture " + part);
  return FIXTURES[key] as string;
};

const BATTERY = "recall-battery-manual-tests.md";
const CRLF = "synthetic-crlf";
const NO_EOL = "synthetic-no-final-newline";

function item(raw: string, id: string) {
  const it = parseChecklist(raw).items.find((i) => i.id === id);
  if (!it) throw new Error("no step " + id);
  return it;
}

describe("round trip", () => {
  it("has the ten fixtures, the CRLF one with its \\r\\n kept by the loader", () => {
    expect(Object.keys(FIXTURES)).toHaveLength(10);
    expect(fixture(CRLF)).toContain("\r\n");
    expect(fixture(CRLF).replace(/\r\n/g, "")).not.toContain("\n");
    expect(fixture(NO_EOL).endsWith("\n")).toBe(false);
  });

  it.each(Object.keys(FIXTURES))("exportReviewed(raw, parse(raw), {}) is raw exactly: %s", (key) => {
    const raw = FIXTURES[key] as string;
    expect(exportReviewed(raw, parseChecklist(raw), {})).toBe(raw);
  });

  it("an unmarked step keeps a tick the file already has (the completed backlog-sweep original)", () => {
    const raw = fixture("02-2026-09-05_backlog-sweep-round2-manual-tests.md");
    expect(raw).toMatch(/^- \[x\]/m);
    expect(exportReviewed(raw, parseChecklist(raw), {})).toBe(raw);
  });
});

describe("marks in the export", () => {
  it("a pass changes exactly that step's box line", () => {
    const raw = fixture(BATTERY);
    const doc = parseChecklist(raw);
    const a1 = item(raw, "A1");
    const before = raw.split("\n");
    const after = exportReviewed(raw, doc, { A1: { state: "pass", seen: "" } }).split("\n");
    expect(after).toHaveLength(before.length);
    const changed = before.map((l, i) => (l !== after[i] ? i : -1)).filter((i) => i >= 0);
    expect(changed).toEqual([a1.line]);
    expect(after[a1.line]).toBe("- [x]" + (before[a1.line] as string).slice(5));
    expect(before[a1.line]).toMatch(/^- \[ \] \*\*A1\./);
  });

  it("a fail with text inserts exactly the Seen block after the step's last line", () => {
    const raw = fixture(BATTERY);
    const b1 = item(raw, "B1");
    const before = raw.split("\n");
    const after = exportReviewed(raw, parseChecklist(raw), { B1: { state: "fail", seen: "ADMITTED:\n  #138 kw" } }).split("\n");
    const block = ["", SEEN_LINE, "      ```", "      ADMITTED:", "        #138 kw", "      ```"];
    expect(after).toEqual([...before.slice(0, b1.end + 1), ...block, ...before.slice(b1.end + 1)]);
    expect(before[b1.end]).toMatch(/^ {6}tree is built only in copies/);
    expect(before[b1.line]).toMatch(/^- \[ \] \*\*B1\./);   // a fail leaves the box unticked
  });

  it("a fail with no text gets (nothing pasted); a pass with evidence gets its Seen block too", () => {
    const raw = fixture(BATTERY);
    const doc = parseChecklist(raw);
    const out = exportReviewed(raw, doc, { C2: { state: "fail", seen: "  " }, C3: { state: "pass", seen: "ERROR refused" }, C1: { state: "pass", seen: "" } });
    const lines = out.split("\n");
    const c2 = item(raw, "C2");
    expect(lines.slice(c2.end + 1, c2.end + 6)).toEqual(["", SEEN_LINE, "      ```", "      " + NOTHING_PASTED, "      ```"]);
    expect(out.split(SEEN_LINE)).toHaveLength(3);      // C2 and C3, none for C1 (a pass without evidence)
    expect(out).toContain("      ERROR refused\n      ```");
  });

  it("the fence is longer than any run of backticks opening a line of the evidence", () => {
    expect(seenFence(["plain"])).toBe("```");
    expect(seenFence(["```", "x"])).toBe("````");
    expect(seenFence(["``", "`````bash"])).toBe("``````");
    const raw = fixture(BATTERY);
    const out = exportReviewed(raw, parseChecklist(raw), { A1: { state: "fail", seen: "```\npasted fence\n```" } });
    expect(out).toContain(SEEN_LINE + "\n      ````\n      ```\n      pasted fence\n      ```\n      ````\n");
  });

  it("CRLF: the box keeps its \\r and every inserted line ends in \\r", () => {
    const raw = fixture(CRLF);
    const out = exportReviewed(raw, parseChecklist(raw), { A1: { state: "pass", seen: "" }, A2: { state: "fail", seen: "saw\nthis" } });
    expect(out.replace(/\r\n/g, "")).not.toContain("\n");
    expect(out).toContain("- [x] **A1. The first step.**\r\n");
    expect(out).toContain("      Fail: never.\r\n\r\n" + SEEN_LINE + "\r\n      ```\r\n      saw\r\n      this\r\n      ```\r\n");
    expect(out.endsWith("\r\n")).toBe(true);
  });

  it("an unmarked step with evidence gets an Evidence block (R-D40) and keeps its `- [ ]`; one without gets nothing", () => {
    const raw = fixture(BATTERY);
    const b1 = item(raw, "B1");
    const before = raw.split("\n");
    const marks: Marks = { B1: { state: null, seen: "noted 1097\n```x" }, C1: { state: null, seen: "  " }, C2: { state: null, seen: "" } };
    const after = exportReviewed(raw, parseChecklist(raw), marks).split("\n");
    const block = ["", EVIDENCE_LINE, "      ````", "      noted 1097", "      ```x", "      ````"];
    expect(after).toEqual([...before.slice(0, b1.end + 1), ...block, ...before.slice(b1.end + 1)]);
    expect(after[b1.line]).toMatch(/^- \[ \] \*\*B1\./);
    expect(after.join("\n")).not.toContain(SEEN_LINE);
  });

  it("CRLF: an Evidence block's lines end in \\r like a Seen block's", () => {
    const raw = fixture(CRLF);
    const out = exportReviewed(raw, parseChecklist(raw), { A2: { state: null, seen: "a value" } });
    expect(out).toContain("- [ ] **A2.");
    expect(out).toContain("      Fail: never.\r\n\r\n" + EVIDENCE_LINE + "\r\n      ```\r\n      a value\r\n      ```\r\n");
  });

  it("no final newline: a Seen block after the last step leaves the file without one", () => {
    const raw = fixture(NO_EOL);
    const out = exportReviewed(raw, parseChecklist(raw), { A2: { state: "fail", seen: "" } });
    expect(out.endsWith("      Fail: never.\n\n" + SEEN_LINE + "\n      ```\n      " + NOTHING_PASTED + "\n      ```")).toBe(true);
  });
});

describe("step ids", () => {
  it("names unnumbered boxes PRE1..PREn in file order and keeps A1-style ids", () => {
    const raw = fixture(BATTERY);
    const items = parseChecklist(raw).items;
    expect(items.map((i) => i.id).slice(0, 6)).toEqual(["PRE1", "PRE2", "PRE3", "PRE4", "A1", "B1"]);
    const pre = items.filter((i) => i.id.startsWith("PRE"));
    expect(pre.map((i) => i.line)).toEqual([...pre.map((i) => i.line)].sort((a, b) => a - b));
    expect(pre[1]?.title).toBe("`git branch --show-current` prints `develop`.");
  });

  it("keeps a wrapped bold title's id, a plain `C1.` id, and makes every id unique", () => {
    const findings = parseChecklist(fixture("ticket-findings-groups"));
    expect(findings.items.map((i) => i.id)).toEqual(expect.arrayContaining(["A3", "A4", "A5", "E2"]));
    expect(findings.items.filter((i) => i.id.startsWith("PRE"))).toHaveLength(0);
    const scratch = parseChecklist(fixture("scratch-folder-in-repo"));
    const c1 = scratch.items.find((i) => i.id === "C1");
    expect(c1?.title).toBe("The tests of the two tools pass with the fix.");
    for (const raw of Object.values(FIXTURES)) {
      const ids = parseChecklist(raw).items.map((i) => i.id);
      expect(new Set(ids).size).toBe(ids.length);
    }
  });
});

describe("marks from a reviewed twin", () => {
  it("rebuilds what the dashboard exported: pass, pass with evidence, fail, fail with nothing pasted", () => {
    const raw = fixture(BATTERY);
    const marks: Marks = {
      PRE2: { state: "pass", seen: "" },
      A1: { state: "pass", seen: "1097 passed, 1 skipped in 40.2s" },
      B1: { state: "fail", seen: "ADMITTED:\n  #140 kw\n\n```\nfence\n```" },
      C2: { state: "fail", seen: "" },
    };
    expect(marksFromReviewed(exportReviewed(raw, parseChecklist(raw), marks))).toEqual(marks);
  });

  it("rebuilds from CRLF and no-final-newline twins", () => {
    for (const name of [CRLF, NO_EOL]) {
      const raw = fixture(name);
      const marks: Marks = { PRE1: { state: "pass", seen: "" }, A2: { state: "fail", seen: "line one\nline two" } };
      expect(marksFromReviewed(exportReviewed(raw, parseChecklist(raw), marks))).toEqual(marks);
    }
  });

  it("reads the user's hand-ticked boxes `[x ]` and `[ x]` in a real returned twin", () => {
    const marks = marksFromReviewed(fixture("recall-measure-manual-tests_reviewed"));
    expect(Object.keys(marks).sort()).toEqual(["A1", "A2", "B1", "B2", "C1", "C2", "C3", "D1", "D2"]);
    expect(Object.values(marks).every((m) => m.state === "pass")).toBe(true);
  });

  it("rebuilds an unmarked step's evidence (R-D40) with no state, beside a pass and a fail", () => {
    for (const name of [BATTERY, CRLF, NO_EOL]) {
      const raw = fixture(name);
      const ids = parseChecklist(raw).items.map((i) => i.id);
      const marks: Marks = {
        [ids[0] as string]: { state: null, seen: "noted\nvalue 42" },
        [ids[1] as string]: { state: "pass", seen: "passed with this" },
        [ids[2] as string]: { state: "fail", seen: "" },
      };
      const back = marksFromReviewed(exportReviewed(raw, parseChecklist(raw), marks));
      expect(back).toEqual(marks);
      expect(back[ids[0] as string]?.state).toBeNull();
    }
  });

  it("reads an x with an Evidence block as a pass with that evidence, a box without one as unmarked", () => {
    const twin = ["- [x] **A1. ticked**", "      Pass: ok", "", EVIDENCE_LINE, "      ```", "      kept", "      ```",
      "- [ ] **A2. noted**", "      Pass: ok", "", EVIDENCE_LINE, "      ```", "      (nothing pasted)", "      ```",
      "- [ ] **A3. failed**", "      Pass: ok", "", SEEN_LINE, "      ```", "      broke", "      ```", ""].join("\n");
    expect(marksFromReviewed(twin)).toEqual({
      A1: { state: "pass", seen: "kept" },
      A2: { state: null, seen: "(nothing pasted)" },   // only a fail's Seen block means "nothing pasted"
      A3: { state: "fail", seen: "broke" },
    });
  });

  it("a heading pasted into the evidence is never taken for the block (review F15)", () => {
    const raw = fixture(BATTERY);
    const doc = parseChecklist(raw);
    const marks: Marks = {
      A1: { state: null, seen: "a twin excerpt:\n**Seen:**\n```\nx\n```" },        // unmarked, not a fail
      B1: { state: "fail", seen: "**Evidence:**\n```\ny\n```\nand more" },          // a fail, not unmarked
      C1: { state: "pass", seen: "**Seen:**\n```\nz\n```" },
    };
    const twin = exportReviewed(raw, doc, marks);
    expect(twin).toContain(EVIDENCE_LINE + "\n      ````\n      a twin excerpt:\n      **Seen:**\n      ```\n");
    expect(marksFromReviewed(twin)).toEqual(marks);
  });

  it("a twin block quoted inside a fence of the step's own text is no mark (review F15 sibling)", () => {
    const original = [
      "- [ ] **A1. The twin shows an unmarked step's evidence like this.**",
      "      ````",
      "      **Evidence:**",
      "      ```",
      "      noted",
      "      ```",
      "      ````",
      "      Pass: it does.",
      "- [ ] **A2. And a failed step's like this, at the end of the step.**",
      "      ````",
      "",
      "      **Seen:**",
      "      ```",
      "      broke",
      "      ```",
      "      ````",
      "",
    ].join("\n");
    expect(marksFromReviewed(original)).toEqual({});
    const marks: Marks = { A1: { state: "pass", seen: "" }, A2: { state: null, seen: "a note" } };
    expect(marksFromReviewed(exportReviewed(original, parseChecklist(original), marks))).toEqual(marks);
  });

  it("gives nothing for an original with no ticks and no Seen blocks", () => {
    expect(marksFromReviewed(fixture(BATTERY))).toEqual({});
  });
});

describe("checklistRoute", () => {
  it("builds /checklists/:project/:date/:name from a ticket's checklist path", () => {
    expect(checklistRoute("simplex_mind", "testing/2026-10-16/01-2026-10-16_recall-battery-manual-tests.md"))
      .toBe("/checklists/simplex_mind/2026-10-16/01-2026-10-16_recall-battery-manual-tests.md");
    expect(checklistRoute("app test", "testing/2026-10-15/completed/02-2026-10-15_x-manual-tests.md"))
      .toBe("/checklists/app%20test/2026-10-15/02-2026-10-15_x-manual-tests.md");
    expect(checklistRoute("p", "testing/notes/x-manual-tests.md")).toBeNull();
    expect(checklistRoute("p", "")).toBeNull();
  });
});

describe("saved marks belong to the step they were made on (ruling R-D10)", () => {
  const raw = fixture(BATTERY);
  const doc = parseChecklist(raw);
  const fps = stepFingerprints(raw, doc);
  const saved: Marks = withFingerprints({
    PRE1: { state: "pass", seen: "" }, PRE2: { state: "pass", seen: "" }, A1: { state: "pass", seen: "1097 passed" },
    B1: { state: "fail", seen: "other ids" }, C2: { state: "pass", seen: "" }, F1: { state: "pass", seen: "" },
  }, fps);
  const lines = raw.split("\n");
  const insertAt = (at: number, add: string[]) => [...lines.slice(0, at), ...add, ...lines.slice(at)].join("\n");
  const reload = (text: string) => applySavedMarks(saved, stepFingerprints(text, parseChecklist(text)));

  it("every step has a fingerprint; a tick does not change it, any other edit does", () => {
    expect(fps.size).toBe(doc.items.length);
    expect(new Set(fps.values()).size).toBe(doc.items.length);
    const a1 = doc.items.find((i) => i.id === "A1")!;
    const ticked = lines.map((l, i) => (i === a1.line ? "- [x]" + l.slice(5) : l)).join("\n");
    expect(stepFingerprints(ticked, parseChecklist(ticked)).get("A1")).toBe(fps.get("A1"));
    const crlf = fixture(CRLF), lf = fixture(NO_EOL);   // the same checklist, CRLF and LF: "\r" is not part of a fingerprint
    expect(stepFingerprints(crlf, parseChecklist(crlf))).toEqual(stepFingerprints(lf, parseChecklist(lf)));
  });

  it("the unchanged checklist keeps every mark and drops none", () => {
    expect(reload(raw)).toEqual({ marks: saved, dropped: [] });
  });

  it("a step inserted before others keeps every other mark on its own step and drops none wrongly", () => {
    const a1 = doc.items.find((i) => i.id === "A1")!;
    const text = insertAt(a1.line, ["- [ ] **A0. A step added in front.**", "      Pass: it is there.", ""]);
    const got = reload(text);
    expect(got.dropped).toEqual([]);
    expect(got.marks).toEqual(saved);
    expect(parseChecklist(text).items.map((i) => i.id)).toContain("A0");
  });

  it("an edited step's mark is dropped and named; the others stay", () => {
    const text = raw.replace("Fail: other ids, or a `path:` other than `unfiled`.", "Fail: other ids, or any other `path:`.");
    expect(text).not.toBe(raw);
    const got = reload(text);
    expect(got.dropped).toEqual(["B1"]);
    expect(Object.keys(got.marks).sort()).toEqual(["A1", "C2", "F1", "PRE1", "PRE2"]);
  });

  it("a PRE box inserted at the top does not inherit a PASS (the renumbered PRE marks are dropped, not moved)", () => {
    const pre1 = doc.items.find((i) => i.id === "PRE1")!;
    const text = insertAt(pre1.line, ["- [ ] A new first prerequisite nobody ran."]);
    const got = reload(text);
    expect(got.marks.PRE1).toBeUndefined();
    expect(got.dropped).toEqual(["PRE1", "PRE2"]);
    expect(Object.keys(got.marks).sort()).toEqual(["A1", "B1", "C2", "F1"]);
    const out = exportReviewed(text, parseChecklist(text), got.marks);
    expect(out).toContain("- [ ] A new first prerequisite nobody ran.");
  });

  it("a saved mark with no fingerprint (a file from before fingerprints) is dropped", () => {
    expect(applySavedMarks({ A1: { state: "pass", seen: "" } }, fps)).toEqual({ marks: {}, dropped: ["A1"] });
  });

  it("marks rebuilt from a twin get the original's fingerprints", () => {
    const twin = exportReviewed(raw, doc, { A1: { state: "pass", seen: "" }, B1: { state: "fail", seen: "x" } });
    const marks = withFingerprints(marksFromReviewed(twin), fps);
    expect(marks.A1?.fp).toBe(fps.get("A1"));
    expect(applySavedMarks(marks, fps).dropped).toEqual([]);
  });
});

// The step parser's golden, shared with the server's port (server/checklist_steps.py): the same file is
// asserted by server/tests/test_verify.py, so a change to parse.ts or marks.ts that moves an id, a title,
// a line or a fingerprint fails here, and the server's copy cannot drift from the runner unnoticed.
interface GoldenCase {
  name: string;
  text: string;
  steps: [string, string, number, number, string][];
}
const GOLDEN = JSON.parse(Object.values(import.meta.glob("./__fixtures__/step-golden.json",
  { query: "?raw", import: "default", eager: true }))[0] as string) as { cases: GoldenCase[] };

describe("the step golden shared with the server (server/tests/test_verify.py)", () => {
  it("has its four cases", () => {
    expect(GOLDEN.cases.map((c) => c.name)).toEqual(["synthetic", "crlf", "edge", "comments"]);
  });

  it.each(GOLDEN.cases.map((c) => [c.name, c] as const))("ids, titles, lines and fingerprints: %s", (_, c) => {
    const doc = parseChecklist(c.text);
    const fps = stepFingerprints(c.text, doc);
    expect(doc.items.map((i) => [i.id, i.title, i.line, i.end, fps.get(i.id)])).toEqual(c.steps);
  });
});

describe("HTML comments are not rendered (F1)", () => {
  const texts = (blocks: Block[]): string[] => blocks.flatMap((b) => (b.type === "table" ? b.rows.flat() : b.type === "code" ? [] : [b.text]));
  const allText = (raw: string): string[] => {
    const doc = parseChecklist(raw);
    return [doc.title, ...texts(doc.intro), ...doc.meta.map((m) => m.value), ...doc.sections.flatMap((s) => [s.title,
      ...s.content.flatMap((c) => (c.kind === "item" ? [c.item.title, ...texts(c.item.blocks)] : texts(c.blocks)))])];
  };

  it("the brain's <!-- src: --> comments are gone from every fixture's text, and the round trip is unchanged", () => {
    expect(fixture(BATTERY)).toContain("<!-- src:");
    for (const raw of Object.values(FIXTURES)) {
      expect(allText(raw).filter((t) => t.includes("<!--") || t.includes("-->"))).toEqual([]);
      expect(exportReviewed(raw, parseChecklist(raw), {})).toBe(raw);
    }
    const b1 = parseChecklist(fixture(BATTERY)).items.find((i) => i.id === "B1")!;
    const pass = b1.blocks.find((b) => b.type === "pass");
    expect(pass && "text" in pass ? pass.text : "").toBe("three lines, `ADMITTED:` then a line starting `  #138 kw` and a line starting `  #152 combined`, both ending in `path: unfiled  shared: …`.");
  });

  it("removes single- and multi-line comments outside fences, keeps them inside fences, and keeps step ends", () => {
    const raw = [
      "# Title <!-- hidden -->",
      "",
      "- [ ] **A1. First.** <!-- one line -->",
      "      Pass: shown. <!-- src: a.py",
      "      still in the comment",
      "      --> after the comment.",
      "      <!-- a whole line -->",
      "      ```",
      "      echo '<!-- kept in a fence -->'",
      "      ```",
      "      Fail: shown too.",
      "- [ ] **A2. Second.**",
      "",
    ].join("\n");
    const doc = parseChecklist(raw);
    expect(doc.title).toBe("Title");
    const a1 = doc.items[0]!;
    expect([a1.id, a1.title, a1.line, a1.end]).toEqual(["A1", "First.", 2, 10]);
    expect(a1.blocks).toEqual([
      { type: "pass", text: "shown. after the comment." },
      { type: "code", text: "echo '<!-- kept in a fence -->'" },
      { type: "fail", text: "shown too." },
    ]);
    expect(doc.items[1]?.line).toBe(11);
    expect(exportReviewed(raw, doc, {})).toBe(raw);
  });

  it("shows a marker in a code span, a ~~~ fence's comment lines and an unclosed <!-- as text, by the Docs reader's rule (DASH-D1-046)", () => {
    const raw = [
      "# Title `<!-- src:` shown",
      "",
      "Intro `<!-- src: a.py -->` in backticks.",
      "",
      "- [ ] **A1. First.**",
      "      Pass: no `<!-- src:` text appears.",
      "      Fail: raw `<!--` comments visible.",
      "- [ ] **A2. Fence.**",
      "      ~~~",
      "      <!-- kept in a tilde fence -->",
      "      ~~~",
      "- [ ] **A3. Last.** <!-- hidden --> after",
      "      Pass: a <!-- never closed",
      "",
    ].join("\n");
    const doc = parseChecklist(raw);
    expect(doc.title).toBe("Title `<!-- src:` shown");
    expect(doc.intro).toEqual([{ type: "p", text: "Intro `<!-- src: a.py -->` in backticks." }]);
    expect(doc.items.map((i) => [i.id, i.title, i.line, i.end])).toEqual([["A1", "First.", 4, 6], ["A2", "Fence.", 7, 10], ["A3", "Last.", 11, 12]]);
    expect(doc.items[0]?.blocks).toEqual([{ type: "pass", text: "no `<!-- src:` text appears." }, { type: "fail", text: "raw `<!--` comments visible." }]);
    expect(doc.items[1]?.blocks).toEqual([{ type: "p", text: "~~~ <!-- kept in a tilde fence --> ~~~" }]);
    expect(doc.items[2]?.blocks).toEqual([{ type: "p", text: "after" }, { type: "pass", text: "a <!-- never closed" }]);
    expect(exportReviewed(raw, doc, {})).toBe(raw);
  });
});

describe("code spans read the CommonMark way (DASH-D1-051)", () => {
  it("reads single, double and triple backtick spans", () => {
    expect(clInline("a `one` b")).toEqual([{ kind: "text", text: "a " }, { kind: "code", text: "one" }, { kind: "text", text: " b" }]);
    expect(clInline("a ``two`` b")).toEqual([{ kind: "text", text: "a " }, { kind: "code", text: "two" }, { kind: "text", text: " b" }]);
    expect(clInline("a ```three``` b")).toEqual([{ kind: "text", text: "a " }, { kind: "code", text: "three" }, { kind: "text", text: " b" }]);
  });

  it("keeps a single backtick inside a double span, stripping one space from each end", () => {
    expect(clInline("run `` ` `` here")).toEqual([{ kind: "text", text: "run " }, { kind: "code", text: "`" }, { kind: "text", text: " here" }]);
    expect(clInline("``echo '`'``")).toEqual([{ kind: "code", text: "echo '`'" }]);
    // a shorter or longer run inside does not close the span
    expect(clInline("`a``b```c`")).toEqual([{ kind: "code", text: "a``b```c" }]);
    // only one space each side, and only when both ends have one; all spaces stay as they are
    expect(clInline("`  x  `")).toEqual([{ kind: "code", text: " x " }]);
    expect(clInline("` x`")).toEqual([{ kind: "code", text: " x" }]);
    expect(clInline("`   `")).toEqual([{ kind: "code", text: "   " }]);
  });

  it("keeps <!-- inside a double span as code, and the line shows it", () => {
    const line = "Pass: ``echo '<!--'`` prints <!--.";
    expect(clInline(line)).toEqual([{ kind: "text", text: "Pass: " }, { kind: "code", text: "echo '<!--'" }, { kind: "text", text: " prints <!--." }]);
    expect(visibleLines([line])).toEqual([line]);
    const doc = parseChecklist(["- [ ] **A1. Echo.**", "      " + line, ""].join("\n"));
    const pass = doc.items[0]!.blocks[0]!;
    expect(pass).toEqual({ type: "pass", text: "``echo '<!--'`` prints <!--." });
    expect(clInline("text" in pass ? pass.text : "")).toEqual([{ kind: "code", text: "echo '<!--'" }, { kind: "text", text: " prints <!--." }]);
  });

  it("an unmatched run is text, and the scan goes on after it", () => {
    expect(clInline("a ``b` c")).toEqual([{ kind: "text", text: "a ``b` c" }]);
    expect(clInline("`` x `y`")).toEqual([{ kind: "text", text: "`` x " }, { kind: "code", text: "y" }]);
    expect(clInline("``")).toEqual([{ kind: "text", text: "``" }]);
  });

  it("**bold** beside code keeps working, and stars inside code stay code", () => {
    expect(clInline("**Run** `make` then **check**")).toEqual([
      { kind: "strong", text: "Run" }, { kind: "text", text: " " }, { kind: "code", text: "make" }, { kind: "text", text: " then " }, { kind: "strong", text: "check" },
    ]);
    expect(clInline("`**not bold**`")).toEqual([{ kind: "code", text: "**not bold**" }]);
    expect(clInline("a ``b **c**")).toEqual([{ kind: "text", text: "a ``b " }, { kind: "strong", text: "c" }]);
  });

  it("visibleLines reads the same spans: a comment inside a span longer than its inner runs stays as code", () => {
    // the old scan closed `a` at the first backtick of ```, so the comment after it was hidden
    const line = "`a```<!-- c -->` after <!-- gone -->";
    expect(visibleLines([line])).toEqual(["`a```<!-- c -->` after"]);
    expect(clInline(visibleLines([line])[0])).toEqual([{ kind: "code", text: "a```<!-- c -->" }, { kind: "text", text: " after" }]);
    // the same lines as server/tests/test_verify.py's, so the server reads what is shown here
    expect(visibleLines(["``a <!-- x --> `b`"])).toEqual(["``a  `b`"]);
    expect(codeSpanAt("`a``b```c`", 0)).toEqual({ run: 1, close: 9 });
    expect(codeSpanAt("``a`", 0)).toEqual({ run: 2, close: -1 });
    expect(parseChecklist("- [ ] **A1. Run `a```<!-- c -->` now**\n").items.map((i) => i.title)).toEqual(["Run `a```<!-- c -->` now"]);
  });
});
