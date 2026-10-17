import * as React from "react";
import "./Input.css"; // shares .spx-field label/hint styles
import "./Select.css";

/** Native select styled as a mono drafting field. */
export interface SelectProps extends React.SelectHTMLAttributes<HTMLSelectElement> {
  label?: React.ReactNode;
  hint?: React.ReactNode;
  /** Strings or {value,label} pairs; a pair with `disabled` is shown but cannot be chosen. */
  options?: (string | { value: string; label: string; disabled?: boolean })[];
  /** A 28 px box with tighter padding, for a narrow head (a Board column's sort). */
  compact?: boolean;
}

export function Select({ label, hint, options = [], disabled, compact = false, style, className = "", ...rest }: SelectProps) {
  return (
    <label className={`spx-field ${className}`} style={style}>
      {label && <span className="spx-field__label">{label}</span>}
      <span className={`spx-select ${disabled ? "spx-select--disabled" : ""} ${compact ? "spx-select--compact" : ""}`}>
        <select disabled={disabled} {...rest}>
          {options.map((o) => typeof o === "string" ? <option key={o} value={o}>{o}</option> : <option key={o.value} value={o.value} disabled={o.disabled}>{o.label}</option>)}
        </select>
        <svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.5"><path d="M2.5 4.5 6 8l3.5-3.5"/></svg>
      </span>
      {hint && <span className="spx-field__hint">{hint}</span>}
    </label>
  );
}
