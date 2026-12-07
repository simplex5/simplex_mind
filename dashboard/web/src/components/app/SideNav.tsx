import * as React from "react";
import { PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { Icon } from "../Icon";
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
  /** Slid off to the left, leaving a narrow rail with the toggle (DASH-D1-054). @default false */
  collapsed?: boolean;
  /** Called with the new state when the toggle is pressed. No toggle is drawn without it. */
  onCollapsedChange?: (collapsed: boolean) => void;
  style?: React.CSSProperties;
  className?: string;
}

export function SideNav({ brand = "simplex_mind", sections = [], value, onChange, footer, collapsed = false, onCollapsedChange, style, className = "" }: SideNavProps) {
  const hint = collapsed ? "Show the menu" : "Hide the menu";
  const bodyId = React.useId();
  // One panel at full width; the nav narrows to the rail and clips it from the left, so the
  // toggle at the head's right end stays in place (and keeps focus) while the rest slides away.
  return (
    <nav className={`spx-sidenav ${collapsed ? "spx-sidenav--collapsed" : ""} ${className}`} style={style}>
      <div className="spx-sidenav__panel">
        <div className="spx-sidenav__head">
          <span className="spx-sidenav__mark">S</span><span className="spx-sidenav__name">{brand}</span>
          {onCollapsedChange && (
            <button type="button" className="spx-sidenav__toggle" aria-label={hint} title={hint} aria-expanded={!collapsed} aria-controls={bodyId} onClick={() => onCollapsedChange(!collapsed)}>
              <Icon icon={collapsed ? PanelLeftOpen : PanelLeftClose} />
            </button>
          )}
        </div>
        <div className="spx-sidenav__body" id={bodyId}>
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
      </div>
    </nav>
  );
}
