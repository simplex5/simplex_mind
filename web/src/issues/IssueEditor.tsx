import * as React from "react";
import { MapPin, Save, X } from "lucide-react";
import { ApiError, apiPost } from "../api";
import type { Capture, Issue, IssuePatch, IssuePin, TicketStatus } from "../api/types";
import { useCaptureImage } from "../captures/useCaptureImage";
import { Badge } from "../components/core/Badge";
import { Button } from "../components/core/Button";
import { IconButton } from "../components/core/IconButton";
import { Tag } from "../components/core/Tag";
import { Dialog } from "../components/feedback/Dialog";
import { Input } from "../components/forms/Input";
import { Select } from "../components/forms/Select";
import { Icon } from "../components/Icon";
import { kitMono } from "../shell/kit";
import { keepOwnCase, keepProductName } from "../shell/productName";
import { useToast } from "../shell/toast";
import {
  clearIssueDraft, EDITOR_STATUSES, FORM_KEYS, type FormKey, formOf, type IssueDraft, type IssueForm, pinAt, removePin, SEVERITIES,
  STATUS_LABEL, writeIssueDraft,
} from "./model";
import { ReproSteps } from "./ReproSteps";
import { useIssueSaver } from "./saver";

export const NO_SCREENSHOT = "No screenshot · paste (Ctrl+V), drop a file, or pick one from the inbox";
export const SCREENSHOT_MISSING = "Screenshot missing";
export const WONT_FIX_LINE = "Why will this not be fixed? The reason is kept in the ticket's notes.";
export const NONE_ATTACHED = "None attached";
/** The server's own words for a blank title (server/routes/issues.py _title). */
export const TITLE_BLANK = "title must not be blank";

type TextKey = "title" | "area" | "expected" | "actual" | "pins";
/**
 * What the user wrote: after any failed save it is kept as an unsaved change and sent again. A choice
 * (severity, status, screenshot, docs) is kept the same way after a failure of the connection or the
 * server, but goes back to the server's value when the server refused it (a 4xx: the capture is held
 * by another issue, a doc path is not in the project), since sending it again would fail again.
 */
const KEEP_ON_FAIL: ReadonlySet<FormKey> = new Set(["title", "area", "expected", "actual", "repro", "pins"]);
export const SAVE_BADGE = { saved: "Saved", saving: "Saving", failed: "Not saved" } as const;

/** What the shared fields call; the existing issue saves through PATCH, the new one only edits its draft. */
interface Handlers {
  /** A text field's keystroke: the form changes, nothing is sent yet. */
  type: (key: TextKey, value: IssueForm[TextKey]) => void;
  focus: (key: TextKey) => void;
  /** Leaving a text field sends it when it differs from the server's. */
  blur: (key: TextKey) => void;
  /** A choice (a select, a pin, a step): the form changes and is sent at once. */
  choose: (patch: Partial<IssueForm>, now?: boolean) => void;
  /** Dictated steps, added to the steps as they are when they arrive. */
  appendSteps: (added: string[]) => void;
  /** A step is being edited in place: its steps are held from polls meanwhile. */
  editingSteps: (editing: boolean) => void;
  /** Attach a doc path; resolves with the server's refusal, or null. */
  addDoc: (path: string) => Promise<string | null>;
  /** The Status select's choice (Won't fix asks for a reason first). */
  status: (value: TicketStatus) => void;
}

const fieldStyle: React.CSSProperties = { width: "100%", boxSizing: "border-box", minHeight: 64, resize: "vertical", padding: "8px 12px", background: "var(--surface-card)", border: "1px solid var(--border-soft)", fontFamily: "var(--font-body)", fontSize: 13.5, lineHeight: 1.5, color: "var(--text-body)", outline: "none" };

