import * as React from "react";
import { Brain, Folder, LayoutGrid, ListChecks, SquareKanban } from "lucide-react";
import { usePoll } from "../api";
import { Badge } from "../components/core/Badge";
import { Pictogram } from "../components/core/Pictogram";
import { SideNav, type SideNavProps } from "../components/app/SideNav";
import { Icon } from "../components/Icon";
import { navigate } from "../router";
import { kitMono } from "./kit";

export interface Health {
  ok: boolean;
  version: string;
  brain_root: string;
  brain_found: boolean;
}

/** One registered project as `GET /api/projects` lists it. */
export interface ProjectSummary {
  name: string;
}

/** Nav values are route paths; a project item's value is `project:<name>`. */
export function navSections(projects: readonly ProjectSummary[]): SideNavProps["sections"] {
  return [
    { items: [{ value: "/overview", label: "Overview", icon: <Icon icon={LayoutGrid} /> }] },
    { title: "Review", items: [{ value: "/checklists", label: "Checklists", icon: <Icon icon={ListChecks} /> }] },
    { title: "Workspace", items: [
      { value: "/board", label: "Board", icon: <Icon icon={SquareKanban} /> },
      { value: "/memory", label: "Memory", icon: <Icon icon={Brain} /> },
    ] },
    { title: "Projects", items: projects.map((p) => ({ value: "project:" + p.name, label: p.name, icon: <Icon icon={Folder} /> })) },
  ];
}

function onNav(value: string) {
  // Project items get their screen in DASH-D1-003; until then only route paths navigate.
  if (value.startsWith("/")) navigate(value);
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
      <span style={{ ...kitMono, fontSize: 10, color: "var(--text-faint)" }}>v0.1 · 127.0.0.1:4317</span>
    </div>
  );
}

/** The bezel frame, the SideNav and the screen column. `active` is the nav value to highlight. */
export function Shell({ active, children }: { active?: string; children?: React.ReactNode }) {
  const projects = usePoll<ProjectSummary[]>("/api/projects");
  return (
    <div style={{ height: "100vh", boxSizing: "border-box", padding: 12, background: "var(--surface-bezel)" }}>
      <div style={{ display: "flex", height: "100%", background: "var(--surface-page)", overflow: "hidden" }}>
        <SideNav value={active} onChange={onNav} sections={navSections(projects.data ?? [])} footer={<NavFooter />} />
        <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column" }}>{children}</div>
      </div>
    </div>
  );
}
