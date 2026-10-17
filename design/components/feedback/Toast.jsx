import React from "react";
const spxToastCss = `
.spx-toast{display:flex;align-items:center;gap:10px;min-height:40px;padding:8px 14px;background:var(--void);color:var(--text-bright);border:2px solid var(--border-default);font-family:var(--font-mono);font-size:12px;letter-spacing:0.04em}
.spx-toast__dot{width:8px;height:8px;flex:none}
.spx-toast__x{all:unset;cursor:pointer;margin-left:auto;font-size:14px;line-height:1;color:var(--inverse-muted)}
.spx-toast__x:hover{color:var(--phosphor)}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-toast-css")) { const s = document.createElement("style"); s.id = "spx-toast-css"; s.textContent = spxToastCss; document.head.appendChild(s); }
const spxToastDots = { info: "var(--paper-1)", ok: "#6fbf8e", warn: "#e2b64d", danger: "#e86a54" };
export function Toast({ kind = "info", onDismiss, children, style, ...rest }) {
  return (
    <div className="spx-toast" role="status" style={style} {...rest}>
      <span className="spx-toast__dot" style={{ background: spxToastDots[kind] }}></span>
      <span>{children}</span>
      {onDismiss && <button className="spx-toast__x" aria-label="Dismiss" onClick={onDismiss}>×</button>}
    </div>
  );
}
