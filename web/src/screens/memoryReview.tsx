import * as React from "react";
import { Check, Pencil, Trash2, X } from "lucide-react";
import type { ReviewItem } from "../api/types";
import { Badge } from "../components/core/Badge";
import { Button } from "../components/core/Button";
import { Card } from "../components/core/Card";
import { Tag } from "../components/core/Tag";
import { SpecTable } from "../components/data/SpecTable";
import { RequiredMark } from "../components/forms/Input";
import { Icon } from "../components/Icon";
import { TAKEN, takenBands } from "../captures/model";
import { navigate } from "../router";
import { sessionHref } from "../sessions/RecentSessions";
import { shortId } from "../sessions/model";
import { kitMono } from "../shell/kit";
import { localTime } from "../shell/time";
import { applyFilters, prefixed, type FilterVariable } from "./filters";
import { band, IMPORTANCE_BANDS, MEMORY_TYPES, recallLine, type RecallOf } from "./memoryModel";
import { monoArea, Refusal } from "./memoryDialogs";
import { compareBy, sortItems, type SortOption } from "./sort";

// Memory's Needs review (DASH-D1-034, ruling R-D39): the memories Claude saved that the user has not
// marked Correct yet, and the distiller's pending candidates, read from GET /api/memory/review.

/** `?view=review` shows Needs review. */
export const REVIEW_VIEW = "review";
/** The list's chips and sort live under `r.` (`?r.type=fact&r.sort=importance`), apart from All entries' own. */
export const REVIEW_PREFIX = "r.";
/** A candidate's `?id=` is `c-<its id>`; a memory's is its number, as in All entries. */
export const CANDIDATE_PREFIX = "c-";
/** The reason Wrong archives with when the user gives none. */
export const WRONG_REASON = "marked wrong in Needs review";

export const itemKey = (item: ReviewItem): string => (item.kind === "candidate" ? CANDIDATE_PREFIX + item.id : String(item.id));

const monoSmall: React.CSSProperties = { fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)" };

/**
 * Needs review's filter variables, under REVIEW_PREFIX: Source (a memory or a distiller candidate),
 * Type, Scope (global, every scope an item names, and any scope the URL has chosen, so a chip whose
 * last item left stays on to be taken off), Importance band and Date written (the Captures' Taken
 * bands, by local days before `now`).
 */
export function reviewFilters(items: readonly ReviewItem[], query: URLSearchParams, now: Date): FilterVariable<ReviewItem>[] {
  const chosen = (query.get(REVIEW_PREFIX + "scope") ?? "").split(",").map((v) => v.trim()).filter(Boolean);
  const named = [...new Set(items.map((i) => i.scope))].filter((s) => s !== "global").sort();
  const scopes = [...new Set(["global", ...named, ...chosen])];
  return prefixed<ReviewItem>([
    { key: "source", label: "Source", field: "kind", values: [{ value: "memory", label: "Memory" }, { value: "candidate", label: "Distiller candidate" }] },
    { key: "type", label: "Type", field: "type", values: MEMORY_TYPES.map((t) => ({ value: t, label: t })) },
    { key: "scope", label: "Scope", field: "scope",
      values: scopes.map((s) => (s === "global" ? { value: s, label: s } : { value: s, label: s, ownCase: true })) },
    { key: "imp", label: "Importance", field: "importance", values: IMPORTANCE_BANDS.map((b) => ({ value: b.value, label: b.value })), bucket: band },
    { key: "written", label: "Date written", field: "written_at", values: TAKEN.map((t) => ({ value: t.value, label: t.label })),
      bucket: (raw) => (typeof raw === "string" ? takenBands(raw, now) : null) },
  ], REVIEW_PREFIX);
}

const memoryNumber = (i: ReviewItem): number | null => (i.kind === "memory" ? Number(i.id) : null);
const candidateId = (i: ReviewItem): string | null => (i.kind === "candidate" ? String(i.id) : null);

/** Needs review's sorts (`?r.sort=&r.dir=`): Date written (the default, newest first) and Importance. */
export const REVIEW_SORTS: readonly SortOption<ReviewItem>[] = [
  { value: "written", label: "Date written", asc: "Oldest first", desc: "Newest first", defaultDir: "desc",
    compare: compareBy<ReviewItem>((i) => i.written_at, memoryNumber, candidateId) },
  { value: "importance", label: "Importance", asc: "Least first", desc: "Most first", defaultDir: "desc",
    compare: compareBy<ReviewItem>((i) => i.importance, (i) => i.written_at, memoryNumber, candidateId) },
];

