import * as React from "react";
import "./Dialog.css";

/** Modal plate over a solid paper scrim (no blur). Mono title strip, footer for actions. */
export interface DialogProps {
  open: boolean;
  title: React.ReactNode;
  onClose?: () => void;
  /** Action row, typically Buttons. */
  footer?: React.ReactNode;
  /** Render without the fixed scrim (for previews). @default false */
  inline?: boolean;
  /** The panel's width (a CSS length); the stylesheet's min(440px, 90vw) when left out. */
  width?: string;
  children?: React.ReactNode;
}

export function Dialog({ open, title, onClose, footer, children, inline = false, width }: DialogProps) {
  if (!open) return null;
  const panel = (
    <div className="spx-dialog" role="dialog" aria-label={typeof title === "string" ? title : undefined} style={width ? { width } : undefined}>
      <div className="spx-dialog__head"><span className="spx-dialog__title">{title}</span><button className="spx-dialog__x" aria-label="Close" onClick={onClose}>×</button></div>
      <div className="spx-dialog__body">{children}</div>
      {footer && <div className="spx-dialog__foot">{footer}</div>}
    </div>
  );
  if (inline) return panel;
  return <div className="spx-dialog-scrim" onClick={(e) => { if (e.target === e.currentTarget && onClose) onClose(); }}>{panel}</div>;
}
