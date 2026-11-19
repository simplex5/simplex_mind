import { usePoll } from "../api";
import type { Doc, DocDetail } from "../api/types";
import { Card } from "../components/core/Card";
import { splitDocId } from "../docs/model";
import { Markdown } from "../docs/Markdown";
import { chosenProjects } from "../issues/model";
import { openItem, useScrollMemory, useSearchParams } from "../router";
import { applyFilters, FilterRow } from "../screens/filters";
import { SortControls, sortItems } from "../screens/sort";
import { DashedNote, ErrorNote, ListState } from "../screens/states";
import { useGet } from "../screens/useGet";
import { TopBar } from "../shell/TopBar";
import { kitMono } from "../shell/kit";
import { keepOwnCase } from "../shell/productName";
import { ListPanel, listPanelColumn, useStoredFlag } from "../shell/ListPanel";
import { localTime } from "../shell/time";
import { useWidth } from "../shell/useWidth";
import { CONCEPT_KEY, CONCEPT_SORTS, CONCEPTS_LIST_PATH, conceptFilters, conceptReadPath } from "./model";

/** The list polls like the other screens (CLAUDE.md.ref: live updates poll every 5 seconds). */
export const CONCEPTS_POLL_MS = 5000;
/** The list stacks above the reader below this width, as on Docs & notes. */
export const LIST_BESIDE_MIN_WIDTH = 1100;
export const PICK_CONCEPT = "Pick a concept from the list";
/** localStorage key of the concept list's collapsed state (DASH-D1-082), as the side bar keeps its own. */
export const CONCEPT_LIST_COLLAPSED_KEY = "sm.concepts.list.collapsed";
export const NO_CONCEPTS = "No concepts: a project's concepts are the .md files in its concepts/ folder";

