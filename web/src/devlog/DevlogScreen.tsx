import * as React from "react";
import { Copy, Hammer } from "lucide-react";
import { apiPut, usePoll } from "../api";
import type { DevlogAnswer, DevlogTicket, ProjectDevlog } from "../api/types";
import { boardHref } from "../checklist/finding";
import { Badge } from "../components/core/Badge";
import { Button } from "../components/core/Button";
import { Card } from "../components/core/Card";
import { Icon } from "../components/Icon";
import { navigate, useScrollMemory, useSearchParams } from "../router";
import { applyFilters, FilterRow } from "../screens/filters";
import { sortItems, SortControls } from "../screens/sort";
import { ListState } from "../screens/states";
import { useCopyRich } from "../shell/copy";
import { kitMono } from "../shell/kit";
import { useToast } from "../shell/toast";
import { TopBar } from "../shell/TopBar";
import {
  CHANGE_SORTS, changeFilters, devlogMarkdown, inputToMark, lineText, markdownHtml, markLabel, markToInput, projectFilter, STATE_WORD,
  type ChangeRow,
} from "./model";

export const EMPTY_LINE = "No project has tickets yet.";
export const NO_CHANGES = "Nothing finished since this build.";
export const NO_MATCH = "No change matches the filters.";
export const NO_MARK = "No build marked: every finished ticket is listed.";

const FAINT: React.CSSProperties = { color: "var(--text-faint)" };
const MONO: React.CSSProperties = { fontFamily: "var(--font-mono)", fontSize: 11 };

export function TicketLink({ id }: { id: string }) {
  const href = boardHref(id);
  return (
    <a href={href} data-testid={"ticket-link-" + id} onClick={(e) => { e.preventDefault(); navigate(href); }}
      style={{ ...MONO, color: "var(--lavender)", textDecoration: "none", whiteSpace: "nowrap" }}>{id}</a>
  );
}

function ChangeLine({ row }: { row: ChangeRow }) {
  return (
    <div data-testid={"change-" + row.id} style={{ display: "flex", gap: 10, alignItems: "center", padding: "5px 0", borderBottom: "1px solid var(--border-hair)" }}>
      <Badge tone={row.state === "confirmed" ? "ok" : "warn"} data-testid="change-state">{STATE_WORD[row.state]}</Badge>
      <span style={{ ...kitMono, ...FAINT, width: 90 }}>{row.ticket_type === "bug" ? "Fixed" : row.ticket_type}</span>
      <TicketLink id={row.id} />
      <LineText ticket={row} />
    </div>
  );
}

/** A row's text: the player line, the ticket title faint under it; with no line yet, the title and a NO PLAYER LINE badge (it is what the copy uses). */
export function LineText({ ticket }: { ticket: DevlogTicket }) {
  return (
    <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 2 }}>
      <span data-testid="line-text" style={{ fontSize: 13.5, overflowWrap: "anywhere" }}>
        {lineText(ticket)}
        {!ticket.player_line && <> <Badge tone="warn" data-testid="no-line" title="No agent has written this ticket's player line yet: the copy uses its title">No player line</Badge></>}
      </span>
      {ticket.player_line && <span data-testid="line-title" style={{ fontSize: 12, color: "var(--text-faint)", overflowWrap: "anywhere" }}>{ticket.title}</span>}
    </span>
  );
}

/** The project's last build: when, a time input to change it, Build now, and Clear. */
function BuildMark({ entry, onSaved }: { entry: ProjectDevlog; onSaved: () => void }) {
  const toast = useToast();
  const [value, setValue] = React.useState(markToInput(entry.build_mark));
  React.useEffect(() => setValue(markToInput(entry.build_mark)), [entry.build_mark]);
  const save = async (at: string | null, said: string) => {
    try {
      await apiPut("/api/devlog/build", { project: entry.project, at });
      toast(said, "info");
      onSaved();
    } catch (e) {
      toast("Build mark not saved: " + (e instanceof Error ? e.message : String(e)), "danger");
    }
  };
  const typed = inputToMark(value);
  return (
    <div data-testid="build-mark" style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
      <span style={kitMono}>Last build</span>
      <span data-testid="build-mark-label" style={{ ...MONO, ...(entry.build_mark ? {} : FAINT) }}>{entry.build_mark ? markLabel(entry.build_mark) : "not marked"}</span>
      <input type="datetime-local" aria-label="Last build time" data-testid="build-mark-input" value={value} onChange={(e) => setValue(e.target.value)}
        style={{ ...MONO, background: "var(--surface-sunken)", color: "var(--text-body)", border: "1px solid var(--border-default)", padding: "3px 6px" }} />
      <Button size="sm" variant="secondary" data-testid="build-mark-set" disabled={!typed || typed === entry.build_mark}
        onClick={() => void save(typed, "Build time set")}>Set</Button>
      <Button size="sm" variant="secondary" icon={<Icon icon={Hammer} size={14} />} data-testid="build-mark-now"
        title="A build was made just now: list only what finishes after this moment" onClick={() => void save("now", "Build marked now")}>Build now</Button>
      {entry.build_mark && <Button size="sm" variant="ghost" data-testid="build-mark-clear" onClick={() => void save(null, "Build mark cleared")}>Clear</Button>}
    </div>
  );
}

