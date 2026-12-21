import * as React from "react";
import "./Toast.css";

/** Ink-filled notification strip with a status node-dot; position it yourself (usually bottom-left stack). */
export interface ToastProps extends React.HTMLAttributes<HTMLDivElement> {
  /** @default "info" */
  kind?: "info" | "ok" | "warn" | "danger";
  onDismiss?: () => void;
  children?: React.ReactNode;
}

const spxToastDots: Record<NonNullable<ToastProps["kind"]>, string> = { info: "var(--paper-1)", ok: "#6fbf8e", warn: "#e2b64d", danger: "#e86a54" };

export function Toast({ kind = "info", onDismiss, children, style, ...rest }: ToastProps) {
  return (
    <div className="spx-toast" role="status" style={style} {...rest}>
      <span className="spx-toast__dot" style={{ background: spxToastDots[kind] }}></span>
      <span>{children}</span>
      {onDismiss && <button className="spx-toast__x" aria-label="Dismiss" onClick={onDismiss}>×</button>}
    </div>
  );
}
