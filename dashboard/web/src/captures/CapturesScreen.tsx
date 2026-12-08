import * as React from "react";
import { Copy, ImagePlus, ListFilter, Trash2 } from "lucide-react";
import { ApiError, apiDelete, apiGet, apiPatch, apiPost, apiPut, usePoll } from "../api";
import type { Capture, CaptureDeletion, Issue, IssueList, IssuePatch, Settings } from "../api/types";
import { Badge } from "../components/core/Badge";
import { Button } from "../components/core/Button";
import { Card } from "../components/core/Card";
import { IconButton } from "../components/core/IconButton";
import { Dialog } from "../components/feedback/Dialog";
import { Input } from "../components/forms/Input";
import { Select } from "../components/forms/Select";
import { Icon } from "../components/Icon";
import { navigate, queryString, setQuery, useSearchParams } from "../router";
import { applyFilters, chosenCount, FilterRow, valueCounts } from "../screens/filters";
import { ListState, SettingsError } from "../screens/states";
import { TopBar } from "../shell/TopBar";
import { keepOwnCase } from "../shell/productName";
import { useToast } from "../shell/toast";
import { heldBy, heldMessage } from "../issues/model";
import { useCaptures } from "./CapturesProvider";
import {
  assignChoices, captureFilters, type CaptureRow, FILTER_KEYS, joinIssues, mapLegacyFilter, NEW_ISSUE,
} from "./model";
import { useCaptureImage } from "./useCaptureImage";

/** The banner's line: Ctrl+V on this machine, where the hand-off's prototype says the Mac's ⌘V. */
export const BANNER = "Paste (Ctrl+V) or drop screenshots anywhere on this page";
export const BANNER_SUB = "New OS screenshots land here unassigned. Attach them to an issue or start a new one.";
export const NEWEST_FIRST = "Newest first";
export const OLDEST_FIRST = "Oldest first";
/** The replace dialog's title and action: the chosen issue has a screenshot already (DASH-D1-009). */
export const REPLACE_TITLE = "Replace screenshot";
export const REPLACE_ACTION = "Replace";
/** "+ New issue from this": the Issues screen's new-issue form with the screenshot chosen, read once (IssuesScreen). */
export function newIssuePath(captureId: string): string {
  return "/review/issues?id=new&capture=" + encodeURIComponent(captureId);
}
/** The delete dialog's title, its action, and the line before each path that goes to the system trash. */
export const DELETE_TITLE = "Delete capture";
export const DELETE_ACTION = "Move to trash";
export const MOVED_TO_TRASH = "Moved to the trash: ";
/** The delete dialog's line for a capture with a captured context: its file is removed with it, never to the trash (DASH-D1-011). */
export const CONTEXT_REMOVED = "Captured context removed";
export const NONE_MATCH = "No captures match these filters";
/** The settings read: the folder changes only from this screen, which reads it again after a save. */
const SETTINGS_POLL_MS = 60000;
/** The issues read for the Project and Ticket status chips: an issue's status changes elsewhere, and rarely. */
export const ISSUES_JOIN_POLL_MS = 15000;
export const ISSUES_LOADING = "Loading issues…";
export const ISSUES_UNAVAILABLE = "Cannot load issues: ";

export const NOT_AN_ISSUE_LIST = "the answer is not an issue list";

/**
 * The line the Project and Ticket status groups show while the issues are not known, or null once
 * they are: loading before the first answer, else why they cannot be read (its own case: the line is
 * not uppercased).
 */
function issuesPending(answer: unknown, issues: IssueList | null, error: ApiError | null): string | null {
  if (issues !== null) return null;
  if (error !== null) return ISSUES_UNAVAILABLE + error.message;
  return answer === null ? ISSUES_LOADING : ISSUES_UNAVAILABLE + NOT_AN_ISSUE_LIST;
}

const mono: React.CSSProperties = { fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-muted)" };

