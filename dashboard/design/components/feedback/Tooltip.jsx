import React from "react";
const spxTooltipCss = `
.spx-tip{position:relative;display:inline-flex}
.spx-tip__bubble{position:absolute;bottom:calc(100% + 8px);left:50%;transform:translateX(-50%);background:var(--purple);color:var(--text-bright);padding:4px 8px;font-family:var(--font-mono);font-size:10.5px;letter-spacing:0.06em;text-transform:uppercase;white-space:nowrap;opacity:0;pointer-events:none;transition:opacity var(--dur-fast);z-index:50}
.spx-tip__bubble::after{content:"";position:absolute;top:100%;left:50%;transform:translateX(-50%);border:4px solid transparent;border-top-color:var(--purple)}
.spx-tip:hover .spx-tip__bubble,.spx-tip:focus-within .spx-tip__bubble{opacity:1}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-tip-css")) { const s = document.createElement("style"); s.id = "spx-tip-css"; s.textContent = spxTooltipCss; document.head.appendChild(s); }
export function Tooltip({ label, children, style }) {
  return <span className="spx-tip" style={style}>{children}<span className="spx-tip__bubble" role="tooltip">{label}</span></span>;
}
