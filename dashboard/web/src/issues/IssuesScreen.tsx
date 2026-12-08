import * as React from "react";
import { ListFilter, PanelLeftClose, PanelLeftOpen, Plus, Send } from "lucide-react";
import { ApiError, apiGet, apiPatch, usePoll } from "../api";
import type { ChecklistSummary, Doc, Issue, IssueList, IssueProject } from "../api/types";
import { useCaptures } from "../captures/CapturesProvider";
import { countsAsPending } from "../checklist/ChecklistList";
import { Badge } from "../components/core/Badge";
import { Button } from "../components/core/Button";
import { IconButton } from "../components/core/IconButton";
import { StatReadout } from "../components/data/StatReadout";
import { Tabs } from "../components/navigation/Tabs";
import { Icon } from "../components/Icon";
import { closeItem, navigate, openItem, queryString, setQuery, useScrollMemory, useSearchParams } from "../router";
import { applyFilters, ChosenTags, chosenCount, FilterRow } from "../screens/filters";
import { sortItems, SortControls } from "../screens/sort";
import { DashedNote, ListState } from "../screens/states";
import { TopBar } from "../shell/TopBar";
import { kitMono } from "../shell/kit";
import { keepOwnCase, keepProductName } from "../shell/productName";
import { useToast } from "../shell/toast";
import { useWidth } from "../shell/useWidth";
import { BatchDialog } from "./BatchDialog";
import { useChecklistProgress } from "./checklistProgress";
import { ExistingIssueEditor, NewIssueEditor, NewIssueRow } from "./IssueEditor";
import { IssueSpendPanel, SpendRefusedLine } from "./IssueSpend";
import {
  areasOf, chosenProjects, FROM_NOTE_KEY, ISSUE_SORTS, issueFilters, kTokens, heldBy, openingDraft, plural, PRESELECT_KEY, preselectRefusal, readCompactHidden, readIssueDraft, SEVERITY_TONE,
  SPEND_TITLE, statusLabel, STATUS_TONE, writeCompactHidden, writeIssueDraft,
} from "./model";
import { PACKET_BESIDE_MIN_WIDTH, PacketCard, useTemplates } from "./PacketCard";
import { usePinnedImages, wantsPinnedImage } from "./pinnedImage";

/** The issues poll, like the other screens (CLAUDE.md.ref: live updates poll every 5 seconds). */
export const ISSUES_POLL_MS = 5000;
/** `?id=new`: the new issue's form, before Save creates its ticket. */
export const NEW_ID = "new";
/**
 * From this width the list is beside the editor (README §1). Below it the list stacks above the
 * page, and with an issue open a compact list of COMPACT_LIST_PX is beside the editor instead (DASH-D1-058).
 */
export const LIST_BESIDE_MIN_WIDTH = 1100;
export const COMPACT_LIST_PX = 260;
/** The compact list hidden: the rail its Show button stands in. */
export const COMPACT_RAIL_PX = 40;
export const ALL_PROJECTS = "All projects";
export const PICK_ISSUE = "Pick an issue from the list, or start a new one";
/** The docs index the Docs tab counts (DASH-D1-032). */
export const DOCS_INDEX_PATH = "/api/docs";
/** The list with each issue's spend (routes/issues.py `spend=1`); the bare list when the server cannot read spend (503). */
export const ISSUES_SPEND_PATH = "/api/issues?spend=1";
export const ISSUES_PATH = "/api/issues";
/** While spend is refused, spend=1 is asked again this often; once it answers, the list and the open issue show spend again. */
export const SPEND_RETRY_MS = 60_000;

/** A save answer of this page and when it arrived (Date.now()). */
export interface SavedIssue {
  issue: Issue;
  at: number;
}

/**
 * The poll's issues with this page's own save answers laid over them, for the gap until a poll sent
 * after the save answers (pruneSaved then drops them, and the poll wins: an issue merged or re-typed
 * elsewhere leaves the list). Meanwhile an answer at least as new as the poll's row shows, keeping the
 * row's spend (a save answers no spend), and one the poll does not have yet (a just-created issue) is added.
 */
