import React from "react";
// Drafting dimension line: |◄—— 1200.0 ——►|
export function DimLabel({ value, width = 180, vertical = false, tone = "ink-1", style, className = "" }) {
  const stroke = `var(--${tone})`;
  const L = width, mid = L / 2;
  const svg = (
    <svg width={vertical ? 40 : L} height={vertical ? L : 26} viewBox={vertical ? `0 0 40 ${L}` : `0 0 ${L} 26`} className={className} style={style}>
      <g transform={vertical ? `translate(20 0) rotate(90 0 ${0}) translate(0 -20)` : ""}>
        <line x1="0" y1="6" x2="0" y2="20" stroke={stroke} strokeWidth="1.5" />
        <line x1={L} y1="6" x2={L} y2="20" stroke={stroke} strokeWidth="1.5" />
        <line x1="0" y1="13" x2={L} y2="13" stroke={stroke} strokeWidth="1" />
        <path d={`M7 10 L1 13 L7 16`} fill="none" stroke={stroke} strokeWidth="1" />
        <path d={`M${L - 7} 10 L${L - 1} 13 L${L - 7} 16`} fill="none" stroke={stroke} strokeWidth="1" />
        <rect x={mid - String(value).length * 3.4 - 5} y="5" width={String(value).length * 6.8 + 10} height="16" fill="var(--paper-1)" />
        <text x={mid} y="17" textAnchor="middle" fontFamily="IBM Plex Mono" fontSize="10.5" letterSpacing="0.5" fill={stroke}>{value}</text>
      </g>
    </svg>
  );
  return svg;
}
