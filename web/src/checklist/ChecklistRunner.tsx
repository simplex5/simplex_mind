import * as React from "react";
import { Copy } from "lucide-react";
import { ApiError, apiGet, apiPost, apiPut, apiPutKeepalive, usePoll } from "../api";
import type { ChecklistFile, ChecklistMarks, Issue, IssueList, ReviewedWritten } from "../api/types";
import { useCaptures } from "../captures/CapturesProvider";
import { ISSUES_JOIN_POLL_MS } from "../captures/CapturesScreen";
import { Badge } from "../components/core/Badge";
import { Button } from "../components/core/Button";
import { Dialog } from "../components/feedback/Dialog";
import { Icon } from "../components/Icon";
import { navigate, setQuery, useSearchParams } from "../router";
import { TopBar } from "../shell/TopBar";
import { kitMono } from "../shell/kit";
import { keepOwnCase, keepProductName } from "../shell/productName";
import { useCopy } from "../shell/copy";
import { useToast } from "../shell/toast";
import { useWidth } from "../shell/useWidth";
import { plain } from "./blocks";
import { exportReviewed, type Mark, type Marks } from "./export";
import { clearDraft, draftKey, readDraft, writeDraft } from "./draft";
import { adoptNewer, applySavedMarks, marksFromReviewed, newerDraftSteps, sameMark, stepFingerprints, stepTime, withFingerprints, withStepTimes } from "./marks";
import { type ChecklistDoc, type ChecklistItem, parseChecklist } from "./parse";
import { LocalChecklist, type LocalFile, readLocal } from "./local";
import { PreviewDialog } from "./preview";
import { checklistApiPath } from "./route";
import { issueHref, type LogIssue } from "./StepCard";
import { STEP_FILTER, useStepFilter } from "./stepFilter";
import { ChecklistBody, downloadText, INDEX_MIN_WIDTH, jump, JUMP_GAP_PX, markCounts, reviewedName, RunnerToolbar, useToolbarHeight } from "./view";

export { INDEX_MIN_WIDTH, reviewedName };

/** `?step=<id>`: the step to scroll to once the checklist has rendered (Review › Verify's Open step). */
export const STEP_KEY = "step";

/** How long after the last change the marks are saved. */
export const SAVE_DELAY_MS = 600;
export const REPLACE_QUESTION = "Replace the reviewed file you sent before?";
export const REPLACE_TITLE = "Reviewed file exists";
export const CHANGED_TITLE = "Checklist changed on disk";
export const CHANGED_TEXT = "The checklist was changed since this page loaded it, so the reviewed file was not written. Reload to see the new text; marks on steps that changed are dropped.";
/** The server's 409 when the checklist on disk is not the text the page loaded (ruling R-D10). */
const CHANGED_ON_DISK = "checklist changed on disk";
const NOT_MARKS_ONLY_HINT = "Not sent: the reviewed text does not match the checklist on disk. Reload the page.";

type SaveState = "saved" | "saving" | "failed";
const SAVE_BADGE: Record<SaveState, { tone: "neutral" | "info" | "danger"; text: string }> = {
  saved: { tone: "neutral", text: "Saved" },
  saving: { tone: "info", text: "Saving" },
  failed: { tone: "danger", text: "Not saved" },
};

interface Loaded {
  file: ChecklistFile;
  doc: ChecklistDoc;
  /** Step id -> fingerprint of the step's text (marks.ts stepFingerprints). */
  fps: Map<string, string>;
  /** Saved marks dropped because their step changed or vanished. */
  dropped: string[];
}

/**
 * The issue Log issue with screenshot creates from a failed step (README §2): title `<id> failed:
 * <title>`, severity major, expected the step's Pass criteria, actual what the user saw, the
 * checklist's path (relative to its project) as its context, and the chosen capture. A checklist
 * whose testing folder lies outside its project has a full path the server takes as no context
 * path (a doc is relative to the project), so it is left out rather than have the issue refused.
 */
export function issueFromStep(project: string, pathRel: string, item: ChecklistItem, seen: string, capture: string | null) {
  const pass = item.blocks.flatMap((b) => (b.type === "pass" ? [plain(b.text)] : [])).join("\n");
  const relative = !/^(\/|[A-Za-z]:[\\/])/.test(pathRel);
  return {
    project, title: (item.id + " failed: " + plain(item.title)).trim(), severity: "major" as const,
    expected: pass, actual: seen, docs: relative ? [pathRel] : [], capture,
  };
}

