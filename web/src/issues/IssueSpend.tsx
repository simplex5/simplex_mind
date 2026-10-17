import * as React from "react";
import { ApiError, apiPut, usePoll } from "../api";
import type { CircleLimit, Issue, IssueSpend, Settings, SpendEntry, SpendResult } from "../api/types";
import { Badge, type BadgeProps } from "../components/core/Badge";
import { Button } from "../components/core/Button";
import { Meter } from "../components/data/Meter";
import { Dialog } from "../components/feedback/Dialog";
import { Input } from "../components/forms/Input";
import { setQuery, useSearchParams } from "../router";
import { applyFilters, type FilterVariable, FilterRow, prefixed, valueCounts } from "../screens/filters";
import { DirButton, type SortDir } from "../screens/sort";
import { ErrorNote } from "../screens/states";
import { kitMono } from "../shell/kit";
import { keepOwnCase } from "../shell/productName";
import { kTokens, plural, SPEND_TITLE } from "./model";
import type { Templates } from "./PacketCard";

/** The spend poll: the server keeps each issue's figures for 60 s, and the list polls every 5 s like it. */
export const SPEND_POLL_MS = 5000;
/** The meter's scale in thousands of tokens (README §1b); a limit set above it stretches the scale to the limit. */
export const METER_MAX_K = 120;
/** The session history is a second list on the Issues screen: its URL keys carry this prefix (as a Board column's do). */
export const HISTORY_PREFIX = "hist.";
/** The URL key of the session history's order: `?hist.order=asc` oldest first; newest first when absent. */
export const HISTORY_KEY = HISTORY_PREFIX + "order";
/** Opens the one line shown while spend cannot be read; the brain's own message (naming its command) follows. */
export const SPEND_REFUSED = "Spend is not shown: ";
export const INVESTIGATE_ID = "investigate";
export const INVESTIGATE_NAME = "Investigate only";
export const NO_HISTORY = "No sessions have touched this issue yet";
export const NO_HISTORY_MATCH = "No entries match these filters";
/** The session history's Result chips (the standing rule, memory #384), as `?hist.result=worked on,verified`. */
export const HISTORY_RESULTS: FilterVariable<SpendEntry> = prefixed<SpendEntry>([{
  key: "result", label: "Result", field: "result",
  values: (["worked on", "verified", "still broken"] as const).map((r) => ({ value: r, label: r })),
}], HISTORY_PREFIX)[0] as FilterVariable<SpendEntry>;
export const NO_INVESTIGATE = "No Investigate only template in data/templates.json";

/** The hand-off's timeline node (README §1b): phosphor verified, danger still broken, lavender worked on. */
export const NODE_COLOR: Record<SpendResult, string> = { verified: "var(--phosphor)", "still broken": "var(--danger)", "worked on": "var(--lavender)" };
const RESULT_TONE: Record<SpendResult, NonNullable<BadgeProps["tone"]>> = { verified: "ok", "still broken": "danger", "worked on": "neutral" };

/** The Investigate only template: by its default id, else by its name (data/templates.json is edited by hand); null when there is none. */
export function investigateTemplate(templates: Templates): string | null {
  const list = templates.list ?? [];
  return (list.find((t) => t.id === INVESTIGATE_ID) ?? list.find((t) => t.name === INVESTIGATE_NAME))?.id ?? null;
}

/** The history in the URL's order: the server sends it newest first; `asc` turns it round. Equal times keep their order. */
export function orderHistory(entries: readonly SpendEntry[], dir: SortDir): SpendEntry[] {
  const at = (e: SpendEntry) => {
    const t = e.when ? Date.parse(e.when) : NaN;
    return Number.isNaN(t) ? null : t;
  };
  return [...entries].sort((a, b) => {
    const x = at(a), y = at(b);
    if (x === y) return 0;
    if (x === null) return 1;
    if (y === null) return -1;
    return dir === "asc" ? x - y : y - x;
  });
}

const pad = (n: number) => String(n).padStart(2, "0");

