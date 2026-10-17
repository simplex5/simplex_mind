import * as React from "react";
import { ApiError, apiGet, usePoll } from "../api";
import type { MemoryDetail, MemoryEntry, MemoryEntryFull, MemoryList, MemoryType, Project } from "../api/types";
import { Badge } from "../components/core/Badge";
import { Button } from "../components/core/Button";
import { Card } from "../components/core/Card";
import { Tag } from "../components/core/Tag";
import { SpecTable } from "../components/data/SpecTable";
import { Input } from "../components/forms/Input";
import { Select } from "../components/forms/Select";
import { setQuery, useSearchParams } from "../router";
import { TopBar } from "../shell/TopBar";
import { kitMono } from "../shell/kit";
import { DashedNote, ErrorNote, ListState } from "./states";
import { useGet } from "./useGet";

/** The brain's seven memory types (CLAUDE.md.ref, Rules of the data 6). */
export const MEMORY_TYPES: readonly MemoryType[] = ["fact", "preference", "event", "insight", "task", "relationship", "decision"];
export const PAGE_SIZE = 50;
export const SEARCH_DEBOUNCE_MS = 300;
export const READ_ONLY_LINE = "Read only · memory changes go through Claude";
const ALL_SCOPES = "*";

const monoSmall: React.CSSProperties = { fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)" };

/** /api/memory for a filter and page; `scope=` is left out for every scope (the server's default). */
export function memoryListPath(q: string, scope: string, type: string, offset: number): string {
  const params = new URLSearchParams();
  if (q) params.set("q", q);
  if (scope && scope !== ALL_SCOPES) params.set("scope", scope);
  if (type) params.set("type", type);
  params.set("limit", String(PAGE_SIZE));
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

/** The first page of a filter, and more pages appended on request; an answer for a filter since left is dropped. */
function useMemoryPages(q: string, scope: string, type: string) {
  const key = memoryListPath(q, scope, type, 0);
  const [pages, setPages] = React.useState<Pages | null>(null);
  const current = React.useRef(key);
  current.current = key;

  const load = React.useCallback((offset: number) => {
    const forKey = key;
    setPages((p) => (p && p.key === forKey ? { ...p, loading: true } : { key: forKey, entries: [], total: 0, error: null, loading: true }));
    apiGet<MemoryList>(memoryListPath(q, scope, type, offset)).then(
      (res) => {
        if (current.current !== forKey) return;
        setPages((p) => ({ key: forKey, entries: offset === 0 || !p || p.key !== forKey ? res.entries : [...p.entries, ...res.entries], total: res.total, error: null, loading: false }));
      },
      (err: unknown) => {
        if (current.current !== forKey) return;
        setPages((p) => ({ ...(p && p.key === forKey ? p : { key: forKey, entries: [], total: 0 }), error: err instanceof ApiError ? err : new ApiError(0, String(err)), loading: false }));
      },
    );
  }, [key, q, scope, type]);

  React.useEffect(() => { load(0); }, [load]);
  const mine = pages && pages.key === key ? pages : null;
  const loaded = mine !== null && !(mine.loading && mine.entries.length === 0 && mine.error === null);
  return { pages: mine, loaded, loadMore: () => load(mine?.entries.length ?? 0) };
}

function MemoryRow({ m, chosen }: { m: MemoryEntry; chosen: boolean }) {
  return (
    <button data-testid={"memory-row-" + m.id} onClick={() => setQuery({ id: String(m.id) })}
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
        {m.ticket_ids.length > 0 && <span>{m.ticket_ids.join(" · ")}</span>}
      </span>
    </button>
  );
}

function ChainRows({ label, entries }: { label: string; entries: MemoryEntryFull[] }) {
  if (entries.length === 0) return null;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
      <span style={kitMono}>{label}</span>
      {entries.map((e) => (
        <button key={e.id} data-testid={"chain-" + e.id} onClick={() => setQuery({ id: String(e.id) })}
          style={{ all: "unset", cursor: "pointer", display: "flex", gap: 10, alignItems: "baseline", padding: "4px 0", fontSize: 13, color: "var(--text-muted)" }}>
          <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--lavender)", flex: "none" }}>{"#" + e.id}</span>
          <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{firstLine(e.content)}</span>
        </button>
      ))}
    </div>
  );
}

