import * as React from "react";
/** Big mono number with uppercase label — the primary KPI display. */
export interface StatReadoutProps {
  label: React.ReactNode;
  value: React.ReactNode;
  unit?: string;
  /** e.g. "▲ 1.2 kW vs REV B" */
  delta?: React.ReactNode;
  /** @default "ok" */
  deltaTone?: "ok" | "warn" | "danger" | "accent";
  style?: React.CSSProperties;
  className?: string;
}
export declare function StatReadout(props: StatReadoutProps): JSX.Element;
