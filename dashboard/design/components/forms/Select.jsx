import React from "react";
import "./Input.jsx"; // shares .spx-field label/hint styles
const spxSelectCss = `
.spx-select{position:relative;display:flex;align-items:center;height:36px;background:var(--surface-card);border:1px solid var(--border-soft);transition:border-color var(--dur-fast)}
.spx-select:hover{border-color:var(--border-default)}
.spx-select:focus-within{border-color:var(--phosphor);outline:2px solid var(--focus-ring);outline-offset:1px}
.spx-select select{all:unset;appearance:none;-webkit-appearance:none;flex:1;height:100%;padding:0 30px 0 12px;font-family:var(--font-mono);font-size:13px;color:var(--text-bright);cursor:pointer}
.spx-select option{background:var(--screen);color:var(--text-bright)}
.spx-select svg{position:absolute;right:10px;pointer-events:none}
.spx-select--disabled{opacity:.5;pointer-events:none;background:var(--surface-sunken)}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-select-css")) { const s = document.createElement("style"); s.id = "spx-select-css"; s.textContent = spxSelectCss; document.head.appendChild(s); }
export function Select({ label, hint, options = [], disabled, style, className = "", ...rest }) {
  return (
    <label className={`spx-field ${className}`} style={style}>
      {label && <span className="spx-field__label">{label}</span>}
      <span className={`spx-select ${disabled ? "spx-select--disabled" : ""}`}>
        <select disabled={disabled} {...rest}>
          {options.map((o) => typeof o === "string" ? <option key={o} value={o}>{o}</option> : <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
        <svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.5"><path d="M2.5 4.5 6 8l3.5-3.5"/></svg>
      </span>
      {hint && <span className="spx-field__hint">{hint}</span>}
    </label>
  );
}
