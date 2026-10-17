import * as React from "react";
import { ApiError, apiPost } from "../api";
import type { MemoryType, MemoryWritten } from "../api/types";
import { Button } from "../components/core/Button";
import { Dialog } from "../components/feedback/Dialog";
import { Input } from "../components/forms/Input";
import { Radio } from "../components/forms/Radio";
import { Select } from "../components/forms/Select";
import { kitMono } from "../shell/kit";
import { importanceHint, MEMORY_TYPES } from "./memoryModel";

/** The mono text box of Fix it and New memory (the hand-off's inline editor). */
export const monoArea: React.CSSProperties = {
  width: "100%", boxSizing: "border-box", minHeight: 100, resize: "vertical", padding: "8px 12px", background: "var(--surface-sunken)",
  border: "2px solid var(--border-default)", fontFamily: "var(--font-mono)", fontSize: 13.5, lineHeight: 1.5, color: "var(--text-body)", outline: "none",
};

/** The brain's refusal, under the field it answers (a 409's text: a duplicate, a scope rule). */
export function Refusal({ text, testId }: { text: string | null; testId?: string }) {
  if (!text) return null;
  return <span role="alert" data-testid={testId} style={{ fontSize: 12.5, color: "var(--danger)", overflowWrap: "anywhere", whiteSpace: "pre-wrap" }}>{text}</span>;
}

/**
 * The Archive or Restore confirmation: a plain line, an optional Reason, then the action and Cancel.
 * `run` gets the reason as typed; the dialog stays open, its buttons off, until `run` settles.
 */
export function ReasonDialog({ open, title, line, action, danger, onClose, run }: {
  open: boolean; title: string; line: string; action: string; danger?: boolean; onClose: () => void; run: (reason: string) => Promise<void>;
}) {
  const [reason, setReason] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  React.useEffect(() => { if (open) setReason(""); }, [open]);
  const go = async () => {
    setBusy(true);
    try {
      await run(reason);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog open={open} title={title} onClose={busy ? undefined : onClose}
      footer={<><Button size="sm" variant="ghost" disabled={busy} onClick={onClose}>Cancel</Button><Button size="sm" variant={danger ? "danger" : "primary"} disabled={busy} onClick={() => void go()}>{action}</Button></>}>
      <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <span>{line}</span>
        <Input label="Reason" aria-label="Reason" placeholder="optional" value={reason} disabled={busy} onChange={(e) => setReason(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && !busy) void go(); }} />
      </div>
    </Dialog>
  );
}

/**
 * New memory (DASH-D1-034): type (the brain's seven), scope (global or a project), importance and the
 * text, written through POST /api/memory, the brain's write_to_memory with the scope given. The
 * hand-off's pin switch is left out: the brain has no such field. A refusal (an exact or a near
 * duplicate) is shown in the dialog, which stays open with what was typed. `floor` is recall's
 * MIN_IMPORTANCE as the server read it from the brain: the hint names it and the importance starts
 * there. While it is unknown the importance shows "—" and, left so, is not sent: the server then
 * takes the same floor.
 */
export function NewMemoryDialog({ open, scopes, defaultScope, floor, onClose, onWritten }: {
  open: boolean; scopes: readonly string[]; defaultScope: string; floor: number | null; onClose: () => void; onWritten: (entry: MemoryWritten["entry"]) => void;
}) {
  const [type, setType] = React.useState<MemoryType>("fact");
  const [scope, setScope] = React.useState(defaultScope);
  const [chosen, setImportance] = React.useState<number | null>(null);
  const importance = chosen ?? floor;
  const [content, setContent] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [refusal, setRefusal] = React.useState<string | null>(null);
  React.useEffect(() => {
    if (!open) return;
    setType("fact"); setScope(defaultScope); setImportance(null); setContent(""); setRefusal(null);
    // a dialog opened again starts empty; defaultScope is read at that moment only
  }, [open]);
  const write = async () => {
    setBusy(true);
    setRefusal(null);
    try {
      const res = await apiPost<MemoryWritten>("/api/memory", { content, type, scope, ...(importance ? { importance } : {}) });
      onWritten(res.entry);
    } catch (err) {
      setRefusal(err instanceof ApiError || err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };
  const blank = content.trim() === "";
  return (
    <Dialog open={open} title="New memory" width="min(560px, 92vw)" onClose={busy ? undefined : onClose}
      footer={<><Button size="sm" variant="ghost" disabled={busy} onClick={onClose}>Cancel</Button><Button size="sm" disabled={busy || blank} onClick={() => void write()}>Write entry</Button></>}>
      <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <div role="radiogroup" aria-label="Type" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          <span style={kitMono}>Type</span>
          <div style={{ display: "flex", gap: 14, flexWrap: "wrap" }}>
            {MEMORY_TYPES.map((t) => <Radio key={t} name="new-memory-type" label={t} value={t} checked={type === t} disabled={busy} onChange={() => setType(t)} />)}
          </div>
        </div>
        <div style={{ display: "flex", gap: 14, flexWrap: "wrap" }}>
          <div style={{ width: 220 }}><Select label="Scope" aria-label="Scope" value={scope} disabled={busy} onChange={(e) => setScope(e.target.value)} options={scopes.map((s) => ({ value: s, label: s }))} /></div>
          <div style={{ width: 120 }}><Select label="Importance" aria-label="Importance" value={importance ? String(importance) : ""} disabled={busy}
            onChange={(e) => setImportance(e.target.value ? Number(e.target.value) : null)}
            options={[...(importance ? [] : [{ value: "", label: "—" }]), ...Array.from({ length: 10 }, (_, i) => String(i + 1))]} /></div>
        </div>
        <span style={{ ...kitMono, textTransform: "none", color: "var(--text-faint)" }}>{importanceHint(floor)}</span>
        <label style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <span style={kitMono}>Memory</span>
          <textarea aria-label="Memory" value={content} disabled={busy} placeholder="What should Claude remember?" onChange={(e) => setContent(e.target.value)} style={monoArea}></textarea>
        </label>
        <Refusal text={refusal} testId="new-memory-refusal" />
      </div>
    </Dialog>
  );
}
