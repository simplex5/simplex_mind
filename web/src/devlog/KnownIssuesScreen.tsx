import * as React from "react";
import { Copy } from "lucide-react";
import { usePoll } from "../api";
import type { DevlogAnswer } from "../api/types";
import { Badge } from "../components/core/Badge";
import { Button } from "../components/core/Button";
import { Icon } from "../components/Icon";
import { statusLabel, STATUS_TONE } from "../issues/model";
import { useScrollMemory, useSearchParams } from "../router";
import { applyFilters, FilterRow } from "../screens/filters";
import { sortItems, SortControls } from "../screens/sort";
import { ListState } from "../screens/states";
import { useCopyRich } from "../shell/copy";
import { kitMono } from "../shell/kit";
import { TopBar } from "../shell/TopBar";
import { TicketLink } from "./DevlogScreen";
import { devlogMarkdown, ISSUE_SORTS, issueFilters, markdownHtml, projectFilter, type IssueRow } from "./model";

export const EMPTY_LINE = "No known issues: no project has an unresolved bug or improvement ticket.";
export const NO_MATCH = "No known issue matches the filters.";

const MONO: React.CSSProperties = { fontFamily: "var(--font-mono)", fontSize: 11 };

/**
 * Review › Known issues (DASH-D2-003): every project's unresolved bug and improvement tickets (open, in
 * progress, blocked), from its tickets.db. The view is the URL: `project=`, `type=`, `status=`,
 * `priority=` the chips, `sort=`/`dir=` the sort. Copy puts the rows shown on the clipboard.
 */
export function KnownIssuesScreen() {
  const query = useSearchParams();
  const copyRich = useCopyRich();
  const { data, error } = usePoll<DevlogAnswer>("/api/devlog", 5000);
  const all: IssueRow[] = (data && Array.isArray(data.projects) ? data.projects : []).flatMap((p) => p.known.map((k) => ({ ...k, project: p.project })));
  const vars = [projectFilter<IssueRow>([...new Set(all.map((r) => r.project))], query), ...issueFilters(all, query)].filter((v) => v.values.length > 0);
  const rows = sortItems(applyFilters(all, vars, query), query, ISSUE_SORTS);
  const main = useScrollMemory<HTMLElement>("known-issues", data !== null);
  const paste = devlogMarkdown([], rows, false);
  return (
    <>
      <TopBar crumbs={["simplex_mind", "Known issues"]} />
      <div style={{ padding: "14px 20px", display: "flex", gap: 18, alignItems: "center", flexWrap: "wrap", borderBottom: "1px solid var(--border-soft)" }}>
        <FilterRow variables={vars} query={query} />
        <div style={{ width: 220, display: "flex" }}><SortControls options={ISSUE_SORTS} query={query} compact name="issues" /></div>
        <Button size="sm" variant="secondary" icon={<Icon icon={Copy} size={14} />} data-testid="copy-issues" disabled={rows.length === 0}
          title="The known issues shown, without ticket ids" onClick={() => void copyRich(markdownHtml(paste), paste, "Known issues copied")}>Copy shown</Button>
      </div>
      <main ref={main} data-testid="known-issues" style={{ flex: 1, minHeight: 0, overflow: "auto", padding: 20, display: "flex", flexDirection: "column" }}>
        {data && data.errors.map((e, i) => <span key={i} data-testid="devlog-error" style={{ ...MONO, color: "var(--danger)" }}>{e.project + ": " + e.error}</span>)}
        <ListState what="known issues" data={data} error={error} empty={EMPTY_LINE} count={all.length} />
        {all.length > 0 && rows.length === 0 && <span data-testid="none-match" style={{ ...kitMono, color: "var(--text-faint)" }}>{NO_MATCH}</span>}
        {rows.map((r) => (
          <div key={r.id} data-testid={"issue-" + r.id} style={{ display: "flex", gap: 12, alignItems: "center", padding: "7px 0", borderBottom: "1px solid var(--border-hair)" }}>
            <span style={{ ...kitMono, width: 130, textTransform: "none" }}>{r.project}</span>
            <Badge tone={STATUS_TONE[r.status]} data-testid="issue-status">{statusLabel(r.status)}</Badge>
            <span style={{ ...kitMono, color: "var(--text-faint)", width: 90 }}>{r.ticket_type}</span>
            <TicketLink id={r.id} />
            <span style={{ fontSize: 13.5, flex: 1, minWidth: 0, overflowWrap: "anywhere" }}>{r.title}</span>
            <span data-testid="issue-priority" style={kitMono}>{r.priority}</span>
          </div>
        ))}
      </main>
    </>
  );
}
