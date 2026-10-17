import * as React from "react";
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
export declare function SideNav(props: SideNavProps): JSX.Element;
