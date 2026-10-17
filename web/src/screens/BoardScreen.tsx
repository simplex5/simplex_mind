import * as React from "react";
import { History, ListChecks, ListFilter, X } from "lucide-react";
import { usePoll } from "../api";
import type { Finding, FindingState, Project, RoundsAnswer, Ticket, TicketDetail, TicketList, TicketPriority, TicketStatus, TicketType } from "../api/types";
import { checklistRoute } from "../checklist/route";
import { Badge, type BadgeProps } from "../components/core/Badge";
import { Button } from "../components/core/Button";
import { IconButton } from "../components/core/IconButton";
import { Input } from "../components/forms/Input";
import { Select } from "../components/forms/Select";
import { Icon } from "../components/Icon";
import { closeItem, navigate, openItem, setQuery, useScrollMemory, useSearchParams } from "../router";
import { roundsPath } from "../rounds/model";
import { TopBar } from "../shell/TopBar";
import { kitMono } from "../shell/kit";
import { applyFilters, chosenCount, chosenValues, FilterRow, prefixed, valueCounts, type FilterVariable } from "./filters";
import { compareBy, DirButton, sortItems, SortControls, type SortOption } from "./sort";
import { DashedNote, ErrorNote, ListState } from "./states";
import { useGet } from "./useGet";

type Tone = NonNullable<BadgeProps["tone"]>;

/** The board's tickets poll: /api/tickets takes far less than the overview, but the board has no need of 5 s. */
export const BOARD_POLL_MS = 15000;
/** How far back the Done column reaches. */
export const DONE_DAYS = 14;
export const READ_ONLY_LINE = "Read only · status changes go through Claude";
/** Five columns at 200 px fit a 1440 px window beside the SideNav (ruling R-D14). */
export const COLUMN_MIN_PX = 200;

export interface BoardColumn {
  key: string;
  label: string;
  tone: Tone;
  statuses: readonly TicketStatus[];
}

/** The brain's statuses as columns (ruling memory #367). merged is never shown. */
export const BOARD_COLUMNS: readonly BoardColumn[] = [
  { key: "open", label: "Open", tone: "accent", statuses: ["open"] },
  { key: "in_progress", label: "In progress", tone: "purple", statuses: ["in_progress"] },
  { key: "blocked", label: "Blocked", tone: "warn", statuses: ["blocked"] },
  { key: "awaiting", label: "Awaiting you", tone: "info", statuses: ["pending_user_verification"] },
  { key: "done", label: "Done · 14 days", tone: "ok", statuses: ["done", "wont_fix"] },
];

const OPEN_COLUMN = BOARD_COLUMNS[0] as BoardColumn;

const PRIORITIES: readonly TicketPriority[] = ["critical", "high", "medium", "low"];
const TYPES: readonly TicketType[] = ["bug", "feature", "task", "improvement", "documentation", "consideration"];
const capital = (v: string) => v.charAt(0).toUpperCase() + v.slice(1);

/**
 * The Board's filter variables (DASH-D1-013): one chip group each, in the URL as
 * `?priority=critical,high&type=bug`. Another variable (subject, origin, user-facing) is one entry.
 */
const TYPE_FILTER: FilterVariable<Ticket> = { key: "type", label: "Type", field: "ticket_type", values: TYPES.map((v) => ({ value: v, label: capital(v) })) };
export const BOARD_FILTERS: readonly FilterVariable<Ticket>[] = [
  { key: "priority", label: "Priority", field: "priority", values: PRIORITIES.map((v) => ({ value: v, label: capital(v) })) },
  TYPE_FILTER,
];

/** critical first: the brain's order (CLAUDE.md, Ticket Protocol). */
const PRIORITY_RANK: Record<TicketPriority, number> = { critical: 3, high: 2, medium: 1, low: 0 };
const dbKey = (ts: string | null): number | null => {
  const t = dbTime(ts);
  return Number.isNaN(t) ? null : t;
};

const byCreated = compareBy<Ticket>((t) => dbKey(t.created_at));

/**
 * Each column's own sorts (DASH-D1-020), as `?open.sort=updated&open.dir=desc`. The default is the
 * brain's order, priority then oldest; the oldest-first tie holds in either direction. A ticket with
 * no updated_at sorts last either way. Tickets equal on every key keep the API's order.
 */
