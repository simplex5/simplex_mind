// The pinned copy (README §1 "Optionally also render a copy of the screenshot with pins burned in",
// ruling R-D24): the browser draws the screenshot at its natural size with the numbered pins on it,
// encodes a PNG and PUTs it to /api/issues/:id/pinned-image. The server deletes the old copy whenever
// an issue's capture or pins change, so the upload always follows the save that changed them; an
// issue with no pins or no screenshot has no pinned copy. The PUT says what it was drawn for
// (X-Pinned-For: <capture id>:<pins_fingerprint>, as the issue drawn gave them), and the server
// refuses it with 409 when a later save changed them: that upload is dropped without a word, since
// the later save's own upload (or none, with no pins left) is the one that counts. Any other failed
// upload is a warn toast and never holds up the save.
import * as React from "react";
import { ApiError, apiGetBlob, apiPutBytes } from "../api";
import type { Issue, IssuePatch, IssuePin, PinnedImage } from "../api/types";
import { captureImagePath } from "../captures/useCaptureImage";
import { keepOwnCase } from "../shell/productName";
import { useToast } from "../shell/toast";

/** The editor's pin style (IssueEditor Shot): --lavender fill, --screen number; canvas takes no CSS variables. */
export const PIN_FILL = "#A9A3E3";
export const PIN_INK = "#17191e";
/** The contrasting ring: dark against a light image, with a light edge against a dark one. */
export const PIN_RING = "#17191e";
export const PIN_EDGE = "#ffffff";
export const PIN_FONT_FAMILY = '"IBM Plex Mono", monospace';

/** A pin's radius in image pixels: about the editor's 22px circle on a screenshot shown some 800px wide. */
export function pinRadius(w: number, h: number): number {
  return Math.max(12, Math.round(Math.max(w, h) * 0.014));
}

/** The part of CanvasRenderingContext2D the pins are drawn with. */
export type PinCanvas = Pick<CanvasRenderingContext2D,
  "beginPath" | "arc" | "fill" | "stroke" | "fillText" | "fillStyle" | "strokeStyle" | "lineWidth" | "font" | "textAlign" | "textBaseline">;

/** Burn `pins` (x, y in percent) into an image of w x h already drawn on `ctx`: numbered 1, 2, ... */
export function drawPins(ctx: PinCanvas, w: number, h: number, pins: readonly IssuePin[]): void {
  const r = pinRadius(w, h);
  const ring = Math.max(2, Math.round(r * 0.18));
  const edge = Math.max(1.5, Math.round(r * 0.1));
  pins.forEach((p, i) => {
    const x = (p.x / 100) * w;
    const y = (p.y / 100) * h;
    ctx.beginPath();
    ctx.arc(x, y, r + ring + edge / 2, 0, Math.PI * 2);
    ctx.strokeStyle = PIN_EDGE;
    ctx.lineWidth = edge;
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(x, y, r + ring / 2, 0, Math.PI * 2);
    ctx.strokeStyle = PIN_RING;
    ctx.lineWidth = ring;
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fillStyle = PIN_FILL;
    ctx.fill();
    ctx.font = `600 ${Math.round(r * 1.05)}px ${PIN_FONT_FAMILY}`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = PIN_INK;
    ctx.fillText(String(i + 1), x, y);
  });
}

/** The screenshot `image` at its natural size with `pins` burned in, as a PNG. */
export async function renderPinned(image: Blob, pins: readonly IssuePin[]): Promise<Blob> {
  const bitmap = await createImageBitmap(image);
  const { width: w, height: h } = bitmap;
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("this browser cannot draw on a canvas");
  ctx.drawImage(bitmap, 0, 0);
  bitmap.close();
  try {
    // the numbers use the page's mono font once it is loaded; the fallback draws them otherwise
    await document.fonts?.load(`600 ${Math.round(pinRadius(w, h) * 1.05)}px ${PIN_FONT_FAMILY}`);
  } catch {
    // no font loading: the fallback font is used
  }
  drawPins(ctx, w, h, pins);
  return new Promise<Blob>((resolve, reject) => {
    canvas.toBlob((png) => (png ? resolve(png) : reject(new Error("the image could not be encoded as PNG"))), "image/png");
  });
}

/** Whether a save answer `issue` (for a request that sent `keys`) should be followed by a fresh pinned copy. */
export function wantsPinnedImage(issue: Issue, keys: readonly (keyof IssuePatch)[] | null): boolean {
  if (!issue.capture || !issue.capture_path || issue.pins.length === 0) return false;
  return keys === null || keys.includes("pins") || keys.includes("capture") || issue.pinned_image_path === null;
}

/** The X-Pinned-For header: the screenshot and pins `issue` has, which the image is drawn from. */
export function pinnedFor(issue: Issue): Record<string, string> {
  return { "X-Pinned-For": (issue.capture ?? "") + ":" + issue.pins_fingerprint };
}

/**
 * Fetch the issue's screenshot, burn its pins in and PUT the PNG with what it was drawn for; resolves
 * with the written path, or null when `stillWanted` says a newer upload was queued meanwhile.
 */
export async function uploadPinnedImage(issue: Issue, stillWanted: () => boolean = () => true): Promise<string | null> {
  if (!issue.capture) throw new Error("the issue has no screenshot");
  const shot = await apiGetBlob(captureImagePath(issue.capture));
  const png = await renderPinned(shot, issue.pins);
  if (!stillWanted()) return null;
  const answer = await apiPutBytes<PinnedImage>("/api/issues/" + encodeURIComponent(issue.id) + "/pinned-image", png, pinnedFor(issue));
  return answer.path;
}

export const PINNED_FAILED = "Pinned copy not saved";

/**
 * The upload queue of a screen: `pin(issue)` renders and uploads `issue`'s pinned copy after the
 * uploads already queued for that issue, and skips it when a newer one was queued meanwhile (the
 * newer save's pins are the ones to draw). `onPinned` gets the issue as drawn and the path written.
 */
export function usePinnedImages(onPinned: (issue: Issue, path: string) => void): (issue: Issue) => void {
  const toast = useToast();
  const done = React.useRef(onPinned);
  done.current = onPinned;
  const chains = React.useRef(new Map<string, { latest: number; tail: Promise<void> }>());
  return React.useCallback((issue: Issue) => {
    const entry = chains.current.get(issue.id) ?? { latest: 0, tail: Promise.resolve() };
    const gen = entry.latest + 1;
    entry.latest = gen;
    entry.tail = entry.tail.then(async () => {
      if (entry.latest !== gen) return;
      try {
        const path = await uploadPinnedImage(issue, () => entry.latest === gen);
        if (path !== null) done.current(issue, path);
      } catch (err) {
        // drawn for a screenshot or pins a later save changed: that save decides (no copy, or its own)
        if (err instanceof ApiError && err.status === 409) return;
        const message = err instanceof ApiError || err instanceof Error ? err.message : String(err);
        toast(keepOwnCase(PINNED_FAILED + " for " + issue.id + ": " + message), "warn");
      }
    });
    chains.current.set(issue.id, entry);
  }, [toast]);
}
