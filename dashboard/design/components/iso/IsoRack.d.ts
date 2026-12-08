import * as React from "react";
/**
 * Isometric server rack: stacked slots over one footprint; filled slots hatch, selection strokes accent. Clickable per slot.
 * @startingPoint section="Illustration" subtitle="Isometric rack elevation" viewport="700x420"
 */
export interface IsoRackProps {
  /** Footprint width in grid units. @default 4 */
  w?: number;
  /** Footprint depth. @default 3 */
  d?: number;
  /** Bottom-up slot list. */
  slots: { span?: number; kind?: "gpu" | "cpu" | "storage" | "network" | "power" | "empty"; label?: string }[];
  /** Pixels per grid unit. @default 16 */
  k?: number;
  /** Mono label above the rack. */
  label?: string;
  /** Selected slot index (accent stroke). */
  selected?: number;
  onSelectSlot?: (index: number) => void;
  style?: React.CSSProperties;
  className?: string;
}
export declare function IsoRack(props: IsoRackProps): JSX.Element;
