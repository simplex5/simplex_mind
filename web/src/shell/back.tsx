import { ArrowLeft } from "lucide-react";
import { IconButton } from "../components/core/IconButton";
import { Icon } from "../components/Icon";
import { historyDepth, matchPath, navigate, queryString, useHistoryDepth, usePathname, useSearch } from "../router";

/**
 * The screen a subsection belongs to, with the list's filters kept, or null when the view is not a
 * subsection: a ticket panel (`/board?ticket=`) goes to the Board with the same query less the
 * ticket, a memory entry (`/memory?id=`) to Memory with the same filters, an issue
 * (`/review/issues?id=`) to the issue list with the same filters, a ticket's or a slug's rounds
 * (`/rounds?ticket=`, `/rounds?project=&slug=`) to the Rounds picker with its sort and chips, a session
 * (`/sessions?id=`) to the session list with the same filters, a doc (`/review/docs?doc=`) to the
 * docs list with the same search and filters, a note open for editing (`/notes?id=`) to the notes
 * with the same filters, and the checklist runner to the
 * checklist list of its project. Verify is no subsection: every Verify URL carries `?id=` (the open
 * issue is picked from the queue), so its queues without the id would only pick the first issue again.
 */
export function parentOf(pathname: string, search: string): string | null {
  const query = new URLSearchParams(search);
  const without = (key: string) => {
    query.delete(key);
    return pathname + queryString(query);
  };
  if (pathname === "/board" && query.get("ticket")) return without("ticket");
  if (pathname === "/memory" && query.get("id")) return without("id");
  if (pathname === "/review/issues" && query.get("id")) return without("id");
  if (pathname === "/rounds" && (query.get("ticket") || query.get("slug"))) {
    for (const key of ["ticket", "project", "slug", "round"]) query.delete(key);
    return pathname + queryString(query);
  }
  if (pathname === "/sessions" && query.get("id")) {
    query.delete("call");   // a tool call belongs to the session
    return without("id");
  }
  if (pathname === "/review/docs" && query.get("doc")) return without("doc");
  if (pathname === "/notes" && query.get("id")) return without("id");
  const runner = matchPath("/checklists/:project/:date/:name", pathname);
  if (runner) return "/checklists" + queryString(new URLSearchParams({ project: runner.project ?? "" }));
  return null;
}

/**
 * Back: history.back() when the entry before this one is the app's (its depth counter says so), so
 * the list comes back as it was left; otherwise the subsection's parent, in place of this entry.
 * The browser's own Back and the mouse's back button take the same history step.
 */
export function goBack(): void {
  if (historyDepth() > 0) {
    window.history.back();
    return;
  }
  const parent = parentOf(window.location.pathname, window.location.search);
  if (parent) navigate(parent, { replace: true });
}

/** The TopBar's Back button: shown on a subsection, or whenever there is an in-app entry to go back to. */
export function BackButton() {
  const pathname = usePathname();
  const search = useSearch();
  const depth = useHistoryDepth();
  if (depth === 0 && parentOf(pathname, search) === null) return null;
  return <IconButton size="sm" label="Back" data-testid="back" onClick={goBack}><Icon icon={ArrowLeft} size={16} /></IconButton>;
}
