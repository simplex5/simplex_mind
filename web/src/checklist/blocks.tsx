import * as React from "react";
import { Copy } from "lucide-react";
import { Icon } from "../components/Icon";
import { useToast } from "../shell/toast";
import { type Block, clInline } from "./parse";

const clCodeStyle: React.CSSProperties = { fontFamily: "var(--font-mono)", fontSize: "0.9em", background: "var(--paper-2)", border: "1px solid var(--border-hair)", padding: "0 4px" };

/** `code` and **bold** in a line of checklist text (clInline in ReviewChecklist.jsx). */
export function Inline({ text }: { text: string }) {
  return (
    <>
      {clInline(text).map((p, i) => p.kind === "code" ? <code key={i} style={clCodeStyle}>{p.text}</code>
        : p.kind === "strong" ? <strong key={i} style={{ fontWeight: 600, color: "var(--text-body)" }}>{p.text}</strong>
        : <React.Fragment key={i}>{p.text}</React.Fragment>)}
    </>
  );
}

/** Text without its inline markup, for the step index. */
export function plain(text: string): string {
  return text.replace(/\*\*|`/g, "");
}

export function copyText(text: string): void {
  if (navigator.clipboard) void navigator.clipboard.writeText(text).catch(() => undefined);
}

/** One prose block of a checklist (ClBlock in ReviewChecklist.jsx). */
export function ClBlock({ b }: { b: Block }) {
  const toast = useToast();
  if (b.type === "p") return <p style={{ margin: 0, fontSize: 13.5, color: "var(--text-muted)", textWrap: "pretty" }}><Inline text={b.text} /></p>;
  if (b.type === "li") return <div style={{ display: "flex", gap: 10, fontSize: 13.5, color: "var(--text-muted)" }}><span style={{ fontFamily: "var(--font-mono)", color: "var(--text-faint)" }}>–</span><span style={{ textWrap: "pretty" }}><Inline text={b.text} /></span></div>;
  if (b.type === "quote") return <div style={{ border: "1px dashed var(--border-soft)", background: "var(--surface-sunken)", padding: "10px 12px", fontSize: 13, color: "var(--text-muted)", textWrap: "pretty" }}><Inline text={b.text} /></div>;
  if (b.type === "pass" || b.type === "fail") return (
    <div style={{ display: "grid", gridTemplateColumns: "44px minmax(0,1fr)", gap: 10, fontSize: 13, alignItems: "baseline" }}>
      <span style={{ fontFamily: "var(--font-mono)", fontSize: 10, fontWeight: 600, letterSpacing: "var(--tracking-label)", color: b.type === "pass" ? "var(--ok)" : "var(--danger)" }}>{b.type.toUpperCase()}</span>
      <span style={{ textWrap: "pretty" }}><Inline text={b.text} /></span>
    </div>
  );
  if (b.type === "code") return (
    <div style={{ position: "relative", background: "var(--inverse-surface)" }}>
      <pre style={{ margin: 0, padding: "10px 44px 10px 14px", color: "var(--inverse-text)", fontFamily: "var(--font-mono)", fontSize: 12.5, lineHeight: 1.6, whiteSpace: "pre-wrap", wordBreak: "break-all" }}>{b.text}</pre>
      <button aria-label="Copy command" onClick={() => { copyText(b.text); toast("Command copied", "info"); }} style={{ all: "unset", cursor: "pointer", position: "absolute", top: 8, right: 10, color: "var(--inverse-muted)", display: "grid" }}><Icon icon={Copy} /></button>
    </div>
  );
  if (b.type !== "table") return null;
  return (
    <div style={{ overflowX: "auto" }}><table style={{ borderCollapse: "collapse", width: "100%", fontSize: 13 }}><tbody>
      {b.rows.map((r, i) => <tr key={i}>{r.map((c, j) => i === 0
        ? <th key={j} style={{ textAlign: "left", padding: "6px 10px", borderBottom: "2px solid var(--border-default)", fontFamily: "var(--font-mono)", fontSize: 10, fontWeight: 500, letterSpacing: "var(--tracking-label)", textTransform: "uppercase", color: "var(--text-muted)" }}>{c}</th>
        : <td key={j} style={{ padding: "6px 10px", borderBottom: "1px solid var(--border-hair)", verticalAlign: "top" }}><Inline text={c} /></td>)}</tr>)}
    </tbody></table></div>
  );
}
