import * as React from "react";
import { Archive, ArchiveRestore } from "lucide-react";
import { ApiError, apiGet, apiPost, usePoll } from "../api";
import type { MemoryDetail, MemoryEntry, MemoryEntryFull, MemoryList, MemoryType, MemoryWritten, Project } from "../api/types";
import { Badge } from "../components/core/Badge";
import { Button } from "../components/core/Button";
import { Card } from "../components/core/Card";
import { Tag } from "../components/core/Tag";
import { SpecTable } from "../components/data/SpecTable";
import { Dialog } from "../components/feedback/Dialog";
import { Input } from "../components/forms/Input";
import { Select } from "../components/forms/Select";
import { Icon } from "../components/Icon";
import { Tabs } from "../components/navigation/Tabs";
import { entryValue, openItem, setEntryValue, setQuery, useScrollMemory, useSearchParams } from "../router";
import { TopBar } from "../shell/TopBar";
import { kitMono } from "../shell/kit";
import { useToast } from "../shell/toast";
import { applyFilters, chosenValues, FilterRow, type FilterVariable } from "./filters";
import { sortState, SortControls, type SortOption } from "./sort";
import { DashedNote, ErrorNote, ListState } from "./states";
import { useGet } from "./useGet";

/** The brain's seven memory types (CLAUDE.md.ref, Rules of the data 6). */
export const MEMORY_TYPES: readonly MemoryType[] = ["fact", "preference", "event", "insight", "task", "relationship", "decision"];
export const PAGE_SIZE = 50;
/** `limit=0`: as many rows as one /api/memory answer carries (the server's LIMIT_MAX, 2000). */
const ALL_ROWS = 0;
/** The entry value (router setEntryValue) holding how many rows of which list were shown. */
const ROWS_VALUE = "memoryRows";
export const SEARCH_DEBOUNCE_MS = 300;
const ALL_SCOPES = "*";
/** `?view=archived` shows the retired entries (DASH-D1-012); no `view` is the active ones. */
const ARCHIVED_VIEW = "archived";
export const ARCHIVE_LINE = "It stops being recalled into Claude's sessions. Nothing is deleted; you can restore it from Archived.";
export const RESTORE_LINE = "It is recalled into Claude's sessions again.";

/** The importance bands a chip chooses (DASH-D1-014), as `?imp=7-8,9-10`. */
export const IMPORTANCE_BANDS = [
  { value: "1-3", min: 1, max: 3 },
  { value: "4-6", min: 4, max: 6 },
  { value: "7-8", min: 7, max: 8 },
  { value: "9-10", min: 9, max: 10 },
] as const;

function band(raw: unknown): string | null {
  const n = Number(raw);
  return IMPORTANCE_BANDS.find((b) => n >= b.min && n <= b.max)?.value ?? null;
}

const TYPE_FILTER: FilterVariable<MemoryEntry> = { key: "type", label: "Type", field: "type", values: MEMORY_TYPES.map((t) => ({ value: t, label: t })) };
const IMPORTANCE_FILTER: FilterVariable<MemoryEntry> = { key: "imp", label: "Importance", field: "importance", values: IMPORTANCE_BANDS.map((b) => ({ value: b.value, label: b.value })), bucket: band };
/**
 * Memory's filter variables, by the Board's mechanism (filters.tsx): type, several at once, and the
 * importance bands. Scope stays a single choice, sent to the server.
 */
export const MEMORY_FILTERS: readonly FilterVariable<MemoryEntry>[] = [TYPE_FILTER, IMPORTANCE_FILTER];

/** The server sorts the whole list (DASH-D1-021); the page keeps the order the answers come in. */
const SERVER_SORTED = (): number => 0;
const sortBy = (value: string, label: string, asc: string, desc: string): SortOption<MemoryEntry> => ({ value, label, asc, desc, defaultDir: "desc", compare: SERVER_SORTED });
const DATE_SORTS = { asc: "Oldest first", desc: "Newest first" };

/**
 * Memory's sorts (DASH-D1-021), as `?sort=updated&dir=asc`: Date created (the default, newest
 * first), Last updated, and Importance, the brain's own order. They are sent to the server, which
 * sorts the whole list (`sort=` and `dir=` of /api/memory) before it pages it.
 */
