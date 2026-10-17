import * as React from "react";
import { Copy, ImagePlus, Trash2 } from "lucide-react";
import { ApiError, apiDelete, apiPatch, apiPost, apiPut, usePoll } from "../api";
import type { Capture, CaptureDeletion, Settings } from "../api/types";
import { Badge } from "../components/core/Badge";
import { Button } from "../components/core/Button";
import { Card } from "../components/core/Card";
import { IconButton } from "../components/core/IconButton";
import { Dialog } from "../components/feedback/Dialog";
import { Input } from "../components/forms/Input";
import { Select } from "../components/forms/Select";
import { Icon } from "../components/Icon";
import { setQuery, useSearchParams } from "../router";
import { ListState } from "../screens/states";
import { TopBar } from "../shell/TopBar";
import { keepOwnCase } from "../shell/productName";
import { useToast } from "../shell/toast";
import { useCaptures } from "./CapturesProvider";
import { useCaptureImage } from "./useCaptureImage";

/** The banner's line: Ctrl+V on this machine, where the hand-off's prototype says the Mac's ⌘V. */
export const BANNER = "Paste (Ctrl+V) or drop screenshots anywhere on this page";
export const BANNER_SUB = "New OS screenshots land here unassigned. Attach them to an issue or start a new one.";
export const UNASSIGNED = "Unassigned";
export const NEWEST_FIRST = "Newest first";
export const OLDEST_FIRST = "Oldest first";
/** The assign select's last option; P6 enables it. */
export const NEW_ISSUE = { value: "__new", label: "+ New issue from this" };
/** The delete dialog's title, its action, and the line before each path that goes to the system trash. */
export const DELETE_TITLE = "Delete capture";
export const DELETE_ACTION = "Move to trash";
export const MOVED_TO_TRASH = "Moved to the trash: ";
/** The settings read: the folder changes only from this screen, which reads it again after a save. */
const SETTINGS_POLL_MS = 60000;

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

