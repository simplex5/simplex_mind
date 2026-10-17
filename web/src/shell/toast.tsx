import * as React from "react";
import { Toast, type ToastProps } from "../components/feedback/Toast";

type ToastKind = NonNullable<ToastProps["kind"]>;
/** A button on the toast (Undo): pressing it closes the toast and runs `onAction`. */
export interface ToastAction { label: string; onAction: () => void }
export type ShowToast = (text: React.ReactNode, kind?: ToastKind, action?: ToastAction) => void;

/** How long a toast stays up. */
export const TOAST_MS = 3200;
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

export function ToastProvider({ children }: { children?: React.ReactNode }) {
  const [toasts, setToasts] = React.useState<{ id: number; text: React.ReactNode; kind: ToastKind; action?: ToastAction }[]>([]);
  const nextId = React.useRef(0);
  const dismiss = React.useCallback((id: number) => setToasts((t) => t.filter((x) => x.id !== id)), []);
  const show = React.useCallback<ShowToast>((text, kind = "ok", action) => {
    const id = ++nextId.current;
    setToasts((t) => [...t, { id, text, kind, action }]);
    setTimeout(() => dismiss(id), TOAST_MS);
  }, [dismiss]);
  return (
    <ToastContext.Provider value={show}>
      {children}
      <div data-testid="toasts" style={{ position: "fixed", left: TOAST_LEFT_PX, bottom: 28, maxWidth: TOAST_MAX_WIDTH, overflowWrap: "anywhere", display: "flex", flexDirection: "column", gap: 8, zIndex: 50 }}>
        {toasts.map((t) => (
          <Toast key={t.id} kind={t.kind} onDismiss={() => dismiss(t.id)}>
            {t.text}
            {t.action && <button style={actionStyle} onClick={() => { dismiss(t.id); t.action?.onAction(); }}>{t.action.label}</button>}
          </Toast>
        ))}
      </div>
    </ToastContext.Provider>
  );
}
