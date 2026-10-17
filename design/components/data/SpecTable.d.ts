import * as React from "react";
/** Two-column key/value spec sheet: mono labels left, mono values right, hairline rules. */
export interface SpecTableProps {
  rows: { label: React.ReactNode; value: React.ReactNode; unit?: string; tone?: "ok" | "warn" | "danger" | "accent" }[];
  style?: React.CSSProperties;
  className?: string;
}
export declare function SpecTable(props: SpecTableProps): JSX.Element;
