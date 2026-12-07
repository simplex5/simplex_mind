import React from "react";
const spxMeterCss = `
.spx-meter{display:flex;flex-direction:column;gap:5px}
.spx-meter__head{display:flex;justify-content:space-between;font-family:var(--font-mono);font-size:10.5px;letter-spacing:var(--tracking-label);text-transform:uppercase;color:var(--text-label)}
.spx-meter__track{height:14px;border:2px solid var(--border-default);background:transparent;position:relative}
.spx-meter__fill{position:absolute;inset:0;right:auto;background:repeating-linear-gradient(-45deg,var(--phosphor) 0 3px,transparent 3px 6px);transition:width var(--dur-base) var(--ease-draft)}
.spx-meter__fill--over{background:repeating-linear-gradient(-45deg,var(--danger) 0 3px,transparent 3px 6px)}
.spx-meter__mark{position:absolute;top:-4px;bottom:-4px;width:0;border-left:2px dashed var(--lavender)}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-meter-css")) { const s = document.createElement("style"); s.id = "spx-meter-css"; s.textContent = spxMeterCss; document.head.appendChild(s); }
export function Meter({ label, value, max, unit = "", limit, style, className = "" }) {
  const over = limit !== undefined && value > limit;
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
