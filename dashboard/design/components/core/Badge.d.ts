import * as React from "react";
/** Mono uppercase status stamp, square with hairline border. */
export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  /** @default "neutral" */
  tone?: "neutral" | "ok" | "warn" | "danger" | "accent" | "purple" | "info" | "ink";
  /** Leading status node-dot. @default false */
  dot?: boolean;
  children?: React.ReactNode;
}
export declare function Badge(props: BadgeProps): JSX.Element;
