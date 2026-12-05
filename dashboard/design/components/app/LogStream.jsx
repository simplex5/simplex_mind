import React from "react";
const spxLogCss = `
.spx-log{font-family:var(--font-mono);font-size:12.5px;line-height:1.6;background:transparent;color:var(--text-body);border:2px solid var(--border-default);overflow:auto}
.spx-log--inverse{background:var(--inverse-surface);color:var(--inverse-text);border-color:var(--border-hair)}
.spx-log__row{display:grid;grid-template-columns:64px 56px minmax(0,1fr);gap:12px;padding:3px 14px;border-bottom:1px dashed var(--line-hair)}
.spx-log--inverse .spx-log__row{border-bottom-color:rgba(245,243,238,0.08)}
.spx-log__row:last-child{border-bottom:0}
.spx-log__t{color:var(--text-faint)}
.spx-log--inverse .spx-log__t{color:var(--inverse-muted)}
.spx-log__k{font-size:10px;font-weight:500;letter-spacing:var(--tracking-label);text-transform:uppercase;padding-top:2px}
.spx-log__m{white-space:pre-wrap;word-break:break-word}
`;
if (typeof document !== "undefined" && !document.getElementById("spx-log-css")) { const s = document.createElement("style"); s.id = "spx-log-css"; s.textContent = spxLogCss; document.head.appendChild(s); }
const spxLogTones = { user: "var(--accent)", agent: "inherit", tool: "var(--lavender)", ok: "var(--ok)", warn: "var(--warn)", error: "var(--danger)" };
export function LogStream({ lines = [], inverse = false, style, className = "" }) {
  return (
    <div className={`spx-log ${inverse ? "spx-log--inverse" : ""} ${className}`} style={style}>
      {lines.map((l, i) => (
        <div key={i} className="spx-log__row">
          <span className="spx-log__t">{l.time}</span>
          <span className="spx-log__k" style={{ color: spxLogTones[l.kind || "agent"] }}>{l.kind || "agent"}</span>
          <span className="spx-log__m" style={l.kind === "error" ? { color: "var(--danger)" } : undefined}>{l.text}</span>
        </div>
      ))}
    </div>
  );
}
