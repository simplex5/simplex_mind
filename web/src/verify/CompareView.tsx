import * as React from "react";
import { Columns2, SquareSplitHorizontal } from "lucide-react";
import type { Capture } from "../api/types";
import { useCaptureImage } from "../captures/useCaptureImage";
import { Button } from "../components/core/Button";
import { Icon } from "../components/Icon";
import { setQuery, useSearchParams } from "../router";
import { kitMono } from "../shell/kit";
import { sliderClip } from "./model";

/** `?view=slider` shows the slider; side by side is the default (the view is the URL, memory #381). */
export const VIEW_KEY = "view";
export const SLIDER = "slider";
export const NO_BEFORE = "No before screenshot";
export const BEFORE_GONE = "Before screenshot is gone";
export const NO_AFTER_YET = "No after screenshot yet";

/** One side of the comparison: what it shows, or why it shows nothing. */
export interface Side {
  /** The capture id to show, or null. */
  id: string | null;
  /** The capture itself when the inbox lists it (its size and name). */
  capture: Capture | null;
  /** The dashed box's line when there is no image to show. */
  missing: string;
}

const TAG: Record<"BEFORE" | "AFTER", React.CSSProperties> = {
  BEFORE: { left: 8, background: "var(--purple)", color: "var(--grey-bright)" },
  AFTER: { right: 8, background: "var(--phosphor)", color: "var(--void)" },
};
const EDGE = { BEFORE: "var(--purple)", AFTER: "var(--phosphor)" } as const;

/** A layer: the image with the token (useCaptureImage), or a dashed box naming what is missing, and its tag. */
function Layer({ side, label }: { side: Side; label: "BEFORE" | "AFTER" }) {
  const { url, error } = useCaptureImage(side.id);
  const text = side.id === null ? side.missing : error ? "Cannot load " + label.toLowerCase() + " screenshot: " + error.message : null;
  return (
    <div data-testid={"layer-" + label.toLowerCase()} style={{ position: "absolute", inset: 0, background: label === "AFTER" ? "var(--paper-0)" : "var(--paper-2)", backgroundImage: url ? "none" : "var(--bg-grid-fine)" }}>
      {url && <img src={url} alt={(label === "AFTER" ? "After: " : "Before: ") + (side.capture?.name ?? side.id ?? "")} draggable={false} style={{ width: "100%", height: "100%", objectFit: "contain", display: "block" }} />}
      {text !== null && (
        <div data-testid={"missing-" + label.toLowerCase()} style={{ position: "absolute", inset: 12, border: "2px dashed var(--border-default)", display: "grid", placeItems: "center", padding: 12, ...kitMono, color: "var(--text-faint)", textAlign: "center", lineHeight: 1.6 }}>{text}</div>
      )}
      <span style={{ position: "absolute", top: 8, fontFamily: "var(--font-display)", fontSize: 20, lineHeight: 1, padding: "2px 8px", ...TAG[label] }}>{label}</span>
    </div>
  );
}

/**
 * The compare view (README §2b): Side by side, BEFORE with a purple tag and border, AFTER with a
 * phosphor one; or Slider, the AFTER layer clipped by `inset(0 0 0 X%)` over BEFORE, a 2px phosphor
 * divider, and a full-area invisible range input. The frame takes the before screenshot's aspect
 * ratio (else the after's, else 16:10).
 */
export function CompareView({ before, after }: { before: Side; after: Side }) {
  const query = useSearchParams();
  const slider = query.get(VIEW_KEY) === SLIDER;
  const [pos, setPos] = React.useState(50);
  const sized = before.capture ?? after.capture;
  const ratio = sized ? `${sized.w} / ${sized.h}` : "16 / 10";
  return (
    <div data-testid="compare" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      <div style={{ display: "flex", gap: 8 }}>
        <Button size="sm" variant={slider ? "ghost" : "primary"} aria-pressed={!slider} icon={<Icon icon={Columns2} size={14} />} onClick={() => setQuery({ [VIEW_KEY]: null })}>Side by side</Button>
        <Button size="sm" variant={slider ? "primary" : "ghost"} aria-pressed={slider} icon={<Icon icon={SquareSplitHorizontal} size={14} />} onClick={() => setQuery({ [VIEW_KEY]: SLIDER })}>Slider</Button>
      </div>
      {!slider ? (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(260px,1fr))", gap: 12 }}>
          {([[before, "BEFORE"], [after, "AFTER"]] as const).map(([side, label]) => (
            <div key={label} data-testid={"pane-" + label.toLowerCase()} style={{ position: "relative", aspectRatio: ratio, border: "2px solid " + EDGE[label], overflow: "hidden" }}>
              <Layer side={side} label={label} />
            </div>
          ))}
        </div>
      ) : (
        <div data-testid="slider" style={{ position: "relative", aspectRatio: ratio, border: "2px solid var(--border-default)", overflow: "hidden", userSelect: "none" }}>
          <Layer side={before} label="BEFORE" />
          <div data-testid="after-clip" style={{ position: "absolute", inset: 0, clipPath: sliderClip(pos) }}><Layer side={after} label="AFTER" /></div>
          <div data-testid="divider" style={{ position: "absolute", top: 0, bottom: 0, left: pos + "%", width: 0, borderLeft: "2px solid var(--phosphor)", pointerEvents: "none" }} />
          <input type="range" min={0} max={100} value={pos} onChange={(e) => setPos(Number(e.target.value))} aria-label="Compare position"
            style={{ position: "absolute", inset: 0, width: "100%", height: "100%", opacity: 0, cursor: "ew-resize", margin: 0 }} />
        </div>
      )}
    </div>
  );
}
