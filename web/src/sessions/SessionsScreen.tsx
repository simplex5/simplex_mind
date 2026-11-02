import * as React from "react";
import { Brain, CornerDownLeft, Pause } from "lucide-react";
import { type ApiError, usePoll } from "../api";
import type { Session, SessionDetail, SessionEvent, SessionEvents, SessionList, SessionMemory } from "../api/types";
import { LogStream } from "../components/app/LogStream";
import { Badge } from "../components/core/Badge";
import { Button } from "../components/core/Button";
import { Card } from "../components/core/Card";
import { IconButton } from "../components/core/IconButton";
import { Tag } from "../components/core/Tag";
import { Meter } from "../components/data/Meter";
import { SpecTable } from "../components/data/SpecTable";
import { Input } from "../components/forms/Input";
import { Icon } from "../components/Icon";
import { Tabs } from "../components/navigation/Tabs";
import { navigate, openItem, setQuery, useScrollMemory, useSearchParams } from "../router";
import { applyFilters, chosenValues, FilterRow, useOnClearAll, valueCounts } from "../screens/filters";
import { DirButton, SortControls, sortItems } from "../screens/sort";
import { DashedNote, ErrorNote, ListState } from "../screens/states";
import { useGet } from "../screens/useGet";
import { TopBar } from "../shell/TopBar";
import { kitMono } from "../shell/kit";
import { localTime } from "../shell/time";
import { useWidth } from "../shell/useWidth";
import { usePages } from "./usePages";
import {
  chipCounts, clock, DIFF_PREFIX, DIFF_SORTS, diffFilters, EVENTS_PAGE, eventsPath, fileRows, KIND_FILTER, kTokens, MEMORY_PREFIX,
  MEMORY_SORTS, MEMORY_TYPE_FILTER, PAGE_SIZE, POLL_MS, projectFilter, RESULT_FILTER, RUNNER_TITLE, TOOL_SORTS, toolFilter, TOOLS_PREFIX,
  toolsQuery, transcriptDir,
  SEARCH_DEBOUNCE_MS, SESSION_SORTS, sessionsPath, shortId, STARTED_FILTER, STATUS_FILTER, STATUS_LABEL, STATUS_TONE, SUBAGENTS_FILTER, tabOf,
  REBUILD_HEADERS, TICKETS_FILTER, tokens, tokensTitle, AUTOMATED_FILTER, type SessionTab,
} from "./model";

const monoSmall: React.CSSProperties = { fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)" };


