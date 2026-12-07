import * as React from "react";
import { ArchiveRestore, Brain, MessageSquareWarning, Pencil, Pin, PinOff, Trash2 } from "lucide-react";
import { ApiError, apiDelete, apiPatch, apiPost, usePoll } from "../api";
import type { MemoryType, Project } from "../api/types";
import { Badge } from "../components/core/Badge";
import { Button } from "../components/core/Button";
import { IconButton } from "../components/core/IconButton";
import { Dialog } from "../components/feedback/Dialog";
import { Input, RequiredMark } from "../components/forms/Input";
import { Select } from "../components/forms/Select";
import { Switch } from "../components/forms/Switch";
import { Icon } from "../components/Icon";
import { Tabs } from "../components/navigation/Tabs";
import { NEW_ID } from "../issues/IssuesScreen";
import { emptyDraft, FROM_NOTE_KEY, type IssueDraft, noteDraft, readIssueDraft, writeIssueDraft } from "../issues/model";
import { closeItem, navigate, openItem, queryString, setQuery, useScrollMemory, useSearchParams } from "../router";
import { applyFilters, chosenValues, FilterRow, useOnClearAll } from "../screens/filters";
import { MEMORY_TYPES, SEARCH_DEBOUNCE_MS } from "../screens/MemoryScreen";
import { YOU_SCOPE } from "../screens/memoryModel";
import { SortControls } from "../screens/sort";
import { ListState } from "../screens/states";
import { TopBar } from "../shell/TopBar";
import { kitMono } from "../shell/kit";
import { keepOwnCase, keepProductName } from "../shell/productName";
import { localTime } from "../shell/time";
import { useToast } from "../shell/toast";
import {
  baseOf, BRAIN_PROJECT, DELETED_SORTS, DELETED_VIEW, matches, type Note, type NoteList, NOTE_SORTS, NOTES_POLL_MS, PIN_FIRST_KEY,
  pinFirst, PINNED_FILTER, PROMOTED_FILTER, promotedHref, promotedLabel, projectFilter, type SavedToMemory, sortNotes, TEXT_MAX, textLength,
} from "./model";

/** An editor kept open for a note that left the list shown: filtered out (`hidden`), or no longer among the live notes (`gone`). */
type Held = "hidden" | "gone";

const monoSmall: React.CSSProperties = { fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)" };
const textArea: React.CSSProperties = {
  width: "100%", boxSizing: "border-box", minHeight: 80, resize: "vertical", padding: "12px 14px", background: "transparent", border: 0, outline: "none",
  fontFamily: "var(--font-mono)", fontSize: 13.5, lineHeight: 1.5, color: "var(--text-body)",
};
/** This machine is not a Mac: the save keys are Ctrl+Enter (Cmd+Enter is taken too). */
export const SAVE_KEYS = "Ctrl+Enter to save";
export const DELETED_LINE = "Deleted notes are kept: open Deleted to restore one.";
export const IMPORTANCE_DEFAULT = 5;
export const CHANGED_ELSEWHERE_LINE = "This note was changed elsewhere since you opened it, so Save was refused. Your text is still here; its newer text is below. Load the newer text to edit and save that (copy yours first to keep it).";
/** Why an open editor stays on screen although its note left the list (finding 3 of the review). */
export const HELD_HIDDEN_LINE = "Kept open while you edit: this note no longer matches the filters, and it leaves the list once you close it.";
export const HELD_GONE_LINE = "This note was deleted elsewhere. Your text is kept here until you close the editor: copy it first. Restore the note from Deleted to edit it again.";
export const REPLACE_DRAFT_LINE = "You have an unsaved new issue. Make issue replaces it with this note, and the unsaved one is lost.";
/** Under a note's text when Save is pressed with none (R-D45, as New issue's R-D42). */
export const NOTE_REQUIRED = "Required: write the note";
/** Under the composer's project select when Save note finds no project: none to choose, or the list not read yet. */
export const PROJECT_REQUIRED = "Required: choose a project";
export const PROJECTS_WAITING = "Waiting for the project list";
/** The brain's tag bug (SIMP-D1-104): write_to_memory tags the entry with its own checkout's project, not the note's. */
export function brainTagLine(active: string): string {
  return "The brain also tags it project:" + active + ", its own branch's project, not the note's (SIMP-D1-104).";
}

