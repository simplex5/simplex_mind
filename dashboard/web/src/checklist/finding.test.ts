// Which ticket a failed step's finding goes to (DASH-D1-009 F29, ruling R-D51): findingTarget().
import { describe, expect, it } from "vitest";
import { findingTarget, findingToast, namedIn, targetLine } from "./finding";
import { type ChecklistItem, parseChecklist } from "./parse";

const TEXT = [
  "# Finding - manual tests (DASH-D1-009, DASH-D1-043)",
  "",
  "## A. Board (DASH-D1-043, tab 2)",
  "",
  "- [ ] **A1. The card opens DASH-D1-009's panel.**",
  "      Pass: it opens.",
  "- [ ] **A2. The column sorts.**",
  "      Pass: newest first, as DASH-D1-050 asked.",
  "- [ ] **A3. Both tickets.**",
  "      Pass: DASH-D1-009 and DASH-D1-043 both show.",
  "- [ ] **A4. A comment does not count.** <!-- DASH-D1-009 -->",
  "      Pass: ok.",
  "",
  "## B. Elsewhere",
  "",
  "- [ ] **B1. Plain.**",
  "      Pass: ok.",
  "- [ ] **B2. Names DASH-D1-0430 and DASH-D1-077.**",
  "      | col | DASH-D1-009 |",
  "      |-----|-------------|",
].join("\n");

const doc = parseChecklist(TEXT);
const item = (id: string) => doc.items.find((i) => i.id === id) as ChecklistItem;
const BOTH = ["DASH-D1-009", "DASH-D1-043"];

describe("findingTarget (R-D51)", () => {
  it("a. the step's own text names exactly one candidate: that one", () => {
    expect(findingTarget(doc, item("A1"), BOTH)).toEqual({ kind: "named", ticket: "DASH-D1-009", why: "step" });
    // a table cell is the step's text too
    expect(findingTarget(doc, item("B2"), BOTH)).toEqual({ kind: "named", ticket: "DASH-D1-009", why: "step" });
  });

  it("b. else the section heading names exactly one candidate: that one", () => {
    expect(findingTarget(doc, item("A2"), BOTH)).toEqual({ kind: "named", ticket: "DASH-D1-043", why: "section" });
    // the step names two: its section decides
    expect(findingTarget(doc, item("A3"), BOTH)).toEqual({ kind: "named", ticket: "DASH-D1-043", why: "section" });
    // a comment is not shown, so it names nothing
    expect(findingTarget(doc, item("A4"), BOTH)).toEqual({ kind: "named", ticket: "DASH-D1-043", why: "section" });
  });

  it("c. else the checklist's only candidate", () => {
    expect(findingTarget(doc, item("B1"), ["DASH-D1-009"])).toEqual({ kind: "named", ticket: "DASH-D1-009", why: "only" });
  });

  it("d. otherwise the user chooses among the candidates", () => {
    expect(findingTarget(doc, item("B1"), BOTH)).toEqual({ kind: "choose", candidates: BOTH });
  });

  it("no candidate at all: none", () => {
    expect(findingTarget(doc, item("A1"), [])).toEqual({ kind: "none" });
  });

  it("an id the step or heading mentions that is not a candidate never counts", () => {
    // A2's step names one id, DASH-D1-050, which is not a candidate: its section's DASH-D1-043 decides
    expect(findingTarget(doc, item("A2"), BOTH)).toEqual({ kind: "named", ticket: "DASH-D1-043", why: "section" });
    // B2 mentions DASH-D1-077 and DASH-D1-0430 (not DASH-D1-043): with candidates the step does not name, the user chooses
    expect(findingTarget(doc, item("B2"), ["DASH-D1-043", "DASH-D1-100"])).toEqual({ kind: "choose", candidates: ["DASH-D1-043", "DASH-D1-100"] });
  });

  it("a step naming only a done, won't-fix or merged ticket falls through to the next rule (R-D52)", () => {
    // the server leaves a closed ticket out of finding_tickets: A1 names only DASH-D1-009, closed here,
    // so its section's DASH-D1-043 decides, and with no section naming one the checklist's only ticket does
    expect(findingTarget(doc, item("A1"), ["DASH-D1-043"])).toEqual({ kind: "named", ticket: "DASH-D1-043", why: "section" });
    expect(findingTarget(doc, item("B2"), ["DASH-D1-100"])).toEqual({ kind: "named", ticket: "DASH-D1-100", why: "only" });
  });

  it("matches whole ids only", () => {
    expect(namedIn("see DASH-D1-0430, XDASH-D1-043 and DASH-D1-043b", ["DASH-D1-043"])).toEqual([]);
    expect(namedIn("(DASH-D1-043, tab 2) and `DASH-D1-009`.", BOTH)).toEqual(BOTH);
  });
});

describe("the words", () => {
  it("names the target and why, and the toast", () => {
    expect(targetLine("DASH-D1-043", "step")).toBe("To DASH-D1-043, named in this step");
    expect(targetLine("DASH-D1-043", "section")).toBe("To DASH-D1-043, named in its section");
    expect(targetLine("DASH-D1-043", "only")).toBe("To DASH-D1-043, the checklist's ticket");
    expect(findingToast("DASH-D1-043", 3, false)).toBe("F3 added to DASH-D1-043");
    expect(findingToast("DASH-D1-043", 3, true)).toBe("F3 added to DASH-D1-043 · DASH-D1-043 is parked; it stays parked until F3 is resolved");
  });
});
