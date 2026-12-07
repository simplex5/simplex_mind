/** Tiny CSS-box hardware pictogram (2px strokes; lavender default, phosphor when highlighted, dashed purple for future). Never SVG illustration. */
export interface PictogramProps {
  kind?: "laptop" | "desktop" | "gpu" | "rack" | "lock" | "coin";
  /** Phosphor stroke — the chosen / active device. @default false */
  highlight?: boolean;
  /** Dashed purple — projected / not yet connected. @default false */
  future?: boolean;
  /** 1 = inline, 2 = hero (3px stroke). @default 1 */
  scale?: number;
  style?: React.CSSProperties;
}
export declare function Pictogram(props: PictogramProps): JSX.Element;