/** Whether the stored new-issue draft holds anything the user wrote or chose, past its project. */
export function draftHasContent(draft: IssueDraft | null): boolean {
  if (!draft) return false;
  const empty = emptyDraft(draft.project);
  return [draft.title, draft.area, draft.expected, draft.actual].some((t) => t.trim() !== "")
    || draft.repro.length > 0 || draft.pins.length > 0 || draft.docs.length > 0 || draft.capture !== null || draft.severity !== empty.severity;
}

function saveKeys(e: React.KeyboardEvent): boolean {
  return e.key === "Enter" && (e.ctrlKey || e.metaKey);
}

function message(err: unknown): string {
  return err instanceof Error ? err.message : String(err);
}

/** The star over a note's text, which Save needs; the line under it when Save found none. */
function NoteLabel() {
  return <span style={{ ...kitMono, padding: "10px 14px 0" }}>Note<RequiredMark /></span>;
}
function NoteRequired({ shown }: { shown: boolean }) {
  return shown ? <span data-testid="note-required" className="spx-field__hint spx-field__hint--error" style={{ display: "block", padding: "0 14px 8px" }}>{NOTE_REQUIRED}</span> : null;
}

/** A link inside the app: the href for a new tab, a history step on a plain click. */
function AppLink({ to, label, children }: { to: string; label: string; children: React.ReactNode }) {
  return <a href={to} aria-label={label} onClick={(e) => { e.preventDefault(); navigate(to); }} style={{ all: "unset", cursor: "pointer", display: "inline-flex" }}>{children}</a>;
}

/**
 * The composer: a mono textarea on the sunken well, Ctrl+Enter or Save note. With no one project chosen it asks which.
 * The text and the project select are starred (R-D45): Save with either missing sends nothing, says
 * NOTE_REQUIRED or PROJECT_REQUIRED under each (PROJECTS_WAITING while `projects` is null, the list not
 * read yet) and moves focus to the first.
 */
function Composer({ project, projects, onSave }: { project: string | null; projects: readonly string[] | null; onSave: (project: string, text: string) => Promise<boolean> }) {
  const [draft, setDraft] = React.useState("");
  const [picked, setPicked] = React.useState(BRAIN_PROJECT);
  const [busy, setBusy] = React.useState(false);
  const [asked, setAsked] = React.useState(false);
  const [askedProject, setAskedProject] = React.useState(false);
  const root = React.useRef<HTMLDivElement>(null);
  const box = React.useRef<HTMLTextAreaElement>(null);
  const list = projects ?? [];
  const target = project ?? (list.includes(picked) ? picked : list[0] ?? "");
  const tooLong = textLength(draft) > TEXT_MAX;
  const ready = !tooLong && !busy;
  React.useEffect(() => { if (target !== "") setAskedProject(false); }, [target]);
  const save = async () => {
    if (!ready) return;
    const noText = draft.trim() === "";
    if (noText || target === "") {
      setAsked(noText);
      setAskedProject(target === "");
      if (noText) box.current?.focus();
      else root.current?.querySelector<HTMLSelectElement>('select[aria-label="Note project"]')?.focus();
      return;
    }
    setBusy(true);
    try {
      if (await onSave(target, draft)) setDraft("");
    } finally {
      setBusy(false);
    }
  };
  return (
    <div ref={root} data-testid="composer" style={{ display: "flex", flexDirection: "column", border: "2px solid var(--border-default)", background: "var(--surface-sunken)" }}>
      <NoteLabel />
      <textarea ref={box} aria-label="New note" aria-required value={draft} disabled={busy}
        onChange={(e) => { setDraft(e.target.value); if (e.target.value.trim() !== "") setAsked(false); }}
        onKeyDown={(e) => { if (saveKeys(e)) { e.preventDefault(); void save(); } }}
        placeholder={"Jot something about " + (target || "a project") + "…"} style={textArea} />
      <NoteRequired shown={asked} />
      <div style={{ display: "flex", alignItems: "center", gap: 10, padding: "8px 10px", borderTop: "1px solid var(--border-soft)", flexWrap: "wrap" }}>
        <span style={{ ...kitMono, color: tooLong ? "var(--danger)" : "var(--text-faint)" }}>{tooLong ? "Over " + TEXT_MAX + " characters" : SAVE_KEYS}</span>
        {project === null && (
          <div style={{ width: 200, marginLeft: "auto" }}>
            <Select compact label="Project" required aria-label="Note project" value={target} onChange={(e) => setPicked(e.target.value)} options={list.map((p) => ({ value: p, label: p }))}
              error={askedProject ? (projects === null ? PROJECTS_WAITING : PROJECT_REQUIRED) : undefined} />
          </div>
        )}
        <span style={{ marginLeft: project === null ? 0 : "auto" }}><Button size="sm" disabled={!ready} onClick={() => void save()}>Save note</Button></span>
      </div>
    </div>
  );
}

