import * as React from "react";
import { History, Image, ListChecks, ListFilter, RefreshCw, X } from "lucide-react";
import { ApiError, apiPatch, usePoll } from "../api";
import type { Finding, FindingState, Project, RoundsAnswer, Ticket, TicketDetail, TicketList, TicketPriority, TicketStatus, TicketType } from "../api/types";
import { checklistRoute } from "../checklist/route";
import { Badge, type BadgeProps } from "../components/core/Badge";
import { Dialog } from "../components/feedback/Dialog";
import { Button } from "../components/core/Button";
import { IconButton } from "../components/core/IconButton";
import { Input } from "../components/forms/Input";
import { Select } from "../components/forms/Select";
import { Icon } from "../components/Icon";
import { kTokens } from "../issues/model";
import { closeItem, navigate, openItem, setQuery, useScrollMemory, useSearchParams } from "../router";
import { roundsPath } from "../rounds/model";
import { TopBar } from "../shell/TopBar";
import { kitMono } from "../shell/kit";
import { keepOwnCase } from "../shell/productName";
import { useToast } from "../shell/toast";
import { BoardProfiles } from "./boardProfiles";
import { asksStillBroken, BoardDnd, ConfirmMoveDialog, DoneColumn, DRAG_LINE, DROP_LABEL, DropColumn, LeaveAwaitingDialog, needsWords, useCardDrag, type DropStatus } from "./boardDrag";
import { applyFilters, chosenCount, chosenValues, FilterRow, prefixed, valueCounts, type FilterVariable } from "./filters";
import { compareBy, DirButton, sortItems, SortControls, type SortOption } from "./sort";
import { DashedNote, ErrorNote, ListState } from "./states";
import { useGet } from "./useGet";

type Tone = NonNullable<BadgeProps["tone"]>;

/** The board's tickets poll: /api/tickets takes far less than the overview, but the board has no need of 5 s. */
export const BOARD_POLL_MS = 15000;
/** How far back the Done column reaches. */
export const DONE_DAYS = 14;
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
/** The status a column takes as a drop target; the Done column takes two, through its halves (boardDrag.tsx). */
const COLUMN_DROP: Record<string, DropStatus | null> = { open: "open", in_progress: "in_progress", blocked: "blocked", awaiting: "pending_user_verification", done: null };

const PRIORITIES: readonly TicketPriority[] = ["critical", "high", "medium", "low"];
const TYPES: readonly TicketType[] = ["bug", "feature", "task", "improvement", "documentation", "consideration"];
const capital = (v: string) => v.charAt(0).toUpperCase() + v.slice(1);

/** The brain's origins (ticket_db.VALID_ORIGINS), and `none` for a ticket without one. */
export const ORIGINS = ["user_report", "agent_found", "checklist_review", "automated", "none"] as const;
/** The brain's sizes (ticket_db.VALID_SIZES, SIMP-D1-200), and `none` for a ticket without one. */
export const SIZES = ["S", "M", "L", "none"] as const;

/**
 * The Board's filter variables (DASH-D1-013): one chip group each, in the URL as
 * `?priority=critical,high&type=bug`. Another variable (subject, origin, user-facing) is one entry.
 * A column's own chips are Priority and Type (COLUMN_FILTERS); the toolbar's row adds Origin and Size, in
 * the brain's own values, and the Going in circles chip (DASH-D1-035, DASH-D1-079):
 * `?origin=user_report,none&size=M,none&circling=yes`.
 */
const TYPE_FILTER: FilterVariable<Ticket> = { key: "type", label: "Type", field: "ticket_type", values: TYPES.map((v) => ({ value: v, label: capital(v) })) };
const COLUMN_FILTERS: readonly FilterVariable<Ticket>[] = [
  { key: "priority", label: "Priority", field: "priority", values: PRIORITIES.map((v) => ({ value: v, label: capital(v) })) },
  TYPE_FILTER,
];
export const BOARD_FILTERS: readonly FilterVariable<Ticket>[] = [
  ...COLUMN_FILTERS,
  { key: "origin", label: "Origin", field: "origin", values: ORIGINS.map((v) => ({ value: v, label: v })), bucket: (raw) => (raw == null ? "none" : String(raw)) },
  { key: "size", label: "Size", field: "size", values: SIZES.map((v) => ({ value: v, label: v })), bucket: (raw) => (raw == null ? "none" : String(raw)) },
  { key: "circling", label: "Going in circles", field: "circling", hideLabel: true, values: [{ value: "yes", label: "Going in circles" }], bucket: (raw) => (raw === true ? "yes" : null) },
];

