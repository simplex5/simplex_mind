import * as React from "react";
import "./Input.css";

/** Mono text input with uppercase label, optional unit suffix and error line. */
export interface InputProps extends Omit<React.InputHTMLAttributes<HTMLInputElement>, "size"> {
  /** Mono uppercase label above the field. */
  label?: React.ReactNode;
  /** Quiet helper line below. */
  hint?: React.ReactNode;
  /** Error message; also paints the border --danger. */
  error?: React.ReactNode;
  /** Unit suffix inside the field, e.g. "kW", "U". */
  unit?: string;
}

export function Input({ label, hint, error, unit, disabled, style, className = "", ...rest }: InputProps) {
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
