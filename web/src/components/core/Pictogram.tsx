import * as React from "react";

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

export function Pictogram({ kind = "laptop", highlight = false, future = false, scale = 1, style }: PictogramProps) {
  const c = highlight ? "var(--phosphor)" : future ? "var(--purple)" : "var(--lavender)";
  const s = scale >= 2 ? 3 : 2;
  const b = (future ? "dashed " : "solid ") + c;
  const n = (v: number) => v * scale;
  const wrap: React.CSSProperties = { display: "inline-flex", flexDirection: "column", alignItems: "center", flex: "none", ...style };
  const box = (w: number, h: number, r: number | string, extra?: React.CSSProperties): React.CSSProperties => ({ width: n(w), height: n(h), border: s + "px " + b, borderRadius: r, boxSizing: "border-box", ...extra });
  if (kind === "laptop") return <span style={wrap}><span style={box(24, 15, 2)}></span><span style={{ width: n(32), height: n(3) + (scale >= 2 ? 1 : 0), background: future ? "transparent" : c, border: future ? "1px dashed " + c : 0, boxSizing: "border-box", marginTop: 1 }}></span></span>;
  if (kind === "desktop") return <span style={wrap}><span style={box(30, 23, 3)}></span></span>;
  if (kind === "gpu") return <span style={wrap}><span style={box(44, 28, 0, { display: "flex", alignItems: "center", justifyContent: "center", gap: n(4) })}>{[0, 1, 2].map((i) => <span key={i} style={{ width: n(4), height: n(14), background: c }}></span>)}</span></span>;
  if (kind === "rack") return <span style={wrap}><span style={box(34, 30, 0, { display: "flex", flexDirection: "column", justifyContent: "center", gap: n(4), padding: "0 " + n(4) + "px" })}>{[0, 1, 2].map((i) => <span key={i} style={{ height: 3, background: c }}></span>)}</span></span>;
  if (kind === "lock") return <span style={wrap}><span style={{ width: n(16), height: n(9), border: s + "px " + b, borderBottom: 0, borderRadius: n(8) + "px " + n(8) + "px 0 0", boxSizing: "border-box" }}></span><span style={box(26, 15, 0)}></span></span>;
  if (kind === "coin") return <span style={wrap}><span style={box(30, 30, "50%", { display: "grid", placeItems: "center", fontFamily: "var(--font-display)", fontSize: n(22), lineHeight: 1, color: c })}>$</span></span>;
  return null;
}
