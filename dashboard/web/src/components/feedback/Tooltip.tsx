import * as React from "react";
import "./Tooltip.css";

/** Ink label bubble on hover/focus; mono uppercase, keep it to a few words. */
export interface TooltipProps {
  label: React.ReactNode;
  children: React.ReactNode;
  style?: React.CSSProperties;
}

export function Tooltip({ label, children, style }: TooltipProps) {
  return <span className="spx-tip" style={style}>{children}<span className="spx-tip__bubble" role="tooltip">{label}</span></span>;
}
