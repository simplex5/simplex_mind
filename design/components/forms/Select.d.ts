import * as React from "react";
/** Native select styled as a mono drafting field. */
export interface SelectProps extends React.SelectHTMLAttributes<HTMLSelectElement> {
  label?: React.ReactNode;
  hint?: React.ReactNode;
  /** Strings or {value,label} pairs. */
  options?: (string | { value: string; label: string })[];
}
export declare function Select(props: SelectProps): JSX.Element;
