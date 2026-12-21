import React from "react";
const spxTagCss = `
.spx-tag{display:inline-flex;align-items:center;gap:6px;height:22px;padding:0 8px;font-family:var(--font-mono);font-size:11px;letter-spacing:0.02em;border:0;border-radius:0;background:var(--purple);color:var(--text-bright)}
.spx-tag__x{all:unset;cursor:pointer;line-height:1;font-size:12px;padding:0 1px;color:var(--on-purple-1)}
.spx-tag__x:hover{color:var(--phosphor)}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-tag-css")) { const s = document.createElement("style"); s.id = "spx-tag-css"; s.textContent = spxTagCss; document.head.appendChild(s); }
export function Tag({ onRemove, children, ...rest }) {
  return <span className="spx-tag" {...rest}>{children}{onRemove && <button className="spx-tag__x" aria-label="Remove" onClick={onRemove}>×</button>}</span>;
}
