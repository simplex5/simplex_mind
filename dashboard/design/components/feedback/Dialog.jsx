import React from "react";
const spxDialogCss = `
.spx-dialog-scrim{position:fixed;inset:0;background:rgba(16,17,20,0.82);display:flex;align-items:center;justify-content:center;z-index:100}
.spx-dialog{background:var(--screen);border:2px solid var(--lavender);width:min(440px,90vw)}
.spx-dialog__head{display:flex;align-items:center;justify-content:space-between;padding:10px 16px;border-bottom:2px solid var(--border-default)}
.spx-dialog__title{font-family:var(--font-display);font-size:var(--display-sm);font-weight:400;text-transform:uppercase;color:var(--phosphor)}
.spx-dialog__x{all:unset;cursor:pointer;font-size:16px;line-height:1;padding:2px 4px}
.spx-dialog__x:hover{color:var(--phosphor)}
.spx-dialog__body{padding:16px;font-size:13.5px}
.spx-dialog__foot{display:flex;justify-content:flex-end;gap:8px;padding:12px 16px;border-top:1px solid var(--border-soft)}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-dialog-css")) { const s = document.createElement("style"); s.id = "spx-dialog-css"; s.textContent = spxDialogCss; document.head.appendChild(s); }
export function Dialog({ open, title, onClose, footer, children, inline = false }) {
  if (!open) return null;
  const panel = (
    <div className="spx-dialog" role="dialog" aria-label={typeof title === "string" ? title : undefined}>
      <div className="spx-dialog__head"><span className="spx-dialog__title">{title}</span><button className="spx-dialog__x" aria-label="Close" onClick={onClose}>×</button></div>
      <div className="spx-dialog__body">{children}</div>
      {footer && <div className="spx-dialog__foot">{footer}</div>}
    </div>
  );
  if (inline) return panel;
  return <div className="spx-dialog-scrim" onClick={(e) => { if (e.target === e.currentTarget && onClose) onClose(); }}>{panel}</div>;
}