/** What an edit's save came to: saved, refused (the toast said why), or refused because another tab saved a newer text first. */
type EditSave = { saved: true } | { saved: false; newer?: Note };

/**
 * A note open for editing (`?id=`): its text in the composer's well, Ctrl+Enter or Save, Escape or Cancel.
 * The save sends the base it opened with (baseOf); when the note was changed elsewhere since, the server
 * answers 409 with the newer note: the user's text stays, the newer one is shown, and Save waits until
 * the user loads it. `held` is set while the note is no longer in the list shown (see NotesScreen).
 */
function NoteEditor({ note, held, onSave, onCancel }: { note: Note; held: Held | null; onSave: (text: string, base: string) => Promise<EditSave>; onCancel: () => void }) {
  const [text, setText] = React.useState(note.text);
  const [base, setBase] = React.useState(() => baseOf(note));
  const [newer, setNewer] = React.useState<Note | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [asked, setAsked] = React.useState(false);
  const box = React.useRef<HTMLTextAreaElement>(null);
  const tooLong = textLength(text) > TEXT_MAX;
  const ready = !tooLong && !busy && newer === null && held !== "gone";
  const save = async () => {
    if (!ready) return;
    if (text.trim() === "") {
      setAsked(true);
      box.current?.focus();
      return;
    }
    setBusy(true);
    try {
      const got = await onSave(text, base);
      if (!got.saved && got.newer) setNewer(got.newer);
    } finally {
      setBusy(false);
    }
  };
  const loadNewer = () => {
    if (!newer) return;
    setText(newer.text);
    setBase(baseOf(newer));
    setNewer(null);
  };
  return (
    <div style={{ display: "flex", flexDirection: "column", border: "2px solid var(--border-default)", background: "var(--surface-sunken)" }}>
      {held && <div data-testid="editor-held" style={{ ...monoSmall, padding: "8px 14px 0", overflowWrap: "anywhere" }}>{held === "gone" ? HELD_GONE_LINE : HELD_HIDDEN_LINE}</div>}
      {newer && (
        <div role="alert" data-testid="editor-changed" style={{ display: "flex", flexDirection: "column", gap: 6, margin: "10px 14px 0", border: "1px solid var(--danger)", padding: "8px 10px" }}>
          <span style={{ fontSize: 12.5, color: "var(--danger)", overflowWrap: "anywhere" }}>{CHANGED_ELSEWHERE_LINE}</span>
          <div data-testid="editor-newer-text" style={{ ...monoSmall, whiteSpace: "pre-wrap", overflowWrap: "anywhere", maxHeight: 120, overflow: "auto" }}>{newer.text}</div>
          <span><Button size="sm" variant="secondary" onClick={loadNewer}>Load the newer text</Button></span>
        </div>
      )}
      <NoteLabel />
      <textarea ref={box} aria-label="Edit note" aria-required autoFocus value={text} disabled={busy} style={textArea}
        onChange={(e) => { setText(e.target.value); if (e.target.value.trim() !== "") setAsked(false); }}
        onKeyDown={(e) => {
          if (saveKeys(e)) { e.preventDefault(); void save(); }
          else if (e.key === "Escape") { e.preventDefault(); onCancel(); }
        }} />
      <NoteRequired shown={asked} />
      <div style={{ display: "flex", alignItems: "center", gap: 10, padding: "8px 10px", borderTop: "1px solid var(--border-soft)" }}>
        <span style={{ ...kitMono, color: tooLong ? "var(--danger)" : "var(--text-faint)" }}>{tooLong ? "Over " + TEXT_MAX + " characters" : SAVE_KEYS + " · Escape to cancel"}</span>
        <span style={{ marginLeft: "auto", display: "flex", gap: 8 }}>
          <Button size="sm" variant="ghost" disabled={busy} onClick={onCancel}>Cancel</Button>
          <Button size="sm" disabled={!ready} onClick={() => void save()}>Save</Button>
        </span>
      </div>
    </div>
  );
}

