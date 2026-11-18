// A concept's node map (DASH-D1-080, the user's correction of 2026-11-18: a text diagram "looks awful",
// it is to be drawn "stylized and clearly readable"). A ```concept-map fenced block in a concept file
// holds the map in a small line format that still reads as plain text on GitHub and on the Docs page;
// the Concepts reader draws it (ConceptMap.tsx). Pure data, no React.
//
//   # a comment
//   [you] You | person | ruled                 a node: [id] Title | kind | badge, badge
//     - Sole member, owns 100%                 a line under the node above
//   ---                                        the next row, drawn below
//   [llc] The LLC | company
//   you -> llc : owns 100%                     an arrow, with an optional label
//   note warn: The app is yours until ...      a callout under the map (kinds: info, warn)
//
// Rows are drawn top to bottom and their nodes left to right, each row centred. A map that breaks a
// rule (an unknown line, a line before any node, a repeated id, an arrow to a missing node) is null,
// and the reader shows the block as plain code: a mistake never hides the text.

export const CONCEPT_MAP_LANG = "concept-map";

/** The node kinds the reader styles; any other word is drawn as "plain". */
export const NODE_KINDS = ["person", "company", "asset", "service", "gap", "later", "plain"] as const;
export type NodeKind = (typeof NODE_KINDS)[number];

export interface MapNode { id: string; title: string; kind: NodeKind; badges: string[]; lines: string[]; row: number; index: number }
export interface MapEdge { from: string; to: string; label: string }
export interface MapNote { kind: "info" | "warn"; text: string }
export interface ConceptMap { rows: MapNode[][]; edges: MapEdge[]; notes: MapNote[] }

const NODE_RE = /^\[([A-Za-z0-9_-]+)\]\s+(.+)$/;
const EDGE_RE = /^([A-Za-z0-9_-]+)\s*->\s*([A-Za-z0-9_-]+)\s*(?::\s*(.*))?$/;
const NOTE_RE = /^note(?:\s+(info|warn))?\s*:\s*(.+)$/i;
const LINE_RE = /^-\s+(.+)$/;

/** The map in a concept-map block, or null when the block breaks a rule (shown as plain code then). */
export function parseConceptMap(text: string): ConceptMap | null {
  const rows: MapNode[][] = [[]];
  const edges: MapEdge[] = [];
  const notes: MapNote[] = [];
  const ids = new Set<string>();
  let last: MapNode | null = null;
  for (const raw of text.split(/\r?\n/)) {
    const t = raw.trim();
    if (!t || t.startsWith("#")) continue;
    if (/^-{3,}$/.test(t)) {
      if ((rows[rows.length - 1] as MapNode[]).length) rows.push([]);
      last = null;
      continue;
    }
    const node = NODE_RE.exec(t);
    if (node) {
      const id = node[1] as string;
      if (ids.has(id)) return null;
      ids.add(id);
      const [title = "", kindWord = "", badgeText = ""] = (node[2] as string).split("|").map((p) => p.trim());
      if (!title) return null;
      const kind = (NODE_KINDS as readonly string[]).includes(kindWord.toLowerCase()) ? kindWord.toLowerCase() as NodeKind : "plain";
      const row = rows[rows.length - 1] as MapNode[];
      last = { id, title, kind, badges: badgeText.split(",").map((b) => b.trim()).filter(Boolean), lines: [], row: rows.length - 1, index: row.length };
      row.push(last);
      continue;
    }
    const edge = EDGE_RE.exec(t);
    if (edge) {
      edges.push({ from: edge[1] as string, to: edge[2] as string, label: (edge[3] ?? "").trim() });
      last = null;
      continue;
    }
    const note = NOTE_RE.exec(t);
    if (note) {
      notes.push({ kind: (note[1] ?? "info").toLowerCase() as "info" | "warn", text: (note[2] as string).trim() });
      last = null;
      continue;
    }
    const line = LINE_RE.exec(t);
    if (line && last) {
      last.lines.push((line[1] as string).trim());
      continue;
    }
    return null;
  }
  if (!(rows[rows.length - 1] as MapNode[]).length) rows.pop();
  if (!rows.length) return null;
  if (edges.some((e) => !ids.has(e.from) || !ids.has(e.to) || e.from === e.to)) return null;
  return { rows, edges, notes };
}

/** Sizes the layout works in, px. */
export const NODE_W = 196;
export const NODE_GAP = 24;
export const BAND_H = 76;