/** The items the URL's search (`q`, case-blind), chips and sort let through, in its order. */
export function reviewRows(items: readonly ReviewItem[], query: URLSearchParams, variables: readonly FilterVariable<ReviewItem>[]): ReviewItem[] {
  const needle = (query.get("q") ?? "").trim().toLowerCase();
  const found = needle ? items.filter((i) => i.content.toLowerCase().includes(needle)) : items;
  return sortItems(applyFilters(found, variables, query), query, REVIEW_SORTS, REVIEW_PREFIX);
}

export function ReviewRow({ item, chosen, onOpen }: { item: ReviewItem; chosen: boolean; onOpen: (key: string) => void }) {
  const key = itemKey(item);
  return (
    <button data-testid={"review-row-" + key} data-focus="inset" onClick={() => onOpen(key)}
      style={{ all: "unset", boxSizing: "border-box", width: "100%", display: "flex", flexDirection: "column", gap: 6, padding: "12px 20px", cursor: "pointer", borderLeft: "3px solid " + (chosen ? "var(--accent)" : "transparent"), background: chosen ? "var(--surface-hover)" : "transparent", borderTop: "1px solid var(--border-hair)" }}>
      <span style={{ display: "flex", gap: 8, alignItems: "center" }}>
        <span style={{ ...monoSmall, whiteSpace: "nowrap" }}>{item.kind === "candidate" ? "candidate " + item.id : "#" + item.id}</span>
        <Badge>{item.type}</Badge>
        {item.kind === "candidate" ? <Badge tone="info" dot>Candidate</Badge> : <Badge tone="warn" dot>Review</Badge>}
        <span style={{ ...monoSmall, whiteSpace: "nowrap" }} title="Importance">{"imp " + item.importance}</span>
        <span style={{ ...monoSmall, marginLeft: "auto", minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} title={item.scope}>{item.scope}</span>
      </span>
      <span style={{ fontSize: 13, color: "var(--text-body)", display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical", overflow: "hidden", overflowWrap: "anywhere" }}>{item.content}</span>
      <span style={{ display: "flex", gap: 10, flexWrap: "wrap", ...monoSmall }}>
        <span>{localTime(item.written_at)}</span>
        {item.session_id && <span title={item.session_id}>{"session " + shortId(item.session_id)}</span>}
        {item.ticket_ids.length > 0 && <span>{item.ticket_ids.join(" · ")}</span>}
      </span>
    </button>
  );
}

/** The session an entry was written in, a link to it on the Sessions page; "a session" when none is recorded. */
export function SessionRef({ id }: { id: string | null | undefined }) {
  if (!id) return <>a session</>;
  const href = sessionHref(id);
  return (
    <a href={href} data-testid="review-session" title={id} onClick={(e) => { e.preventDefault(); navigate(href); }}
      style={{ fontFamily: "var(--font-mono)", color: "var(--phosphor)" }}>{shortId(id)}</a>
  );
}

/**
 * The hand-off's dashed warn box: "Claude saved this in <session>.", what recall does with it by the
 * server's judgment (recallLine, ruling memory #409: "Recall may bring it into new alpha sessions when
 * a prompt matches it.", or that it is below recall's floor or an old event and stays searchable; a
 * candidate's leads "Approved, "), "Is it right?", then the actions given as children.
 */
export function ReviewBox({ sessionId, entry, proposed = false, children }: { sessionId: string | null | undefined; entry: RecallOf; proposed?: boolean; children: React.ReactNode }) {
  const recall = recallLine(entry, proposed);
  return (
    <div data-testid="review-box" style={{ border: "2px dashed var(--warn)", padding: "10px 12px", display: "flex", flexDirection: "column", gap: 10 }}>
      <div data-testid="review-line" style={{ fontSize: 13.5 }}>
        {proposed ? "Claude proposed this in " : "Claude saved this in "}<SessionRef id={sessionId} />
        {". " + (recall ? recall + " " : "") + "Is it right?"}
      </div>
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>{children}</div>
    </div>
  );
}

/** A memory's box: Correct, Fix it, Wrong. */
export function MemoryReviewActions({ busy, onCorrect, onFix, onWrong }: { busy: boolean; onCorrect: () => void; onFix: () => void; onWrong: () => void }) {
  return (
    <>
      <Button size="sm" icon={<Icon icon={Check} />} disabled={busy} onClick={onCorrect}>Correct</Button>
      <Button size="sm" variant="secondary" icon={<Icon icon={Pencil} />} disabled={busy} onClick={onFix}>Fix it</Button>
      <Button size="sm" variant="danger" icon={<Icon icon={Trash2} />} disabled={busy} onClick={onWrong}>Wrong</Button>
    </>
  );
}

/** Under the correction when Save correction is pressed with it empty, or as the entry has it (R-D45, as New issue's R-D42). */
export const CORRECTION_REQUIRED = "Required: write the correction";
export const CHANGE_REQUIRED = "Required: change the text";

/** What the correction still needs before Save correction sends it, or null when it can go. */
function correctionNeeds(text: string, content: string): string | null {
  if (text.trim() === "") return CORRECTION_REQUIRED;
  return text.trim() === content.trim() ? CHANGE_REQUIRED : null;
}

/**
 * Fix it's inline editor: the entry's text in a mono box, starred, Save correction and Cancel. Save
 * correction with the text empty or unchanged sends nothing, says what it needs under the box and
 * moves focus to it (R-D45). `save` answers the brain's refusal (shown under the box, the text kept)
 * or null when the correction was written.
 */
export function FixEditor({ content, save, onCancel }: { content: string; save: (text: string) => Promise<string | null>; onCancel: () => void }) {
  const [text, setText] = React.useState(content);
  const [busy, setBusy] = React.useState(false);
  const [refusal, setRefusal] = React.useState<string | null>(null);
  const [asked, setAsked] = React.useState(false);
  const box = React.useRef<HTMLTextAreaElement>(null);
  const needs = correctionNeeds(text, content);
  const go = async () => {
    if (needs !== null) {
      setAsked(true);
      box.current?.focus();
      return;
    }
    setBusy(true);
    setRefusal(null);
    try {
      setRefusal(await save(text));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div data-testid="fix-editor" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      <span style={kitMono}>Correction<RequiredMark /></span>
      <textarea ref={box} aria-label="Correction" aria-required value={text} disabled={busy} style={monoArea}
        onChange={(e) => { setText(e.target.value); if (correctionNeeds(e.target.value, content) === null) setAsked(false); }}></textarea>
      {asked && needs !== null && <span data-testid="fix-required" className="spx-field__hint spx-field__hint--error">{needs}</span>}
      <div style={{ display: "flex", gap: 8 }}>
        <Button size="sm" disabled={busy} onClick={() => void go()}>Save correction</Button>
        <Button size="sm" variant="ghost" disabled={busy} onClick={onCancel}>Cancel</Button>
      </div>
      <Refusal text={refusal} testId="fix-refusal" />
    </div>
  );
}

/**
 * A distiller candidate's detail: the box with Approve and Reject (the distiller's own resolve, on
 * this click only), its text, and what the distiller recorded with it.
 */
export function CandidateCard({ item, onApprove, onReject }: { item: ReviewItem; onApprove: (id: string) => Promise<void>; onReject: (id: string) => Promise<void> }) {
  const [busy, setBusy] = React.useState(false);
  const id = String(item.id);
  const run = async (action: (id: string) => Promise<void>) => {
    setBusy(true);
    try {
      await action(id);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card data-testid="candidate-detail" label={"Candidate " + id + " · " + item.type} labelRight={<Badge tone="info" dot>Pending</Badge>}>
      <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <ReviewBox sessionId={item.session_id} entry={item} proposed>
          <Button size="sm" icon={<Icon icon={Check} />} disabled={busy} onClick={() => void run(onApprove)}>Approve</Button>
          <Button size="sm" variant="danger" icon={<Icon icon={X} />} disabled={busy} onClick={() => void run(onReject)}>Reject</Button>
        </ReviewBox>
        <div data-testid="candidate-content" style={{ fontSize: 13.5, color: "var(--text-body)", whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{item.content}</div>
        {item.dup_hint && <span data-testid="candidate-dup" style={{ ...monoSmall, fontSize: 12, color: "var(--warn)", overflowWrap: "anywhere" }}>{"Near-duplicate of " + item.dup_hint}</span>}
        <SpecTable rows={[
          { label: "Type", value: item.type },
          { label: "Importance", value: item.importance },
          { label: "Scope", value: item.scope },
          { label: "Branch", value: item.branch || "—" },
          { label: "Proposed", value: localTime(item.written_at) },
        ]} />
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <span style={kitMono}>Tags</span>
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            {item.tags.length ? item.tags.map((t, i) => <Tag key={i}>{String(t)}</Tag>) : <span style={monoSmall}>—</span>}
          </div>
        </div>
      </div>
    </Card>
  );
}
