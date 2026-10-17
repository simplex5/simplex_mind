import { TopBar } from "../shell/TopBar";
import { kitMono } from "../shell/kit";

export interface PlaceholderProps {
  /** Screen name, shown uppercase. */
  screen: string;
  /** The ticket that builds this screen. */
  ticket: string;
  crumbs: string[];
}

/** A screen not built yet: the top bar and a dashed empty-state card naming the ticket that builds it. */
export function Placeholder({ screen, ticket, crumbs }: PlaceholderProps) {
  return (
    <>
      <TopBar crumbs={crumbs} />
      <main style={{ flex: 1, overflow: "auto", padding: 24, backgroundImage: "var(--bg-grid-fine)", display: "flex", flexDirection: "column", gap: 24 }}>
        <div style={{ border: "2px dashed var(--border-default)", padding: 32, textAlign: "center", ...kitMono, color: "var(--text-faint)" }}>
          {`${screen.toUpperCase()} · NOT LOADED YET · ${ticket}`}
        </div>
      </main>
    </>
  );
}
