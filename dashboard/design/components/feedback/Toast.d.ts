import * as React from "react";
/** Ink-filled notification strip with a status node-dot; position it yourself (usually bottom-left stack). */
export interface ToastProps extends React.HTMLAttributes<HTMLDivElement> {
  /** @default "info" */
  kind?: "info" | "ok" | "warn" | "danger";
  onDismiss?: () => void;
  children?: React.ReactNode;
}
export declare function Toast(props: ToastProps): JSX.Element;
