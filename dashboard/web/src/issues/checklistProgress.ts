import * as React from "react";
import { apiGet } from "../api";
import type { ChecklistFile, ChecklistMarks, ChecklistSummary } from "../api/types";
import { CHECKLIST_SORTS, countsAsPending } from "../checklist/ChecklistList";
import { applySavedMarks, stepFingerprints } from "../checklist/marks";
import { parseChecklist } from "../checklist/parse";
import { checklistApiPath } from "../checklist/route";
import { sortItems } from "../screens/sort";

/** The newest pending checklist (countsAsPending; by day, then round, as the Checklists list sorts) of `projects`, or of every project when none is named. */
export function newestPending(rows: readonly ChecklistSummary[], projects: readonly string[]): ChecklistSummary | null {
  const mine = rows.filter((r) => countsAsPending(r) && r.date !== null && (projects.length === 0 || projects.includes(r.project)));
  return sortItems(mine, new URLSearchParams(), CHECKLIST_SORTS)[0] ?? null;
}

/**
 * The header's Checklist readout: `done/total` steps of the newest pending checklist, done being the
 * steps with a saved Pass or Fail that still belongs to its step (ruling R-D10), or "-" when there is
 * none (or it cannot be read). Read once per checklist shown.
 */
export function useChecklistProgress(rows: readonly ChecklistSummary[] | null, projects: readonly string[]): string {
  const newest = rows ? newestPending(rows, projects) : null;
  const path = newest && newest.date ? checklistApiPath(newest.project, newest.date, newest.name) : null;
  const [got, setGot] = React.useState<{ path: string; text: string } | null>(null);
  React.useEffect(() => {
    if (path === null) return undefined;
    let cancelled = false;
    (async () => {
      const file = await apiGet<ChecklistFile>(path);
      const saved = await apiGet<ChecklistMarks>(path + "/marks");
      const doc = parseChecklist(file.text);
      const marks = saved.marks ? applySavedMarks(saved.marks, stepFingerprints(file.text, doc)).marks : {};
      const done = doc.items.filter((i) => marks[i.id]?.state).length;
      if (!cancelled) setGot({ path, text: done + "/" + doc.items.length });
    })().catch(() => { if (!cancelled) setGot({ path, text: "-" }); });
    return () => { cancelled = true; };
  }, [path]);
  return path !== null && got !== null && got.path === path ? got.text : "-";
}