function CaptureCard({ capture, onAssign, onDelete, onDuplicate }: {
  capture: Capture; onAssign: (c: Capture, issue: string | null) => void; onDelete: (c: Capture) => void; onDuplicate: (c: Capture) => void;
}) {
  // Only Unassigned can be chosen in this piece; an issue set through the API is shown as it is.
  const options = [{ value: "", label: UNASSIGNED }, ...(capture.issue ? [{ value: capture.issue, label: capture.issue }] : []), { ...NEW_ISSUE, disabled: true }];
  return (
    <Card padded={false} quiet={!capture.issue} data-testid="capture-card">
      <Shot capture={capture} />
      <div style={{ padding: "10px 12px", display: "flex", flexDirection: "column", gap: 8 }}>
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <span style={{ ...mono, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", flex: 1, minWidth: 0 }} title={capture.name}>{capture.name}</span>
          {!capture.issue && <Badge tone="accent">New</Badge>}
          <IconButton size="sm" variant="ghost" label={"Duplicate " + capture.name} onClick={() => onDuplicate(capture)}><Icon icon={Copy} size={14} /></IconButton>
          <IconButton size="sm" variant="ghost" label={"Delete " + capture.name} onClick={() => onDelete(capture)}><Icon icon={Trash2} size={14} /></IconButton>
        </div>
        <Select aria-label={"Assign " + capture.name} value={capture.issue ?? ""} options={options}
          onChange={(e) => { if (e.target.value !== NEW_ISSUE.value) onAssign(capture, e.target.value || null); }} />
      </div>
    </Card>
  );
}

/** The watched-folder badge's dialog: one text field and Save (PUT /api/settings). */
function WatchFolderDialog({ settings, onClose, onSaved }: { settings: Settings | null; onClose: () => void; onSaved: (s: Settings) => void }) {
  const [folder, setFolder] = React.useState(settings?.watch_folder ?? "");
  const [error, setError] = React.useState<string | null>(null);
  const [saving, setSaving] = React.useState(false);
  // A ref as well as the state: two Enter presses can both run before the re-render disables Save.
  const inFlight = React.useRef(false);
  const save = async () => {
    if (inFlight.current || !folder.trim()) return;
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
      <Button size="sm" disabled={saving || !folder.trim()} onClick={() => void save()}>Save</Button>
    </>}>
      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        <Input label="Folder" aria-label="Folder" value={folder} error={error === null ? undefined : keepOwnCase(error)} autoFocus
          hint="Only screenshots that land here after you save are imported."
          onChange={(e) => { setFolder(e.target.value); setError(null); }}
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
        {error !== null && <span role="alert" style={{ ...line, color: "var(--danger)" }}>{keepOwnCase(error)}</span>}
      </div>
    </Dialog>
  );
}

function WatchBadge({ settings, onOpen }: { settings: Settings | null; onOpen: () => void }) {
  const badge = settings === null ? <Badge tone="neutral" dot>Watching …</Badge>
    : settings.watch_folder_exists ? <Badge tone="ok" dot>Watching {keepOwnCase(settings.watch_folder_display)}</Badge>
    : <Badge tone="warn" dot>Folder missing · {keepOwnCase(settings.watch_folder_display)}</Badge>;
  return <button type="button" data-testid="watch-badge" title="Change the watched folder" onClick={onOpen} style={{ all: "unset", cursor: "pointer" }}>{badge}</button>;
}

/** Captures by `time` (UTC ISO 8601), newest first or oldest first; one with an unreadable time goes last. */
export function sortCaptures(list: readonly Capture[], oldest: boolean): Capture[] {
  const at = (c: Capture) => {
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
 * the URL (memory #381): `?filter=unassigned` and `?sort=oldest` (DASH-D1-018); newest first and all
 * captures are the defaults.
 */
export function CapturesScreen() {
  const toast = useToast();
  const { captures, error, refresh, remember } = useCaptures();
  const settings = usePoll<Settings>("/api/settings", SETTINGS_POLL_MS);
  const query = useSearchParams();
  const show = query.get("filter") === "unassigned" ? UNASSIGNED : "All";
  const oldest = query.get("sort") === "oldest";
  const [editing, setEditing] = React.useState(false);
  const [deleting, setDeleting] = React.useState<{ capture: Capture; plan: CaptureDeletion } | null>(null);
  const all = captures ?? [];
  const list = sortCaptures(show === UNASSIGNED ? all.filter((c) => !c.issue) : all, oldest);
  const assign = async (c: Capture, issue: string | null) => {
    try {
      await apiPatch<Capture>("/api/captures/" + encodeURIComponent(c.id), { issue });
      refresh();
    } catch (err) {
      toast(err instanceof Error ? err.message : String(err), "danger");
    }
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
          <div style={{ width: 150 }}><Select aria-label="Show" value={show} onChange={(e) => setQuery({ filter: e.target.value === UNASSIGNED ? "unassigned" : null })} options={["All", UNASSIGNED]} /></div>
          <div style={{ width: 150 }}><Select aria-label="Sort" value={oldest ? OLDEST_FIRST : NEWEST_FIRST} onChange={(e) => setQuery({ sort: e.target.value === OLDEST_FIRST ? "oldest" : null })} options={[NEWEST_FIRST, OLDEST_FIRST]} /></div>
        </div>
        <ListState what="captures" data={captures} error={error} count={list.length}
          empty={show === UNASSIGNED && all.length > 0 ? "No unassigned captures" : "No captures yet"} />
        {list.length > 0 && (
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill,minmax(220px,1fr))", gap: 20 }}>
            {list.map((c) => <CaptureCard key={c.id} capture={c} onAssign={(cap, issue) => void assign(cap, issue)}
              onDelete={(cap) => void askDelete(cap)} onDuplicate={(cap) => void duplicate(cap)} />)}
          </div>
        )}
      </main>
      {editing && <WatchFolderDialog settings={settings.data} onClose={() => setEditing(false)} onSaved={saved} />}
      {deleting && <DeleteCaptureDialog capture={deleting.capture} plan={deleting.plan} onClose={() => setDeleting(null)} onDeleted={deleted} />}
    </>
  );
}
