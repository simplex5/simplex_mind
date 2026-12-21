import React from "react";
const spxTabsCss = `
.spx-tabs{display:flex;gap:2px;border-bottom:2px solid var(--border-default)}
.spx-tab{all:unset;box-sizing:border-box;cursor:pointer;padding:9px 14px 7px;font-family:var(--font-mono);font-size:11.5px;font-weight:500;letter-spacing:var(--tracking-label);text-transform:uppercase;color:var(--text-muted);border-bottom:2.5px solid transparent;margin-bottom:-2px;transition:color var(--dur-fast)}
.spx-tab:hover{color:var(--text-bright)}
.spx-tab:focus-visible{outline:2px solid var(--focus-ring);outline-offset:-2px}
.spx-tab--active{color:var(--phosphor);border-bottom-color:var(--phosphor);border-bottom-width:3px}
.spx-tab__count{color:var(--text-faint);margin-left:6px}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-tabs-css")) { const s = document.createElement("style"); s.id = "spx-tabs-css"; s.textContent = spxTabsCss; document.head.appendChild(s); }
export function Tabs({ tabs = [], value, defaultValue, onChange, style, className = "" }) {
  const [internal, setInternal] = React.useState(defaultValue ?? (tabs[0] && tabs[0].value));
  const active = value !== undefined ? value : internal;
  const pick = (v) => { if (value === undefined) setInternal(v); onChange && onChange(v); };
  return (
    <div className={`spx-tabs ${className}`} style={style} role="tablist">
      {tabs.map((t) => (
        <button key={t.value} role="tab" aria-selected={active === t.value} className={`spx-tab ${active === t.value ? "spx-tab--active" : ""}`} onClick={() => pick(t.value)}>
          {t.label}{t.count !== undefined && <span className="spx-tab__count">{t.count}</span>}
        </button>
      ))}
    </div>
  );
}
