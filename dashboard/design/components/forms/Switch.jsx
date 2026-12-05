import React from "react";
const spxSwitchCss = `
.spx-switch{display:inline-flex;align-items:center;gap:10px;cursor:pointer;font-size:13.5px;user-select:none}
.spx-switch input{position:absolute;opacity:0;width:0;height:0}
.spx-switch__track{width:34px;height:18px;flex:none;border:2px solid var(--border-default);background:transparent;position:relative;transition:background var(--dur-fast)}
.spx-switch__track::after{content:"";position:absolute;top:2px;left:2px;width:11px;height:11px;background:var(--lavender);transition:transform var(--dur-fast) var(--ease-draft),background var(--dur-fast)}
.spx-switch input:checked+.spx-switch__track{background:var(--phosphor);border-color:var(--phosphor)}
.spx-switch input:checked+.spx-switch__track::after{transform:translateX(16px);background:var(--screen)}
.spx-switch input:focus-visible+.spx-switch__track{outline:2px solid var(--focus-ring);outline-offset:2px}
.spx-switch--disabled{opacity:.4;pointer-events:none}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-switch-css")) { const s = document.createElement("style"); s.id = "spx-switch-css"; s.textContent = spxSwitchCss; document.head.appendChild(s); }
export function Switch({ label, disabled, style, className = "", ...rest }) {
  return (
    <label className={`spx-switch ${disabled ? "spx-switch--disabled" : ""} ${className}`} style={style}>
      <input type="checkbox" role="switch" disabled={disabled} {...rest} />
      <span className="spx-switch__track"></span>
      {label && <span>{label}</span>}
    </label>
  );
}
