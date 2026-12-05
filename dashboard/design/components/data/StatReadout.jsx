import React from "react";
const spxStatCss = `
.spx-stat{display:flex;flex-direction:column;gap:2px}
.spx-stat__label{font-family:var(--font-mono);font-size:10px;font-weight:500;letter-spacing:var(--tracking-label);text-transform:uppercase;color:var(--text-label)}
.spx-stat__value{font-family:var(--font-display);font-weight:400;font-size:var(--display-lg);line-height:0.95;color:var(--phosphor)}
.spx-stat__unit{font-family:var(--font-mono);font-size:12px;font-weight:400;color:var(--text-muted);margin-left:6px;text-transform:uppercase}
.spx-stat__delta{font-family:var(--font-mono);font-size:11px;letter-spacing:0.04em}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-stat-css")) { const s = document.createElement("style"); s.id = "spx-stat-css"; s.textContent = spxStatCss; document.head.appendChild(s); }
export function StatReadout({ label, value, unit, delta, deltaTone = "ok", style, className = "" }) {
  return (
    <div className={`spx-stat ${className}`} style={style}>
      <span className="spx-stat__label">{label}</span>
      <span className="spx-stat__value">{value}{unit && <span className="spx-stat__unit">{unit}</span>}</span>
      {delta && <span className="spx-stat__delta" style={{ color: `var(--${deltaTone})` }}>{delta}</span>}
    </div>
  );
}
