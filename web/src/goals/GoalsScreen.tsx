import * as React from "react";
import { ChevronDown, ChevronRight, ListFilter } from "lucide-react";
import { usePoll } from "../api";
import type { GoalError, GoalFile, GoalPhase, GoalsAnswer, GoalWork } from "../api/types";
import { boardHref } from "../checklist/finding";
import { Badge } from "../components/core/Badge";
import { Button } from "../components/core/Button";
import { Card } from "../components/core/Card";
import { Icon } from "../components/Icon";
import { statusLabel, STATUS_TONE } from "../issues/model";
import { navigate, setQuery, useScrollMemory, useSearchParams } from "../router";
import { applyFilters, chosenCount, FilterRow, type FilterVariable } from "../screens/filters";
import { sortItems, SortControls, type SortOption } from "../screens/sort";
import { ListState } from "../screens/states";
import { TopBar } from "../shell/TopBar";
import { kitMono } from "../shell/kit";
import {
  CARD_PREFIX, CARD_SORTS, goalFilters, OPEN_KEY, openKeys, PHASE_PREFIX, PHASE_SORTS, PHASE_TONE, PHASE_WORD, phaseFilters, phaseKey, toggledOpen,
  workControlsOpen, workFilters, WORK_OPEN_KEY, WORK_PREFIX, WORK_SORTS,
} from "./model";

export const EMPTY_LINE = "No goal.md found in any project.";
export const NO_PHASES = "No phases section in goal.md";
export const NO_WORK = "No tickets tied to this phase's epic yet.";
export const NO_WORK_MATCH = "No work matches the filters.";
export const NO_PHASE_MATCH = "No phase matches the filters.";

const FAINT: React.CSSProperties = { color: "var(--text-faint)" };
const MONO: React.CSSProperties = { fontFamily: "var(--font-mono)", fontSize: 11 };

/** A chip group with no value in the data draws nothing (review F7: chips only for what is there). */
const withValues = <T,>(variables: readonly FilterVariable<T>[]) => variables.filter((v) => v.values.length > 0);

/** A list's sort: a mono label naming the list, then the shared compact select and its direction arrow. */
function ListSort<T>({ label, name, options, prefix, query }: { label: string; name: string; options: readonly SortOption<T>[]; prefix: string; query: URLSearchParams }) {
  return (
    <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
      <span style={kitMono}>{label}</span>
      <div style={{ width: 200, display: "flex" }}><SortControls options={options} query={query} prefix={prefix} compact name={name} /></div>
    </div>
  );
}

/** A ticket id that opens the ticket where the Board opens it (`/board?ticket=`). */
function TicketLink({ id }: { id: string }) {
  const href = boardHref(id);
  return (
    <a href={href} data-testid={"ticket-link-" + id} onClick={(e) => { e.preventDefault(); navigate(href); }}
      style={{ ...MONO, color: "var(--lavender)", textDecoration: "none" }}>{id}</a>
  );
}

/** `N of M done` and a thin bar, when the phase has work that counts. */
function Progress({ phase }: { phase: GoalPhase }) {
  if (phase.total_count <= 0) return null;
  const pct = Math.round((phase.done_count / phase.total_count) * 100);
  return (
    <span style={{ display: "inline-flex", gap: 10, alignItems: "center" }}>
      <span data-testid="phase-count" style={{ ...kitMono, ...FAINT }}>{phase.done_count + " of " + phase.total_count + " done"}</span>
      <span role="progressbar" aria-label="Done" aria-valuemin={0} aria-valuemax={phase.total_count} aria-valuenow={phase.done_count}
        style={{ width: 120, height: 6, border: "1px solid var(--border-default)", display: "inline-block" }}>
        <span style={{ display: "block", height: "100%", width: pct + "%", background: "var(--phosphor)" }} />
      </span>
    </span>
  );
}

function WorkRow({ work }: { work: GoalWork }) {
  return (
    <div data-testid={"work-" + work.id} style={{ display: "flex", gap: 10, alignItems: "center", padding: "5px 0", borderBottom: "1px solid var(--border-hair)" }}>
      <Badge tone={STATUS_TONE[work.status]} data-testid="work-status">{statusLabel(work.status)}</Badge>
      <TicketLink id={work.id} />
      <span style={{ fontSize: 13, flex: 1, minWidth: 0, overflowWrap: "anywhere" }}>{work.title}</span>
      <span data-testid="work-priority" style={{ ...kitMono, ...(work.priority === "low" ? FAINT : {}) }}>{work.priority}</span>
    </div>
  );
}

