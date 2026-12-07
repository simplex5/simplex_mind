import * as React from "react";
import { ChevronDown, ChevronUp, Copy, Send } from "lucide-react";
import type { Capture, Issue, IssueProject } from "../api/types";
import { Badge } from "../components/core/Badge";
import { Button } from "../components/core/Button";
import { Dialog } from "../components/feedback/Dialog";
import { Checkbox } from "../components/forms/Checkbox";
import { Select } from "../components/forms/Select";
import { Icon } from "../components/Icon";
import { kitMono } from "../shell/kit";
import { useCopy } from "../shell/copy";
import { useBatchContexts } from "./CapturedContext";
import { SEVERITIES, SEVERITY_TONE } from "./model";
import { batchBody, BATCH_LINE, SEND_LATER } from "./packet";
import { chosenTemplate, type Templates, TemplateSelect, wrapped } from "./PacketCard";

export const BATCH_TITLE = "Send open issues to Claude Code";
export const NO_OPEN_ISSUES = "No open issues in this list";
export const BATCH_CONTEXT_LOADING = "Reading captured context…";
/** Opens the line naming the issues whose captured context could not be read; their packets go without it. */
export const BATCH_CONTEXT_FAILED = "Captured context could not be read for ";
/** Wide enough for Cancel, Copy N in this order and Send N in this order side by side (ruling R-D28). */
export const BATCH_WIDTH = "min(640px, 94vw)";

/** The batch's sorts (ruling R-D28): each re-sorts the rows once when chosen; the user reorders by hand after. */
export type BatchSort = "severity" | "reported";
export const BATCH_SORTS: readonly { value: BatchSort; label: string }[] = [
  { value: "severity", label: "Severity" },
  { value: "reported", label: "Date reported" },
];

/**
 * `ids` of `issues` sorted by `sort`, keeping their present order among equals: Severity is most
 * severe first (an unknown severity last), Date reported newest first, as the Issues list's default.
 */
export function sortBatch(ids: readonly string[], issues: ReadonlyMap<string, Issue>, sort: BatchSort): string[] {
  const rank = (i: Issue | undefined) => (i?.severity ? SEVERITIES.indexOf(i.severity) : SEVERITIES.length);
  const at = (i: Issue | undefined) => i?.created_at ?? "";
  return ids.map((id, k) => ({ id, k, i: issues.get(id) }))
    .sort((a, b) => (sort === "severity" ? rank(a.i) - rank(b.i) : at(b.i).localeCompare(at(a.i))) || a.k - b.k)
    .map(({ id }) => id);
}

/** The open issues of `shown`, most severe first, keeping the list's order within a severity (an unknown severity last). */
export function batchOrder(shown: readonly Issue[]): string[] {
  const open = shown.filter((i) => i.status === "open");
  return sortBatch(open.map((i) => i.id), new Map(open.map((i) => [i.id, i])), "severity");
}

const arrow: React.CSSProperties = { all: "unset", cursor: "pointer", display: "grid" };

/**
 * Send open to Claude (README §1b, IssueExtras.jsx BatchSendDialog): the open issues of the list as it
 * is shown (its filters kept), pre-sorted by severity, each with an include checkbox and up and down,
 * numbered in send order; a Sort select (Severity, Date reported) that re-sorts once when changed,
 * after which up and down reorder by hand (ruling R-D28); the Template select; Cancel, Copy N in this
 * order, which copies the batch packet, and Send N in this order, disabled until the Claude runner
 * exists (ruling R-D19). Opening it again starts from the list as it is then. Each packet carries its
 * screenshot's captured context when that issue's Include in packet switch is on (useBatchContexts);
 * Copy waits until those are read.
 */
