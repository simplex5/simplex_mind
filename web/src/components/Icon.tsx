import * as React from "react";
import type { LucideIcon } from "lucide-react";

/** A Lucide icon drawn the design system's way: 2px stroke, square caps, miter joins. */
export interface IconProps {
  /** The lucide-react icon component, e.g. `LayoutGrid`. */
  icon: LucideIcon;
  /** @default 16 */
  size?: number;
  className?: string;
  style?: React.CSSProperties;
}

export function Icon({ icon: Glyph, size = 16, className, style }: IconProps) {
  return <Glyph size={size} strokeWidth={2} strokeLinecap="square" strokeLinejoin="miter" className={className} style={{ flex: "none", ...style }} aria-hidden="true" />;
}