function TextArea({ label, value, placeholder, onChange, onFocus, onBlur }: { label: string; value: string; placeholder: string; onChange: (v: string) => void; onFocus: () => void; onBlur: () => void }) {
  return (
    <label style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      <span style={kitMono}>{label}</span>
      <textarea aria-label={label} style={fieldStyle} value={value} placeholder={placeholder} onChange={(e) => onChange(e.target.value)}
        onFocus={(e) => { e.target.style.borderColor = "var(--border-default)"; onFocus(); }}
        onBlur={(e) => { e.target.style.borderColor = "var(--border-soft)"; onBlur(); }} />
    </label>
  );
}

/** The box the image fills: the viewer inside its 2px border, where the pins are placed from too. */
function imageRect(el: HTMLElement): { left: number; top: number; width: number; height: number } {
  const r = el.getBoundingClientRect();
  return { left: r.left + el.clientLeft, top: r.top + el.clientTop, width: el.clientWidth, height: el.clientHeight };
}

/** The screenshot at its own aspect ratio, 2px purple border; in pin mode a click places a pin. */
function Shot({ captureId, capture, pins, activePin, onPin, onPlace }: {
  captureId: string; capture: Capture | null; pins: readonly IssuePin[]; activePin: number | null; onPin: (i: number) => void; onPlace?: (pin: IssuePin) => void;
}) {
  const { url, error } = useCaptureImage(captureId);
  const place = onPlace ? (e: React.MouseEvent<HTMLDivElement>) => onPlace(pinAt(imageRect(e.currentTarget), e.clientX, e.clientY)) : undefined;
  return (
    <div data-testid="shot" data-pin-mode={onPlace ? "" : undefined} onClick={place}
      style={{ position: "relative", aspectRatio: capture ? `${capture.w} / ${capture.h}` : "16 / 10", background: "var(--paper-2)", backgroundImage: url ? "none" : "var(--bg-grid-fine)", border: "2px solid var(--border-default)", cursor: onPlace ? "crosshair" : "default", overflow: "hidden" }}>
      {url
        ? <img src={url} alt={capture?.name ?? captureId} draggable={false} style={{ width: "100%", height: "100%", objectFit: "contain", display: "block", background: "var(--paper-0)" }} />
        : <div style={{ position: "absolute", inset: 0, display: "grid", placeItems: "center", ...kitMono, color: error ? "var(--danger)" : "var(--text-faint)" }}>{error ? "Cannot load image" : "Loading"}</div>}
      {pins.map((p, i) => (
        <button key={i} type="button" data-testid="pin" aria-label={"Pin " + (i + 1)} onClick={(e) => { e.stopPropagation(); onPin(i); }}
          style={{ all: "unset", position: "absolute", left: p.x + "%", top: p.y + "%", transform: "translate(-50%,-50%)", width: 22, height: 22, borderRadius: "50%", background: activePin === i ? "var(--phosphor)" : "var(--lavender)", color: "var(--screen)", boxShadow: "0 0 0 2px var(--paper-0)", fontFamily: "var(--font-mono)", fontSize: 11, fontWeight: 600, display: "grid", placeItems: "center", cursor: "pointer" }}>{i + 1}</button>
      ))}
    </div>
  );
}

