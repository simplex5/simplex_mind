import * as React from "react";
import { kitMono } from "../shell/kit";
import { ConceptMap } from "../concepts/ConceptMap";
import { CONCEPT_MAP_LANG, parseConceptMap } from "../concepts/conceptMap";
import { type MdBlock, parseInline, parseMarkdown } from "./markdownParse";

const codeStyle: React.CSSProperties = { fontFamily: "var(--font-mono)", fontSize: "0.9em", background: "var(--paper-2)", border: "1px solid var(--border-hair)", padding: "0 4px" };
const prose: React.CSSProperties = { margin: 0, fontSize: 14, lineHeight: 1.45, color: "var(--text-body)", textWrap: "pretty", maxWidth: "62ch", overflowWrap: "anywhere" };

/** One line or paragraph's inline markup, as React text: links open in a new tab. */
export function MdText({ text }: { text: string }) {
  return (
    <>
      {parseInline(text).map((p, i) => p.kind === "code" ? <code key={i} style={codeStyle}>{p.text}</code>
        : p.kind === "strong" ? <strong key={i} style={{ fontWeight: 600, color: "var(--text-bright)" }}>{p.text}</strong>
        : p.kind === "em" ? <em key={i}>{p.text}</em>
        : p.kind === "link" ? <a key={i} href={p.href} target="_blank" rel="noopener noreferrer" style={{ color: "var(--lavender)" }}>{p.text}</a>
        : <React.Fragment key={i}>{p.text}</React.Fragment>)}
    </>
  );
}

function Block({ b, wrapCode = true, diagrams = false }: { b: MdBlock; wrapCode?: boolean; diagrams?: boolean }) {
  if (diagrams && b.type === "code" && b.lang === CONCEPT_MAP_LANG) {
    const map = parseConceptMap(b.text);
    if (map) return <ConceptMap map={map} />;
  }
  if (b.type === "h") return <div role="heading" aria-level={b.level + 1} style={{ ...kitMono, fontSize: b.level <= 2 ? 12 : 10.5, marginTop: 6 }}><MdText text={b.text} /></div>;
  if (b.type === "p") return <p style={prose}><MdText text={b.text} /></p>;
  if (b.type === "quote") return <div style={{ border: "1px dashed var(--border-soft)", background: "var(--surface-sunken)", padding: "10px 12px", fontSize: 13, color: "var(--text-muted)", textWrap: "pretty" }}><MdText text={b.text} /></div>;
  if (b.type === "ul" || b.type === "ol") {
    const items = b.items.map((t, i) => <li key={i}><MdText text={t} /></li>);
    const style: React.CSSProperties = { ...prose, paddingLeft: 22, display: "flex", flexDirection: "column", gap: 4 };
    return b.type === "ul" ? <ul style={style}>{items}</ul> : <ol start={b.start} style={style}>{items}</ol>;
  }
  if (b.type === "code") return <pre style={{ margin: 0, padding: "10px 14px", background: "var(--inverse-surface)", color: "var(--inverse-text)", fontFamily: "var(--font-mono)", fontSize: 12.5, lineHeight: 1.6,
    ...(wrapCode ? { whiteSpace: "pre-wrap", wordBreak: "break-word" } : { whiteSpace: "pre", overflowX: "auto" }) }}>{b.text}</pre>;
  if (b.type === "hr") return <hr style={{ border: 0, borderTop: "1px solid var(--border-hair)", margin: "4px 0", width: "100%" }} />;
  return (
    <div style={{ overflowX: "auto" }}><table style={{ borderCollapse: "collapse", width: "100%", fontSize: 13 }}><tbody>
      {b.rows.map((r, i) => <tr key={i}>{r.map((c, j) => i === 0
        ? <th key={j} style={{ textAlign: "left", padding: "6px 10px", borderBottom: "2px solid var(--border-default)", fontFamily: "var(--font-mono)", fontSize: 10, fontWeight: 500, letterSpacing: "var(--tracking-label)", textTransform: "uppercase", color: "var(--text-muted)" }}><MdText text={c} /></th>
        : <td key={j} style={{ padding: "6px 10px", borderBottom: "1px solid var(--border-hair)", verticalAlign: "top" }}><MdText text={c} /></td>)}</tr>)}
    </tbody></table></div>
  );
}

/**
 * A doc rendered for the reader. `title` leaves out the doc's first `#` heading when it is that
 * title (the index's title, server/docs.py title_of), since the reader shows the title above.
 * `wrapCode` false keeps a code block's lines whole and scrolls it sideways instead, so a text
 * diagram keeps its columns (the Concepts page, DASH-D1-080); Docs wraps them. `diagrams` draws a
 * ```concept-map block as its node map (concepts/conceptMap.ts), and a map that breaks the format as
 * the plain code it is; only the Concepts reader passes it, so Docs shows such a block as code.
 */
export function Markdown({ text, title, wrapCode = true, diagrams = false }: { text: string; title?: string; wrapCode?: boolean; diagrams?: boolean }) {
  const blocks = React.useMemo(() => parseMarkdown(text), [text]);
  const at = blocks.findIndex((b) => b.type === "h" && b.level === 1);
  const h1 = blocks[at];
  const shown = h1 && h1.type === "h" && h1.text.trim() === title?.trim() ? blocks.filter((_, i) => i !== at) : blocks;
  return <div data-testid="doc-body" style={{ display: "flex", flexDirection: "column", gap: 12 }}>{shown.map((b, i) => <Block key={i} b={b} wrapCode={wrapCode} diagrams={diagrams} />)}</div>;
}