export const MEMORY_SORTS: readonly SortOption<MemoryEntry>[] = [
  sortBy("created", "Date created", DATE_SORTS.asc, DATE_SORTS.desc),
  sortBy("updated", "Last updated", DATE_SORTS.asc, DATE_SORTS.desc),
  sortBy("importance", "Importance", "Least first", "Most first"),
];
/** The Archived view's sorts (DASH-D1-027): the date archived first and by default, then Memory's own. */
export const ARCHIVED_SORTS: readonly SortOption<MemoryEntry>[] = [sortBy("archived", "Date archived", DATE_SORTS.asc, DATE_SORTS.desc), ...MEMORY_SORTS];

/**
 * The `sort=` and `dir=` a list sends: the URL's sort for this view, each left out when it is the
 * view's default (the server's own: the first sort, newest first), so the default list's path is
 * the one it always was.
 */
export function memorySort(query: URLSearchParams, archived: boolean): { sort: string; dir: string } {
  const options = archived ? ARCHIVED_SORTS : MEMORY_SORTS;
  const { option, dir } = sortState(query, options);
  return { sort: option === options[0] ? "" : option.value, dir: dir === option.defaultDir ? "" : dir };
}

const monoSmall: React.CSSProperties = { fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)" };

/**
 * /api/memory for a filter and page; `scope=` is left out for every scope (the server's default).
 * `archived` asks for the retired entries (`archived=1`); `sort` and `dir` (memorySort) order the
 * whole list on the server, and are left out when empty.
 */
export function memoryListPath(q: string, scope: string, type: string, offset: number, limit: number = PAGE_SIZE, archived = false, sort = "", dir = ""): string {
  const params = new URLSearchParams();
  if (archived) params.set("archived", "1");
  if (q) params.set("q", q);
  if (scope && scope !== ALL_SCOPES) params.set("scope", scope);
  if (type) params.set("type", type);
  if (sort) params.set("sort", sort);
  if (dir) params.set("dir", dir);
  params.set("limit", String(limit));
  params.set("offset", String(offset));
  return "/api/memory?" + params.toString();
}

function firstLine(text: string): string {
  return text.split("\n").find((l) => l.trim()) ?? "";
}

interface Pages {
  /** The filter these pages belong to. */
  key: string;
  entries: MemoryEntry[];
  total: number;
  error: ApiError | null;
  loading: boolean;
}

/**
 * The entries of a filter. The API takes one `type=`, so one type or none is paged by the server
 * (PAGE_SIZE at a time, more appended on request). Several types or an importance band are filtered
 * here instead: every entry of the search and scope (the one type, when there is one) is read in
 * whole answers, the chips are applied, and Load more shows the next PAGE_SIZE of what is left.
 * An answer for a filter since left is dropped.
 *
 * How many rows are shown is kept with the history entry (`memoryRows`), so a return to this list
 * (Back from another screen, a reload) loads that many again before its scroll is put back.
 * `reload()` reads the list again as far down as it is shown (after an archive or a restore).
 */
