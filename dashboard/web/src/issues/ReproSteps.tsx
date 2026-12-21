import * as React from "react";
import { ChevronDown, ChevronUp, Mic, Square, X } from "lucide-react";
import { Button } from "../components/core/Button";
import { Input } from "../components/forms/Input";
import { Icon } from "../components/Icon";
import { kitMono } from "../shell/kit";
import { useToast } from "../shell/toast";
import { splitDictation } from "./model";

export const DICTATION_UNAVAILABLE = "Dictation is not available in this browser";

/** The part of the Web Speech API's recognizer the Dictate button uses. */
interface Recognizer {
  continuous: boolean;
  interimResults: boolean;
  onresult: ((e: { resultIndex: number; results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }> }) => void) | null;
  onend: (() => void) | null;
  onerror: ((e: { error?: string }) => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
}
type RecognizerClass = new () => Recognizer;

/** `SpeechRecognition`, or Chrome's `webkitSpeechRecognition`, or null where the browser has neither. */
export function speechRecognition(): RecognizerClass | null {
  const w = window as unknown as { SpeechRecognition?: RecognizerClass; webkitSpeechRecognition?: RecognizerClass };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

const iconBtn: React.CSSProperties = { all: "unset", cursor: "pointer", display: "grid" };

/**
 * One step being edited in place: Enter or leaving the field keeps the text, Escape puts the old one
 * back. `onDraft` hears every keystroke, so the editor can keep an edit it is left with and no blur
 * comes (keyboard Back unmounts the field without one).
 */
function StepEdit({ index, text, onDone, onDraft }: { index: number; text: string; onDone: (value: string | null) => void; onDraft?: (value: string) => void }) {
  const [value, setValue] = React.useState(text);
  const finished = React.useRef(false);
  const finish = (v: string | null) => {
    if (finished.current) return;
    finished.current = true;
    onDone(v);
  };
  return (
    <Input aria-label={"Step " + (index + 1)} value={value} autoFocus onChange={(e) => { setValue(e.target.value); onDraft?.(e.target.value); }}
      onKeyDown={(e) => {
        if (e.key === "Enter") finish(value);
        if (e.key === "Escape") finish(null);
      }}
      onBlur={() => finish(value)} />
  );
}

/**
 * Repro steps (README §1b): the numbered list with up, down and remove, each step's text editable in
 * place (click it), an input with Add, and Dictate, which splits what is said into steps
 * (splitDictation, ruling R-D26). `onChange` gets the whole new list; `onAppend` gets dictated steps
 * to add to the list as it is when they arrive; `onEditing` says while a step is being edited, and
 * `onEditDraft` gives that step's index and text as typed (DASH-D1-009 F15).
 */
export function ReproSteps({ steps, onChange, onAppend, onEditing, onEditDraft }: {
  steps: readonly string[]; onChange: (next: string[]) => void; onAppend: (added: string[]) => void; onEditing?: (editing: boolean) => void;
  onEditDraft?: (index: number, text: string) => void;
}) {
  const toast = useToast();
  const [draft, setDraft] = React.useState("");
  const [editing, setEditing] = React.useState<number | null>(null);
  const startEdit = (i: number) => {
    setEditing(i);
    onEditing?.(true);
  };
  const endEdit = (i: number, value: string | null) => {
    setEditing(null);
    const v = value?.trim() ?? "";
    // Escape, or a step left blank, keeps the step as it was
    if (v && v !== steps[i]) onChange(steps.map((s, j) => (j === i ? v : s)));
    onEditing?.(false);
  };
  const [rec, setRec] = React.useState(false);
  const recRef = React.useRef<Recognizer | null>(null);
  const append = React.useRef(onAppend);
  append.current = onAppend;
  React.useEffect(() => () => { recRef.current?.abort(); }, []);
  const add = () => {
    const v = draft.trim();
    if (!v) return;
    onChange([...steps, v]);
    setDraft("");
  };
  const move = (i: number, d: number) => {
    const j = i + d;
    if (j < 0 || j >= steps.length) return;
    const n = [...steps];
    [n[i], n[j]] = [n[j] as string, n[i] as string];
    onChange(n);
  };
  const toggleRec = () => {
    if (rec) {
      recRef.current?.stop();
      setRec(false);
      return;
    }
    const SR = speechRecognition();
    if (!SR) {
      toast(DICTATION_UNAVAILABLE, "warn");
      return;
    }
    const r = new SR();
    r.continuous = true;
    r.interimResults = false;
    r.onresult = (e) => {
      const said: string[] = [];
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const res = e.results[i];
        if (res && res.isFinal) said.push(...splitDictation(res[0].transcript));
      }
      if (said.length) append.current(said);
    };
    r.onerror = (e) => { if (e.error && e.error !== "no-speech" && e.error !== "aborted") toast("Dictation stopped: " + e.error, "warn"); };
    r.onend = () => { setRec(false); recRef.current = null; };
    recRef.current = r;
    try {
      r.start();
      setRec(true);
    } catch (err) {
      recRef.current = null;
      toast("Dictation stopped: " + (err instanceof Error ? err.message : String(err)), "warn");
    }
  };
  return (
    <div data-testid="repro" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 10, justifyContent: "space-between", flexWrap: "wrap" }}>
        <span style={kitMono}>Repro steps</span>
        <Button size="sm" variant={rec ? "danger" : "ghost"} icon={<Icon icon={rec ? Square : Mic} size={14} />} onClick={toggleRec}>{rec ? "Stop dictation" : "Dictate"}</Button>
      </div>
      {steps.length > 0 && (
        <ol style={{ margin: 0, padding: 0, listStyle: "none", border: "1px solid var(--border-soft)" }}>
          {steps.map((s, i) => (
            <li key={i} data-testid="repro-step" style={{ display: "grid", gridTemplateColumns: "28px minmax(0,1fr) auto", gap: 10, alignItems: "center", padding: "6px 10px", borderTop: i ? "1px solid var(--border-hair)" : 0 }}>
              <span style={{ fontFamily: "var(--font-display)", fontSize: 20, color: "var(--phosphor)", lineHeight: 1 }}>{i + 1}.</span>
              {editing === i
                ? <StepEdit index={i} text={s} onDone={(v) => endEdit(i, v)} onDraft={onEditDraft ? (v) => onEditDraft(i, v) : undefined} />
                : <span role="button" tabIndex={0} aria-label={"Edit step " + (i + 1)} title="Click to edit" onClick={() => startEdit(i)}
                  onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); startEdit(i); } }}
                  style={{ fontSize: 13.5, overflowWrap: "anywhere", cursor: "text" }}>{s}</span>}
              <span style={{ display: "flex", gap: 2, color: "var(--text-faint)" }}>
                <button type="button" aria-label={"Move step " + (i + 1) + " up"} onClick={() => move(i, -1)} style={iconBtn}><Icon icon={ChevronUp} size={14} /></button>
                <button type="button" aria-label={"Move step " + (i + 1) + " down"} onClick={() => move(i, 1)} style={iconBtn}><Icon icon={ChevronDown} size={14} /></button>
                <button type="button" aria-label={"Remove step " + (i + 1)} onClick={() => onChange(steps.filter((_, j) => j !== i))} style={iconBtn}><Icon icon={X} size={14} /></button>
              </span>
            </li>
          ))}
        </ol>
      )}
      <div style={{ display: "flex", gap: 10, alignItems: "flex-end" }}>
        <div style={{ flex: 1 }}>
          <Input aria-label="New step" placeholder={rec ? "Listening. Say then between steps" : "Add a step and press Enter"} value={draft}
            onChange={(e) => setDraft(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") add(); }} />
        </div>
        <Button size="sm" variant="secondary" onClick={add}>Add</Button>
      </div>
    </div>
  );
}
