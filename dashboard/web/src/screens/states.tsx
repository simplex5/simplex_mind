import * as React from "react";
import type { ApiError } from "../api";
import { Badge } from "../components/core/Badge";
import { kitMono } from "../shell/kit";
import { keepProductName } from "../shell/productName";

/** The P1 SideNav's text for a page without a valid token. */
export const NOT_LINKED = "Not linked · open the URL the server printed";

const dashed: React.CSSProperties = { border: "2px dashed var(--border-default)", padding: 32, textAlign: "center", ...kitMono, color: "var(--text-faint)" };

/** Loading and empty states: a dashed card with one mono line. */
export function DashedNote({ children, testId }: { children: React.ReactNode; testId?: string }) {
  return <div data-testid={testId} style={dashed}>{children}</div>;
}

/** The line before an unreadable data/settings.json's reason (GET /api/settings settings_error). */
export const SETTINGS_UNREADABLE = "Settings not read, the defaults are in use: ";

/** Why data/settings.json cannot be read, in the warn colour; nothing while it reads. */
export function SettingsError({ text }: { text: string | null | undefined }) {
  if (!text) return null;
  return <span role="alert" data-testid="settings-error" style={{ ...kitMono, textTransform: "none", color: "var(--warn)", overflowWrap: "anywhere" }}>{SETTINGS_UNREADABLE + text}</span>;
}

/** A failed read: the ApiError message on a danger Badge, or the Not linked text for a 401. */
export function ErrorNote({ what, error }: { what: string; error: ApiError }) {
  return (
    <div role="alert" data-testid="error-note" style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
      <span style={kitMono}>{keepProductName("Cannot load " + what)}</span>
      {error.status === 401
        ? <Badge tone="warn" dot>{NOT_LINKED}</Badge>
        : <Badge tone="danger" dot style={{ whiteSpace: "normal", height: "auto", padding: "3px 7px" }}>{keepProductName(error.message)}</Badge>}
    </div>
  );
}

/**
 * The state of a list read: the error (kept above the last good rows while a later poll fails), the
 * dashed loading card before the first answer, or the dashed empty card when an answer has no rows.
 */
export function ListState({ what, data, error, empty, count }: { what: string; data: unknown; error: ApiError | null; empty: string; count: number }) {
  return (
    <>
      {error && <ErrorNote what={what} error={error} />}
      {data === null && !error && <DashedNote testId="loading">{"Loading " + what + "…"}</DashedNote>}
      {data !== null && count === 0 && !error && <DashedNote testId="empty">{keepProductName(empty)}</DashedNote>}
    </>
  );
}
