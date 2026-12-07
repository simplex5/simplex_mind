import { usePoll } from "../api";
import type { ChecklistSummary } from "../api/types";
import { Badge } from "../components/core/Badge";
import { Button } from "../components/core/Button";
import { Input } from "../components/forms/Input";
import { Select } from "../components/forms/Select";
import { Tabs } from "../components/navigation/Tabs";
import { navigate, setQuery, useScrollMemory, useSearchParams } from "../router";
import { applyFilters, FilterRow, type FilterVariable } from "../screens/filters";
import { compareBy, sortItems, SortControls, type SortOption } from "../screens/sort";
import { TopBar } from "../shell/TopBar";
import { kitMono } from "../shell/kit";
import { keepProductName } from "../shell/productName";
import { roundsPath } from "../rounds/model";
import { runnerPath } from "./route";

const ALL = "";
const NAME_RE = /^(?:(\d+)-)?\d{4}-\d{2}-\d{2}_(.+?)-manual-tests(?:_reviewed)?\.md$/;

/** Round `NN` and slug from `NN-YYYY-MM-DD_<slug>-manual-tests.md` (older files have no NN). */
export function nameParts(name: string): { round: string | null; slug: string } {
  const m = NAME_RE.exec(name);
  return m ? { round: m[1] ?? null, slug: m[2] as string } : { round: null, slug: name.replace(/\.md$/, "") };
}

const roundOf = (r: ChecklistSummary): number | null => {
  const round = nameParts(r.name).round;
  return round === null ? null : Number(round);
};

/**
 * The list's sorts (DASH-D1-017), as `?sort=round&dir=asc`. Date is the day folder, then the round;
 * Round is the `NN-` prefix, then the day. A file with no `NN-` (or no day folder) sorts after the
 * numbered ones in either direction.
 */
export const CHECKLIST_SORTS: readonly SortOption<ChecklistSummary>[] = [
  { value: "date", label: "Date", asc: "Oldest first", desc: "Newest first", defaultDir: "desc", compare: compareBy((r) => r.date, roundOf) },
  { value: "round", label: "Round", asc: "Lowest first", desc: "Highest first", defaultDir: "desc", compare: compareBy(roundOf, (r) => r.date) },
];

const YES = [{ value: "yes", label: "Yes" }] as const;

/**
 * The list's chips (DASH-D1-025), as `?stale=yes&closed=yes&reviewed=no`: Stale (commits under its
 * Covers paths since verification), Cites closed (a cited ticket is done or wont_fix), and whether
 * the reviewed twin has come back. A completed checklist is not audited (commits_since and
 * cites_closed null), so it is never Stale or Cites closed.
 */
export const CHECKLIST_FILTERS: readonly FilterVariable<ChecklistSummary>[] = [
  { key: "stale", label: "Stale", hideLabel: true, field: "commits_since", values: [{ ...YES[0], label: "Stale" }], bucket: (raw) => (typeof raw === "number" && raw > 0 ? "yes" : null) },
  { key: "closed", label: "Cites closed", hideLabel: true, field: "cites_closed", values: [{ ...YES[0], label: "Cites closed" }], bucket: (raw) => (raw === true ? "yes" : null) },
  { key: "reviewed", label: "Reviewed returned", field: "reviewed_exists", values: [...YES, { value: "no", label: "No" }], bucket: (raw) => (raw ? "yes" : "no") },
  // shows the rows isThisMachine hides (DASH-D2-001); every row reads "yes", so the chip itself narrows nothing
  { key: "others", label: "Other machines", hideLabel: true, field: "this_machine", values: [{ ...YES[0], label: "Other machines" }], bucket: () => "yes" },
];

/**
 * Whether a row is this machine's (DASH-D2-001, SIMP-D2-218): the brain's testing/ is shared on
 * develop, so checklists of other machines' tickets reach this one, while their tickets stay
 * behind. Those rows are hidden unless `?others=yes` and never count as pending here. A row from a
 * server that does not send the field counts as this machine's.
 */
export function isThisMachine(row: ChecklistSummary): boolean {
  return row.this_machine !== false;
}

/** The rows whose ticket ids hold `needle`, case-blind (`?ticket=alph-d1`); every row when it is blank. */
export function matchTicket(rows: readonly ChecklistSummary[], needle: string): ChecklistSummary[] {
  const n = needle.trim().toLowerCase();
  return n ? rows.filter((r) => r.ticket_ids.some((id) => id.toLowerCase().includes(n))) : [...rows];
}

