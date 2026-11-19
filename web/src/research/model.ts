// Research (DASH-D1-082): each project's research/**/*.md and *.html, read only. The list's filters and
// sorts, the paths the screen reads, and how an HTML file is framed. A row is the docs index's row
// (api/types Doc), from /api/research.
import type { Doc } from "../api/types";
import { projectValues, type FilterVariable } from "../screens/filters";
import { compareBy, type SortOption } from "../screens/sort";

export const RESEARCH_ROUTE = "/research";
/** The URL keys: the open file (`<project>:<path_rel>`), the Project chips and the Format chips. */
export const FILE_KEY = "file";
export const PROJECT_KEY = "project";
export const FORMAT_KEY = "format";

export const RESEARCH_LIST_PATH = "/api/research";

/** /api/research/<project>/<path_rel>, the path one URL segment (the server's route matches one per name). */
export function researchReadPath(project: string, pathRel: string): string {
  return RESEARCH_LIST_PATH + "/" + encodeURIComponent(project) + "/" + encodeURIComponent(pathRel);
}

/** "html" for a web page, else "md". */
export function formatOf(pathRel: string): "html" | "md" {
  return pathRel.toLowerCase().endsWith(".html") ? "html" : "md";
}

/**
 * The list's filter variables (the standing rule, memory #384): Project, over the projects the files
 * come from and any chosen in the URL, and Format (Markdown or Web page).
 */
export function researchFilters(files: readonly Doc[], chosenProjects: readonly string[]): FilterVariable<Doc>[] {
  const names = [...new Set([...files.map((f) => f.project), ...chosenProjects])];
  return [
    { key: PROJECT_KEY, label: "Project", field: "project", values: projectValues(names) },
    { key: FORMAT_KEY, label: "Format", field: "path_rel", values: [{ value: "md", label: "Markdown" }, { value: "html", label: "Web page" }],
      bucket: (raw) => (typeof raw === "string" ? formatOf(raw) : null) },
  ];
}

const updated = (d: Doc) => d.updated;
const title = (d: Doc) => d.title.toLowerCase();
const path = (d: Doc) => d.project + "/" + d.path_rel.toLowerCase();
const project = (d: Doc) => d.project.toLowerCase();

/** The list's sorts: Updated (the default, newest first), Title, Project and Path. */
export const RESEARCH_SORTS: readonly SortOption<Doc>[] = [
  { value: "updated", label: "Updated", asc: "Oldest first", desc: "Newest first", defaultDir: "desc", compare: compareBy(updated, path) },
  { value: "title", label: "Title", asc: "A–Z", desc: "Z–A", defaultDir: "asc", compare: compareBy(title, path) },
  { value: "project", label: "Project", asc: "A–Z", desc: "Z–A", defaultDir: "asc", compare: compareBy(project, path) },
  { value: "path", label: "Path", asc: "A–Z", desc: "Z–A", defaultDir: "asc", compare: compareBy(path) },
];

/**
 * The policy put at the top of a research web page before it is framed: nothing is fetched (no
 * scripts, images, fonts or styles from the network), only the page's own inline styles and data:
 * images apply. The frame's sandbox (FRAME_SANDBOX) already stops scripts, forms and the page's access
 * to this dashboard (the token in localStorage); this keeps a saved web page from calling out.
 */
export const FRAME_POLICY = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:";

/**
 * The frame's sandbox: no scripts, forms or same-origin; only a link may open a new tab, outside the
 * sandbox, since the sites a research page cites mostly refuse to be shown inside a frame.
 */
export const FRAME_SANDBOX = "allow-popups allow-popups-to-escape-sandbox";

/**
 * The page's text with FRAME_POLICY and a `<base target="_blank">` (every link opens a new tab) as the
 * first things in its <head>, or at its start when it has none.
 */
export function framedHtml(text: string): string {
  const meta = `<meta http-equiv="Content-Security-Policy" content="${FRAME_POLICY}"><base target="_blank">`;
  const head = /<head(\s[^>]*)?>/i.exec(text);
  if (head) {
    const at = head.index + head[0].length;
    return text.slice(0, at) + meta + text.slice(at);
  }
  return meta + text;
}
