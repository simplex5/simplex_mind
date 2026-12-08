import React from "react";
const spxButtonCss = `
.spx-btn{display:inline-flex;white-space:nowrap;flex:none;align-items:center;justify-content:center;gap:8px;font-family:var(--font-mono);text-transform:uppercase;letter-spacing:var(--tracking-label);font-weight:500;border-radius:0;cursor:pointer;user-select:none;transition:background var(--dur-fast),color var(--dur-fast),border-color var(--dur-fast)}
.spx-btn:focus-visible{outline:2px solid var(--focus-ring);outline-offset:2px}
.spx-btn:disabled{opacity:.35;pointer-events:none}
.spx-btn--sm{height:28px;padding:0 10px;font-size:11px}
.spx-btn--md{height:36px;padding:0 16px;font-size:12px}
.spx-btn--lg{height:44px;padding:0 22px;font-size:12.5px}
.spx-btn--primary{background:var(--accent);color:var(--screen);border:2px solid var(--accent)}
.spx-btn--primary:hover{background:var(--text-bright);border-color:var(--text-bright)}
.spx-btn--secondary{background:transparent;color:var(--text-bright);border:2px solid var(--border-default)}
.spx-btn--secondary:hover{background:var(--border-default)}
.spx-btn--ghost{background:transparent;color:var(--text-body);border:2px solid transparent}
.spx-btn--ghost:hover{color:var(--text-bright);border-color:var(--border-soft)}
.spx-btn--danger{background:transparent;color:var(--danger);border:2px solid var(--danger)}
.spx-btn--danger:hover{background:var(--danger);color:var(--screen)}
.spx-btn:active{transform:translate(1px,1px)}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-btn-css")) { const s = document.createElement("style"); s.id = "spx-btn-css"; s.textContent = spxButtonCss; document.head.appendChild(s); }
export function Button({ variant = "primary", size = "md", icon, children, className = "", ...rest }) {
  return <button className={`spx-btn spx-btn--${variant} spx-btn--${size} ${className}`} {...rest}>{icon}{children}</button>;
}
