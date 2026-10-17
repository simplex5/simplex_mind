import * as React from "react";
import { Toast, type ToastProps } from "../components/feedback/Toast";

type ToastKind = NonNullable<ToastProps["kind"]>;
export type ShowToast = (text: React.ReactNode, kind?: ToastKind) => void;

/** How long a toast stays up. */
export const TOAST_MS = 3200;

const ToastContext = React.createContext<ShowToast | null>(null);

/** Show a toast in the bottom-left stack: `useToast()("Saved", "ok")`. */
export function useToast(): ShowToast {
  const show = React.useContext(ToastContext);
  if (!show) throw new Error("useToast() is used outside <ToastProvider>");
  return show;
}

export function ToastProvider({ children }: { children?: React.ReactNode }) {
  const [toasts, setToasts] = React.useState<{ id: number; text: React.ReactNode; kind: ToastKind }[]>([]);
  const nextId = React.useRef(0);
  const dismiss = React.useCallback((id: number) => setToasts((t) => t.filter((x) => x.id !== id)), []);
  const show = React.useCallback<ShowToast>((text, kind = "ok") => {
    const id = ++nextId.current;
    setToasts((t) => [...t, { id, text, kind }]);
    setTimeout(() => dismiss(id), TOAST_MS);
  }, [dismiss]);
  return (
    <ToastContext.Provider value={show}>
      {children}
      <div style={{ position: "fixed", left: 264, bottom: 28, display: "flex", flexDirection: "column", gap: 8, zIndex: 50 }}>
        {toasts.map((t) => <Toast key={t.id} kind={t.kind} onDismiss={() => dismiss(t.id)}>{t.text}</Toast>)}
      </div>
    </ToastContext.Provider>
  );
}
