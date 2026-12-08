import React from "react";
const spxRadioCss = `
.spx-radio{display:inline-flex;align-items:center;gap:10px;cursor:pointer;font-size:13.5px;user-select:none}
.spx-radio input{position:absolute;opacity:0;width:0;height:0}
.spx-radio__dot{width:16px;height:16px;flex:none;border:2px solid var(--border-default);border-radius:50%;background:transparent;display:flex;align-items:center;justify-content:center}
.spx-radio__dot::after{content:"";width:8px;height:8px;border-radius:50%;background:var(--phosphor);transform:scale(0);transition:transform var(--dur-fast) var(--ease-draft)}
.spx-radio input:checked+.spx-radio__dot::after{transform:scale(1)}
.spx-radio input:focus-visible+.spx-radio__dot{outline:2px solid var(--focus-ring);outline-offset:2px}
.spx-radio--disabled{opacity:.4;pointer-events:none}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-radio-css")) { const s = document.createElement("style"); s.id = "spx-radio-css"; s.textContent = spxRadioCss; document.head.appendChild(s); }
export function Radio({ label, disabled, style, className = "", ...rest }) {
  return (
    <label className={`spx-radio ${disabled ? "spx-radio--disabled" : ""} ${className}`} style={style}>
      <input type="radio" disabled={disabled} {...rest} />
      <span className="spx-radio__dot"></span>
      {label && <span>{label}</span>}
    </label>
  );
}