function ProjectCard({ entry, rows, query, onSaved }: { entry: ProjectDevlog; rows: ChangeRow[]; query: URLSearchParams; onSaved: () => void }) {
  const copyRich = useCopyRich();
  const paste = devlogMarkdown(rows, entry.known, false);
  const withIds = devlogMarkdown(rows, entry.known, true);
  const sorted = sortItems(rows, query, CHANGE_SORTS);
  return (
    <Card data-testid={"devlog-" + entry.project} label={entry.project}
      labelRight={<span style={{ ...MONO, ...FAINT, textTransform: "none" }}>{entry.changes.length + " changes · " + entry.known.length + " known issues"}</span>}>
      <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <BuildMark entry={entry} onSaved={onSaved} />
        {!entry.build_mark && <span data-testid="no-mark" style={{ ...kitMono, ...FAINT }}>{NO_MARK}</span>}
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <Button size="sm" icon={<Icon icon={Copy} size={14} />} data-testid="copy-paste"
            title="The changes shown and the known issues, without ticket ids, as formatted text and as Markdown"
            onClick={() => void copyRich(markdownHtml(paste), paste, "Devlog copied")}>Copy for itch.io</Button>
          <Button size="sm" variant="secondary" icon={<Icon icon={Copy} size={14} />} data-testid="copy-ids"
            onClick={() => void copyRich(markdownHtml(withIds), withIds, "Devlog with ticket ids copied")}>Copy with ticket ids</Button>
        </div>
        <div style={{ display: "flex", flexDirection: "column" }}>
          <span style={kitMono}>Changes since the last build</span>
          {entry.changes.length === 0 && <span data-testid="no-changes" style={{ ...kitMono, ...FAINT, padding: "5px 0" }}>{NO_CHANGES}</span>}
          {entry.changes.length > 0 && rows.length === 0 && <span data-testid="none-match" style={{ ...kitMono, ...FAINT, padding: "5px 0" }}>{NO_MATCH}</span>}
          {sorted.map((r) => <ChangeLine key={r.id} row={r} />)}
        </div>
        {entry.known.length > 0 && (() => {
          const href = "/known-issues?project=" + encodeURIComponent(entry.project);
          return (
            <a href={href} data-testid="known-link" onClick={(e) => { e.preventDefault(); navigate(href); }}
              style={{ ...kitMono, color: "var(--lavender)", textDecoration: "none" }}>
              {entry.known.length + " known issues, in the copy too · open them on the Known issues page"}
            </a>
          );
        })()}
      </div>
    </Card>
  );
}

/**
 * Workspace › Devlog (DASH-D2-003): per project, what changed since its last build and its known issues,
 * all from its tickets, ready to copy into an itch.io devlog. The copy holds the changes the chips show.
 * The view is the URL: `project=`, `type=`, `state=` the chips, `sort=`/`dir=` the change rows' sort. A
 * project with no tickets finished and no known issue has no card unless the Project chip names it.
 */
export function DevlogScreen() {
  const query = useSearchParams();
  const { data, error, refresh } = usePoll<DevlogAnswer>("/api/devlog", 5000);
  const all = data && Array.isArray(data.projects) ? data.projects : [];
  const chosen = new Set((query.get("project") ?? "").split(",").filter(Boolean));
  const shown = all.filter((p) => chosen.size ? chosen.has(p.project) : p.changes.length + p.known.length > 0);
  const projectVar = projectFilter<ChangeRow>(all.filter((p) => p.changes.length + p.known.length > 0).map((p) => p.project), query);
  const rowsOf = (p: ProjectDevlog): ChangeRow[] => p.changes.map((c) => ({ ...c, project: p.project }));
  const vars = changeFilters(all.flatMap(rowsOf), query).filter((v) => v.values.length > 0);
  const main = useScrollMemory<HTMLElement>("devlog", data !== null);
  return (
    <>
      <TopBar crumbs={["simplex_mind", "Devlog"]} />
      <div style={{ padding: "14px 20px", display: "flex", gap: 18, alignItems: "center", flexWrap: "wrap", borderBottom: "1px solid var(--border-soft)" }}>
        <FilterRow variables={[projectVar]} query={query} clearAll={false} />
        <FilterRow variables={vars} query={query} clearKeys={["project"]} />
        <div style={{ width: 220, display: "flex" }}><SortControls options={CHANGE_SORTS} query={query} compact name="changes" /></div>
      </div>
      <main ref={main} data-testid="devlog" style={{ flex: 1, minHeight: 0, overflow: "auto", padding: 20, display: "flex", flexDirection: "column", gap: 16 }}>
        {data && data.errors.map((e, i) => <span key={i} data-testid="devlog-error" style={{ ...MONO, color: "var(--danger)" }}>{e.project + ": " + e.error}</span>)}
        <ListState what="devlog" data={data} error={error} empty={EMPTY_LINE} count={shown.length} />
        {shown.map((p) => <ProjectCard key={p.project} entry={p} rows={applyFilters(rowsOf(p), vars, query)} query={query} onSaved={refresh} />)}
      </main>
    </>
  );
}
