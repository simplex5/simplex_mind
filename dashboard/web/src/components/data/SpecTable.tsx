import * as React from "react";
import "./SpecTable.css";

/** Two-column key/value spec sheet: mono labels left, mono values right, hairline rules. */
export interface SpecTableProps {
  rows: { label: React.ReactNode; value: React.ReactNode; unit?: string; tone?: "ok" | "warn" | "danger" | "accent" }[];
  style?: React.CSSProperties;
  className?: string;
}

export function SpecTable({ rows = [], style, className = "" }: SpecTableProps) {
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
