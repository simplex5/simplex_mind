// Times as the dashboard shows them, shared by the screens (Issues' session history, Verify's after-screenshot select).

const pad = (n: number) => String(n).padStart(2, "0");

/**
 * An ISO 8601 time (a capture's, a session's: UTC with Z or an offset) as `YYYY-MM-DD HH:MM` in the browser's
 * own zone; `-` for null (a history entry with no time), and the text as it came when it cannot be read.
 */
export function localTime(iso: string | null): string {
  if (iso === null) return "-";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()) + " " + pad(d.getHours()) + ":" + pad(d.getMinutes());
}
