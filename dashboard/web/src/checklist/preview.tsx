// Preview reviewed.md (DASH-D1-036): the twin Send back would write, before anything is written.
import * as React from "react";
import { Button } from "../components/core/Button";
import { Dialog } from "../components/feedback/Dialog";
import { Switch } from "../components/forms/Switch";
import { keepOwnCase } from "../shell/productName";
import { exportReviewed, type Marks } from "./export";
import { marksFromReviewed } from "./marks";
import type { ChecklistDoc } from "./parse";
import { ChecklistBody } from "./view";

export const PREVIEW_TITLE = "Preview reviewed.md";
export const PREVIEW_RAW = "Raw markdown";
export const PREVIEW_WIDTH = "min(960px, 94vw)";

const noMark = () => {};

export interface PreviewDialogProps {
  /** The twin's file name. */
  twinName: string;
  /** The checklist as loaded, its parse and the marks in the page. */
  text: string;
  doc: ChecklistDoc;
  marks: Marks;
  onClose: () => void;
}

/**
 * The reviewed twin as exportReviewed builds it for Send back and Download. Rendered, it is shown
 * the way the runner shows a returned checklist: the checklist's own steps with the marks read
 * back from the twin (marksFromReviewed), read only; the switch shows the markdown itself. It
 * writes nothing.
 */
export function PreviewDialog({ twinName, text, doc, marks, onClose }: PreviewDialogProps) {
  const [raw, setRaw] = React.useState(false);
  const twin = exportReviewed(text, doc, marks);
  const back = marksFromReviewed(twin);
  return (
    <Dialog open title={PREVIEW_TITLE} onClose={onClose} width={PREVIEW_WIDTH} footer={<Button size="sm" variant="ghost" onClick={onClose}>Close</Button>}>
      <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <div style={{ display: "flex", gap: 16, alignItems: "center", flexWrap: "wrap" }}>
          <span data-testid="twin-name" style={{ flex: "1 1 240px", minWidth: 0, fontFamily: "var(--font-mono)", fontSize: 12.5, color: "var(--text-muted)", overflowWrap: "anywhere" }}>{keepOwnCase(twinName)}</span>
          <Switch label={PREVIEW_RAW} checked={raw} onChange={(e) => setRaw(e.target.checked)} />
        </div>
        <div data-testid="twin-preview" style={{ maxHeight: "70vh", overflow: "auto", border: "1px solid var(--border-soft)" }}>
          {raw
            ? <pre data-testid="twin-raw" style={{ margin: 0, padding: 14, background: "var(--inverse-surface)", color: "var(--inverse-text)", fontFamily: "var(--font-mono)", fontSize: 12, lineHeight: 1.6, whiteSpace: "pre-wrap", wordBreak: "break-word" }}>{twin}</pre>
            : <ChecklistBody name={twinName} doc={doc} marks={back} setMark={noMark} readOnly index={false} shown={null} anchor={false} />}
        </div>
      </div>
    </Dialog>
  );
}
