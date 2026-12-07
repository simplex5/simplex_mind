import React from "react";
const spxFieldCss = `
.spx-field{display:flex;flex-direction:column;gap:6px}
.spx-field__label{font-family:var(--font-mono);font-size:10.5px;font-weight:500;letter-spacing:var(--tracking-label);text-transform:uppercase;color:var(--text-label)}
.spx-field__hint{font-size:12px;color:var(--text-faint)}
.spx-field__hint--error{color:var(--danger);font-family:var(--font-mono);font-size:11px;letter-spacing:0.04em;text-transform:uppercase}
.spx-input{display:flex;align-items:center;gap:8px;height:36px;padding:0 12px;background:var(--surface-card);border:1px solid var(--border-soft);border-radius:var(--radius-0);font-family:var(--font-mono);font-size:13px;color:var(--text-bright);transition:border-color var(--dur-fast)}
.spx-input:hover{border-color:var(--border-default)}
.spx-input:focus-within{border-color:var(--phosphor);outline:2px solid var(--focus-ring);outline-offset:1px}
.spx-input input{all:unset;flex:1;min-width:0}
.spx-input input::placeholder{color:var(--text-faint)}
.spx-input--error{border-color:var(--danger)}
.spx-input__unit{font-size:11px;letter-spacing:0.06em;color:var(--text-faint);text-transform:uppercase}
.spx-input--disabled{opacity:.5;pointer-events:none;background:var(--surface-sunken)}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-field-css")) { const s = document.createElement("style"); s.id = "spx-field-css"; s.textContent = spxFieldCss; document.head.appendChild(s); }
export function Input({ label, hint, error, unit, disabled, style, className = "", ...rest }) {
  return (
    <label className={`spx-field ${className}`} style={style}>
      {label && <span className="spx-field__label">{label}</span>}
      <span className={`spx-input ${error ? "spx-input--error" : ""} ${disabled ? "spx-input--disabled" : ""}`}>
        <input disabled={disabled} {...rest} />
        {unit && <span className="spx-input__unit">{unit}</span>}
      </span>
      {error ? <span className="spx-field__hint spx-field__hint--error">{error}</span> : hint ? <span className="spx-field__hint">{hint}</span> : null}
    </label>
  );
}
