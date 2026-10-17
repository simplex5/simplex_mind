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
import { applySavedMarks, marksFromReviewed, stepFingerprints, withFingerprints } from "./marks";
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

interface Pending {
  marks: Marks;
  /** When the change was made (ms since the epoch). */
  savedAt: number;
}

/**
 * Saves marks SAVE_DELAY_MS after the last change, with the checklist's SHA-256 and the time of
 * the change. Every save is first kept as a local draft (draft.ts), cleared once the server
 * confirms it, so a save that never landed is restored on the next load.
 * - A tab switch (visibilitychange to hidden) and leaving the runner inside the app (unmount)
 *   send a waiting change at once with the normal save; the badge shows its result.
 * - Only a real unload (pagehide) uses fetch keepalive, and only for a body of at most
 *   KEEPALIVE_MAX_BYTES; the draft is written either way.
 */
function useMarksSaver(path: string, sha256: string | null, key: string) {
  const [state, setStateNow] = React.useState<SaveState>("saved");
  // The badge's state, also readable after an await (Send back reads it once the twin is written).
  const stateRef = React.useRef<SaveState>("saved");
  const timer = React.useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const waiting = React.useRef<Pending | null>(null);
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
  const send = React.useCallback((p: Pending): Promise<void> => {
    if (sha256 === null) return Promise.resolve();
    const n = ++seq.current;
    setState("saving");
    writeDraft(key, { sha256, saved_at: p.savedAt, marks: p.marks });
    return apiPut<ChecklistMarks>(path, { marks: p.marks, sha256, saved_at: p.savedAt }).then(
      () => {
        clearDraft(key, p.savedAt);
        if (n === seq.current) setState("saved");
      },
      (err: unknown) => {
        // 409: the server holds marks with a later saved_at. For an older save that a newer one of
        // this page overtook, that is the newer save, so this one is moot. For the newest save it
        // is not: a browser clock that stepped back, or another tab, left marks this change did not
        // replace. Then the badge says NOT SAVED and the draft is kept (DASH-D1-004 F12).
        const overtaken = err instanceof ApiError && err.status === 409 && n !== seq.current;
        if (overtaken) clearDraft(key, p.savedAt);
        if (n === seq.current) setState("failed");
      },
    );
  }, [path, sha256, key]);
  const save = React.useCallback((marks: Marks) => {
    if (sha256 === null) return;
    setState("saving");
    waiting.current = { marks, savedAt: Date.now() };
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
  /** Save marks restored from a draft at once, keeping the time of their change. */
  const push = React.useCallback((marks: Marks, savedAt: number) => {
    stopTimer();
    waiting.current = null;
    void send({ marks, savedAt });
  }, [send]);
  const unload = React.useCallback(() => {
    stopTimer();
    const p = waiting.current;
    waiting.current = null;
    if (!p || sha256 === null) return;
    writeDraft(key, { sha256, saved_at: p.savedAt, marks: p.marks });
    const body = { marks: p.marks, sha256, saved_at: p.savedAt };
    if (new TextEncoder().encode(JSON.stringify(body)).length <= KEEPALIVE_MAX_BYTES) apiPutKeepalive(path, body);
  }, [path, sha256, key]);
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
  return { save, flushNow, push, state, isSaved };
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
  const saver = useMarksSaver(filePath + "/marks", loaded !== null && !readOnly ? loaded.file.sha256 : null, key);
  const [restore, setRestore] = React.useState<Pending | null>(null);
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
      let restored: Pending | null = null;
      let supersededDraft = false;
      if (file.pending) {
        const saved = await apiGet<ChecklistMarks>(filePath + "/marks");
        if (saved.marks) got = applySavedMarks(saved.marks, fps);
        // A draft holds a save that may not have reached the server. When it is newer than the
        // server's marks it is taken under the same R-D10 fingerprint rule as the server's marks
        // (a mark on a changed or vanished step is dropped and named, whatever the checklist's
        // sha256), then saved normally; that save's success clears it. A draft no newer than the
        // server's marks was superseded by a save that landed.
        const draft = readDraft(key);
        if (draft && saved.saved_at !== null && draft.saved_at <= saved.saved_at) supersededDraft = true;
        else if (draft) {
          got = applySavedMarks(draft.marks, fps);
          restored = { marks: got.marks, savedAt: draft.saved_at };
        }
      }
      if (cancelled) return;   // a superseded load changes nothing, the draft included
      // A completed checklist keeps no draft: evidence of a closed round is not left in the browser.
      if (supersededDraft || !file.pending) clearDraft(key);
      setMarks(got.marks);
      setLoaded({ file, doc, fps, dropped: got.dropped });
      setRestore(restored);
    })().catch((err: unknown) => { if (!cancelled) setLoadError(err instanceof ApiError ? err.message : String(err)); });
    return () => { cancelled = true; };
  }, [filePath, key, loadKey]);
  const { push } = saver;
  React.useEffect(() => {
    if (loaded && restore) {
      push(restore.marks, restore.savedAt);
      setRestore(null);
    }
  }, [loaded, restore, push]);

  // Only a change the user made is saved, never the marks as loaded.
  const changed = React.useRef(false);
  const fps = loaded?.fps;
  const filter = useStepFilter(loaded?.doc ?? null, marks);
  const { keep } = filter;
  const setMark = React.useCallback((id: string, patch: Partial<Mark>) => {
    keep(id);
    changed.current = true;
    const fp = fps?.get(id);
    setMarks((prev) => ({ ...prev, [id]: { ...(prev[id] ?? { state: null, seen: "" }), ...patch, ...(fp ? { fp } : {}) } }));
  }, [fps, keep]);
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
  const marksRef = React.useRef(marks);
  marksRef.current = marks;
  const reload = async () => {
    await saver.flushNow();   // the last change lands before the marks are read again
    changed.current = false;
    setChangedOnDisk(false);
    setWritten(null);
    setLoaded(null);
    setLoadKey((k) => k + 1);
  };
  const { save } = saver;
  React.useEffect(() => {
    if (changed.current) save(marks);
  }, [marks, save]);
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
      const next: Marks = { ...prev, [item.id]: { ...(prev[item.id] ?? { state: null, seen: "" }), issue: created.id, ...(fp ? { fp } : {}) } };
      changed.current = true;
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
      <main style={{ flex: 1, overflow: "auto" }}>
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
