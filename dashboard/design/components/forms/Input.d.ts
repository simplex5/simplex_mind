import * as React from "react";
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
export declare function Input(props: InputProps): JSX.Element;
