import * as React from "react";
import "./Switch.css";

/** Rectangular toggle with a square thumb; on = solid ink track. */
export interface SwitchProps extends React.InputHTMLAttributes<HTMLInputElement> {
  label?: React.ReactNode;
}

export function Switch({ label, disabled, style, className = "", ...rest }: SwitchProps) {
  return (
    <label className={`spx-switch ${disabled ? "spx-switch--disabled" : ""} ${className}`} style={style}>
      <input type="checkbox" role="switch" disabled={disabled} {...rest} />
      <span className="spx-switch__track"></span>
      {label && <span>{label}</span>}
    </label>
  );
}
