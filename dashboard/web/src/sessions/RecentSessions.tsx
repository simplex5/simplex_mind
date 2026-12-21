import * as React from "react";
import { usePoll } from "../api";
import type { Session, SessionList } from "../api/types";
import { Badge } from "../components/core/Badge";
import { Card } from "../components/core/Card";
import { Meter } from "../components/data/Meter";
import { navigate, useSearchParams } from "../router";
import { FilterRow } from "../screens/filters";
import { sortItems, SortControls } from "../screens/sort";
import { ListState } from "../screens/states";
import { kitMono } from "../shell/kit";
import { localTime } from "../shell/time";
import { kTokens, POLL_MS, projectCounts, projectFilter, RECENT_PREFIX, RECENT_SORTS, recentPath, shortId, STATUS_LABEL, STATUS_TONE, tokens, tokensTitle } from "./model";

const mono: React.CSSProperties = { fontFamily: "var(--font-mono)", fontSize: 12, color: "var(--text-muted)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" };
const COLUMNS = "80px minmax(0,1fr) 130px 130px 70px minmax(0,150px) 90px";
const PROJECT_KEY = RECENT_PREFIX + "project";

/** The session's link: the Sessions page with it open. */
export const sessionHref = (id: string): string => "/sessions?id=" + encodeURIComponent(id);

/** A label that ellipsises inside the Meter's flex head (a one-column minmax(0,1fr) grid has no min-content width). */
function Clip({ children }: { children: React.ReactNode }) {
  return <span style={{ display: "grid", gridTemplateColumns: "minmax(0, 1fr)" }}><span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{children}</span></span>;
}

function Row({ s, first }: { s: Session; first: boolean }) {
  const href = sessionHref(s.id);
  return (
    <a href={href} data-testid={"recent-" + s.id} onClick={(e) => { e.preventDefault(); navigate(href); }}
      style={{ display: "grid", gridTemplateColumns: COLUMNS, gap: 16, alignItems: "center", padding: "10px 14px", borderTop: first ? 0 : "1px solid var(--border-hair)", color: "inherit", textDecoration: "none", cursor: "pointer" }}>
      <span style={{ ...mono, color: "var(--text-faint)" }} title={s.id}>{shortId(s.id)}</span>
      <span style={{ fontWeight: 500, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", color: "var(--text-bright)" }} title={s.title}>{s.title}</span>
      <span style={mono}>{s.project ?? "no project"}</span>
      <span style={mono}>{localTime(s.started)}</span>
      <span style={mono} title={tokensTitle(s.tokens, s.total_tokens)}>{tokens(s.tokens)}</span>
      <span style={mono} title={s.tickets.join(", ")}>{s.tickets.length ? s.tickets.join(" · ") : "—"}</span>
      <span><Badge tone={STATUS_TONE[s.status]} dot>{STATUS_LABEL[s.status]}</Badge></span>
    </a>
  );
}

/**
 * The Overview's recent sessions (DASH-D1-033): the last RECENT_ROWS sessions of the chosen projects,
 * automated ones (no user prompt) left out, with how many fell among these rows (`hidden_here`),
 * (`?rs.project=`), in the table's own sort (`?rs.sort=&rs.dir=`, over the rows shown), each a link to
 * the session; then a context-budget meter per session: its largest context against its window.
 */
export function RecentSessions() {
  const query = useSearchParams();
  const list = usePoll<SessionList>(recentPath(query), POLL_MS);
  const [last, setLast] = React.useState<SessionList | null>(null);
  React.useEffect(() => { if (list.data) setLast(list.data); }, [list.data]);
  const known = list.data ?? last;
  const rows = sortItems(list.data?.sessions ?? [], query, RECENT_SORTS, RECENT_PREFIX);
  const view = <a href="/sessions" onClick={(e) => { e.preventDefault(); navigate("/sessions"); }} style={{ color: "inherit" }}>View all →</a>;
  return (
    <>
      <Card data-testid="recent-sessions" label="Recent sessions" labelRight={view} padded={false}>
        <div style={{ display: "flex", gap: 16, alignItems: "flex-end", justifyContent: "space-between", flexWrap: "wrap", padding: "10px 14px", borderBottom: "1px solid var(--border-hair)" }}>
          <FilterRow variables={[projectFilter(known, query, PROJECT_KEY)]} query={query} counts={projectCounts(known, PROJECT_KEY)} />
          {/* compact: the project cards above already have the screen's one "Sort" field */}
          <div style={{ width: 200, display: "flex" }}><SortControls options={RECENT_SORTS} query={query} prefix={RECENT_PREFIX} compact name="recent sessions" /></div>
        </div>
        <div style={{ padding: rows.length ? 0 : "10px 14px" }}>
          {list.data?.notice
            ? <span data-testid="recent-notice" style={{ ...kitMono, color: "var(--text-faint)", textTransform: "none" }}>{list.data.notice}</span>
            : <ListState what="sessions" data={list.data} error={list.error} empty="No sessions match" count={rows.length} />}
          {rows.map((s, i) => <Row key={s.id} s={s} first={i === 0} />)}
        </div>
        {list.data && list.data.hidden_here > 0 && (
          <div data-testid="recent-hidden" style={{ ...mono, color: "var(--text-faint)", fontSize: 11, padding: "8px 14px", borderTop: "1px solid var(--border-hair)" }}>
            {list.data.hidden_here + " automated " + (list.data.hidden_here === 1 ? "session" : "sessions") + " (no user prompt) left out among these"}
          </div>
        )}
      </Card>
      <Card quiet label="Context budget" data-testid="context-budget">
        {rows.length === 0
          ? <span style={{ ...kitMono, color: "var(--text-faint)" }}>No sessions</span>
          : (
            <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(2,minmax(0,1fr))", gap: 24 }}>
                {rows.map((s) => (
                  <div key={s.id} data-testid={"budget-" + s.id}><Meter label={<Clip>{shortId(s.id) + " · " + s.title}</Clip>} value={kTokens(s.context)} max={kTokens(s.window)} unit="k" /></div>
                ))}
              </div>
              <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)" }}>
                Each session's largest context (input and cache of one response) against its window: 200k, or 1M once a response was larger. The window itself is not recorded.
              </span>
            </div>
          )}
      </Card>
    </>
  );
}