/** A keepalive request body may be at most 64 KiB; keep a margin. */
export const KEEPALIVE_MAX_BYTES = 60 * 1024;

/** How often an open runner reads its checklist's marks again, as the other screens poll (CLAUDE.md.ref). */
export const MARKS_POLL_MS = 5000;
/** The quiet toast when a poll (or a save's answer) brings steps saved in another window. */
export const updatedElsewhere = (ids: readonly string[]) => ids.join(", ") + " updated from another window";

/** Per marks file and step, the marks this page sent (newest few): an answer or poll that brings one back is not news from another window. */
const sentHere = new Map<string, Map<number, Mark>>();
const SENT_KEPT = 20;
function recordSent(path: string, marks: Marks): void {
  for (const [id, m] of Object.entries(marks)) {
    const k = path + "#" + id;
    const times = sentHere.get(k) ?? new Map<number, Mark>();
    times.set(stepTime(m), m);
    if (times.size > SENT_KEPT) times.delete(times.keys().next().value as number);
    sentHere.set(k, times);
  }
}
/** Whether this page sent exactly this mark of the step (its time and what it says). */
export function sentFromHere(path: string, id: string, m: Mark): boolean {
  return sameMark(sentHere.get(path + "#" + id)?.get(stepTime(m)), m);
}

/**
 * The time given to marks read from a returned twin (DASH-D1-010): before any change, so it is no
 * later than the twin file itself, and any real change made in any window wins the merge over them.
 */
export const TWIN_TIME = 0;

let lastStamp = 0;
/**
 * The time of a change (ms since the epoch): later than this page's last one, and than `after`,
 * the time of the mark it changes. A change made to the mark on screen is newer than that mark
 * even when the window that saved it has a clock ahead of this one.
 */
export function stamp(after = 0): number {
  lastStamp = Math.max(Date.now(), lastStamp + 1, after + 1);
  return lastStamp;
}

interface Pending {
  /** The tab's marks at the change; only the steps changed and not yet confirmed are sent. */
  marks: Marks;
}

/** A save's body: the steps changed and not yet confirmed, merged step by step on the server (DASH-D1-010). */
interface MergeBody {
  marks: Marks;
  sha256: string;
  /** The newest of the sent steps' times. */
  saved_at: number;
  merge: true;
}

/**
 * Saves marks SAVE_DELAY_MS after the last change. A save sends only the steps this tab changed
 * and the server has not confirmed (touch), each with the time of its change, as a merge (the
 * server keeps the newer of each step, DASH-D1-010), with the checklist's SHA-256. A step stays
 * unconfirmed until a save carrying its latest change succeeds, so a failed save's steps go again
 * with the next one. The server's answer is the whole marks file, handed to `onAnswer` so the tab
 * adopts what won. Every save is first kept as a local draft (draft.ts) of the steps it sends,
 * cleared once the server confirms it, so a save that never landed is restored on the next load.
 * - A tab switch (visibilitychange to hidden) and leaving the runner inside the app (unmount)
 *   send a waiting change at once with the normal save; the badge shows its result.
 * - Only a real unload (pagehide) uses fetch keepalive, and only for a body of at most
 *   KEEPALIVE_MAX_BYTES; the draft is written either way.
 */
