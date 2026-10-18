import * as React from "react";
import { BookmarkPlus, Pencil, Save, Trash2 } from "lucide-react";
import { ApiError, apiDelete, apiGet, apiPatch, apiPost } from "../api";
import type { BoardProfile, BoardProfileList } from "../api/types";
import { Button } from "../components/core/Button";
import { Dialog } from "../components/feedback/Dialog";
import { Checkbox } from "../components/forms/Checkbox";
import { Input } from "../components/forms/Input";
import { Select } from "../components/forms/Select";
import { Icon } from "../components/Icon";
import { queryString, setQuery } from "../router";
import { keepOwnCase } from "../shell/productName";
import { useToast } from "../shell/toast";

/**
 * Board filter profiles (DASH-D1-065, rulings R-D49 and R-D50): saved, named Board views, like Jira's
 * saved filters, kept by the server in data/board-profiles.json (server/routes/board_profiles.py). A
 * profile holds the Board's own filter and sort keys (`keys`, BoardScreen PROFILE_KEYS) and, when the
 * user chose so, the project. The chosen profile is in the address as `?profile=<id>`: view state, so a
 * reload and Back keep it. No profile is ever chosen by matching keys.
 */

/** The address key of the chosen profile. Not a filter: Clear all keeps it. */
export const PROFILE_KEY = "profile";
/** The server's limit on a profile's name (board_profiles.NAME_MAX). */
export const PROFILE_NAME_MAX = 60;
/** Under the Name field when Save is pressed with it empty (R-D45, as New issue's R-D42). */
export const NAME_REQUIRED = "Required: write a name";
export const SAVE_PROJECT = "Save the project with it";
export const NO_PROFILE = "No profile";
/** After the chosen profile's name while the Board differs from what it saved. */
export const CHANGED = " · changed";
/** Before the reason, under the menu, while the list cannot be read (kept until a read succeeds). */
export const LOAD_FAILED = "The profiles could not be read: ";
const PATH = "/api/board-profiles";

const message = (err: unknown): string => (err instanceof ApiError || err instanceof Error ? err.message : String(err));
const byName = (list: readonly BoardProfile[]): BoardProfile[] =>
  [...list].sort((a, b) => a.name.toLowerCase().localeCompare(b.name.toLowerCase()) || a.id.localeCompare(b.id));
/** The address as it is at the click, not at the render: the URL is the state. */
const current = (): URLSearchParams => new URLSearchParams(window.location.search);

/** The query a profile saves: every one of `keys` that holds a value in `query`, in `keys`' order. */
export function profileQuery(query: URLSearchParams, keys: readonly string[]): string {
  const out = new URLSearchParams();
  for (const k of keys) {
    const v = query.get(k);
    if (v) out.set(k, v);
  }
  return queryString(out).replace(/^\?/, "");
}

/** The profile's saved value of each of `keys` (a key it does not hold, or holds empty, is left out). */
function savedValues(profile: BoardProfile, keys: readonly string[]): Map<string, string> {
  const saved = new URLSearchParams(profile.query);
  const out = new Map<string, string>();
  for (const k of keys) {
    const v = saved.get(k);
    if (v) out.set(k, v);
  }
  return out;
}

/** Whether the Board differs from what the profile saved: one of `keys`, or the project when it saved one. */
export function profileChanged(profile: BoardProfile, query: URLSearchParams, keys: readonly string[], project: string): boolean {
  if (profile.project !== null && profile.project !== project) return true;
  const saved = savedValues(profile, keys);
  return keys.some((k) => (query.get(k) ?? "") !== (saved.get(k) ?? ""));
}

/** The query values of a switch of the Board's project (BoardScreen projectSwitch: the open ticket closes with it). */
export type ProjectSwitch = (project: string) => Record<string, string | null>;

/**
 * Choose a profile: one setQuery (one history replace) sets each of `keys` to its saved value, clears the
 * ones it does not hold and sets `profile`. A saved project other than the Board's is a project switch
 * (`switchProject`, the Project select's own: the open ticket closes, R-D50); with the same project or none
 * saved, the project and the open ticket (`ticket`) stay. The panel's own keys are left as they are.
 */
export function applyProfile(profile: BoardProfile, keys: readonly string[], switchProject: ProjectSwitch): void {
  const saved = savedValues(profile, keys);
  const project = current().get("project") ?? "";
  setQuery({
    ...Object.fromEntries(keys.map((k) => [k, saved.get(k) ?? null])),
    [PROFILE_KEY]: profile.id,
    ...(profile.project !== null && profile.project !== project ? switchProject(profile.project) : {}),
  });
}