interface CardActions {
  edit: (note: Note) => void;
  saveText: (note: Note, text: string, base: string) => Promise<EditSave>;
  cancelEdit: () => void;
  pin: (note: Note) => void;
  remove: (note: Note) => void;
  restore: (note: Note) => void;
  makeIssue: (note: Note) => void;
  toMemory: (note: Note) => void;
}

function CardHead({ note, showProject, children }: { note: Note; showProject: boolean; children?: React.ReactNode }) {
  return (
    <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
      <span data-testid="note-time" style={monoSmall}>{localTime(note.time)}</span>
      {note.edited && <span data-testid="note-edited" style={monoSmall}>{"edited " + localTime(note.edited)}</span>}
      {note.deleted !== undefined && <span data-testid="note-deleted" style={monoSmall}>{"deleted " + localTime(note.deleted ?? null)}</span>}
      {showProject && <Badge>{keepProductName(note.project)}</Badge>}
      {note.pinned && <Badge tone="accent">Pinned</Badge>}
      {note.promoted && (
        <AppLink to={promotedHref(note.promoted)} label={"Open " + promotedLabel(note.promoted)}>
          <Badge tone="ok" dot data-testid="promoted-badge">{"→ " + promotedLabel(note.promoted)}</Badge>
        </AppLink>
      )}
      {children && <span style={{ marginLeft: "auto", display: "flex", gap: 4 }}>{children}</span>}
    </div>
  );
}

function NoteCard({ note, editing, held, showProject, act }: { note: Note; editing: boolean; held: Held | null; showProject: boolean; act: CardActions }) {
  const promotedTitle = note.promoted ? "Already promoted to " + promotedLabel(note.promoted) + ": a note becomes one issue or one memory" : undefined;
  return (
    <div data-testid={"note-" + note.id} data-pinned={note.pinned ? "" : undefined}
      style={{ border: "2px solid " + (note.pinned ? "var(--phosphor)" : "var(--border-hair)"), padding: "12px 14px", display: "flex", flexDirection: "column", gap: 10 }}>
      <CardHead note={note} showProject={showProject}>
        <IconButton size="sm" variant="ghost" label="Edit" disabled={editing} onClick={() => act.edit(note)}><Icon icon={Pencil} size={14} /></IconButton>
        <IconButton size="sm" variant="ghost" label={note.pinned ? "Unpin" : "Pin"} onClick={() => act.pin(note)} style={{ color: note.pinned ? "var(--phosphor)" : undefined }}>
          <Icon icon={note.pinned ? PinOff : Pin} size={14} />
        </IconButton>
        <IconButton size="sm" variant="ghost" label="Delete" onClick={() => act.remove(note)}><Icon icon={Trash2} size={14} /></IconButton>
      </CardHead>
      {editing
        ? <NoteEditor note={note} held={held} onSave={(text, base) => act.saveText(note, text, base)} onCancel={act.cancelEdit} />
        : <div data-testid="note-text" style={{ fontSize: 13.5, textWrap: "pretty", whiteSpace: "pre-wrap", overflowWrap: "anywhere", color: "var(--text-body)" }}>{note.text}</div>}
      <div style={{ display: "flex", gap: 8 }}>
        <Button size="sm" variant="secondary" icon={<Icon icon={MessageSquareWarning} />} disabled={note.promoted !== null} title={promotedTitle} onClick={() => act.makeIssue(note)}>Make issue</Button>
        <Button size="sm" variant="ghost" icon={<Icon icon={Brain} />} disabled={note.promoted !== null} title={promotedTitle} onClick={() => act.toMemory(note)}>Save to memory</Button>
      </div>
    </div>
  );
}