function SessionRow({ s, chosen, onOpen }: { s: Session; chosen: boolean; onOpen: (id: string) => void }) {
  return (
    <button data-testid={"session-row-" + s.id} data-focus="inset" onClick={() => onOpen(s.id)}
      style={{ all: "unset", boxSizing: "border-box", width: "100%", display: "block", padding: "10px 16px", cursor: "pointer", borderLeft: "3px solid " + (chosen ? "var(--accent)" : "transparent"), background: chosen ? "var(--surface-hover)" : "transparent", borderBottom: "1px solid var(--border-hair)" }}>
      <span style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
        <span style={monoSmall} title={s.id}>{shortId(s.id) + " · " + localTime(s.started)}</span>
        <Badge tone={STATUS_TONE[s.status]} dot>{STATUS_LABEL[s.status]}</Badge>
      </span>
      <span style={{ display: "block", fontSize: 13.5, fontWeight: 500, marginTop: 4, overflowWrap: "anywhere", color: "var(--text-bright)" }}>{s.title}</span>
      <span style={{ display: "flex", gap: 8, flexWrap: "wrap", fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-muted)", marginTop: 2 }}>
        <span>{s.project ?? "no project"}</span>
        <span title={tokensTitle(s.tokens, s.total_tokens)}>{tokens(s.tokens) + " tok"}</span>
        <span>{s.messages + " msg"}</span>
      </span>
    </button>
  );
}

const eventId = (e: SessionEvent): string => String(e.n);
const pickEvents = (a: SessionEvents) => ({ items: a.events, total: a.total });

function LoadMore({ shown, total, loading, onClick }: { shown: number; total: number; loading: boolean; onClick: () => void }) {
  if (shown >= total) return null;
  return <div><Button size="sm" variant="secondary" disabled={loading} onClick={onClick}>{loading ? "Loading…" : "Load more · " + (total - shown) + " left"}</Button></div>;
}

/**
 * The transcript tab: the kind chips (`t.kind`) and the order (`t.dir`: oldest first, or newest first
 * to read a running session's end), a page at a time by offset (usePages).
 */
function TranscriptTab({ id, live, query }: { id: string; live: boolean; query: URLSearchParams }) {
  const kinds = chosenValues(query, KIND_FILTER);
  const dir = transcriptDir(query);
  const key = eventsPath(id, { kinds, dir: dir === "desc" ? "desc" : "", limit: 0 });
  const pages = usePages<SessionEvent, SessionEvents>((offset, limit) => eventsPath(id, { kinds, dir: dir === "desc" ? "desc" : "", limit, offset }),
    key, EVENTS_PAGE, live, pickEvents, eventId);
  const other = dir === "asc" ? "desc" : "asc";
  const label = { asc: "Oldest first", desc: "Newest first" };
  return (
    <>
      <div style={{ display: "flex", gap: 14, alignItems: "center", flexWrap: "wrap", justifyContent: "space-between" }}>
        <FilterRow variables={[KIND_FILTER]} query={query} counts={pages.answer ? { [KIND_FILTER.key]: pages.answer.counts } : undefined} />
        <DirButton dir={dir} text={label[dir]} otherText={label[other]} testId="t.sort-dir" onToggle={() => setQuery({ "t.dir": other === "asc" ? null : other })} />
      </div>
      <ListState what="the transcript" data={pages.loaded ? pages : null} error={pages.error} empty={kinds.length ? "No rows of these kinds" : "No stored rows"} count={pages.items.length} />
      {pages.items.length > 0 && <LogStream style={{ flex: 1, minHeight: 0 }} lines={pages.items.map((e) => ({ time: clock(e.at), kind: e.kind, text: e.text }))} />}
      <LoadMore shown={pages.items.length} total={pages.total} loading={pages.loading} onClick={pages.loadMore} />
    </>
  );
}

/**
 * The tool calls: chips by tool (`c.tool`) and by result (`c.result`), sorted by time or tool name
 * (`c.sort`, `c.dir`) on the server, a page at a time. Each call is a button that shows its raw rows
 * (`?call=`, the Raw output tab).
 */
function ToolsTab({ id, live, call, query }: { id: string; live: boolean; call: string | null; query: URLSearchParams }) {
  const want = toolsQuery(query);
  const key = eventsPath(id, { kinds: ["tool"], ...want, limit: 0 });
  const pages = usePages<SessionEvent, SessionEvents>((offset, limit) => eventsPath(id, { kinds: ["tool"], ...want, limit, offset }),
    key, EVENTS_PAGE, live, pickEvents, eventId);
  const [tools, setTools] = React.useState<Record<string, number> | null>(null);
  React.useEffect(() => { if (pages.answer) setTools(pages.answer.tools); }, [pages.answer]);
  const variables = [toolFilter(tools, query), RESULT_FILTER];
  const counts = { [TOOLS_PREFIX + "tool"]: tools ?? {}, [RESULT_FILTER.key]: { ...(pages.answer?.results ?? {}) } };
  const pick = (e: SessionEvent) => setQuery({ call: e.call, tab: "raw" });
  return (
    <>
      <div style={{ display: "flex", gap: 14, alignItems: "flex-end", flexWrap: "wrap" }}>
        <FilterRow variables={variables} query={query} counts={counts} />
        <div style={{ width: 220, display: "flex" }}><SortControls options={TOOL_SORTS} query={query} prefix={TOOLS_PREFIX} compact name="tool calls" /></div>
      </div>
      <ListState what="the tool calls" data={pages.loaded ? pages : null} error={pages.error} empty="No tool calls match" count={pages.items.length} />
      {pages.items.length > 0 && (
        <LogStream style={{ flex: 1, minHeight: 0 }} lines={pages.items.map((e) => ({
          time: clock(e.at), kind: e.result === "error" ? "error" : e.kind,
          text: e.call
            ? <button data-testid={"tool-call-" + e.call} onClick={() => pick(e)} title={"Show its raw rows · result: " + (e.result ?? "none")}
              style={{ all: "unset", cursor: "pointer", color: e.call === call ? "var(--accent)" : "inherit", textDecoration: "underline dotted", textUnderlineOffset: 3 }}>{e.text}</button>
            : e.text,
        }))} />
      )}
      <LoadMore shown={pages.items.length} total={pages.total} loading={pages.loading} onClick={pages.loadMore} />
    </>
  );
}

/** The files the session edited, each path only (the history holds no diff text): sorted by path or edits, chips by top folder and extension (`d.`). */
function DiffTab({ detail, query }: { detail: SessionDetail | null; query: URLSearchParams }) {
  if (!detail) return null;
  const why = detail.details.not_recorded.find((n) => n.field === "diff")?.why;
  const rows = fileRows(detail.details.files_changed);
  const variables = diffFilters(rows);
  const counts = Object.fromEntries(variables.map((v) => [v.key, valueCounts(rows, v)]));
  const files = sortItems(applyFilters(rows, variables, query), query, DIFF_SORTS, DIFF_PREFIX);
  return (
    <>
      <span data-testid="diff-note" style={{ ...monoSmall, fontSize: 12 }}>{"Paths only. " + (why ?? "")}</span>
      {rows.length > 0 && (
        <div style={{ display: "flex", gap: 14, alignItems: "flex-end", flexWrap: "wrap" }}>
          <FilterRow variables={variables} query={query} counts={counts} />
          <div style={{ width: 220, display: "flex" }}><SortControls options={DIFF_SORTS} query={query} prefix={DIFF_PREFIX} compact name="files" /></div>
        </div>
      )}
      {files.length === 0
        ? <DashedNote testId="empty">{rows.length ? "No files match" : "No files edited"}</DashedNote>
        : <LogStream inverse style={{ flex: 1, minHeight: 0 }} lines={files.map((f) => ({ time: "×" + f.edits, kind: "tool", text: f.path }))} />}
    </>
  );
}

/** The raw rows of the chosen tool call: its use and its result as stored. */
function RawTab({ id, call }: { id: string; call: string | null }) {
  const { data, error } = useGet<SessionEvents>(call ? eventsPath(id, { call, limit: 0 }) : null);
  if (!call) return <DashedNote testId="no-call">Choose a tool call in the Tool calls tab</DashedNote>;
  return (
    <>
      <ListState what={"tool call " + call} data={data} error={error} empty="No stored rows for this call" count={data?.events.length ?? 0} />
      {data && data.events.length > 0 && (
        <div data-testid="raw-rows" style={{ flex: 1, minHeight: 0, overflow: "auto", display: "flex", flexDirection: "column", gap: 12 }}>
          {/* flex none: a LogStream scrolls inside itself, so in this scrolling column it would shrink to a row */}
          <LogStream inverse style={{ flex: "none" }} lines={data.events.map((e) => ({ time: clock(e.at), kind: e.kind, text: e.text }))} />
          {data.events.map((e) => (
            <pre key={e.id} style={{ flex: "none", margin: 0, padding: "10px 14px", background: "var(--surface-sunken)", border: "1px solid var(--border-hair)", fontFamily: "var(--font-mono)", fontSize: 12, color: "var(--inverse-text)", whiteSpace: "pre-wrap", wordBreak: "break-word" }}>{JSON.stringify(e.raw ?? {}, null, 2)}</pre>
          ))}
        </div>
      )}
    </>
  );
}

function Composer() {
  return (
    <div title={RUNNER_TITLE} data-testid="composer" style={{ display: "flex", gap: 10, alignItems: "flex-end", flex: "none" }}>
      <div style={{ flex: 1 }}><Input aria-label="Message" placeholder="Message Claude Code…" disabled /></div>
      <Button icon={<Icon icon={CornerDownLeft} />} disabled title={RUNNER_TITLE}>Send</Button>
    </div>
  );
}

function SessionColumn({ id, tab, query, detail, wide }: { id: string; tab: SessionTab; query: URLSearchParams; detail: SessionDetail | null; wide: boolean }) {
  const live = detail?.session.status === "running";
  const call = query.get("call");
  const s = detail?.session;
  return (
    <section style={{ display: "flex", flexDirection: "column", minHeight: wide ? 0 : 460, minWidth: 0, padding: "0 20px 20px", gap: 14 }}>
      <div style={{ overflowX: "auto", overflowY: "hidden", paddingBottom: 2, flex: "none", scrollbarWidth: "none" }}>
        <Tabs style={{ minWidth: "max-content" }} value={tab} onChange={(v) => setQuery({ tab: v === "transcript" ? null : v })} tabs={[
          { value: "transcript", label: "Transcript", count: s?.messages },
          { value: "tools", label: "Tool calls", count: s?.tool_calls },
          { value: "diff", label: "Diff", count: detail?.details.files_changed.length },
          { value: "raw", label: "Raw output" },
        ]} />
      </div>
      {tab === "transcript" && <TranscriptTab id={id} live={live} query={query} />}
      {tab === "tools" && <ToolsTab id={id} live={live} call={call} query={query} />}
      {tab === "diff" && <DiffTab detail={detail} query={query} />}
      {tab === "raw" && <RawTab id={id} call={call} />}
      <Composer />
    </section>
  );
}

/** A SpecTable value that may wrap (the 260px column is too narrow for a branch or a date on one line). */
function Wrap({ children, title }: { children: React.ReactNode; title?: string }) {
  return <span title={title} style={{ whiteSpace: "normal", overflowWrap: "anywhere" }}>{children}</span>;
}

/** A label that ellipsises inside a flex row (a one-column minmax(0,1fr) grid has no min-content width). */
function Clip({ children }: { children: React.ReactNode }) {
  return <span style={{ display: "grid", gridTemplateColumns: "minmax(0, 1fr)" }}><span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{children}</span></span>;
}

/** Memory in context: sorted by id or importance (`m.sort`, `m.dir`), chips by type (`m.type`), each a link to /memory?id=. */
function MemoryInContext({ memories, query }: { memories: SessionMemory[]; query: URLSearchParams }) {
  if (memories.length === 0) return <span style={monoSmall}>None recorded for this session</span>;
  const counts = { [MEMORY_TYPE_FILTER.key]: valueCounts(memories, MEMORY_TYPE_FILTER) };
  const byType = counts[MEMORY_TYPE_FILTER.key] ?? {};
  // the types this session's memories have (and any chosen), so the row holds no empty chips
  const types = { ...MEMORY_TYPE_FILTER, values: MEMORY_TYPE_FILTER.values.filter((v) => (byType[v.value] ?? 0) > 0 || chosenValues(query, MEMORY_TYPE_FILTER).includes(v.value)) };
  const shown = sortItems(applyFilters(memories, [types], query), query, MEMORY_SORTS, MEMORY_PREFIX);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      <FilterRow variables={[types]} query={query} counts={counts} />
      <div style={{ display: "flex" }}><SortControls options={MEMORY_SORTS} query={query} prefix={MEMORY_PREFIX} compact name="memories" /></div>
      {shown.length === 0 && <span style={monoSmall}>No memories of these types</span>}
      <div data-testid="memory-in-context" style={{ display: "flex", flexDirection: "column", gap: 8, fontSize: 13 }}>
        {shown.map((m) => (
          <a key={m.id} href={"/memory?id=" + encodeURIComponent(m.id)} data-testid={"memory-link-" + m.id} onClick={(e) => { e.preventDefault(); navigate("/memory?id=" + encodeURIComponent(m.id)); }}
            title={m.type ? m.type + " · importance " + m.importance : undefined}
            style={{ display: "flex", gap: 8, color: "inherit", textDecoration: "none", minWidth: 0 }}>
            <span style={{ ...monoSmall, color: "var(--lavender)", flex: "none" }}>{m.id}</span>
            <Clip>{m.first_line ?? "not in memory"}</Clip>
          </a>
        ))}
      </div>
    </div>
  );
}