/** An ISO time as `YYYY-MM-DD HH:MM` in the browser's own zone; the text as it came when it cannot be read. */
export function localTime(iso: string | null): string {
  if (!iso) return "-";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()) + " " + pad(d.getHours()) + ":" + pad(d.getMinutes());
}

/** The one line while spend cannot be read (the screen's shared state): a warn mono line, not an error. */
export function SpendRefusedLine({ message, testId, style }: { message: string; testId: string; style?: React.CSSProperties }) {
  return <div data-testid={testId} style={{ ...kitMono, color: "var(--warn)", ...style }}>{SPEND_REFUSED}{keepOwnCase(message)}</div>;
}

/** `Limit: 3 attempts · 80k tokens` */
export function limitLabel(limit: CircleLimit): string {
  return "Limit: " + plural(limit.attempts, "attempt") + " · " + limit.tokens_k + "k tokens";
}

const whole = (text: string) => /^\d+$/.test(text.trim()) && Number(text) >= 1;

/** The project's circle limit (PUT /api/settings circle_limit): two whole numbers from 1. */
function LimitDialog({ project, limit, onClose, onSaved }: { project: string; limit: CircleLimit; onClose: () => void; onSaved: () => void }) {
  const [attempts, setAttempts] = React.useState(String(limit.attempts));
  const [tokens, setTokens] = React.useState(String(limit.tokens_k));
  const [error, setError] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const ok = whole(attempts) && whole(tokens);
  const save = async () => {
    if (busy || !ok) return;
    setBusy(true);
    try {
      await apiPut<Settings>("/api/settings", { circle_limit: { [project]: { attempts: Number(attempts), tokens_k: Number(tokens) } } });
      onSaved();
      onClose();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
      setBusy(false);
    }
  };
  const enter = (e: React.KeyboardEvent) => { if (e.key === "Enter") void save(); };
  return (
    <Dialog open title={"Circle limit · " + project} onClose={busy ? undefined : onClose} footer={<>
      <Button size="sm" variant="ghost" disabled={busy} onClick={onClose}>Cancel</Button>
      <Button size="sm" disabled={busy || !ok} onClick={() => void save()}>Save</Button>
    </>}>
      <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <span>An issue of this project is circling once it reaches either number. Tokens count the main sessions only.</span>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
          <Input label="Attempts" aria-label="Attempts" inputMode="numeric" value={attempts} disabled={busy} autoFocus
            error={whole(attempts) ? undefined : "a whole number from 1"} onChange={(e) => { setAttempts(e.target.value); setError(null); }} onKeyDown={enter} />
          <Input label="Tokens" aria-label="Tokens" inputMode="numeric" unit="k" value={tokens} disabled={busy}
            error={whole(tokens) ? undefined : "a whole number from 1"} onChange={(e) => { setTokens(e.target.value); setError(null); }} onKeyDown={enter} />
        </div>
        {error !== null && <span role="alert" data-testid="limit-error" style={{ color: "var(--danger)", fontSize: 13 }}>{keepOwnCase(error)}</span>}
      </div>
    </Dialog>
  );
}

/** One timeline entry: the node and its dashed connector, then the session id, time, tokens, result, summary and files. */
function HistoryEntry({ entry, last }: { entry: SpendEntry; last: boolean }) {
  return (
    <div data-testid="history-entry" data-result={entry.result} style={{ display: "grid", gridTemplateColumns: "18px minmax(0,1fr)", gap: 12 }}>
      <div style={{ display: "flex", flexDirection: "column", alignItems: "center" }}>
        <span data-testid="history-node" style={{ width: 10, height: 10, marginTop: 5, flex: "none", background: NODE_COLOR[entry.result] }}></span>
        {!last && <span data-testid="history-connector" style={{ flex: 1, width: 0, borderLeft: "2px dashed var(--purple)" }}></span>}
      </div>
      <div style={{ paddingBottom: 14, display: "flex", flexDirection: "column", gap: 4, minWidth: 0 }}>
        <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
          {/* no link target yet: Sessions is DASH-D1-030 */}
          <span data-testid="history-session" style={{ fontFamily: "var(--font-mono)", fontSize: 12, color: "var(--phosphor)", overflowWrap: "anywhere" }}>{entry.session ?? "Verify"}</span>
          <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)" }} title={entry.when ?? undefined}>
            {localTime(entry.when) + (entry.session !== null ? " · " + kTokens(entry.tokens) + "k" : "")}
          </span>
          <Badge tone={RESULT_TONE[entry.result]}>{entry.result}</Badge>
        </div>
        {entry.summary !== "" && <div style={{ fontSize: 13, overflowWrap: "anywhere" }}>{entry.summary}</div>}
        {entry.files.length > 0 && (
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            {entry.files.map((f) => <span key={f} style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--lavender)", border: "1px solid var(--border-soft)", padding: "1px 6px" }}>{f}</span>)}
          </div>
        )}
      </div>
    </div>
  );
}

