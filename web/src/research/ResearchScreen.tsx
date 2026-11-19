import { usePoll } from "../api";
import type { Doc, DocDetail } from "../api/types";
import { Card } from "../components/core/Card";
import { splitDocId } from "../docs/model";
import { Markdown } from "../docs/Markdown";
import { chosenProjects } from "../issues/model";
import { openItem, useScrollMemory, useSearchParams } from "../router";
import { applyFilters, FilterRow, valueCounts } from "../screens/filters";
import { SortControls, sortItems } from "../screens/sort";
import { DashedNote, ErrorNote, ListState } from "../screens/states";
import { useGet } from "../screens/useGet";
import { TopBar } from "../shell/TopBar";
import { kitMono } from "../shell/kit";
import { ListPanel, listPanelColumn, useStoredFlag } from "../shell/ListPanel";
import { keepOwnCase } from "../shell/productName";
import { localTime } from "../shell/time";
import { useWidth } from "../shell/useWidth";
import { FILE_KEY, FRAME_SANDBOX, formatOf, framedHtml, RESEARCH_LIST_PATH, RESEARCH_SORTS, researchFilters, researchReadPath } from "./model";

/** The list polls like the other screens (CLAUDE.md.ref: live updates poll every 5 seconds). */
export const RESEARCH_POLL_MS = 5000;
/** The list stacks above the reader below this width, as on Concepts and Docs & notes. */
export const LIST_BESIDE_MIN_WIDTH = 1100;
/** The reader's widest while the list is open (a Markdown file); a web page and a collapsed list take the full pane. */
export const READER_MAX_WIDTH = 1040;
/** localStorage key of the list's collapsed state, as the side bar keeps its own. */
export const RESEARCH_LIST_COLLAPSED_KEY = "sm.research.list.collapsed";
export const PICK_FILE = "Pick a research file from the list";
export const NO_RESEARCH = "No research: a project's research files are the .md and .html files in its research/ folder";