/**
 * Whether a row counts as a pending checklist (DASH-D1-073): not yet completed, in a project whose
 * checklists are on. A project with `checklists: false` closes its work on the user's word, so its
 * files are never counted or filtered as pending, as the overview counts them; the one rule for the
 * Pending tab, the grouping, the Issues screen's pending checklists and the checklist progress.
 */
export function countsAsPending(row: ChecklistSummary): boolean {
  return row.pending && row.checklists_enabled && isThisMachine(row);
}

/** Rows grouped by project in the order they come in (sorted), pending (countsAsPending) before the rest within each group. */
export function groupChecklists(rows: readonly ChecklistSummary[]): { project: string; rows: ChecklistSummary[] }[] {
  const groups = new Map<string, ChecklistSummary[]>();
  for (const r of rows) {
    const g = groups.get(r.project);
    if (g) g.push(r);
    else groups.set(r.project, [r]);
  }
  return [...groups].map(([project, g]) => ({ project, rows: [...g.filter(countsAsPending), ...g.filter((r) => !countsAsPending(r))] }));
}

/**
 * The width the row's button asks for before the Rounds buttons wrap under it (DASH-D1-061): date,
 * round, a readable name (NAME_MIN) and room for a badge or two. Inside the button the badges wrap
 * under the name once the name would get less than NAME_MIN, so nothing overlaps from 900 px up.
 */
const ROW_MIN = 500;
const NAME_MIN = 180;

function ChecklistRow({ row }: { row: ChecklistSummary }) {
  const { round, slug } = nameParts(row.name);
  const date = row.date;
  const open = date ? () => navigate(runnerPath(row.project, date, row.name)) : undefined;
  return (
    <div data-testid="checklist-row-line" style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "flex-end", borderBottom: "1px solid var(--border-hair)" }}>
    <button data-testid="checklist-row" data-focus="inset" disabled={!open} onClick={open} title={open ? row.path_rel : row.path_rel + " (not in a day folder: cannot be opened)"}
      style={{ all: "unset", cursor: open ? "pointer" : "default", flex: `1 1 ${ROW_MIN}px`, minWidth: 0, display: "flex", flexWrap: "wrap", columnGap: 12, rowGap: 6, alignItems: "center", padding: "10px 14px", opacity: open ? 1 : 0.6 }}>
      <span style={{ flex: "0 0 96px", fontFamily: "var(--font-mono)", fontSize: 12, color: "var(--text-muted)" }}>{date ?? "—"}</span>
      <span style={{ ...kitMono, flex: "0 0 72px", color: "var(--text-faint)" }}>{round ? "Round " + round : ""}</span>
      <span data-testid="checklist-name" style={{ flex: `1 1 ${NAME_MIN}px`, display: "flex", flexDirection: "column", gap: 2, minWidth: 0 }}>
        <span style={{ fontSize: 13.5, fontWeight: 500, color: "var(--text-body)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{slug}</span>
        {row.ticket_ids.length > 0 && <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{row.ticket_ids.join(" · ")}</span>}
      </span>
      <span data-testid="checklist-badges" style={{ marginLeft: "auto", display: "flex", gap: 6, flexWrap: "wrap", justifyContent: "flex-end" }}>
        {row.commits_since !== null && row.commits_since > 0 && <Badge tone="warn">{"Stale · " + row.commits_since + " commits"}</Badge>}
        {row.cites_closed && <Badge tone="warn">Cites closed</Badge>}
        {row.reviewed_exists && <Badge tone="info">Reviewed</Badge>}
        {!row.pending ? <Badge tone="neutral">Done</Badge> : !isThisMachine(row) ? <Badge tone="neutral">{"Machine · " + (row.machines ?? []).join(" ")}</Badge> : row.checklists_enabled ? <Badge tone="accent">Pending</Badge> : <Badge tone="neutral">Checklists off</Badge>}
      </span>
    </button>
    {/* the Rounds page of each ticket its header names (DASH-D1-031); on a narrow row they wrap under the button */}
    {row.round_ticket_ids.length > 0 && (
      <span data-testid="row-rounds-group" style={{ display: "flex", gap: 4, flexWrap: "wrap", justifyContent: "flex-end", padding: "4px 10px" }}>
        {row.round_ticket_ids.map((id) => <Button key={id} size="sm" variant="ghost" data-testid="row-rounds" title={"Rounds of " + id} onClick={() => navigate(roundsPath(id))}>{"Rounds · " + id}</Button>)}
      </span>
    )}
    </div>
  );
}

