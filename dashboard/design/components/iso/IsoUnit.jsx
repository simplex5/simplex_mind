import React from "react";
// Isometric projection: x → right-down, y → left-down, z → up. k = px per unit.
export function isoProject(x, y, z, k) { return [(x - y) * 0.866 * k, (x + y) * 0.5 * k - z * k]; }
export function IsoUnit({ w = 3, d = 3, h = 2, k = 24, label, labelSide = "right", hatchTop = false, hidden = true, nodes = true, tone = "ink-1", inset = 0.55, style, className = "" }) {
  const P = (x, y, z) => isoProject(x, y, z, k);
  const pts = { A: P(0, 0, h), B: P(w, 0, h), C: P(w, d, h), D: P(0, d, h), E: P(w, 0, 0), F: P(w, d, 0), G: P(0, d, 0), O: P(0, 0, 0) };
  const all = Object.values(pts);
  const minX = Math.min(...all.map((p) => p[0])), maxX = Math.max(...all.map((p) => p[0]));
  const minY = Math.min(...all.map((p) => p[1])), maxY = Math.max(...all.map((p) => p[1]));
  const pad = 8, W = maxX - minX + pad * 2, H = maxY - minY + pad * 2;
  const t = (p) => `${(p[0] - minX + pad).toFixed(1)},${(p[1] - minY + pad).toFixed(1)}`;
  const stroke = `var(--${tone})`;
  const hatches = [];
  if (hatchTop) for (let i = 1; i <= 3; i++) {
    const m = inset * i / 3;
    hatches.push([P(m, m, h), P(w - m, m, h), P(w - m, d - m, h), P(m, d - m, h)]);
  }
  const labelAnchor = labelSide === "right" ? pts.C : pts.D;
  return (
    <svg className={className} style={style} width={W + (label ? 120 : 0)} height={H} viewBox={`0 0 ${W + (label ? 120 : 0)} ${H}`}>
      <polygon points={[pts.A, pts.B, pts.C, pts.D].map(t).join(" ")} fill="var(--paper-0)" stroke={stroke} strokeWidth="1.5" />
      <polygon points={[pts.B, pts.E, pts.F, pts.C].map(t).join(" ")} fill="var(--paper-1)" stroke={stroke} strokeWidth="1.5" />
      <polygon points={[pts.D, pts.C, pts.F, pts.G].map(t).join(" ")} fill="var(--paper-2)" stroke={stroke} strokeWidth="1.5" />
      {hidden && <g stroke={stroke} strokeWidth="1" strokeDasharray="2 3" fill="none">
        <polyline points={[pts.A, pts.O, pts.E].map(t).join(" ")} />
        <polyline points={[pts.O, pts.G].map(t).join(" ")} />
      </g>}
      {hatches.map((q, i) => <polygon key={i} points={q.map(t).join(" ")} fill="none" stroke={stroke} strokeWidth="1" />)}
      {nodes && <g fill={stroke}>
        <circle cx={t(pts.A).split(",")[0]} cy={t(pts.A).split(",")[1]} r="3.5" />
        <circle cx={t(pts.F).split(",")[0]} cy={t(pts.F).split(",")[1]} r="3.5" />
        <circle cx={t(pts.B).split(",")[0]} cy={t(pts.B).split(",")[1]} r="6" fill="none" stroke={stroke} strokeWidth="1" />
      </g>}
      {label && <g fontFamily="IBM Plex Mono" fontSize="10" letterSpacing="1">
        <line x1={t(labelAnchor).split(",")[0]} y1={t(labelAnchor).split(",")[1]} x2={parseFloat(t(labelAnchor).split(",")[0]) + 34} y2={t(labelAnchor).split(",")[1]} stroke="var(--accent)" strokeWidth="1" strokeDasharray="4 3" />
        <circle cx={t(labelAnchor).split(",")[0]} cy={t(labelAnchor).split(",")[1]} r="3" fill="var(--accent)" />
        <text x={parseFloat(t(labelAnchor).split(",")[0]) + 40} y={parseFloat(t(labelAnchor).split(",")[1]) + 3} fill="var(--accent)">{label}</text>
      </g>}
    </svg>
  );
}