/** Screenshot select, Add pin, the viewer and the pins with their notes. */
function Screenshot({ form, issueId, captures, missing, on }: { form: IssueForm; issueId: string | null; captures: Capture[] | null; missing: boolean; on: Handlers }) {
  const [pinMode, setPinMode] = React.useState(false);
  const [activePin, setActivePin] = React.useState<number | null>(null);
  const [focusPin, setFocusPin] = React.useState<number | null>(null);
  const box = React.useRef<HTMLDivElement>(null);
  React.useEffect(() => {
    if (focusPin === null) return;
    box.current?.querySelector<HTMLInputElement>(`[data-pin-note="${focusPin}"]`)?.focus();
    setFocusPin(null);
  }, [focusPin]);
  const capture = form.capture ? (captures ?? []).find((c) => c.id === form.capture) ?? null : null;
  const offered = (captures ?? []).filter((c) => !c.issue || c.issue === issueId || c.id === form.capture);
  const options = [{ value: "", label: NONE_ATTACHED }, ...offered.map((c) => ({ value: c.id, label: c.name + (c.issue ? "" : " · new") }))];
  if (form.capture && !offered.some((c) => c.id === form.capture)) options.push({ value: form.capture, label: missing ? "Missing screenshot" : form.capture });
  const pick = (id: string) => {
    setPinMode(false);
    setActivePin(null);
    on.choose({ capture: id || null, pins: [] });
  };
  const place = (pin: IssuePin) => {
    const i = form.pins.length;
    on.choose({ pins: [...form.pins, pin] });
    setActivePin(i);
    setPinMode(false);
    setFocusPin(i);
  };
  const remove = (i: number) => {
    setActivePin(null);
    on.choose({ pins: removePin(form.pins, i) });
  };
  return (
    <div ref={box} style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      <div style={{ display: "flex", gap: 10, alignItems: "flex-end", flexWrap: "wrap" }}>
        <div style={{ flex: "1 1 240px" }}><Select label="Screenshot" aria-label="Screenshot" value={form.capture ?? ""} options={options} onChange={(e) => pick(e.target.value)} /></div>
        {form.capture && !missing && (
          <Button size="sm" variant={pinMode ? "primary" : "secondary"} aria-pressed={pinMode} icon={<Icon icon={MapPin} size={14} />} onClick={() => setPinMode(!pinMode)}>{pinMode ? "Click to place" : "Add pin"}</Button>
        )}
      </div>
      {form.capture && missing && (
        <div data-testid="screenshot-missing" style={{ display: "flex", gap: 12, alignItems: "center", justifyContent: "center", flexWrap: "wrap", border: "2px dashed var(--danger)", padding: "20px 16px", ...kitMono, color: "var(--danger)" }}>
          <span>{SCREENSHOT_MISSING}</span>
          <Button size="sm" variant="secondary" onClick={() => { setActivePin(null); on.choose({ capture: null, pins: [] }, true); }}>Clear</Button>
        </div>
      )}
      {form.capture && !missing && <Shot captureId={form.capture} capture={capture} pins={form.pins} activePin={activePin} onPin={setActivePin} onPlace={pinMode ? place : undefined} />}
      {!form.capture && <div data-testid="no-screenshot" style={{ border: "2px dashed var(--border-default)", padding: "28px 16px", textAlign: "center", ...kitMono, color: "var(--text-faint)" }}>{NO_SCREENSHOT}</div>}
      {!missing && form.pins.map((p, i) => (
        <div key={i} data-testid="pin-row" style={{ display: "flex", gap: 10, alignItems: "center", padding: "2px 0" }}>
          <button type="button" aria-label={"Select pin " + (i + 1)} onClick={() => setActivePin(i)}
            style={{ all: "unset", width: 22, height: 22, flex: "none", borderRadius: "50%", background: activePin === i ? "var(--phosphor)" : "var(--lavender)", color: "var(--screen)", fontFamily: "var(--font-mono)", fontSize: 11, fontWeight: 600, display: "grid", placeItems: "center", cursor: "pointer" }}>{i + 1}</button>
          <div style={{ flex: 1 }}>
            <Input aria-label={"Pin " + (i + 1) + " note"} data-pin-note={i} value={p.note} placeholder="What is wrong here?"
              onFocus={() => { setActivePin(i); on.focus("pins"); }} onBlur={() => on.blur("pins")}
              onChange={(e) => on.type("pins", form.pins.map((q, j) => (j === i ? { ...q, note: e.target.value } : q)))} />
          </div>
          <IconButton size="sm" variant="ghost" label={"Remove pin " + (i + 1)} onClick={() => remove(i)}><Icon icon={X} size={14} /></IconButton>
        </div>
      ))}
    </div>
  );
}

