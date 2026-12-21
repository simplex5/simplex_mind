import * as React from "react";
/** Hatched capacity bar with optional dashed accent limit mark; over-limit hatches turn --danger. */
export interface MeterProps {
  label?: React.ReactNode;
  value: number;
  max: number;
  unit?: string;
  /** Budget line; drawn as a dashed accent tick. */
  limit?: number;
  style?: React.CSSProperties;
  className?: string;
}
export declare function Meter(props: MeterProps): JSX.Element;
