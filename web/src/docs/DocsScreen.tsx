import * as React from "react";
import { Check, ExternalLink, Paperclip } from "lucide-react";
import { apiGet, apiPatch, apiPost, usePoll } from "../api";
import type { Doc, DocDetail, Issue, IssueList, Settings } from "../api/types";
import { Button } from "../components/core/Button";
import { Card } from "../components/core/Card";
import { Input } from "../components/forms/Input";
import { Icon } from "../components/Icon";
import { chosenProjects } from "../issues/model";
import { openItem, setQuery, useScrollMemory, useSearchParams } from "../router";
import { applyFilters, FilterRow, useOnClearAll } from "../screens/filters";
import { SortControls } from "../screens/sort";
import { DashedNote, ErrorNote, ListState, SettingsError } from "../screens/states";
import { useGet } from "../screens/useGet";
import { TopBar } from "../shell/TopBar";
import { kitMono } from "../shell/kit";
import { keepOwnCase } from "../shell/productName";
import { localTime } from "../shell/time";
import { useToast } from "../shell/toast";
import { useWidth } from "../shell/useWidth";
import { Markdown } from "./Markdown";
import {
  attachBlocked, attachedLine, attachedTo, byGroup, DOC_GROUPS, DOC_KEY, DOC_SORTS, docFilters, docReadPath, docsListPath, type DocRow,
  ISSUE_KEY, issueNames, SEARCH_KEY, sortDocs, splitDocId, withAttached,
} from "./model";

/** The docs and issues polls, like the other screens (CLAUDE.md.ref: live updates poll every 5 seconds). */
export const DOCS_POLL_MS = 5000;
export const SEARCH_DEBOUNCE_MS = 300;
/** The list stacks above the reader below this width (README Interactions: Docs 1100). */
export const LIST_BESIDE_MIN_WIDTH = 1100;
export const PICK_DOC = "Pick a doc from the list";
export const NO_ISSUE_LINE = "No current issue: open Docs from an issue to attach to it";

