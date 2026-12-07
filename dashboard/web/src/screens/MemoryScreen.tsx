import * as React from "react";
import { Archive, ArchiveRestore, Plus } from "lucide-react";
import { ApiError, apiDelete, apiGet, apiPost, usePoll } from "../api";
import type { CandidateApproved, MemoryCorrected, MemoryDetail, MemoryEntry, MemoryEntryFull, MemoryList, MemoryReview, MemoryWritten, Project } from "../api/types";
import { Badge } from "../components/core/Badge";
import { Button } from "../components/core/Button";
import { Card } from "../components/core/Card";
import { Tag } from "../components/core/Tag";
import { SpecTable } from "../components/data/SpecTable";
import { Input } from "../components/forms/Input";
import { Select } from "../components/forms/Select";
import { Icon } from "../components/Icon";
import { Tabs } from "../components/navigation/Tabs";
import { BRAIN_PROJECT } from "../notes/model";
import { closeItem, entryValue, openItem, setEntryValue, setQuery, useScrollMemory, useSearchParams } from "../router";
import { TopBar } from "../shell/TopBar";
import { kitMono } from "../shell/kit";
import { useToast } from "../shell/toast";
import { applyFilters, chosenValues, FilterRow, useOnClearAll, valueCounts, type FilterVariable } from "./filters";
import { NewMemoryDialog, ReasonDialog } from "./memoryDialogs";
import { archiveLine, band, IMPORTANCE_BANDS, MEMORY_TYPES, restoreLine, YOU_SCOPE } from "./memoryModel";
import {
  CANDIDATE_PREFIX, CandidateCard, FixEditor, itemKey, MemoryReviewActions, REVIEW_PREFIX, REVIEW_SORTS, REVIEW_VIEW, ReviewBox, reviewFilters,
  ReviewRow, reviewRows, WRONG_REASON,
} from "./memoryReview";
import { sortState, SortControls, type SortOption } from "./sort";
import { DashedNote, ErrorNote, ListState } from "./states";
import { useGet } from "./useGet";

export { archiveLine, IMPORTANCE_BANDS, MEMORY_TYPES, restoreLine } from "./memoryModel";
export const PAGE_SIZE = 50;
/** `limit=0`: as many rows as one /api/memory answer carries (the server's LIMIT_MAX, 2000). */
const ALL_ROWS = 0;
/** The entry value (router setEntryValue) holding how many rows of which list were shown. */
const ROWS_VALUE = "memoryRows";
export const SEARCH_DEBOUNCE_MS = 300;
const ALL_SCOPES = "*";
/** The scope name before SIMP-D1-180: an old `?scope=global` lists simplex_mind (the server reads it so), and New memory then starts there. */
const OLD_GLOBAL = "global";
/**
 * `?view=archived` shows the retired entries (DASH-D1-012), `?view=review` Needs review (DASH-D1-034);
 * no `view` is All entries, the active ones.
 */
