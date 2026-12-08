import * as React from "react";
/** Drafting dimension line with end ticks, arrowheads and a centred mono value. */
export interface DimLabelProps {
  /** The measurement text, e.g. "1200.0" or "42U". */
  value: string | number;
  /** Line length in px. @default 180 */
  width?: number;
  /** Rotate 90°. @default false */
  vertical?: boolean;
  /** Stroke token name. @default "ink-1" */
  tone?: string;
  style?: React.CSSProperties;
  className?: string;
}
export declare function DimLabel(props: DimLabelProps): JSX.Element;
