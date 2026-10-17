// The runner's toolbar and body, shared by a checklist from a project (ChecklistRunner), a local
// file opened with Open .md (local.tsx) and the reviewed.md preview (preview.tsx).
import * as React from "react";
import { Download, Eye, FolderOpen, Send } from "lucide-react";
import { Badge } from "../components/core/Badge";
import { Button } from "../components/core/Button";
import { Card } from "../components/core/Card";
import { Meter } from "../components/data/Meter";
import { Icon } from "../components/Icon";
import { kitMono } from "../shell/kit";
import { keepProductName } from "../shell/productName";
import { ClBlock, Inline, plain } from "./blocks";
import type { Mark, Marks } from "./export";
import type { ChecklistDoc } from "./parse";
import { type LogIssue, StepCard } from "./StepCard";

export const OPEN_MD = "Open .md";
/** The width from which the step index is shown beside the steps. */
export const INDEX_MIN_WIDTH = 1200;

/**
 * The twin's name: `<stem>_reviewed.md` for `<stem>.md`, `<name>_reviewed.md` for a name without
 * `.md` (a local file), as the server names it (server/paths.py reviewed_twin).
 */
export function reviewedName(name: string): string {
  return name.replace(/\.md$/i, "") + "_reviewed.md";
}

/** The meter's numbers: steps, marked (pass or fail) and failed. */
export function markCounts(doc: ChecklistDoc, marks: Marks): { total: number; marked: number; failed: number } {
  return {
    total: doc.items.length,
    marked: doc.items.filter((i) => marks[i.id]?.state).length,
    failed: doc.items.filter((i) => marks[i.id]?.state === "fail").length,
  };
}

/** The sticky toolbar's height until it is measured: one line of controls. */
export const TOOLBAR_FALLBACK_PX = 56;
/** How far below the toolbar the step index sticks, and a step lands when the index jumps to it. */
export const INDEX_GAP_PX = 20;
export const JUMP_GAP_PX = 16;

/**
 * The sticky toolbar's height, for the offsets under it: [height, the setter RunnerToolbar's
 * onHeight takes]. A zero (no layout yet) is ignored.
 */
export function useToolbarHeight(): [number, (h: number) => void] {
  const [h, setH] = React.useState(TOOLBAR_FALLBACK_PX);
  const report = React.useCallback((next: number) => { if (next > 0) setH(Math.round(next)); }, []);
  return [h, report];
}
export const PREVIEW_MD = "Preview reviewed.md";

/** Save `text` as a file named `name` through the browser's download. */
export function downloadText(text: string, name: string): void {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type: "text/markdown" }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 0);
}

export interface RunnerToolbarProps {
  marked: number;
  total: number;
  failed: number;
  /** The badge after the meter: the save state, read only, or local. */
  status: React.ReactNode;
  /** A checklist file the user picked with Open .md. */
  onOpenFile: (file: File) => void;
  onPreview: () => void;
  onDownload: () => void;
  /** Send back; absent where there is none (a completed checklist). */
  send?: { disabled: boolean; title?: string; onClick: () => void };
  /** The step filter's chip row, on a line of its own. */
  filter: React.ReactNode;
  /** The toolbar's height, now and whenever it changes (the chip row wraps at narrow widths). */
  onHeight?: (h: number) => void;
}

/**
 * The sticky toolbar in the hand-off's order (README §2): the meter "N of M marked · K failed",
 * Open .md, Preview reviewed.md, Download, Send back; the step filter under them.
 */
