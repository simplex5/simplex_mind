import * as React from "react";
import "./Meter.css";

/** Hatched capacity bar with optional dashed accent limit mark; over-limit hatches turn --danger. */
export interface MeterProps {
  label?: React.ReactNode;
  value: number;
  max: number;
  unit?: string;
  /** Budget line; drawn as a dashed accent tick. */
  limit?: number;
  /** Paint the over-limit state; by default it is value > limit. A caller whose own rule decides (the server's circling flag) passes it. */
  over?: boolean;
  style?: React.CSSProperties;
  className?: string;
}

export function Meter({ label, value, max, unit = "", limit, over: overGiven, style, className = "" }: MeterProps) {
  const over = overGiven ?? (limit !== undefined && value > limit);
  const pct = Math.min(100, (value / max) * 100);
  return (
    <div className={`spx-meter ${className}`} style={style}>
      {label && <div className="spx-meter__head"><span>{label}</span><span style={over ? { color: "var(--danger)" } : undefined}>{value} / {max} {unit}</span></div>}
      <div className="spx-meter__track" role="meter" aria-valuenow={value} aria-valuemin={0} aria-valuemax={max}>
        <div className={`spx-meter__fill ${over ? "spx-meter__fill--over" : ""}`} style={{ width: `${pct}%` }}></div>
        {limit !== undefined && <div className="spx-meter__mark" style={{ left: `${(limit / max) * 100}%` }} title={`Limit ${limit} ${unit}`}></div>}
      </div>
    </div>
  );
}
