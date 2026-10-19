import * as React from "react";
import { Plus } from "lucide-react";
import type { Capture, Issue } from "../api/types";
import { Badge } from "../components/core/Badge";
import { Button } from "../components/core/Button";
import { Select } from "../components/forms/Select";
import { Icon } from "../components/Icon";
import { heldBy } from "../issues/model";
import { navigate } from "../router";
import { kitMono } from "../shell/kit";
import { ClBlock, Inline } from "./blocks";
import type { Mark, MarkState } from "./export";
import { ADD_FINDING, boardHref, CHOOSE_TICKET, findingTarget, NO_TICKET_LINE, targetLine } from "./finding";
import type { ChecklistDoc, ChecklistItem } from "./parse";

export const NO_SHOT = "No screenshot";

/**
 * Add finding with screenshot on a failed step (DASH-D1-009 F29, ruling R-D51): the finding goes to
 * the ticket the step refers to, with the chosen capture or none.
 */
export interface LogIssue {
  /** The checklist's project, for the chip of an issue logged before F29; null for a local file. */
  project: string | null;
  /** The parsed checklist: a step's section heading is read from it (findingTarget). */
  doc: ChecklistDoc;
  /** The checklist's own tickets (the file route's finding_tickets); none for a local file. */
  candidates: readonly string[];
  /** Every capture, newest first (the ones no issue holds are offered: heldBy); null while unknown. */
  captures: Capture[] | null;
  /** Every issue, for who holds each capture (heldBy: its link, else an open issue's write-up); none while unknown. */
  issues: readonly Issue[];
  /** Add the step's finding to `ticket`, with the chosen capture or none. */
  onLog: (item: ChecklistItem, ticket: string, capture: string | null) => Promise<void>;
}

/** The Issues screen with `id` open, in `project`. */
export function issueHref(project: string, id: string): string {
  return "/review/issues?project=" + encodeURIComponent(project) + "&id=" + encodeURIComponent(id);
}

const chipLink = (href: string, label: string, chip: React.ReactNode) => (
  <a href={href} aria-label={label} onClick={(e) => { e.preventDefault(); navigate(href); }} style={{ all: "unset", cursor: "pointer", alignSelf: "flex-start" }}>{chip}</a>
);

/**
 * The failed step's finding: once added (the mark's `issue` and `finding`), a chip `<ticket> · F<n>`
 * opening the ticket on the Board; a mark with an issue and no finding (logged before F29) keeps its
 * chip to the Issues screen. Otherwise the capture select (the captures no issue holds, heldBy, the
 * newest by default), Add finding with screenshot, and under it the target and why (findingTarget),
 * a Ticket select with no default when the user must choose (the button off until one is), or the
 * line that the checklist names no ticket (the button off).
 */
