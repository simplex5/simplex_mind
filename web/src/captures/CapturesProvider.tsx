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
   * DASH-D1-022); the server decides by its bytes whether it is an image.
   */
  upload: (files: readonly File[], via: UploadVia) => Promise<void>;
  /** Count a capture this page made itself (a duplicate) as known, so the poll does not toast it as captured. */
  remember: (id: string) => void;
}

/** How the page took an upload: the X-Capture-Via the server records as the capture's via. */
export type UploadVia = Extract<CaptureVia, "pasted" | "dropped">;

const CapturesContext = React.createContext<CapturesState | null>(null);

export function useCaptures(): CapturesState {
  const got = React.useContext(CapturesContext);
  if (!got) throw new Error("useCaptures() is used outside <CapturesProvider>");
  return got;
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
 * The capture inbox for the Review screens. While `active` (the Captures screen and the checklist
 * runner), it polls /api/captures every 5 s and toasts `<name> captured` for each capture that
 * arrives (once per capture), and one window listener takes a pasted image or dropped files anywhere
 * on the page and uploads them; a paste with text inside a text field is left to the field. A drag
 * that started in this page (a capture's thumbnail, which the browser hands over as a File) is
 * never an upload: dragstart marks it, dragend or its drop clears the mark, and while it is set
 * dragover and drop are left alone. Elsewhere it polls nothing and listens to nothing.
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

  const upload = React.useCallback(async (files: readonly File[], via: UploadVia) => {
    for (const file of files) {
      const name = uploadName(file);
      try {
        const got = await apiPostBytes<Capture>("/api/captures", file, { "X-Filename": encodeURIComponent(name), "X-Capture-Via": via });
        known.current?.add(got.id);
        announce(got);
      } catch (err) {
        toast(name + ": " + (err instanceof Error ? err.message : String(err)), "danger");
      }
    }
    refresh();
  }, [toast, announce, refresh]);

  const remember = React.useCallback((id: string) => { known.current?.add(id); }, []);

  // Set while a drag that started in this page is under way: its files are this page's own images.
  const dragInPage = React.useRef(false);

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
    const onStart = () => { dragInPage.current = true; };
    const onEnd = () => { dragInPage.current = false; };
    const onOver = (e: DragEvent) => {
      if (!dragInPage.current && carriesFiles(e.dataTransfer)) e.preventDefault();
    };
    const onDrop = (e: DragEvent) => {
      if (dragInPage.current) {
        dragInPage.current = false;
        return;
      }
      if (!carriesFiles(e.dataTransfer)) return;
      e.preventDefault();
      void upload(Array.from(e.dataTransfer?.files ?? []), "dropped");
    };
    window.addEventListener("paste", onPaste);
    window.addEventListener("dragstart", onStart);
    window.addEventListener("dragend", onEnd);
    window.addEventListener("dragover", onOver);
    window.addEventListener("drop", onDrop);
    return () => {
      window.removeEventListener("paste", onPaste);
      window.removeEventListener("dragstart", onStart);
      window.removeEventListener("dragend", onEnd);
      window.removeEventListener("dragover", onOver);
      window.removeEventListener("drop", onDrop);
      dragInPage.current = false;
    };
  }, [active, upload]);

  const value = React.useMemo<CapturesState>(() => ({ captures: data, error, refresh, upload, remember }), [data, error, refresh, upload, remember]);
  return <CapturesContext.Provider value={value}>{children}</CapturesContext.Provider>;
}
