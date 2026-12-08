// Add finding with screenshot on a failed step (DASH-D1-009 F29, ruling R-D51; the user's decision,
// memory #447): an issue found while running a checklist is a finding on the ticket the step refers
// to, never a new ticket. Pure data, no React: StepCard shows what this returns, the runner sends it.
import { plain } from "./blocks";
import type { ChecklistDoc, ChecklistItem } from "./parse";

export const ADD_FINDING = "Add finding with screenshot";
export const NO_TICKET_LINE = "This checklist names no ticket to add the finding to.";
export const CHOOSE_TICKET = "Choose a ticket";

/**
 * The ticket a failed step's finding goes to. `named`: the one candidate the step's own text names
 * (`step`), else the one its section heading names (`section`), else the checklist's only candidate
 * (`only`). `choose`: the user picks among the candidates. `none`: the checklist has no candidate.
 */
export type FindingTarget =
  | { kind: "named"; ticket: string; why: "step" | "section" | "only" }
  | { kind: "choose"; candidates: string[] }
  | { kind: "none" };

/** The step's text as the runner shows it (comments stripped by the parser): its title and every block. */
export function stepText(item: ChecklistItem): string {
  return [item.title, ...item.blocks.map((b) => (b.type === "table" ? b.rows.map((r) => r.join(" ")).join("\n") : b.text))].join("\n");
}

const escaped = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** The candidates `text` names, each as a whole id (not inside a longer one: `X-D1-0430` is not `X-D1-043`). */
export function namedIn(text: string, candidates: readonly string[]): string[] {
  return candidates.filter((id) => new RegExp("(?<![A-Za-z0-9-])" + escaped(id) + "(?![A-Za-z0-9])").test(text));
}

/**
 * Ruling R-D51: among the checklist's own tickets (`candidates`: the ids its title names, then the
 * tickets that record it, less done, won't-fix and merged ones (R-D52); the file route's
 * finding_tickets), the one the step names, else the one its section heading names, else the only
 * one; otherwise the user chooses. An id the step or heading names that is not a candidate never
 * counts, so a step naming only a closed ticket falls through to the next rule.
 */
export function findingTarget(doc: ChecklistDoc, item: ChecklistItem, candidates: readonly string[]): FindingTarget {
  if (candidates.length === 0) return { kind: "none" };
  const inStep = namedIn(stepText(item), candidates);
  if (inStep.length === 1) return { kind: "named", ticket: inStep[0] as string, why: "step" };
  const section = doc.sections.find((s) => s.content.some((c) => c.kind === "item" && c.item.id === item.id));
  const inSection = namedIn(section?.title ?? "", candidates);
  if (inSection.length === 1) return { kind: "named", ticket: inSection[0] as string, why: "section" };
  if (candidates.length === 1) return { kind: "named", ticket: candidates[0] as string, why: "only" };
  return { kind: "choose", candidates: [...candidates] };
}

const WHY: Record<"step" | "section" | "only", string> = {
  step: "named in this step",
  section: "named in its section",
  only: "the checklist's ticket",
};

/** The line under the button naming the target and why: `To DASH-D1-043, named in this step`. */
export function targetLine(ticket: string, why: "step" | "section" | "only"): string {
  return "To " + ticket + ", " + WHY[why];
}

/** The finding route's body from the step: its title and Pass lines without inline marks, what the user saw, the capture. */
export function findingFromStep(item: ChecklistItem, ticket: string, seen: string, capture: string | null) {
  const pass = item.blocks.flatMap((b) => (b.type === "pass" ? [plain(b.text)] : [])).join("\n");
  return { step: item.id, ticket, title: plain(item.title).trim(), expected: pass, actual: seen, capture };
}

/** The toast after Add finding; a parked ticket (the brain's warning) adds why it stays parked. */
export function findingToast(ticket: string, seq: number, parked: boolean): string {
  const added = "F" + seq + " added to " + ticket;
  return parked ? added + " · " + ticket + " is parked; it stays parked until F" + seq + " is resolved" : added;
}

/** The Board with the ticket open (it shows any ticket, of any type). */
export function boardHref(ticket: string): string {
  return "/board?ticket=" + encodeURIComponent(ticket);
}