export function BatchDialog({ shown, projects, captures = null, templates, templateId, onClose }: {
  shown: readonly Issue[]; projects: readonly IssueProject[]; captures?: readonly Capture[] | null; templates: Templates; templateId: string; onClose: () => void;
}) {
  const copy = useCopy();
  const [order, setOrder] = React.useState<string[]>(() => batchOrder(shown));
  const [left, setLeft] = React.useState<ReadonlySet<string>>(() => new Set());
  const [tpl, setTpl] = React.useState(templateId);
  const [sort, setSort] = React.useState<BatchSort>("severity");
  const byId = new Map(shown.map((i) => [i.id, i]));
  // an issue that left the list or is no longer open since the dialog opened drops out
  const rows = order.map((id) => byId.get(id)).filter((i): i is Issue => i !== undefined && i.status === "open");
  const chosen = rows.filter((i) => !left.has(i.id));
  const n = chosen.length;
  const contexts = useBatchContexts(rows, captures);
  const move = (k: number, d: number) => {
    const j = k + d;
    if (j < 0 || j >= rows.length) return;
    const next = rows.map((i) => i.id);
    [next[k], next[j]] = [next[j] as string, next[k] as string];
    setOrder(next);
  };
  const include = (id: string, on: boolean) => {
    const next = new Set(left);
    if (on) next.delete(id);
    else next.add(id);
    setLeft(next);
  };
  const text = () => wrapped(chosenTemplate(templates, tpl), batchBody(chosen, projects, contexts.included));
  const resort = (next: BatchSort) => {
    setSort(next);
    setOrder(sortBatch(rows.map((i) => i.id), byId, next));
  };
  return (
    <Dialog open title={BATCH_TITLE} onClose={onClose} width={BATCH_WIDTH} footer={<>
      <Button size="sm" variant="ghost" onClick={onClose}>Cancel</Button>
      <Button size="sm" variant="secondary" icon={<Icon icon={Copy} size={14} />} disabled={n === 0 || contexts.loading}
        onClick={() => { void copy(text(), n === 1 ? "Packet of 1 issue copied" : `Packet of ${n} issues copied`); }}>{`Copy ${n} in this order`}</Button>
      <Button size="sm" icon={<Icon icon={Send} size={14} />} disabled title={SEND_LATER}>{`Send ${n} in this order`}</Button>
    </>}>
      <div data-testid="batch" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <div style={{ display: "grid", gridTemplateColumns: "minmax(0,1fr) minmax(0,1fr)", gap: 12 }}>
          <TemplateSelect templates={templates} value={tpl} onChange={setTpl} />
          <Select label="Sort" aria-label="Sort" value={sort} options={[...BATCH_SORTS]} onChange={(e) => resort(e.target.value as BatchSort)} />
        </div>
        <div style={kitMono}>{"Order · sorted by " + (sort === "severity" ? "severity" : "date reported") + ", then yours"}</div>
        {rows.length === 0 && <div style={{ ...kitMono, color: "var(--text-faint)" }}>{NO_OPEN_ISSUES}</div>}
        {rows.length > 0 && (
          <ol style={{ margin: 0, padding: 0, listStyle: "none", border: "1px solid var(--border-soft)", maxHeight: 360, overflow: "auto" }}>
            {rows.map((i, k) => {
              const on = !left.has(i.id);
              return (
                <li key={i.id} data-testid="batch-row" data-id={i.id} style={{ display: "grid", gridTemplateColumns: "auto 26px minmax(0,1fr) auto auto", gap: 10, alignItems: "center", padding: "8px 10px", borderTop: k ? "1px solid var(--border-hair)" : 0, opacity: on ? 1 : 0.5 }}>
                  <Checkbox aria-label={"Include " + i.id} checked={on} onChange={(e) => include(i.id, e.target.checked)} />
                  <span data-testid="batch-number" style={{ fontFamily: "var(--font-display)", fontSize: 20, color: "var(--phosphor)", lineHeight: 1 }}>{on ? chosen.indexOf(i) + 1 + "." : "-"}</span>
                  <span style={{ fontSize: 13.5, minWidth: 0, overflowWrap: "anywhere" }}>
                    <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)", marginRight: 8 }}>{i.id}</span>{i.title || "Untitled issue"}
                  </span>
                  {i.severity ? <Badge tone={SEVERITY_TONE[i.severity]}>{i.severity}</Badge> : <span />}
                  <span style={{ display: "flex", gap: 2, color: "var(--text-faint)" }}>
                    <button type="button" aria-label={"Move " + i.id + " up"} onClick={() => move(k, -1)} style={arrow}><Icon icon={ChevronUp} size={14} /></button>
                    <button type="button" aria-label={"Move " + i.id + " down"} onClick={() => move(k, 1)} style={arrow}><Icon icon={ChevronDown} size={14} /></button>
                  </span>
                </li>
              );
            })}
          </ol>
        )}
        {contexts.loading && <div data-testid="batch-context-loading" style={{ ...kitMono, color: "var(--text-faint)" }}>{BATCH_CONTEXT_LOADING}</div>}
        {contexts.failed.length > 0 && <div data-testid="batch-context-failed" style={{ ...kitMono, color: "var(--warn)" }}>{BATCH_CONTEXT_FAILED + contexts.failed.join(", ")}</div>}
        <div style={{ fontSize: 13, color: "var(--text-muted)" }}>{"Sent as one prompt: \"" + BATCH_LINE + "\""}</div>
      </div>
    </Dialog>
  );
}