function useMarksSaver(path: string, sha256: string | null, key: string, onAnswer: React.MutableRefObject<(got: ChecklistMarks) => void>) {
  const [state, setStateNow] = React.useState<SaveState>("saved");
  // The badge's state, also readable after an await (Send back reads it once the twin is written).
  const stateRef = React.useRef<SaveState>("saved");
  const timer = React.useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const waiting = React.useRef<Pending | null>(null);
  // Step id -> the time of its latest change the server has not confirmed yet.
  const dirty = React.useRef(new Map<string, number>());
  // Steps read from a returned twin, not in the marks file yet: the next save carries them (at
  // TWIN_TIME) but they are no change of this tab's, so they are never held against adoption.
  const carry = React.useRef(new Set<string>());
  const seq = React.useRef(0);
  const mounted = React.useRef(true);
  React.useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);
  const setState = (next: SaveState) => {
    stateRef.current = next;
    if (mounted.current) setStateNow(next);
  };
  const stopTimer = () => {
    if (timer.current !== undefined) clearTimeout(timer.current);
    timer.current = undefined;
  };
  const bodyOf = React.useCallback((marks: Marks): MergeBody | null => {
    if (sha256 === null) return null;
    const sent: Marks = {};
    let at = 0;
    for (const id of new Set([...dirty.current.keys(), ...carry.current])) {
      const m = marks[id];
      if (m === undefined) continue;
      sent[id] = m;
      at = Math.max(at, stepTime(m));
    }
    return { marks: sent, sha256, saved_at: at, merge: true };
  }, [sha256]);
  const send = React.useCallback((p: Pending): Promise<void> => {
    const body = bodyOf(p.marks);
    if (body === null) return Promise.resolve();
    const n = ++seq.current;
    if (Object.keys(body.marks).length === 0) {
      setState("saved");   // every change is confirmed already
      return Promise.resolve();
    }
    setState("saving");
    writeDraft(key, { sha256: body.sha256, saved_at: body.saved_at, marks: body.marks });
    recordSent(path, body.marks);
    return apiPut<ChecklistMarks>(path, body).then(
      (got) => {
        clearDraft(key, body.saved_at);
        // a step is confirmed when this save carried its latest change
        for (const [id, m] of Object.entries(body.marks)) {
          if (dirty.current.get(id) === stepTime(m)) dirty.current.delete(id);
          carry.current.delete(id);   // in the file now, or beaten there by a newer change
        }
        if (n === seq.current) setState("saved");
        if (mounted.current) onAnswer.current(got);
      },
      () => {
        // The steps stay unconfirmed and go again with the next save; the draft keeps them. A
        // newer save of this page that landed has confirmed them already (and cleared the draft).
        if (n === seq.current) setState("failed");
      },
    );
  }, [path, key, bodyOf, onAnswer]);
  /** A step changed at `at` (stamp()): it is sent with the next save. */
  const touch = React.useCallback((id: string, at: number) => { dirty.current.set(id, at); }, []);
  /** Whether a step has a change the server has not confirmed (waiting, on its way, or failed). */
  const isDirty = React.useCallback((id: string) => dirty.current.has(id), []);
  /** Forget every unconfirmed change (a reload: the draft holds what did not land). */
  const reset = React.useCallback(() => { dirty.current.clear(); carry.current.clear(); }, []);
  /** Steps read from a returned twin: carried by the next save, never held against adoption. */
  const carryTwin = React.useCallback((steps: readonly string[]) => { for (const id of steps) carry.current.add(id); }, []);
  const save = React.useCallback((marks: Marks) => {
    if (sha256 === null) return;
    setState("saving");
    waiting.current = { marks };
    stopTimer();
    timer.current = setTimeout(() => {
      timer.current = undefined;
      const p = waiting.current;
      waiting.current = null;
      if (p) void send(p);
    }, SAVE_DELAY_MS);
  }, [sha256, send]);
  /** Send a waiting change now with the normal save; resolves when its answer is in. */
  const flushNow = React.useCallback((): Promise<void> => {
    stopTimer();
    const p = waiting.current;
    waiting.current = null;
    return p ? send(p) : Promise.resolve();
  }, [send]);
  /** Save steps restored from a draft at once, keeping the time of their change. */
  const push = React.useCallback((marks: Marks, steps: readonly string[]) => {
    stopTimer();
    waiting.current = null;
    for (const id of steps) dirty.current.set(id, stepTime(marks[id]));
    void send({ marks });
  }, [send]);
  const unload = React.useCallback(() => {
    stopTimer();
    const p = waiting.current;
    waiting.current = null;
    const body = p ? bodyOf(p.marks) : null;
    if (body === null || Object.keys(body.marks).length === 0) return;
    writeDraft(key, { sha256: body.sha256, saved_at: body.saved_at, marks: body.marks });
    recordSent(path, body.marks);
    if (new TextEncoder().encode(JSON.stringify(body)).length <= KEEPALIVE_MAX_BYTES) apiPutKeepalive(path, body);
  }, [path, key, bodyOf]);
  React.useEffect(() => {
    const onHide = () => { if (document.visibilityState === "hidden") void flushNow(); };
    window.addEventListener("pagehide", unload);
    document.addEventListener("visibilitychange", onHide);
    return () => {
      window.removeEventListener("pagehide", unload);
      document.removeEventListener("visibilitychange", onHide);
      void flushNow();
    };
  }, [flushNow, unload]);
  /** Whether the last save the server answered was confirmed (the badge reads SAVED). */
  const isSaved = React.useCallback(() => stateRef.current === "saved", []);
  return { save, flushNow, push, touch, carryTwin, isDirty, reset, state, isSaved };
}