export interface Anchor { x: number }
export interface BandEdge { edge: MapEdge; x1: number; x2: number; down: boolean; labelAt: number }
export interface RowEdge { edge: MapEdge; x1: number; x2: number }
export interface FarEdge { edge: MapEdge; targetTitle: string }
export interface Layout {
  width: number;
  /** each row's left padding, so the row sits centred */
  rowOffset: number[];
  /** a node's left edge, from the map's left */
  left: Record<string, number>;
  /** bands[i] is the space between row i and row i+1 */
  bands: BandEdge[][];
  /** arrows between two nodes of one row */
  rowEdges: RowEdge[][];
  /** arrows that skip a row: listed on their source node instead of drawn across the row between */
  far: Record<string, FarEdge[]>;
}

/**
 * Where everything goes, from the map alone (no DOM measurement: jsdom measures nothing, and the
 * reader is the same at any width). Arrows between neighbouring rows run in the band between them;
 * where several arrows meet one side of a node, their ends spread along it in the order of the
 * nodes at their other ends, so two arrows between one pair (owns, profit) run side by side.
 */
export function layoutConceptMap(map: ConceptMap): Layout {
  const slot = NODE_W + NODE_GAP;
  const most = Math.max(...map.rows.map((r) => r.length));
  const width = most * NODE_W + (most - 1) * NODE_GAP;
  const rowOffset = map.rows.map((r) => ((most - r.length) * slot) / 2);
  const left: Record<string, number> = {};
  const byId: Record<string, MapNode> = {};
  map.rows.forEach((r, i) => r.forEach((n) => { left[n.id] = (rowOffset[i] as number) + n.index * slot; byId[n.id] = n; }));
  const centre = (id: string) => (left[id] as number) + NODE_W / 2;

  const bands: BandEdge[][] = map.rows.slice(1).map(() => []);
  const rowEdges: RowEdge[][] = map.rows.map(() => []);
  const far: Record<string, FarEdge[]> = {};
  // the ends meeting each node's bottom and top side: [edge index, the other end's centre]
  const sides: Record<string, [number, number][]> = {};
  const side = (id: string, where: "top" | "bottom") => (sides[id + ":" + where] ??= []);
  const adjacent: { e: MapEdge; i: number; upper: string; lower: string }[] = [];
  map.edges.forEach((e, i) => {
    const a = byId[e.from] as MapNode;
    const b = byId[e.to] as MapNode;
    if (a.row === b.row) {
      const [l, r] = a.index < b.index ? [a, b] : [b, a];
      const x1 = a === l ? (left[l.id] as number) + NODE_W : (left[r.id] as number);
      const x2 = a === l ? (left[r.id] as number) : (left[l.id] as number) + NODE_W;
      (rowEdges[a.row] as RowEdge[]).push({ edge: e, x1, x2 });
    } else if (Math.abs(a.row - b.row) === 1) {
      const [upper, lower] = a.row < b.row ? [a, b] : [b, a];
      side(upper.id, "bottom").push([i, centre(lower.id)]);
      side(lower.id, "top").push([i, centre(upper.id)]);
      adjacent.push({ e, i, upper: upper.id, lower: lower.id });
    } else {
      (far[e.from] ??= []).push({ edge: e, targetTitle: b.title });
    }
  });
  const spread = (id: string, where: "top" | "bottom", edgeIndex: number): number => {
    const ends = [...side(id, where)].sort((p, q) => p[1] - q[1] || p[0] - q[0]);
    const k = ends.findIndex((p) => p[0] === edgeIndex);
    const usable = NODE_W * 0.6;
    const step = ends.length > 1 ? usable / (ends.length - 1) : 0;
    return (left[id] as number) + NODE_W / 2 + (ends.length > 1 ? -usable / 2 + k * step : 0);
  };
  const perBand: number[] = bands.map(() => 0);
  adjacent.forEach(({ e, i, upper, lower }) => {
    const band = (byId[upper] as MapNode).row;
    const n = perBand[band] ?? 0;
    perBand[band] = n + 1;
    (bands[band] as BandEdge[]).push({ edge: e, x1: spread(upper, "bottom", i), x2: spread(lower, "top", i), down: e.from === upper, labelAt: n % 2 === 0 ? 0.42 : 0.62 });
  });
  return { width, rowOffset, left, bands, rowEdges, far };
}
