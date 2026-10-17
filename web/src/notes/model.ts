// Notes (DASH-D1-029): the note as the server answers it (server/routes/notes.py), and the list's sorts
// and filters (the standing rule, memory #384), each kept in the URL (memory #381).
import { compareBy, sortItems, type SortOption } from "../screens/sort";
import { projectValues, type FilterVariable } from "../screens/filters";

export type Promoted = { kind: "issue"; id: string } | { kind: "memory"; id: number };

export interface Note {
  id: string;
  project: string;
  text: string;
  /** UTC ISO 8601: when it was written. */
  time: string;
  /** UTC ISO 8601: when its text last changed; null until then (a pin is not an edit). */
  edited: string | null;
  pinned: boolean;
  promoted: Promoted | null;
  /** UTC ISO 8601: when it was deleted; only on a note of the Deleted view. */
  deleted?: string | null;
}

export interface NoteList { notes: Note[] }

/** The answer of POST /api/notes/:id/memory. */
export interface SavedToMemory { note: Note; memory_id: number; warning: string | null }

/** The server's cap on a note's text (server/notes.py TEXT_MAX), in characters as textLength counts them. */
export const TEXT_MAX = 20000;
export const NOTES_POLL_MS = 5000;
export const BRAIN_PROJECT = "simplex_mind";
/** `?view=deleted`: the deleted notes, with Restore; no `view` is the live ones. */
export const DELETED_VIEW = "deleted";
/** `?pinfirst=0`: the sort alone, pinned notes not lifted to the top. */
export const PIN_FIRST_KEY = "pinfirst";

/** The scope a note, or a New memory, is saved to memory under (routes/common.py memory_scope): its project, or global for simplex_mind's own. */
export function memoryScope(project: string): string {
  return project === BRAIN_PROJECT ? "global" : project;
}

/**
 * A text's length as the server's clean_text counts it: line ends made \n, trimmed, then code points
 * (Python's len), not UTF-16 units (`.length`), so an emoji is one character, as the server takes it.
 */
export function textLength(text: string): number {
  return Array.from(text.replace(/\r\n?/g, "\n").trim()).length;
}

/** The stamp an editor opens a note with and sends back as `base` (server/notes.py base_of): when its text last changed, or when it was written. */
export function baseOf(note: Note): string {
  return note.edited ?? note.time;
}

/** `/memory?id=12`, `/review/issues?id=ALPH-1`: where a promoted note's badge leads. */
export function promotedHref(p: Promoted): string {
  return p.kind === "issue" ? "/review/issues?id=" + encodeURIComponent(p.id) : "/memory?id=" + p.id;
}

/** `issue ALPH-D1-3`, `memory #12`. */
export function promotedLabel(p: Promoted): string {
  return p.kind === "issue" ? "issue " + p.id : "memory #" + p.id;
}

const DATES = { asc: "Oldest first", desc: "Newest first" } as const;
const byTime = (n: Note) => n.time;
const byId = (n: Note) => n.id;

/** The live list's sorts: Date created (the default, newest first) and Last edited (a note never edited counts from when it was written). */
export const NOTE_SORTS: readonly SortOption<Note>[] = [
  { value: "created", label: "Date created", ...DATES, defaultDir: "desc", compare: compareBy(byTime, byId) },
  { value: "edited", label: "Last edited", ...DATES, defaultDir: "desc", compare: compareBy((n) => n.edited ?? n.time, byTime, byId) },
];

/** The Deleted view's sorts: Date deleted (the default, newest first), then the live list's. */
export const DELETED_SORTS: readonly SortOption<Note>[] = [
  { value: "deleted", label: "Date deleted", ...DATES, defaultDir: "desc", compare: compareBy((n) => n.deleted ?? null, byTime, byId) },
  ...NOTE_SORTS,
];

/** Whether pinned notes go first: the default, unless `?pinfirst=0`. The Deleted view never lifts them. */
export function pinFirst(query: URLSearchParams, deletedView: boolean): boolean {
  return !deletedView && query.get(PIN_FIRST_KEY) !== "0";
}

/** The notes in the URL's order: the chosen sort, then (unless turned off) pinned notes first, each group keeping that order. */
export function sortNotes(items: readonly Note[], query: URLSearchParams, deletedView: boolean): Note[] {
  const sorted = sortItems(items, query, deletedView ? DELETED_SORTS : NOTE_SORTS);
  if (!pinFirst(query, deletedView)) return sorted;
  return [...sorted.filter((n) => n.pinned), ...sorted.filter((n) => !n.pinned)];
}

export const PINNED_FILTER: FilterVariable<Note> = {
  key: "pinned", label: "Pinned", field: "pinned",
  values: [{ value: "yes", label: "Pinned" }, { value: "no", label: "Not pinned" }],
  bucket: (raw) => (raw ? "yes" : "no"),
};

export const PROMOTED_FILTER: FilterVariable<Note> = {
  key: "promoted", label: "Promoted", field: "promoted",
  values: [{ value: "issue", label: "To issue" }, { value: "memory", label: "To memory" }, { value: "none", label: "Not promoted" }],
  bucket: (raw) => (raw && typeof raw === "object" && "kind" in raw ? String(raw.kind) : "none"),
};

/** The Project chips over the projects given (registered ones, and any a note names that is no longer registered). */
export function projectFilter(projects: readonly string[]): FilterVariable<Note> {
  return { key: "project", label: "Project", field: "project", values: projectValues(projects), all: "All" };
}

/** Whether a note's text holds the search (case-blind); an empty search holds everything. */
export function matches(note: Note, q: string): boolean {
  const needle = q.trim().toLowerCase();
  return !needle || note.text.toLowerCase().includes(needle);
}
