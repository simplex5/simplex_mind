import * as React from "react";
import { ApiError, apiPostBytes, usePoll } from "../api";
import type { Capture, CaptureVia } from "../api/types";
import { useToast } from "../shell/toast";

/** How often the inbox is read: the hand-off's capture.added event, polled (ruling R-D2). */
export const CAPTURES_POLL_MS = 5000;

export interface CapturesState {
  /** Every capture, newest first; null before the first answer and while no Review screen is open. */
  captures: Capture[] | null;
  error: ApiError | null;
  refresh: () => void;
  /**
   * Upload each file's own bytes to POST /api/captures, saying how the page took them (X-Capture-Via,
   * DASH-D1-022); the server decides by its bytes whether it is an image. Resolves with the captures
   * made; `quiet` leaves out their `<name> captured` toasts (the caller says what became of them).
   */
  upload: (files: readonly File[], via: UploadVia, opts?: { quiet?: boolean }) => Promise<Capture[]>;
  /** Count a capture this page made itself (a duplicate) as known, so the poll does not toast it as captured. */
  remember: (id: string) => void;
  /**
   * Hand the page's drops to `target` until the returned release is called (the last holder wins):
   * the first capture a drop makes goes to it instead of its `captured` toast (useDropTarget).
   */
  holdDrop: (target: DropTarget) => () => void;
  /** Whether files from outside the page are being dragged over it now. */
  dragging: boolean;
}

/** Takes the first capture a drop on the page made (the Issues editor attaches it, DASH-D1-057). */
export type DropTarget = (capture: Capture) => void;

/** How the page took an upload: the X-Capture-Via the server records as the capture's via. */
export type UploadVia = Extract<CaptureVia, "pasted" | "dropped">;

const CapturesContext = React.createContext<CapturesState | null>(null);

export function useCaptures(): CapturesState {
  const got = React.useContext(CapturesContext);
  if (!got) throw new Error("useCaptures() is used outside <CapturesProvider>");
  return got;
}

/**
 * While `target` is set, the page's drops go to it (holdDrop); answers whether files from outside are
 * being dragged over the page now, so the holder can show where they land. Outside a provider it does nothing.
 */
export function useDropTarget(target: DropTarget | null): boolean {
  const got = React.useContext(CapturesContext);
  const latest = React.useRef(target);
  latest.current = target;
  const holds = target !== null;
  const hold = got?.holdDrop;
  React.useEffect(() => {
    if (!holds || !hold) return undefined;
    return hold((c) => latest.current?.(c));
  }, [holds, hold]);
  return holds && Boolean(got?.dragging);
}

const EXT: Record<string, string> = { "image/png": "png", "image/jpeg": "jpg", "image/webp": "webp" };

/** The name a file is stored under: its own, but a clipboard image (`image.png`, or none) is `Pasted HH:MM:SS.<ext>`. */
export function uploadName(file: Pick<File, "name" | "type">, now: Date = new Date()): string {
  if (file.name && file.name !== "image.png") return file.name;
  return "Pasted " + now.toTimeString().slice(0, 8) + "." + (EXT[file.type] ?? "png");
}

/** Whether `target` is a text field: a textarea, a text-like input, or contenteditable content. */
function isTextField(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  if (target instanceof HTMLTextAreaElement || target.isContentEditable) return true;
  return target instanceof HTMLInputElement && !["button", "checkbox", "color", "file", "image", "radio", "range", "reset", "submit"].includes(target.type);
}

/** Whether a drag carries files (a drag of text into a field is left to the browser). */
function carriesFiles(dt: DataTransfer | null): boolean {
  return dt !== null && Array.from(dt.types ?? []).includes("Files");
}

/**
 * Whether a drag carries an image file: an item of kind file with an image/* type (what a browser
 * shows during the drag), or a file whose type is image/* (at the drop). Only such a drag lights up
 * a drop target or goes to one (DASH-D1-057 ruling).
 */
function carriesImage(dt: DataTransfer | null): boolean {
  if (dt === null || !carriesFiles(dt)) return false;
  if (Array.from(dt.items ?? []).some((i) => i.kind === "file" && i.type.startsWith("image/"))) return true;
  return Array.from(dt.files ?? []).some((f) => f.type.startsWith("image/"));
}

/**
 * The capture inbox for the Review screens. While `active` (the Captures screen and the checklist
 * runner), it polls /api/captures every 5 s and toasts `<name> captured` for each capture that
 * arrives (once per capture), and one window listener takes a pasted image or dropped files anywhere
 * on the page and uploads them; a paste with text inside a text field is left to the field. A drag
 * that started in this page (a capture's thumbnail, which the browser hands over as a File) is
 * never an upload: dragstart marks it, dragend or its drop clears the mark, and while it is set
 * dragover and drop are left alone. A drag of an image file from outside sets `dragging` from its first
 * dragenter until it leaves the window, drops, or ends. While a screen holds the drop (useDropTarget),
 * the first capture a drop of an image file makes goes to that screen without a `captured` toast; a
 * drop of other files is uploaded as before. Elsewhere it polls
 * nothing and listens to nothing.
 */
