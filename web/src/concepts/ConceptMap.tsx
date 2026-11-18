import * as React from "react";
import { ArrowRight } from "lucide-react";
import { MdText } from "../docs/Markdown";
import { BAND_H, type BandEdge, type ConceptMap as Map, type Layout, layoutConceptMap, type MapNode, NODE_GAP, NODE_W, type NodeKind } from "./conceptMap";

// The drawn node map of a concept (DASH-D1-080): node plates in rows, arrows between them, badges for
// how sure each fact is, callouts under the map. Everything is placed from layoutConceptMap; the map
// scrolls sideways when the reader is narrower than its widest row.

const mono: React.CSSProperties = { fontFamily: "var(--font-mono)", fontSize: 10, letterSpacing: "var(--tracking-label)", textTransform: "uppercase" };

const KIND: Record<NodeKind, { label: string; plate: React.CSSProperties; title?: React.CSSProperties }> = {
  person: { label: "Person", plate: { borderColor: "var(--lavender)" } },
  company: { label: "Company", plate: { borderColor: "var(--phosphor)", borderWidth: 2, boxShadow: "var(--shadow-plate)" }, title: { color: "var(--phosphor)" } },
  asset: { label: "Owned", plate: {} },
  service: { label: "Account", plate: { borderColor: "var(--info)" } },
  gap: { label: "Gap", plate: { borderColor: "var(--warn)", borderStyle: "dashed", background: "var(--warn-soft)" } },
  later: { label: "Later", plate: { borderStyle: "dashed", borderColor: "var(--border-soft)", opacity: 0.75, boxShadow: "none" } },
  plain: { label: "", plate: {} },
};

/** Badge colours, and what each known badge means (the legend under the map). */
const BADGES: Record<string, { color: string; means: string }> = {
  verified: { color: "var(--ok)", means: "read in the primary source" },
  ruled: { color: "var(--lavender)", means: "your decision" },
  unverified: { color: "var(--warn)", means: "still to check" },
  open: { color: "var(--text-muted)", means: "not decided yet" },
  blocked: { color: "var(--danger)", means: "waiting on something else" },
};

export function Badge({ word }: { word: string }) {
  const color = BADGES[word.toLowerCase()]?.color ?? "var(--text-muted)";
  return <span data-testid="map-badge" style={{ ...mono, fontSize: 9.5, color, border: "1px solid " + color, padding: "1px 5px", whiteSpace: "nowrap" }}>{word}</span>;
}

function Node({ node, layout }: { node: MapNode; layout: Layout }) {
  const kind = KIND[node.kind];
  const far = layout.far[node.id] ?? [];
  return (
    <div data-testid={"map-node-" + node.id} data-kind={node.kind} style={{ width: NODE_W, flex: "0 0 auto", boxSizing: "border-box", display: "flex", flexDirection: "column", gap: 6, padding: "10px 12px", background: "var(--surface-card)", border: "1.5px solid var(--border-default)", boxShadow: "var(--shadow-plate-sm)", ...kind.plate }}>
      {(kind.label || node.badges.length > 0) && (
        <div style={{ display: "flex", flexWrap: "wrap", gap: 4, alignItems: "center" }}>
          {kind.label && <span style={{ ...mono, color: "var(--text-faint)", marginRight: "auto" }}>{kind.label}</span>}
          {node.badges.map((b) => <Badge key={b} word={b} />)}
        </div>
      )}
      <div style={{ fontSize: 14.5, fontWeight: 600, lineHeight: 1.25, color: "var(--text-bright)", overflowWrap: "anywhere", ...kind.title }}><MdText text={node.title} /></div>
      {node.lines.length > 0 && (
        <ul style={{ margin: 0, paddingLeft: 14, display: "flex", flexDirection: "column", gap: 3, fontSize: 12.5, lineHeight: 1.4, color: "var(--text-muted)" }}>
          {node.lines.map((l, i) => <li key={i}><MdText text={l} /></li>)}
        </ul>
      )}
      {far.map((f, i) => (
        <div key={i} data-testid="map-far-edge" style={{ display: "flex", gap: 5, alignItems: "flex-start", fontSize: 12, color: "var(--lavender)", borderTop: "1px solid var(--border-hair)", paddingTop: 5 }}>
          <ArrowRight size={13} strokeWidth={2} strokeLinecap="square" strokeLinejoin="miter" style={{ flex: "0 0 auto", marginTop: 2 }} />
          <span>{(f.edge.label ? f.edge.label + ": " : "") + f.targetTitle}</span>
        </div>
      ))}
    </div>
  );
}

/** A point on the band's curve, t from 0 (upper row) to 1 (lower row). */
function curveAt(e: BandEdge, t: number): { x: number; y: number } {
  const u = 1 - t;
  // cubic from (x1,0) to (x2,H) with controls (x1,H/2) and (x2,H/2)
  const x = u * u * u * e.x1 + 3 * u * u * t * e.x1 + 3 * u * t * t * e.x2 + t * t * t * e.x2;
  const y = 3 * u * u * t * (BAND_H / 2) + 3 * u * t * t * (BAND_H / 2) + t * t * t * BAND_H;
  return { x, y };
}

function Label({ text, x, y }: { text: string; x: number; y: number | string }) {
  return <div data-testid="map-edge-label" style={{ position: "absolute", left: x, top: y, transform: "translate(-50%,-50%)", zIndex: 1, ...mono, fontSize: 9.5, color: "var(--lavender)", background: "var(--surface-page)", border: "1px solid var(--border-hair)", padding: "1px 5px", whiteSpace: "nowrap", pointerEvents: "none" }}>{text}</div>;
}

