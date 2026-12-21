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
  /** A star after the label (read as "(required)") and aria-required; the browser's own validation is not used. */
  required?: boolean;
}

/** The star a required field's label carries; a screen reader reads it as "(required)". */
export function RequiredMark() {
  return (
    <span className="spx-field__required" data-testid="required-mark">
      <span aria-hidden="true">*</span>
      <span className="spx-field__sr">(required)</span>
    </span>
  );
}

export function Input({ label, hint, error, unit, required = false, disabled, style, className = "", ...rest }: InputProps) {
  return (
    <label className={`spx-field ${className}`} style={style}>
      {label && <span className="spx-field__label">{label}{required && <RequiredMark />}</span>}
      <span className={`spx-input ${error ? "spx-input--error" : ""} ${disabled ? "spx-input--disabled" : ""}`}>
        <input disabled={disabled} aria-required={required || undefined} {...rest} />
        {unit && <span className="spx-input__unit">{unit}</span>}
      </span>
      {error ? <span className="spx-field__hint spx-field__hint--error">{error}</span> : hint ? <span className="spx-field__hint">{hint}</span> : null}
    </label>
  );
}