export function CapturesProvider({ active, children }: { active: boolean; children?: React.ReactNode }) {
  const toast = useToast();
  const poll = usePoll<Capture[]>(active ? "/api/captures" : null, CAPTURES_POLL_MS);
  const { error, refresh } = poll;
  // The provider wraps every screen: an answer that is not a list must not take the whole app down.
  const data = Array.isArray(poll.data) ? poll.data : null;
  // The ids already shown or announced; null until the first answer, which is the baseline and toasts nothing.
  const known = React.useRef<Set<string> | null>(null);
  // The ids already toasted: a poll answer and an upload's own answer can both bring the same new capture.
  const toasted = React.useRef(new Set<string>());
  const announce = React.useCallback((c: Capture) => {
    if (toasted.current.has(c.id)) return;
    toasted.current.add(c.id);
    toast(c.name + " captured");
  }, [toast]);

  React.useEffect(() => {
    if (data === null) {
      known.current = null;
      return;
    }
    const before = known.current;
    if (before !== null) for (const c of data) if (!before.has(c.id)) announce(c);
    known.current = new Set([...(before ?? []), ...data.map((c) => c.id)]);
  }, [data, announce]);

  const upload = React.useCallback(async (files: readonly File[], via: UploadVia, opts?: { quiet?: boolean }) => {
    const made: Capture[] = [];
    for (const file of files) {
      const name = uploadName(file);
      try {
        const got = await apiPostBytes<Capture>("/api/captures", file, { "X-Filename": encodeURIComponent(name), "X-Capture-Via": via });
        known.current?.add(got.id);
        made.push(got);
        if (!opts?.quiet) announce(got);
      } catch (err) {
        toast(name + ": " + (err instanceof Error ? err.message : String(err)), "danger");
      }
    }
    refresh();
    return made;
  }, [toast, announce, refresh]);

  const remember = React.useCallback((id: string) => { known.current?.add(id); }, []);

  // The screens holding the drop, the last one first in line (holdDrop).
  const targets = React.useRef<DropTarget[]>([]);
  const holdDrop = React.useCallback((target: DropTarget) => {
    targets.current = [...targets.current, target];
    return () => { targets.current = targets.current.filter((t) => t !== target); };
  }, []);

  // Set while a drag that started in this page is under way: its files are this page's own images.
  const dragInPage = React.useRef(false);
  // A drag of files from outside over the page: its dragenters less its dragleaves, and whether that is above 0.
  const dragDepth = React.useRef(0);
  const [dragging, setDragging] = React.useState(false);

  React.useEffect(() => {
    if (!active) return undefined;
    const onPaste = (e: ClipboardEvent) => {
      const files = Array.from(e.clipboardData?.files ?? []);
      if (files.length === 0) return;   // pasted text goes where the browser puts it
      // In a text field a paste that carries text is the field's (cells copied from a spreadsheet
      // carry a picture of themselves too); only an image without text, or a paste elsewhere, uploads.
      if (isTextField(e.target) && Array.from(e.clipboardData?.types ?? []).includes("text/plain")) return;
      e.preventDefault();
      void upload(files, "pasted");
    };
    const stopDragging = () => {
      dragDepth.current = 0;
      setDragging(false);
    };
    const onStart = () => { dragInPage.current = true; };
    const onEnd = () => {
      dragInPage.current = false;
      stopDragging();
    };
    const onEnter = (e: DragEvent) => {
      if (dragInPage.current || !carriesImage(e.dataTransfer)) return;
      dragDepth.current += 1;
      setDragging(true);
    };
    const onLeave = (e: DragEvent) => {
      if (dragInPage.current || !carriesImage(e.dataTransfer)) return;
      dragDepth.current = Math.max(0, dragDepth.current - 1);
      if (dragDepth.current === 0) setDragging(false);
    };
    // the mouse moves only once a drag is over: a drag whose leave never came (cancelled) stops showing
    const onMove = () => { if (dragDepth.current > 0) stopDragging(); };
    const onOver = (e: DragEvent) => {
      if (!dragInPage.current && carriesFiles(e.dataTransfer)) e.preventDefault();
    };
    const onDrop = (e: DragEvent) => {
      stopDragging();
      if (dragInPage.current) {
        dragInPage.current = false;
        return;
      }
      if (!carriesFiles(e.dataTransfer)) return;
      e.preventDefault();
      const target = carriesImage(e.dataTransfer) ? targets.current[targets.current.length - 1] : undefined;
      const files = Array.from(e.dataTransfer?.files ?? []);
      if (!target) {
        void upload(files, "dropped");
        return;
      }
      void upload(files, "dropped", { quiet: true }).then((made) => {
        const [first, ...rest] = made;
        // the holder may have gone while the upload ran (another issue opened): then it is announced as any capture
        if (first && targets.current.includes(target)) target(first);
        else if (first) announce(first);
        rest.forEach(announce);
      });
    };
    window.addEventListener("paste", onPaste);
    window.addEventListener("dragstart", onStart);
    window.addEventListener("dragend", onEnd);
    window.addEventListener("dragenter", onEnter);
    window.addEventListener("dragleave", onLeave);
    window.addEventListener("mousemove", onMove);
    window.addEventListener("dragover", onOver);
    window.addEventListener("drop", onDrop);
    return () => {
      window.removeEventListener("paste", onPaste);
      window.removeEventListener("dragstart", onStart);
      window.removeEventListener("dragend", onEnd);
      window.removeEventListener("dragenter", onEnter);
      window.removeEventListener("dragleave", onLeave);
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("dragover", onOver);
      window.removeEventListener("drop", onDrop);
      dragInPage.current = false;
      stopDragging();
    };
  }, [active, upload, announce]);

  const value = React.useMemo<CapturesState>(() => ({ captures: data, error, refresh, upload, remember, holdDrop, dragging }),
    [data, error, refresh, upload, remember, holdDrop, dragging]);
  return <CapturesContext.Provider value={value}>{children}</CapturesContext.Provider>;
}