/**
 * The session history (README §1b): the vertical timeline, newest first unless the URL says `hist.order=asc`,
 * with the Result chips (`hist.result=`, each counting every entry). The toggle and the chips write the URL
 * with replaceState, like every sort and filter (the standing rule, memory #384).
 */
function SessionHistory({ entries }: { entries: readonly SpendEntry[] }) {
  const query = useSearchParams();
  const dir: SortDir = query.get(HISTORY_KEY) === "asc" ? "asc" : "desc";
  const shown = orderHistory(applyFilters(entries, [HISTORY_RESULTS], query), dir);
  const text = { asc: "Oldest first", desc: "Newest first" };
  const other: SortDir = dir === "asc" ? "desc" : "asc";
  return (
    <div data-testid="session-history" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      <div style={{ display: "flex", gap: 10, alignItems: "center", justifyContent: "space-between", flexWrap: "wrap" }}>
        <span style={kitMono}>{"Session history · " + entries.length}</span>
        <span style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap", marginLeft: "auto" }}>
          {entries.length > 0 && <FilterRow variables={[HISTORY_RESULTS]} query={query} counts={{ [HISTORY_RESULTS.key]: valueCounts(entries, HISTORY_RESULTS) }} />}
          {entries.length > 1 && <DirButton dir={dir} text={text[dir]} otherText={text[other]} testId="history-dir" onToggle={() => setQuery({ [HISTORY_KEY]: other === "desc" ? null : other })} />}
        </span>
      </div>
      {entries.length === 0 && <div data-testid="no-history" style={{ ...kitMono, color: "var(--text-faint)", border: "1px dashed var(--border-soft)", padding: "10px 12px" }}>{NO_HISTORY}</div>}
      {entries.length > 0 && shown.length === 0 && <div data-testid="no-history-match" style={{ ...kitMono, color: "var(--text-faint)", border: "1px dashed var(--border-soft)", padding: "10px 12px" }}>{NO_HISTORY_MATCH}</div>}
      <div style={{ display: "flex", flexDirection: "column" }}>
        {shown.map((e, i) => <HistoryEntry key={(e.session ?? "note") + ":" + (e.when ?? "") + ":" + i} entry={e} last={i === shown.length - 1} />)}
      </div>
    </div>
  );
}

/**
 * Spend on an open issue (README §1b; rulings R-D30 as amended, R-D32 and the 7c rulings): the meter of
 * the main-session tokens against the project's limit (what circling compares), red once they reach it
 * (main_tokens >= tokens_k * 1000, the server's token rule), the full total and its subagent part beside it, the Limit control, the Going in circles? box
 * with the Investigate only button, and the session history. GET /api/issues/:id/spend, polled.
 * `spendRefused` is the screen's shared state: while it holds, the panel shows its line and polls nothing;
 * a 503 of its own is handed to the screen through `onSpendRefused`.
 */
