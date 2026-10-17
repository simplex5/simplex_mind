// The packet for Claude Code (DATA_MODEL.md "Issue packet", README §1 and §1b): one issue's write-up
// as the text Claude reads, wrapped in a prompt template, and the batch of several in one prompt.
// Pure text, no React. Adapted from the hand-off: the second line names the project with its branch
// and commit (there are no reviews), repro steps are numbered and indented two spaces as the
// prototype writes them (ReviewIssues.jsx), the screenshot is the stored capture's path with the
// pinned copy's path when it exists and there are pins, and every dash is a plain hyphen (no em dash
// in written output).
import type { CaptureContext, Issue, IssueProject, PromptTemplate } from "../api/types";
import { clockTime, isFailed, orderConsole } from "./context";

/** The batch prompt's line between the template's intro and the issues (README §1b). */
export const BATCH_LINE = "Fix these in order. Finish and test each one before starting the next.";
export const BATCH_SEPARATOR = "---";
/** Until the Claude runner exists, Send is shown disabled and Copy does the work (ruling R-D19). */
export const SEND_LATER = "Sending arrives with the Claude runner (DASH-D1-037)";

/** A pin coordinate as the description writes it: a whole number bare, else one decimal. */
function pct(v: number): string {
  return Number.isInteger(v) ? String(v) : v.toFixed(1);
}

/**
 * One issue's packet:
 *
 *     ## ALPH-D1-012 · Pass panel clips countdown at 1280px
 *     ground-ui @ feat/pass-panel (a41c9e2)
 *     Severity: major · Area: Pass panel
 *
 *     Expected / Actual / Repro steps / Console / Failed requests / Screenshot (pins, Pinned copy) / Context
 *
 * Area is left out when blank, and each section when it has nothing in it. A screenshot whose file is
 * gone is named by its capture id and said to be missing, so its pin notes still reach Claude.
 * `context` is the screenshot's captured context when the editor's Include in packet switch is on
 * (README §1b "console + failed requests (when included)"): its errors and warnings as
 * `  [HH:MM:SS] kind: text` oldest first, and its failed requests (>= 400, or 0) as
 * `  METHOD url -> status (N ms)` in the order they were made, whatever the editor's chips and order show.
 */
export function issuePacket(issue: Issue, project: IssueProject | undefined, context: CaptureContext | null = null): string {
  const area = issue.area.trim();
  const head = [
    `## ${issue.id} · ${issue.title.trim() || "Untitled issue"}`,
    `${issue.project} @ ${project?.branch ?? "-"} (${project?.commit ?? "-"})`,
    `Severity: ${issue.severity ?? "-"}` + (area ? ` · Area: ${area}` : ""),
  ].join("\n");
  const sections: string[] = [];
  const expected = issue.expected.trim();
  const actual = issue.actual.trim();
  if (expected) sections.push("Expected\n" + expected);
  if (actual) sections.push("Actual\n" + actual);
  const steps = issue.repro.map((s) => s.trim()).filter(Boolean);
  if (steps.length) sections.push(["Repro steps", ...steps.map((s, i) => `  ${i + 1}. ${s}`)].join("\n"));
  if (context) {
    // a text of several lines (a stack trace) keeps its lines, indented under its own
    const logged = orderConsole(context.console, "asc").filter((l) => l.kind === "error" || l.kind === "warn")
      .map((l) => `  [${clockTime(l.time)}] ${l.kind}: ${l.text.replace(/\r?\n/g, "\n    ")}`);
    if (logged.length) sections.push(["Console", ...logged].join("\n"));
    const failed = context.network.filter(isFailed).map((r) => `  ${r.method} ${r.url} -> ${r.status} (${Math.round(r.ms)} ms)`);
    if (failed.length) sections.push(["Failed requests", ...failed].join("\n"));
  }
  if (issue.capture) {
    const lines = [`Screenshot: ${issue.capture_path ?? issue.capture + " (file missing)"}`];
    issue.pins.forEach((p, i) => {
      const note = p.note.trim();
      lines.push(`  [${i + 1}] at ${pct(p.x)}%, ${pct(p.y)}%` + (note ? ` - ${note}` : ""));
    });
    // a copy is only named while there are pins to see on it (a stale file must never be pointed at)
    if (issue.capture_path && issue.pinned_image_path && issue.pins.length > 0) lines.push(`Pinned copy: ${issue.pinned_image_path}`);
    sections.push(lines.join("\n"));
  }
  const docs = issue.docs.map((d) => d.trim()).filter(Boolean);
  if (docs.length) sections.push(["Context", ...docs.map((d) => "  " + d)].join("\n"));
  return [head, ...sections].join("\n\n");
}

/** `intro`, a blank line, `body`, and a blank line and `outro` when the template has one. */
export function withTemplate(template: PromptTemplate, body: string): string {
  return (template.intro ? template.intro + "\n\n" : "") + body + (template.outro ? "\n\n" + template.outro : "");
}

/**
 * BATCH_LINE, then each issue's packet in order with a `---` line between them; `contexts` holds, by
 * issue id, the captured context of each issue whose Include in packet switch is on (the same Console
 * and Failed requests sections as its own packet).
 */
export function batchBody(issues: readonly Issue[], projects: readonly IssueProject[], contexts: Readonly<Record<string, CaptureContext | null>> = {}): string {
  const packets = issues.map((i) => issuePacket(i, projects.find((p) => p.name === i.project), contexts[i.id] ?? null));
  return BATCH_LINE + "\n\n" + packets.join("\n\n" + BATCH_SEPARATOR + "\n\n");
}

/** Several issues as one prompt: the intro, BATCH_LINE, each packet in order with `---` between, the outro. */
export function batchPacket(template: PromptTemplate, issues: readonly Issue[], projects: readonly IssueProject[],
  contexts: Readonly<Record<string, CaptureContext | null>> = {}): string {
  return withTemplate(template, batchBody(issues, projects, contexts));
}
