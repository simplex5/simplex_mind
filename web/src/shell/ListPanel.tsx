import * as React from "react";
import { PanelLeftClose, PanelLeftOpen, PanelTopClose, PanelTopOpen } from "lucide-react";
import { Icon } from "../components/Icon";
import "./ListPanel.css";

/**
 * A yes/no setting kept in localStorage under `key` (DASH-D1-054, DASH-D1-082): a per-browser
 * convenience such as a collapsed panel, so not in the URL. "1" is on; anything else, or storage
 * that cannot be read, is off. A change that cannot be stored still applies, it is just not remembered.
 */
export function useStoredFlag(key: string): [boolean, (on: boolean) => void] {
  const [on, setOn] = React.useState(() => {
    try {
      return window.localStorage.getItem(key) === "1";
    } catch {
      return false;
    }
  });
  const change = React.useCallback((next: boolean) => {
    setOn(next);
    try {
      window.localStorage.setItem(key, next ? "1" : "0");
    } catch {
      // storage blocked: the panel still toggles
    }
  }, [key]);
  return [on, change];
}

/** The width of a list panel beside its reader, open and collapsed to the rail (the SideNav's 40 px). */
export const LIST_PANEL_WIDTH = 280;
export const LIST_PANEL_RAIL = 40;

/** The grid column a list panel beside its reader takes. */
export function listPanelColumn(collapsed: boolean): string {
  return (collapsed ? LIST_PANEL_RAIL : LIST_PANEL_WIDTH) + "px";
}

export interface ListPanelProps {
  /** The panel's name on its head and in the toggle's hint: "Concepts" -> "Hide the concepts list". */
  label: string;
  /** Beside the reader (a left rail when collapsed) or stacked above it (a head row when collapsed). */
  beside: boolean;
  collapsed: boolean;
  onCollapsedChange: (collapsed: boolean) => void;
  /** The body's test id (the list itself) and its ref, e.g. the screen's scroll memory. */
  bodyTestId: string;
  bodyRef?: React.Ref<HTMLDivElement>;
  bodyStyle?: React.CSSProperties;
  testId?: string;
  children?: React.ReactNode;
}

/**
 * A screen's list column that collapses like the side bar (DASH-D1-082): a head with the panel's name
 * and a toggle at its right end, the same icons and look as the SideNav's. Beside the reader it
 * narrows to a 40 px rail holding the toggle; stacked above the reader it shrinks to its head row. The
 * list stays mounted while hidden, so its scroll place survives.
 */
export function ListPanel({ label, beside, collapsed, onCollapsedChange, bodyTestId, bodyRef, bodyStyle, testId, children }: ListPanelProps) {
  const bodyId = React.useId();
  const hint = (collapsed ? "Show the " : "Hide the ") + label.toLowerCase() + " list";
  const icon = beside ? (collapsed ? PanelLeftOpen : PanelLeftClose) : (collapsed ? PanelTopOpen : PanelTopClose);
  const cls = "spx-listpanel" + (collapsed ? " spx-listpanel--collapsed" : "") + (beside ? " spx-listpanel--beside" : "");
  return (
    <div data-testid={testId} data-collapsed={collapsed ? "true" : "false"} className={cls}
      style={{ borderRight: beside ? "1px solid var(--border-soft)" : 0, borderBottom: beside ? 0 : "1px solid var(--border-soft)" }}>
      <div className="spx-listpanel__head">
        {!(collapsed && beside) && <span className="spx-listpanel__label">{label}</span>}
        <button type="button" className="spx-listpanel__toggle" data-testid={bodyTestId + "-toggle"} aria-label={hint} title={hint} aria-expanded={!collapsed} aria-controls={bodyId} onClick={() => onCollapsedChange(!collapsed)}>
          <Icon icon={icon} />
        </button>
      </div>
      <div ref={bodyRef} id={bodyId} data-testid={bodyTestId} className="spx-listpanel__body" hidden={collapsed}
        style={{ padding: "8px 0 16px", maxHeight: beside ? "none" : 260, overflow: "auto", minHeight: 0, flex: 1, ...bodyStyle }}>
        {children}
      </div>
    </div>
  );
}
