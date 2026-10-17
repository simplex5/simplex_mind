import * as React from "react";
import { BackButton } from "./back";

export interface TopBarProps {
  /** Path crumbs; the first is the root (`simplex_mind`) and is not shown, the rest join with `/`. */
  crumbs: string[];
  /** Screen actions on the right (small buttons); they never wrap. */
  actions?: React.ReactNode;
}

/** `READY. LOAD "<seg>/<seg>",8,1` with a blinking block cursor, after the Back button when there is somewhere to go back to. */
export function TopBar({ crumbs, actions }: TopBarProps) {
  return (
    <header style={{ height: 52, flex: "none", display: "flex", alignItems: "center", gap: 16, padding: "0 20px", borderBottom: "2px solid var(--border-default)", background: "var(--surface-page)" }}>
      <BackButton />
      <div data-testid="topbar-line" style={{ fontFamily: "var(--font-display)", fontSize: 24, lineHeight: 1, color: "var(--phosphor)", textTransform: "uppercase", display: "flex", alignItems: "center", gap: 0, flex: "1 1 auto", minWidth: 0, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
        <span>READY. LOAD "</span>{crumbs.slice(1).map((c, i) => <React.Fragment key={i}>{i > 0 && <span style={{ color: "var(--lavender)" }}>/</span>}<span>{c}</span></React.Fragment>)}<span>",8,1</span>
        <span style={{ display: "inline-block", width: 10, height: 18, background: "var(--phosphor)", marginLeft: 8, animation: "spx-blink var(--dur-blink) steps(1,end) infinite" }}></span>
      </div>
      <div style={{ marginLeft: "auto", flex: "none", display: "flex", gap: 10, alignItems: "center", whiteSpace: "nowrap" }}>{actions}</div>
    </header>
  );
}