export function withSaved(rows: readonly Issue[], saved: Readonly<Record<string, SavedIssue>>): Issue[] {
  const out = rows.map((r) => {
    const s = saved[r.id]?.issue;
    return s && (s.updated_at ?? "") >= (r.updated_at ?? "") ? { ...r, ...s } : r;
  });
  for (const { issue } of Object.values(saved)) if (!rows.some((r) => r.id === issue.id)) out.push(issue);
  return out;
}

/** The saved answers a poll sent at `startedAt` does not yet cover (it was sent before they arrived). */
export function pruneSaved(saved: Readonly<Record<string, SavedIssue>>, startedAt: number | null): Record<string, SavedIssue> {
  if (startedAt === null) return { ...saved };
  return Object.fromEntries(Object.entries(saved).filter(([, s]) => s.at > startedAt));
}

/** The list's count line: how many of the issues show, and what the page lists (memory #426). */
export function countLine(shown: number, total: number): string {
  return shown + " of " + total + " issues · bugs you reported";
}

/** `<project> · <branch> @ <commit>` for one project, the names for several, ALL PROJECTS for none. */
export function headerLabel(chosen: readonly string[], projects: readonly IssueProject[]): string {
  if (chosen.length === 0) return ALL_PROJECTS;
  if (chosen.length > 1) return chosen.join(", ");
  const name = chosen[0] as string;
  const p = projects.find((x) => x.name === name);
  return name + " · " + (p?.branch ?? "-") + " @ " + (p?.commit ?? "-");
}

function IssueRow({ issue, chosen }: { issue: Issue; chosen: boolean }) {
  const closed = issue.status === "done" || issue.status === "wont_fix";
  return (
    <button type="button" data-testid={"issue-row-" + issue.id} data-focus="inset" aria-current={chosen ? "true" : undefined} onClick={() => openItem("id", issue.id)}
      style={{ all: "unset", boxSizing: "border-box", width: "100%", display: "block", padding: "11px 16px", cursor: "pointer", borderLeft: "3px solid " + (chosen ? "var(--accent)" : "transparent"), background: chosen ? "var(--surface-hover)" : "transparent", borderBottom: "1px solid var(--border-hair)" }}>
      <span style={{ display: "flex", gap: 6, alignItems: "center", flexWrap: "wrap" }}>
        <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)", whiteSpace: "nowrap" }}>{issue.id}</span>
        {issue.severity && <Badge tone={SEVERITY_TONE[issue.severity]}>{issue.severity}</Badge>}
        <span style={{ marginLeft: "auto", flex: "none" }}><Badge tone={STATUS_TONE[issue.status]} dot data-status={issue.status}>{statusLabel(issue.status)}</Badge></span>
      </span>
      <span style={{ display: "block", fontSize: 13.5, fontWeight: 500, marginTop: 6, color: closed ? "var(--text-faint)" : "var(--text-body)", overflowWrap: "anywhere" }}>{issue.title || "Untitled issue"}</span>
      {issue.tokens !== undefined && (
        <span data-testid="issue-spend-line" data-circling={issue.circling ? "true" : undefined} title={SPEND_TITLE}
          style={{ display: "flex", flexWrap: "wrap", gap: "0 10px", marginTop: 4, fontFamily: "var(--font-mono)", fontSize: 11, color: issue.circling ? "var(--warn)" : "var(--text-faint)" }}>
          <span style={{ whiteSpace: "nowrap" }}>{kTokens(issue.tokens) + "k tokens · " + plural(issue.sessions ?? 0, "session")}</span>
          {issue.circling && <span style={{ whiteSpace: "nowrap" }}>· circling</span>}
        </span>
      )}
    </button>
  );
}

