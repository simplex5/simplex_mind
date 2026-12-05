import React from "react";
const spxSideNavCss = `
.spx-sidenav{display:flex;flex-direction:column;width:232px;height:100%;background:var(--surface-page);border-right:2px solid var(--border-default);box-sizing:border-box}
.spx-sidenav__head{display:flex;align-items:center;gap:10px;height:52px;padding:0 16px;border-bottom:2px solid var(--border-default)}
.spx-sidenav__mark{width:26px;height:26px;box-sizing:border-box;border:2px solid var(--phosphor);display:grid;place-items:center;font-family:var(--font-display);font-size:22px;line-height:1;color:var(--phosphor)}
.spx-sidenav__name{font-family:var(--font-display);font-size:26px;line-height:1;color:var(--phosphor);text-transform:uppercase}
.spx-sidenav__body{flex:1;overflow:auto;padding:8px 0}
.spx-sidenav__sec{padding:14px 16px 4px;font-family:var(--font-display);font-size:19px;line-height:1.1;letter-spacing:0.02em;text-transform:uppercase;color:var(--text-label)}
.spx-sidenav__item{all:unset;box-sizing:border-box;display:flex;align-items:center;gap:10px;width:100%;height:32px;padding:0 16px;cursor:pointer;font-size:13px;color:var(--text-body);border-left:3px solid transparent;transition:color var(--dur-fast),background var(--dur-fast)}
.spx-sidenav__item svg{flex:none;color:var(--lavender)}
.spx-sidenav__item:hover{color:var(--text-bright);background:var(--surface-hover)}
.spx-sidenav__item:focus-visible{outline:2px solid var(--focus-ring);outline-offset:-2px}
.spx-sidenav__item--active{color:var(--phosphor);font-weight:500;border-left-color:var(--phosphor);background:var(--surface-hover)}
.spx-sidenav__item--active svg{color:var(--phosphor)}
.spx-sidenav__count{margin-left:auto;font-family:var(--font-mono);font-size:10.5px;color:var(--text-faint)}
.spx-sidenav__foot{border-top:1px solid var(--border-soft);padding:12px 16px}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-sidenav-css")) { const s = document.createElement("style"); s.id = "spx-sidenav-css"; s.textContent = spxSideNavCss; document.head.appendChild(s); }
export function SideNav({ brand = "simplex_mind", sections = [], value, onChange, footer, style, className = "" }) {
  return (
    <nav className={`spx-sidenav ${className}`} style={style}>
      <div className="spx-sidenav__head"><span className="spx-sidenav__mark">S</span><span className="spx-sidenav__name">{brand}</span></div>
      <div className="spx-sidenav__body">
        {sections.map((sec, i) => (
          <div key={i}>
            {sec.title && <div className="spx-sidenav__sec">{sec.title}</div>}
            {sec.items.map((it) => (
              <button key={it.value} className={`spx-sidenav__item ${value === it.value ? "spx-sidenav__item--active" : ""}`} onClick={() => onChange && onChange(it.value)}>
                {it.icon}<span>{it.label}</span>{it.count !== undefined && <span className="spx-sidenav__count">{it.count}</span>}
              </button>
            ))}
          </div>
        ))}
      </div>
      {footer && <div className="spx-sidenav__foot">{footer}</div>}
    </nav>
  );
}
