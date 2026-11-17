// Concepts (DASH-D1-080): each project's concepts/**/*.md, read only. The list's filter and sorts, and
// the paths the screen reads. A concept row is the docs index's row (api/types Doc), from /api/concepts.
import type { Doc } from "../api/types";
import { projectValues, type FilterVariable } from "../screens/filters";
import { compareBy, type SortOption } from "../screens/sort";

export const CONCEPTS_ROUTE = "/concepts";
/** The URL keys: the open concept (`<project>:<path_rel>`) and the Project chips. */
export const CONCEPT_KEY = "concept";
export const PROJECT_KEY = "project";

export const CONCEPTS_LIST_PATH = "/api/concepts";

/** /api/concepts/<project>/<path_rel>, the path one URL segment (the server's route matches one per name). */
export function conceptReadPath(project: string, pathRel: string): string {
  return CONCEPTS_LIST_PATH + "/" + encodeURIComponent(project) + "/" + encodeURIComponent(pathRel);
}

/**
 * The list's filter variables (the standing rule, memory #384): Project, over the projects the
 * concepts come from and any chosen in the URL.
 */
export function conceptFilters(concepts: readonly Doc[], chosenProjects: readonly string[]): FilterVariable<Doc>[] {
  const names = [...new Set([...concepts.map((c) => c.project), ...chosenProjects])];
  return [{ key: PROJECT_KEY, label: "Project", field: "project", values: projectValues(names) }];
}

const updated = (d: Doc) => d.updated;
const title = (d: Doc) => d.title.toLowerCase();
const path = (d: Doc) => d.project + "/" + d.path_rel.toLowerCase();

/** The list's sorts: Updated (the default, newest first), Title and Path. */
export const CONCEPT_SORTS: readonly SortOption<Doc>[] = [
  { value: "updated", label: "Updated", asc: "Oldest first", desc: "Newest first", defaultDir: "desc", compare: compareBy(updated, path) },
  { value: "title", label: "Title", asc: "A–Z", desc: "Z–A", defaultDir: "asc", compare: compareBy(title, path) },
  { value: "path", label: "Path", asc: "A–Z", desc: "Z–A", defaultDir: "asc", compare: compareBy(path) },
];
