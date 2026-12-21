import React from "react";
const spxBadgeCss = `
.spx-badge{display:inline-flex;align-items:center;gap:5px;height:20px;padding:0 7px;font-family:var(--font-mono);font-size:10px;font-weight:500;letter-spacing:var(--tracking-label);text-transform:uppercase;border:1px solid currentColor;border-radius:var(--radius-0);white-space:nowrap}
.spx-badge__dot{width:6px;height:6px;background:currentColor}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-badge-css")) { const s = document.createElement("style"); s.id = "spx-badge-css"; s.textContent = spxBadgeCss; document.head.appendChild(s); }
const spxBadgeTones = {
  neutral: { color: "var(--text-muted)", background: "transparent" },
  ok: { color: "var(--ok)", background: "var(--ok-soft)" },
  warn: { color: "var(--warn)", background: "var(--warn-soft)" },
  danger: { color: "var(--danger)", background: "var(--danger-soft)" },
  accent: { color: "var(--accent)", background: "var(--accent-soft)" },
  ink: { color: "var(--screen)", background: "var(--phosphor)", borderColor: "var(--phosphor)" },
  purple: { color: "var(--text-bright)", background: "var(--purple)", borderColor: "var(--purple)" },
  info: { color: "var(--info)", background: "var(--info-soft)" },
};
export function Badge({ tone = "neutral", dot = false, children, style, ...rest }) {
  return <span className="spx-badge" style={{ ...spxBadgeTones[tone], ...style }} {...rest}>{dot && <span className="spx-badge__dot"></span>}{children}</span>;
}