/** Context: the docs as purple tags with remove, and + Attach doc, a path relative to the project's folder until the docs index (DASH-D1-032). */
function ContextDocs({ docs, onRemove, onAdd }: { docs: readonly string[]; onRemove: (i: number) => void; onAdd: (path: string) => Promise<string | null> }) {
  const [adding, setAdding] = React.useState(false);
  const [path, setPath] = React.useState("");
  const [error, setError] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const add = async () => {
    const p = path.trim();
    if (!p || busy) return;
    setBusy(true);
    const refused = await onAdd(p);
    setBusy(false);
    if (refused === null) {
      setPath("");
      setAdding(false);
      setError(null);
    } else setError(refused);
  };
  return (
    <div data-testid="context" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
        <span style={kitMono}>Context</span>
        {docs.map((d, i) => <Tag key={d + i} data-testid="doc" removeLabel={"Remove " + d} onRemove={() => onRemove(i)}>{d}</Tag>)}
        {!adding && <button type="button" onClick={() => setAdding(true)} style={{ all: "unset", cursor: "pointer", ...kitMono, color: "var(--text-faint)" }}>+ Attach doc</button>}
      </div>
      {adding && (
        <div style={{ display: "flex", gap: 10, alignItems: "flex-start" }}>
          <div style={{ flex: 1 }}>
            <Input aria-label="Doc path" placeholder="Path relative to the project folder, e.g. docs/spec.md" value={path} autoFocus disabled={busy}
              error={error === null ? undefined : keepOwnCase(error)}
              onChange={(e) => { setPath(e.target.value); setError(null); }}
              onKeyDown={(e) => { if (e.key === "Enter") void add(); if (e.key === "Escape") { setAdding(false); setError(null); } }} />
          </div>
          <Button size="sm" variant="secondary" disabled={busy || !path.trim()} onClick={() => void add()}>Attach</Button>
          <Button size="sm" variant="ghost" disabled={busy} onClick={() => { setAdding(false); setError(null); }}>Cancel</Button>
        </div>
      )}
    </div>
  );
}

/** Won't fix needs the user's reason (R-D20): it is passed to the brain as their confirmation. */
function WontFixDialog({ id, onClose, onConfirm }: { id: string; onClose: () => void; onConfirm: (reason: string) => Promise<string | null> }) {
  const [reason, setReason] = React.useState("");
  const [error, setError] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const go = async () => {
    if (busy || !reason.trim()) return;
    setBusy(true);
    const refused = await onConfirm(reason.trim());
    setBusy(false);
    if (refused === null) onClose();
    else setError(refused);
  };
  return (
    <Dialog open title={"Won't fix " + id} onClose={busy ? undefined : onClose} footer={<>
      <Button size="sm" variant="ghost" disabled={busy} onClick={onClose}>Cancel</Button>
      <Button size="sm" variant="danger" disabled={busy || !reason.trim()} onClick={() => void go()}>Won't fix</Button>
    </>}>
      <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <span>{WONT_FIX_LINE}</span>
        <Input label="Reason" aria-label="Reason" placeholder="required" value={reason} autoFocus disabled={busy}
          error={error === null ? undefined : keepOwnCase(error)}
          onChange={(e) => { setReason(e.target.value); setError(null); }} onKeyDown={(e) => { if (e.key === "Enter") void go(); }} />
      </div>
    </Dialog>
  );
}

/** The Status select's options: the three the editor sets, Won't fix through its dialog, and Awaiting you or Done only while they are the status (R-D20). */
export function statusOptions(current: TicketStatus): { value: string; label: string; disabled?: boolean }[] {
  const out: { value: string; label: string; disabled?: boolean }[] = EDITOR_STATUSES.map((s) => ({ value: s, label: STATUS_LABEL[s] }));
  if (current === "pending_user_verification" || current === "done") out.push({ value: current, label: STATUS_LABEL[current], disabled: true });
  out.push(current === "wont_fix" ? { value: "wont_fix", label: STATUS_LABEL.wont_fix, disabled: true } : { value: "wont_fix", label: "Won't fix..." });
  return out;
}

