import * as React from "react";
import "./SideNav.css";

/** App sidebar: square "S" mark + wordmark header, mono section heads, items with a 2.5px accent rule when active. */
export interface SideNavProps {
  /** Wordmark text. @default "simplex_mind" */
  brand?: string;
  sections: { title?: string; items: { value: string; label: React.ReactNode; icon?: React.ReactNode; count?: number }[] }[];
  value?: string;
  onChange?: (value: string) => void;
  /** Pinned bottom slot (status, user). */
  footer?: React.ReactNode;
  style?: React.CSSProperties;
  className?: string;
}

export function SideNav({ brand = "simplex_mind", sections = [], value, onChange, footer, style, className = "" }: SideNavProps) {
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
