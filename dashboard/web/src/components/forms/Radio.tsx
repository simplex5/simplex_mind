import * as React from "react";
import "./Radio.css";

/** Radio drawn as a ringed node-dot. */
export interface RadioProps extends React.InputHTMLAttributes<HTMLInputElement> {
  label?: React.ReactNode;
}

export function Radio({ label, disabled, style, className = "", ...rest }: RadioProps) {
  return (
    <label className={`spx-radio ${disabled ? "spx-radio--disabled" : ""} ${className}`} style={style}>
      <input type="radio" disabled={disabled} {...rest} />
      <span className="spx-radio__dot"></span>
      {label && <span>{label}</span>}
    </label>
  );
}
