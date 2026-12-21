import React from "react";
import { isoProject } from "./IsoUnit.jsx";
// Isometric rack: stacked slots on a shared footprint; filled slots hatch their right face.
export function IsoRack({ w = 4, d = 3, slots = [], k = 16, label, selected, onSelectSlot, style, className = "" }) {
  const totalH = slots.reduce((a, s) => a + (s.span || 1), 0) || 1;
  const P = (x, y, z) => isoProject(x, y, z, k);
  const all = [P(0, 0, totalH), P(w, 0, 0), P(0, d, 0), P(w, d, 0), P(w, 0, totalH), P(0, d, totalH)];
  const minX = Math.min(...all.map((p) => p[0])), maxX = Math.max(...all.map((p) => p[0]));
  const minY = Math.min(...all.map((p) => p[1])), maxY = Math.max(...all.map((p) => p[1]));
  const pad = 10, padTop = label ? 28 : 10, W = maxX - minX + pad * 2, H = maxY - minY + pad + padTop;
  const t = (p) => `${(p[0] - minX + pad).toFixed(1)},${(p[1] - minY + padTop).toFixed(1)}`;
  const tx = (p) => p[0] - minX + pad, ty = (p) => p[1] - minY + padTop;
  const rightEdgeX = w * 0.866 * k - minX + pad; // rightmost projected point (x=w, y=0)
  let z = 0;
  const slotEls = slots.map((s, i) => {
    const z0 = z, z1 = z + (s.span || 1); z = z1;
    const A = P(0, 0, z1), B = P(w, 0, z1), C = P(w, d, z1), D = P(0, d, z1), E = P(w, 0, z0), F = P(w, d, z0), G = P(0, d, z0);
    const isSel = selected === i;
    const stroke = isSel ? "var(--accent)" : "var(--ink-1)";
    const faceFill = s.kind && s.kind !== "empty" ? "var(--paper-1)" : "var(--paper-0)";
    // hatch lines on right face (x=w) for filled slots
    const hatch = [];
    if (s.kind && s.kind !== "empty") {
      const n = Math.max(2, Math.round((z1 - z0) * 3));
      for (let j = 1; j < n; j++) { const zz = z0 + ((z1 - z0) * j) / n; hatch.push([P(w, 0, zz), P(w, d, zz)]); }
    }
    return (
      <g key={i} onClick={onSelectSlot ? () => onSelectSlot(i) : undefined} style={onSelectSlot ? { cursor: "pointer" } : undefined}>
        <polygon points={[B, E, F, C].map(t).join(" ")} fill={faceFill} stroke={stroke} strokeWidth={isSel ? 2.5 : 1.5} />
        <polygon points={[D, C, F, G].map(t).join(" ")} fill="var(--paper-2)" stroke={stroke} strokeWidth={isSel ? 2.5 : 1.5} />
        {hatch.map((l, j) => <line key={j} x1={tx(l[0])} y1={ty(l[0])} x2={tx(l[1])} y2={ty(l[1])} stroke={stroke} strokeWidth="1" opacity="0.55" />)}
        {i === slots.length - 1 && <polygon points={[A, B, C, D].map(t).join(" ")} fill="var(--paper-0)" stroke={stroke} strokeWidth="1.5" />}
        {s.label && <text x={rightEdgeX + 8} y={(ty(B) + ty(E)) / 2 + 3} fontFamily="IBM Plex Mono" fontSize="9" letterSpacing="0.8" fill={isSel ? "var(--accent)" : "var(--ink-2)"}>{s.label}</text>}
      </g>
    );
  });
  const topA = P(0, 0, totalH), base = P(w, d, 0);
  return (
    <svg className={className} style={style} width={W + 90} height={H} viewBox={`0 0 ${W + 90} ${H}`}>
      {slotEls}
      <circle cx={tx(topA)} cy={ty(topA)} r="3.5" fill="var(--ink-1)" />
      <circle cx={tx(base)} cy={ty(base)} r="3.5" fill="var(--ink-1)" />
      {label && <text x={tx(P(0, 0, totalH))} y={ty(P(0, 0, totalH)) - 8} fontFamily="IBM Plex Mono" fontSize="10" letterSpacing="1" fill="var(--ink-1)">{label}</text>}
    </svg>
  );
}
