import * as React from "react";
/** Mono session transcript / event log: time · kind · message rows with dashed hairline separators. */
export interface LogStreamProps {
  lines: { time: string; kind?: "user" | "agent" | "tool" | "ok" | "warn" | "error"; text: React.ReactNode }[];
  /** Ink-filled terminal surface. @default false */
  inverse?: boolean;
  style?: React.CSSProperties;
  className?: string;
}
export declare function LogStream(props: LogStreamProps): JSX.Element;
