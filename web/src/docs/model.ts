// Review › Docs & notes (DASH-D1-032): the list's filters and sorts, the attached state read from the
// issues, and the paths the screen reads.
import type { Doc, DocGroup, Issue } from "../api/types";
import type { FilterVariable } from "../screens/filters";
import { compareBy, sortItems, type SortOption } from "../screens/sort";

export const DOCS_ROUTE = "/review/docs";
/** The URL keys: the open doc, the current issue (Attach's target), the search. */
export const DOC_KEY = "doc";
export const ISSUE_KEY = "issue";
export const SEARCH_KEY = "q";
export const PROJECT_KEY = "project";

/** The list's groups in order, each with its URL value (`?group=specs,sessions`) and its heading. */
export const DOC_GROUPS: readonly { group: DocGroup; value: string; heading: string }[] = [
  { group: "Specs", value: "specs", heading: "Specs" },
  { group: "Notes", value: "notes", heading: "Notes" },
  { group: "Records", value: "records", heading: "Records" },
  { group: "Session logs", value: "sessions", heading: "Session logs" },
];

/** A doc with the issues of its project whose Context names it. */
export interface DocRow extends Doc {
  attached: string[];
}

/** /api/docs, with the search when there is one (the server searches title, path and text). */
export function docsListPath(q: string): string {
  return "/api/docs" + (q.trim() ? "?" + new URLSearchParams({ q: q.trim() }).toString() : "");
}

/** /api/docs/<project>/<path_rel>, the path one URL segment (the server's route matches one per name). */
export function docReadPath(project: string, pathRel: string): string {
  return "/api/docs/" + encodeURIComponent(project) + "/" + encodeURIComponent(pathRel);
}

/** `<project>:<path_rel>` (a Doc id) as its two parts, or null. */
export function splitDocId(id: string): { project: string; path_rel: string } | null {
  const at = id.indexOf(":");
  if (at <= 0 || at === id.length - 1) return null;
  return { project: id.slice(0, at), path_rel: id.slice(at + 1) };
}

/** A path relative to a project's folder written one way: `./`, empty and `.` folders dropped, `a/../` folded. */
export function normDocPath(path: string): string {
  const out: string[] = [];
  for (const part of path.trim().replace(/\\/g, "/").split("/")) {
    if (part === "" || part === ".") continue;
    if (part === ".." && out.length && out[out.length - 1] !== "..") out.pop();
    else out.push(part);
  }
  return out.join("/");
}

/** Whether `issue` names the doc at `pathRel` of `project` in its Context. */
export function issueNames(issue: Pick<Issue, "project" | "docs">, project: string, pathRel: string): boolean {
  const want = normDocPath(pathRel);
  return issue.project === project && issue.docs.some((d) => normDocPath(d) === want);
}

/** The ids of the issues of the doc's project whose Context names it, in the order given. */
export function attachedTo(doc: Pick<Doc, "project" | "path_rel">, issues: readonly Issue[]): string[] {
  return issues.filter((i) => issueNames(i, doc.project, doc.path_rel)).map((i) => i.id);
}

export function withAttached(docs: readonly Doc[], issues: readonly Issue[] | null): DocRow[] {
  return docs.map((d) => ({ ...d, attached: issues ? attachedTo(d, issues) : [] }));
}

/** The issues have not answered yet: the Attached chips wait. */
export const ATTACHED_PENDING = "Waiting for the issues";

/**
 * The list's filter variables (the standing rule, memory #384): Group, Project (the projects the
 * docs come from, and any chosen in the URL) and Attached (to any issue, or to none).
 */
export function docFilters(docs: readonly Doc[], chosenProjects: readonly string[], issuesKnown: boolean): FilterVariable<DocRow>[] {
  const names = [...new Set([...docs.map((d) => d.project), ...chosenProjects])];
  return [
    { key: "group", label: "Group", field: "group", values: DOC_GROUPS.map((g) => ({ value: g.value, label: g.heading })),
      bucket: (raw) => DOC_GROUPS.find((g) => g.group === raw)?.value ?? null },
    { key: PROJECT_KEY, label: "Project", field: "project", values: names.map((n) => ({ value: n, label: n })) },
    { key: "attached", label: "Attached", field: "attached", values: [{ value: "yes", label: "To an issue" }, { value: "no", label: "Not attached" }],
      bucket: (raw) => (Array.isArray(raw) && raw.length > 0 ? "yes" : "no"), ...(issuesKnown ? {} : { pending: ATTACHED_PENDING }) },
  ];
}

const updated = (d: Doc) => d.updated;
const title = (d: Doc) => d.title.toLowerCase();
const path = (d: Doc) => d.project + "/" + d.path_rel.toLowerCase();

/** The list's sorts: Updated (the default, newest first), Title and Path. */
export const DOC_SORTS: readonly SortOption<DocRow>[] = [
  { value: "updated", label: "Updated", asc: "Oldest first", desc: "Newest first", defaultDir: "desc", compare: compareBy(updated, path) },
  { value: "title", label: "Title", asc: "A–Z", desc: "Z–A", defaultDir: "asc", compare: compareBy(title, path) },
  { value: "path", label: "Path", asc: "A–Z", desc: "Z–A", defaultDir: "asc", compare: compareBy(path) },
];

const RANK = { title: 0, path: 1, text: 2 } as const;

/**
 * The rows in the URL's sort; with a search, the server's rank comes first (title hits, then path
 * hits, then text hits), each rank in the URL's sort.
 */
export function sortDocs(rows: readonly DocRow[], query: URLSearchParams): DocRow[] {
  const sorted = sortItems(rows, query, DOC_SORTS);
  if (!(query.get(SEARCH_KEY) ?? "").trim()) return sorted;
  return sorted.sort((a, b) => (a.match ? RANK[a.match] : 3) - (b.match ? RANK[b.match] : 3));
}

/** The rows by group, in the list's group order; an empty group is left out. */
export function byGroup(rows: readonly DocRow[]): { heading: string; rows: DocRow[] }[] {
  return DOC_GROUPS.map((g) => ({ heading: g.heading, rows: rows.filter((r) => r.group === g.group) })).filter((g) => g.rows.length > 0);
}

/** `ATTACHED TO A, B`, or `NOT ATTACHED`. */
export function attachedLine(ids: readonly string[]): string {
  return ids.length ? "Attached to " + ids.join(", ") : "Not attached";
}

/** Why Attach cannot run, or null when it can. */
export function attachBlocked(doc: Pick<Doc, "project" | "path_rel">, issueId: string | null, issue: Issue | null, issuesKnown: boolean): string | null {
  if (!issueId) return "No current issue: open the Docs tab from an issue to attach to it";
  if (!issue) return issuesKnown ? "No issue " + issueId : "Loading " + issueId;
  if (issue.project !== doc.project) return issue.id + " is in " + issue.project + "; this doc is in " + doc.project;
  return null;
}
