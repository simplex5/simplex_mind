// Open .md (DASH-D1-036): a checklist file the user picks, read in the browser and never uploaded.
// It is not under a registered testing/ folder, so nothing about it reaches the server: the marks
// made on it live in this page only (no marks file, no draft), Send back is disabled, Add finding is
// off (no ticket to add it to), and Download gives the user the twin to save themselves.
import * as React from "react";
import { apiGet } from "../api";
import type { ChecklistFile, ChecklistSummary } from "../api/types";
import { Badge } from "../components/core/Badge";
import { Button } from "../components/core/Button";
import { navigate } from "../router";
import { TopBar } from "../shell/TopBar";
import { keepOwnCase } from "../shell/productName";
import { useWidth } from "../shell/useWidth";
import { exportReviewed, type Mark, type Marks } from "./export";
import { parseChecklist } from "./parse";
import { PreviewDialog } from "./preview";
import { checklistApiPath, runnerPath } from "./route";
import type { LogIssue } from "./StepCard";
import { useStepFilter } from "./stepFilter";
import { ChecklistBody, downloadText, INDEX_MIN_WIDTH, markCounts, reviewedName, RunnerToolbar, useToolbarHeight } from "./view";

export const LOCAL_BANNER = "Local file · read in this browser, never uploaded. It is not in a project's testing folder, so its marks stay in this page only and are gone when it closes. Download saves the reviewed file for you to keep.";
export const LOCAL_SEND_TITLE = "A local file cannot be sent back: the dashboard writes a reviewed file only beside a checklist in a project's testing folder. Download it instead.";
export const KNOWN_LINE = "This file is the same as the checklist ";
export const CLOSE_LOCAL = "Close local file";

/** A file picked with Open .md: its name and text as read in the browser. */
export interface LocalFile {
  name: string;
  text: string;
}

/** Read a picked file as text, "\r" and all. */
export function readLocal(f: File): Promise<LocalFile> {
  return f.text().then((text) => ({ name: f.name, text }));
}

/**
 * The project checklists with exactly this file's name and text: the list's rows with the same name
 * are each read and compared. Reads only; any failure counts as no match.
 */
function useKnownMatches(file: LocalFile): ChecklistSummary[] {
  const [found, setFound] = React.useState<ChecklistSummary[]>([]);
  React.useEffect(() => {
    let cancelled = false;
    apiGet<ChecklistSummary[]>("/api/checklists").then((rows) => Promise.all(
      (Array.isArray(rows) ? rows : []).filter((r) => r.name === file.name && r.date !== null).map((r) => apiGet<ChecklistFile>(checklistApiPath(r.project, r.date as string, r.name))
        .then((f) => (f.text === file.text ? r : null), () => null)),
    )).then((got) => { if (!cancelled) setFound(got.filter((r): r is ChecklistSummary => r !== null)); }, () => {});
    return () => { cancelled = true; };
  }, [file]);
  return found;
}

export interface LocalChecklistProps {
  file: LocalFile;
  /** Open .md again: another local file. */
  onOpenFile: (f: File) => void;
  /** Back to the checklist the runner's address names. */
  onClose: () => void;
}

/** The runner over a local file: marks in the page only, Download, Preview, Send back disabled. */
export function LocalChecklist({ file, onOpenFile, onClose }: LocalChecklistProps) {
  const w = useWidth();
  const doc = React.useMemo(() => parseChecklist(file.text), [file]);
  const [marks, setMarks] = React.useState<Marks>({});
  const [preview, setPreview] = React.useState(false);
  const filter = useStepFilter(doc, marks);
  const known = useKnownMatches(file);
  const [barHeight, onBarHeight] = useToolbarHeight();
  const { keep } = filter;
  const setMark = React.useCallback((id: string, patch: Partial<Mark>) => {
    keep(id);
    setMarks((prev) => ({ ...prev, [id]: { ...(prev[id] ?? { state: null, seen: "" }), ...patch } }));
  }, [keep]);
  const twinName = reviewedName(file.name);
  const { total, marked, failed } = markCounts(doc, marks);
  // a local file is no project's checklist and names no ticket a finding could go to (DASH-D1-009 F29):
  // a failed step shows Add finding off, with the line saying so
  const noFinding: LogIssue = { project: null, doc, candidates: [], captures: null, issues: [], onLog: async () => {} };
  const open = (r: ChecklistSummary) => {
    const href = runnerPath(r.project, r.date as string, r.name);
    if (href === window.location.pathname) onClose();
    else navigate(href);
  };
  const banner = (
    <div role="status" data-testid="local-file" style={{ display: "flex", flexDirection: "column", gap: 8, border: "2px dashed var(--info)", background: "var(--info-soft)", padding: "10px 12px" }}>
      <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
        <span style={{ flex: 1, minWidth: 0, fontSize: 13, color: "var(--text-body)" }}>{LOCAL_BANNER}</span>
        <Button size="sm" variant="ghost" onClick={onClose}>{CLOSE_LOCAL}</Button>
      </div>
      {known.map((r) => (
        <div key={r.project + "/" + r.path_rel} data-testid="known-checklist" style={{ fontSize: 13, color: "var(--text-body)" }}>
          {KNOWN_LINE}
          <a href={runnerPath(r.project, r.date as string, r.name)} onClick={(e) => { e.preventDefault(); open(r); }} style={{ color: "var(--phosphor)", fontFamily: "var(--font-mono)", fontSize: 12.5, overflowWrap: "anywhere" }}>{keepOwnCase(r.project + " · " + r.path_rel)}</a>
          {". Open that one to save marks and send it back."}
        </div>
      ))}
    </div>
  );
  return (
    <>
      <TopBar crumbs={["simplex_mind", "Checklists", "Local file", file.name]} />
      <main style={{ flex: 1, overflow: "auto" }}>
        <RunnerToolbar marked={marked} total={total} failed={failed}
          status={<Badge tone="info" data-testid="save-state">Local · not saved</Badge>}
          onOpenFile={onOpenFile} onPreview={() => setPreview(true)} onDownload={() => downloadText(exportReviewed(file.text, doc, marks), twinName)}
          send={{ disabled: true, title: LOCAL_SEND_TITLE, onClick: () => {} }} filter={filter.row} onHeight={onBarHeight} />
        <ChecklistBody name={file.name} doc={doc} marks={marks} setMark={setMark} readOnly={false} logIssue={noFinding} index={w >= INDEX_MIN_WIDTH} shown={filter.shown} banners={banner} toolbarHeight={barHeight} />
      </main>
      {preview && <PreviewDialog twinName={twinName} text={file.text} doc={doc} marks={marks} onClose={() => setPreview(false)} />}
    </>
  );
}