export const COLUMN_SORTS: readonly SortOption<Ticket>[] = [
  { value: "priority", label: "Priority", asc: "Low first", desc: "Critical first", defaultDir: "desc",
    compare: (a, b, dir) => (PRIORITY_RANK[a.priority] - PRIORITY_RANK[b.priority]) * dir || byCreated(a, b, 1) },
  { value: "created", label: "Date created", asc: "Oldest first", desc: "Newest first", defaultDir: "desc", compare: byCreated },
  { value: "updated", label: "Last updated", asc: "Oldest first", desc: "Newest first", defaultDir: "desc", compare: compareBy((t) => dbKey(t.updated_at), (t) => dbKey(t.created_at)) },
];

/** A column's URL key prefix: its key and a dot (`open.`, `awaiting.`). */
export const columnPrefix = (col: Pick<BoardColumn, "key">): string => col.key + ".";

/** A column's own filter chips (priority, type), keyed under its prefix: `?awaiting.priority=high`. */
export function columnFilters(col: Pick<BoardColumn, "key">): FilterVariable<Ticket>[] {
  return prefixed(BOARD_FILTERS, columnPrefix(col));
}

const FINDING_STATES: readonly { value: FindingState; label: string }[] = [
  { value: "open", label: "Open" }, { value: "fixed", label: "Fixed" }, { value: "accepted_limit", label: "Accepted limit" },
  { value: "wont_fix", label: "Won't fix" }, { value: "moved", label: "Moved" },
];
/** The ticket panel's findings chips (DASH-D1-024), namespaced off the Board's own keys: `?f.state=open,fixed`. */
export const FINDING_FILTERS: readonly FilterVariable<Finding>[] = [{ key: "f.state", label: "State", field: "state", values: FINDING_STATES }];
/** `?notes=oldest` turns the panel's notes oldest first; newest first is the default. */
export const NOTES_KEY = "notes";

const STATUS_TONE: Record<TicketStatus, Tone> = {
  open: "accent", in_progress: "purple", blocked: "warn", pending_user_verification: "info", done: "ok", wont_fix: "ok", merged: "neutral",
};
const FINDING_TONE: Record<FindingState, Tone> = { open: "warn", fixed: "ok", accepted_limit: "info", wont_fix: "neutral", moved: "purple" };
const FAINT: React.CSSProperties = { color: "var(--text-faint)" };

/** critical = danger, high = warn, medium = neutral, low = faint. */
export function PriorityBadge({ priority }: { priority: TicketPriority }) {
  const tone: Tone = priority === "critical" ? "danger" : priority === "high" ? "warn" : "neutral";
  return <Badge tone={tone} data-priority={priority} style={priority === "low" ? FAINT : undefined}>{priority}</Badge>;
}

/** A tickets.db timestamp (`YYYY-MM-DD HH:MM:SS`, UTC) in ms since the epoch; NaN when unreadable. */
export function dbTime(ts: string | null): number {
  if (!ts) return NaN;
  const iso = ts.includes("T") ? ts : ts.replace(" ", "T");
  return Date.parse(/(?:[zZ]|[+-]\d\d:?\d\d)$/.test(iso) ? iso : iso + "Z");
}

/** An open consideration: recorded, not worked until its placeholder is replaced (SIMP-D2-157). */
export function isOpenConsideration(t: Pick<Ticket, "status" | "ticket_type">): boolean {
  return t.status === "open" && t.ticket_type === "consideration";
}

/**
 * Tickets into the five columns, each in the API's order; done and wont_fix only within DONE_DAYS
 * of `now`. The Open column leaves out considerations, as the digest's `Open: N` does, unless
 * `considerations` is set (ruling R-D14).
 */
export function boardColumns(tickets: readonly Ticket[], now: number, considerations = false): Ticket[][] {
  const since = now - DONE_DAYS * 86400000;
  return BOARD_COLUMNS.map((col) => tickets.filter((t) => {
    if (!col.statuses.includes(t.status)) return false;
    if (col.key === "open") return considerations || !isOpenConsideration(t);
    if (col.key !== "done") return true;
    const at = dbTime(t.resolved_at ?? t.updated_at);
    return at >= since;
  }));
}

