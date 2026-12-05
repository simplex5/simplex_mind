import React from "react";
const spxSpecCss = `
.spx-spec{width:100%;border-collapse:collapse;font-size:13px}
.spx-spec td{padding:7px 0;border-bottom:1px solid var(--border-hair);vertical-align:baseline}
.spx-spec tr:last-child td{border-bottom:none}
.spx-spec__k{font-family:var(--font-mono);font-size:10.5px;letter-spacing:var(--tracking-label);text-transform:uppercase;color:var(--text-label);padding-right:16px;white-space:nowrap}
.spx-spec__v{font-family:var(--font-mono);color:var(--text-bright);text-align:right;white-space:nowrap}
.spx-spec__u{color:var(--text-faint);font-size:11px;margin-left:4px;text-transform:uppercase}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-spec-css")) { const s = document.createElement("style"); s.id = "spx-spec-css"; s.textContent = spxSpecCss; document.head.appendChild(s); }
export function SpecTable({ rows = [], style, className = "" }) {
  return (
    <table className={`spx-spec ${className}`} style={style}>
      <tbody>
        {rows.map((r, i) => (
          <tr key={i}>
            <td className="spx-spec__k">{r.label}</td>
            <td className="spx-spec__v" style={r.tone ? { color: `var(--${r.tone})` } : undefined}>{r.value}{r.unit && <span className="spx-spec__u">{r.unit}</span>}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
