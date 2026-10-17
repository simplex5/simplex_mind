import React from "react";
const spxCardCss = `
.spx-card{background:transparent;border:2px solid var(--border-default);border-radius:0}
.spx-card--quiet{border:2px solid var(--border-hair)}
.spx-card__label{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:7px 14px 5px;border-bottom:1px solid var(--border-soft);font-family:var(--font-display);font-size:var(--display-sm);font-weight:400;line-height:1.1;letter-spacing:0.02em;text-transform:uppercase;color:var(--text-label)}
.spx-card__body{padding:var(--space-4)}
.spx-card__tb{display:grid;grid-template-columns:1fr auto;border-top:2px solid var(--border-default);font-family:var(--font-mono);font-size:10.5px;letter-spacing:0.06em;color:var(--text-muted);text-transform:uppercase}
.spx-card__tb>div{padding:6px 14px}
.spx-card__tb>div+div{border-left:1px solid var(--border-soft);text-align:right}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-card-css")) { const s = document.createElement("style"); s.id = "spx-card-css"; s.textContent = spxCardCss; document.head.appendChild(s); }
export function Card({ label, labelRight, titleBlock, quiet = false, padded = true, children, className = "", ...rest }) {
  return (
    <div className={`spx-card ${quiet ? "spx-card--quiet" : ""} ${className}`} {...rest}>
      {label && <div className="spx-card__label"><span>{label}</span>{labelRight && <span>{labelRight}</span>}</div>}
      {padded ? <div className="spx-card__body">{children}</div> : children}
      {titleBlock && <div className="spx-card__tb"><div>{titleBlock.left}</div><div>{titleBlock.right}</div></div>}
    </div>
  );
}
