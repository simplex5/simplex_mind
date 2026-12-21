import * as React from "react";
/**
 * Parametric isometric line-art box: three shaded paper faces, dotted hidden edges, node dots, optional top-face hatching and accent callout label.
 * @startingPoint section="Illustration" subtitle="Isometric annotated box" viewport="700x260"
 */
export interface IsoUnitProps {
  /** Footprint width in grid units. @default 3 */
  w?: number;
  /** Footprint depth. @default 3 */
  d?: number;
  /** Height. @default 2 */
  h?: number;
  /** Pixels per grid unit. @default 24 */
  k?: number;
  /** Accent callout text with dashed leader line. */
  label?: string;
  /** @default "right" */
  labelSide?: "right" | "left";
  /** Nested inset rings on the top face. @default false */
  hatchTop?: boolean;
  /** Draw hidden back edges dotted. @default true */
  hidden?: boolean;
  /** Corner node dots. @default true */
  nodes?: boolean;
  /** Stroke token name (e.g. "ink-1", "accent"). @default "ink-1" */
  tone?: string;
  style?: React.CSSProperties;
  className?: string;
}
export declare function IsoUnit(props: IsoUnitProps): JSX.Element;
/** Project grid coords to screen px: returns [x, y]. */
export declare function isoProject(x: number, y: number, z: number, k: number): [number, number];