/**
 * The runner URL of a ticket's checklist, or null. The server names the project whose testing tree
 * holds the file and the path within it (checklist_project, checklist_path_rel; ruling R-D15): a
 * project ticket's checklist may live in the brain's testing/, which neither the id prefix nor the
 * ticket's `project` column says. Null when the server found no such file, or it has no day folder.
 */
export function ticketChecklistRoute(ticket: Pick<Ticket, "checklist_project" | "checklist_path_rel">): string | null {
  return ticket.checklist_project && ticket.checklist_path_rel ? checklistRoute(ticket.checklist_project, ticket.checklist_path_rel) : null;
}

/** The notes field split back into the notes ticket_db.append_note joined (`\n\n[<UTC>] <note>`), newest first. */
export function splitNotes(notes: string | null): { at: string | null; text: string }[] {
  if (!notes || !notes.trim()) return [];
  return notes.split(/\n\n(?=\[\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\] )/).map((n) => {
    const m = /^\[(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\] ([\s\S]*)$/.exec(n);
    return m ? { at: m[1] as string, text: m[2] as string } : { at: null, text: n };
  }).reverse();
}

function OpenChecklist({ to, path }: { to: string | null; path: string }) {
  if (!to) return <span data-testid="checklist-path" style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)", wordBreak: "break-all" }}>{path}</span>;
  return (
    <Button size="sm" variant="secondary" icon={<Icon icon={ListChecks} />} title={path}
      onClick={(e) => { e.stopPropagation(); navigate(to); }}>Open checklist</Button>
  );
}

function TicketCard({ ticket, onOpen, chosen }: { ticket: Ticket; onOpen: (id: string) => void; chosen: boolean }) {
  const open = () => onOpen(ticket.id);
  const findingsWarn = ticket.findings_open > 0;
  return (
    <div role="button" tabIndex={0} data-testid={"card-" + ticket.id} onClick={open} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } }}
      style={{ border: "2px solid " + (chosen ? "var(--border-chosen)" : "var(--border-default)"), background: "var(--surface-card)", padding: "10px 12px", cursor: "pointer", display: "flex", flexDirection: "column", gap: 8 }}>
      <div style={{ display: "flex", gap: 6, alignItems: "center", flexWrap: "wrap" }}>
        <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--lavender)" }}>{ticket.id}</span>
        <span style={{ marginLeft: "auto", display: "flex", gap: 6 }}>
          {ticket.ticket_type === "consideration" && <Badge tone="purple">Consideration</Badge>}
          <PriorityBadge priority={ticket.priority} />
        </span>
      </div>
      <div style={{ fontSize: 13.5, fontWeight: 500, textWrap: "pretty", display: "-webkit-box", WebkitLineClamp: 3, WebkitBoxOrient: "vertical", overflow: "hidden" }}>{ticket.title}</div>
      <div style={{ display: "flex", gap: 10, alignItems: "center", fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)", flexWrap: "wrap" }}>
        <span>{ticket.ticket_type}</span>
        {ticket.project && <span>{ticket.project}</span>}
        {ticket.findings_total > 0 && (
          <span data-testid="findings-meta" data-tone={findingsWarn ? "warn" : "faint"} title="Findings open / total" style={findingsWarn ? { color: "var(--warn)" } : undefined}>
            {ticket.findings_open + "/" + ticket.findings_total + " findings"}
          </span>
        )}
        {Boolean(ticket.user_facing) && <span title="User-facing">UF</span>}
        {ticket.subject && <span>{ticket.subject}</span>}
      </div>
      {ticket.status === "pending_user_verification" && ticket.checklist && (
        <div><OpenChecklist to={ticketChecklistRoute(ticket)} path={ticket.checklist} /></div>
      )}
    </div>
  );
}

