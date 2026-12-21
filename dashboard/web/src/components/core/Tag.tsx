import * as React from "react";
import "./Tag.css";

/** Pill-shaped removable label for filters and attributes — the only pill in the system. */
export interface TagProps extends React.HTMLAttributes<HTMLSpanElement> {
  /** Shows an × remove affordance when provided. */
  onRemove?: () => void;
  /** The remove button's accessible name. @default "Remove" */
  removeLabel?: string;
  children?: React.ReactNode;
}

export function Tag({ onRemove, removeLabel = "Remove", children, ...rest }: TagProps) {
  return <span className="spx-tag" {...rest}>{children}{onRemove && <button className="spx-tag__x" aria-label={removeLabel} onClick={onRemove}>×</button>}</span>;
}