function useMemoryPages(q: string, scope: string, query: URLSearchParams, archived: boolean) {
  const types = chosenValues(query, TYPE_FILTER);
  const bands = chosenValues(query, IMPORTANCE_FILTER);
  const here = types.length > 1 || bands.length > 0;
  const type = types.length === 1 ? (types[0] as string) : "";
  const chips = "type=" + types.join(",") + "&imp=" + bands.join(",");
  const { sort, dir } = memorySort(query, archived);
  const key = memoryListPath(q, scope, type, 0, PAGE_SIZE, archived, sort, dir) + (here ? " " + chips : "");
  const [pages, setPages] = React.useState<Pages | null>(null);
  const [visible, setVisible] = React.useState(PAGE_SIZE);
  const current = React.useRef(key);
  current.current = key;
  const saved = entryValue<{ key: string; rows: number }>(ROWS_VALUE);
  const savedRows = saved && saved.key === key && saved.rows > PAGE_SIZE ? saved.rows : PAGE_SIZE;

  const load = React.useCallback((offset: number, rows?: number) => {
    const forKey = key;
    // the first page of a list this entry showed further down is that many rows at once
    const limit = rows ?? (offset === 0 ? savedRows : PAGE_SIZE);
    setPages((p) => (p && p.key === forKey ? { ...p, loading: true } : { key: forKey, entries: [], total: 0, error: null, loading: true }));
    const fetched: Promise<MemoryList> = here
      ? (async () => {
        const all: MemoryEntry[] = [];
        for (;;) {
          const res = await apiGet<MemoryList>(memoryListPath(q, scope, type, all.length, ALL_ROWS, archived, sort, dir));
          all.push(...res.entries);
          if (res.entries.length === 0 || all.length >= res.total) break;
        }
        const kept = applyFilters(all, MEMORY_FILTERS, new URLSearchParams(chips));
        return { entries: kept, total: kept.length };
      })()
      : apiGet<MemoryList>(memoryListPath(q, scope, type, offset, limit, archived, sort, dir));
    fetched.then(
      (res) => {
        if (current.current !== forKey) return;
        setPages((p) => ({ key: forKey, entries: offset === 0 || !p || p.key !== forKey ? res.entries : [...p.entries, ...res.entries], total: res.total, error: null, loading: false }));
      },
      (err: unknown) => {
        if (current.current !== forKey) return;
        setPages((p) => ({ ...(p && p.key === forKey ? p : { key: forKey, entries: [], total: 0 }), error: err instanceof ApiError ? err : new ApiError(0, String(err)), loading: false }));
      },
    );
    // savedRows is left out on purpose: it is read for the list's first load, and the save of a new
    // count (after Load more) must not reload the list
  }, [key, q, scope, type, here, chips, archived, sort, dir]);

  React.useEffect(() => { setVisible(savedRows); load(0); }, [load]);
  const mine = pages && pages.key === key ? pages : null;
  const loaded = mine !== null && !(mine.loading && mine.entries.length === 0 && mine.error === null);
  const entries = mine ? (here ? mine.entries.slice(0, visible) : mine.entries) : [];
  const loadMore = () => (here ? setVisible((v) => v + PAGE_SIZE) : load(mine?.entries.length ?? 0));
  const shown = entries.length;
  const reload = () => load(0, Math.max(PAGE_SIZE, shown));
  React.useEffect(() => {
    if (!loaded || shown === 0) return;
    const now = entryValue<{ key: string; rows: number }>(ROWS_VALUE);
    if (!now || now.key !== key || now.rows !== shown) setEntryValue(ROWS_VALUE, { key, rows: shown });
  }, [key, shown, loaded]);
  return { pages: mine, entries, loaded, loadMore, reload };
}