function DetailsColumn({ detail, error, wide, query }: { detail: SessionDetail | null; error: ApiError | null; wide: boolean; query: URLSearchParams }) {
  const style: React.CSSProperties = { borderLeft: wide ? "1px solid var(--border-soft)" : 0, borderTop: wide ? 0 : "1px solid var(--border-soft)", gridColumn: wide ? "auto" : "1 / -1", padding: 16, display: wide ? "flex" : "grid", gridTemplateColumns: wide ? undefined : "repeat(auto-fit,minmax(240px,1fr))", flexDirection: "column", gap: 16, overflow: wide ? "auto" : "visible", alignItems: wide ? "stretch" : "start", minWidth: 0 };
  if (error) return <aside style={style}><ErrorNote what="the session" error={error} /></aside>;
  if (!detail) return <aside style={style}><DashedNote testId="loading">Loading the session…</DashedNote></aside>;
  const s = detail.session;
  const d = detail.details;
  const subagents = d.subagents.reduce((n, a) => n + a.agents, 0);
  const tests = d.not_recorded.find((n) => n.field === "tests");
  const model = d.models[0];
  return (
    <aside data-testid="session-details" style={style}>
      <Card label="Session" labelRight={<Badge tone={STATUS_TONE[s.status]} dot>{STATUS_LABEL[s.status]}</Badge>} titleBlock={{ left: <span title={s.id}>{shortId(s.id)}</span>, right: s.project ?? "no project" }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <SpecTable rows={[
            { label: "Agent", value: "Claude Code" },
            { label: "Subagents", value: <Wrap title={d.subagents.map((a) => a.type + " · " + a.agents).join("\n")}>{subagents}</Wrap> },
            { label: "Model", value: model ? <Wrap title={d.models.map((m) => m.model + " · " + m.responses).join("\n")}>{model.model + (d.models.length > 1 ? " +" + (d.models.length - 1) : "")}</Wrap> : "—" },
            { label: "Branch", value: <Wrap>{d.branch ?? "—"}</Wrap> },
            { label: "Tool calls", value: s.tool_calls },
            { label: "Files changed", value: d.files_changed.length, tone: d.files_changed.length ? "accent" : undefined },
            { label: "Tokens", value: <Wrap title={tokensTitle(s.tokens, s.total_tokens) + " Each API response counted once, subagents included."}>{tokens(s.tokens)}</Wrap> },
            { label: "With cache reads", value: <Wrap title="Input + cache write + cache read + output: simplex cost's total">{tokens(s.total_tokens)}</Wrap> },
            { label: "Subagent tokens", value: <Wrap title={tokensTitle(s.subagent_tokens, s.subagent_total_tokens)}>{tokens(s.subagent_tokens)}</Wrap> },
            { label: "Started", value: <Wrap>{localTime(s.started)}</Wrap> },
            { label: "Last message", value: <Wrap>{localTime(s.ended)}</Wrap> },
          ]} />
          {tests && <span data-testid="not-recorded-tests" style={{ ...monoSmall, lineHeight: 1.5 }}>{"Tests: not recorded. " + tests.why}</span>}
          {s.tickets.length > 0 && <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>{s.tickets.map((t) => <Tag key={t}>{t}</Tag>)}</div>}
        </div>
      </Card>
      <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
        <Meter label="Context window" value={kTokens(d.context)} max={kTokens(d.window)} unit="k" />
        <span data-testid="window-source" style={{ ...monoSmall, lineHeight: 1.5 }}>{d.window_source}</span>
      </div>
      <Card quiet label="Memory in context">
        {d.predates_recall_log && (
          <span data-testid="predates-recall" style={{ ...monoSmall, display: "block", lineHeight: 1.5, marginBottom: 8, color: "var(--warn)" }}>
            {"This session predates recall logging" + (d.recall_logged_since ? " (it begins " + localTime(d.recall_logged_since.replace(" ", "T") + "Z") + ")" : "") + ": what recall put into its context is not recorded."}
          </span>
        )}
        <MemoryInContext memories={d.memory_in_context} query={query} />
      </Card>
      {d.summary && (
        <Card quiet label="Summary">
          <div data-testid="session-summary" style={{ fontSize: 13, whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{d.summary}</div>
        </Card>
      )}
    </aside>
  );
}

/** The list's first chip row; the second row's Clear all drops these with its own chips and the search (R-D46). */
const LIST_FILTERS = [STATUS_FILTER, TICKETS_FILTER, SUBAGENTS_FILTER, AUTOMATED_FILTER];

/**
 * Workspace › Sessions (DASH-D1-030): the brain's conversation history, read only. The 240px session
 * list | transcript | 260px details; the details drop below under 1280px and the list hides under
 * 1000px (shown in the transcript's place while no session is open). The view is the URL: the list's
 * `q`, `project`, `status`, `started`, `tickets`, `subagents`, `automated`, `sort`, `dir`; the open
 * session `id` (a history step, so Back returns to the list); its `tab`; the transcript's `t.kind`
 * and `t.dir`; the tool calls' `c.tool`, `c.result`, `c.sort`, `c.dir`; the files' `d.folder`,
 * `d.ext`, `d.sort`, `d.dir`; memory in context's `m.type`, `m.sort`, `m.dir`; the tool call `call`.
 * Every long list is read a page at a time by offset (usePages).
 * The composer, Pause, Save to memory and Stop are the Claude runner's (DASH-D1-037) and shown off.
 */
export function SessionsScreen() {
  const query = useSearchParams();
  const id = query.get("id");
  const tab = tabOf(query);
  const q = query.get("q") ?? "";
  const width = useWidth();
  const wide = width >= 1280;
  const mid = width >= 1000;
  const [text, setText] = React.useState(q);
  useOnClearAll("q", () => setText(""));   // Clear all wins over a search still waiting in its debounce

  React.useEffect(() => { setText((t) => (t.trim() === q ? t : q)); }, [q]);
  React.useEffect(() => {
    if (text.trim() === q) return undefined;
    const timer = setTimeout(() => setQuery({ q: text.trim() }), SEARCH_DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [text, q]);

  // a page at a time by offset (any length is reached); a new search, chip or sort starts again; polled
  const tz = new Date().getTimezoneOffset();
  const key = sessionsPath(query, 0, 0, tz);
  const pages = usePages<Session, SessionList>((offset, limit) => sessionsPath(query, limit, offset, tz), key, PAGE_SIZE, true,
    (a) => ({ items: a.sessions, total: a.total }), (s) => s.id);
  const list = { data: pages.loaded && !pages.error ? pages.answer : null, error: pages.error };
  const [last, setLast] = React.useState<SessionList | null>(null);
  React.useEffect(() => { if (pages.answer) setLast(pages.answer); }, [pages.answer]);
  const known = pages.answer ?? last;   // the chips keep their values while a new filter's answer is on its way
  const projectVar = projectFilter(known, query);
  const counts = chipCounts(known);
  const sessions = pages.items;
  const detail = usePoll<SessionDetail>(id ? "/api/sessions/" + encodeURIComponent(id) : null, POLL_MS);
  const listRef = useScrollMemory<HTMLDivElement>("sessions", list.data !== null);

  const open = (sid: string) => {
    if (text.trim() !== q) setQuery({ q: text.trim() });
    if (query.get("call")) setQuery({ call: null });
    openItem("id", sid);
  };
  const showList = mid || !id;
  const columns = wide ? "240px minmax(0,1fr) 260px" : mid ? "220px minmax(0,1fr)" : "minmax(0,1fr)";
  const off = { disabled: true, title: RUNNER_TITLE };
  return (
    <>
      <TopBar crumbs={["simplex_mind", "Sessions", ...(id ? [shortId(id)] : [])]} actions={<>
        <span title={RUNNER_TITLE}><IconButton label="Pause" size="sm" {...off}><Icon icon={Pause} /></IconButton></span>
        <span title={RUNNER_TITLE}><Button size="sm" variant="secondary" icon={<Icon icon={Brain} />} {...off}>Save to memory</Button></span>
        <span title={RUNNER_TITLE}><Button size="sm" variant="danger" {...off}>Stop</Button></span>
      </>} />
      <div style={{ padding: "12px 20px", display: "flex", flexDirection: "column", gap: 8, borderBottom: "1px solid var(--border-soft)" }}>
        <div style={{ display: "flex", gap: 14, alignItems: "flex-end", flexWrap: "wrap" }}>
          <div style={{ width: 260 }}><Input label="Search" aria-label="Search" placeholder="title or keyword" value={text} onChange={(e) => setText(e.target.value)} /></div>
          <FilterRow variables={LIST_FILTERS} query={query} counts={counts} clearAll={false} />
          <SortControls options={SESSION_SORTS} query={query} />
        </div>
        {/* one chip per project the history holds sessions of: a row of its own, ending with the list's one Clear all */}
        <FilterRow variables={[STARTED_FILTER, projectVar]} query={query} counts={counts} clearKeys={["q", ...LIST_FILTERS.map((v) => v.key)]} />
      </div>
      <div style={{ flex: 1, minHeight: 0, display: "grid", gridTemplateColumns: columns, gridTemplateRows: wide ? "minmax(0,1fr)" : undefined, overflow: wide ? "hidden" : "auto" }}>
        <aside ref={listRef} data-testid="session-list" style={{ borderRight: "1px solid var(--border-soft)", overflow: "auto", display: showList ? "block" : "none" }}>
          <div style={{ ...kitMono, padding: "14px 16px 8px" }}>{"Sessions" + (list.data ? " · " + pages.total : "")}</div>
          {list.data && list.data.without_header > 0 && (
            <div data-testid="without-header" style={{ ...monoSmall, padding: "0 16px 8px", lineHeight: 1.5 }}>
              {list.data.without_header + " without a stored header (ingested before headers existed): no title, tickets or files until "}
              <code style={{ color: "var(--text-bright)" }}>{REBUILD_HEADERS}</code>{" runs once"}
            </div>
          )}
          {list.data && list.data.hidden > 0 && (
            <div data-testid="hidden-automated" style={{ ...monoSmall, padding: "0 16px 8px" }}>{list.data.hidden + " automated hidden · the Automated chip shows them"}</div>
          )}
          <div style={{ padding: "0 16px" }}>
            {list.data?.notice && <DashedNote testId="notice">{list.data.notice}</DashedNote>}
            {!list.data?.notice && <ListState what="sessions" data={list.data} error={list.error} empty="No sessions match" count={sessions.length} />}
          </div>
          {sessions.map((s) => <SessionRow key={s.id} s={s} chosen={id === s.id} onOpen={open} />)}
          {list.data && sessions.length < pages.total && (
            <div style={{ padding: "12px 16px" }}><Button size="sm" variant="secondary" disabled={pages.loading} onClick={pages.loadMore}>{pages.loading ? "Loading…" : "Load more"}</Button></div>
          )}
        </aside>
        {id
          ? <SessionColumn id={id} tab={tab} query={query} detail={detail.data} wide={wide} />
          : mid && <div style={{ padding: 24 }}><DashedNote testId="no-selection">Select a session</DashedNote></div>}
        {id && <DetailsColumn detail={detail.data} error={detail.error} wide={wide} query={query} />}
      </div>
    </>
  );
}