/** The editor's fields (README §1 and §1b), shared by an existing issue and a new one. */
function Fields({ form, issueId, areas, captures, missing, statusLocked, on }: {
  form: IssueForm; issueId: string | null; areas: readonly string[]; captures: Capture[] | null; missing: boolean; statusLocked: boolean; on: Handlers;
}) {
  const listId = "issue-areas-" + (issueId ?? "new");
  return (
    <>
      <input aria-label="Title" value={form.title} placeholder="Describe the issue in one line"
        onChange={(e) => on.type("title", e.target.value)} onFocus={() => on.focus("title")} onBlur={() => on.blur("title")}
        style={{ all: "unset", fontFamily: "var(--font-display)", fontSize: "var(--display-md)", fontWeight: 400, lineHeight: 1.1, textTransform: "uppercase", color: "var(--phosphor)", borderBottom: "1px dashed var(--border-soft)", paddingBottom: 6 }} />
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(150px,1fr))", gap: 12 }}>
        <Select label="Severity" aria-label="Severity" value={form.severity} options={[...SEVERITIES]} onChange={(e) => on.choose({ severity: e.target.value as IssueForm["severity"] })} />
        <Input label="Area" aria-label="Area" list={listId} value={form.area} placeholder="e.g. Pass panel"
          onChange={(e) => on.type("area", e.target.value)} onFocus={() => on.focus("area")} onBlur={() => on.blur("area")} />
        <datalist id={listId}>{areas.map((a) => <option key={a} value={a} />)}</datalist>
        <Select label="Status" aria-label="Status" value={form.status} disabled={statusLocked} options={statusOptions(form.status)}
          onChange={(e) => on.status(e.target.value as TicketStatus)} />
      </div>
      <Screenshot form={form} issueId={issueId} captures={captures} missing={missing} on={on} />
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(240px,1fr))", gap: 12 }}>
        <TextArea label="Expected" value={form.expected} placeholder="What should happen" onChange={(v) => on.type("expected", v)} onFocus={() => on.focus("expected")} onBlur={() => on.blur("expected")} />
        <TextArea label="Actual" value={form.actual} placeholder="What happens instead" onChange={(v) => on.type("actual", v)} onFocus={() => on.focus("actual")} onBlur={() => on.blur("actual")} />
      </div>
      <ReproSteps steps={form.repro} onChange={(next) => on.choose({ repro: next })} onAppend={on.appendSteps} onEditing={on.editingSteps} />
      <ContextDocs docs={form.docs} onRemove={(i) => on.choose({ docs: form.docs.filter((_, j) => j !== i) })} onAdd={on.addDoc} />
    </>
  );
}

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

/** The form, kept in a ref as well so handlers read the latest value between renders. */
function useForm<T extends object>(initial: () => T): [T, React.MutableRefObject<T>, (next: T) => void] {
  const [form, setFormState] = React.useState<T>(initial);
  const ref = React.useRef<T>(form);
  const set = React.useCallback((next: T) => {
    ref.current = next;
    setFormState(next);
  }, []);
  return [form, ref, set];
}

function EditorHead({ label, onClose, children }: { label: React.ReactNode; onClose: () => void; children?: React.ReactNode }) {
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
      <span data-testid="editor-label" style={kitMono}>{label}</span>
      {children}
      <span style={{ marginLeft: "auto" }}><IconButton size="sm" variant="ghost" label="Close" onClick={onClose}><Icon icon={X} size={14} /></IconButton></span>
    </div>
  );
}

export interface ExistingIssueProps {
  issue: Issue;
  areas: readonly string[];
  captures: Capture[] | null;
  /** An answer of this page's own save: the list shows it at once and polls again. */
  onSaved: (issue: Issue, captureChanged: boolean) => void;
  /** A save answered 404: the issue is gone (merged, re-typed or removed elsewhere). */
  onGone: (id: string, message: string) => void;
  onClose: () => void;
}