/** critical first: the brain's order (CLAUDE.md, Ticket Protocol). */
const PRIORITY_RANK: Record<TicketPriority, number> = { critical: 3, high: 2, medium: 1, low: 0 };
const dbKey = (ts: string | null): number | null => {
  const t = dbTime(ts);
  return Number.isNaN(t) ? null : t;
};

const byCreated = compareBy<Ticket>((t) => dbKey(t.created_at));
/** A card meta count, most first by default; a ticket without the figure sorts last, ties oldest first. */
const byMeta = (key: (t: Ticket) => number | null | undefined) => {
  const by = compareBy<Ticket>((t) => key(t) ?? null);
  return (a: Ticket, b: Ticket, dir: 1 | -1) => by(a, b, dir) || byCreated(a, b, 1);
};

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
  { value: "attempts", label: "Attempts", asc: "Fewest first", desc: "Most first", defaultDir: "desc", compare: byMeta((t) => t.attempts) },
  { value: "tokens", label: "Tokens", asc: "Fewest first", desc: "Most first", defaultDir: "desc", compare: byMeta((t) => t.tokens) },
];

/** A column's URL key prefix: its key and a dot (`open.`, `awaiting.`). */
export const columnPrefix = (col: Pick<BoardColumn, "key">): string => col.key + ".";

/** A column's own filter chips (priority, type), keyed under its prefix: `?awaiting.priority=high`. */
export function columnFilters(col: Pick<BoardColumn, "key">): FilterVariable<Ticket>[] {
  return prefixed(COLUMN_FILTERS, columnPrefix(col));
}

const FINDING_STATES: readonly { value: FindingState; label: string }[] = [
  { value: "open", label: "Open" }, { value: "fixed", label: "Fixed" }, { value: "accepted_limit", label: "Accepted limit" },
  { value: "wont_fix", label: "Won't fix" }, { value: "moved", label: "Moved" },
];
/** The ticket panel's findings chips (DASH-D1-024), namespaced off the Board's own keys: `?f.state=open,fixed`. */
export const FINDING_FILTERS: readonly FilterVariable<Finding>[] = [{ key: "f.state", label: "State", field: "state", values: FINDING_STATES }];
/** `?notes=oldest` turns the panel's notes oldest first; newest first is the default. */
export const NOTES_KEY = "notes";
/** `?big=1` beside `ticket=` shows that ticket in the big floating window (DASH-D2-005); a card's double-click sets it. */
export const BIG_KEY = "big";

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

/** The card meta's line style: mono 11px, faint. */
const META_ROW: React.CSSProperties = { display: "flex", gap: 10, alignItems: "center", fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)", flexWrap: "wrap" };

/**
 * A card's face (README §8): id and badges, title, the hand-off's meta row (project · captures · attempts ·
 * tokens, warn with the badge · origin, the brain's own value), the Board's own row (type, findings, UF,
 * subject, size when set), and the Going in circles? badge while circling and not closed (done or wont_fix). Drawn in the column and, while
 * dragged, under the pointer.
 */