function MemoryRow({ m, chosen, onOpen, byUpdated }: { m: MemoryEntry; chosen: boolean; onOpen: (id: number) => void; byUpdated: boolean }) {
  return (
    <button data-testid={"memory-row-" + m.id} data-focus="inset" onClick={() => onOpen(m.id)}
      style={{ all: "unset", boxSizing: "border-box", width: "100%", display: "flex", flexDirection: "column", gap: 6, padding: "12px 20px", cursor: "pointer", borderLeft: "3px solid " + (chosen ? "var(--accent)" : "transparent"), background: chosen ? "var(--surface-hover)" : "transparent", borderTop: "1px solid var(--border-hair)" }}>
      <span style={{ display: "flex", gap: 8, alignItems: "center" }}>
        <span style={monoSmall}>{"#" + m.id}</span>
        <Badge>{m.type}</Badge>
        <span style={monoSmall} title="Importance">{"imp " + m.importance}</span>
        <span style={{ ...monoSmall, marginLeft: "auto" }}>{m.scope}</span>
      </span>
      <span style={{ fontSize: 13, color: "var(--text-body)", display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical", overflow: "hidden", overflowWrap: "anywhere" }}>{m.content}</span>
      <span style={{ display: "flex", gap: 10, flexWrap: "wrap", ...monoSmall }}>
        <span>{m.created_at.slice(0, 10)}</span>
        {byUpdated && <span data-testid={"updated-" + m.id}>{"updated " + (m.updated_at ? m.updated_at.slice(0, 10) : "—")}</span>}
        {m.ticket_ids.length > 0 && <span>{m.ticket_ids.join(" · ")}</span>}
      </span>
      {m.retired_reason !== undefined && (
        <span data-testid={"retired-" + m.id} style={{ ...monoSmall, color: "var(--text-muted)", overflowWrap: "anywhere" }}>{retiredLine(m)}</span>
      )}
    </button>
  );
}

/** `Archived 2026-10-17 · <reason>`, for an entry of the Archived view or an archived detail. */
function retiredLine(m: MemoryEntry): string {
  return "Archived " + (m.retired_at ?? "—") + " · " + (m.retired_reason ?? "no reason recorded");
}

/**
 * The Archive or Restore confirmation: a plain line, an optional Reason, then the action and Cancel.
 * `run` gets the reason as typed; the dialog stays open, its buttons off, until `run` settles.
 */
function ReasonDialog({ open, title, line, action, danger, onClose, run }: {
  open: boolean; title: string; line: string; action: string; danger?: boolean; onClose: () => void; run: (reason: string) => Promise<void>;
}) {
  const [reason, setReason] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  React.useEffect(() => { if (open) setReason(""); }, [open]);
  const go = async () => {
    setBusy(true);
    try {
      await run(reason);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog open={open} title={title} onClose={busy ? undefined : onClose}
      footer={<><Button size="sm" variant="ghost" disabled={busy} onClick={onClose}>Cancel</Button><Button size="sm" variant={danger ? "danger" : "primary"} disabled={busy} onClick={() => void go()}>{action}</Button></>}>
      <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <span>{line}</span>
        <Input label="Reason" aria-label="Reason" placeholder="optional" value={reason} disabled={busy} onChange={(e) => setReason(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && !busy) void go(); }} />
      </div>
    </Dialog>
  );
}

/**
 * The detail's archive actions: Archive on an active entry, Restore on an archived one, and on a
 * superseded entry neither, with the entry that replaced it named instead, and what that one offers:
 * archive when it is active, restore when it is archived itself (DASH-D1-012 F2).
 */
function EntryActions({ data, onArchive, onRestore }: { data: MemoryDetail; onArchive: (id: number, reason: string) => Promise<void>; onRestore: (id: number, reason: string) => Promise<void> }) {
  const [asking, setAsking] = React.useState(false);
  const e = data.entry;
  const close = () => setAsking(false);
  if (e.superseded_by) {
    // the newest entry of the chain is the current truth; an older successor is superseded itself
    const newest = data.successors.at(-1);
    const head = newest?.id ?? e.superseded_by;
    const offer = newest && !newest.is_active ? "restore" : "archive";
    return <span data-testid="replaced-by" style={{ ...monoSmall, fontSize: 12 }}>{"Replaced by #" + head + ": " + offer + " that one instead"}</span>;
  }
  if (e.is_active) {
    return (
      <>
        <div><Button size="sm" variant="secondary" icon={<Icon icon={Archive} />} style={{ color: "var(--danger)", borderColor: "var(--danger)" }} onClick={() => setAsking(true)}>Archive</Button></div>
        <ReasonDialog open={asking} title={"Archive memory #" + e.id + "?"} line={ARCHIVE_LINE} action="Archive" danger onClose={close}
          run={async (reason) => { await onArchive(e.id, reason); close(); }} />
      </>
    );
  }
  return (
    <>
      <div><Button size="sm" variant="secondary" icon={<Icon icon={ArchiveRestore} />} onClick={() => setAsking(true)}>Restore</Button></div>
      <ReasonDialog open={asking} title={"Restore memory #" + e.id + "?"} line={RESTORE_LINE} action="Restore" onClose={close}
        run={async (reason) => { await onRestore(e.id, reason); close(); }} />
    </>
  );
}

function ChainRows({ label, entries, onOpen }: { label: string; entries: MemoryEntryFull[]; onOpen: (id: number) => void }) {
  if (entries.length === 0) return null;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
      <span style={kitMono}>{label}</span>
      {entries.map((e) => (
        <button key={e.id} data-testid={"chain-" + e.id} onClick={() => onOpen(e.id)}
          style={{ all: "unset", cursor: "pointer", display: "flex", gap: 10, alignItems: "baseline", padding: "4px 0", fontSize: 13, color: "var(--text-muted)" }}>
          <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--lavender)", flex: "none" }}>{"#" + e.id}</span>
          <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{firstLine(e.content)}</span>
        </button>
      ))}
    </div>
  );
}

