import * as React from "react";
import { Copy, GitBranch } from "lucide-react";
import { type PollState, usePoll } from "../api";
import type { Overview, Project, ProjectCounts } from "../api/types";
import { Badge } from "../components/core/Badge";
import { Card } from "../components/core/Card";
import { IconButton } from "../components/core/IconButton";
import { StatReadout } from "../components/data/StatReadout";
import { Icon } from "../components/Icon";
import { navigate, useSearchParams } from "../router";
import { TopBar } from "../shell/TopBar";
import { kitMono } from "../shell/kit";
import { useOverview } from "../shell/overview";
import { keepProductName } from "../shell/productName";
import { useCopy } from "../shell/copy";
import { applyFilters, FilterRow, type FilterVariable } from "./filters";
import { compareBy, sortItems, SortControls, type SortOption } from "./sort";
import { DashedNote, ErrorNote, ListState } from "./states";
import { RecentSessions } from "../sessions/RecentSessions";

/** The review queues the digest names, with the command that reviews each. Nothing runs from the browser. */
export const QUEUES = [
  { key: "distill_pending", label: "Memory candidates", command: "simplex distill --review" },
  { key: "sweep_pending", label: "Retire candidates", command: "simplex memory sweep --review" },
] as const;

const mono: React.CSSProperties = { fontFamily: "var(--font-mono)", fontSize: 12.5 };

const at = (iso: string | null): number | null => {
  const t = iso ? Date.parse(iso) : NaN;
  return Number.isNaN(t) ? null : t;
};
const byName = (p: Project) => p.name.toLowerCase();

/**
 * The project cards' sorts (DASH-D1-015), as `?sort=modified&dir=desc`. The dates come from
 * /api/projects; a project without one (its folder is gone) sorts last either way, and equal dates
 * fall back to the name.
 */
export const PROJECT_SORTS: readonly SortOption<Project>[] = [
  { value: "name", label: "Name (A–Z)", asc: "A–Z", desc: "Z–A", defaultDir: "asc", compare: compareBy(byName) },
  { value: "created", label: "Date created", asc: "Oldest first", desc: "Newest first", defaultDir: "desc", compare: compareBy((p) => at(p.created_at), byName) },
  { value: "modified", label: "Last modified", asc: "Oldest first", desc: "Newest first", defaultDir: "desc", compare: compareBy((p) => at(p.modified_at), byName) },
];

/** A project card's row: the project with its /api/overview counts (null when it has none: its folder is gone). */
export type ProjectRow = Project & { awaiting_you: number | null; pending_checklists: number | null };

const hasSome = (raw: unknown): string | null => (typeof raw === "number" && raw > 0 ? "yes" : null);

/**
 * The project cards' chips (DASH-D1-026), each a one-chip group, so two chips mean both:
 * `?awaiting=yes` has tickets awaiting you, `pending=yes` has pending checklists (both from
 * /api/overview per_project), `active=yes` is the active project only (/api/projects `active`: the
 * project whose `branch:` the simplex_mind checkout is on, project_resolver.get_active_project()),
 * and `missing=hide` hides the projects whose folder is gone (`path_exists`).
 */
export const PROJECT_FILTERS: readonly FilterVariable<ProjectRow>[] = [
  { key: "awaiting", label: "Has tickets awaiting you", hideLabel: true, field: "awaiting_you", values: [{ value: "yes", label: "Has tickets awaiting you" }], bucket: hasSome },
  { key: "pending", label: "Has pending checklists", hideLabel: true, field: "pending_checklists", values: [{ value: "yes", label: "Has pending checklists" }], bucket: hasSome },
  { key: "active", label: "Active project only", hideLabel: true, field: "active", values: [{ value: "yes", label: "Active project only" }], bucket: (raw) => (raw === true ? "yes" : null) },
  { key: "missing", label: "Hide missing folders", hideLabel: true, field: "path_exists", values: [{ value: "hide", label: "Hide missing folders" }], bucket: (raw) => (raw === true ? "hide" : null) },
];

/** A same-origin link that moves through the router instead of reloading the page. */
function NavLink({ to, children }: { to: string; children: React.ReactNode }) {
  return (
    <a href={to} onClick={(e) => { e.preventDefault(); navigate(to); }} style={{ ...kitMono, color: "var(--link)", textDecoration: "none" }}>{children}</a>
  );
}

function QueueLine({ label, count, command }: { label: string; count: number; command: string }) {
  const copy = useCopy();
  return (
    <div data-testid="queue" style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
      <Badge tone="warn" dot>{label + " · " + count}</Badge>
      <code style={{ ...mono, color: "var(--text-bright)" }}>{command}</code>
      <IconButton size="sm" variant="ghost" label={"Copy " + command} onClick={() => { void copy(command, "Command copied"); }}><Icon icon={Copy} size={14} /></IconButton>
    </div>
  );
}

/**
 * One registered project (ruling R-D13: every /api/projects entry, joined with its per_project
 * counts). A project whose folder is gone is a dashed card marked FOLDER MISSING, with no counts and
 * no links; /api/overview counts no project without a folder.
 */