function StepIssue({ item, issue, finding, log }: { item: ChecklistItem; issue: string | undefined; finding: number | undefined; log: LogIssue | undefined }) {
  const [picked, setPicked] = React.useState<string | null | undefined>(undefined);
  const [chosen, setChosen] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  if (issue && finding !== undefined) {
    return chipLink(boardHref(issue), "Open ticket " + issue, <Badge tone="accent" dot data-testid="step-issue">{issue + " · F" + finding}</Badge>);
  }
  if (issue) {
    const href = log && log.project !== null ? issueHref(log.project, issue) : null;
    const chip = <Badge tone="accent" dot data-testid="step-issue">{issue}</Badge>;
    return href ? chipLink(href, "Open issue " + issue, chip) : <span style={{ alignSelf: "flex-start" }}>{chip}</span>;
  }
  if (!log) return null;
  const target = findingTarget(log.doc, item, log.candidates);
  const ticket = target.kind === "named" ? target.ticket : target.kind === "choose" && target.candidates.includes(chosen) ? chosen : null;
  const free = (log.captures ?? []).filter((c) => heldBy(c, log.issues) === null);
  // the newest unassigned capture until the user picks; a pick that left the inbox falls back to it
  const shot = picked === null ? null : free.some((c) => c.id === picked) ? picked as string : free[0]?.id ?? null;
  const go = async () => {
    if (ticket === null) return;
    setBusy(true);
    try {
      await log.onLog(item, ticket, shot);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      <div style={{ display: "flex", gap: 10, alignItems: "flex-end", flexWrap: "wrap" }}>
        {free.length > 0 && (
          <div style={{ flex: "0 1 auto", minWidth: 0 }}>
            <Select aria-label={"Screenshot for " + item.id} value={shot ?? ""} disabled={busy} onChange={(e) => setPicked(e.target.value || null)}
              options={[{ value: "", label: NO_SHOT }, ...free.map((c) => ({ value: c.id, label: c.name }))]} />
          </div>
        )}
        <Button size="sm" variant="secondary" icon={<Icon icon={Plus} size={14} />} disabled={busy || ticket === null} onClick={() => void go()}>{ADD_FINDING}</Button>
      </div>
      {target.kind === "named" && <span data-testid="finding-target" style={{ ...kitMono, color: "var(--text-label)" }}>{targetLine(target.ticket, target.why)}</span>}
      {target.kind === "none" && <span data-testid="finding-target" style={{ ...kitMono, color: "var(--text-label)" }}>{NO_TICKET_LINE}</span>}
      {target.kind === "choose" && (
        <div style={{ flex: "0 1 auto", minWidth: 0, maxWidth: 320 }}>
          <Select label="Ticket" aria-label={"Ticket for " + item.id} value={ticket ?? ""} disabled={busy} onChange={(e) => setChosen(e.target.value)}
            options={[{ value: "", label: CHOOSE_TICKET }, ...target.candidates.map((id) => ({ value: id, label: id }))]} />
        </div>
      )}
    </div>
  );
}

export interface StepCardProps {
  item: ChecklistItem;
  mark: Mark | undefined;
  /** Merge a change into this step's mark. */
  setMark: (id: string, patch: Partial<Mark>) => void;
  /** A completed checklist: the toggle and the evidence cannot change. */
  readOnly?: boolean;
  /** Add finding with screenshot on a failed step; absent where none can be added (read only). */
  logIssue?: LogIssue;
  /**
   * The card is the step's place on the page (the index scrolls to its `cl-<id>`). False for a copy
   * shown elsewhere (the reviewed.md preview): no element id, test id `twin-step-<id>`. @default true
   */
  anchor?: boolean;
}

const OPTIONS: { v: Exclude<MarkState, null>; label: string; bg: string }[] = [
  { v: "pass", label: "Pass", bg: "var(--ok)" },
  { v: "fail", label: "Fail", bg: "var(--danger)" },
];

/** How many rows the evidence box of a step that is not failed may grow to as lines are typed. */
const EVIDENCE_MAX_ROWS = 12;

/**
 * A step card (ClItem in ReviewChecklist.jsx): id chip, title, the tri-state PASS / FAIL toggle
 * (click the lit one again to clear), the step's blocks, and the evidence textarea, shown on every
 * step (memory #415: a value is noted without failing the step). On FAIL it is labelled WHAT YOU
 * SAW, with Add finding with screenshot or, once added, the finding's chip (DASH-D1-009 F29);
 * otherwise it is labelled EVIDENCE and starts two rows tall, growing with the lines typed. Read
 * only, it is shown only on a failed step or one with evidence.
 */
export function StepCard({ item, mark, setMark, readOnly = false, logIssue, anchor = true }: StepCardProps) {
  const st = mark?.state ?? null;
  const seen = mark?.seen ?? "";
  const showEvidence = !readOnly || st === "fail" || seen !== "";
  const rows = st === "fail" ? undefined : Math.min(Math.max(seen.split("\n").length, 2), EVIDENCE_MAX_ROWS);
  const idBg = st === "pass" ? "var(--ok)" : st === "fail" ? "var(--danger)" : "var(--ink-1)";
  const tone = st === "fail" ? "var(--danger)" : "var(--border-soft)";
  const seenId = (anchor ? "seen-" : "twin-seen-") + item.id;
  return (
    <div id={anchor ? "cl-" + item.id : undefined} data-testid={(anchor ? "step-" : "twin-step-") + item.id} style={{ background: "var(--surface-card)", border: "2px solid var(--border-default)", boxShadow: st ? "none" : "var(--shadow-plate-sm)" }}>
      <div style={{ display: "flex", gap: 12, alignItems: "flex-start", padding: "12px 14px" }}>
        <span style={{ flex: "none", minWidth: 30, height: 22, padding: "0 5px", boxSizing: "border-box", display: "grid", placeItems: "center", background: idBg, color: "var(--screen)", fontFamily: "var(--font-mono)", fontSize: 11, fontWeight: 600 }}>{item.id}</span>
        <div style={{ flex: 1, minWidth: 0, fontWeight: 600, fontSize: 14.5, lineHeight: 1.4, paddingTop: 1, textWrap: "pretty" }}><Inline text={item.title} /></div>
        <div role="group" aria-label={item.id + " result"} style={{ display: "flex", border: "1px solid var(--border-soft)", flex: "none" }}>
          {OPTIONS.map((o, k) => {
            const on = st === o.v;
            return <button key={o.v} aria-pressed={on} disabled={readOnly} onClick={() => setMark(item.id, { state: on ? null : o.v })} style={{ all: "unset", cursor: readOnly ? "default" : "pointer", padding: "4px 10px", fontFamily: "var(--font-mono)", fontSize: 10.5, fontWeight: 500, letterSpacing: "var(--tracking-label)", textTransform: "uppercase", background: on ? o.bg : "var(--surface-card)", color: on ? "var(--screen)" : "var(--text-muted)", borderLeft: k ? "1px solid var(--border-soft)" : 0 }}>{o.label}</button>;
          })}
        </div>
      </div>
      {item.blocks.length > 0 && <div style={{ padding: "0 14px 14px 56px", display: "flex", flexDirection: "column", gap: 10 }}>{item.blocks.map((b, i) => <ClBlock key={i} b={b} />)}</div>}
      {showEvidence && (
        <div style={{ borderTop: "1px solid var(--border-soft)", padding: st === "fail" ? "12px 14px 14px 56px" : "8px 14px 10px 56px", display: "flex", flexDirection: "column", gap: st === "fail" ? 8 : 6, background: st === "fail" ? "var(--danger-soft)" : "transparent" }}>
          <label htmlFor={seenId} style={{ ...kitMono, color: st === "fail" ? "var(--danger)" : "var(--text-label)" }}>{st === "fail" ? "What you saw" : "Evidence"}</label>
          <textarea id={seenId} value={seen} readOnly={readOnly} rows={rows} onChange={(e) => setMark(item.id, { seen: e.target.value })} placeholder="Paste the output or describe it" style={{ width: "100%", boxSizing: "border-box", minHeight: st === "fail" ? 64 : undefined, resize: "vertical", padding: "8px 12px", background: "var(--surface-card)", border: "1px solid " + tone, fontFamily: "var(--font-mono)", fontSize: 12.5, lineHeight: 1.5, color: "var(--text-body)", outline: "none" }}></textarea>
          {st === "fail" && <StepIssue item={item} issue={mark?.issue} finding={mark?.finding} log={readOnly ? undefined : logIssue} />}
        </div>
      )}
    </div>
  );
}
