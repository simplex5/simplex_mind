// The reviewed twin: the original checklist with marks only (CLAUDE.md.ref, Rules of the data 2).
// Ported from exportReviewed() in design/ui_kits/dashboard/ReviewChecklist.jsx. The server proves
// the shape again before it writes (server/reviewed.py marks_only); change the two together.
//
// - A step marked pass gets `- [x]` for its `- [ ]`; every other line is kept exactly, "\r" and
//   all, and the lines are rejoined with "\n", so a file with no final newline stays that way.
//   An unmarked step keeps its box as it is (so a file that already carries ticks round-trips).
// - Every passed or failed step with evidence gets a Seen block after its last line; a fail with
//   none gets `(nothing pasted)`:
//
//         (blank line)
//         **Seen:**
//         ```
//         <each line of the evidence>
//         ```
//
//   indented six spaces, each line ending as the step's last line does. The fence is longer than
//   any run of backticks that starts a line of the evidence, so pasted fences cannot close it.
// - An unmarked step with evidence gets the same block headed `**Evidence:**` (ruling R-D40), so
//   every reader tells it from a fail (`- [ ]` with a Seen block); its box stays as it is. An
//   unmarked step without evidence gets no block.
import type { ChecklistDoc } from "./parse";

export type MarkState = "pass" | "fail" | null;
export interface Mark {
  state: MarkState;
  /** What the user saw: the evidence pasted under the step. */
  seen: string;
  /** Fingerprint of the step's text the mark was made on (marks.ts stepFingerprints). */
  fp?: string;
  /**
   * The ticket of this failed step: the one Add finding added its finding to (with `finding`), or the
   * issue logged from it before DASH-D1-009 F29. Not exported (R-D6: the twin is the original with marks only).
   */
  issue?: string;
  /** The number of the finding Add finding added to `issue` (F<n>); not exported either. */
  finding?: number;
  /** When this step's change was made (ms since the epoch); the server merges marks step by step on it. Not exported. */
  saved_at?: number;
}
export type Marks = Record<string, Mark>;

export const SEEN_INDENT = "      ";
export const SEEN_LINE = SEEN_INDENT + "**Seen:**";
/** The heading of an unmarked step's evidence block (R-D40). */
export const EVIDENCE_LINE = SEEN_INDENT + "**Evidence:**";
export const NOTHING_PASTED = "(nothing pasted)";

/** Three backticks, or one more than the longest run of three or more that opens a line of `lines`. */
export function seenFence(lines: readonly string[]): string {
  let n = 3;
  for (const l of lines) {
    const run = (/^`*/.exec(l) as RegExpExecArray)[0].length;
    if (run >= n) n = run + 1;
  }
  return "`".repeat(n);
}

/** The lines to insert after a step's last line for this mark (none when there is nothing to say). */
export function seenBlock(mark: Mark | undefined, eol: string): string[] {
  if (!mark) return [];
  const seen = mark.seen || "";
  const has = seen.trim() !== "";
  if (!has && mark.state !== "fail") return [];
  const lines = (has ? seen : NOTHING_PASTED).split("\n");
  const fence = SEEN_INDENT + seenFence(lines);
  return ["", mark.state ? SEEN_LINE : EVIDENCE_LINE, fence, ...lines.map((x) => SEEN_INDENT + x), fence].map((x) => x + eol);
}

export function exportReviewed(raw: string, doc: ChecklistDoc, marks: Marks): string {
  const L = raw.split("\n");
  const byStart = new Map<number, string>();
  const byEnd = new Map<number, string>();
  for (const it of doc.items) {
    byStart.set(it.line, it.id);
    byEnd.set(it.end, it.id);
  }
  const out: string[] = [];
  L.forEach((l, idx) => {
    const s = byStart.get(idx);
    out.push(s !== undefined && marks[s]?.state === "pass" && l.startsWith("- [ ]") ? "- [x]" + l.slice(5) : l);
    const e = byEnd.get(idx);
    if (e !== undefined) out.push(...seenBlock(marks[e], l.endsWith("\r") ? "\r" : ""));
  });
  return out.join("\n");
}