function ProjectCard({ project, counts }: { project: Project; counts: ProjectCounts | undefined }) {
  const gone = !project.path_exists;
  const q = "?project=" + encodeURIComponent(project.name);
  const n = (v: number | undefined) => (v === undefined ? "—" : v);
  return (
    <Card data-testid={"project-card-" + project.name} data-gone={gone ? "" : undefined} style={gone ? { borderStyle: "dashed" } : undefined}>
      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <span style={{ fontFamily: "var(--font-display)", fontSize: 26, lineHeight: 1, textTransform: "uppercase", color: gone ? "var(--text-faint)" : "var(--phosphor)", minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{project.name}</span>
          <span style={{ marginLeft: "auto", display: "flex", gap: 6 }}>
            {project.active && <Badge tone="accent" dot>Active</Badge>}
            {gone && <Badge tone="warn" dot>Folder missing</Badge>}
          </span>
        </div>
        {project.branch && <span style={{ ...mono, display: "flex", gap: 6, alignItems: "center", color: "var(--text-bright)" }}><Icon icon={GitBranch} size={14} />{project.branch}</span>}
        <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} title={project.path}>{project.path}</span>
        {!gone && (
          <>
            {/* a label that wraps to two lines keeps its number on the row's baseline */}
            <div data-testid="project-counts" style={{ display: "grid", gridTemplateColumns: "repeat(3,minmax(0,1fr))", gap: 12, alignItems: "end" }}>
              <StatReadout label="Open" value={n(counts?.open)} />
              <StatReadout label="Awaiting you" value={n(counts?.awaiting_you)} />
              <StatReadout label="Pending checklists" value={n(counts?.pending_checklists)} />
            </div>
            <div style={{ display: "flex", gap: 16, borderTop: "1px solid var(--border-hair)", paddingTop: 10 }}>
              <NavLink to={"/board" + q}>Board →</NavLink>
              <NavLink to={"/checklists" + q}>Checklists →</NavLink>
            </div>
          </>
        )}
      </div>
    </Card>
  );
}

function OverviewBody({ data, projects }: { data: Overview; projects: PollState<Project[]> }) {
  const perProject = Array.isArray(data.per_project) ? data.per_project : [];   // a malformed answer reads as no counts, not a crash
  const counts = new Map(perProject.map((c) => [c.name, c]));
  const query = useSearchParams();
  const rows: ProjectRow[] = (projects.data ?? []).map((p) => ({ ...p, awaiting_you: counts.get(p.name)?.awaiting_you ?? null, pending_checklists: counts.get(p.name)?.pending_checklists ?? null }));
  const registered = sortItems(applyFilters(rows, PROJECT_FILTERS, query), query, PROJECT_SORTS);
  const queues = QUEUES.map((q) => ({ ...q, count: data[q.key] })).filter((q): q is typeof q & { count: number } => q.count !== null && q.count > 0);
  return (
    <>
      <Card label="Today">
        <div style={{ display: "grid", gridTemplateColumns: "repeat(4,minmax(0,1fr))", gap: 16 }}>
          <StatReadout label="Open tickets" value={data.open} />
          <StatReadout label="Awaiting you" value={data.awaiting_you} />
          <StatReadout label="Pending checklists" value={data.pending_checklists} />
          <StatReadout label="Memories" value={data.memories_active} />
        </div>
      </Card>
      {data.resume_line && (
        <div data-testid="resume" style={{ display: "flex", flexDirection: "column", gap: 6, background: "var(--surface-sunken)", border: "2px solid var(--border-default)", padding: "10px 12px" }}>
          <span style={kitMono}>Resume</span>
          <code style={{ ...mono, color: "var(--inverse-text)", whiteSpace: "pre-wrap", wordBreak: "break-word" }}>{data.resume_line}</code>
        </div>
      )}
      {queues.length > 0 && (
        <div data-testid="queues" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          {queues.map((q) => <QueueLine key={q.key} label={q.label} count={q.count} command={q.command} />)}
        </div>
      )}
      <div>
        <div style={{ display: "flex", gap: 16, alignItems: "flex-end", justifyContent: "space-between", flexWrap: "wrap", marginBottom: 10 }}>
          <div style={{ ...kitMono, paddingBottom: 8 }}>{projects.data === null ? "Projects" : "Projects · " + registered.length}</div>
          <div style={{ display: "flex", gap: 16, alignItems: "flex-end", flexWrap: "wrap" }}>
            <FilterRow variables={PROJECT_FILTERS} query={query} />
            <SortControls options={PROJECT_SORTS} query={query} />
          </div>
        </div>
        <ListState what="projects" data={projects.data} error={projects.error} empty={rows.length ? "No projects match the filters" : "No projects registered"} count={registered.length} />
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill,minmax(260px,1fr))", gap: 20 }}>
          {registered.map((p) => <ProjectCard key={p.name} project={p} counts={counts.get(p.name)} />)}
        </div>
      </div>
      <RecentSessions />
    </>
  );
}

/**
 * Overview: today's counts, the RESUME line, the review queues, one card per registered project, and
 * the recent sessions with their context-budget meters (DASH-D1-033).
 */
export function OverviewScreen() {
  const { data, error } = useOverview();
  const projects = usePoll<Project[]>("/api/projects");
  const active = (projects.data ?? []).find((p) => p.active);
  return (
    <>
      <TopBar crumbs={["simplex_mind", "Overview"]} />
      <main style={{ flex: 1, overflow: "auto", padding: 24, backgroundImage: "var(--bg-grid-fine)", display: "flex", flexDirection: "column", gap: 24 }}>
        <div>
          <div data-testid="overview-label" style={kitMono}>{keepProductName(projects.data === null ? "simplex_mind" : "simplex_mind · " + (active ? active.name : "no active project"))}</div>
          <h1 style={{ margin: "6px 0 0", fontFamily: "var(--font-display)", fontSize: "var(--display-lg)", fontWeight: 400, lineHeight: 1, textTransform: "uppercase", color: "var(--phosphor)" }}>Overview</h1>
        </div>
        {error && <ErrorNote what="overview" error={error} />}
        {data === null && !error && <DashedNote testId="loading">Loading overview…</DashedNote>}
        {data !== null && <OverviewBody data={data} projects={projects} />}
      </main>
    </>
  );
}