function ConceptRow({ concept, chosen, showProject, onOpen }: { concept: Doc; chosen: boolean; showProject: boolean; onOpen: (id: string) => void }) {
  return (
    <button type="button" data-testid={"concept-row-" + concept.id} data-focus="inset" aria-current={chosen ? "true" : undefined} onClick={() => onOpen(concept.id)}
      style={{ all: "unset", boxSizing: "border-box", width: "100%", display: "block", padding: "7px 16px", cursor: "pointer", borderLeft: "3px solid " + (chosen ? "var(--accent)" : "transparent"), background: chosen ? "var(--surface-hover)" : "transparent" }}>
      <span style={{ display: "block", fontSize: 13.5, fontWeight: chosen ? 500 : 400, color: "var(--text-body)", overflowWrap: "anywhere" }}>{concept.title}</span>
      <span data-testid="concept-path" style={{ display: "block", fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)", overflowWrap: "anywhere" }}>{(showProject ? concept.project + " · " : "") + concept.path_rel}</span>
    </button>
  );
}

/** The reader's widest, as the list panel is open; with the list collapsed it takes the pane's full width. */
export const READER_MAX_WIDTH = 1040;

function Reader({ id, row, wide }: { id: string; row: Doc | null; wide: boolean }) {
  const parts = splitDocId(id);
  // read again when the index sees the file change (its updated moves); the server ignores the query
  const path = parts ? conceptReadPath(parts.project, parts.path_rel) + (row ? "?v=" + encodeURIComponent(row.updated) : "") : null;
  const { data, error } = useGet<DocDetail>(path);
  if (!parts) return <DashedNote testId="concept-not-found">{"No concept " + id}</DashedNote>;
  if (error) return <ErrorNote what={parts.path_rel} error={error} />;
  if (!data) return <DashedNote testId="loading">{"Loading " + parts.path_rel + "…"}</DashedNote>;
  return (
    <Card data-testid="concept-reader" label={keepOwnCase(data.project + " · " + data.path_rel)} labelRight={<span data-testid="concept-updated">{"Updated " + localTime(data.updated)}</span>} style={{ maxWidth: wide ? "none" : READER_MAX_WIDTH }}>
      <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <h2 style={{ margin: 0, fontFamily: "var(--font-display)", fontSize: "var(--display-lg)", fontWeight: 400, lineHeight: 1, letterSpacing: 0, textTransform: "uppercase", color: "var(--phosphor)", overflowWrap: "anywhere" }}>{data.title}</h2>
        <Markdown text={data.text} title={data.title} wrapCode={false} diagrams />
      </div>
    </Card>
  );
}

/**
 * Concepts (DASH-D1-080): every project's concept files (concepts/**\/*.md in its folder), read only,
 * with the list's sort and Project filter, and a reader that draws a ```concept-map block as a node map
 * (ConceptMap.tsx; the user's correction of 2026-11-18) and keeps other code blocks' columns. The view is the URL (memory #381): `?project=` the chips, `?sort=`,
 * `?dir=`, `?concept=` the open concept (`<project>:<path>`). Opening one is a history step from the
 * list; Back returns to the list. The dashboard never writes a concept.
 */
export function ConceptsScreen() {
  const query = useSearchParams();
  const width = useWidth();
  const beside = width >= LIST_BESIDE_MIN_WIDTH;
  const poll = usePoll<Doc[]>(CONCEPTS_LIST_PATH, CONCEPTS_POLL_MS);
  const concepts = Array.isArray(poll.data) ? poll.data : null;
  const chosen = chosenProjects(query);
  const filters = conceptFilters(concepts ?? [], chosen);
  const list = sortItems(applyFilters(concepts ?? [], filters, query), query, CONCEPT_SORTS);
  const conceptId = query.get(CONCEPT_KEY);
  const single = chosen.length === 1 ? chosen[0] as string : "";
  const listRef = useScrollMemory<HTMLDivElement>("concepts", concepts !== null);
  const all = concepts?.length ?? 0;
  const [collapsed, setCollapsed] = useStoredFlag(CONCEPT_LIST_COLLAPSED_KEY);

  return (
    <>
      <TopBar crumbs={["simplex_mind", "Concepts", ...(single ? [single] : [])]} />
      <div style={{ padding: "18px 20px 0" }}>
        <div style={kitMono}>Ideas being worked on, per project</div>
        <h1 style={{ margin: "6px 0 0", fontFamily: "var(--font-display)", fontSize: "var(--display-lg)", fontWeight: 400, lineHeight: 1, textTransform: "uppercase", color: "var(--phosphor)" }}>Concepts</h1>
      </div>
      <div data-testid="concepts-toolbar" style={{ padding: "12px 20px", display: "flex", gap: 20, alignItems: "flex-end", flexWrap: "wrap", borderBottom: "1px solid var(--border-soft)" }}>
        <SortControls options={CONCEPT_SORTS} query={query} />
        <FilterRow variables={filters} query={query} />
        <div data-testid="concepts-count" style={{ ...kitMono, paddingBottom: 8 }}>{list.length + " of " + all + " concepts"}</div>
      </div>
      <div style={{ flex: 1, minHeight: 0, display: "grid", gridTemplateColumns: beside ? listPanelColumn(collapsed) + " minmax(0,1fr)" : "minmax(0,1fr)", gridTemplateRows: beside ? "minmax(0,1fr)" : "auto", overflow: beside ? "hidden" : "auto", alignContent: "start" }}>
        <ListPanel label="Concepts" testId="concept-list-panel" bodyTestId="concept-list" bodyRef={listRef} beside={beside} collapsed={collapsed} onCollapsedChange={setCollapsed}>
          {(list.length === 0 || poll.error) && (
            <div style={{ padding: "6px 16px" }}>
              <ListState what="concepts" data={concepts} error={poll.error} count={list.length} empty={all ? "No concepts match these filters" : NO_CONCEPTS} />
            </div>
          )}
          {list.map((c) => <ConceptRow key={c.id} concept={c} chosen={c.id === conceptId} showProject={chosen.length !== 1} onOpen={(id) => openItem(CONCEPT_KEY, id)} />)}
        </ListPanel>
        <main data-testid="concept-pane" style={{ padding: 24, overflow: beside ? "auto" : "visible", minWidth: 0, minHeight: 0, backgroundImage: "var(--bg-dots)", backgroundSize: "var(--bg-dots-size)" }}>
          {conceptId
            ? <Reader key={conceptId} id={conceptId} wide={collapsed} row={list.find((r) => r.id === conceptId) ?? concepts?.find((r) => r.id === conceptId) ?? null} />
            : <DashedNote testId="no-concept">{PICK_CONCEPT}</DashedNote>}
        </main>
      </div>
    </>
  );
}
