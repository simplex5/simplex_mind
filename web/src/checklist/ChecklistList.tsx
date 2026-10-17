import * as React from "react";
import { usePoll } from "../api";
import type { ChecklistSummary } from "../api/types";
import { Badge } from "../components/core/Badge";
import { Select } from "../components/forms/Select";
import { Tabs } from "../components/navigation/Tabs";
import { navigate, setQuery, useSearchParams } from "../router";
import { TopBar } from "../shell/TopBar";
import { kitMono } from "../shell/kit";
import { keepProductName } from "../shell/productName";
import { runnerPath } from "./route";

const ALL = "";
const NAME_RE = /^(?:(\d+)-)?\d{4}-\d{2}-\d{2}_(.+?)-manual-tests(?:_reviewed)?\.md$/;

/** Round `NN` and slug from `NN-YYYY-MM-DD_<slug>-manual-tests.md` (older files have no NN). */
export function nameParts(name: string): { round: string | null; slug: string } {
  const m = NAME_RE.exec(name);
  return m ? { round: m[1] ?? null, slug: m[2] as string } : { round: null, slug: name.replace(/\.md$/, "") };
}

/** Rows grouped by project in the server's order, pending before done within each group. */
export function groupChecklists(rows: readonly ChecklistSummary[]): { project: string; rows: ChecklistSummary[] }[] {
  const groups = new Map<string, ChecklistSummary[]>();
  for (const r of rows) {
    const g = groups.get(r.project);
    if (g) g.push(r);
    else groups.set(r.project, [r]);
  }
  return [...groups].map(([project, g]) => ({ project, rows: [...g.filter((r) => r.pending), ...g.filter((r) => !r.pending)] }));
}

function ChecklistRow({ row }: { row: ChecklistSummary }) {
  const { round, slug } = nameParts(row.name);
  const date = row.date;
  const open = date ? () => navigate(runnerPath(row.project, date, row.name)) : undefined;
  return (
    <button data-testid="checklist-row" disabled={!open} onClick={open} title={open ? row.path_rel : row.path_rel + " (not in a day folder: cannot be opened)"}
      style={{ all: "unset", cursor: open ? "pointer" : "default", display: "grid", gridTemplateColumns: "96px 72px minmax(0,1fr) auto", gap: 12, alignItems: "center", padding: "10px 14px", borderBottom: "1px solid var(--border-hair)", opacity: open ? 1 : 0.6 }}>
      <span style={{ fontFamily: "var(--font-mono)", fontSize: 12, color: "var(--text-muted)" }}>{date ?? "—"}</span>
      <span style={{ ...kitMono, color: "var(--text-faint)" }}>{round ? "Round " + round : ""}</span>
      <span style={{ display: "flex", flexDirection: "column", gap: 2, minWidth: 0 }}>
        <span style={{ fontSize: 13.5, fontWeight: 500, color: "var(--text-body)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{slug}</span>
        {row.ticket_ids.length > 0 && <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{row.ticket_ids.join(" · ")}</span>}
      </span>
      <span style={{ display: "flex", gap: 6, flexWrap: "wrap", justifyContent: "flex-end" }}>
        {row.commits_since !== null && row.commits_since > 0 && <Badge tone="warn">{"Stale · " + row.commits_since + " commits"}</Badge>}
        {row.cites_closed && <Badge tone="warn">Cites closed</Badge>}
        {row.reviewed_exists && <Badge tone="info">Reviewed</Badge>}
        {row.pending ? <Badge tone="accent">Pending</Badge> : <Badge tone="neutral">Done</Badge>}
      </span>
    </button>
  );
}

/** Review › Checklists: every project's manual-test checklists, polled every 5 s. */
export function ChecklistList() {
  const { data, error } = usePoll<ChecklistSummary[]>("/api/checklists", 5000);
  // ?project= (the Overview's project cards link here with it) is the project filter.
  const project = useSearchParams().get("project") ?? ALL;
  const [show, setShow] = React.useState("pending");
  const rows = data ?? [];
  const projects = [...new Set(rows.map((r) => r.project))];
  const inProject = rows.filter((r) => project === ALL || r.project === project);
  const shown = show === "pending" ? inProject.filter((r) => r.pending) : inProject;
  const groups = groupChecklists(shown);
  return (
    <>
      <TopBar crumbs={["simplex_mind", "Checklists"]} />
      <main style={{ flex: 1, overflow: "auto", padding: 24, display: "flex", flexDirection: "column", gap: 20 }}>
        <div style={{ display: "flex", gap: 20, alignItems: "flex-end", flexWrap: "wrap" }}>
          <Select label="Project" aria-label="Project" value={project} onChange={(e) => setQuery({ project: e.target.value })}
            options={[{ value: ALL, label: "All projects" }, ...(projects.includes(project) || project === ALL ? projects : [...projects, project]).map((p) => ({ value: p, label: p }))]} style={{ minWidth: 220 }} />
          <Tabs value={show} onChange={setShow} tabs={[
            { value: "pending", label: "Pending", count: inProject.filter((r) => r.pending).length },
            { value: "all", label: "All", count: inProject.length },
          ]} />
        </div>
        {error && <div style={{ ...kitMono, color: "var(--danger)" }}>{keepProductName("Cannot load checklists · " + error.message)}</div>}
        {data === null && !error && <div style={kitMono}>Loading checklists…</div>}
        {data !== null && groups.length === 0 && (
          <div style={{ border: "2px dashed var(--border-default)", padding: 32, textAlign: "center", ...kitMono, color: "var(--text-faint)" }}>
            {show === "pending" ? "No pending checklists" : "No checklists"}
          </div>
        )}
        {groups.map((g) => (
          <section key={g.project} data-testid={"group-" + g.project} style={{ display: "flex", flexDirection: "column" }}>
            <div style={{ ...kitMono, color: "var(--text-body)", fontSize: 11.5, paddingBottom: 6, borderBottom: "2px solid var(--border-default)" }}>{keepProductName(g.project)}</div>
            {g.rows.map((r) => <ChecklistRow key={r.path_rel} row={r} />)}
          </section>
        ))}
      </main>
    </>
  );
}
