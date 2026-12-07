import * as React from "react";
/** Underline tabs: mono uppercase labels, active gets a 2.5px ink rule. Controlled or uncontrolled. */
export interface TabsProps {
  tabs: { value: string; label: React.ReactNode; count?: number }[];
  /** Controlled active value. */
  value?: string;
  defaultValue?: string;
  onChange?: (value: string) => void;
  style?: React.CSSProperties;
  className?: string;
}
export declare function Tabs(props: TabsProps): JSX.Element;
