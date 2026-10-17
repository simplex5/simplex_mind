import * as React from "react";
import { Toast, type ToastProps } from "../components/feedback/Toast";

type ToastKind = NonNullable<ToastProps["kind"]>;
/** A button on the toast (Undo): pressing it closes the toast and runs `onAction`. */
export interface ToastAction { label: string; onAction: () => void }
export type ShowToast = (text: React.ReactNode, kind?: ToastKind, action?: ToastAction) => void;

/** How long a toast stays up. */
export const TOAST_MS = 3200;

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
      <div style={{ position: "fixed", left: 264, bottom: 28, display: "flex", flexDirection: "column", gap: 8, zIndex: 50 }}>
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