export function RunnerToolbar({ marked, total, failed, status, onOpenFile, onPreview, onDownload, send, filter, onHeight }: RunnerToolbarProps) {
  const fileRef = React.useRef<HTMLInputElement>(null);
  const bar = React.useRef<HTMLDivElement>(null);
  React.useLayoutEffect(() => {
    const el = bar.current;
    if (!el || !onHeight) return;
    const report = () => onHeight(el.getBoundingClientRect().height);
    report();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(report);
    ro.observe(el, { box: "border-box" });   // the padding and the border count too
    return () => ro.disconnect();
  }, [onHeight]);
  const picked = (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    e.target.value = "";   // picking the same file again still fires
    if (f) onOpenFile(f);
  };
  return (
    <div ref={bar} data-testid="runner-toolbar" style={{ position: "sticky", top: 0, zIndex: 5, background: "var(--surface-page)", borderBottom: "1px solid var(--border-soft)", padding: "10px 20px", display: "flex", gap: 14, alignItems: "center", flexWrap: "wrap" }}>
      <div style={{ flex: "1 1 220px", minWidth: 0 }}><Meter label={marked + " of " + total + " marked" + (failed ? " · " + failed + " failed" : "")} value={marked} max={Math.max(total, 1)} /></div>
      {status}
      <input ref={fileRef} type="file" accept=".md,text/markdown" data-testid="open-md-input" onChange={picked} style={{ display: "none" }} />
      <Button size="sm" variant="ghost" icon={<Icon icon={FolderOpen} />} onClick={() => fileRef.current?.click()}>{OPEN_MD}</Button>
      <Button size="sm" variant="ghost" icon={<Icon icon={Eye} />} onClick={onPreview}>{PREVIEW_MD}</Button>
      <Button size="sm" variant="secondary" icon={<Icon icon={Download} />} onClick={onDownload}>Download</Button>
      {send && <Button size="sm" icon={<Icon icon={Send} />} disabled={send.disabled} title={send.title} onClick={send.onClick}>Send back</Button>}
      <div style={{ flexBasis: "100%", minWidth: 0 }}>{filter}</div>
    </div>
  );
}

/** Scroll the runner's main so a step's card lands `offset` px below its top (under the sticky toolbar). */
export function jump(id: string, offset: number): void {
  const el = document.getElementById("cl-" + id);
  const main = el?.closest("main");
  if (el && main) main.scrollTo({ top: main.scrollTop + el.getBoundingClientRect().top - main.getBoundingClientRect().top - offset, behavior: "smooth" });
}

export interface ChecklistBodyProps {
  /** The file name: the header card's label, and its round and date. */
  name: string;
  doc: ChecklistDoc;
  marks: Marks;
  setMark: (id: string, patch: Partial<Mark>) => void;
  readOnly: boolean;
  logIssue?: LogIssue;
  /** Show the step index beside the steps. */
  index: boolean;
  /** The step filter (stepFilter.tsx); null shows every step. */
  shown: ((id: string) => boolean) | null;
  /** False for a copy shown in a dialog: its cards are not the steps' places on the page. @default true */
  anchor?: boolean;
  /** Banners above the header card. */
  banners?: React.ReactNode;
  /** The sticky toolbar's measured height (useToolbarHeight): the index sticks and a jump lands below it. */
  toolbarHeight?: number;
}

/**
 * The step index, the header card and the sections (README §2). Under a filter a step that does not
 * match is left out of both the index and the sections, and a section holding steps none of which
 * match collapses to its title; a section without steps is shown whole.
 */
