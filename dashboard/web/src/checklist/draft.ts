// A local draft of marks whose save may not have reached the server: written when a save is sent
// and on page unload, cleared when the server confirms that save. It holds the steps that save
// sent, each with the time of its change (DASH-D1-010); a draft from before per-step times holds
// the whole map. The next load takes each draft step changed later than the server's mark of that
// step, under the R-D10 fingerprint rule. Every localStorage access is wrapped: storage may be
// full, disabled or blocked.
import type { Marks } from "./export";

export interface MarksDraft {
  /** The checklist's SHA-256 the marks were made against. */
  sha256: string;
  /** The newest change the marks hold (ms since the epoch, the browser's clock); a step without its own saved_at has this one. */
  saved_at: number;
  marks: Marks;
}

export function draftKey(project: string, date: string, name: string): string {
  return `sm_marks_draft:${project}/${date}/${name}`;
}

export function readDraft(key: string): MarksDraft | null {
  try {
    const raw = window.localStorage.getItem(key);
    if (!raw) return null;
    const d: unknown = JSON.parse(raw);
    if (d && typeof d === "object" && "sha256" in d && "saved_at" in d && "marks" in d
      && typeof d.sha256 === "string" && typeof d.saved_at === "number" && d.marks && typeof d.marks === "object") {
      return d as MarksDraft;
    }
  } catch {
    // unreadable storage or a broken entry: no draft
  }
  return null;
}

export function writeDraft(key: string, draft: MarksDraft): void {
  try {
    window.localStorage.setItem(key, JSON.stringify(draft));
  } catch {
    // storage full or blocked: the server save is still sent
  }
}

/** Remove the draft; with `upTo`, only when it holds no change newer than that time. */
export function clearDraft(key: string, upTo?: number): void {
  try {
    if (upTo !== undefined) {
      const d = readDraft(key);
      if (d && d.saved_at > upTo) return;
    }
    window.localStorage.removeItem(key);
  } catch {
    // nothing to do
  }
}
