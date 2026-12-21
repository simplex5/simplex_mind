import * as React from "react";
import "./StatReadout.css";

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

export function StatReadout({ label, value, unit, delta, deltaTone = "ok", style, className = "" }: StatReadoutProps) {
  return (
    <div className={`spx-stat ${className}`} style={style}>
      <span className="spx-stat__label">{label}</span>
      <span className="spx-stat__value">{value}{unit && <span className="spx-stat__unit">{unit}</span>}</span>
      {delta && <span className="spx-stat__delta" style={{ color: `var(--${deltaTone})` }}>{delta}</span>}
    </div>
  );
}
