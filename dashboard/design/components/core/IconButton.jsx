import React from "react";
const spxIconBtnCss = `
.spx-iconbtn{display:inline-flex;align-items:center;justify-content:center;background:transparent;color:var(--text-label);border:2px solid var(--border-default);border-radius:var(--radius-0);cursor:pointer;transition:background var(--dur-fast),color var(--dur-fast),transform var(--dur-fast) var(--ease-draft)}
.spx-iconbtn:hover{background:var(--border-default);color:var(--text-bright)}
.spx-iconbtn:active{transform:translate(1px,1px)}
.spx-iconbtn:focus-visible{outline:2px solid var(--focus-ring);outline-offset:2px}
.spx-iconbtn:disabled{opacity:.35;pointer-events:none}
.spx-iconbtn--ghost{border-color:transparent;background:transparent}
.spx-iconbtn--ghost:hover{background:transparent;color:var(--phosphor);border-color:var(--border-soft)}
.spx-iconbtn--sm{width:28px;height:28px}.spx-iconbtn--md{width:36px;height:36px}.spx-iconbtn--lg{width:44px;height:44px}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-iconbtn-css")) { const s = document.createElement("style"); s.id = "spx-iconbtn-css"; s.textContent = spxIconBtnCss; document.head.appendChild(s); }
export function IconButton({ variant = "outline", size = "md", label, children, className = "", ...rest }) {
  return <button aria-label={label} title={label} className={`spx-iconbtn ${variant === "ghost" ? "spx-iconbtn--ghost" : ""} spx-iconbtn--${size} ${className}`} {...rest}>{children}</button>;
}