/** The thumbnail: the stored image at the capture's own aspect ratio (no pins in this piece). */
function Shot({ capture }: { capture: Capture }) {
  const { url, error } = useCaptureImage(capture.id);
  return (
    <div style={{ position: "relative", aspectRatio: `${capture.w} / ${capture.h}`, background: "var(--paper-2)", backgroundImage: url ? "none" : "var(--bg-grid-fine)", borderBottom: "1px solid var(--border-soft)", overflow: "hidden" }}>
      {url
        ? <img src={url} alt={capture.name} style={{ width: "100%", height: "100%", objectFit: "contain", display: "block", background: "var(--paper-0)" }} />
        : <div style={{ position: "absolute", inset: 0, display: "grid", placeItems: "center", textAlign: "center", padding: 12 }}><div style={{ fontFamily: "var(--font-mono)", fontSize: 10, letterSpacing: "0.06em", color: error ? "var(--danger)" : "var(--text-faint)", lineHeight: 1.6 }}>{error ? "CANNOT LOAD IMAGE" : "LOADING"}<br />{capture.w} × {capture.h}</div></div>}
    </div>
  );
}

/** The assign select's one value while the issues are not known (`pending`). */
export const ASSIGN_PENDING = "__pending";

/**
 * A capture's card; `capture.owner` (heldBy) is the issue it belongs to, for its select, its NEW badge
 * and its quiet face. While the issues are not known (`pending`: loading, or why they cannot be read)
 * the select shows that line, disabled, instead of a guess from the link alone.
 */
function CaptureCard({ capture, choices, pending, busy, onAssign, onDelete, onDuplicate }: {
  capture: CaptureRow; choices: ReturnType<typeof assignChoices>; pending: string | null; busy: boolean; onAssign: (c: Capture, value: string) => void; onDelete: (c: Capture) => void; onDuplicate: (c: Capture) => void;
}) {
  return (
    <Card padded={false} quiet={!capture.owner} data-testid="capture-card">
      <Shot capture={capture} />
      <div style={{ padding: "10px 12px", display: "flex", flexDirection: "column", gap: 8 }}>
        {/* the whole name on a line of its own, wrapping: cut short beside the badges every card read "Screenshot from 2…" (DASH-D1-018 F1) */}
        <span data-testid="capture-name" style={{ ...mono, overflowWrap: "anywhere" }}>{capture.name}</span>
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          {capture.has_context && <Badge tone="info" data-testid="context-badge" title="Console and network captured with this screenshot">Context</Badge>}
          {!capture.owner && <Badge tone="accent">New</Badge>}
          <span style={{ flex: 1 }} />
          <IconButton size="sm" variant="ghost" label={"Duplicate " + capture.name} onClick={() => onDuplicate(capture)}><Icon icon={Copy} size={14} /></IconButton>
          <IconButton size="sm" variant="ghost" label={"Delete " + capture.name} onClick={() => onDelete(capture)}><Icon icon={Trash2} size={14} /></IconButton>
        </div>
        {/* the issues not yet fixed, one optgroup per project (assignChoices); disabled while this capture's change is being saved */}
        {pending !== null
          ? <Select aria-label={"Assign " + capture.name} aria-busy value={ASSIGN_PENDING} options={[{ value: ASSIGN_PENDING, label: pending }]} disabled />
          : <Select aria-label={"Assign " + capture.name} aria-busy={busy || undefined} value={capture.owner ?? ""} options={choices} disabled={busy}
            onChange={(e) => onAssign(capture, e.target.value)} />}
      </div>
    </Card>
  );
}

/** Under the watched folder's field when Save is pressed with it empty (R-D45, as New issue's R-D42). */
export const FOLDER_REQUIRED = "Required: type a folder path";

/**
 * The watched-folder badge's dialog: one text field and Save (PUT /api/settings). The field is starred
 * (R-D45): Save with it empty sends nothing, says FOLDER_REQUIRED under it and moves focus to it.
 */
