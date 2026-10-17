import * as React from "react";
import "./Tag.css";

/** Pill-shaped removable label for filters and attributes — the only pill in the system. */
export interface TagProps extends React.HTMLAttributes<HTMLSpanElement> {
  /** Shows an × remove affordance when provided. */
  onRemove?: () => void;
  children?: React.ReactNode;
}

export function Tag({ onRemove, children, ...rest }: TagProps) {
  return <span className="spx-tag" {...rest}>{children}{onRemove && <button className="spx-tag__x" aria-label="Remove" onClick={onRemove}>×</button>}</span>;
}
