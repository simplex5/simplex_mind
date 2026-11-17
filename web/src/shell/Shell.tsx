import * as React from "react";
import { Brain, Bug, CopyCheck, FileText, Folder, Goal, History, Images, LayoutGrid, ListChecks, MessageSquareWarning, NotebookPen, ScrollText, SquareKanban, SquareTerminal } from "lucide-react";
import { usePoll } from "../api";
import type { Project, SessionList } from "../api/types";
import { Badge } from "../components/core/Badge";
import { Pictogram } from "../components/core/Pictogram";
import { SideNav, type SideNavProps } from "../components/app/SideNav";
import { Icon } from "../components/Icon";
import { navigateIfNew } from "../router";
import { kitMono } from "./kit";
import { overviewCount, useOverview } from "./overview";

export interface Health {
  ok: boolean;
  version: string;
  brain_root: string;
  brain_found: boolean;
}

const clipLine: React.CSSProperties = { overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" };

/**
 * A project item: its name, and its simplex_mind branch on a faint line under it. SideNav (as in
 * the design) wraps a label in a bare <span> flex item, whose min-width:auto is the label's
 * min-content width. A one-column `minmax(0, 1fr)` grid has a min-content width of 0, so that span
 * can shrink to the row and each line ellipsises inside it; SideNav itself is unchanged.
 */
function projectLabel(p: Pick<Project, "name" | "branch">): React.ReactNode {
  return (
    <span data-testid="project-label" style={{ display: "grid", gridTemplateColumns: "minmax(0, 1fr)", lineHeight: 1.2 }}>
      <span style={clipLine}>{p.name}</span>
      {p.branch && <span data-testid="project-branch" style={{ ...kitMono, ...clipLine, fontSize: 10, color: "var(--text-faint)" }}>{p.branch}</span>}
    </span>
  );
}

export interface NavCounts {
  /** Board: tickets awaiting you. */
  board?: number;
  /** Memory: active memories. */
  memory?: number;
  /** Sessions: the sessions in the brain's conversation history. */
  sessions?: number;
}

/** Nav values are route paths; a project item's value is `project:<name>`. */
export function navSections(projects: readonly Pick<Project, "name" | "branch">[], counts: NavCounts = {}): SideNavProps["sections"] {
  return [
    { items: [{ value: "/overview", label: "Overview", icon: <Icon icon={LayoutGrid} /> }] },
    { title: "Review", items: [
      { value: "/review/issues", label: "Issues", icon: <Icon icon={MessageSquareWarning} /> },
      { value: "/checklists", label: "Checklists", icon: <Icon icon={ListChecks} /> },
      { value: "/review/captures", label: "Captures", icon: <Icon icon={Images} /> },
      { value: "/review/verify", label: "Verify", icon: <Icon icon={CopyCheck} /> },
      { value: "/review/docs", label: "Docs & notes", icon: <Icon icon={FileText} /> },
    ] },
    { title: "Workspace", items: [
      { value: "/sessions", label: "Sessions", icon: <Icon icon={SquareTerminal} />, count: counts.sessions },
      { value: "/board", label: "Board", icon: <Icon icon={SquareKanban} />, count: counts.board },
      { value: "/goals", label: "Goals", icon: <Icon icon={Goal} /> },
      { value: "/devlog", label: "Devlog", icon: <Icon icon={ScrollText} /> },
      { value: "/known-issues", label: "Known issues", icon: <Icon icon={Bug} /> },
      { value: "/rounds", label: "Rounds", icon: <Icon icon={History} /> },
      { value: "/memory", label: "Memory", icon: <Icon icon={Brain} />, count: counts.memory },
      { value: "/notes", label: "Notes", icon: <Icon icon={NotebookPen} /> },
    ] },
    { title: "Projects", items: projects.map((p) => ({ value: "project:" + p.name, label: projectLabel(p), icon: <Icon icon={Folder} /> })) },
  ];
}

/** A route path navigates as it is; a project item opens the Board filtered to that project. */
export function navTarget(value: string): string | null {
  if (value.startsWith("/")) return value;
  if (value.startsWith("project:")) return "/board?project=" + encodeURIComponent(value.slice("project:".length));
  return null;
}

function onNav(value: string) {
  const to = navTarget(value);
  if (to) navigateIfNew(to);   // the section already open adds no entry
}

function NavFooter() {
  const health = usePoll<Health>("/api/health");
  const linked = health.data !== null && health.data.ok && health.error === null;
  // 401: the server is up but this page has no valid token (none yet, or --new-token rotated it).
  const unlinked = health.error !== null && health.error.status === 401;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      <div style={{ display: "flex", gap: 10, alignItems: "flex-end" }}><Pictogram kind="desktop" highlight /></div>
      <div>
        {linked ? <Badge tone="ok" dot>Server linked</Badge>
          : unlinked ? <Badge tone="warn" dot title={health.error?.message} style={{ whiteSpace: "normal", height: "auto", padding: "3px 7px" }}>Not linked · open the URL the server printed</Badge>
          : <Badge tone="danger" dot title={health.error?.message}>Server offline</Badge>}
      </div>
      <span style={{ fontFamily: "var(--font-display)", fontSize: 18, color: "var(--lavender)" }}>64K RAM SYSTEM · 38911 BYTES FREE</span>
      <span style={{ ...kitMono, fontSize: 10, color: "var(--text-faint)" }}>v0.1 · {window.location.host}</span>
    </div>
  );
}

/** The Sessions count: one row of /api/sessions carries the total (DASH-D1-030). */
export const SESSIONS_COUNT_PATH = "/api/sessions?limit=1";
const SESSIONS_COUNT_MS = 15000;

/**
 * localStorage key of the SideNav's collapsed state (DASH-D1-054): a per-browser convenience, so
 * not in the URL. "1" is collapsed; anything else, or storage that cannot be read, is expanded.
 */
export const NAV_COLLAPSED_KEY = "sm.sidenav.collapsed";

function useNavCollapsed(): [boolean, (collapsed: boolean) => void] {
  const [collapsed, setCollapsed] = React.useState(() => {
    try {
      return window.localStorage.getItem(NAV_COLLAPSED_KEY) === "1";
    } catch {
      return false;
    }
  });
  const change = React.useCallback((next: boolean) => {
    setCollapsed(next);
    try {
      window.localStorage.setItem(NAV_COLLAPSED_KEY, next ? "1" : "0");
    } catch {
      // storage blocked: the menu still toggles, it is just not remembered
    }
  }, []);
  return [collapsed, change];
}

/** The bezel frame, the SideNav and the screen column. `active` is the nav value to highlight. */
export function Shell({ active, children }: { active?: string; children?: React.ReactNode }) {
  const projects = usePoll<Project[]>("/api/projects");
  const overview = useOverview();
  const sessions = usePoll<SessionList>(SESSIONS_COUNT_PATH, SESSIONS_COUNT_MS);
  const counts = { board: overviewCount(overview.data, "awaiting_you"), memory: overviewCount(overview.data, "memories_active"), sessions: sessions.data?.total };
  const [collapsed, setCollapsed] = useNavCollapsed();
  return (
    <div style={{ height: "100vh", boxSizing: "border-box", padding: 12, background: "var(--surface-bezel)" }}>
      <div style={{ display: "flex", height: "100%", background: "var(--surface-page)", overflow: "hidden" }}>
        <SideNav value={active} onChange={onNav} sections={navSections(projects.data ?? [], counts)} footer={<NavFooter />} collapsed={collapsed} onCollapsedChange={setCollapsed} />
        <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column" }}>{children}</div>
      </div>
    </div>
  );
}