/** The save badge (the checklist runner's pattern): SAVED, SAVING, or NOT SAVED with Retry while a change has not landed. */
function SaveBadge({ state, onRetry }: { state: keyof typeof SAVE_BADGE; onRetry: () => void }) {
  const tone = state === "failed" ? "danger" : state === "saving" ? "info" : "neutral";
  return (
    <span style={{ display: "flex", gap: 8, alignItems: "center" }}>
      <Badge tone={tone} dot data-testid="save-badge" data-state={state}>{SAVE_BADGE[state]}</Badge>
      {state === "failed" && <Button size="sm" variant="secondary" onClick={onRetry}>Retry</Button>}
    </span>
  );
}

/**
 * An existing issue. A text field saves on blur, a choice at once (debounced, one request in
 * flight, the latest state wins: saver.ts). A change whose save failed stays in the unsaved set:
 * the badge reads NOT SAVED with Retry, it goes again with the next change, and leaving the issue
 * sends it. A poll answer never overwrites a field being edited, waiting, in flight or unsaved; an
 * answer older than the one already shown is ignored. A 404 means the issue is gone.
 */
export function ExistingIssueEditor({ issue, areas, captures, onSaved, onGone, onClose }: ExistingIssueProps) {
  const toast = useToast();
  const [form, formRef, setForm] = useForm<IssueForm>(() => formOf(issue));
  const [base, setBaseState] = React.useState<Issue>(issue);
  const baseRef = React.useRef<Issue>(issue);
  const focused = React.useRef<FormKey | null>(null);
  const unsaved = React.useRef(new Set<FormKey>());
  const [unsavedCount, setUnsavedCount] = React.useState(0);
  const [askWontFix, setAskWontFix] = React.useState(false);
  const holdsRef = React.useRef<(k: FormKey) => boolean>(() => false);
  const gone = React.useRef(false);

  const setUnsaved = (keys: Iterable<FormKey>, on: boolean) => {
    for (const k of keys) {
      if (on) unsaved.current.add(k);
      else unsaved.current.delete(k);
    }
    setUnsavedCount(unsaved.current.size);
  };

  const absorb = React.useCallback((s: Issue) => {
    baseRef.current = s;
    setBaseState(s);
    const server = formOf(s);
    const next = { ...formRef.current } as Record<FormKey, unknown>;
    for (const k of FORM_KEYS) if (!holdsRef.current(k)) next[k] = server[k];
    setForm(next as unknown as IssueForm);
  }, [formRef, setForm]);

  const saver = useIssueSaver(issue.id, {
    onSaved: (saved, keys) => {
      setUnsaved(keys as FormKey[], false);
      absorb(saved);
      onSaved(saved, keys.includes("capture"));
    },
    onFailed: (error, keys, quiet) => {
      if (error.status === 404) {
        if (!gone.current) onGone(issue.id, error.message);
        gone.current = true;
        return;
      }
      if (!quiet) toast(keepOwnCase(error.message), "danger");
      const refused = error.status >= 400 && error.status < 500;
      const server = formOf(baseRef.current);
      const next = { ...formRef.current } as Record<FormKey, unknown>;
      const withCapture = keys.includes("capture");
      const wontFix = keys.includes("reason");   // the dialog shows it; the status was never set here
      const keep: FormKey[] = [];
      for (const key of keys) {
        if (key === "reason" || (wontFix && key === "status")) continue;
        const k = key as FormKey;
        if (saver.holds(k)) continue;   // a newer change of it is on its way
        const text = KEEP_ON_FAIL.has(k) && !(withCapture && k === "pins");
        if (text || !refused) keep.push(k);
        else {
          next[k] = server[k];
          unsaved.current.delete(k);
        }
      }
      setUnsaved(keep, true);
      setForm(next as unknown as IssueForm);
    },
  });
  holdsRef.current = (k) => focused.current === k || saver.holds(k) || unsaved.current.has(k);
  const saverRef = React.useRef(saver);
  saverRef.current = saver;

  // a poll answer: taken unless it is older than what is shown
  React.useEffect(() => {
    if ((issue.updated_at ?? "") < (baseRef.current.updated_at ?? "")) return;
    if (issue === baseRef.current) return;
    absorb(issue);
  }, [issue, absorb]);

  /** The unsaved changes as they are now; a blank title is not sent (the server refuses it). */
  const unsavedPatch = React.useCallback((): IssuePatch => {
    const out: Record<string, unknown> = {};
    for (const k of unsaved.current) {
      if (k === "title" && !formRef.current.title.trim()) continue;
      out[k] = formRef.current[k];
    }
    return out as IssuePatch;
  }, [formRef]);

  /** Send `patch` with every unsaved change (a failed save goes again with the next change). */
  const save = React.useCallback((patch: IssuePatch, opts?: { now?: boolean; quiet?: boolean }) => {
    const body = { ...unsavedPatch(), ...patch };
    if (Object.keys(body).length === 0) return Promise.resolve(null);
    return saverRef.current.queue(body, opts);
  }, [unsavedPatch]);

  /** A text field's value, when it differs from the server's. */
  const changed = React.useCallback((key: FormKey): IssuePatch => {
    const value = formRef.current[key];
    return same(value, formOf(baseRef.current)[key]) ? {} : { [key]: value } as IssuePatch;
  }, [formRef]);

  // leaving the issue (another row, Back, Close): the focused field and every unsaved change go now
  React.useEffect(() => () => {
    const k = focused.current;
    focused.current = null;
    if (gone.current) return;
    void save(k ? changed(k) : {}, { now: true });
  }, [save, changed]);

  const retry = () => { void save({}, { now: true }); };

  const on: Handlers = {
    type: (key, value) => setForm({ ...formRef.current, [key]: value }),
    focus: (key) => { focused.current = key; },
    blur: (key) => {
      if (focused.current === key) focused.current = null;
      if (key === "title" && !formRef.current.title.trim()) {
        // kept as typed and marked unsaved; the server refuses a blank title
        if (!same(formRef.current.title, baseRef.current.title)) {
          setUnsaved(["title"], true);
          toast(TITLE_BLANK, "danger");
        }
        return;
      }
      void save(changed(key));
    },
    choose: (patch, now = false) => {
      setForm({ ...formRef.current, ...patch });
      void save(patch as IssuePatch, { now });
    },
    appendSteps: (added) => on.choose({ repro: [...formRef.current.repro, ...added] }),
    editingSteps: (editing) => {
      if (editing) focused.current = "repro";
      else if (focused.current === "repro") focused.current = null;
    },
    addDoc: async (path) => {
      const docs = formRef.current.docs;
      if (docs.includes(path)) return null;
      const next = [...docs, path];
      setForm({ ...formRef.current, docs: next });
      // the field shows a refusal itself: no toast as well
      const error = await save({ docs: next }, { now: true, quiet: true });
      return error ? error.message : null;
    },
    status: (value) => {
      if (value === "wont_fix") setAskWontFix(true);
      else on.choose({ status: value });
    },
  };
  const missing = Boolean(base.capture) && base.capture_path === null && form.capture === base.capture;
  const state = saver.busy ? "saving" : unsavedCount > 0 ? "failed" : "saved";
  return (
    <div data-testid="issue-editor" style={{ display: "flex", flexDirection: "column", gap: 16, minWidth: 0 }}>
      <EditorHead label={keepProductName(issue.id + " · " + issue.project)} onClose={onClose}>
        <SaveBadge state={state} onRetry={retry} />
      </EditorHead>
      <Fields form={form} issueId={issue.id} areas={areas} captures={captures} missing={missing} statusLocked={false} on={on} />
      {askWontFix && (
        <WontFixDialog id={issue.id} onClose={() => setAskWontFix(false)}
          onConfirm={async (reason) => {
            // the dialog shows a refusal itself: no toast as well
            const error = await save({ status: "wont_fix", reason }, { now: true, quiet: true });
            return error ? error.message : null;
          }} />
      )}
    </div>
  );
}