/**
 * Review › Checklists: every project's manual-test checklists, polled every 5 s. The view is the URL
 * (memory #381): `?project=` (the Overview's project cards link here with it), `show=pending` (All
 * is the default, so finished rounds stay in sight, ruling R-D41; an older `show=all` link reads as
 * All), the chips `stale=`, `closed=`, `reviewed=`, `others=` (other machines' checklists, hidden
 * without it: isThisMachine), the ticket-id filter `ticket=`, and
 * `sort=` and `dir=`, so leaving a checklist with Back finds the list as it was. The All and
 * Pending counts follow the chips and the ticket filter.
 */
/** The list when its project, ticket and chip filters hide every checklist of the tab (DASH-D1-025 F1). */
export const NONE_MATCH = "No checklists match these filters";

export function ChecklistList() {
  const { data, error } = usePoll<ChecklistSummary[]>("/api/checklists", 5000);
  const query = useSearchParams();
  const project = query.get("project") ?? ALL;
  const show = query.get("show") === "pending" ? "pending" : "all";
  const ticket = query.get("ticket") ?? "";
  const all = data ?? [];
  const others = query.get("others") === "yes";
  const rows = others ? all : all.filter(isThisMachine);
  const hidden = all.length - rows.length;
  const projects = [...new Set(all.map((r) => r.project))];
  const inProject = applyFilters(matchTicket(rows.filter((r) => project === ALL || r.project === project), ticket), CHECKLIST_FILTERS, query);
  const shown = show === "pending" ? inProject.filter(countsAsPending) : inProject;
  // the groups keep the server's project order; the sort orders the rows within each
  const groups = groupChecklists(sortItems(shown, query, CHECKLIST_SORTS)).sort((a, b) => projects.indexOf(a.project) - projects.indexOf(b.project));
  const list = useScrollMemory<HTMLElement>("checklists", data !== null);
  return (
    <>
      <TopBar crumbs={["simplex_mind", "Checklists"]} />
      <main ref={list} data-testid="checklist-list" style={{ flex: 1, overflow: "auto", padding: 24, display: "flex", flexDirection: "column", gap: 20 }}>
        <div style={{ display: "flex", gap: 20, alignItems: "flex-end", flexWrap: "wrap" }}>
          <Select label="Project" aria-label="Project" value={project} onChange={(e) => setQuery({ project: e.target.value })}
            options={[{ value: ALL, label: "All projects" }, ...(projects.includes(project) || project === ALL ? projects : [...projects, project]).map((p) => ({ value: p, label: p }))]} style={{ minWidth: 220 }} />
          <Tabs value={show} onChange={(v) => setQuery({ show: v === "pending" ? "pending" : null })} tabs={[
            { value: "all", label: "All", count: inProject.length },
            { value: "pending", label: "Pending", count: inProject.filter(countsAsPending).length },
          ]} />
          <div style={{ width: 200 }}><Input label="Ticket" aria-label="Ticket" placeholder="ticket id" value={ticket} onChange={(e) => setQuery({ ticket: e.target.value })} /></div>
          <SortControls options={CHECKLIST_SORTS} query={query} />
          <FilterRow variables={CHECKLIST_FILTERS} query={query} clearKeys={["project", "ticket"]} />
        </div>
        {hidden > 0 && <div data-testid="checklists-other-machines" style={{ ...kitMono, color: "var(--text-faint)" }}>{hidden + " checklist" + (hidden === 1 ? "" : "s") + " of other machines' tickets hidden · their tickets live on those machines"}</div>}
        {error && <div style={{ ...kitMono, color: "var(--danger)" }}>{keepProductName("Cannot load checklists · " + error.message)}</div>}
        {data === null && !error && <div style={kitMono}>Loading checklists…</div>}
        {data !== null && groups.length === 0 && (
          <div data-testid="checklists-empty" style={{ border: "2px dashed var(--border-default)", padding: 32, textAlign: "center", ...kitMono, color: "var(--text-faint)" }}>
            {(show === "pending" ? rows.some(countsAsPending) : rows.length > 0) ? NONE_MATCH : show === "pending" ? "No pending checklists" : "No checklists"}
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