function DocRowButton({ doc, chosen, showProject, onOpen }: { doc: DocRow; chosen: boolean; showProject: boolean; onOpen: (id: string) => void }) {
  return (
    <button type="button" data-testid={"doc-row-" + doc.id} data-focus="inset" aria-current={chosen ? "true" : undefined} onClick={() => onOpen(doc.id)}
      style={{ all: "unset", boxSizing: "border-box", width: "100%", display: "block", padding: "7px 16px", cursor: "pointer", borderLeft: "3px solid " + (chosen ? "var(--accent)" : "transparent"), background: chosen ? "var(--surface-hover)" : "transparent" }}>
      <span style={{ display: "block", fontSize: 13.5, fontWeight: chosen ? 500 : 400, color: "var(--text-body)", overflowWrap: "anywhere" }}>{doc.title}</span>
      <span data-testid="doc-path" style={{ display: "block", fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)", overflowWrap: "anywhere" }}>{(showProject ? doc.project + " · " : "") + doc.path_rel}</span>
    </button>
  );
}

function Reader({ id, row, issues, issuesKnown, issueId, onAttached }: {
  id: string; row: DocRow | null; issues: readonly Issue[]; issuesKnown: boolean; issueId: string | null; onAttached: () => void;
}) {
  const toast = useToast();
  const parts = splitDocId(id);
  // read again when the index sees the file change (its updated moves); the server ignores the query
  const path = parts ? docReadPath(parts.project, parts.path_rel) + (row ? "?v=" + encodeURIComponent(row.updated) : "") : null;
  const { data, error } = useGet<DocDetail>(path);
  const [busy, setBusy] = React.useState(false);
  if (!parts) return <DashedNote testId="doc-not-found">{"No doc " + id}</DashedNote>;
  if (error) return <ErrorNote what={parts.path_rel} error={error} />;
  if (!data) return <DashedNote testId="loading">{"Loading " + parts.path_rel + "…"}</DashedNote>;
  const doc: Doc = data;
  const attached = attachedTo(doc, issues);
  const issue = issueId ? issues.find((i) => i.id === issueId) ?? null : null;
  const blocked = attachBlocked(doc, issueId, issue, issuesKnown);
  const already = issue !== null && attached.includes(issue.id);
  const attach = async () => {
    if (!issue || busy) return;
    setBusy(true);
    try {
      // the issue as stored now: its Context may have changed since the last poll
      const fresh = await apiGet<Issue>("/api/issues/" + encodeURIComponent(issue.id));
      if (!issueNames(fresh, doc.project, doc.path_rel)) await apiPatch<Issue>("/api/issues/" + encodeURIComponent(issue.id), { docs: [...fresh.docs, doc.path_rel] });
      toast(keepOwnCase(doc.path_rel + " attached to " + issue.id), "ok");
      onAttached();
    } catch (err) {
      toast(keepOwnCase(err instanceof Error ? err.message : String(err)), "danger");
    } finally {
      setBusy(false);
    }
  };
  const openInEditor = async () => {
    try {
      await apiPost<{ opened: string }>("/api/docs/open", { project: doc.project, path_rel: doc.path_rel });
      toast(keepOwnCase("Opening " + doc.path_rel), "info");
    } catch (err) {
      toast(keepOwnCase(err instanceof Error ? err.message : String(err)), "danger");
    }
  };
  const group = DOC_GROUPS.find((g) => g.group === doc.group)?.heading ?? doc.group;
  return (
    <Card data-testid="doc-reader" label={keepOwnCase(doc.path_rel)} labelRight={<span data-testid="doc-updated">{"Updated " + localTime(doc.updated)}</span>}
      titleBlock={{ left: <span data-testid="doc-group">{group}</span>, right: <span data-testid="doc-attached">{attachedLine(attached)}</span> }} style={{ maxWidth: 720 }}>
      <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <h2 style={{ margin: 0, fontFamily: "var(--font-display)", fontSize: "var(--display-lg)", fontWeight: 400, lineHeight: 1, letterSpacing: 0, textTransform: "uppercase", color: "var(--phosphor)", overflowWrap: "anywhere" }}>{doc.title}</h2>
        <Markdown text={data.text} title={doc.title} />
        <div style={{ display: "flex", gap: 10, borderTop: "1px solid var(--border-hair)", paddingTop: 14, flexWrap: "wrap" }}>
          {already
            ? <Button size="sm" variant="ghost" disabled icon={<Icon icon={Check} size={14} />}>{"Attached to " + (issue as Issue).id}</Button>
            : <Button size="sm" variant="secondary" data-testid="attach" disabled={blocked !== null || busy} title={blocked ?? undefined} icon={<Icon icon={Paperclip} size={14} />}
              onClick={() => void attach()}>{issueId ? "Attach to " + issueId : "Attach to issue"}</Button>}
          <Button size="sm" variant="ghost" icon={<Icon icon={ExternalLink} size={14} />} onClick={() => void openInEditor()}>Open in editor</Button>
        </div>
      </div>
    </Card>
  );
}

/**
 * Review › Docs & notes (README §4; DASH-D1-032): every project's docs, notes, records and session
 * logs (the server's docs index), searched on the server, with the list's sort and filters, and a
 * reader for the open doc. The view is the URL (memory #381): `?q=` the search, `?project=`,
 * `?group=`, `?attached=` the chips, `?sort=`, `?dir=`, `?doc=` the open doc (`<project>:<path>`),
 * and `?issue=` the current issue, which Attach adds the doc to (the Issues screen's Docs tab passes
 * it). Opening a doc is a history step from the list; Back returns to the list as it is now (R-D17).
 * Nothing is written to a doc: Attach is the issue's own PATCH (`docs`, memory #382).
 */
export function DocsScreen() {
  const query = useSearchParams();
  const width = useWidth();
  const beside = width >= LIST_BESIDE_MIN_WIDTH;
  const q = query.get(SEARCH_KEY) ?? "";
  const [text, setText] = React.useState(q);
  useOnClearAll(SEARCH_KEY, () => setText(""));   // Clear all wins over a search still waiting in its debounce
  // the box keeps its text as typed; a ?q= that no longer matches it (Back, a link) replaces it
  React.useEffect(() => { setText((t) => (t.trim() === q ? t : q)); }, [q]);
  React.useEffect(() => {
    if (text.trim() === q) return undefined;
    const timer = setTimeout(() => setQuery({ [SEARCH_KEY]: text.trim() }), SEARCH_DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [text, q]);

  const poll = usePoll<Doc[]>(docsListPath(q), DOCS_POLL_MS);
  // a new search changes the address and usePoll empties its data until it answers: the last list stays meanwhile
  const last = React.useRef<Doc[] | null>(null);
  if (Array.isArray(poll.data)) last.current = poll.data;
  const docs = last.current;
  const issuesPoll = usePoll<IssueList>("/api/issues", DOCS_POLL_MS);
  // a project's doc_globs live in data/settings.json; one the server cannot read leaves every project on the defaults
  const settings = useGet<Settings>("/api/settings");
  const issuesKnown = issuesPoll.data !== null && Array.isArray(issuesPoll.data.issues);
  const issues = issuesKnown ? (issuesPoll.data as IssueList).issues : [];
  const chosen = chosenProjects(query);
  const rows = withAttached(docs ?? [], issuesKnown ? issues : null);
  const filters = docFilters(docs ?? [], chosen, issuesKnown);
  const list = sortDocs(applyFilters(rows, filters, query), query);
  const docId = query.get(DOC_KEY);
  const issueId = query.get(ISSUE_KEY);
  const issue = issueId ? issues.find((i) => i.id === issueId) ?? null : null;
  const single = chosen.length === 1 ? chosen[0] as string : "";
  const listRef = useScrollMemory<HTMLDivElement>("docs", docs !== null);
  // opening a doc first writes a search still waiting on its debounce, so the list Back returns to has it
  const openDoc = (id: string) => {
    if (text.trim() !== q) setQuery({ [SEARCH_KEY]: text.trim() });
    openItem(DOC_KEY, id);
  };

  return (
    <>
      <TopBar crumbs={["simplex_mind", "Review", "Docs & notes", ...(single ? [single] : [])]} />
      <div style={{ padding: "18px 20px 0", display: "flex", flexWrap: "wrap", gap: "16px 32px", alignItems: "flex-end" }}>
        <div style={{ minWidth: 0 }}>
          <div data-testid="docs-head" style={kitMono}>{issueId ? "Current issue " + issueId + (issue ? " · " + issue.title : "") : NO_ISSUE_LINE}</div>
          <h1 style={{ margin: "6px 0 0", fontFamily: "var(--font-display)", fontSize: "var(--display-lg)", fontWeight: 400, lineHeight: 1, textTransform: "uppercase", color: "var(--phosphor)" }}>Docs & notes</h1>
        </div>
      </div>
      <div data-testid="docs-toolbar" style={{ padding: "12px 20px", display: "flex", gap: 20, alignItems: "flex-end", flexWrap: "wrap", borderBottom: "1px solid var(--border-soft)" }}>
        <SortControls options={DOC_SORTS} query={query} />
        <FilterRow variables={filters} query={query} clearKeys={[SEARCH_KEY]} />
        <div style={{ ...kitMono, paddingBottom: 8 }}>{list.length + " of " + rows.length + " docs"}</div>
        <SettingsError text={settings.data?.settings_error} />
      </div>
      <div style={{ flex: 1, minHeight: 0, display: "grid", gridTemplateColumns: beside ? "280px minmax(0,1fr)" : "minmax(0,1fr)", gridTemplateRows: beside ? "minmax(0,1fr)" : "auto", overflow: beside ? "hidden" : "auto", alignContent: "start" }}>
        <div ref={listRef} data-testid="doc-list" style={{ borderRight: beside ? "1px solid var(--border-soft)" : 0, borderBottom: beside ? 0 : "1px solid var(--border-soft)", padding: "16px 0", maxHeight: beside ? "none" : 260, overflow: "auto", minHeight: 0 }}>
          <div style={{ padding: "0 16px 6px" }}>
            <Input aria-label="Search docs" placeholder="Search docs, notes, records…" value={text} onChange={(e) => setText(e.target.value)} />
          </div>
          {(list.length === 0 || poll.error) && (
            <div style={{ padding: "6px 16px" }}>
              <ListState what="docs" data={docs} error={poll.error} count={list.length} empty={rows.length ? "No docs match these filters" : q ? "No docs match " + q : "No docs"} />
            </div>
          )}
          {byGroup(list).map((g) => (
            <div key={g.heading} data-testid={"doc-group-" + g.heading}>
              <div style={{ ...kitMono, fontSize: 10, color: "var(--text-faint)", padding: "14px 16px 6px" }}>{g.heading}</div>
              {g.rows.map((d) => <DocRowButton key={d.id} doc={d} chosen={d.id === docId} showProject={chosen.length !== 1} onOpen={openDoc} />)}
            </div>
          ))}
        </div>
        <main data-testid="doc-pane" style={{ padding: 24, overflow: beside ? "auto" : "visible", minWidth: 0, minHeight: 0, backgroundImage: "var(--bg-dots)", backgroundSize: "var(--bg-dots-size)" }}>
          {docId
            ? <Reader key={docId} id={docId} row={rows.find((r) => r.id === docId) ?? null} issues={issues} issuesKnown={issuesKnown} issueId={issueId} onAttached={issuesPoll.refresh} />
            : <DashedNote testId="no-doc">{PICK_DOC}</DashedNote>}
        </main>
      </div>
    </>
  );
}
