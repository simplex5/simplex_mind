import * as React from "react";
import { Toast, type ToastProps } from "../components/feedback/Toast";

type ToastKind = NonNullable<ToastProps["kind"]>;
/** A button on the toast (Undo): pressing it closes the toast and runs `onAction`. */
export interface ToastAction { label: string; onAction: () => void }
export type ShowToast = (text: React.ReactNode, kind?: ToastKind, action?: ToastAction) => void;

/** How long a toast stays up. */
export const TOAST_MS = 3200;
/** How long a toast with an action (Undo) stays up, the time paused while the pointer is on it (DASH-D1-012 F1). */
export const ACTION_TOAST_MS = 8000;
/** The stack's distance from the window's left edge: just right of the SideNav. */
export const TOAST_LEFT_PX = 264;
/**
 * A toast's widest (DASH-D1-039): 480px, or the window less the stack's left offset and a 16px
 * margin when that is narrower. A longer message wraps, anywhere if it must (a path has no spaces).
 */
export const TOAST_MAX_WIDTH = `min(480px, calc(100vw - ${TOAST_LEFT_PX + 16}px))`;

const ToastContext = React.createContext<ShowToast | null>(null);

const actionStyle: React.CSSProperties = { all: "unset", cursor: "pointer", marginLeft: 14, color: "var(--phosphor)", textTransform: "uppercase", letterSpacing: "var(--tracking-label)", textDecoration: "underline", textUnderlineOffset: 3 };

/** Show a toast in the bottom-left stack: `useToast()("Saved", "ok")`, or with an action button as a third argument. */
export function useToast(): ShowToast {
  const show = React.useContext(ToastContext);
  if (!show) throw new Error("useToast() is used outside <ToastProvider>");
  return show;
}

interface Shown { id: number; text: React.ReactNode; kind: ToastKind; action?: ToastAction }

/** One toast of the stack, closed after TOAST_MS, or ACTION_TOAST_MS with an action, whose time stands still while hovered. */
function StackedToast({ toast, dismiss }: { toast: Shown; dismiss: (id: number) => void }) {
  const { id, action } = toast;
  const left = React.useRef(action ? ACTION_TOAST_MS : TOAST_MS);
  const started = React.useRef(0);
  const timer = React.useRef<ReturnType<typeof setTimeout> | null>(null);
  const pause = React.useCallback(() => {
    if (timer.current === null) return;
    clearTimeout(timer.current);
    timer.current = null;
    left.current -= Date.now() - started.current;
  }, []);
  const run = React.useCallback(() => {
    if (timer.current !== null) return;
    started.current = Date.now();
    timer.current = setTimeout(() => dismiss(id), Math.max(0, left.current));
  }, [dismiss, id]);
  React.useEffect(() => {
    run();
    return pause;
  }, [run, pause]);
  return (
    <Toast kind={toast.kind} onDismiss={() => dismiss(id)}
      onMouseEnter={action ? pause : undefined} onMouseLeave={action ? run : undefined}>
      {toast.text}
      {action && <button style={actionStyle} onClick={() => { dismiss(id); action.onAction(); }}>{action.label}</button>}
    </Toast>
  );
}

export function ToastProvider({ children }: { children?: React.ReactNode }) {
  const [toasts, setToasts] = React.useState<Shown[]>([]);
  const nextId = React.useRef(0);
  const dismiss = React.useCallback((id: number) => setToasts((t) => t.filter((x) => x.id !== id)), []);
  const show = React.useCallback<ShowToast>((text, kind = "ok", action) => {
    const id = ++nextId.current;
    setToasts((t) => [...t, { id, text, kind, action }]);
  }, []);
  return (
    <ToastContext.Provider value={show}>
      {children}
      <div data-testid="toasts" style={{ position: "fixed", left: TOAST_LEFT_PX, bottom: 28, maxWidth: TOAST_MAX_WIDTH, overflowWrap: "anywhere", display: "flex", flexDirection: "column", gap: 8, zIndex: 50 }}>
        {toasts.map((t) => <StackedToast key={t.id} toast={t} dismiss={dismiss} />)}
      </div>
    </ToastContext.Provider>
  );
}