/** A row of the compact list: the id and status on one line, the title on the next, cut with an ellipsis. */
function CompactIssueRow({ issue, chosen }: { issue: Issue; chosen: boolean }) {
  const closed = issue.status === "done" || issue.status === "wont_fix";
  const title = issue.title || "Untitled issue";
  return (
    <button type="button" data-testid={"issue-row-" + issue.id} data-compact="" data-focus="inset" aria-current={chosen ? "true" : undefined} title={title} onClick={() => openItem("id", issue.id)}
      style={{ all: "unset", boxSizing: "border-box", width: "100%", display: "block", padding: "8px 12px", cursor: "pointer", borderLeft: "3px solid " + (chosen ? "var(--accent)" : "transparent"), background: chosen ? "var(--surface-hover)" : "transparent", borderBottom: "1px solid var(--border-hair)" }}>
      <span style={{ display: "flex", gap: 6, alignItems: "center" }}>
        <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis", minWidth: 0 }}>{issue.id}</span>
        <span style={{ marginLeft: "auto", flex: "none" }}><Badge tone={STATUS_TONE[issue.status]} dot data-status={issue.status}>{statusLabel(issue.status)}</Badge></span>
      </span>
      <span data-testid="compact-title" style={{ display: "block", fontSize: 13, fontWeight: 500, marginTop: 4, color: closed ? "var(--text-faint)" : "var(--text-body)", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{title}</span>
    </button>
  );
}

function newIssue(): void {
  openItem("id", NEW_ID);
}

/**
 * Review › Issues (README §1, §1b; DASH-D1-009, DASH-D1-019): the user's reported bug tickets of every
 * project (by the brain's rule: origin user_report, or none recorded; memory #426), with the list's sort
 * and filters and the editor of the open one. The view is the URL
 * (memory #381): `?project=` (the Project chips, and the header's project), `status=`, `severity=`,
 * `area=`, `origin=`, `shot=`, `circling=`, `sort=`, `dir=`, the open issue's session history `hist.order=asc` and
 * `hist.result=` (its own keys, prefixed: IssueSpend.tsx), and `id=` for the open issue (`new` for the new issue's form,
 * with `from_note=` when a note's Make issue opened it: DASH-D1-029).
 * Opening an issue is a history step from the list; Back or Close returns to the list as it is now (R-D17).
 * The list is read with its spend (DASH-D1-010); while the server cannot read spend (503) the screen reads
 * the bare list, the open issue shows no spend, one line gives the brain's reason, and spend is asked again
 * every SPEND_RETRY_MS until it answers. The toolbar is one row (DASH-D1-043): the sort, a Filters button
 * naming how many chips are set, which opens the chip groups under it (as the Captures banner's), and
 * the set chips as removable tags beside it while the groups are closed.
 */
export function IssuesScreen() {
  const query = useSearchParams();
  const width = useWidth();
  const beside = width >= LIST_BESIDE_MIN_WIDTH;
  const [compactHidden, setCompactHidden] = React.useState(readCompactHidden);
  const hideCompact = (hidden: boolean) => {
    setCompactHidden(hidden);
    writeCompactHidden(hidden);
  };
  const templates = useTemplates();
  const [templateId, setTemplateId] = React.useState("");
  const [batchOpen, setBatchOpen] = React.useState(false);
  const [filtering, setFiltering] = React.useState(false);
  // The screen's one spend state: null while spend can be read. A 503 (a conversation database not yet
  // migrated), from the list or from the open issue's spend, sets it to the brain's message: the list reads the
  // bare path, the open issue's panel shows the same line and stops polling, and spend=1 is asked again every
  // SPEND_RETRY_MS. Its first answer clears the state, and the list and the panel read spend again together.
  const [spendRefused, setSpendRefused] = React.useState<string | null>(null);
  const poll = usePoll<IssueList>(spendRefused === null ? ISSUES_SPEND_PATH : ISSUES_PATH, ISSUES_POLL_MS);
  const { refresh } = poll;
  React.useEffect(() => {
    if (spendRefused === null && poll.error?.status === 503) setSpendRefused(poll.error.message);
  }, [poll.error, spendRefused]);
  const refused = spendRefused !== null;
  React.useEffect(() => {
    if (!refused) return undefined;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const retry = async () => {
      try {
        await apiGet<IssueList>(ISSUES_SPEND_PATH);
        if (!cancelled) setSpendRefused(null);
        return;
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 503) setSpendRefused(err.message);
      }
      timer = setTimeout(() => void retry(), SPEND_RETRY_MS);
    };
    timer = setTimeout(() => void retry(), SPEND_RETRY_MS);
    return () => {
      cancelled = true;
      if (timer !== undefined) clearTimeout(timer);
    };
  }, [refused]);
  // the 503 that starts the fallback is not a failed read: the bare list follows at once, never "Cannot load issues".
  // It is also still held for the one render after the path changes (usePoll clears it in its effect); spend is
  // the only /api read the server answers 503 (routes/issues.py), so a 503 here is always that refusal
  const listError = poll.error?.status === 503 ? null : poll.error;
  const captures = useCaptures();
  const checklists = usePoll<ChecklistSummary[]>("/api/checklists", ISSUES_POLL_MS).data;
  const docsIndex = usePoll<Doc[]>(DOCS_INDEX_PATH, ISSUES_POLL_MS).data;
  const [saved, setSaved] = React.useState<Record<string, SavedIssue>>({});
  const toast = useToast();
  // a switch of the spend state changes the list's address, and usePoll empties its data until the new one answers:
  // the last answer stays on screen meanwhile, so the open editor is never unmounted (focus, typed text, dialogs)
  const lastList = React.useRef<IssueList | null>(null);
  if (poll.data && Array.isArray(poll.data.issues)) lastList.current = poll.data;
  const data = lastList.current;
  const projects = data && Array.isArray(data.projects) ? data.projects : [];
  const all = withSaved(data?.issues ?? [], saved);
  const chosen = chosenProjects(query);
  const filters = issueFilters(all, projects, spendRefused === null ? null : "Needs spend");
  const list = sortItems(applyFilters(all, filters, query), query, ISSUE_SORTS);
  const set = chosenCount(query, filters);
  const inProjects = all.filter((i) => chosen.length === 0 || chosen.includes(i.project));
  const pendingChecklists = (checklists ?? []).filter((c) => countsAsPending(c) && (chosen.length === 0 || chosen.includes(c.project)));
  const progress = useChecklistProgress(Array.isArray(checklists) ? checklists : null, chosen);
  const inbox = (captures.captures ?? []).filter((c) => heldBy(c, all) === null).length;
  const id = query.get("id");
  const current = id && id !== NEW_ID ? all.find((i) => i.id === id) ?? null : null;
  const projectNames = projects.map((p) => p.name);
  const listRef = useScrollMemory<HTMLDivElement>("issues", data !== null);
  const compactRef = useScrollMemory<HTMLDivElement>("issues-compact", data !== null);
  // below LIST_BESIDE_MIN_WIDTH with an issue open (new or existing), the compact list stands beside the editor
  const compact = !beside && id !== null;

  // a poll sent after a save answered covers it: from then on the poll's row (or its absence) wins
  const { startedAt } = poll;
  React.useEffect(() => {
    setSaved((s) => {
      const kept = pruneSaved(s, startedAt);
      return Object.keys(kept).length === Object.keys(s).length ? s : kept;
    });
  }, [startedAt]);
  const onSaved = React.useCallback((issue: Issue, captureChanged: boolean) => {
    setSaved((s) => ({ ...s, [issue.id]: { issue, at: Date.now() } }));
    refresh();
    if (captureChanged) captures.refresh();
  }, [refresh, captures]);
  // a save answered 404: the issue was merged, re-typed or removed elsewhere
  const onGone = React.useCallback((gone: string, message: string) => {
    setSaved((s) => {
      const { [gone]: _dropped, ...rest } = s;
      void _dropped;
      return rest;
    });
    toast(keepOwnCase(gone + " is gone, nothing more is saved to it: " + message), "danger");
    refresh();
    if (new URLSearchParams(window.location.search).get("id") === gone) closeItem("id");
  }, [refresh, toast]);
  // a pinned copy written: shown at once on this page's own answer when it still has the pins drawn, then the poll has it
  const onPinned = React.useCallback((drawn: Issue, path: string) => {
    setSaved((s) => {
      const mine = s[drawn.id];
      if (!mine || mine.issue.capture !== drawn.capture || JSON.stringify(mine.issue.pins) !== JSON.stringify(drawn.pins)) return s;
      return { ...s, [drawn.id]: { ...mine, issue: { ...mine.issue, pinned_image_path: path } } };
    });
    refresh();
  }, [refresh]);
  const pinImage = usePinnedImages(onPinned);
  const onCreated = (issue: Issue) => {
    onSaved(issue, issue.capture !== null);
    if (wantsPinnedImage(issue, null)) pinImage(issue);
    // opened by a note's Make issue (DASH-D1-029): the note becomes this issue, once, after the first save
    const fromNote = new URLSearchParams(window.location.search).get(FROM_NOTE_KEY);
    if (fromNote) {
      apiPatch("/api/notes/" + encodeURIComponent(fromNote), { promoted: { kind: "issue", id: issue.id } }).catch((err: unknown) => {
        toast(keepOwnCase(issue.id + " is created, but its note is not marked: " + (err instanceof Error ? err.message : String(err))), "danger");
      });
    }
    setQuery({ id: issue.id, [FROM_NOTE_KEY]: null });
  };
  const close = () => closeItem("id");
  const areasIn = (project: string) => areasOf(all.filter((i) => i.project === project));
  const single = chosen.length === 1 ? chosen[0] as string : "";
  // `?id=new&capture=` (Captures' "+ New issue from this") is read once, when the inbox and the issues
  // have answered (an answer that is not an issue list counts: then only the capture's own link is checked): a capture that can be chosen goes into the draft; one not in the inbox, or one that
  // belongs to an issue, is not chosen and a note says why (preselectRefusal). Either way the key leaves
  // the URL, so a reload or Back opens the draft as the user left it
  const preselect = id === NEW_ID ? query.get(PRESELECT_KEY) || null : null;
  const deciding = preselect !== null && ((captures.captures === null && captures.error === null) || (data === null && poll.data === null && listError === null));
  const refusal = preselect !== null && !deciding ? preselectRefusal(preselect, captures.captures, all) : null;
  const preselected = preselect !== null && !deciding && refusal === null ? preselect : null;
  const [preselectNote, setPreselectNote] = React.useState<string | null>(null);
  React.useEffect(() => {
    if (preselect === null || deciding) return;
    if (refusal === null) writeIssueDraft(openingDraft(readIssueDraft(), single, preselect));
    setPreselectNote(refusal);
    setQuery({ [PRESELECT_KEY]: null });
  }, [preselect, deciding, refusal, single]);
  // the note belongs to the new form it was shown on
  React.useEffect(() => {
    if (id !== NEW_ID) setPreselectNote(null);
  }, [id]);
  // a note's Make issue belongs to the new form it opened: closed unsaved, the key leaves, so a later new issue never marks that note
  const fromNote = query.get(FROM_NOTE_KEY);
  React.useEffect(() => {
    if (fromNote !== null && id !== NEW_ID) setQuery({ [FROM_NOTE_KEY]: null });
  }, [fromNote, id]);

  // an image dragged over the page with an editor open: the whole pane shows a thin edge, so the cue is
  // seen wherever the pane is scrolled to; the Screenshot box says where it lands (DASH-D1-057)
  const paneDrop = captures.dragging && ((id === NEW_ID && !deciding) || current !== null);
  let editor: React.ReactNode;
  if (id === NEW_ID && deciding) {
    editor = <DashedNote testId="loading">{"Loading the inbox…"}</DashedNote>;
  } else if (id === NEW_ID) {
    const initial = openingDraft(readIssueDraft(), single, preselected);
    const note = refusal ?? preselectNote;
    editor = <>
      {note !== null && <div role="status" data-testid="preselect-note" style={{ ...kitMono, color: "var(--warn)", marginBottom: 12, overflowWrap: "anywhere" }}>{keepOwnCase(note)}</div>}
      <NewIssueEditor key={NEW_ID} initial={initial} projects={projectNames} areasOf={areasIn} captures={captures.captures} issues={all} onCreated={onCreated} onClose={close} />
    </>;
  } else if (current) {
    const project = projects.find((p) => p.name === current.project);
    editor = <ExistingIssueEditor key={current.id} issue={current} areas={areasIn(current.project)} captures={captures.captures} issues={all} onSaved={onSaved} onGone={onGone} onClose={close}
      onPinImage={pinImage} packetBeside={width >= PACKET_BESIDE_MIN_WIDTH}
      renderPacket={(live, context) => <PacketCard issue={live} project={project} context={context} templates={templates} templateId={templateId} onTemplate={setTemplateId} />}
      spend={<IssueSpendPanel key={current.id} issue={current} templates={templates} onTemplate={setTemplateId} onLimitSaved={refresh}
        spendRefused={spendRefused} onSpendRefused={setSpendRefused} />} />;
  } else if (id && data !== null) {
    editor = <DashedNote testId="issue-not-found">{"No issue " + id}</DashedNote>;
  } else if (id) {
    editor = <DashedNote testId="loading">{"Loading " + id + "…"}</DashedNote>;
  } else {
    editor = <DashedNote testId="no-issue">{PICK_ISSUE}</DashedNote>;
  }

  const pickTab = (tab: string) => {
    // the tab counts the pending checklists, so it opens the list on Pending (the list's default is All, R-D41)
    if (tab === "checklist") navigate("/checklists" + queryString(new URLSearchParams({ show: "pending", ...(single ? { project: single } : {}) })));
    else if (tab === "verify") navigate("/review/verify" + (chosen.length ? queryString(new URLSearchParams({ project: chosen.join(",") })) : ""));
    else if (tab === "captures") navigate("/review/captures");
    // the open issue goes with it as the current issue, which the reader's Attach adds a doc to
    else if (tab === "docs") {
      const keys: Record<string, string> = {};
      if (chosen.length) keys.project = chosen.join(",");
      if (current) keys.issue = current.id;
      navigate("/review/docs" + queryString(new URLSearchParams(keys)));
    }
  };

  return (
    <>
      <TopBar crumbs={["simplex_mind", "Review", "Issues", ...(single ? [single] : [])]}
        actions={<>
          <Button size="sm" variant="secondary" icon={<Icon icon={Plus} size={14} />} onClick={newIssue}>New issue</Button>
          <Button size="sm" icon={<Icon icon={Send} size={14} />} onClick={() => setBatchOpen(true)}>Send open to Claude</Button>
        </>} />
      <div style={{ padding: "18px 20px 0", display: "flex", flexWrap: "wrap", gap: "16px 32px", alignItems: "flex-end" }}>
        <div style={{ minWidth: 0 }}>
          <div data-testid="issues-head" style={kitMono}>{keepProductName(headerLabel(chosen, projects))}</div>
          <h1 style={{ margin: "6px 0 0", fontFamily: "var(--font-display)", fontSize: "var(--display-lg)", fontWeight: 400, lineHeight: 1, textTransform: "uppercase", color: "var(--phosphor)" }}>Issues</h1>
        </div>
        <div data-testid="issues-stats" style={{ display: "flex", gap: 28, marginLeft: "auto" }}>
          <StatReadout label="Open issues" value={inProjects.filter((i) => i.status === "open").length} />
          <StatReadout label="Checklist" value={progress} />
          <StatReadout label="Inbox" value={inbox} unit="new" />
        </div>
      </div>
      <div style={{ padding: "14px 20px 0" }}>
        <div style={{ overflowX: "auto", overflowY: "hidden", paddingBottom: 2, scrollbarWidth: "none" }}>
          <Tabs style={{ minWidth: "max-content" }} value="issues" onChange={pickTab} tabs={[
            { value: "issues", label: "Issues", count: inProjects.length },
            { value: "checklist", label: "Checklist", count: pendingChecklists.length },
            { value: "verify", label: "Verify", count: inProjects.filter((i) => i.status === "pending_user_verification").length },
            { value: "captures", label: "Captures", count: (captures.captures ?? []).length },
            { value: "docs", label: "Docs", count: Array.isArray(docsIndex) ? docsIndex.filter((d) => chosen.length === 0 || chosen.includes(d.project)).length : undefined },
          ]} />
        </div>
      </div>
      <div data-testid="issues-toolbar" style={{ padding: "12px 20px", display: "flex", gap: 20, alignItems: "flex-end", flexWrap: "wrap", borderBottom: "1px solid var(--border-soft)" }}>
        <SortControls options={ISSUE_SORTS} query={query} />
        <Button size="sm" variant="secondary" icon={<Icon icon={ListFilter} size={14} />} aria-expanded={filtering} aria-label={"Filters" + (set ? " · " + set + " set" : "")}
          data-testid="issues-filter" title={filtering ? "Hide the filters" : "Filter the issues"}
          style={{ marginBottom: 4, ...(set ? { color: "var(--phosphor)" } : {}) }} onClick={() => setFiltering((o) => !o)}>{"Filters" + (set ? " · " + set : "")}</Button>
        {/* the tags take the room left on the line and wrap inside it; under 280 px left they move to a second row */}
        {!filtering && set > 0 && <div style={{ flex: "1 1 280px", minWidth: 0, paddingBottom: 7 }}><ChosenTags variables={filters} query={query} /></div>}
        <div style={{ ...kitMono, paddingBottom: 8 }}>{countLine(list.length, all.length)}</div>
        {filtering && <div style={{ flexBasis: "100%" }}><FilterRow variables={filters} query={query} /></div>}
        {spendRefused !== null && <SpendRefusedLine message={spendRefused} testId="spend-refused" style={{ paddingBottom: 8, flexBasis: "100%" }} />}
      </div>
      <div style={{ flex: 1, minHeight: 0, display: "grid", gridTemplateColumns: beside ? "260px minmax(0,1fr)" : compact ? (compactHidden ? COMPACT_RAIL_PX : COMPACT_LIST_PX) + "px minmax(0,1fr)" : "minmax(0,1fr)",
        gridTemplateRows: beside || compact ? "minmax(0,1fr)" : "auto", overflow: beside || compact ? "hidden" : "auto", alignContent: "start" }}>
        {!compact && (
          <div ref={listRef} data-testid="issue-list" style={{ borderRight: beside ? "1px solid var(--border-soft)" : 0, borderBottom: beside ? 0 : "1px solid var(--border-soft)", maxHeight: beside ? "none" : 220, overflow: "auto", minHeight: 0 }}>
            {(list.length === 0 || listError) && (
              <div style={{ padding: 12 }}>
                <ListState what="issues" data={data} error={listError} count={list.length} empty={all.length ? "No issues match these filters" : "No issues"} />
              </div>
            )}
            {list.map((i) => <IssueRow key={i.id} issue={i} chosen={i.id === id} />)}
            <NewIssueRow onClick={newIssue} />
          </div>
        )}
        {compact && compactHidden && (
          <div data-testid="issue-list-rail" style={{ borderRight: "1px solid var(--border-soft)", display: "flex", justifyContent: "center", paddingTop: 8 }}>
            <IconButton size="sm" variant="ghost" label="Show the issue list" onClick={() => hideCompact(false)}><Icon icon={PanelLeftOpen} size={14} /></IconButton>
          </div>
        )}
        {compact && !compactHidden && (
          <div data-testid="issue-list-compact" style={{ borderRight: "1px solid var(--border-soft)", display: "flex", flexDirection: "column", minHeight: 0, minWidth: 0 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "6px 8px 6px 12px", borderBottom: "1px solid var(--border-soft)" }}>
              <span style={kitMono}>{countLine(list.length, all.length)}</span>
              <span style={{ marginLeft: "auto" }}><IconButton size="sm" variant="ghost" label="Hide the issue list" onClick={() => hideCompact(true)}><Icon icon={PanelLeftClose} size={14} /></IconButton></span>
            </div>
            <div ref={compactRef} style={{ flex: 1, minHeight: 0, overflow: "auto" }}>
              {(list.length === 0 || listError) && (
                <div style={{ padding: 12 }}>
                  <ListState what="issues" data={data} error={listError} count={list.length} empty={all.length ? "No issues match these filters" : "No issues"} />
                </div>
              )}
              {list.map((i) => <CompactIssueRow key={i.id} issue={i} chosen={i.id === id} />)}
              <NewIssueRow onClick={newIssue} />
            </div>
          </div>
        )}
        <main data-testid="issue-pane" data-drop={paneDrop ? "" : undefined}
          style={{ padding: 20, overflow: beside || compact ? "auto" : "visible", minWidth: 0, minHeight: 0, ...(paneDrop ? { outline: "2px solid var(--focus-ring)", outlineOffset: -2 } : {}) }}>{editor}</main>
      </div>
      {batchOpen && <BatchDialog shown={list} projects={projects} captures={captures.captures} templates={templates} templateId={templateId} onClose={() => setBatchOpen(false)} />}
    </>
  );
}