export interface ChecklistRunnerProps {
  project: string;
  date: string;
  name: string;
}

/** Review › Checklist (design_handoff_review_dashboard/README.md §2) for one checklist file. */
export function ChecklistRunner({ project, date, name }: ChecklistRunnerProps) {
  const toast = useToast();
  const copy = useCopy();
  const w = useWidth();
  const { captures, refresh: refreshCaptures } = useCaptures();
  // who holds each capture, for Log issue's screenshot select (heldBy); the Captures screen's interval
  const issuesPoll = usePoll<IssueList>("/api/issues", ISSUES_JOIN_POLL_MS);
  const issues = issuesPoll.data && Array.isArray(issuesPoll.data.issues) ? issuesPoll.data.issues : [];
  const [loaded, setLoaded] = React.useState<Loaded | null>(null);
  const [loadError, setLoadError] = React.useState<string | null>(null);
  const [marks, setMarks] = React.useState<Marks>({});
  const [confirmReplace, setConfirmReplace] = React.useState(false);
  const [sending, setSending] = React.useState(false);
  const [written, setWritten] = React.useState<ReviewedWritten | null>(null);
  const [changedOnDisk, setChangedOnDisk] = React.useState(false);
  const [loadKey, setLoadKey] = React.useState(0);
  const filePath = checklistApiPath(project, date, name);
  const readOnly = loaded !== null && !loaded.file.pending;
  const key = draftKey(project, date, name);
  // set below, once the marks and fingerprints it reads are known: what a save's answer and a poll bring
  const adoptRef = React.useRef<(got: ChecklistMarks) => void>(() => undefined);
  const saver = useMarksSaver(filePath + "/marks", loaded !== null && !readOnly ? loaded.file.sha256 : null, key, adoptRef);
  const [restore, setRestore] = React.useState<{ marks: Marks; steps: string[] } | null>(null);
  const { touch, carryTwin } = saver;
  const [preview, setPreview] = React.useState(false);
  // A file picked with Open .md, shown in place of this checklist until closed (local.tsx).
  const [local, setLocal] = React.useState<{ file: LocalFile; n: number } | null>(null);
  const [barHeight, onBarHeight] = useToolbarHeight();

  React.useEffect(() => {
    let cancelled = false;
    (async () => {
      const file = await apiGet<ChecklistFile>(filePath);
      const doc = parseChecklist(file.text);
      const fps = stepFingerprints(file.text, doc);
      const fromTwin = () => (file.reviewed_text !== null ? withFingerprints(marksFromReviewed(file.reviewed_text), fps) : {});
      // A completed checklist is shown from the twin it was returned with; its marks file is
      // never read (it may hold evidence the twin had scrubbed). A pending one keeps only the
      // saved marks whose step is unchanged (ruling R-D10).
      let got: { marks: Marks; dropped: string[] } = { marks: fromTwin(), dropped: [] };
      let restored: { marks: Marks; steps: string[] } | null = null;
      let supersededDraft = false;
      let twinSteps: string[] = [];
      if (file.pending) {
        const saved = await apiGet<ChecklistMarks>(filePath + "/marks");
        const server = saved.marks ? withStepTimes(saved.marks, saved.saved_at) : {};
        if (saved.marks) got = applySavedMarks(server, fps);
        else if (Object.keys(got.marks).length > 0) {
          // Marks read from a returned twin, with no marks file yet, are in no file the runner
          // reads back: the first save carries them all (a save sends only this tab's changes
          // otherwise), at TWIN_TIME, so a real change from any window wins over them. They are
          // not this tab's changes: never saved on load, never held against adopting another
          // window's newer value of their step.
          got = { ...got, marks: Object.fromEntries(Object.entries(got.marks).map(([id, m]) => [id, { ...m, saved_at: TWIN_TIME }])) };
          twinSteps = Object.keys(got.marks);
        }
        // A draft holds steps whose save may not have reached the server. Each draft step changed
        // later than the server's mark of that step is taken under the same R-D10 fingerprint rule
        // as the server's marks (a mark on a changed or vanished step is dropped and named, whatever
        // the checklist's sha256), then saved normally; that save's success clears the draft. A
        // draft with no newer step was superseded by saves that landed.
        const draft = readDraft(key);
        const newer = draft ? newerDraftSteps(draft, server) : {};
        if (draft && Object.keys(newer).length === 0) supersededDraft = true;
        else if (draft) {
          const taken = applySavedMarks(newer, fps);
          const steps = Object.keys(taken.marks);
          got = { marks: { ...got.marks, ...taken.marks }, dropped: [...new Set([...got.dropped, ...taken.dropped])] };
          if (steps.length > 0) restored = { marks: got.marks, steps };
          else supersededDraft = true;   // every newer step was dropped (and is named): nothing to save
        }
      }
      if (cancelled) return;   // a superseded load changes nothing, the draft included
      carryTwin(twinSteps);
      // A completed checklist keeps no draft: evidence of a closed round is not left in the browser.
      if (supersededDraft || !file.pending) clearDraft(key);
      setMarks(got.marks);
      setLoaded({ file, doc, fps, dropped: got.dropped });
      setRestore(restored);
    })().catch((err: unknown) => { if (!cancelled) setLoadError(err instanceof ApiError ? err.message : String(err)); });
    return () => { cancelled = true; };
  }, [filePath, key, loadKey, carryTwin]);
  const { push } = saver;
  React.useEffect(() => {
    if (loaded && restore) {
      push(restore.marks, restore.steps);
      setRestore(null);
    }
  }, [loaded, restore, push]);

  // Only a change the user made is saved, never the marks as loaded or adopted.
  const changed = React.useRef(false);
  const marksRef = React.useRef(marks);
  marksRef.current = marks;
  const fps = loaded?.fps;
  const filter = useStepFilter(loaded?.doc ?? null, marks);
  const { keep } = filter;
  const setMark = React.useCallback((id: string, patch: Partial<Mark>) => {
    keep(id);
    changed.current = true;
    const fp = fps?.get(id);
    const at = stamp(stepTime(marksRef.current[id]));
    touch(id, at);
    setMarks((prev) => ({ ...prev, [id]: { ...(prev[id] ?? { state: null, seen: "" }), ...patch, ...(fp ? { fp } : {}), saved_at: at } }));
  }, [fps, keep, touch]);
  // Open step (Review › Verify): `?step=<id>` scrolls to that step once the checklist has rendered,
  // with the jump of the step index, below the toolbar's measured height. A step filter that hides
  // the step is cleared first. The key is then dropped, so Back and a reload keep where the user
  // scrolled since; a step the checklist does not have drops it too.
  const target = useSearchParams().get(STEP_KEY);
  const barRef = React.useRef(barHeight);
  barRef.current = barHeight;
  const hidden = target !== null && filter.shown !== null && !filter.shown(target);
  React.useEffect(() => {
    if (!loaded || target === null) return undefined;
    if (!loaded.doc.items.some((i) => i.id === target)) {
      setQuery({ [STEP_KEY]: null });
      return undefined;
    }
    if (hidden) {
      setQuery({ [STEP_FILTER.key]: null });   // the next render shows every step, and this runs again
      return undefined;
    }
    // a frame later: the toolbar has reported its measured height by then
    const frame = requestAnimationFrame(() => {
      jump(target, barRef.current + JUMP_GAP_PX);
      setQuery({ [STEP_KEY]: null });
    });
    return () => cancelAnimationFrame(frame);
  }, [loaded, target, hidden]);
  const reload = async () => {
    await saver.flushNow();   // the last change lands before the marks are read again
    changed.current = false;
    saver.reset();            // what did not land is in the draft, which the load reads
    setChangedOnDisk(false);
    setWritten(null);
    setLoaded(null);
    setLoadKey((k) => k + 1);
  };
  const { save } = saver;
  React.useEffect(() => {
    if (!changed.current) return;
    changed.current = false;
    save(marks);
  }, [marks, save]);

  // Marks saved elsewhere (another tab, Verify's Passes now; DASH-D1-010): a save's answer and a poll
  // every MARKS_POLL_MS bring the marks file, and each step saved there later than this tab's mark
  // of it is adopted under the R-D10 fingerprint rule, except the step being edited (its evidence
  // field focused) or with a change not yet confirmed, which keeps the local value. A quiet toast
  // names the steps whose state, evidence or issue changed.
  const mainRef = React.useRef<HTMLElement>(null);
  const { isDirty } = saver;
  adoptRef.current = (got: ChecklistMarks) => {
    if (!got.marks || !fps) return;
    const server = withStepTimes(got.marks, got.saved_at);
    const active = document.activeElement;
    const editing = active instanceof HTMLTextAreaElement && mainRef.current?.contains(active) && active.id.startsWith("seen-") ? active.id.slice(5) : null;
    const hold = (id: string) => id === editing || isDirty(id);
    const { changed } = adoptNewer(marksRef.current, server, fps, hold);
    setMarks((prev) => adoptNewer(prev, server, fps, hold).marks);
    // a value this page sent itself (an answer or poll that brings it back late) is adopted quietly
    const names = changed.filter((id) => !sentFromHere(filePath + "/marks", id, server[id] as Mark));
    if (names.length > 0) toast(updatedElsewhere(names), "info");
  };
  const pollPath = loaded !== null && !readOnly ? filePath + "/marks" : null;
  React.useEffect(() => {
    if (pollPath === null) return undefined;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const run = () => {
      apiGet<ChecklistMarks>(pollPath).then((got) => { if (!cancelled) adoptRef.current(got); }, () => undefined)
        .finally(() => { if (!cancelled) timer = setTimeout(run, MARKS_POLL_MS); });
    };
    timer = setTimeout(run, MARKS_POLL_MS);
    return () => {
      cancelled = true;
      if (timer !== undefined) clearTimeout(timer);
    };
  }, [pollPath]);
  // The line for Claude sits above the steps; Send back is often pressed at the end of the list.
  const well = React.useRef<HTMLDivElement>(null);
  React.useEffect(() => {
    if (written) well.current?.closest("main")?.scrollTo?.({ top: 0, behavior: "smooth" });
  }, [written]);

  const openLocal = (f: File) => {
    readLocal(f).then((file) => {
      setLocal((cur) => ({ file, n: (cur?.n ?? 0) + 1 }));
      toast(file.name + " opened", "info");
    }, (err: unknown) => toast("Cannot read " + f.name + " · " + String(err), "danger"));
  };
  if (local) return <LocalChecklist key={local.n} file={local.file} onOpenFile={openLocal} onClose={() => setLocal(null)} />;

  const crumbs = ["simplex_mind", "Checklists", project, name];
  if (!loaded) {
    return (
      <>
        <TopBar crumbs={crumbs} />
        <main style={{ flex: 1, overflow: "auto", padding: 20 }}>
          <div style={{ ...kitMono, color: loadError ? "var(--danger)" : "var(--text-label)" }}>{keepProductName(loadError ? "Cannot open checklist · " + loadError : "Loading checklist…")}</div>
        </main>
      </>
    );
  }

  const { doc, file } = loaded;
  const { total, marked, failed } = markCounts(doc, marks);
  const twinName = reviewedName(name);
  const exported = () => exportReviewed(file.text, doc, marks);
  const sendBack = async (overwrite: boolean) => {
    setConfirmReplace(false);
    setSending(true);
    try {
      const res = await apiPost<ReviewedWritten>(filePath + "/reviewed", { text: exported(), overwrite, sha256: file.sha256 });
      setWritten(res);
      // The round's marks are in the twin now, but the draft is the only copy of a change whose
      // save failed (or is still on its way); it goes only once the marks file holds everything.
      if (saver.isSaved()) clearDraft(key);
      toast("Reviewed file written");
    } catch (err) {
      if (err instanceof ApiError && err.status === 409 && err.message === CHANGED_ON_DISK) setChangedOnDisk(true);
      else if (err instanceof ApiError && err.status === 409) setConfirmReplace(true);
      else if (err instanceof ApiError && err.status === 422) toast(NOT_MARKS_ONLY_HINT, "danger");
      else toast(err instanceof Error ? err.message : String(err), "danger");
    } finally {
      setSending(false);
    }
  };
  // Log issue with screenshot: create the bug ticket, keep its id on the mark (saved before the page
  // is left, so the link survives), then open it on the Issues screen
  const logIssue: LogIssue = {
    project, captures, issues,
    onLog: async (item, capture) => {
      let created: Issue;
      try {
        created = await apiPost<Issue>("/api/issues", issueFromStep(project, file.path_rel, item, marksRef.current[item.id]?.seen ?? "", capture));
      } catch (err) {
        toast(keepOwnCase(err instanceof ApiError ? err.message : String(err)), "danger");
        return;
      }
      if (capture) refreshCaptures();
      const fp = loaded.fps.get(item.id);
      const prev = marksRef.current;
      const at = stamp(stepTime(prev[item.id]));
      saver.touch(item.id, at);
      const next: Marks = { ...prev, [item.id]: { ...(prev[item.id] ?? { state: null, seen: "" }), issue: created.id, ...(fp ? { fp } : {}), saved_at: at } };
      // saved here at once, not by the change effect
      setMarks(next);
      saver.save(next);
      await saver.flushNow();
      navigate(issueHref(project, created.id));
    },
  };
  const saveBadge = SAVE_BADGE[saver.state];

  return (
    <>
      <TopBar crumbs={crumbs} />
      <main ref={mainRef} style={{ flex: 1, overflow: "auto" }}>
        <RunnerToolbar marked={marked} total={total} failed={failed}
          status={readOnly ? <Badge tone="neutral">Done · read only</Badge> : <Badge tone={saveBadge.tone} data-testid="save-state">{saveBadge.text}</Badge>}
          onOpenFile={openLocal} onPreview={() => setPreview(true)} onDownload={() => downloadText(exported(), twinName)}
          send={readOnly ? undefined : { disabled: sending, onClick: () => void sendBack(false) }} filter={filter.row} onHeight={onBarHeight} />
        <ChecklistBody name={name} doc={doc} marks={marks} setMark={setMark} readOnly={readOnly} logIssue={logIssue} index={w >= INDEX_MIN_WIDTH} shown={filter.shown} toolbarHeight={barHeight} banners={<>
          {loaded.dropped.length > 0 && (
            <div role="status" data-testid="marks-dropped" style={{ ...kitMono, color: "var(--warn)", border: "2px dashed var(--warn)", background: "var(--warn-soft)", padding: "10px 12px" }}>
              {`Checklist changed · ${loaded.dropped.length} ${loaded.dropped.length === 1 ? "mark" : "marks"} dropped: ${loaded.dropped.join(", ")}`}
            </div>
          )}
          {written && (
            <div ref={well} data-testid="line-for-claude" style={{ display: "flex", gap: 10, alignItems: "center", background: "var(--surface-sunken)", border: "2px solid var(--border-default)", padding: "10px 12px" }}>
              <span style={{ ...kitMono, flex: "none" }}>Paste to Claude</span>
              <code style={{ flex: 1, minWidth: 0, fontFamily: "var(--font-mono)", fontSize: 12.5, color: "var(--inverse-text)", wordBreak: "break-all" }}>{written.line_for_claude}</code>
              <Button size="sm" variant="ghost" icon={<Icon icon={Copy} />} onClick={() => { void copy(written.line_for_claude, "Line copied"); }}>Copy</Button>
            </div>
          )}
        </>} />
      </main>
      {preview && <PreviewDialog twinName={twinName} text={file.text} doc={doc} marks={marks} onClose={() => setPreview(false)} />}
      <Dialog open={changedOnDisk} title={CHANGED_TITLE} onClose={() => setChangedOnDisk(false)}
        footer={<><Button size="sm" variant="ghost" onClick={() => setChangedOnDisk(false)}>Cancel</Button><Button size="sm" onClick={() => void reload()}>Reload</Button></>}>
        <span>{CHANGED_TEXT}</span>
      </Dialog>
      <Dialog open={confirmReplace} title={REPLACE_TITLE} onClose={() => setConfirmReplace(false)}
        footer={<><Button size="sm" variant="ghost" onClick={() => setConfirmReplace(false)}>Cancel</Button><Button size="sm" variant="danger" onClick={() => void sendBack(true)}>Replace</Button></>}>
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          <span>{REPLACE_QUESTION}</span>
          <span style={{ fontFamily: "var(--font-mono)", fontSize: 12.5, color: "var(--text-muted)", wordBreak: "break-all" }}>{twinName}</span>
        </div>
      </Dialog>
    </>
  );
}