function Band({ edges, width, marker }: { edges: BandEdge[]; width: number; marker: string }) {
  return (
    <div style={{ position: "relative", width, height: BAND_H }}>
      <svg width={width} height={BAND_H} style={{ position: "absolute", inset: 0, overflow: "visible" }} aria-hidden="true">
        {edges.map((e, i) => {
          const d = e.down
            ? `M ${e.x1} 0 C ${e.x1} ${BAND_H / 2}, ${e.x2} ${BAND_H / 2}, ${e.x2} ${BAND_H - 2}`
            : `M ${e.x2} ${BAND_H} C ${e.x2} ${BAND_H / 2}, ${e.x1} ${BAND_H / 2}, ${e.x1} 2`;
          return <path key={i} data-testid="map-edge" d={d} fill="none" stroke="var(--lavender)" strokeWidth={1.5} markerEnd={`url(#${marker})`} />;
        })}
      </svg>
      {edges.map((e, i) => e.edge.label ? <Label key={i} text={e.edge.label} {...curveAt(e, e.labelAt)} /> : null)}
    </div>
  );
}

/** A concept's node map, drawn. */
export function ConceptMap({ map }: { map: Map }) {
  const layout = React.useMemo(() => layoutConceptMap(map), [map]);
  const marker = "cm-arrow-" + React.useId().replace(/[^A-Za-z0-9_-]/g, "");
  // a narrow reader scrolls the map sideways; say so, since the scroll bar alone is easy to miss
  const scroller = React.useRef<HTMLDivElement>(null);
  const [cut, setCut] = React.useState(false);
  React.useEffect(() => {
    const el = scroller.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    // the map's own width against the room inside the scroller's padding (scrollWidth also counts a label
    // that pokes past a plate, which needs no scrolling)
    const check = () => setCut(layout.width > el.clientWidth - 8);
    const ro = new ResizeObserver(check);
    ro.observe(el);
    check();
    return () => ro.disconnect();
  }, [layout]);
  const used = [...new Set(map.rows.flat().flatMap((n) => n.badges.map((b) => b.toLowerCase())))].filter((b) => BADGES[b]);
  return (
    <div data-testid="concept-map" style={{ display: "flex", flexDirection: "column", gap: 14, minWidth: 0, maxWidth: "100%" }}>
      {cut && <div data-testid="map-scroll-hint" style={{ ...mono, color: "var(--text-faint)" }}>The map is wider than this window: scroll it sideways</div>}
      <div ref={scroller} data-testid="map-scroll" style={{ overflowX: "auto", maxWidth: "100%", padding: "6px 4px 10px" }}>
        <svg width={0} height={0} style={{ position: "absolute" }} aria-hidden="true">
          <defs>
            <marker id={marker} viewBox="0 0 10 10" refX={9} refY={5} markerWidth={7} markerHeight={7} orient="auto-start-reverse">
              <path d="M 0 0 L 10 5 L 0 10 z" fill="var(--lavender)" />
            </marker>
          </defs>
        </svg>
        <div style={{ width: layout.width, margin: "0 auto" }}>
          {map.rows.map((row, r) => (
            <React.Fragment key={r}>
              <div data-testid="map-row" style={{ position: "relative", display: "flex", gap: NODE_GAP, alignItems: "stretch", paddingLeft: layout.rowOffset[r] }}>
                {row.map((n) => <Node key={n.id} node={n} layout={layout} />)}
                {(layout.rowEdges[r] ?? []).length > 0 && (
                  <svg width={layout.width} height="100%" style={{ position: "absolute", left: 0, top: 0, overflow: "visible" }} aria-hidden="true">
                    {(layout.rowEdges[r] ?? []).map((e, i) => <line key={i} data-testid="map-edge" x1={e.x1} x2={e.x2} y1="50%" y2="50%" stroke="var(--lavender)" strokeWidth={1.5} markerEnd={`url(#${marker})`} />)}
                  </svg>
                )}
                {(layout.rowEdges[r] ?? []).map((e, i) => e.edge.label ? <Label key={"l" + i} text={e.edge.label} x={(e.x1 + e.x2) / 2} y={"50%"} /> : null)}
              </div>
              {r < map.rows.length - 1 && <Band edges={layout.bands[r] ?? []} width={layout.width} marker={marker} />}
            </React.Fragment>
          ))}
        </div>
      </div>
      {used.length > 0 && (
        <div data-testid="map-legend" style={{ display: "flex", flexWrap: "wrap", gap: "6px 16px", alignItems: "center", fontSize: 12, color: "var(--text-muted)" }}>
          {used.map((b) => <span key={b} style={{ display: "inline-flex", gap: 6, alignItems: "center" }}><Badge word={b} />{(BADGES[b] as { means: string }).means}</span>)}
        </div>
      )}
      {map.notes.map((n, i) => (
        <div key={i} data-testid={"map-note-" + n.kind} style={{ padding: "9px 12px", fontSize: 13, lineHeight: 1.45, color: "var(--text-body)", background: n.kind === "warn" ? "var(--warn-soft)" : "var(--surface-sunken)", borderLeft: "3px solid " + (n.kind === "warn" ? "var(--warn)" : "var(--lavender)"), textWrap: "pretty" }}>
          <MdText text={n.text} />
        </div>
      ))}
    </div>
  );
}