/**
 * The listed profiles with this page's own writes laid over them (`writes`: each written profile by id,
 * null for one deleted): the writes a list read has not seen yet. A write that answers while a read is out
 * (a Save while the list loads) is newer than the read's answer, which would otherwise lose it and with it
 * the `profile=` the Save chose (R-D50).
 */
export function withWrites(listed: readonly BoardProfile[], writes: ReadonlyMap<string, BoardProfile | null>): BoardProfile[] {
  const out = listed.filter((p) => !writes.has(p.id));
  for (const p of writes.values()) if (p) out.push(p);
  return byName(out);
}

/** The menu's value for the chosen profile while it reads changed: a disabled entry of its own, so that
 * choosing the profile itself is a change of the select and applies it again (R-D50). */
const changedValue = (id: string): string => "changed:" + id;

interface Listed {
  /** null until the list has answered (and while it cannot, until a write gives it one). */
  list: BoardProfile[] | null;
  /** Why data/board-profiles.json cannot be read: the list is then empty and a save is refused. */
  fileError: string | null;
  /** Why the last read of the list failed; kept until a read succeeds, so a list built from writes alone says it is not all. */
  loadError: string | null;
}

/**
 * The profiles: read on mount and on reread(), with the writes no read has seen yet laid over the list
 * (withWrites). A write is recorded in `writes` (a ref, at once) before the state takes it, so `known()`
 * answers from it while a render still shows the list from before: the address can change (a Save
 * choosing its new profile) before the list does, as in a browser, where the write's state update and the
 * address change are not rendered together.
 */
function useProfiles() {
  const [state, setState] = React.useState<Listed>({ list: null, fileError: null, loadError: null });
  const [reads, setReads] = React.useState(0);
  /** Each write not yet seen by a read: the profile (null when deleted) and its place in writeSeq. */
  const writes = React.useRef(new Map<string, { profile: BoardProfile | null; seq: number }>());
  const writeSeq = React.useRef(0);
  const pending = () => new Map(Array.from(writes.current, ([id, w]) => [id, w.profile]));
  React.useEffect(() => {
    let cancelled = false;
    const sentAfter = writeSeq.current;   // the writes answered before this read was sent are in its answer
    apiGet<BoardProfileList>(PATH).then(
      (got) => {
        if (cancelled) return;
        for (const [id, w] of writes.current) if (w.seq <= sentAfter) writes.current.delete(id);
        const list = withWrites(Array.isArray(got.profiles) ? got.profiles : [], pending());
        setState({ list, fileError: typeof got.error === "string" ? got.error : null, loadError: null });
      },
      (err: unknown) => { if (!cancelled) setState((s) => ({ ...s, fileError: null, loadError: message(err) })); },
    );
    return () => { cancelled = true; };
  }, [reads]);
  /** A write's answer: the profile as written, or `gone` for one deleted (or found gone). */
  const put = (profile: BoardProfile, gone = false) => {
    writes.current.set(profile.id, { profile: gone ? null : profile, seq: ++writeSeq.current });
    setState((s) => ({ ...s, list: withWrites(s.list ?? [], pending()) }));
  };
  /** Whether `id` names a profile: this page's latest write of it, else the list (null while there is none). */
  const known = (id: string, list: BoardProfile[] | null): boolean | null => {
    const w = writes.current.get(id);
    if (w) return w.profile !== null;
    return list === null ? null : list.some((p) => p.id === id);
  };
  return { ...state, put, known, reread: () => setReads((n) => n + 1) };
}

/**
 * The Board toolbar's Profiles: a select of the profiles by name, the chosen one marked `· changed`
 * while the Board differs from it (a disabled entry above the profile, which stays choosable), and its
 * actions. Choosing a profile applies it (applyProfile), the chosen one again only while changed; No
 * profile takes `profile` out of the address and changes no filter. Save as profile saves the Board as it
 * is under a new name and chooses it; Update (only while changed) overwrites the chosen profile's keys
 * and, when it saved a project, its project; Rename and Delete act on the chosen profile, and a delete
 * takes `profile` out of the address. A `profile=` that names no profile is dropped once the list has
 * answered (deleted elsewhere, or the file unreadable); while it loads nothing is decided.
 */