function MemoryDetailCard({ id, onOpen, onArchive, onRestore }: {
  id: string; onOpen: (id: number) => void; onArchive: (id: number, reason: string) => Promise<void>; onRestore: (id: number, reason: string) => Promise<void>;
}) {
  const { data, error } = useGet<MemoryDetail>("/api/memory/" + encodeURIComponent(id));
  if (error) return <ErrorNote what={"memory #" + id} error={error} />;
  if (!data) return <DashedNote testId="loading">{"Loading #" + id + "…"}</DashedNote>;
  const e = data.entry;
  // memory_db.row_to_dict sets has_embedding only when a blob is stored; without one the key is absent.
  const yesNo = e.has_embedding ? "yes" : "no";
  const state = e.is_active ? <Badge tone="ok" dot>Active</Badge> : e.superseded_by ? <Badge tone="warn" dot>Superseded</Badge> : <Badge tone="neutral" dot>Archived</Badge>;
  return (
    <Card data-testid="memory-detail" label={"#" + e.id + " · " + e.type} labelRight={state}>
      <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <div data-testid="memory-content" style={{ fontSize: 13.5, color: "var(--text-body)", whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{e.content}</div>
        {!e.is_active && !e.superseded_by && <span data-testid="retired-detail" style={{ ...monoSmall, fontSize: 12, color: "var(--text-muted)" }}>{retiredLine(e)}</span>}
        <EntryActions data={data} onArchive={onArchive} onRestore={onRestore} />
        <SpecTable rows={[
          { label: "Type", value: e.type },
          { label: "Importance", value: e.importance },
          { label: "Scope", value: e.scope },
          { label: "Source", value: e.source ?? "—" },
          { label: "Created", value: e.created_at },
          { label: "Updated", value: e.updated_at ?? "—" },
          { label: "Expires", value: e.expires_at ?? "—" },
          { label: "Embedding", value: yesNo },
        ]} />
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <span style={kitMono}>Tags</span>
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            {e.tags.length ? e.tags.map((t, i) => <Tag key={i}>{String(t)}</Tag>) : <span style={monoSmall}>—</span>}
          </div>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <span style={kitMono}>Tickets</span>
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            {e.ticket_ids.length ? e.ticket_ids.map((t) => <Tag key={t}>{t}</Tag>) : <span style={monoSmall}>—</span>}
          </div>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <span style={kitMono}>Tree</span>
          {data.tree_paths.length
            ? data.tree_paths.map((p) => <span key={p} style={{ fontFamily: "var(--font-mono)", fontSize: 12.5, color: "var(--text-bright)" }}>{p}</span>)
            : <span style={{ ...kitMono, color: "var(--text-faint)" }}>Unfiled</span>}
        </div>
        {(data.predecessors.length > 0 || data.successors.length > 0) && (
          <div data-testid="memory-chain" style={{ display: "flex", flexDirection: "column", gap: 10, borderTop: "1px solid var(--border-hair)", paddingTop: 12 }}>
            <ChainRows label="Supersedes" entries={data.predecessors} onOpen={onOpen} />
            <ChainRows label="Superseded by" entries={data.successors} onOpen={onOpen} />
          </div>
        )}
      </div>
    </Card>
  );
}

/**
 * Workspace › Memory: the active entries, or the archived ones (`?view=archived`), with search,
 * scope, type and importance filters, a sort over the whole list, and one entry's detail and chain.
 * The view is the URL (`?view=&q=&scope=&type=&imp=&sort=&dir=&id=`, memory #381); opening an
 * entry is a history step, so Back clears the selection. The one write is archive and restore (DASH-D1-012): the brain's retire and
 * restore, through POST /api/memory/:id/retire and /restore. A toast after an archive has Undo.
 */
export function MemoryScreen() {
  const query = useSearchParams();
  const q = query.get("q") ?? "";
  const scope = query.get("scope") ?? ALL_SCOPES;
  const id = query.get("id");
  const archived = query.get("view") === ARCHIVED_VIEW;
  const [text, setText] = React.useState(q);
  const toast = useToast();
  // bumped after a write, so the open detail is read again
  const [written, setWritten] = React.useState(0);
  const projects = usePoll<Project[]>("/api/projects").data ?? [];

  // The box keeps its text as typed (a trailing space included); only the value sent is trimmed.
  // A ?q= that no longer matches the box (back, a link) replaces it.
  React.useEffect(() => { setText((t) => (t.trim() === q ? t : q)); }, [q]);
  React.useEffect(() => {
    if (text.trim() === q) return undefined;
    const timer = setTimeout(() => setQuery({ q: text.trim() }), SEARCH_DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [text, q]);

  // Opening an entry first writes a search still waiting on its debounce, so the list entry Back
  // returns to has it.
  // A list row swaps an open entry; a chain row, followed from inside the entry, is a step of its own.
  const openEntry = (entry: number, follow = false) => {
    if (text.trim() !== q) setQuery({ q: text.trim() });
    openItem("id", String(entry), { follow });
  };
  const followEntry = (entry: number) => openEntry(entry, true);
  const { pages, entries, loaded, loadMore, reload } = useMemoryPages(q, scope, query, archived);
  const reloadRef = React.useRef(reload);
  reloadRef.current = reload;

  // An answer refused (a 409: archived or restored meanwhile, elsewhere) is a danger toast, and the
  // list and detail are read again either way, so they show what the brain now holds.
  const write = async (action: "retire" | "restore", entry: number, reason: string): Promise<boolean> => {
    const why = reason.trim();
    try {
      await apiPost<MemoryWritten>("/api/memory/" + entry + "/" + action, why ? { reason: why } : {});
      return true;
    } catch (err) {
      toast(err instanceof Error ? err.message : String(err), "danger");
      return false;
    } finally {
      setWritten((n) => n + 1);
      reloadRef.current();
    }
  };
  const restore = async (entry: number, reason: string) => {
    if (await write("restore", entry, reason)) toast("#" + entry + " restored");
  };
  const archive = async (entry: number, reason: string) => {
    if (await write("retire", entry, reason)) toast("#" + entry + " archived", "ok", { label: "Undo", onAction: () => void restore(entry, "") });
  };
  const list = useScrollMemory<HTMLDivElement>("memory", loaded);
  const sorts = archived ? ARCHIVED_SORTS : MEMORY_SORTS;
  const byUpdated = sortState(query, sorts).option.value === "updated";
  const scopes = [{ value: ALL_SCOPES, label: "All scopes" }, { value: "global", label: "global" }, ...projects.map((p) => ({ value: p.name, label: p.name }))];
  if (!scopes.some((s) => s.value === scope)) scopes.push({ value: scope, label: scope });
  return (
    <>
      <TopBar crumbs={["simplex_mind", "Memory", ...(id ? ["#" + id] : [])]} />
      <div style={{ padding: "14px 20px", display: "flex", gap: 14, alignItems: "flex-end", flexWrap: "wrap", borderBottom: "1px solid var(--border-soft)" }}>
        <div style={{ width: 280 }}><Input label="Search" aria-label="Search" placeholder="dashboard, recall…" value={text} onChange={(e) => setText(e.target.value)} /></div>
        <div style={{ width: 200 }}><Select label="Scope" aria-label="Scope" value={scope} onChange={(e) => setQuery({ scope: e.target.value === ALL_SCOPES ? null : e.target.value })} options={scopes} /></div>
        <FilterRow variables={MEMORY_FILTERS} query={query} />
        <SortControls options={sorts} query={query} />
        <Tabs value={archived ? ARCHIVED_VIEW : "active"} onChange={(v) => setQuery({ view: v === ARCHIVED_VIEW ? ARCHIVED_VIEW : null })} tabs={[
          { value: "active", label: "Active" },
          { value: ARCHIVED_VIEW, label: "Archived" },
        ]} />
      </div>
      <div style={{ flex: 1, minHeight: 0, display: "grid", gridTemplateColumns: "380px minmax(0,1fr)" }}>
        <div ref={list} data-testid="memory-list" style={{ overflow: "auto", borderRight: "1px solid var(--border-soft)" }}>
          <div style={{ ...kitMono, padding: "12px 20px" }}>{(pages && loaded ? pages.total + " " : "") + (archived ? "archived " : "") + (pages && loaded && pages.total === 1 ? "entry" : "entries")}</div>
          <div style={{ padding: "0 20px" }}>
            <ListState what="memories" data={loaded ? pages : null} error={pages?.error ?? null} empty={(archived ? "No archived memories" : "No memories") + (q ? " match" : "")} count={entries.length} />
          </div>
          {entries.map((m) => <MemoryRow key={m.id} m={m} chosen={id === String(m.id)} onOpen={openEntry} byUpdated={byUpdated} />)}
          {pages && entries.length < pages.total && (
            <div style={{ padding: "12px 20px" }}>
              <Button size="sm" variant="secondary" disabled={pages.loading} onClick={loadMore}>{pages.loading ? "Loading…" : "Load more"}</Button>
            </div>
          )}
        </div>
        <div style={{ overflow: "auto", padding: 24, backgroundImage: "var(--bg-dots)", backgroundSize: "var(--bg-dots-size)" }}>
          {id ? <MemoryDetailCard key={id + ":" + written} id={id} onOpen={followEntry} onArchive={archive} onRestore={restore} /> : <DashedNote testId="no-selection">Select an entry</DashedNote>}
        </div>
      </div>
    </>
  );
}