function CardFace({ ticket }: { ticket: Ticket }) {
  const findingsWarn = ticket.findings_open > 0;
  // a closed ticket is not going in circles: no badge, and its tokens are not in the warn colour either
  const circling = ticket.circling === true && ticket.status !== "done" && ticket.status !== "wont_fix";
  return (
    <>
      <div style={{ display: "flex", gap: 6, alignItems: "center", flexWrap: "wrap" }}>
        <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--lavender)" }}>{ticket.id}</span>
        <span style={{ marginLeft: "auto", display: "flex", gap: 6 }}>
          {ticket.ticket_type === "consideration" && <Badge tone="purple">Consideration</Badge>}
          <PriorityBadge priority={ticket.priority} />
        </span>
      </div>
      <div style={{ fontSize: 13.5, fontWeight: 500, textWrap: "pretty", display: "-webkit-box", WebkitLineClamp: 3, WebkitBoxOrient: "vertical", overflow: "hidden" }}>{ticket.title}</div>
      <div data-testid="meta-row" style={META_ROW}>
        {ticket.project && <span>{ticket.project}</span>}
        {ticket.captures !== undefined && <span data-testid="meta-captures" title="Captures" style={{ display: "inline-flex", gap: 4, alignItems: "center" }}><Icon icon={Image} size={12} />{ticket.captures}</span>}
        {ticket.attempts !== undefined && <span data-testid="meta-attempts" title="Attempts" style={{ display: "inline-flex", gap: 4, alignItems: "center" }}><Icon icon={RefreshCw} size={12} />{ticket.attempts}</span>}
        {typeof ticket.tokens === "number" && (
          <span data-testid="meta-tokens" data-tone={circling ? "warn" : "faint"} title="Tokens" style={circling ? { color: "var(--warn)" } : undefined}>{kTokens(ticket.tokens) + "k"}</span>
        )}
        <span data-testid="meta-origin" title="Origin" style={{ marginLeft: "auto" }}>{ticket.origin == null ? "none" : String(ticket.origin)}</span>
      </div>
      <div style={META_ROW}>
        <span>{ticket.ticket_type}</span>
        {ticket.findings_total > 0 && (
          <span data-testid="findings-meta" data-tone={findingsWarn ? "warn" : "faint"} title="Findings open / total" style={findingsWarn ? { color: "var(--warn)" } : undefined}>
            {ticket.findings_open + "/" + ticket.findings_total + " findings"}
          </span>
        )}
        {Boolean(ticket.user_facing) && <span title="User-facing">UF</span>}
        {ticket.subject && <span>{ticket.subject}</span>}
        {ticket.size && <span data-testid="meta-size" title="Size">{"Size " + ticket.size}</span>}
      </div>
      {circling && <div><Badge tone="warn" dot data-testid="circling-badge">Going in circles?</Badge></div>}
    </>
  );
}

/**
 * A card in its column: a click or Enter opens its panel, a double-click its big window (DASH-D2-005); it drags with the pointer, or with Space and
 * the arrow keys (boardDrag.tsx). While dragged it stays dimmed in place with a phosphor border.
 */
function TicketCard({ ticket, onOpen, onBig, chosen }: { ticket: Ticket; onOpen: (id: string) => void; onBig: (id: string) => void; chosen: boolean }) {
  const { attributes, listeners, setNodeRef, isDragging } = useCardDrag(ticket);
  const open = () => onOpen(ticket.id);
  return (
    <div ref={setNodeRef} {...attributes} {...listeners} role="button" tabIndex={0} data-testid={"card-" + ticket.id}
      onClick={open}
      onDoubleClick={() => onBig(ticket.id)}
      onKeyDown={(e) => {
        if (e.key === "Enter" && !isDragging) { e.preventDefault(); open(); return; }
        // Space picks the card up only from the card itself, not from its Open checklist button
        if (e.target === e.currentTarget) listeners?.onKeyDown?.(e);
      }}
      style={{ border: "2px solid " + (chosen || isDragging ? "var(--border-chosen)" : "var(--border-default)"), background: "var(--surface-card)", padding: "10px 12px",
        cursor: ticket.status === "merged" ? "pointer" : "grab", display: "flex", flexDirection: "column", gap: 8, opacity: isDragging ? 0.6 : 1, touchAction: "none" }}>
      <CardFace ticket={ticket} />
      {ticket.status === "pending_user_verification" && ticket.checklist && (
        <div><OpenChecklist to={ticketChecklistRoute(ticket)} path={ticket.checklist} /></div>
      )}
    </div>
  );
}