function FileRow({ file, chosen, showProject, onOpen }: { file: Doc; chosen: boolean; showProject: boolean; onOpen: (id: string) => void }) {
  return (
    <button type="button" data-testid={"research-row-" + file.id} data-focus="inset" aria-current={chosen ? "true" : undefined} onClick={() => onOpen(file.id)}
      style={{ all: "unset", boxSizing: "border-box", width: "100%", display: "block", padding: "7px 16px", cursor: "pointer", borderLeft: "3px solid " + (chosen ? "var(--accent)" : "transparent"), background: chosen ? "var(--surface-hover)" : "transparent" }}>
      <span style={{ display: "block", fontSize: 13.5, fontWeight: chosen ? 500 : 400, color: "var(--text-body)", overflowWrap: "anywhere" }}>{file.title}</span>
      <span data-testid="research-path" style={{ display: "block", fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)", overflowWrap: "anywhere" }}>
        {(showProject ? file.project + " · " : "") + file.path_rel + " · " + localTime(file.updated)}
      </span>
    </button>
  );
}

/**
 * A research web page in a sandboxed frame (no scripts, no forms, no access to this page or its token;
 * a link opens a new tab, model.ts FRAME_SANDBOX) and a policy that fetches nothing (FRAME_POLICY). The
 * frame cannot be measured from here, so it fills the pane's height.
 */
function WebPage({ text, title }: { text: string; title: string }) {
  return (
    <iframe data-testid="research-frame" title={title} sandbox={FRAME_SANDBOX} srcDoc={framedHtml(text)} referrerPolicy="no-referrer"
      style={{ display: "block", width: "100%", height: "max(520px, calc(100vh - 330px))", border: "1px solid var(--border-soft)", background: "#fff" }} />
  );
}

function Reader({ id, row, wide }: { id: string; row: Doc | null; wide: boolean }) {
  const parts = splitDocId(id);
  // read again when the index sees the file change (its updated moves); the server ignores the query
  const path = parts ? researchReadPath(parts.project, parts.path_rel) + (row ? "?v=" + encodeURIComponent(row.updated) : "") : null;
  const { data, error } = useGet<DocDetail>(path);
  if (!parts) return <DashedNote testId="research-not-found">{"No research file " + id}</DashedNote>;
  if (error) return <ErrorNote what={parts.path_rel} error={error} />;
  if (!data) return <DashedNote testId="loading">{"Loading " + parts.path_rel + "…"}</DashedNote>;
  const html = formatOf(data.path_rel) === "html";
  return (
    <Card data-testid="research-reader" label={keepOwnCase(data.project + " · " + data.path_rel)} labelRight={<span data-testid="research-updated">{"Updated " + localTime(data.updated)}</span>}
      style={{ maxWidth: wide || html ? "none" : READER_MAX_WIDTH }}>
      <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <h2 style={{ margin: 0, fontFamily: "var(--font-display)", fontSize: "var(--display-lg)", fontWeight: 400, lineHeight: 1, letterSpacing: 0, textTransform: "uppercase", color: "var(--phosphor)", overflowWrap: "anywhere" }}>{data.title}</h2>
        {html ? <WebPage text={data.text} title={data.title} /> : <Markdown text={data.text} title={data.title} wrapCode={false} diagrams />}
      </div>
    </Card>
  );
}

/**
 * Research (DASH-D1-082): every project's research files (research/**\/*.md and *.html in its folder),
 * read only, with the list's sorts and its Project and Format filters, a reader that draws a
 * ```concept-map block as a node map like Concepts, and shows a web page in a sandboxed frame. The list
 * collapses like the side bar, remembered in this browser. The view is the URL (memory #381):
 * `?project=` and `?format=` the chips, `?sort=`, `?dir=`, `?file=` the open file (`<project>:<path>`).
 * Opening one is a history step from the list; Back returns to the list. The dashboard never writes one.
 */
export function ResearchScreen() {
  const query = useSearchParams();
  const width = useWidth();
  const beside = width >= LIST_BESIDE_MIN_WIDTH;
  const poll = usePoll<Doc[]>(RESEARCH_LIST_PATH, RESEARCH_POLL_MS);
  const files = Array.isArray(poll.data) ? poll.data : null;
  const chosen = chosenProjects(query);
  const filters = researchFilters(files ?? [], chosen);
  const list = sortItems(applyFilters(files ?? [], filters, query), query, RESEARCH_SORTS);
  const counts = Object.fromEntries(filters.map((v) => [v.key, valueCounts(files ?? [], v)]));
  const fileId = query.get(FILE_KEY);
  const single = chosen.length === 1 ? chosen[0] as string : "";
  const listRef = useScrollMemory<HTMLDivElement>("research", files !== null);
  const all = files?.length ?? 0;
  const [collapsed, setCollapsed] = useStoredFlag(RESEARCH_LIST_COLLAPSED_KEY);

  return (
    <>
      <TopBar crumbs={["simplex_mind", "Research", ...(single ? [single] : [])]} />
      <div style={{ padding: "18px 20px 0" }}>
        <div style={kitMono}>Research write-ups, per project</div>
        <h1 style={{ margin: "6px 0 0", fontFamily: "var(--font-display)", fontSize: "var(--display-lg)", fontWeight: 400, lineHeight: 1, textTransform: "uppercase", color: "var(--phosphor)" }}>Research</h1>
      </div>
      <div data-testid="research-toolbar" style={{ padding: "12px 20px", display: "flex", gap: 20, alignItems: "flex-end", flexWrap: "wrap", borderBottom: "1px solid var(--border-soft)" }}>
        <SortControls options={RESEARCH_SORTS} query={query} />
        <FilterRow variables={filters} query={query} counts={counts} />
        <div data-testid="research-count" style={{ ...kitMono, paddingBottom: 8 }}>{list.length + " of " + all + " files"}</div>
      </div>
      <div style={{ flex: 1, minHeight: 0, display: "grid", gridTemplateColumns: beside ? listPanelColumn(collapsed) + " minmax(0,1fr)" : "minmax(0,1fr)", gridTemplateRows: beside ? "minmax(0,1fr)" : "auto", overflow: beside ? "hidden" : "auto", alignContent: "start" }}>
        <ListPanel label="Research files" testId="research-list-panel" bodyTestId="research-list" bodyRef={listRef} beside={beside} collapsed={collapsed} onCollapsedChange={setCollapsed}>
          {(list.length === 0 || poll.error) && (
            <div style={{ padding: "6px 16px" }}>
              <ListState what="research files" data={files} error={poll.error} count={list.length} empty={all ? "No research files match these filters" : NO_RESEARCH} />
            </div>
          )}
          {list.map((f) => <FileRow key={f.id} file={f} chosen={f.id === fileId} showProject={chosen.length !== 1} onOpen={(id) => openItem(FILE_KEY, id)} />)}
        </ListPanel>
        <main data-testid="research-pane" style={{ padding: 24, overflow: beside ? "auto" : "visible", minWidth: 0, minHeight: 0, backgroundImage: "var(--bg-dots)", backgroundSize: "var(--bg-dots-size)" }}>
          {fileId
            ? <Reader key={fileId} id={fileId} wide={collapsed} row={list.find((r) => r.id === fileId) ?? files?.find((r) => r.id === fileId) ?? null} />
            : <DashedNote testId="no-research">{PICK_FILE}</DashedNote>}
        </main>
      </div>
    </>
  );
}