function WatchFolderDialog({ settings, onClose, onSaved }: { settings: Settings | null; onClose: () => void; onSaved: (s: Settings) => void }) {
  const [folder, setFolder] = React.useState(settings?.watch_folder ?? "");
  const [error, setError] = React.useState<string | null>(null);
  const [saving, setSaving] = React.useState(false);
  const [asked, setAsked] = React.useState(false);
  const root = React.useRef<HTMLDivElement>(null);
  // A ref as well as the state: two Enter presses can both run before the re-render disables Save.
  const inFlight = React.useRef(false);
  const save = async () => {
    if (inFlight.current) return;
    if (!folder.trim()) {
      setAsked(true);
      root.current?.querySelector<HTMLInputElement>('input[aria-label="Folder"]')?.focus();
      return;
    }
    inFlight.current = true;
    setSaving(true);
    try {
      onSaved(await apiPut<Settings>("/api/settings", { watch_folder: folder }));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    } finally {
      inFlight.current = false;
      setSaving(false);
    }
  };
  return (
    <Dialog open title="Watched folder" onClose={onClose} footer={<>
      <Button size="sm" variant="ghost" onClick={onClose}>Cancel</Button>
      <Button size="sm" disabled={saving} onClick={() => void save()}>Save</Button>
    </>}>
      <div ref={root} style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        <Input label="Folder" required aria-label="Folder" value={folder} autoFocus
          error={error !== null ? keepOwnCase(error) : asked ? FOLDER_REQUIRED : undefined}
          hint="Only screenshots that land here after you save are imported."
          onChange={(e) => { setFolder(e.target.value); setError(null); if (e.target.value.trim()) setAsked(false); }}
          onKeyDown={(e) => { if (e.key === "Enter") void save(); }} />
      </div>
    </Dialog>
  );
}

/**
 * The Delete confirmation: every path the dry run says goes to the system trash or is removed (in
 * its own case, R-D12), why an original stays, and the issue the capture is attached to. Move to
 * trash is guarded against a double press as Save is; a refusal stays in the dialog.
 */