export function BoardProfiles({ keys, query, project, switchProject }: {
  keys: readonly string[]; query: URLSearchParams; project: string; switchProject: ProjectSwitch;
}) {
  const toast = useToast();
  const { list, fileError, loadError, put, known, reread } = useProfiles();
  const [dialog, setDialog] = React.useState<"save" | "rename" | "delete" | null>(null);
  const [updating, setUpdating] = React.useState(false);
  const chosenId = query.get(PROFILE_KEY) ?? "";
  const chosen = list?.find((p) => p.id === chosenId) ?? null;
  const changed = chosen !== null && profileChanged(chosen, query, keys, project);

  // a profile= naming no profile goes once the list (or this page's own write) says so; never on a list
  // that has not yet taken the write that chose it (known reads the writes first)
  React.useEffect(() => {
    if (chosenId && known(chosenId, list) === false) setQuery({ [PROFILE_KEY]: null });
  }, [chosenId, list]);   // known reads a ref, which is not a dependency

  /** A 404 from a write of the chosen profile: deleted elsewhere. It leaves the address and the list is read again. */
  const gone = (err: unknown): boolean => {
    if (!(err instanceof ApiError) || err.status !== 404 || !chosen) return false;
    put(chosen, true);
    setQuery({ [PROFILE_KEY]: null });
    setDialog(null);
    reread();
    toast(keepOwnCase(message(err)), "danger");
    return true;
  };

  // the chosen profile again: applied again while changed, nothing while not
  const choose = (id: string) => {
    if (!id) {
      setQuery({ [PROFILE_KEY]: null });
      return;
    }
    if (id === chosenId && !changed) return;
    const profile = list?.find((p) => p.id === id);
    if (profile) applyProfile(profile, keys, switchProject);
  };

  /** Save as profile: null when saved, else the server's refusal for the dialog. */
  const create = async (name: string, withProject: boolean): Promise<string | null> => {
    const now = current();
    const selected = now.get("project") ?? "";
    try {
      const made = await apiPost<BoardProfile>(PATH, { name, query: profileQuery(now, keys), project: withProject && selected ? selected : null });
      put(made);
      setQuery({ [PROFILE_KEY]: made.id });
      setDialog(null);
      toast("Profile " + made.name + " saved");
      return null;
    } catch (err) {
      return message(err);
    }
  };

  const rename = async (name: string): Promise<string | null> => {
    if (!chosen) return null;
    try {
      const got = await apiPatch<BoardProfile>(PATH + "/" + encodeURIComponent(chosen.id), { name });
      put(got);
      setDialog(null);
      toast("Profile renamed to " + got.name);
      return null;
    } catch (err) {
      return gone(err) ? null : message(err);
    }
  };

  const remove = async (): Promise<string | null> => {
    if (!chosen) return null;
    try {
      const removed = await apiDelete<BoardProfile>(PATH + "/" + encodeURIComponent(chosen.id));
      put(removed, true);
      setQuery({ [PROFILE_KEY]: null });
      setDialog(null);
      toast("Profile " + removed.name + " deleted");
      return null;
    } catch (err) {
      return gone(err) ? null : message(err);
    }
  };

  // the profile's choice of saving a project is kept: with All projects chosen there is none to save
  const update = async () => {
    if (!chosen || updating) return;
    const now = current();
    const selected = now.get("project") ?? "";
    setUpdating(true);
    try {
      const got = await apiPatch<BoardProfile>(PATH + "/" + encodeURIComponent(chosen.id),
        { query: profileQuery(now, keys), project: chosen.project !== null && selected ? selected : null });
      put(got);
      toast("Profile " + got.name + " updated");
    } catch (err) {
      if (!gone(err)) toast(keepOwnCase(message(err)), "danger");
    } finally {
      setUpdating(false);
    }
  };

  const options = list === null
    ? [{ value: chosenId, label: loadError === null ? "Loading profiles…" : "Profiles unavailable" }]
    : [{ value: "", label: NO_PROFILE }, ...list.flatMap((p) => (p.id === chosenId && changed
      ? [{ value: changedValue(p.id), label: p.name + CHANGED, disabled: true, title: "The Board differs from this profile: choose " + p.name + " to apply it again" },
        { value: p.id, label: p.name }]
      : [{ value: p.id, label: p.name }]))];
  const value = list === null ? chosenId : chosen === null ? "" : changed ? changedValue(chosen.id) : chosen.id;
  const pad: React.CSSProperties = { paddingBottom: 4 };
  return (
    <div data-testid="board-profiles" style={{ display: "flex", gap: 8, alignItems: "flex-end", flexWrap: "wrap" }}>
      <div style={{ width: 220 }}>
        <Select label="Profiles" aria-label="Profiles" value={value} options={options}
          disabled={list === null} data-changed={changed ? "" : undefined} onChange={(e) => choose(e.target.value)}
          error={fileError !== null ? keepOwnCase(fileError) : loadError !== null ? keepOwnCase(LOAD_FAILED + loadError) : undefined} />
      </div>
      <div style={pad}><Button size="sm" variant="secondary" icon={<Icon icon={BookmarkPlus} size={14} />} onClick={() => setDialog("save")}>Save as profile</Button></div>
      {changed && <div style={pad}><Button size="sm" variant="secondary" icon={<Icon icon={Save} size={14} />} disabled={updating} onClick={() => void update()}>Update</Button></div>}
      {chosen && <div style={pad}><Button size="sm" variant="ghost" icon={<Icon icon={Pencil} size={14} />} onClick={() => setDialog("rename")}>Rename</Button></div>}
      {chosen && <div style={pad}><Button size="sm" variant="ghost" icon={<Icon icon={Trash2} size={14} />} onClick={() => setDialog("delete")}>Delete</Button></div>}
      {dialog === "save" && <NameDialog title="Save as profile" initial="" project={project} onClose={() => setDialog(null)} onSave={create} />}
      {dialog === "rename" && chosen && <NameDialog title="Rename profile" initial={chosen.name} onClose={() => setDialog(null)} onSave={(name) => rename(name)} />}
      {dialog === "delete" && chosen && <DeleteDialog profile={chosen} onClose={() => setDialog(null)} run={remove} />}
    </div>
  );
}