/** A phase's dropdown: what it is, its finish line, its epic, and the work tied to the epic under the work chips and sort. */
function PhaseDetail({ phase, query, workVars }: { phase: GoalPhase; query: URLSearchParams; workVars: readonly FilterVariable<GoalWork>[] }) {
  const work = sortItems(applyFilters(phase.work, workVars, query), query, WORK_SORTS, WORK_PREFIX);
  return (
    <div data-testid="phase-detail" style={{ display: "flex", flexDirection: "column", gap: 8, padding: "4px 0 12px 26px" }}>
      {phase.description && <div style={{ fontSize: 13.5, color: "var(--text-body)", overflowWrap: "anywhere" }}>{phase.description}</div>}
      {phase.finish_line !== null && (
        <div data-testid="finish-line" style={{ display: "flex", gap: 10, alignItems: "baseline" }}>
          <span style={kitMono}>Finish line</span>
          <span style={{ fontSize: 13.5, color: "var(--text-body)", overflowWrap: "anywhere" }}>{phase.finish_line}</span>
        </div>
      )}
      {phase.epic && (
        <div style={{ display: "flex", gap: 10, alignItems: "baseline" }}>
          <span style={kitMono}>Epic</span>
          {/* an epic not in tickets.db has no Board panel to open (review F12); a merged one still has its ticket */}
          {phase.epic_ticket ? <TicketLink id={phase.epic} /> : <span data-testid="epic-id" style={{ ...MONO, color: "var(--lavender)" }}>{phase.epic}</span>}
          {phase.epic_ticket && <span style={{ fontSize: 13, color: "var(--text-muted)" }}>{phase.epic_ticket.title}</span>}
        </div>
      )}
      <div style={{ display: "flex", flexDirection: "column" }}>
        {phase.work.length === 0 && <span style={{ ...kitMono, ...FAINT }}>{NO_WORK}</span>}
        {phase.work.length > 0 && work.length === 0 && <span data-testid="work-none-match" style={{ ...kitMono, ...FAINT }}>{NO_WORK_MATCH}</span>}
        {work.map((w) => <WorkRow key={w.id} work={w} />)}
      </div>
    </div>
  );
}

/** A phase's row: a toggle (its dropdown open in the URL), its title, its status word, its progress. */
function PhaseRow({ phase, openKey, open, query, workVars }: { phase: GoalPhase; openKey: string; open: boolean; query: URLSearchParams; workVars: readonly FilterVariable<GoalWork>[] }) {
  const toggle = () => setQuery({ [OPEN_KEY]: toggledOpen(new URLSearchParams(window.location.search), openKey) });
  return (
    <div data-testid={"phase-" + openKey} style={{ borderBottom: "1px solid var(--border-hair)" }}>
      <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap", padding: "6px 0" }}>
        <button type="button" aria-expanded={open} data-testid="phase-toggle" onClick={toggle}
          style={{ all: "unset", cursor: "pointer", display: "inline-flex", gap: 8, alignItems: "center", minWidth: 260, flex: "1 1 260px" }}>
          <Icon icon={open ? ChevronDown : ChevronRight} size={14} />
          <span style={{ fontSize: 14, fontWeight: 500, color: "var(--text-bright)" }}>{phase.title}</span>
        </button>
        <span style={{ display: "inline-flex", gap: 8, alignItems: "center" }}>
          <Badge tone={PHASE_TONE[phase.status]} data-testid="phase-status" data-status={phase.status}>{PHASE_WORD[phase.status]}</Badge>
          {phase.status === "epic_missing" && phase.epic && <span data-testid="phase-epic" style={{ ...MONO, color: "var(--lavender)" }}>{phase.epic}</span>}
        </span>
        <Progress phase={phase} />
      </div>
      {open && <PhaseDetail phase={phase} query={query} workVars={workVars} />}
    </div>
  );
}

/** One goal.md: its project, title and where it lives; its phases under the phase chips. */
function GoalCard({ goal, query, open, phaseVars, workVars }: {
  goal: GoalFile; query: URLSearchParams; open: Set<string>; phaseVars: readonly FilterVariable<GoalPhase>[]; workVars: readonly FilterVariable<GoalWork>[];
}) {
  const phases = sortItems(applyFilters(goal.phases, phaseVars, query), query, PHASE_SORTS, PHASE_PREFIX);
  const where = goal.branch ? "goal.md on " + goal.branch : goal.file;
  return (
    <Card data-testid={"goal-" + goal.file}
      label={goal.project + (goal.title ? " - " + goal.title : "")}
      labelRight={<span data-testid="goal-where" title={goal.file} style={{ ...MONO, ...FAINT, textTransform: "none" }}>{where}</span>}>
      {!goal.phases_found && <span data-testid="no-phases" style={{ ...kitMono, ...FAINT }}>{NO_PHASES}</span>}
      {goal.phases_found && goal.phases.length > 0 && phases.length === 0 && <span data-testid="phase-none-match" style={{ ...kitMono, ...FAINT }}>{NO_PHASE_MATCH}</span>}
      {goal.phases_found && phases.map((p) => {
        const key = phaseKey(goal.project, goal.file, p.index);
        return <PhaseRow key={key} phase={p} openKey={key} open={open.has(key)} query={query} workVars={workVars} />;
      })}
    </Card>
  );
}

