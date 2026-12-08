import * as React from "react";
/** Pill-shaped removable label for filters and attributes — the only pill in the system. */
export interface TagProps extends React.HTMLAttributes<HTMLSpanElement> {
  /** Shows an × remove affordance when provided. */
  onRemove?: () => void;
  children?: React.ReactNode;
}
export declare function Tag(props: TagProps): JSX.Element;
