import * as React from "react";
import "./Tabs.css";

/** Underline tabs: mono uppercase labels, active gets a 2.5px ink rule. Controlled or uncontrolled. */
export interface TabsProps {
  /** A `disabled` tab is shown but cannot be chosen; `title` says why. */
  tabs: { value: string; label: React.ReactNode; count?: number; disabled?: boolean; title?: string }[];
  /** Controlled active value. */
  value?: string;
  defaultValue?: string;
  onChange?: (value: string) => void;
  style?: React.CSSProperties;
  className?: string;
}

export function Tabs({ tabs = [], value, defaultValue, onChange, style, className = "" }: TabsProps) {
  const [internal, setInternal] = React.useState(defaultValue ?? (tabs[0] && tabs[0].value));
  const active = value !== undefined ? value : internal;
  const pick = (v: string) => { if (value === undefined) setInternal(v); onChange && onChange(v); };
  return (
    <div className={`spx-tabs ${className}`} style={style} role="tablist">
      {tabs.map((t) => (
        <button key={t.value} role="tab" aria-selected={active === t.value} disabled={t.disabled} title={t.title} className={`spx-tab ${active === t.value ? "spx-tab--active" : ""}`} onClick={() => pick(t.value)}>
          {t.label}{t.count !== undefined && <span className="spx-tab__count">{t.count}</span>}
        </button>
      ))}
    </div>
  );
}
