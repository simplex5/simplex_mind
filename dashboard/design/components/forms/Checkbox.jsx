import React from "react";
const spxCheckCss = `
.spx-check{display:inline-flex;align-items:center;gap:10px;cursor:pointer;font-size:13.5px;user-select:none}
.spx-check input{position:absolute;opacity:0;width:0;height:0}
.spx-check__box{width:16px;height:16px;flex:none;border:2px solid var(--border-default);background:transparent;display:flex;align-items:center;justify-content:center;transition:background var(--dur-fast)}
.spx-check__box svg{opacity:0;transition:opacity var(--dur-fast)}
.spx-check input:checked+.spx-check__box{background:var(--phosphor);border-color:var(--phosphor)}
.spx-check input:checked+.spx-check__box svg{opacity:1}
.spx-check input:focus-visible+.spx-check__box{outline:2px solid var(--focus-ring);outline-offset:2px}
.spx-check--disabled{opacity:.4;pointer-events:none}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-check-css")) { const s = document.createElement("style"); s.id = "spx-check-css"; s.textContent = spxCheckCss; document.head.appendChild(s); }
export function Checkbox({ label, disabled, style, className = "", ...rest }) {
  return (
    <label className={`spx-check ${disabled ? "spx-check--disabled" : ""} ${className}`} style={style}>
      <input type="checkbox" disabled={disabled} {...rest} />
      <span className="spx-check__box"><svg width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="var(--paper-1)" strokeWidth="1.8"><path d="M1.5 5.5 4 8l4.5-6"/></svg></span>
      {label && <span>{label}</span>}
    </label>
  );
}
