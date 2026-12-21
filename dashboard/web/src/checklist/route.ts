// The runner's URL for a checklist: /checklists/:project/:date/:name. A checklist's name repeats
// across days, so the day is part of the address.

const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

export function runnerPath(project: string, date: string, name: string): string {
  return `/checklists/${encodeURIComponent(project)}/${encodeURIComponent(date)}/${encodeURIComponent(name)}`;
}

/**
 * The runner's URL for a checklist path as the brain records it on a ticket
 * (`testing/2026-10-16/01-2026-10-16_x-manual-tests.md`), or as /api/checklists gives path_rel; a
 * checklist since moved under `<date>/completed/` opens from the same URL. Null when the path has
 * no day folder right above the file, or above its completed folder.
 */
export function checklistRoute(project: string, pathRel: string): string | null {
  const parts = pathRel.replace(/\\/g, "/").split("/").filter(Boolean);
  const name = parts[parts.length - 1];
  if (!name) return null;
  const date = [parts[parts.length - 2], parts[parts.length - 3]].find((p) => p !== undefined && DATE_RE.test(p));
  return date ? runnerPath(project, date, name) : null;
}

/** The API path of a checklist file (and, with a suffix, of its marks or reviewed routes). */
export function checklistApiPath(project: string, date: string, name: string, suffix = ""): string {
  return `/api/checklists/${encodeURIComponent(project)}/${encodeURIComponent(date)}/${encodeURIComponent(name)}${suffix}`;
}