function MemoryDetailCard({ id }: { id: string }) {
  const { data, error } = useGet<MemoryDetail>("/api/memory/" + encodeURIComponent(id));
  if (error) return <ErrorNote what={"memory #" + id} error={error} />;
  if (!data) return <DashedNote testId="loading">{"Loading #" + id + "…"}</DashedNote>;
  const e = data.entry;
  // memory_db.row_to_dict sets has_embedding only when a blob is stored; without one the key is absent.
  const yesNo = e.has_embedding ? "yes" : "no";
  return (
    <Card data-testid="memory-detail" label={"#" + e.id + " · " + e.type} labelRight={e.is_active ? <Badge tone="ok" dot>Active</Badge> : <Badge tone="warn" dot>Superseded</Badge>}>
      <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <div data-testid="memory-content" style={{ fontSize: 13.5, color: "var(--text-body)", whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{e.content}</div>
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
            <ChainRows label="Supersedes" entries={data.predecessors} />
            <ChainRows label="Superseded by" entries={data.successors} />
          </div>
        )}
      </div>
    </Card>
  );
}

/** Workspace › Memory: the active entries with search, scope and type filters, and one entry's detail and chain. Read only. */
export function MemoryScreen() {
  const query = useSearchParams();
  const q = query.get("q") ?? "";
  const scope = query.get("scope") ?? ALL_SCOPES;
  const type = query.get("type") ?? "";
  const id = query.get("id");
  const [text, setText] = React.useState(q);
  const projects = usePoll<Project[]>("/api/projects").data ?? [];

  // The box keeps its text as typed (a trailing space included); only the value sent is trimmed.
  // A ?q= that no longer matches the box (back, a link) replaces it.
  React.useEffect(() => { setText((t) => (t.trim() === q ? t : q)); }, [q]);
  React.useEffect(() => {
    if (text.trim() === q) return undefined;
    const timer = setTimeout(() => setQuery({ q: text.trim() }), SEARCH_DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [text, q]);

  const { pages, loaded, loadMore } = useMemoryPages(q, scope, type);
  const scopes = [{ value: ALL_SCOPES, label: "All scopes" }, { value: "global", label: "global" }, ...projects.map((p) => ({ value: p.name, label: p.name }))];
  if (!scopes.some((s) => s.value === scope)) scopes.push({ value: scope, label: scope });
  const entries = pages?.entries ?? [];
  return (
    <>
      <TopBar crumbs={["simplex_mind", "Memory", ...(id ? ["#" + id] : [])]} />
      <div style={{ padding: "14px 20px", display: "flex", gap: 14, alignItems: "flex-end", flexWrap: "wrap", borderBottom: "1px solid var(--border-soft)" }}>
        <div style={{ width: 280 }}><Input label="Search" aria-label="Search" placeholder="dashboard, recall…" value={text} onChange={(e) => setText(e.target.value)} /></div>
        <div style={{ width: 200 }}><Select label="Scope" aria-label="Scope" value={scope} onChange={(e) => setQuery({ scope: e.target.value === ALL_SCOPES ? null : e.target.value })} options={scopes} /></div>
        <div style={{ width: 160 }}><Select label="Type" aria-label="Type" value={type} onChange={(e) => setQuery({ type: e.target.value })} options={[{ value: "", label: "All types" }, ...MEMORY_TYPES.map((t) => ({ value: t, label: t }))]} /></div>
        <div style={{ ...kitMono, color: "var(--text-faint)", paddingBottom: 8 }}>{READ_ONLY_LINE}</div>
      </div>
      <div style={{ flex: 1, minHeight: 0, display: "grid", gridTemplateColumns: "380px minmax(0,1fr)" }}>
        <div data-testid="memory-list" style={{ overflow: "auto", borderRight: "1px solid var(--border-soft)" }}>
          <div style={{ ...kitMono, padding: "12px 20px" }}>{pages && loaded ? pages.total + " entries" : "Entries"}</div>
          <div style={{ padding: "0 20px" }}>
            <ListState what="memories" data={loaded ? pages : null} error={pages?.error ?? null} empty={q ? "No memories match" : "No memories"} count={entries.length} />
          </div>
          {entries.map((m) => <MemoryRow key={m.id} m={m} chosen={id === String(m.id)} />)}
          {pages && entries.length < pages.total && (
            <div style={{ padding: "12px 20px" }}>
              <Button size="sm" variant="secondary" disabled={pages.loading} onClick={loadMore}>{pages.loading ? "Loading…" : "Load more"}</Button>
            </div>
          )}
        </div>
        <div style={{ overflow: "auto", padding: 24, backgroundImage: "var(--bg-dots)", backgroundSize: "var(--bg-dots-size)" }}>
          {id ? <MemoryDetailCard key={id} id={id} /> : <DashedNote testId="no-selection">Select an entry</DashedNote>}
        </div>
      </div>
    </>
  );
}
