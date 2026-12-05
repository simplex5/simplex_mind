import * as React from "react";
import "./LogStream.css";

/** Mono session transcript / event log: time · kind · message rows with dashed hairline separators. */
export interface LogStreamProps {
  /** `log` and `info` are a browser console's own kinds (the Issues editor's captured context, DASH-D1-011). */
  lines: { time: string; kind?: "user" | "agent" | "tool" | "ok" | "warn" | "error" | "log" | "info"; text: React.ReactNode }[];
  /** Ink-filled terminal surface. @default false */
  inverse?: boolean;
  style?: React.CSSProperties;
  className?: string;
}

const spxLogTones: Record<NonNullable<LogStreamProps["lines"][number]["kind"]>, string> = { user: "var(--accent)", agent: "inherit", tool: "var(--lavender)", ok: "var(--ok)", warn: "var(--warn)", error: "var(--danger)", log: "inherit", info: "var(--info)" };

export function LogStream({ lines = [], inverse = false, style, className = "" }: LogStreamProps) {
  return (
    <div className={`spx-log ${inverse ? "spx-log--inverse" : ""} ${className}`} style={style}>
      {lines.map((l, i) => (
        <div key={i} className="spx-log__row">
          <span className="spx-log__t">{l.time}</span>
          <span className="spx-log__k" style={{ color: spxLogTones[l.kind || "agent"] }}>{l.kind || "agent"}</span>
          <span className="spx-log__m" style={l.kind === "error" ? { color: "var(--danger)" } : undefined}>{l.text}</span>
        </div>
      ))}
    </div>
  );
}