function Section({ label, right, children }: { label: string; right?: React.ReactNode; children: React.ReactNode }) {
  return (
    <section style={{ display: "flex", flexDirection: "column", gap: 8, borderTop: "1px solid var(--border-hair)", paddingTop: 12 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
        <span style={kitMono}>{label}</span>
        {right && <span style={{ marginLeft: "auto" }}>{right}</span>}
      </div>
      {children}
    </section>
  );
}

function TicketPanel({ id, onClose, query }: { id: string; onClose: () => void; query: URLSearchParams }) {
  const { data, error } = useGet<TicketDetail>("/api/tickets/" + encodeURIComponent(id));
  // its manual-test rounds (DASH-D1-031): the checklists whose header names it
  const rounds = useGet<RoundsAnswer>("/api/rounds?ticket=" + encodeURIComponent(id)).data?.rounds.length ?? 0;
  const oldest = query.get(NOTES_KEY) === "oldest";
  const newestFirst = data ? splitNotes(data.notes) : [];
  const notes = oldest ? [...newestFirst].reverse() : newestFirst;
  const allFindings = data && Array.isArray(data.findings) ? data.findings : [];
  const findings = applyFilters(allFindings, FINDING_FILTERS, query);
  const findingCounts = Object.fromEntries(FINDING_FILTERS.map((v) => [v.key, valueCounts(allFindings, v)]));
  return (
    <aside data-testid="ticket-panel" aria-label={"Ticket " + id} style={{ width: 440, flex: "none", borderLeft: "2px solid var(--border-default)", overflow: "auto", padding: 20, display: "flex", flexDirection: "column", gap: 14 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
        <span style={{ fontFamily: "var(--font-mono)", fontSize: 12, color: "var(--lavender)" }}>{id}</span>
        <span style={{ marginLeft: "auto" }}><IconButton size="sm" variant="ghost" label="Close" onClick={onClose}><Icon icon={X} size={14} /></IconButton></span>
      </div>
      {error && <ErrorNote what={"ticket " + id} error={error} />}
      {!data && !error && <DashedNote testId="loading">{"Loading " + id + "…"}</DashedNote>}
      {data && (
        <>
          <h2 style={{ margin: 0, fontSize: 16, fontWeight: 600, color: "var(--text-bright)", textWrap: "pretty" }}>{data.title}</h2>
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            <Badge tone={STATUS_TONE[data.status]} dot>{data.status}</Badge>
            <PriorityBadge priority={data.priority} />
            <Badge>{data.ticket_type}</Badge>
          </div>
          {data.description && <div style={{ fontSize: 13.5, color: "var(--text-body)", whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{data.description}</div>}
          {data.checklist && (
            <Section label="Checklist">
              <span style={{ fontFamily: "var(--font-mono)", fontSize: 11.5, color: "var(--text-muted)", wordBreak: "break-all" }}>{data.checklist}</span>
              {ticketChecklistRoute(data) && <div><OpenChecklist to={ticketChecklistRoute(data)} path={data.checklist} /></div>}
            </Section>
          )}
          {rounds > 0 && (
            <Section label="Rounds">
              <div><Button size="sm" variant="secondary" icon={<Icon icon={History} />} onClick={() => navigate(roundsPath(id))}>{"Rounds (" + rounds + ")"}</Button></div>
            </Section>
          )}
          <Section label={"Findings · " + (findings.length === allFindings.length ? allFindings.length : findings.length + " of " + allFindings.length)}>
            {allFindings.length > 0 && <FilterRow variables={FINDING_FILTERS} query={query} counts={findingCounts} />}
            {allFindings.length === 0 && <span style={{ ...kitMono, ...FAINT }}>None</span>}
            {allFindings.length > 0 && findings.length === 0 && <span data-testid="findings-none-match" style={{ ...kitMono, ...FAINT }}>None in this state</span>}
            {findings.map((f) => (
              <div key={f.seq} data-testid="finding" style={{ display: "flex", flexDirection: "column", gap: 4, padding: "6px 0", borderBottom: "1px solid var(--border-hair)" }}>
                <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                  <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--lavender)" }}>{"F" + f.seq}</span>
                  <Badge tone={FINDING_TONE[f.state]}>{f.state}</Badge>
                </div>
                <div style={{ fontSize: 13, whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{f.text}</div>
                {f.resolution_note && <div style={{ fontSize: 12.5, color: "var(--text-muted)", whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{f.resolution_note}</div>}
              </div>
            ))}
          </Section>
          <Section label={"Notes · " + notes.length} right={notes.length > 0 && (
            <DirButton dir={oldest ? "asc" : "desc"} text={oldest ? "Oldest first" : "Newest first"} otherText={oldest ? "Newest first" : "Oldest first"} testId="notes-dir"
              onToggle={() => setQuery({ [NOTES_KEY]: oldest ? null : "oldest" })} />
          )}>
            {notes.length === 0 && <span style={{ ...kitMono, ...FAINT }}>None</span>}
            {notes.map((n, i) => (
              <div key={i} data-testid="note" style={{ display: "flex", flexDirection: "column", gap: 4, padding: "6px 0", borderBottom: "1px solid var(--border-hair)" }}>
                {n.at && <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)" }}>{n.at}</span>}
                <div style={{ fontSize: 13, whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{n.text}</div>
              </div>
            ))}
          </Section>
        </>
      )}
    </aside>
  );
}

/**
 * A column head's own sort and filter (DASH-D1-020): the sort select and its arrow, and a filter
 * button naming how many chips are set, which opens the column's chip row under the head. Whether
 * the row is open is the head's own; the chips and the sort are in the URL under the column's prefix.
 */
function ColumnControls({ col, query }: { col: BoardColumn; query: URLSearchParams }) {
  const [open, setOpen] = React.useState(false);
  const variables = columnFilters(col);
  const set = chosenCount(query, variables);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8, padding: "8px 12px", borderBottom: "1px solid var(--border-hair)" }}>
      <div style={{ display: "flex", gap: 4, alignItems: "center" }}>
        <SortControls options={COLUMN_SORTS} query={query} prefix={columnPrefix(col)} compact name={col.label} />
        <Button size="sm" variant="ghost" icon={<Icon icon={ListFilter} size={14} />} aria-expanded={open} aria-label={"Filter " + col.label + (set ? " · " + set + " set" : "")}
          data-testid={"column-filter-" + col.key} title={open ? "Hide this column's filters" : "Filter this column"}
          style={set ? { color: "var(--phosphor)" } : undefined} onClick={() => setOpen((o) => !o)}>{set ? String(set) : null}</Button>
      </div>
      {open && <FilterRow variables={variables} query={query} />}
    </div>
  );
}

/**
 * Workspace › Board: every ticket in the brain's statuses, read only. The view is the URL (memory
 * #381): `?project=` filters through the API; `q=` (the text filter), `priority=`, `type=` and
 * `considerations=1` filter here, and `ticket=` is the open panel. Each column has its own sort and
 * chips under its prefix (`open.sort=`, `awaiting.priority=`, DASH-D1-020), applied after the
 * board-wide filters; the open panel's findings chips and notes order are `f.state=` and `notes=`
 * (DASH-D1-024). Opening a ticket is a history step, so Back closes it; the rest swap the entry.
 */
export function BoardScreen() {
  const query = useSearchParams();
  const project = query.get("project") ?? "";
  const q = query.get("q") ?? "";
  const chosen = query.get("ticket");
  const path = "/api/tickets" + (project ? "?project=" + encodeURIComponent(project) : "");
  const { data, error } = usePoll<TicketList>(path, BOARD_POLL_MS);
  const projects = usePoll<Project[]>("/api/projects").data ?? [];
  // Choosing type Consideration shows them: the toggle is not needed then (DASH-D1-013). The Open
  // column's own Type chip shows them in that column the same way.
  const typeConsideration = chosenValues(query, TYPE_FILTER).includes("consideration");
  const openTypeConsideration = prefixed([TYPE_FILTER], columnPrefix(OPEN_COLUMN)).some((v) => chosenValues(query, v).includes("consideration"));
  const considerations = query.get("considerations") === "1" || typeConsideration || openTypeConsideration;
  const needle = q.trim().toLowerCase();
  const all = data && Array.isArray(data.tickets) ? data.tickets : [];   // a malformed answer reads as no tickets, not a crash
  const tickets = applyFilters(all.filter((t) => !needle || t.id.toLowerCase().includes(needle) || t.title.toLowerCase().includes(needle)), BOARD_FILTERS, query);
  // the board-wide filters first, then each column's own chips and sort
  const columns = boardColumns(tickets, Date.now(), considerations)
    .map((list, i) => {
      const col = BOARD_COLUMNS[i] as BoardColumn;
      return sortItems(applyFilters(list, columnFilters(col), query), query, COLUMN_SORTS, columnPrefix(col));
    });
  const considerationCount = tickets.filter(isOpenConsideration).length;
  const shown = columns.reduce((n, c) => n + c.length, 0);
  const options = [{ value: "", label: "All projects" }, ...projects.map((p) => ({ value: p.name, label: p.name }))];
  if (project && !projects.some((p) => p.name === project)) options.push({ value: project, label: project });
  const board = useScrollMemory<HTMLElement>("board", data !== null);
  return (
    <>
      <TopBar crumbs={["simplex_mind", "Board", ...(project ? [project] : [])]} />
      <div style={{ padding: "14px 20px", display: "flex", gap: 20, alignItems: "flex-end", flexWrap: "wrap", borderBottom: "1px solid var(--border-soft)" }}>
        {/* a project switch closes the panel: its ticket may not be on the new board */}
        <div style={{ width: 220 }}><Select label="Project" aria-label="Project" value={project} onChange={(e) => setQuery({ project: e.target.value, ticket: null })} options={options} /></div>
        <div style={{ width: 240 }}><Input label="Filter" aria-label="Filter" placeholder="id or title" value={q} onChange={(e) => setQuery({ q: e.target.value })} /></div>
        <FilterRow variables={BOARD_FILTERS} query={query} />
        {considerationCount > 0 && !typeConsideration && (
          <div style={{ paddingBottom: 4 }}>
            <Button size="sm" variant="secondary" aria-pressed={considerations} style={considerations ? { borderColor: "var(--border-chosen)", color: "var(--phosphor)" } : undefined} data-testid="considerations-toggle"
              title={considerations ? "Hide the open considerations" : "Show the open considerations in the Open column"}
              onClick={() => setQuery({ considerations: considerations ? null : "1" })}>{"Considerations · " + considerationCount + (considerations ? " shown" : " hidden")}</Button>
          </div>
        )}
        <div style={{ ...kitMono, paddingBottom: 8 }}>{shown + " tickets · " + READ_ONLY_LINE}</div>
      </div>
      <div style={{ flex: 1, minHeight: 0, display: "flex" }}>
        <main ref={board} data-testid="board" style={{ flex: 1, minWidth: 0, overflow: "auto", padding: 20, display: "flex", flexDirection: "column", gap: 16 }}>
          {data !== null && typeof data.total === "number" && data.total > all.length && (
            // /api/tickets stops at 2000 rows in the brain's order (priority, then oldest): the rest are not on the board.
            <div role="status" data-testid="capped" style={{ ...kitMono, color: "var(--warn)" }}>{"Showing " + all.length + " of " + data.total}</div>
          )}
          <ListState what="tickets" data={data} error={error} empty={project ? "No tickets in " + project : "No tickets"} count={all.length} />
          {data !== null && (
            <div style={{ display: "grid", gridTemplateColumns: `repeat(${BOARD_COLUMNS.length},minmax(${COLUMN_MIN_PX}px,1fr))`, gap: 16, alignItems: "start" }}>
              {BOARD_COLUMNS.map((col, i) => {
                const list = columns[i] ?? [];
                return (
                  <div key={col.key} data-testid={"column-" + col.key} style={{ border: "2px solid var(--border-hair)", minHeight: 320, display: "flex", flexDirection: "column", minWidth: 0 }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "10px 12px", borderBottom: "2px solid var(--border-default)" }}>
                      <span style={{ fontFamily: "var(--font-display)", fontSize: 21, lineHeight: 1, textTransform: "uppercase", color: "var(--phosphor)" }}>{col.label}</span>
                      <span style={{ marginLeft: "auto" }}><Badge tone={col.tone} data-testid={"count-" + col.key}>{list.length}</Badge></span>
                    </div>
                    <ColumnControls col={col} query={query} />
                    <div style={{ display: "flex", flexDirection: "column", gap: 10, padding: 10 }}>
                      {list.map((t) => <TicketCard key={t.id} ticket={t} onOpen={openTicket} chosen={chosen === t.id} />)}
                      {!list.length && <div style={{ ...kitMono, ...FAINT, padding: "8px 2px" }}>Empty</div>}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </main>
        {chosen && <TicketPanel key={chosen} id={chosen} query={query} onClose={() => closeItem("ticket")} />}
      </div>
    </>
  );
}

/** Opening a ticket's panel is a history step from the board (openItem); Back or Close returns to the board as it is now. */
function openTicket(id: string): void {
  openItem("ticket", id);
}
