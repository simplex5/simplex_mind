import * as React from "react";
import "./Badge.css";

/** Mono uppercase status stamp, square with hairline border. */
export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  /** @default "neutral" */
  tone?: "neutral" | "ok" | "warn" | "danger" | "accent" | "purple" | "info" | "ink";
  /** Leading status node-dot. @default false */
  dot?: boolean;
  children?: React.ReactNode;
}

const spxBadgeTones: Record<NonNullable<BadgeProps["tone"]>, React.CSSProperties> = {
  neutral: { color: "var(--text-muted)", background: "transparent" },
  ok: { color: "var(--ok)", background: "var(--ok-soft)" },
  warn: { color: "var(--warn)", background: "var(--warn-soft)" },
  danger: { color: "var(--danger)", background: "var(--danger-soft)" },
  accent: { color: "var(--accent)", background: "var(--accent-soft)" },
  ink: { color: "var(--screen)", background: "var(--phosphor)", borderColor: "var(--phosphor)" },
  purple: { color: "var(--text-bright)", background: "var(--purple)", borderColor: "var(--purple)" },
  info: { color: "var(--info)", background: "var(--info-soft)" },
};

export function Badge({ tone = "neutral", dot = false, children, style, ...rest }: BadgeProps) {
  return <span className="spx-badge" style={{ ...spxBadgeTones[tone], ...style }} {...rest}>{dot && <span className="spx-badge__dot"></span>}{children}</span>;
}
