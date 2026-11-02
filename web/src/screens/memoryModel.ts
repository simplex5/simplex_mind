import type { MemoryType, RecallLimits, RecallState } from "../api/types";

// What Memory's screens share: the All entries and Archived lists (MemoryScreen.tsx), Needs review
// (memoryReview.tsx) and the New memory dialog (memoryDialogs.tsx).

/**
 * The memory scope of the user's own rules, seen from every scope (SIMP-D1-180). Every other scope is a
 * project's, simplex_mind among them; a project's memories are written under its own name.
 */
export const YOU_SCOPE = "you";

/** The brain's seven memory types (CLAUDE.md.ref, Rules of the data 6). */
export const MEMORY_TYPES: readonly MemoryType[] = ["fact", "preference", "event", "insight", "task", "relationship", "decision"];

/** The importance bands a chip chooses (DASH-D1-014), as `?imp=7-8,9-10`. */
export const IMPORTANCE_BANDS = [
  { value: "1-3", min: 1, max: 3 },
  { value: "4-6", min: 4, max: 6 },
  { value: "7-8", min: 7, max: 8 },
  { value: "9-10", min: 9, max: 10 },
] as const;

/** The band an importance falls in, or null. */
export function band(raw: unknown): string | null {
  const n = Number(raw);
  return IMPORTANCE_BANDS.find((b) => n >= b.min && n <= b.max)?.value ?? null;
}

const KEPT = "Nothing is deleted; you can restore it from Archived.";

/**
 * The Archive dialog's line, by the server's judgment of the entry (ruling memory #409): only an
 * entry recall may bring in "stops being recalled"; one below the floor or an old event is already
 * left out, so archiving takes it off the active list.
 */
export function archiveLine(e: RecallOf): string {
  const limits = e.recall_limits;
  if (e.recall === "eligible") return "It stops being recalled into Claude's sessions. " + KEPT;
  if (limits && e.recall === "below_importance")
    return "Recall already leaves it out at importance " + e.importance + " (the floor is " + limits.min_importance + "); archiving takes it off the active list. " + KEPT;
  if (limits && e.recall === "old_event")
    return "Recall already leaves it out, as an event older than " + limits.event_max_age_days + " days; archiving takes it off the active list. " + KEPT;
  return "It comes off the active list. " + KEPT;
}

/** The New memory dialog's hint, with recall's floor as the server read it (MIN_IMPORTANCE); null while unknown. */
export function importanceHint(floor: number | null | undefined): string {
  return floor ? "Recall may bring in entries of " + floor + " or more by itself." : "Recall may bring in entries at or above its importance floor by itself.";
}

/** What the recall wording reads: the server's judgment of the entry (ruling memory #409), its importance and scope. */
export interface RecallOf {
  recall?: RecallState | null;
  recall_limits?: RecallLimits | null;
  importance: number;
  scope: string;
}

/**
 * Where recall may bring an entry it can bring in (SIMP-D1-180): a project's into that project's sessions,
 * other projects' only when the prompt names the project or matches very strongly; a you entry anywhere,
 * after the session's project's own memories.
 */
export function reachOf(scope: string): string {
  return scope === YOU_SCOPE
    ? "recall may bring it into any session when a prompt matches it, after the session's project's own memories"
    : "recall may bring it into " + scope + " sessions when a prompt matches it; elsewhere only if a prompt names " + scope + " or matches very strongly";
}

/** What recall does with it, without the searchable part; null when the server sent no judgment. Never "every session". */
function recallClaim(e: RecallOf): string | null {
  const limits = e.recall_limits;
  if (e.recall === "eligible") return reachOf(e.scope);
  if (!limits) return null;
  if (e.recall === "below_importance") return "recall does not bring it in on its own at importance " + e.importance + " (the floor is " + limits.min_importance + ")";
  if (e.recall === "old_event") return "recall stops showing events after " + limits.event_max_age_days + " days, and this one is older";
  return null;
}

const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

/**
 * The warn box's recall sentence: "Recall may bring it into alpha sessions when a prompt matches
 * it." Out of recall's reach (below its floor, an old event) it says so and that it stays searchable.
 * `approved` leads a candidate's with "Approved, ". Empty when the server sent no judgment.
 */
export function recallLine(e: RecallOf, approved = false): string {
  const claim = recallClaim(e);
  if (!claim) return "";
  const tail = e.recall === "eligible" ? "." : "; it stays searchable.";
  return (approved ? "Approved, " + claim : capital(claim)) + tail;
}

/** The Restore dialog's line, by the same judgment of the entry as it would stand once restored. */
export function restoreLine(e: RecallOf): string {
  const claim = recallClaim(e);
  if (!claim) return "It is active again.";
  return (e.recall === "eligible" ? "It is active again. " : "It is active and searchable again. ") + capital(claim) + ".";
}