export function IssueSpendPanel({ issue, templates, onTemplate, onLimitSaved, spendRefused, onSpendRefused }: {
  issue: Issue; templates: Templates; onTemplate: (id: string) => void; onLimitSaved: () => void;
  spendRefused: string | null; onSpendRefused: (message: string) => void;
}) {
  const poll = usePoll<IssueSpend>(spendRefused === null ? "/api/issues/" + encodeURIComponent(issue.id) + "/spend" : null, SPEND_POLL_MS);
  const [editing, setEditing] = React.useState(false);
  const { error } = poll;
  React.useEffect(() => {
    if (spendRefused === null && error?.status === 503) onSpendRefused(error.message);
  }, [error, spendRefused, onSpendRefused]);
  const spend = poll.data && Array.isArray(poll.data.history) ? poll.data : null;
  const investigate = investigateTemplate(templates);
  // a 503 is the screen's spend state, never an error here (it may still be held for one render)
  const shownError = error?.status === 503 ? null : error;
  // The Limit dialog keeps one place in the tree whatever the panel shows (the refused line, Loading after a switch,
  // the figures), so a switch of the spend state never closes it; it edits the limit of the last answer seen
  const last = React.useRef<IssueSpend | null>(null);
  if (spend !== null) last.current = spend;
  let body: React.ReactNode;
  if (spendRefused !== null) body = <SpendRefusedLine message={spendRefused} testId="issue-spend-refused" />;
  else if (spend === null) body = shownError ? <ErrorNote what="spend" error={shownError} /> : <span style={{ ...kitMono, color: "var(--text-faint)" }}>Loading spend…</span>;
  else body = <SpendBody spend={spend} error={shownError} investigate={investigate} onTemplate={onTemplate} onEditLimit={() => setEditing(true)} />;
  return (
    <div data-testid="issue-spend">
      {body}
      {editing && last.current !== null && (
        <LimitDialog project={issue.project} limit={last.current.limit} onClose={() => setEditing(false)} onSaved={() => { poll.refresh(); onLimitSaved(); }} />
      )}
    </div>
  );
}

/** The panel's figures: the meter, the total, the Limit control, the Going in circles? box and the history. */
function SpendBody({ spend, error, investigate, onTemplate, onEditLimit }: {
  spend: IssueSpend; error: ApiError | null; investigate: string | null; onTemplate: (id: string) => void; onEditLimit: () => void;
}) {
  const { limit } = spend;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      {error && <ErrorNote what="spend" error={error} />}
      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        {/* red on the server's token rule over the raw count (routes/issues.py circling), not on attempts: the meter measures tokens */}
        <Meter label={"Spend on this issue · " + plural(spend.attempts, "attempt")} value={Number(kTokens(spend.main_tokens))}
          max={Math.max(METER_MAX_K, limit.tokens_k)} limit={limit.tokens_k} over={spend.main_tokens >= limit.tokens_k * 1000} unit="k main tokens" />
        <div style={{ display: "flex", gap: 10, alignItems: "center", justifyContent: "space-between", flexWrap: "wrap" }}>
          <span data-testid="spend-total" title={SPEND_TITLE} style={{ fontFamily: "var(--font-mono)", fontSize: 12, color: "var(--text-muted)" }}>
            {kTokens(spend.tokens) + "k tokens in all · " + kTokens(spend.subagent_tokens) + "k by subagents · " + plural(spend.sessions, "session")}
          </span>
          <button type="button" data-testid="limit-control" title="Change this project's circle limit" onClick={onEditLimit}
            style={{ all: "unset", cursor: "pointer", ...kitMono, color: "var(--text-faint)" }}>{limitLabel(limit)}</button>
        </div>
        {spend.circling && (
          <div data-testid="circling-box" style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap", border: "2px dashed var(--warn)", padding: "8px 12px" }}>
            <Badge tone="warn" dot>Going in circles?</Badge>
            <span style={{ fontSize: 13, color: "var(--text-body)" }}>
              {plural(spend.attempts, "attempt") + " and " + kTokens(spend.main_tokens) + "k main tokens. Try \u201cInvestigate only\u201d before another fix."}
            </span>
            <Button size="sm" variant="secondary" disabled={investigate === null} title={investigate === null ? NO_INVESTIGATE : undefined}
              onClick={() => { if (investigate !== null) onTemplate(investigate); }}>Use Investigate only</Button>
          </div>
        )}
      </div>
      <SessionHistory entries={spend.history} />
    </div>
  );
}
