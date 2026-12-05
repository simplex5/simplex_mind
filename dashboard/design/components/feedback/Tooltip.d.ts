import * as React from "react";
/** Ink label bubble on hover/focus; mono uppercase, keep it to a few words. */
export interface TooltipProps {
  label: React.ReactNode;
  children: React.ReactNode;
  style?: React.CSSProperties;
}
export declare function Tooltip(props: TooltipProps): JSX.Element;