export function ChecklistBody({ name, doc, marks, setMark, readOnly, logIssue, index, shown, anchor = true, banners, toolbarHeight = TOOLBAR_FALLBACK_PX }: ChecklistBodyProps) {
  const { total, marked } = markCounts(doc, marks);
  const ticket = ((doc.intro.map((b) => ("text" in b ? b.text : "")).join(" ") + doc.title).match(/[A-Z]+-[A-Z]\d+-\d+/) || [""])[0];
  const fm = /^(\d+)-(\d{4}-\d{2}-\d{2})_/.exec(name);
  const show = (id: string) => shown === null || shown(id);
  const collapsed = (s: ChecklistDoc["sections"][number]) => shown !== null && s.content.some((c) => c.kind === "item") && !s.content.some((c) => c.kind === "item" && show(c.item.id));
  const sections = doc.sections.filter((s) => s.content.some((c) => c.kind === "item"));
  return (
    <div style={{ display: "grid", gridTemplateColumns: index ? "220px minmax(0,1fr)" : "minmax(0,1fr)", gap: 24, padding: 20, alignItems: "start" }}>
      {index && (
        <nav aria-label="Steps" style={{ position: "sticky", top: toolbarHeight + INDEX_GAP_PX, display: "flex", flexDirection: "column", gap: 2 }}>
          {sections.map((s, si) => (
            <div key={si} data-testid={"index-section-" + si} style={{ display: "flex", flexDirection: "column", gap: 2, marginBottom: 10 }}>
              <div style={{ ...kitMono, fontSize: 10, color: "var(--text-faint)", padding: "0 0 4px" }}>{keepProductName(s.title)}</div>
              {s.content.map((c) => {
                if (c.kind !== "item" || !show(c.item.id)) return null;
                const st = marks[c.item.id]?.state;
                const dot = st === "pass" ? "var(--ok)" : st === "fail" ? "var(--danger)" : null;
                return (
                  <button key={c.item.id} onClick={() => jump(c.item.id, toolbarHeight + JUMP_GAP_PX)} style={{ all: "unset", cursor: "pointer", display: "flex", gap: 8, alignItems: "center", padding: "4px 0", fontSize: 12.5, color: "var(--text-muted)" }}>
                    <span style={{ width: 8, height: 8, borderRadius: "50%", flex: "none", background: dot ?? "transparent", boxShadow: "0 0 0 1.5px " + (dot ?? "var(--ink-3)") }}></span>
                    <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-body)", flex: "none" }}>{c.item.id}</span>
                    <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{plain(c.item.title)}</span>
                  </button>
                );
              })}
            </div>
          ))}
        </nav>
      )}
      <div style={{ display: "flex", flexDirection: "column", gap: 22, maxWidth: 820, minWidth: 0 }}>
        {banners}
        <Card label={name} labelRight={fm ? <Badge tone="ink">Round {fm[1]}</Badge> : null} titleBlock={{ left: ticket || "—", right: (fm ? fm[2] + " · " : "") + marked + "/" + total + " MARKED" }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <h1 style={{ margin: 0, fontFamily: "var(--font-display)", fontSize: "var(--display-lg)", fontWeight: 400, lineHeight: 1, letterSpacing: 0, textTransform: "uppercase", color: "var(--phosphor)" }}>{doc.title}</h1>
            {doc.intro.map((b, i) => <ClBlock key={i} b={b} />)}
            {doc.meta.length > 0 && (
              <div style={{ display: "grid", gridTemplateColumns: "140px minmax(0,1fr)", borderTop: "1px solid var(--border-soft)" }}>
                {doc.meta.map((m, i) => <React.Fragment key={i}>
                  <span style={{ ...kitMono, fontSize: 10, padding: "8px 0", borderBottom: "1px solid var(--border-hair)" }}>{keepProductName(m.key)}</span>
                  <span style={{ fontSize: 13, padding: "6px 0", borderBottom: "1px solid var(--border-hair)", textWrap: "pretty" }}><Inline text={m.value} /></span>
                </React.Fragment>)}
              </div>
            )}
          </div>
        </Card>
        {doc.sections.map((s, si) => {
          const shut = collapsed(s);
          return (
            <section key={si} data-testid={anchor ? "section-" + si : undefined} data-collapsed={shut ? "" : undefined} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              {s.title && <div style={{ ...kitMono, color: "var(--text-body)", fontSize: 11.5, paddingBottom: 6, borderBottom: "2px solid var(--border-default)" }}>{keepProductName(s.title)}</div>}
              {!shut && s.content.map((c, ci) => c.kind === "item"
                ? (show(c.item.id) ? <StepCard key={ci} item={c.item} mark={marks[c.item.id]} setMark={setMark} readOnly={readOnly} logIssue={logIssue} anchor={anchor} /> : null)
                : <div key={ci} style={{ display: "flex", flexDirection: "column", gap: 10, maxWidth: "70ch" }}>{c.blocks.map((b, bi) => <ClBlock key={bi} b={b} />)}</div>)}
            </section>
          );
        })}
      </div>
    </div>
  );
}