/**
 * Save as profile and Rename: a starred Name (R-D45: Save with it empty sends nothing, says NAME_REQUIRED
 * under it and moves focus to it) and, for a new profile (`project` given), SAVE_PROJECT: ticked by default
 * while a project is chosen, off and unticked with All projects. The server's refusal (a name taken, a
 * file it cannot read) stays under the Name with what was typed.
 */
function NameDialog({ title, initial, project, onClose, onSave }: {
  title: string; initial: string; project?: string; onClose: () => void; onSave: (name: string, withProject: boolean) => Promise<string | null>;
}) {
  const [name, setName] = React.useState(initial);
  const [withProject, setWithProject] = React.useState(true);
  const [asked, setAsked] = React.useState(false);
  const [refusal, setRefusal] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const root = React.useRef<HTMLDivElement>(null);
  // A ref as well as the state: two Enter presses can both run before the re-render disables Save.
  const inFlight = React.useRef(false);
  const save = async () => {
    if (inFlight.current) return;
    if (!name.trim()) {
      setAsked(true);
      root.current?.querySelector<HTMLInputElement>('input[aria-label="Name"]')?.focus();
      return;
    }
    inFlight.current = true;
    setBusy(true);
    try {
      setRefusal(await onSave(name.trim(), project !== undefined && project !== "" && withProject));
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  };
  return (
    <Dialog open title={title} onClose={busy ? undefined : onClose} footer={<>
      <Button size="sm" variant="ghost" disabled={busy} onClick={onClose}>Cancel</Button>
      <Button size="sm" disabled={busy} onClick={() => void save()}>Save</Button>
    </>}>
      <div ref={root} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <Input label="Name" required aria-label="Name" value={name} autoFocus maxLength={PROFILE_NAME_MAX}
          error={refusal !== null ? keepOwnCase(refusal) : asked ? NAME_REQUIRED : undefined}
          onChange={(e) => { setName(e.target.value); setRefusal(null); if (e.target.value.trim()) setAsked(false); }}
          onKeyDown={(e) => { if (e.key === "Enter") void save(); }} />
        {project !== undefined && (
          <Checkbox label={SAVE_PROJECT} checked={project !== "" && withProject} disabled={project === "" || busy}
            title={project === "" ? "All projects is chosen: there is no project to save" : undefined}
            onChange={(e) => setWithProject(e.target.checked)} />
        )}
      </div>
    </Dialog>
  );
}

/** Delete's confirmation, naming the profile; the server's refusal stays in the dialog. */
function DeleteDialog({ profile, onClose, run }: { profile: BoardProfile; onClose: () => void; run: () => Promise<string | null> }) {
  const [refusal, setRefusal] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const inFlight = React.useRef(false);
  const go = async () => {
    if (inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    try {
      setRefusal(await run());
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  };
  return (
    <Dialog open title="Delete profile" onClose={busy ? undefined : onClose} footer={<>
      <Button size="sm" variant="ghost" disabled={busy} onClick={onClose}>Cancel</Button>
      <Button size="sm" variant="danger" disabled={busy} onClick={() => void go()}>Delete</Button>
    </>}>
      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        <span data-testid="delete-profile-line" style={{ overflowWrap: "anywhere" }}>{"Delete the profile " + profile.name + ". The Board keeps its filters as they are."}</span>
        {refusal !== null && <span role="alert" style={{ fontSize: 12.5, color: "var(--danger)", overflowWrap: "anywhere" }}>{keepOwnCase(refusal)}</span>}
      </div>
    </Dialog>
  );
}