/** The card under the pointer while it is dragged. */
function DraggedCard({ ticket }: { ticket: Ticket }) {
  return (
    <div style={{ border: "2px solid var(--border-chosen)", background: "var(--surface-card)", padding: "10px 12px", cursor: "grabbing", display: "flex", flexDirection: "column", gap: 8 }}>
      <CardFace ticket={ticket} />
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

/** Text sizes of the side panel and of the big window (DASH-D2-005). */
const TEXT_SIZES = {
  panel: { title: 16, body: 13.5, item: 13, note: 12.5, mono: 11, lineHeight: 1.5 },
  big: { title: 24, body: 16, item: 15, note: 14, mono: 12.5, lineHeight: 1.65 },
} as const;

/** A ticket's whole content: title, badges, description, checklist, rounds, findings and notes. */
function TicketContent({ id, query, large = false }: { id: string; query: URLSearchParams; large?: boolean }) {
  const sz = large ? TEXT_SIZES.big : TEXT_SIZES.panel;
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
    <>
      {error && <ErrorNote what={"ticket " + id} error={error} />}
      {!data && !error && <DashedNote testId="loading">{"Loading " + id + "…"}</DashedNote>}
      {data && (
        <>
          <h2 style={{ margin: 0, fontSize: sz.title, fontWeight: 600, color: "var(--text-bright)", textWrap: "pretty" }}>{data.title}</h2>
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            <Badge tone={STATUS_TONE[data.status]} dot>{data.status}</Badge>
            <PriorityBadge priority={data.priority} />
            <Badge>{data.ticket_type}</Badge>
            {data.size && <Badge data-testid="panel-size">{"Size " + data.size}</Badge>}
          </div>
          {data.description && <div data-testid="ticket-description" style={{ fontSize: sz.body, lineHeight: sz.lineHeight, color: "var(--text-body)", whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{data.description}</div>}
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
                  <span style={{ fontFamily: "var(--font-mono)", fontSize: sz.mono, color: "var(--lavender)" }}>{"F" + f.seq}</span>
                  <Badge tone={FINDING_TONE[f.state]}>{f.state}</Badge>
                </div>
                <div style={{ fontSize: sz.item, lineHeight: sz.lineHeight, whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{f.text}</div>
                {f.resolution_note && <div style={{ fontSize: sz.note, lineHeight: sz.lineHeight, color: "var(--text-muted)", whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{f.resolution_note}</div>}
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
                {n.at && <span style={{ fontFamily: "var(--font-mono)", fontSize: sz.mono, color: "var(--text-faint)" }}>{n.at}</span>}
                <div style={{ fontSize: sz.item, lineHeight: sz.lineHeight, whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{n.text}</div>
              </div>
            ))}
          </Section>
        </>
      )}
    </>
  );
}

/** The side panel: the open ticket beside the board. */
function TicketPanel({ id, onClose, query }: { id: string; onClose: () => void; query: URLSearchParams }) {
  return (
    <aside data-testid="ticket-panel" aria-label={"Ticket " + id} style={{ width: 440, flex: "none", borderLeft: "2px solid var(--border-default)", overflow: "auto", padding: 20, display: "flex", flexDirection: "column", gap: 14 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
        <span style={{ fontFamily: "var(--font-mono)", fontSize: 12, color: "var(--lavender)" }}>{id}</span>
        <span style={{ marginLeft: "auto" }}><IconButton size="sm" variant="ghost" label="Close" onClick={onClose}><Icon icon={X} size={14} /></IconButton></span>
      </div>
      <TicketContent id={id} query={query} />
    </aside>
  );
}

/**
 * The big window (DASH-D2-005): the whole ticket floating over the board in larger text. Esc, its X or a
 * click outside closes it; the side panel stays open behind it.
 */
function TicketWindow({ id, onClose, query }: { id: string; onClose: () => void; query: URLSearchParams }) {
  React.useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") { e.preventDefault(); onClose(); } };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <Dialog open title={id} onClose={onClose} width="min(1100px, 94vw)">
      <div data-testid="ticket-window" aria-label={"Ticket " + id} style={{ maxHeight: "80vh", overflow: "auto", padding: "8px 12px", display: "flex", flexDirection: "column", gap: 18 }}>
        <TicketContent id={id} query={query} large />
      </div>
    </Dialog>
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

/** A move the Board shows before the poll does: the PATCH's answer, or the drop's own guess while it is out. */
interface Move {
  fields: Pick<Ticket, "status" | "resolved_at" | "updated_at">;
  /** When the PATCH answered (Date.now()); Infinity while it is out. A poll sent later shows the stored row. */
  at: number;
  /** Which drop it is (useMoves counts them), so an older answer never overwrites a newer drop. */
  seq: number;
  /** While it is out: the last move of this ticket the server answered, which a refusal goes back to. */
  prev?: Move;
}

/**
 * The last refusal (fix round 1 ruling): kept under the toolbar until dismissed or a move sent after it
 * succeeds. `seq` is the refused drop's (useMoves counts them): the answer to a move sent before it leaves it.
 */
export interface Refusal { id: string; from: TicketStatus; to: DropStatus; text: string; seq: number }

/** Now as a tickets.db timestamp (`YYYY-MM-DD HH:MM:SS`, UTC). */
const dbNow = (): string => new Date().toISOString().slice(0, 19).replace("T", " ");

const statusLabel = (s: TicketStatus): string => (s === "merged" ? "Merged" : DROP_LABEL[s]);

/**
 * Moves (DASH-D1-035): a drop shows the card in its new column at once and PATCHes /api/tickets/:id. A
 * refusal (the closure guard's 409, with the brain's own text) puts the card back where the server last
 * had it (the last answered move, else the poll) and keeps the text in the refusal line under the
 * toolbar; a short toast points to it. A guarded close (needsWords) first asks the user's words in a
 * Dialog; an issue leaving Awaiting you (asksStillBroken) first asks Still broken (Verify's round, with
 * what the user saw: `still_broken`) or Just move it (ruling memory #412). Cancel sends nothing.
 */
function useMoves(refresh: () => void, startedAt: number | null) {
  const toast = useToast();
  const [moves, setMoves] = React.useState<Record<string, Move>>({});
  const [asking, setAsking] = React.useState<{ ticket: Ticket; status: DropStatus } | null>(null);
  const [leaving, setLeaving] = React.useState<{ ticket: Ticket; status: DropStatus } | null>(null);
  const [refusal, setRefusal] = React.useState<Refusal | null>(null);
  const seq = React.useRef(0);
  const send = (ticket: Ticket, status: DropStatus, words?: string, stillBroken?: string) => {
    const n = ++seq.current;
    const closed = status === "done" || status === "wont_fix";
    const from = ticket.status;
    setMoves((m) => {
      const cur = m[ticket.id];
      const prev = cur && cur.at !== Infinity ? cur : cur?.prev;
      return { ...m, [ticket.id]: { fields: { status, resolved_at: closed ? dbNow() : null, updated_at: dbNow() }, at: Infinity, seq: n, prev } };
    });
    const body = words !== undefined ? { status, confirmed: words } : stillBroken !== undefined ? { status, still_broken: stillBroken } : { status };
    apiPatch<Ticket & { warning?: string }>("/api/tickets/" + encodeURIComponent(ticket.id), body).then(
      (got) => {
        const answered: Move = { fields: { status: got.status, resolved_at: got.resolved_at, updated_at: got.updated_at }, at: Date.now(), seq: n };
        setMoves((m) => {
          const cur = m[ticket.id];
          // a later drop still out keeps its place; this answer becomes what it falls back to
          return { ...m, [ticket.id]: cur && cur.seq > n ? { ...cur, prev: answered } : answered };
        });
        setRefusal((r) => (r && r.seq > n ? r : null));   // a move sent before the refused one leaves its line
        toast(ticket.id + " → " + DROP_LABEL[status] + (stillBroken !== undefined ? " · still broken" : ""), "ok");
        if (got.warning) toast(keepOwnCase(got.warning), "warn");   // the round's note could not be written
        refresh();
      },
      (err: unknown) => {
        setMoves((m) => {
          const cur = m[ticket.id];
          if (!cur || cur.seq !== n) return m;   // a later drop owns the card now
          const { [ticket.id]: _, ...rest } = m;
          return cur.prev ? { ...rest, [ticket.id]: cur.prev } : rest;
        });
        const text = err instanceof ApiError ? err.detail ?? err.message : String(err);
        setRefusal((r) => (r && r.seq > n ? r : { id: ticket.id, from, to: status, text, seq: n }));
        toast(ticket.id + " → " + DROP_LABEL[status] + " refused: the reason is under the toolbar", "danger");
      },
    );
  };
  const drop = (ticket: Ticket, status: DropStatus) => {
    if (needsWords(ticket, status)) setAsking({ ticket, status });
    else if (asksStillBroken(ticket, status)) setLeaving({ ticket, status });
    else send(ticket, status);
  };
  /** The tickets with each move still newer than the poll's answer applied. */
  const apply = (tickets: readonly Ticket[]): Ticket[] => tickets.map((t) => {
    const move = moves[t.id];
    return move && !(startedAt !== null && startedAt > move.at) ? { ...t, ...move.fields } : t;
  });
  const dialog = asking && (
    <ConfirmMoveDialog key={asking.ticket.id + asking.status} ticket={asking.ticket} status={asking.status} onCancel={() => setAsking(null)}
      onConfirm={(words) => { setAsking(null); send(asking.ticket, asking.status, words); }} />
  );
  const leave = leaving && (
    <LeaveAwaitingDialog key={leaving.ticket.id + leaving.status} ticket={leaving.ticket} status={leaving.status} onCancel={() => setLeaving(null)}
      onMove={(seen) => { setLeaving(null); send(leaving.ticket, leaving.status, undefined, seen ?? undefined); }} />
  );
  const refused = refusal && <RefusalLine refusal={refusal} onDismiss={() => setRefusal(null)} />;
  return { drop, apply, dialog: dialog || leave, refused };
}

/** The last refused move under the toolbar: the ticket, the move, and the brain's text with its line breaks. */
function RefusalLine({ refusal, onDismiss }: { refusal: Refusal; onDismiss: () => void }) {
  return (
    <div role="status" data-testid="move-refused" style={{ display: "flex", gap: 12, alignItems: "flex-start", padding: "10px 20px", borderBottom: "1px solid var(--border-soft)", background: "var(--surface-sunken)" }}>
      <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 6 }}>
        <span data-testid="move-refused-head" style={{ ...kitMono, color: "var(--danger)" }}>{refusal.id + " · " + statusLabel(refusal.from) + " → " + DROP_LABEL[refusal.to] + " refused"}</span>
        <div data-testid="move-refused-text" style={{ fontFamily: "var(--font-mono)", fontSize: 12.5, lineHeight: 1.6, color: "var(--text-body)", whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{keepOwnCase(refusal.text)}</div>
      </div>
      <IconButton size="sm" variant="ghost" label="Dismiss the refusal" onClick={onDismiss}><Icon icon={X} size={14} /></IconButton>
    </div>
  );
}

/** The board's other filter inputs, which its Clear all drops with the chips: the text filter, the project and the considerations toggle (R-D46). */
const BOARD_CLEAR_KEYS = ["q", "project", "considerations"] as const;

/**
 * The keys a Board filter profile saves (DASH-D1-065, R-D49), from the Board's own definitions: the
 * toolbar's chips (BOARD_FILTERS), the text filter, the considerations toggle, and each column's chips
 * and sort (`open.priority`, `open.sort`, `open.dir`). Never `project` (saved beside them, when the user
 * chooses), `ticket` (the open item), `big` (its window), `profile` (the chosen profile) or the panel's `f.state` and `notes`.
 */
export const PROFILE_KEYS: readonly string[] = [
  ...BOARD_FILTERS.map((v) => v.key), "q", "considerations",
  ...BOARD_COLUMNS.flatMap((col) => [...columnFilters(col).map((v) => v.key), columnPrefix(col) + "sort", columnPrefix(col) + "dir"]),
];

/**
 * A switch of the Board's project: the open panel closes with it, as its ticket may not be on the new
 * board. The Project select's, and a chosen filter profile's that saved another project (DASH-D1-065).
 */
export function projectSwitch(project: string): Record<string, string | null> {
  return { project, ticket: null, [BIG_KEY]: null };
}

/**
 * Workspace › Board: every ticket in the brain's statuses. The view is the URL (memory
 * #381): `?project=` filters through the API; `q=` (the text filter), `priority=`, `type=`, `origin=`,
 * `circling=yes` and `considerations=1` filter here, and `ticket=` is the open panel. Each column has its
 * own sort and chips under its prefix (`open.sort=`, `awaiting.priority=`, DASH-D1-020), applied after the
 * board-wide filters; the open panel's findings chips and notes order are `f.state=` and `notes=`
 * (DASH-D1-024). `profile=` is the chosen filter profile (DASH-D1-065, boardProfiles.tsx). Opening a ticket
 * is a history step, so Back closes it; the rest swap the entry.
 * Cards drag between the columns to change their status (DASH-D1-035, boardDrag.tsx, useMoves); the list
 * is read with its card meta (`meta=1`).
 */
export function BoardScreen() {
  const query = useSearchParams();
  const project = query.get("project") ?? "";
  const q = query.get("q") ?? "";
  const chosen = query.get("ticket");
  const big = query.get(BIG_KEY) === "1";
  const path = "/api/tickets?" + (project ? "project=" + encodeURIComponent(project) + "&" : "") + "meta=1";
  const { data, error, refresh, startedAt } = usePoll<TicketList>(path, BOARD_POLL_MS);
  const projects = usePoll<Project[]>("/api/projects").data ?? [];
  const moves = useMoves(refresh, startedAt);
  // Choosing type Consideration shows them: the toggle is not needed then (DASH-D1-013). The Open
  // column's own Type chip shows them in that column the same way.
  const typeConsideration = chosenValues(query, TYPE_FILTER).includes("consideration");
  const openTypeConsideration = prefixed([TYPE_FILTER], columnPrefix(OPEN_COLUMN)).some((v) => chosenValues(query, v).includes("consideration"));
  const considerations = query.get("considerations") === "1" || typeConsideration || openTypeConsideration;
  const needle = q.trim().toLowerCase();
  const all = moves.apply(data && Array.isArray(data.tickets) ? data.tickets : []);   // a malformed answer reads as no tickets, not a crash
  const tickets = applyFilters(all.filter((t) => !needle || t.id.toLowerCase().includes(needle) || t.title.toLowerCase().includes(needle)), BOARD_FILTERS, query);
  // the board-wide filters first, then each column's own chips and sort
  const columns = boardColumns(tickets, Date.now(), considerations)
    .map((list, i) => {
      const col = BOARD_COLUMNS[i] as BoardColumn;
      return sortItems(applyFilters(list, columnFilters(col), query), query, COLUMN_SORTS, columnPrefix(col));
    });
  const considerationCount = tickets.filter(isOpenConsideration).length;
  const shownCards = columns.flat();
  const shown = shownCards.length;
  const spendError = data?.spend_error ?? null;
  const tokens = shownCards.reduce((n, t) => n + (typeof t.tokens === "number" ? t.tokens : 0), 0);
  const options = [{ value: "", label: "All projects" }, ...projects.map((p) => ({ value: p.name, label: p.name }))];
  if (project && !projects.some((p) => p.name === project)) options.push({ value: project, label: project });
  const board = useScrollMemory<HTMLElement>("board", data !== null);
  return (
    <>
      <TopBar crumbs={["simplex_mind", "Board", ...(project ? [project] : [])]} />
      <div style={{ padding: "14px 20px", display: "flex", gap: 20, alignItems: "flex-end", flexWrap: "wrap", borderBottom: "1px solid var(--border-soft)" }}>
        {/* a project switch closes the panel: its ticket may not be on the new board */}
        <div style={{ width: 220 }}><Select label="Project" aria-label="Project" value={project} onChange={(e) => setQuery(projectSwitch(e.target.value))} options={options} /></div>
        <BoardProfiles keys={PROFILE_KEYS} query={query} project={project} switchProject={projectSwitch} />
        <div style={{ width: 240 }}><Input label="Filter" aria-label="Filter" placeholder="id or title" value={q} onChange={(e) => setQuery({ q: e.target.value })} /></div>
        <FilterRow variables={BOARD_FILTERS} query={query} clearKeys={BOARD_CLEAR_KEYS} />
        {considerationCount > 0 && !typeConsideration && (
          <div style={{ paddingBottom: 4 }}>
            <Button size="sm" variant="secondary" aria-pressed={considerations} style={considerations ? { borderColor: "var(--border-chosen)", color: "var(--phosphor)" } : undefined} data-testid="considerations-toggle"
              title={considerations ? "Hide the open considerations" : "Show the open considerations in the Open column"}
              onClick={() => setQuery({ considerations: considerations ? null : "1" })}>{"Considerations · " + considerationCount + (considerations ? " shown" : " hidden")}</Button>
          </div>
        )}
        {/* README §8: N tickets · Nk tokens · drag cards between columns; no tokens part while the history cannot give them */}
        <div data-testid="board-count" style={{ ...kitMono, paddingBottom: 8 }}>{shown + (shown === 1 ? " ticket · " : " tickets · ") + (spendError === null ? kTokens(tokens) + "k tokens · " : "") + DRAG_LINE}</div>
      </div>
      {moves.refused}
      <div style={{ flex: 1, minHeight: 0, display: "flex" }}>
        <main ref={board} data-testid="board" style={{ flex: 1, minWidth: 0, overflow: "auto", padding: 20, display: "flex", flexDirection: "column", gap: 16 }}>
          {data !== null && typeof data.total === "number" && data.total > all.length && (
            // /api/tickets stops at 2000 rows in the brain's order (priority, then oldest): the rest are not on the board.
            <div role="status" data-testid="capped" style={{ ...kitMono, color: "var(--warn)" }}>{"Showing " + all.length + " of " + data.total}</div>
          )}
          {spendError !== null && (
            // a conversation history from before the token measure: the cards show no tokens, the brain says why
            <div role="status" data-testid="spend-error" style={{ ...kitMono, color: "var(--warn)" }}>{keepOwnCase(spendError)}</div>
          )}
          <ListState what="tickets" data={data} error={error} empty={project ? "No tickets in " + project : "No tickets"} count={all.length} />
          {data !== null && (
            <BoardDnd tickets={all} onDrop={moves.drop} overlay={(t) => <DraggedCard ticket={t} />}>
              <div style={{ display: "grid", gridTemplateColumns: `repeat(${BOARD_COLUMNS.length},minmax(${COLUMN_MIN_PX}px,1fr))`, gap: 16, alignItems: "start" }}>
                {BOARD_COLUMNS.map((col, i) => {
                  const list = columns[i] ?? [];
                  const body = (
                    <>
                      <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "10px 12px", borderBottom: "2px solid var(--border-default)" }}>
                        <span style={{ fontFamily: "var(--font-display)", fontSize: 21, lineHeight: 1, textTransform: "uppercase", color: "var(--phosphor)" }}>{col.label}</span>
                        <span style={{ marginLeft: "auto" }}><Badge tone={col.tone} data-testid={"count-" + col.key}>{list.length}</Badge></span>
                      </div>
                      <ColumnControls col={col} query={query} />
                      <div style={{ display: "flex", flexDirection: "column", gap: 10, padding: 10 }}>
                        {list.map((t) => <TicketCard key={t.id} ticket={t} onOpen={openTicket} onBig={openBig} chosen={chosen === t.id} />)}
                        {!list.length && <div style={{ ...kitMono, ...FAINT, padding: "8px 2px" }}>Empty</div>}
                      </div>
                    </>
                  );
                  const drop = COLUMN_DROP[col.key];
                  return drop
                    ? <DropColumn key={col.key} status={drop} testId={"column-" + col.key}>{body}</DropColumn>
                    : <DoneColumn key={col.key} testId={"column-" + col.key}>{body}</DoneColumn>;
                })}
              </div>
            </BoardDnd>
          )}
        </main>
        {chosen && <TicketPanel key={chosen} id={chosen} query={query} onClose={() => { if (big) setQuery({ [BIG_KEY]: null }); closeItem("ticket"); }} />}
      </div>
      {chosen && big && <TicketWindow key={chosen} id={chosen} query={query} onClose={closeBig} />}
      {moves.dialog}
    </>
  );
}

/** Opening a ticket's panel is a history step from the board (openItem); Back or Close returns to the board as it is now. */
function openTicket(id: string): void {
  openItem("ticket", id);
}

/** A double-click: the click before it has opened the panel; the window joins it on the same entry. */
function openBig(id: string): void {
  setQuery({ ticket: id, [BIG_KEY]: "1" });
}

/** Closing the window leaves the side panel open. */
function closeBig(): void {
  setQuery({ [BIG_KEY]: null });
}