/** A project or one goal file whose read failed: a short line above the cards; the other cards stay. */
function GoalErrors({ errors }: { errors: readonly GoalError[] }) {
  if (errors.length === 0) return null;
  return (
    <div role="status" data-testid="goal-errors" style={{ display: "flex", flexDirection: "column", gap: 4 }}>
      {errors.map((e, i) => (
        <span key={i} data-testid="goal-error" style={{ ...MONO, color: "var(--danger)", overflowWrap: "anywhere" }}>{e.project + ": " + e.error}</span>
      ))}
    </div>
  );
}

/**
 * The work rows' chips and sort behind one FILTER WORK button (review F7), closed by default and open on
 * its own while the URL sets a work chip or a sort other than the default; a click opens or closes it,
 * written to the URL as `work=open|closed` (review F14), so Back and a reload keep it.
 */
function WorkControls({ query, workVars }: { query: URLSearchParams; workVars: readonly FilterVariable<GoalWork>[] }) {
  const open = workControlsOpen(query, workVars);
  const set = chosenCount(query, workVars);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      <div>
        <Button size="sm" variant="ghost" icon={<Icon icon={ListFilter} size={14} />} aria-expanded={open} data-testid="work-controls-toggle"
          aria-label={"Filter work" + (set ? " · " + set + " set" : "")} title={open ? "Hide the work filters and sort" : "Filter and sort the work rows inside every phase"}
          style={set ? { color: "var(--phosphor)" } : undefined} onClick={() => setQuery({ [WORK_OPEN_KEY]: open ? "closed" : "open" })}>{"Filter work" + (set ? " · " + set : "")}</Button>
      </div>
      {open && (
        <div data-testid="work-controls" style={{ display: "flex", gap: 18, alignItems: "center", flexWrap: "wrap" }}>
          <FilterRow variables={workVars} query={query} />
          <ListSort label="Sort work" name="work" options={WORK_SORTS} prefix={WORK_PREFIX} query={query} />
        </div>
      )}
    </div>
  );
}

/**
 * Workspace › Goals (DASH-D1-076): every project's goal.md phases with their status, read only, polled
 * every 5 s. The view is the URL (memory #381): `open=` the phases whose dropdown is open
 * (`<project>:<phase index>:<goal file>`), `project=` and `phase=` the cards' and phases' chips,
 * `cards.sort=`/`cards.dir=` and `phase.sort=`/`phase.dir=` their sorts, and `work.status=`,
 * `work.priority=`, `work.type=`, `work.sort=` and `work.dir=` the work rows' chips and sort inside every
 * dropdown, and `work=open|closed` whether those controls show. Every chip group holds only the values the answer has. Opening a phase swaps the entry, as a
 * filter does.
 */
export function GoalsScreen() {
  const query = useSearchParams();
  const { data, error } = usePoll<GoalsAnswer>("/api/goals", 5000);
  const all = data && Array.isArray(data.goals) ? data.goals : [];   // a malformed answer reads as no goals, not a crash
  const errors = data && Array.isArray(data.errors) ? data.errors : [];
  const projectVars = withValues(goalFilters(all, query));
  const phaseVars = withValues(phaseFilters(all.flatMap((g) => g.phases), query));
  const workVars = withValues(workFilters(all.flatMap((g) => g.phases.flatMap((p) => p.work)), query));
  const goals = sortItems(applyFilters(all, projectVars, query), query, CARD_SORTS, CARD_PREFIX);
  const open = openKeys(query);
  const main = useScrollMemory<HTMLElement>("goals", data !== null);
  return (
    <>
      <TopBar crumbs={["simplex_mind", "Goals"]} />
      <div style={{ padding: "14px 20px", display: "flex", flexDirection: "column", gap: 10, borderBottom: "1px solid var(--border-soft)" }}>
        <div data-testid="phase-controls" style={{ display: "flex", gap: 18, alignItems: "center", flexWrap: "wrap" }}>
          <FilterRow variables={projectVars} query={query} clearAll={false} />
          <FilterRow variables={phaseVars} query={query} clearKeys={["project"]} />
          <ListSort label="Sort phases" name="phases" options={PHASE_SORTS} prefix={PHASE_PREFIX} query={query} />
          <ListSort label="Sort cards" name="cards" options={CARD_SORTS} prefix={CARD_PREFIX} query={query} />
        </div>
        {workVars.length > 0 && <WorkControls query={query} workVars={workVars} />}
      </div>
      <main ref={main} data-testid="goals" style={{ flex: 1, minHeight: 0, overflow: "auto", padding: 20, display: "flex", flexDirection: "column", gap: 16 }}>
        <GoalErrors errors={errors} />
        {/* no goal file and a read error: the error lines say it all, no "none found" under them (review F10) */}
        <ListState what="goals" data={data} error={error} empty={EMPTY_LINE} count={all.length + errors.length} />
        {goals.map((g) => <GoalCard key={g.file} goal={g} query={query} open={open} phaseVars={phaseVars} workVars={workVars} />)}
      </main>
    </>
  );
}