function DeletedCard({ note, showProject, act }: { note: Note; showProject: boolean; act: CardActions }) {
  return (
    <div data-testid={"note-" + note.id} style={{ border: "2px solid var(--border-hair)", padding: "12px 14px", display: "flex", flexDirection: "column", gap: 10 }}>
      <CardHead note={note} showProject={showProject} />
      <div data-testid="note-text" style={{ fontSize: 13.5, whiteSpace: "pre-wrap", overflowWrap: "anywhere", color: "var(--text-muted)" }}>{note.text}</div>
      <div><Button size="sm" variant="secondary" icon={<Icon icon={ArchiveRestore} />} onClick={() => act.restore(note)}>Restore</Button></div>
    </div>
  );
}

/**
 * Save to memory: the brain's type, an importance and the scope: the note's project (simplex_mind's own
 * under simplex_mind, the default) or you, the user's own rules, seen from every scope (the two the server
 * takes, routes/notes.py). A refusal (a near-duplicate) stays in the dialog with the memories it names.
 */
function MemoryDialog({ note, activeProject, onClose, onSaved }: { note: Note | null; activeProject: string | null; onClose: () => void; onSaved: (saved: SavedToMemory) => void }) {
  const [type, setType] = React.useState<MemoryType>("fact");
  const [importance, setImportance] = React.useState(IMPORTANCE_DEFAULT);
  const [busy, setBusy] = React.useState(false);
  const [refusal, setRefusal] = React.useState<{ text: string; ids: string[] } | null>(null);
  const [chosenScope, setScope] = React.useState<string | null>(null);
  React.useEffect(() => {
    if (note) {
      setType("fact");
      setImportance(IMPORTANCE_DEFAULT);
      setRefusal(null);
      setScope(null);
    }
  }, [note]);
  if (!note) return null;
  const scope = chosenScope ?? note.project;
  const save = async () => {
    setBusy(true);
    setRefusal(null);
    try {
      onSaved(await apiPost<SavedToMemory>("/api/notes/" + encodeURIComponent(note.id) + "/memory", { type, importance, scope }));
    } catch (err) {
      const ids = err instanceof ApiError && Array.isArray(err.body?.ids) ? (err.body.ids as unknown[]).filter((i): i is string => typeof i === "string") : [];
      setRefusal({ text: message(err), ids });
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog open title="Save note to memory" onClose={busy ? undefined : onClose} width="min(520px, 92vw)"
      footer={<><Button size="sm" variant="ghost" disabled={busy} onClick={onClose}>Cancel</Button><Button size="sm" disabled={busy} onClick={() => void save()}>Save to memory</Button></>}>
      <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <div style={{ fontSize: 13, color: "var(--text-body)", whiteSpace: "pre-wrap", overflowWrap: "anywhere", maxHeight: 160, overflow: "auto" }}>{note.text}</div>
        <div style={{ display: "flex", gap: 12 }}>
          <div style={{ width: 180 }}><Select label="Type" aria-label="Type" value={type} disabled={busy} onChange={(e) => setType(e.target.value as MemoryType)} options={[...MEMORY_TYPES]} /></div>
          <div style={{ width: 120 }}>
            <Select label="Importance" aria-label="Importance" value={String(importance)} disabled={busy} onChange={(e) => setImportance(Number(e.target.value))}
              options={Array.from({ length: 10 }, (_, i) => String(i + 1))} />
          </div>
        </div>
        <div data-testid="memory-scope" style={{ width: 220 }}>
          <Select label="Scope" aria-label="Scope" value={scope} disabled={busy} onChange={(e) => setScope(e.target.value)} options={[note.project, YOU_SCOPE]} />
        </div>
        {activeProject !== null && activeProject !== note.project && (
          <span data-testid="memory-tag-note" style={{ ...monoSmall, overflowWrap: "anywhere" }}>{brainTagLine(activeProject)}</span>
        )}
        {refusal && (
          <div role="alert" data-testid="memory-refusal" style={{ display: "flex", flexDirection: "column", gap: 6, border: "1px solid var(--danger)", padding: "8px 10px" }}>
            <span style={{ fontSize: 12.5, color: "var(--danger)", overflowWrap: "anywhere" }}>{refusal.text}</span>
            {refusal.ids.length > 0 && (
              <span style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
                <span style={kitMono}>Already on file</span>
                {refusal.ids.map((id) => (
                  <AppLink key={id} to={"/memory?id=" + encodeURIComponent(id)} label={"Open memory " + id}><Badge tone="danger">{id}</Badge></AppLink>
                ))}
              </span>
            )}
          </div>
        )}
      </div>
    </Dialog>
  );
}

/**
 * Workspace › Notes (README §10, DASH-D1-029): a scratchpad per project, kept in the dashboard's own
 * data/notes/. The view is the URL (memory #381): `?project=` (the project list and the Project chips,
 * several at once), `pinned=`, `promoted=`, `q=`, `sort=`, `dir=`, `pinfirst=0`, `view=deleted`, and
 * `id=` for the note open for editing (a history step; Back, Escape or Cancel closes it, R-D17).
 * Delete is soft: the note moves to Deleted, the toast offers Undo, and Restore brings it back later.
 */
export function NotesScreen() {
  const query = useSearchParams();
  const deletedView = query.get("view") === DELETED_VIEW;
  const q = query.get("q") ?? "";
  const editing = query.get("id");
  const toast = useToast();
  const poll = usePoll<NoteList>(deletedView ? "/api/notes?deleted=1" : "/api/notes", NOTES_POLL_MS);
  const { refresh } = poll;
  const registered = usePoll<Project[]>("/api/projects").data;
  const [text, setText] = React.useState(q);
  useOnClearAll("q", () => setText(""));   // Clear all wins over a search still waiting in its debounce
  const [memoryFor, setMemoryFor] = React.useState<Note | null>(null);
  const [replaceFor, setReplaceFor] = React.useState<Note | null>(null);

  // the search box: typed text reaches the URL after a pause, as Memory's does
  React.useEffect(() => { setText((t) => (t.trim() === q ? t : q)); }, [q]);
  React.useEffect(() => {
    if (text.trim() === q) return undefined;
    const timer = setTimeout(() => setQuery({ q: text.trim() }), SEARCH_DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [text, q]);

  const all = React.useMemo(() => (poll.data && Array.isArray(poll.data.notes) ? poll.data.notes : []), [poll.data]);
  const urlProjects = (query.get("project") ?? "").split(",").map((p) => p.trim()).filter(Boolean);
  const names = [...new Set([...(Array.isArray(registered) ? registered.map((p) => p.name) : []), ...all.map((n) => n.project), ...urlProjects])];
  const projectVar = projectFilter(names);
  const variables = [projectVar, PINNED_FILTER, PROMOTED_FILTER];
  const chosen = chosenValues(query, projectVar);
  const single = chosen.length === 1 ? chosen[0] as string : null;
  const shown = sortNotes(applyFilters(all.filter((n) => matches(n, q)), variables, query), query, deletedView);
  // An open editor never vanishes with its unsaved text: when its note leaves the list shown (another tab
  // promoted it under a "Not promoted" chip, or deleted it), the card stays, in its sort place, saying why.
  const editingLive = editing && !deletedView ? all.find((n) => n.id === editing) ?? null : null;
  const lastEditing = React.useRef<Note | null>(null);
  React.useEffect(() => { if (editingLive) lastEditing.current = editingLive; }, [editingLive]);
  const kept = editingLive ?? (editing && !deletedView && lastEditing.current?.id === editing ? lastEditing.current : null);
  const held: Held | null = kept === null || shown.some((n) => n.id === kept.id) ? null : editingLive ? "hidden" : "gone";
  const listed = held && kept ? sortNotes([...shown, kept], query, false) : shown;
  const counts: Record<string, number> = {};
  for (const n of all) counts[n.project] = (counts[n.project] ?? 0) + 1;
  const composeTo = Array.isArray(registered) ? registered.map((p) => p.name) : null;
  const listRef = useScrollMemory<HTMLDivElement>("notes", poll.data !== null);

  const fail = (err: unknown) => toast(keepOwnCase(message(err)), "danger");
  const create = async (project: string, body: string): Promise<boolean> => {
    try {
      await apiPost<Note>("/api/notes", { project, text: body });
      return true;
    } catch (err) {
      fail(err);
      return false;
    } finally {
      refresh();
    }
  };
  const restore = async (note: Note) => {
    try {
      await apiPost<Note>("/api/notes/" + encodeURIComponent(note.id) + "/restore", {});
      toast("Note restored");
    } catch (err) {
      fail(err);
    } finally {
      refresh();
    }
  };
  const act: CardActions = {
    edit: (note) => openItem("id", note.id),
    cancelEdit: () => closeItem("id"),
    saveText: async (note, body, base) => {
      try {
        await apiPatch<Note>("/api/notes/" + encodeURIComponent(note.id), { text: body, base });
        closeItem("id");
        return { saved: true };
      } catch (err) {
        // changed elsewhere: the 409 carries the newer note, which the editor shows and offers to load
        const newer = err instanceof ApiError && err.status === 409 ? err.body?.note : undefined;
        if (newer && typeof newer === "object" && typeof (newer as Note).text === "string") return { saved: false, newer: newer as Note };
        fail(err);
        return { saved: false };
      } finally {
        refresh();
      }
    },
    pin: (note) => {
      apiPatch<Note>("/api/notes/" + encodeURIComponent(note.id), { pinned: !note.pinned }).catch(fail).finally(refresh);
    },
    remove: (note) => {
      apiDelete<Note>("/api/notes/" + encodeURIComponent(note.id)).then(
        () => {
          // deleted here: Forward to it later brings no editor back (only one deleted elsewhere is held)
          if (lastEditing.current?.id === note.id) lastEditing.current = null;
          if (editing === note.id) closeItem("id");
          toast(DELETED_LINE, "ok", { label: "Undo", onAction: () => void restore(note) });
        },
        fail,
      ).finally(refresh);
    },
    restore: (note) => void restore(note),
    // an unsaved new issue is never replaced without asking (the coordinator's ruling on F2)
    makeIssue: (note) => {
      if (draftHasContent(readIssueDraft())) setReplaceFor(note);
      else openIssueFrom(note);
    },
    toMemory: (note) => setMemoryFor(note),
  };
  function openIssueFrom(note: Note) {
    writeIssueDraft(noteDraft(note));
    navigate("/review/issues" + queryString(new URLSearchParams({ id: NEW_ID, [FROM_NOTE_KEY]: note.id })));
  }
  const activeProject = Array.isArray(registered) ? registered.find((p) => p.active)?.name ?? null : null;
  const onSavedToMemory = (saved: SavedToMemory) => {
    setMemoryFor(null);
    toast("Saved to memory as " + saved.memory_id);
    if (saved.warning) toast(keepOwnCase(saved.warning), "warn");
    refresh();
  };

  const sorts = deletedView ? DELETED_SORTS : NOTE_SORTS;
  const showProject = single === null;
  const projectItem = (value: string | null, label: string, count: number) => {
    const on = value === null ? chosen.length === 0 : single === value;
    return (
      <button key={value ?? "*"} type="button" data-testid={"notes-project-" + (value ?? "all")} aria-current={on ? "true" : undefined} data-focus="inset"
        onClick={() => setQuery({ project: value })}
        style={{ all: "unset", boxSizing: "border-box", width: "100%", display: "flex", alignItems: "center", padding: "8px 16px", cursor: "pointer", fontSize: 13,
          borderLeft: "3px solid " + (on ? "var(--accent)" : "transparent"), background: on ? "var(--surface-hover)" : "transparent", color: on ? "var(--text-bright)" : "var(--text-body)" }}>
        <span style={{ flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{label}</span>
        <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)" }}>{count}</span>
      </button>
    );
  };
  return (
    <>
      <TopBar crumbs={["simplex_mind", "Notes", ...(single ? [single] : []), ...(deletedView ? ["Deleted"] : [])]} />
      <div style={{ flex: 1, minHeight: 0, display: "grid", gridTemplateColumns: "220px minmax(0,1fr)" }}>
        <div data-testid="notes-projects" style={{ borderRight: "1px solid var(--border-soft)", overflow: "auto", paddingTop: 8 }}>
          <div style={{ ...kitMono, padding: "8px 16px" }}>Projects</div>
          {projectItem(null, "All projects", all.length)}
          {names.map((p) => projectItem(p, p, counts[p] ?? 0))}
        </div>
        <div ref={listRef} data-testid="notes-list" style={{ overflow: "auto" }}>
          <main style={{ padding: 20, display: "flex", flexDirection: "column", gap: 14, maxWidth: 820 }}>
            <Tabs value={deletedView ? DELETED_VIEW : "notes"} onChange={(v) => setQuery({ view: v === DELETED_VIEW ? DELETED_VIEW : null, id: null })} tabs={[
              { value: "notes", label: "Notes" },
              { value: DELETED_VIEW, label: "Deleted" },
            ]} />
            <div style={{ display: "flex", gap: 14, alignItems: "flex-end", flexWrap: "wrap" }}>
              <div style={{ width: 240 }}><Input label="Search" aria-label="Search" placeholder="words in a note" value={text} onChange={(e) => setText(e.target.value)} /></div>
              <SortControls options={sorts} query={query} />
              {!deletedView && (
                <div style={{ paddingBottom: 6 }}>
                  <Switch label="Pinned first" checked={pinFirst(query, false)} onChange={(e) => setQuery({ [PIN_FIRST_KEY]: e.target.checked ? null : "0" })} />
                </div>
              )}
            </div>
            <FilterRow variables={variables} query={query} clearKeys={["q"]} />
            {!deletedView && <Composer project={single} projects={composeTo} onSave={create} />}
            {deletedView && <span style={{ ...kitMono, color: "var(--text-faint)" }}>Deleted notes are kept here; Restore puts one back.</span>}
            <span style={kitMono}>{shown.length + (deletedView ? " deleted" : "") + (shown.length === 1 ? " note" : " notes") + (shown.length !== all.length ? " of " + all.length : "")}</span>
            <ListState what="notes" data={poll.data} error={poll.error} count={listed.length}
              empty={(deletedView ? "No deleted notes" : "No notes") + (single ? " for " + single : "") + (all.length > 0 ? " match" : " yet")} />
            {listed.map((n) => (deletedView
              ? <DeletedCard key={n.id} note={n} showProject={showProject} act={act} />
              : <NoteCard key={n.id} note={n} editing={editing === n.id} held={n.id === kept?.id ? held : null} showProject={showProject} act={act} />))}
          </main>
        </div>
      </div>
      <MemoryDialog note={memoryFor} activeProject={activeProject} onClose={() => setMemoryFor(null)} onSaved={onSavedToMemory} />
      <Dialog open={replaceFor !== null} title="Replace the unsaved new issue?" onClose={() => setReplaceFor(null)}
        footer={<>
          <Button size="sm" variant="ghost" onClick={() => setReplaceFor(null)}>Cancel</Button>
          <Button size="sm" variant="danger" onClick={() => { const n = replaceFor; setReplaceFor(null); if (n) openIssueFrom(n); }}>Replace the draft</Button>
        </>}>
        <span data-testid="replace-draft-line">{REPLACE_DRAFT_LINE}</span>
      </Dialog>
    </>
  );
}