function DeleteCaptureDialog({ capture, plan, onClose, onDeleted }: {
  capture: Capture; plan: CaptureDeletion; onClose: () => void; onDeleted: (c: Capture, done: CaptureDeletion) => void;
}) {
  const toast = useToast();
  const [error, setError] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const inFlight = React.useRef(false);
  const run = async () => {
    if (inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    try {
      onDeleted(capture, await apiDelete<CaptureDeletion>("/api/captures/" + encodeURIComponent(capture.id)));
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      setError(message);
      toast(message, "danger");
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  };
  const line: React.CSSProperties = { ...mono, fontSize: 12, color: "var(--text-body)", overflowWrap: "anywhere" };
  return (
    <Dialog open title={DELETE_TITLE} onClose={busy ? undefined : onClose} footer={<>
      <Button size="sm" variant="ghost" disabled={busy} onClick={onClose}>Cancel</Button>
      <Button size="sm" variant="danger" disabled={busy} onClick={() => void run()}>{DELETE_ACTION}</Button>
    </>}>
      <div data-testid="delete-plan" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        <span style={{ overflowWrap: "anywhere" }}>{keepOwnCase(capture.name)}</span>
        {plan.trash.map((p) => <span key={"t" + p} style={line}>{MOVED_TO_TRASH}{keepOwnCase(p)}</span>)}
        {plan.remove.map((p) => <span key={"r" + p} style={line}>{"Removed (the trash keeps the same image): "}{keepOwnCase(p)}</span>)}
        {plan.original_kept !== null && <span style={line}>{"The original stays: "}{keepOwnCase(plan.original_kept)}</span>}
        {plan.issue !== null && <span style={line}>{"Attached to " + plan.issue + ": the attachment goes with it."}</span>}
        {plan.context != null && <span data-testid="delete-context" style={line}>{CONTEXT_REMOVED}</span>}
        {error !== null && <span role="alert" style={{ ...line, color: "var(--danger)" }}>{keepOwnCase(error)}</span>}
      </div>
    </Dialog>
  );
}

/** "Its 2 pins are removed with it." for a screenshot with pins, else null. */
export function pinsLine(count: number): string | null {
  if (count <= 0) return null;
  return count === 1 ? "Its 1 pin is removed with it." : "Its " + count + " pins are removed with it.";
}

/**
 * Attach `capture` to `issue`, which has another screenshot (`oldName`): asked first, since the old
 * one and its pins leave the issue's write-up (R-D18, R-D24). Replace sends the issue's PATCH with the
 * new capture and no pins; it is guarded against a double press, and a refusal (409: the capture is
 * held by another issue) stays in the dialog, as Delete's does.
 */
function ReplaceDialog({ capture, issue, oldName, onClose, onReplaced }: {
  capture: Capture; issue: Issue; oldName: string; onClose: () => void; onReplaced: () => void;
}) {
  const toast = useToast();
  const [error, setError] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const inFlight = React.useRef(false);
  const run = async () => {
    if (inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    try {
      await apiPatch<Issue>("/api/issues/" + encodeURIComponent(issue.id), { capture: capture.id, pins: [] } satisfies IssuePatch);
      onReplaced();
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      setError(message);
      toast(keepOwnCase(message), "danger");
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  };
  const pins = pinsLine(issue.pins.length);
  return (
    <Dialog open title={REPLACE_TITLE} onClose={busy ? undefined : onClose} footer={<>
      <Button size="sm" variant="ghost" disabled={busy} onClick={onClose}>Cancel</Button>
      <Button size="sm" disabled={busy} onClick={() => void run()}>{REPLACE_ACTION}</Button>
    </>}>
      <div data-testid="replace-plan" style={{ display: "flex", flexDirection: "column", gap: 8, overflowWrap: "anywhere" }}>
        <span>{"Replace "}{keepOwnCase(oldName)}{" on " + issue.id + "?"}</span>
        {pins !== null && <span style={{ ...mono, fontSize: 12, color: "var(--text-body)" }}>{pins}</span>}
        {error !== null && <span role="alert" style={{ ...mono, fontSize: 12, color: "var(--danger)" }}>{keepOwnCase(error)}</span>}
      </div>
    </Dialog>
  );
}

export const CHANGE_FOLDER = "Change the watched folder";

/**
 * The watched-folder badge: a long path is cut with an ellipsis inside the banner, never wider than
 * it (DASH-D1-042), and the full path, in its own case, is in the title with what a click does.
 */
function WatchBadge({ settings, onOpen }: { settings: Settings | null; onOpen: () => void }) {
  const head = settings === null ? "Watching …" : settings.watch_folder_exists ? "Watching " : "Folder missing · ";
  const fit: React.CSSProperties = { maxWidth: "100%", minWidth: 0 };
  const badge = (
    <Badge tone={settings === null ? "neutral" : settings.watch_folder_exists ? "ok" : "warn"} style={fit}>
      <span className="spx-badge__dot" style={{ flex: "none" }}></span>
      <span data-testid="watch-badge-text" style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", minWidth: 0 }}>{head}{settings !== null && keepOwnCase(settings.watch_folder_display)}</span>
    </Badge>
  );
  const title = settings === null ? CHANGE_FOLDER : (settings.watch_folder_exists ? "Watching " : "Folder missing · ") + settings.watch_folder + "\n" + CHANGE_FOLDER;
  return <button type="button" data-testid="watch-badge" title={title} onClick={onOpen} style={{ all: "unset", cursor: "pointer", display: "inline-flex", flex: "0 1 auto", ...fit }}>{badge}</button>;
}

/** Captures by `time` (UTC ISO 8601), newest first or oldest first; one with an unreadable time goes last. */
export function sortCaptures<T extends Capture>(list: readonly T[], oldest: boolean): T[] {
  const at = (c: T) => {
    const t = Date.parse(c.time);
    return Number.isNaN(t) ? null : t;
  };
  return [...list].sort((a, b) => {
    const x = at(a), y = at(b);
    if (x === y) return 0;
    if (x === null) return 1;
    if (y === null) return -1;
    return oldest ? x - y : y - x;
  });
}

/**
 * Review › Captures: the screenshot inbox, as the hand-off's Captures tab (README §3). The view is
 * the URL (memory #381): `?sort=oldest` (DASH-D1-018) and the filter chips (DASH-D1-022, model.ts
 * captureFilters), OR within a group and AND across groups, each chip counting every capture; newest
 * first and all captures are the defaults. An old `?filter=unassigned` link opens as the Unassigned
 * chip and the URL is rewritten once. The chips sit under the banner behind its Filters button,
 * open from the start when the URL sets any.
 */
export function CapturesScreen() {
  const toast = useToast();
  const { captures, error, refresh, remember } = useCaptures();
  const settings = usePoll<Settings>("/api/settings", SETTINGS_POLL_MS);
  const issuesPoll = usePoll<IssueList>("/api/issues", ISSUES_JOIN_POLL_MS);
  const issues = issuesPoll.data && Array.isArray(issuesPoll.data.issues) ? issuesPoll.data : null;
  const raw = useSearchParams();
  const legacy = mapLegacyFilter(raw);
  const query = legacy ?? raw;
  const mapped = legacy === null ? null : queryString(legacy);
  React.useEffect(() => {
    if (mapped !== null) navigate(window.location.pathname + mapped, { replace: true });
  }, [mapped]);
  const oldest = query.get("sort") === "oldest";
  const [editing, setEditing] = React.useState(false);
  const [filtering, setFiltering] = React.useState(() => FILTER_KEYS.some((k) => query.has(k)));
  const [deleting, setDeleting] = React.useState<{ capture: Capture; plan: CaptureDeletion } | null>(null);
  // Until the issues are known (the first answer, or after a failed or malformed one) no capture has a
  // project or a ticket status yet, so those two groups wait instead of filtering (issuesPending).
  const all = joinIssues(captures ?? [], issues?.issues ?? []);
  const pending = issuesPending(issuesPoll.data, issues, issuesPoll.error);
  const variables = captureFilters(all, issues && Array.isArray(issues.projects) ? issues.projects : [], new Date(), pending);
  const counts = Object.fromEntries(variables.map((v) => [v.key, valueCounts(all, v)]));
  const set = chosenCount(query, variables);
  const list = sortCaptures(applyFilters(all, variables, query), oldest);
  const issueList = issues?.issues ?? [];
  const issueProjects = issues && Array.isArray(issues.projects) ? issues.projects : [];
  const [replacing, setReplacing] = React.useState<{ capture: Capture; issue: Issue } | null>(null);
  // the captures whose attachment is being saved: their select is disabled until it answers (a ref as
  // well, as Save's guard: a second choice can come before the re-render)
  const savingRef = React.useRef(new Set<string>());
  const [saving, setSaving] = React.useState<readonly string[]>([]);
  const reread = () => {
    refresh();
    issuesPoll.refresh();
  };
  const busyWith = async (c: Capture, work: () => Promise<void>) => {
    if (savingRef.current.has(c.id)) return;
    savingRef.current.add(c.id);
    setSaving([...savingRef.current]);
    try {
      await work();
    } catch (err) {
      toast(keepOwnCase(err instanceof Error ? err.message : String(err)), "danger");
    } finally {
      savingRef.current.delete(c.id);
      setSaving([...savingRef.current]);
      reread();
    }
  };
  const issuePath = (id: string) => "/api/issues/" + encodeURIComponent(id);
  /**
   * The card's select (DASH-D1-009). The capture belongs to `heldBy`: its link, else an issue whose
   * write-up names it. Choosing another issue for a capture that belongs to one is refused at once, in
   * the server's words (R-D23), before any dialog. Otherwise an issue is attached through the Issues
   * API, so its write-up names the screenshot (R-D18), and the server sets the capture's link even when
   * the write-up names it already; the issue is read first, as the list may be 15 s old, and one with
   * another screenshot asks before it is replaced. A server refusal (409) toasts. Unassigned clears the screenshot and its pins
   * from the write-up of the issue that holds it; a link to an issue that is gone, or whose write-up
   * names another screenshot, is cleared on the capture alone. "+ New issue from this" opens the
   * new-issue form with the screenshot chosen.
   */
  const assign = (c: Capture, value: string) => {
    if (value === NEW_ISSUE.value) {
      navigate(newIssuePath(c.id));
      return;
    }
    const held = heldBy(c, issueList);
    if (value !== "" && held !== null && held !== value) {
      toast(heldMessage(held), "danger");
      return;
    }
    const link = (issue: string | null) => apiPatch<Capture>("/api/captures/" + encodeURIComponent(c.id), { issue });
    void busyWith(c, async () => {
      if (value === "") {
        let holder: Issue | null = null;
        if (held !== null) {
          try {
            holder = await apiGet<Issue>(issuePath(held));
          } catch (err) {
            if (!(err instanceof ApiError && err.status === 404)) throw err;
          }
        }
        if (holder !== null && holder.capture === c.id) await apiPatch<Issue>(issuePath(holder.id), { capture: null, pins: [] } satisfies IssuePatch);
        else if (c.issue) await link(null);
        return;
      }
      const target = await apiGet<Issue>(issuePath(value));
      if (target.capture && target.capture !== c.id) setReplacing({ capture: c, issue: target });
      else await apiPatch<Issue>(issuePath(value), { capture: c.id } satisfies IssuePatch);
    });
  };
  const replaced = () => {
    setReplacing(null);
    reread();
  };
  const askDelete = async (c: Capture) => {
    try {
      setDeleting({ capture: c, plan: await apiDelete<CaptureDeletion>("/api/captures/" + encodeURIComponent(c.id) + "?dry_run=1") });
    } catch (err) {
      toast(err instanceof Error ? err.message : String(err), "danger");
    }
  };
  const deleted = (c: Capture, done: CaptureDeletion) => {
    setDeleting(null);
    refresh();
    toast(done.original_kept === null ? c.name + " moved to the trash" : c.name + " moved to the trash · original kept: " + done.original_kept);
  };
  const duplicate = async (c: Capture) => {
    try {
      const got = await apiPost<Capture>("/api/captures/" + encodeURIComponent(c.id) + "/duplicate", undefined);
      remember(got.id);
      toast("Duplicated as " + got.name);
      refresh();
    } catch (err) {
      toast(err instanceof Error ? err.message : String(err), "danger");
    }
  };
  const saved = (s: Settings) => {
    setEditing(false);
    settings.refresh();
    toast("Watching " + s.watch_folder_display, "info");
  };
  return (
    <>
      <TopBar crumbs={["simplex_mind", "Captures"]} />
      <main style={{ flex: 1, overflow: "auto", padding: 20, display: "flex", flexDirection: "column", gap: 16 }}>
        <div data-testid="drop-banner" style={{ display: "flex", gap: 16, alignItems: "center", flexWrap: "wrap", border: "2px dashed var(--border-default)", padding: "14px 16px", background: "var(--surface-card)" }}>
          <Icon icon={ImagePlus} size={20} />
          <div style={{ flex: "1 1 240px" }}>
            <div style={{ fontWeight: 500 }}>{BANNER}</div>
            <div style={{ fontFamily: "var(--font-mono)", fontSize: 11.5, color: "var(--text-muted)", marginTop: 2 }}>{BANNER_SUB}</div>
          </div>
          <WatchBadge settings={settings.data} onOpen={() => setEditing(true)} />
          <Button size="sm" variant="secondary" icon={<Icon icon={ListFilter} size={14} />} aria-expanded={filtering} aria-label={"Filters" + (set ? " · " + set + " set" : "")}
            data-testid="captures-filter" title={filtering ? "Hide the filters" : "Filter the captures"}
            style={set ? { color: "var(--phosphor)" } : undefined} onClick={() => setFiltering((o) => !o)}>{"Filters" + (set ? " · " + set : "")}</Button>
          <div style={{ width: 150 }}><Select aria-label="Sort" value={oldest ? OLDEST_FIRST : NEWEST_FIRST} onChange={(e) => setQuery({ sort: e.target.value === OLDEST_FIRST ? "oldest" : null })} options={[NEWEST_FIRST, OLDEST_FIRST]} /></div>
        </div>
        <SettingsError text={settings.data?.settings_error} />
        {filtering && <FilterRow variables={variables} query={query} counts={counts} />}
        <ListState what="captures" data={captures} error={error} count={list.length}
          empty={all.length > 0 ? NONE_MATCH : "No captures yet"} />
        {list.length > 0 && (
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill,minmax(220px,1fr))", gap: 20 }}>
            {list.map((c) => <CaptureCard key={c.id} capture={c} pending={pending} choices={assignChoices(c, issueList, issueProjects)} busy={saving.includes(c.id)} onAssign={assign}
              onDelete={(cap) => void askDelete(cap)} onDuplicate={(cap) => void duplicate(cap)} />)}
          </div>
        )}
      </main>
      {editing && <WatchFolderDialog settings={settings.data} onClose={() => setEditing(false)} onSaved={saved} />}
      {replacing && <ReplaceDialog capture={replacing.capture} issue={replacing.issue} onClose={() => setReplacing(null)} onReplaced={replaced}
        oldName={(captures ?? []).find((x) => x.id === replacing.issue.capture)?.name ?? replacing.issue.capture ?? ""} />}
      {deleting && <DeleteCaptureDialog capture={deleting.capture} plan={deleting.plan} onClose={() => setDeleting(null)} onDeleted={deleted} />}
    </>
  );
}