export interface NewIssueProps {
  initial: IssueDraft;
  projects: readonly string[];
  areasOf: (project: string) => string[];
  captures: Capture[] | null;
  onCreated: (issue: Issue) => void;
  onClose: () => void;
}

/**
 * A new issue: the form is a draft in localStorage (one key) until Save creates the bug ticket
 * (POST), which needs a title and a project; then it opens by its ticket id (memory #382).
 */
export function NewIssueEditor({ initial, projects, areasOf, captures, onCreated, onClose }: NewIssueProps) {
  const toast = useToast();
  const [form, formRef, setFormNow] = useForm<IssueDraft>(() => initial);
  const [saving, setSaving] = React.useState(false);
  const inFlight = React.useRef(false);
  const setForm = (next: IssueDraft) => {
    setFormNow(next);
    writeIssueDraft(next);
  };
  const on: Handlers = {
    type: (key, value) => setForm({ ...formRef.current, [key]: value }),
    focus: () => undefined,
    blur: () => undefined,
    choose: (patch) => setForm({ ...formRef.current, ...patch }),
    appendSteps: (added) => setForm({ ...formRef.current, repro: [...formRef.current.repro, ...added] }),
    editingSteps: () => undefined,
    addDoc: async (path) => {
      if (!formRef.current.docs.includes(path)) setForm({ ...formRef.current, docs: [...formRef.current.docs, path] });
      return null;
    },
    status: () => undefined,
  };
  const ready = form.title.trim() !== "" && form.project !== "";
  const save = async () => {
    if (!ready || inFlight.current) return;
    inFlight.current = true;
    setSaving(true);
    const { status: _status, ...body } = formRef.current;
    void _status;
    try {
      const created = await apiPost<Issue>("/api/issues", body);
      clearIssueDraft();
      onCreated(created);
    } catch (err) {
      toast(keepOwnCase(err instanceof ApiError ? err.message : String(err)), "danger");
    } finally {
      inFlight.current = false;
      setSaving(false);
    }
  };
  const missing = form.capture !== null && captures !== null && !captures.some((c) => c.id === form.capture);
  return (
    <div data-testid="issue-editor" data-new="" style={{ display: "flex", flexDirection: "column", gap: 16, minWidth: 0 }}>
      <EditorHead label="New issue" onClose={onClose}>
        <div style={{ width: 220 }}>
          <Select aria-label="Project" value={form.project} onChange={(e) => setForm({ ...formRef.current, project: e.target.value })}
            options={[{ value: "", label: "Choose a project" }, ...projects.map((p) => ({ value: p, label: p }))]} />
        </div>
      </EditorHead>
      <Fields form={form} issueId={null} areas={areasOf(form.project)} captures={captures} missing={missing} statusLocked on={on} />
      <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap", borderTop: "1px solid var(--border-soft)", paddingTop: 12 }}>
        <Button size="sm" icon={<Icon icon={Save} size={14} />} disabled={!ready || saving} onClick={() => void save()}>Save</Button>
        <span style={{ ...kitMono, color: "var(--text-faint)" }}>
          {form.project ? keepProductName("Save creates a bug ticket in " + form.project) : "Choose a project and write a title to save"}
        </span>
      </div>
    </div>
  );
}

/** The "+ NEW ISSUE" row at the bottom of the list. */
export function NewIssueRow({ onClick }: { onClick: () => void }) {
  return (
    <button type="button" data-testid="new-issue-row" onClick={onClick} style={{ all: "unset", cursor: "pointer", display: "block", padding: "12px 16px", ...kitMono, color: "var(--text-faint)" }}>
      + New issue
    </button>
  );
}