const ARCHIVED_VIEW = "archived";
/** Needs review's list is read again this often, like every live list (CLAUDE.md.ref). */
const REVIEW_POLL_MS = 5000;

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
/** A row's scope, at the end of its head line: cut with an ellipsis, so a long project name never widens the list. */
export const scopeEnd: React.CSSProperties = { marginLeft: "auto", minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" };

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

function MemoryRow({ m, chosen, onOpen, byUpdated }: { m: MemoryEntry; chosen: boolean; onOpen: (id: string) => void; byUpdated: boolean }) {
  return (
    <button data-testid={"memory-row-" + m.id} data-focus="inset" onClick={() => onOpen(m.id)}
      style={{ all: "unset", boxSizing: "border-box", width: "100%", display: "flex", flexDirection: "column", gap: 6, padding: "12px 20px", cursor: "pointer", borderLeft: "3px solid " + (chosen ? "var(--accent)" : "transparent"), background: chosen ? "var(--surface-hover)" : "transparent", borderTop: "1px solid var(--border-hair)" }}>
      <span style={{ display: "flex", gap: 8, alignItems: "center" }}>
        <span style={monoSmall}>{m.id}</span>
        <Badge>{m.type}</Badge>
        {m.needs_review === true && <Badge tone="warn" dot data-testid={"review-badge-" + m.id}>Review</Badge>}
        <span style={{ ...monoSmall, whiteSpace: "nowrap" }} title="Importance">{"imp " + m.importance}</span>
        <span style={{ ...monoSmall, ...scopeEnd }} title={m.scope}>{m.scope}</span>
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
 * The detail's archive actions: Archive on an active entry, Restore on an archived one, and on a
 * superseded entry neither, with the entry that replaced it named instead, and what that one offers:
 * archive when it is active, restore when it is archived itself (DASH-D1-012 F2).
 */
function EntryActions({ data, onArchive, onRestore }: { data: MemoryDetail; onArchive: (id: string, reason: string) => Promise<void>; onRestore: (id: string, reason: string) => Promise<void> }) {
  const [asking, setAsking] = React.useState(false);
  const e = data.entry;
  const close = () => setAsking(false);
  if (e.superseded_by) {
    // the newest entry of the chain is the current truth; an older successor is superseded itself
    const newest = data.successors.at(-1);
    const head = newest?.id ?? e.superseded_by;
    const offer = newest && !newest.is_active ? "restore" : "archive";
    return <span data-testid="replaced-by" style={{ ...monoSmall, fontSize: 12 }}>{"Replaced by " + head + ": " + offer + " that one instead"}</span>;
  }
  if (e.is_active) {
    return (
      <>
        <div><Button size="sm" variant="secondary" icon={<Icon icon={Archive} />} style={{ color: "var(--danger)", borderColor: "var(--danger)" }} onClick={() => setAsking(true)}>Archive</Button></div>
        <ReasonDialog open={asking} title={"Archive memory " + e.id + "?"} line={archiveLine(e)} action="Archive" danger onClose={close}
          run={async (reason) => { await onArchive(e.id, reason); close(); }} />
      </>
    );
  }
  return (
    <>
      <div><Button size="sm" variant="secondary" icon={<Icon icon={ArchiveRestore} />} onClick={() => setAsking(true)}>Restore</Button></div>
      <ReasonDialog open={asking} title={"Restore memory " + e.id + "?"} line={restoreLine(e)} action="Restore" onClose={close}
        run={async (reason) => { await onRestore(e.id, reason); close(); }} />
    </>
  );
}

function ChainRows({ label, entries, onOpen }: { label: string; entries: MemoryEntryFull[]; onOpen: (id: string) => void }) {
  if (entries.length === 0) return null;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
      <span style={kitMono}>{label}</span>
      {entries.map((e) => (
        <button key={e.id} data-testid={"chain-" + e.id} onClick={() => onOpen(e.id)}
          style={{ all: "unset", cursor: "pointer", display: "flex", gap: 10, alignItems: "baseline", padding: "4px 0", fontSize: 13, color: "var(--text-muted)" }}>
          <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--lavender)", flex: "none" }}>{e.id}</span>
          <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{firstLine(e.content)}</span>
        </button>
      ))}
    </div>
  );
}

/**
 * One entry's detail. An entry Needs review lists (needs_review) opens with the hand-off's dashed box:
 * Correct (`onCorrect`), Fix it (the inline editor; `onFix` answers the brain's refusal or null) and
 * Wrong (Archive with its reason dialog, WRONG_REASON when none is given).
 */
function MemoryDetailCard({ id, onOpen, onArchive, onRestore, onCorrect, onFix, onResolved }: {
  id: string; onOpen: (id: string) => void; onArchive: (id: string, reason: string) => Promise<void>; onRestore: (id: string, reason: string) => Promise<void>;
  onCorrect: (id: string) => Promise<void>; onFix: (id: string, text: string) => Promise<string | null>;
  /** The URL named the entry another way than its stored id (an old `#471`, another letter case): the stored id. */
  onResolved: (stored: string) => void;
}) {
  const { data, error } = useGet<MemoryDetail>("/api/memory/" + encodeURIComponent(id));
  const stored = data?.entry.id;
  React.useEffect(() => { if (stored && stored !== id) onResolved(stored); }, [stored, id, onResolved]);
  const [editing, setEditing] = React.useState(false);
  const [wrong, setWrong] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  if (error) return <ErrorNote what={"memory " + id} error={error} />;
  if (!data) return <DashedNote testId="loading">{"Loading " + id + "…"}</DashedNote>;
  const e = data.entry;
  // memory_db.row_to_dict sets has_embedding only when a blob is stored; without one the key is absent.
  const yesNo = e.has_embedding ? "yes" : "no";
  const state = e.is_active ? <Badge tone="ok" dot>Active</Badge> : e.superseded_by ? <Badge tone="warn" dot>Superseded</Badge> : <Badge tone="neutral" dot>Archived</Badge>;
  return (
    <Card data-testid="memory-detail" label={e.id + " · " + e.type} labelRight={state}>
      <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        {e.needs_review === true && !editing && (
          <ReviewBox sessionId={e.session_id} entry={e}>
            <MemoryReviewActions busy={busy} onFix={() => setEditing(true)} onWrong={() => setWrong(true)}
              onCorrect={() => { setBusy(true); void onCorrect(e.id).finally(() => setBusy(false)); }} />
          </ReviewBox>
        )}
        <ReasonDialog open={wrong} title={"Archive memory " + e.id + "?"} line={archiveLine(e)} action="Archive" danger onClose={() => setWrong(false)}
          run={async (reason) => { await onArchive(e.id, reason.trim() || WRONG_REASON); setWrong(false); }} />
        {editing
          ? <FixEditor content={e.content} onCancel={() => setEditing(false)} save={(text) => onFix(e.id, text)} />
          : <div data-testid="memory-content" style={{ fontSize: 13.5, color: "var(--text-body)", whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{e.content}</div>}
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
 * Workspace › Memory: All entries (the active ones), Needs review (`?view=review`, DASH-D1-034) or the
 * archived ones (`?view=archived`), with search, scope, type and importance filters, a sort over the
 * whole list, and one entry's detail and chain. The view is the URL
 * (`?view=&q=&scope=&type=&imp=&sort=&dir=&id=`, Needs review's chips and sort under `r.`, memory
 * #381); opening an entry is a history step, so Back clears the selection.
 *
 * The writes, each through the brain (CLAUDE.md.ref rule 1): archive and restore (DASH-D1-012, the
 * brain's retire and restore; a toast after an archive has Undo); Correct, which only adds the id to
 * the dashboard's reviewed list (Undo takes it out); Fix it, the brain's supersede; New memory; and a
 * distiller candidate's Approve or Reject, the distiller's own resolve.
 */
export function MemoryScreen() {
  const query = useSearchParams();
  const q = query.get("q") ?? "";
  const scope = query.get("scope") ?? ALL_SCOPES;
  const id = query.get("id");
  const view = query.get("view");
  const archived = view === ARCHIVED_VIEW;
  const reviewing = view === REVIEW_VIEW;
  const [text, setText] = React.useState(q);
  useOnClearAll("q", () => setText(""));   // Clear all wins over a search still waiting in its debounce
  const [writing, setWriting] = React.useState(false);
  const toast = useToast();
  // bumped after a write, so the open detail is read again
  const [written, setWritten] = React.useState(0);
  const projects = usePoll<Project[]>("/api/projects").data ?? [];
  const review = usePoll<MemoryReview>("/api/memory/review", REVIEW_POLL_MS);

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
  const openEntry = (entry: string, follow = false) => {
    if (text.trim() !== q) setQuery({ q: text.trim() });
    openItem("id", entry, { follow });
  };
  const followEntry = (entry: string) => openEntry(entry, true);
  // an old `?id=%23471` (or another letter case) becomes the stored id in this same history entry, so
  // the crumb names it and its row is highlighted as for a link with the text id
  const resolved = React.useCallback((stored: string) => setQuery({ id: stored }), []);
  const { pages, entries, loaded, loadMore, reload } = useMemoryPages(q, scope, query, archived);
  const reloadRef = React.useRef(reload);
  reloadRef.current = reload;
  const refreshReview = review.refresh;
  // after any write: the open detail, the list and Needs review are read again
  const reread = () => {
    setWritten((n) => n + 1);
    reloadRef.current();
    refreshReview();
  };
  const failed = (err: unknown) => toast(err instanceof Error ? err.message : String(err), "danger");

  // An answer refused (a 409: archived or restored meanwhile, elsewhere) is a danger toast, and the
  // list and detail are read again either way, so they show what the brain now holds.
  const write = async (action: "retire" | "restore", entry: string, reason: string): Promise<boolean> => {
    const why = reason.trim();
    try {
      await apiPost<MemoryWritten>("/api/memory/" + encodeURIComponent(entry) + "/" + action, why ? { reason: why } : {});
      return true;
    } catch (err) {
      failed(err);
      return false;
    } finally {
      reread();
    }
  };
  const restore = async (entry: string, reason: string) => {
    if (await write("restore", entry, reason)) toast(entry + " restored");
  };
  const archive = async (entry: string, reason: string) => {
    if (await write("retire", entry, reason)) toast(entry + " archived", "ok", { label: "Undo", onAction: () => void restore(entry, "") });
  };
  // Correct and its Undo: the id into and out of the dashboard's reviewed list
  const unmark = async (entry: string) => {
    try {
      await apiDelete("/api/memory/" + encodeURIComponent(entry) + "/reviewed");
      toast(entry + " back in Needs review");
    } catch (err) {
      failed(err);
    } finally {
      reread();
    }
  };
  const correct = async (entry: string) => {
    try {
      await apiPost("/api/memory/" + encodeURIComponent(entry) + "/reviewed", {});
      toast(entry + " marked correct", "ok", { label: "Undo", onAction: () => void unmark(entry) });
    } catch (err) {
      failed(err);
    } finally {
      reread();
    }
  };
  // Fix it: the brain's refusal (409) stays in the editor; a correction opens the entry that replaced it
  const fix = async (entry: string, content: string): Promise<string | null> => {
    try {
      const res = await apiPost<MemoryCorrected>("/api/memory/" + encodeURIComponent(entry) + "/correct", { content });
      toast(entry + " corrected: now " + res.entry.id);
      setQuery({ id: res.entry.id });
      reread();
      return null;
    } catch (err) {
      return err instanceof Error ? err.message : String(err);
    }
  };
  const approve = async (cid: string) => {
    try {
      const res = await apiPost<CandidateApproved>("/api/memory/candidates/" + encodeURIComponent(cid) + "/approve", {});
      toast("Candidate " + cid + " approved" + (res.memory_id ? " as " + res.memory_id : ""));
      if (res.memory_id) setQuery({ id: res.memory_id });
      else closeItem("id");
    } catch (err) {
      failed(err);
    } finally {
      reread();
    }
  };
  const reject = async (cid: string) => {
    try {
      await apiPost("/api/memory/candidates/" + encodeURIComponent(cid) + "/reject", {});
      toast("Candidate " + cid + " rejected");
      closeItem("id");
    } catch (err) {
      failed(err);
    } finally {
      reread();
    }
  };
  const wroteEntry = (entry: MemoryEntryFull) => {
    setWriting(false);
    toast(entry.id + " written to memory");
    openEntry(entry.id);
    reread();
  };

  const list = useScrollMemory<HTMLDivElement>("memory", loaded && !reviewing);
  const reviewList = useScrollMemory<HTMLDivElement>("memory-review", review.data !== null && reviewing);
  const sorts = archived ? ARCHIVED_SORTS : MEMORY_SORTS;
  const byUpdated = sortState(query, sorts).option.value === "updated";
  const projectNames = projects.map((p) => p.name);
  // the brain's scopes (SIMP-D1-180): you, the user's own rules, then every project, simplex_mind first
  const scopes = [{ value: ALL_SCOPES, label: "All scopes" }, { value: YOU_SCOPE, label: YOU_SCOPE }, ...projectNames.map((n) => ({ value: n, label: n }))];
  if (!scopes.some((s) => s.value === scope)) scopes.push({ value: scope, label: scope });
  const writeScopes = [YOU_SCOPE, ...projectNames.filter((n) => n !== YOU_SCOPE)];
  const items = review.data?.items ?? [];
  const now = new Date();
  const variables = reviewFilters(items, query, now);
  const rows = reviewRows(items, query, variables);
  const counts = Object.fromEntries(variables.map((v) => [v.key, valueCounts(items, v)]));
  const candidate = id && id.startsWith(CANDIDATE_PREFIX) ? id.slice(CANDIDATE_PREFIX.length) : null;
  const pendingCandidate = candidate === null ? null : items.find((i) => i.kind === "candidate" && String(i.id) === candidate) ?? null;
  const tab = archived ? ARCHIVED_VIEW : reviewing ? REVIEW_VIEW : "all";
  return (
    <>
      <TopBar crumbs={["simplex_mind", "Memory", ...(id ? [candidate !== null ? "candidate " + candidate : id] : [])]}
        actions={<Button size="sm" icon={<Icon icon={Plus} />} onClick={() => setWriting(true)}>New memory</Button>} />
      <div style={{ padding: "14px 20px", display: "flex", gap: 14, alignItems: "flex-end", flexWrap: "wrap", borderBottom: "1px solid var(--border-soft)" }}>
        <div style={{ width: 280 }}><Input label="Search" aria-label="Search" placeholder="dashboard, recall…" value={text} onChange={(e) => setText(e.target.value)} /></div>
        {!reviewing && <div style={{ width: 200 }}><Select label="Scope" aria-label="Scope" value={scope} onChange={(e) => setQuery({ scope: e.target.value === ALL_SCOPES ? null : e.target.value })} options={scopes} /></div>}
        {reviewing ? <FilterRow variables={variables} query={query} counts={counts} clearKeys={["q"]} /> : <FilterRow variables={MEMORY_FILTERS} query={query} clearKeys={["q", "scope"]} />}
        {reviewing ? <SortControls options={REVIEW_SORTS} query={query} prefix={REVIEW_PREFIX} /> : <SortControls options={sorts} query={query} />}
        <Tabs value={tab} onChange={(v) => setQuery({ view: v === "all" ? null : v })} tabs={[
          { value: "all", label: "All entries" },
          { value: REVIEW_VIEW, label: "Needs review", ...(review.data ? { count: review.data.items.length } : {}) },
          { value: ARCHIVED_VIEW, label: "Archived" },
        ]} />
      </div>
      <div style={{ flex: 1, minHeight: 0, display: "grid", gridTemplateColumns: "380px minmax(0,1fr)" }}>
        {reviewing ? (
          <div ref={reviewList} data-testid="review-list" style={{ overflow: "auto", borderRight: "1px solid var(--border-soft)" }}>
            <div style={{ ...kitMono, padding: "12px 20px" }}>{(review.data ? rows.length + " " : "") + "to review"}</div>
            <div style={{ padding: "0 20px", display: "flex", flexDirection: "column", gap: 8 }}>
              <ListState what="Needs review" data={review.data} error={review.error} empty={items.length ? "Nothing matches" : "Nothing to review"} count={rows.length} />
              {review.data?.candidates_error && <span data-testid="candidates-error" style={{ ...kitMono, textTransform: "none", color: "var(--warn)", overflowWrap: "anywhere" }}>{"Distiller candidates not shown: " + review.data.candidates_error}</span>}
            </div>
            {rows.map((item) => <ReviewRow key={itemKey(item)} item={item} chosen={id === itemKey(item)} onOpen={openEntry} />)}
          </div>
        ) : (
          <div ref={list} data-testid="memory-list" style={{ overflow: "auto", borderRight: "1px solid var(--border-soft)" }}>
            <div style={{ ...kitMono, padding: "12px 20px" }}>{(pages && loaded ? pages.total + " " : "") + (archived ? "archived " : "") + (pages && loaded && pages.total === 1 ? "entry" : "entries")}</div>
            <div style={{ padding: "0 20px" }}>
              <ListState what="memories" data={loaded ? pages : null} error={pages?.error ?? null} empty={(archived ? "No archived memories" : "No memories") + (q ? " match" : "")} count={entries.length} />
            </div>
            {entries.map((m) => <MemoryRow key={m.id} m={m} chosen={id === m.id} onOpen={openEntry} byUpdated={byUpdated} />)}
            {pages && entries.length < pages.total && (
              <div style={{ padding: "12px 20px" }}>
                <Button size="sm" variant="secondary" disabled={pages.loading} onClick={loadMore}>{pages.loading ? "Loading…" : "Load more"}</Button>
              </div>
            )}
          </div>
        )}
        <div style={{ overflow: "auto", padding: 24, backgroundImage: "var(--bg-dots)", backgroundSize: "var(--bg-dots-size)" }}>
          {!id ? <DashedNote testId="no-selection">Select an entry</DashedNote>
            : candidate !== null ? (pendingCandidate
              ? <CandidateCard key={candidate} item={pendingCandidate} onApprove={approve} onReject={reject} />
              : <DashedNote testId={review.data ? "candidate-gone" : "loading"}>{review.data ? "Candidate " + candidate + " is no longer pending" : "Loading…"}</DashedNote>)
            : <MemoryDetailCard key={id + ":" + written} id={id} onOpen={followEntry} onArchive={archive} onRestore={restore} onCorrect={correct} onFix={fix} onResolved={resolved} />}
        </div>
      </div>
      <NewMemoryDialog open={writing} scopes={writeScopes} defaultScope={scope !== ALL_SCOPES && scope !== OLD_GLOBAL ? scope : BRAIN_PROJECT} floor={review.data?.recall_limits?.min_importance ?? null}
        onClose={() => setWriting(false)} onWritten={wroteEntry} />
    </>
  );
}
