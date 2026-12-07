import * as React from "react";
import "./Checkbox.css";

/** 16px square checkbox; checked fills solid ink. */
export interface CheckboxProps extends React.InputHTMLAttributes<HTMLInputElement> {
  label?: React.ReactNode;
}

export function Checkbox({ label, disabled, style, className = "", ...rest }: CheckboxProps) {
  return (
    <label className={`spx-check ${disabled ? "spx-check--disabled" : ""} ${className}`} style={style}>
      <input type="checkbox" disabled={disabled} {...rest} />
      <span className="spx-check__box"><svg width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="var(--paper-1)" strokeWidth="1.8"><path d="M1.5 5.5 4 8l4.5-6"/></svg></span>
      {label && <span>{label}</span>}
    </label>
  );
}
