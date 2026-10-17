// Marks rebuilt from a reviewed twin, for a checklist that has a `_reviewed.md` but no marks file
// yet: reopening a returned twin shows the user's earlier marks.
//
// - A box with an x in it gives pass. Hand-ticked boxes count too: `[x]`, `[X]`, `[x ]`, `[ x]`.
// - A Seen block under the step (export.ts's format) gives its text as the evidence.
// - A step with a Seen block and no x gives fail; `(nothing pasted)` is a fail without evidence.
// Steps are named as parseChecklist names them: the id in the box line, or PRE1..PREn in order.
import type { MarksDraft } from "./draft";
import { type Mark, NOTHING_PASTED, SEEN_INDENT, SEEN_LINE, type Marks } from "./export";
import { type ChecklistDoc, bare, splitLines, stepHead, stepNamer } from "./parse";

const BOX_RE = /^- \[(?: |( ?[xX] ?))\]\s*([\s\S]*)$/;
const FENCE_RE = /^ {6}(`{3,})$/;

/** The text of the last Seen block in lines [from, to), or null when there is none. */
function lastSeen(L: readonly string[], from: number, to: number): string | null {
  for (let j = to - 2; j >= from; j--) {
    const fence = L[j] === SEEN_LINE ? FENCE_RE.exec(L[j + 1] as string) : null;
    if (!fence) continue;
    const close = SEEN_INDENT + (fence[1] as string);
    const lines: string[] = [];
    for (let k = j + 2; k < to && L[k] !== close; k++) {
      const l = L[k] as string;
      lines.push(l.startsWith(SEEN_INDENT) ? l.slice(SEEN_INDENT.length) : l.replace(/^ +/, ""));
    }
    return lines.join("\n");
  }
  return null;
}

export function marksFromReviewed(text: string): Marks {
  const L = splitLines(text).map(bare);
  const marks: Marks = {};
  const nameStep = stepNamer();
  for (let i = 0; i < L.length; i++) {
    const m = BOX_RE.exec(L[i] as string);
    if (!m) continue;
    const id = nameStep(stepHead(m[2] as string).id);
    let k = i + 1;
    while (k < L.length && (!(L[k] as string).trim() || /^\s/.test(L[k] as string))) k++;
    const seen = lastSeen(L, i + 1, k);
    if (m[1] !== undefined) marks[id] = { state: "pass", seen: seen ?? "" };
    else if (seen !== null) marks[id] = { state: "fail", seen: seen === NOTHING_PASTED ? "" : seen };
  }
  return marks;
}

// -- step fingerprints (ruling R-D10, memory #373): a saved mark counts only for the step it was
// made on. A mark carries the fingerprint of its step's own text; on load it applies only to the
// step that has that id AND that fingerprint, so a checklist corrected in place never moves a
// mark onto a renumbered or edited step.

/** cyrb53: a fast 53-bit string hash, as 14 hex digits. Not cryptographic; it tells step texts apart. */
export function hash53(s: string): string {
  let h1 = 0xdeadbeef;
  let h2 = 0x41c6ce57;
  for (let i = 0; i < s.length; i++) {
    const ch = s.charCodeAt(i);
    h1 = Math.imul(h1 ^ ch, 2654435761);
    h2 = Math.imul(h2 ^ ch, 1597334677);
  }
  h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507);
  h1 ^= Math.imul(h2 ^ (h2 >>> 13), 3266489909);
  h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507);
  h2 ^= Math.imul(h1 ^ (h1 >>> 13), 3266489909);
  return (4294967296 * (2097151 & h2) + (h1 >>> 0)).toString(16).padStart(14, "0");
}

/**
 * Each step's fingerprint: the hash of its box line (after the box itself, so a tick does not
 * change it) and its body lines as parsed, without "\r".
 */
export function stepFingerprints(raw: string, doc: ChecklistDoc): Map<string, string> {
  const L = splitLines(raw).map(bare);
  const fps = new Map<string, string>();
  for (const it of doc.items) {
    const lines = L.slice(it.line, it.end + 1);
    lines[0] = (lines[0] ?? "").slice(5);
    fps.set(it.id, hash53(lines.join("\n")));
  }
  return fps;
}

/** The marks with each one's step fingerprint set from `fps` (marks for unknown steps are left out). */
export function withFingerprints(marks: Marks, fps: ReadonlyMap<string, string>): Marks {
  const out: Marks = {};
  for (const [id, m] of Object.entries(marks)) {
    const fp = fps.get(id);
    if (fp !== undefined) out[id] = { ...m, fp };
  }
  return out;
}

/**
 * Saved marks that still belong to their steps, and the ids of those that do not: a mark whose
 * step vanished or whose fingerprint differs is dropped, never moved. Only marks that said
 * something (a state or evidence) are named as dropped.
 */
export function applySavedMarks(saved: Marks, fps: ReadonlyMap<string, string>): { marks: Marks; dropped: string[] } {
  const marks: Marks = {};
  const dropped: string[] = [];
  for (const [id, m] of Object.entries(saved)) {
    if (m.fp !== undefined && fps.get(id) === m.fp) marks[id] = m;
    else if (m.state || (m.seen || "").trim()) dropped.push(id);
  }
  return { marks, dropped };
}

// -- two writers of one checklist's marks (DASH-D1-010): two runner tabs, or a runner and Verify's
// Passes now. Each mark carries the time of its own change; the server keeps the newer of each
// step, a tab adopts a step saved elsewhere later than what it holds, and a save sends only the
// steps the tab changed.

/** A step's time: its own saved_at, or `fallback` (the file's or the draft's) for a mark without one. */
export function stepTime(m: Mark | undefined, fallback = 0): number {
  return typeof m?.saved_at === "number" ? m.saved_at : fallback;
}

/** The marks with each one's saved_at set: `fallback` for a mark from before per-step times. */
export function withStepTimes(marks: Marks, fallback: number | null | undefined): Marks {
  const out: Marks = {};
  for (const [id, m] of Object.entries(marks)) out[id] = typeof m.saved_at === "number" ? m : { ...m, saved_at: fallback ?? 0 };
  return out;
}

/**
 * The draft's steps changed later than the server's mark of the same step (or that the server has
 * no mark for), each with its time; a draft written before per-step times gives its own saved_at
 * to every step. `server` carries its step times (withStepTimes).
 */
export function newerDraftSteps(draft: MarksDraft, server: Marks): Marks {
  const out: Marks = {};
  for (const [id, m] of Object.entries(withStepTimes(draft.marks, draft.saved_at))) {
    const have = server[id];
    if (have === undefined || stepTime(m) > stepTime(have)) out[id] = m;
  }
  return out;
}

/** Whether two marks say the same thing: state, evidence and issue link (not the time or fingerprint). */
export function sameMark(a: Mark | undefined, b: Mark | undefined): boolean {
  return (a?.state ?? null) === (b?.state ?? null) && (a?.seen ?? "") === (b?.seen ?? "") && a?.issue === b?.issue;
}

/**
 * The tab's marks with each server mark adopted that is newer than the tab's own mark of its step,
 * in checklist order (`fps`): only onto the step with the mark's fingerprint (R-D10), and never
 * onto a step `keep` names (being edited, or with a change not yet saved). `changed` names the
 * adopted steps whose state, evidence or issue differs; a mark that only has a newer time is taken
 * quietly. The same `local` object comes back when nothing is adopted. `server` carries its step
 * times (withStepTimes).
 */
export function adoptNewer(local: Marks, server: Marks, fps: ReadonlyMap<string, string>, keep: (id: string) => boolean): { marks: Marks; changed: string[] } {
  let out = local;
  const changed: string[] = [];
  for (const [id, fp] of fps) {
    const m = server[id];
    if (!m || m.fp !== fp || stepTime(m) <= stepTime(local[id]) || keep(id)) continue;
    if (out === local) out = { ...local };
    out[id] = m;
    if (!sameMark(m, local[id])) changed.push(id);
  }
  return { marks: out, changed };
}
