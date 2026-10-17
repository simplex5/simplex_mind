import * as React from "react";
import { ListChecks } from "lucide-react";
import { usePoll } from "../api";
import type { RoundsAnswer, RoundsTicket, TicketDetail } from "../api/types";
import { Badge } from "../components/core/Badge";
import { Button } from "../components/core/Button";
import { Card } from "../components/core/Card";
import { StatReadout } from "../components/data/StatReadout";
import { Icon } from "../components/Icon";
import { Inline } from "../checklist/blocks";
import { navigate, queryString, setQuery, useScrollMemory, useSearchParams } from "../router";
import { applyFilters, FilterRow, type FilterVariable, valueCounts } from "../screens/filters";
import { sortItems, SortControls } from "../screens/sort";
import { DashedNote, ErrorNote } from "../screens/states";
import { useGet } from "../screens/useGet";
import { TopBar } from "../shell/TopBar";
import { kitMono } from "../shell/kit";
import { keepProductName } from "../shell/productName";
import {
  CARRIED_FILTERS, CARRIED_LABEL, CARRIED_PREFIX, CARRIED_SORTS, carriedOver, type Cell, defaultRound, PICKER_PREFIX, PICKER_SORTS, pickerFilters,
  roundFilters, ROUND_SORTS, roundLink, type RoundView, roundViews, STEP_FILTERS, STEP_SORTS, stepRows, type StepRow, STEPS_PREFIX,
} from "./model";

function counted<T>(items: readonly T[], variables: readonly FilterVariable<T>[]): Record<string, Record<string, number>> {
  return Object.fromEntries(variables.map((v) => [v.key, valueCounts(items, v)]));
}

const plural = (n: number, word: string) => n + " " + word + (n === 1 ? "" : "s");

/** A step's square: phosphor pass, danger fail, a dashed outline unmarked (WorkspaceScreens.jsx `dot`). */
function square(cell: Exclude<Cell, "absent">): React.CSSProperties {
  return {
    width: 14, height: 14, display: "inline-block", boxSizing: "border-box",
    background: cell === "pass" ? "var(--phosphor)" : cell === "fail" ? "var(--danger)" : "transparent",
    border: cell === "unmarked" ? "2px dashed var(--border-default)" : "none",
  };
}

const CELL_WORD: Record<Exclude<Cell, "absent">, string> = { pass: "pass", fail: "fail", unmarked: "not marked" };

/** Open a ticket's rounds: from no view, a history step (Back returns here); from another view, in place. */
function pick(id: string, query: URLSearchParams) {
  const open = Boolean(query.get("ticket") || query.get("slug"));
  setQuery({ ticket: id, project: null, slug: null, round: null }, open ? {} : { push: true, item: "ticket" });
}

function Picker({ tickets, query, current }: { tickets: readonly RoundsTicket[]; query: URLSearchParams; current: string }) {
  const filters = pickerFilters(tickets);
  const shown = sortItems(applyFilters(tickets, filters, query), query, PICKER_SORTS, PICKER_PREFIX);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      <div style={kitMono}>{"Tickets · " + tickets.length}</div>
      <SortControls options={PICKER_SORTS} query={query} prefix={PICKER_PREFIX} compact name="tickets" />
      <FilterRow variables={filters} query={query} counts={counted(tickets, filters)} />
      <div data-testid="picker" style={{ display: "flex", flexDirection: "column", borderTop: "2px solid var(--border-default)" }}>
        {shown.map((t) => (
          <button key={t.id} type="button" data-testid="picker-row" data-focus="inset" aria-current={t.id === current ? "true" : undefined} onClick={() => pick(t.id, query)}
            style={{ all: "unset", cursor: "pointer", display: "flex", flexDirection: "column", gap: 3, padding: "8px 10px", borderBottom: "1px solid var(--border-hair)", borderLeft: "3px solid " + (t.id === current ? "var(--phosphor)" : "transparent"), background: t.id === current ? "var(--surface-hover)" : "transparent" }}>
            <span style={{ fontFamily: "var(--font-mono)", fontSize: 12, color: "var(--lavender)" }}>{t.id}</span>
            <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)" }}>{keepProductName(t.project) + " · " + plural(t.rounds, "round") + (t.newest ? " · " + t.newest : "")}</span>
          </button>
        ))}
        {shown.length === 0 && <div style={{ ...kitMono, color: "var(--text-faint)", padding: "8px 2px" }}>{tickets.length ? "No ticket matches" : "No ticket has rounds"}</div>}
      </div>
    </div>
  );
}

function RoundCard({ round, selected }: { round: RoundView; selected: boolean }) {
  const n = round.steps.length || 1;
  return (
    <button type="button" data-testid="round-card" data-round={round.n} aria-pressed={selected} onClick={() => setQuery({ round: round.n })}
      style={{ all: "unset", cursor: "pointer", border: "2px solid " + (selected ? "var(--phosphor)" : "var(--border-default)"), padding: "12px 14px", display: "flex", flexDirection: "column", gap: 10 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
        {/* its place among the ticket's rounds, and the file's own NN- as the Checklists list shows it */}
        <span data-testid="round-name" style={{ fontFamily: "var(--font-display)", fontSize: 26, lineHeight: 1, color: "var(--phosphor)" }}>
          {"ROUND " + round.n}
          {round.file.number !== null && <span style={{ fontSize: 18, color: "var(--text-faint)" }}>{" · FILE " + round.file.number}</span>}
        </span>
        {round.live && <span style={{ marginLeft: "auto" }}><Badge tone="accent" dot>Live</Badge></span>}
      </div>
      <div data-testid="round-bar" style={{ display: "flex", height: 10, border: "1px solid var(--border-soft)" }}>
        <span style={{ width: (round.pass / n) * 100 + "%", background: "var(--phosphor)" }}></span>
        <span style={{ width: (round.fail / n) * 100 + "%", background: "var(--danger)" }}></span>
      </div>
      <div data-testid="round-counts" style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-muted)" }}>
        {(round.date ?? "no date") + " · " + round.pass + " pass · " + round.fail + " fail · " + round.unmarked + " unmarked"}
      </div>
    </button>
  );
}

function Legend() {
  const box = (cell: Exclude<Cell, "absent">) => <span style={{ ...square(cell), width: 10, height: 10 }}></span>;
  return <span style={{ display: "flex", gap: 10, alignItems: "center" }}>{box("pass")}pass{box("fail")}fail{box("unmarked")}not marked</span>;
}

function StepHistory({ rows, rounds, selected, query }: { rows: StepRow[]; rounds: RoundView[]; selected: number; query: URLSearchParams }) {
  const shown = sortItems(applyFilters(rows, STEP_FILTERS, query), query, STEP_SORTS, STEPS_PREFIX);
  const th: React.CSSProperties = { padding: "8px 10px", ...kitMono, fontWeight: 500, borderBottom: "2px solid var(--border-default)" };
  return (
    <Card label="Step history" labelRight={<Legend />} padded={false}>
      <div style={{ padding: "10px 14px", borderBottom: "1px solid var(--border-hair)", display: "flex", gap: 20, alignItems: "flex-end", flexWrap: "wrap" }}>
        <SortControls options={STEP_SORTS} query={query} prefix={STEPS_PREFIX} name="steps" />
        <FilterRow variables={STEP_FILTERS} query={query} counts={counted(rows, STEP_FILTERS)} />
      </div>
      <div style={{ overflowX: "auto" }}>
        <table data-testid="step-history" style={{ borderCollapse: "collapse", width: "100%", fontSize: 13 }}>
          <thead><tr>
            <th style={{ ...th, textAlign: "left", padding: "8px 14px" }}>Step</th>
            {rounds.map((r) => <th key={r.n} data-round={r.n} style={{ ...th, width: 70, color: r.index === selected ? "var(--phosphor)" : "var(--text-label)" }}>{r.n}</th>)}
          </tr></thead>
          <tbody>
            {shown.map((row) => (
              <tr key={row.key} data-testid="step-row" data-step={row.id}>
                <td style={{ padding: "8px 14px", borderBottom: "1px solid var(--border-hair)" }}>
                  <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--lavender)", marginRight: 10 }}>{row.id}</span><Inline text={row.title} />
                </td>
                {rounds.map((r) => {
                  const cell = row.cells[r.index] as Cell;
                  const to = cell === "absent" ? null : roundLink(r, row.id);
                  return (
                    <td key={r.n} data-cell={cell} style={{ textAlign: "center", borderBottom: "1px solid var(--border-hair)", background: r.index === selected ? "var(--surface-hover)" : "transparent" }}>
                      {cell === "absent" ? <span title={"Round " + r.n + " has no such step"} style={{ ...kitMono, color: "var(--text-faint)" }}>·</span>
                        : <button type="button" aria-label={"Round " + r.n + " " + row.id + " " + CELL_WORD[cell]} disabled={!to} onClick={to ? () => navigate(to) : undefined}
                          style={{ all: "unset", cursor: to ? "pointer" : "default", display: "inline-flex" }}><span style={square(cell)}></span></button>}
                    </td>
                  );
                })}
              </tr>
            ))}
            {shown.length === 0 && <tr><td colSpan={rounds.length + 1} style={{ ...kitMono, color: "var(--text-faint)", padding: "12px 14px" }}>{rows.length ? "No step matches" : "No steps"}</td></tr>}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

function Summary({ round, slugLink }: { round: RoundView; slugLink: boolean }) {
  const to = roundLink(round);
  return (
    <Card label={"Round " + round.n} titleBlock={{ left: round.file.name, right: round.date ?? "" }} data-testid="round-summary">
      <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <div style={{ fontSize: 13.5, textWrap: "pretty" }}>{keepProductName(round.note || round.file.path_rel)}</div>
        <div style={{ display: "flex", gap: 24 }}>
          <StatReadout label="Pass" value={round.pass} />
          <StatReadout label="Fail" value={round.fail} deltaTone="danger" />
        </div>
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
          <Button size="sm" variant="secondary" icon={<Icon icon={ListChecks} size={14} />} disabled={!to} onClick={to ? () => navigate(to) : undefined}>Open round</Button>
          {slugLink && <Button size="sm" variant="ghost" onClick={() => setQuery({ ticket: null, round: null, project: round.file.project, slug: round.slug })}>{"All rounds of " + round.slug}</Button>}
        </div>
      </div>
    </Card>
  );
}

function Carried({ rows, rounds, cur, query }: { rows: StepRow[]; rounds: RoundView[]; cur: number; query: URLSearchParams }) {
  const prev = rounds[cur - 1];
  const carried = carriedOver(rows, cur);
  const shown = sortItems(applyFilters(carried, CARRIED_FILTERS, query), query, CARRIED_SORTS, CARRIED_PREFIX);
  return (
    <Card label={prev ? "Carried over from round " + prev.n : "Carried over"} data-testid="carried">
      {!prev ? <span style={{ fontSize: 13, color: "var(--text-faint)" }}>No earlier round.</span>
        : !carried.length ? <span style={{ fontSize: 13, color: "var(--text-faint)" }}>Nothing failed in the previous round.</span> : (
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            <div style={{ display: "flex", gap: 20, alignItems: "flex-end", flexWrap: "wrap" }}>
              <SortControls options={CARRIED_SORTS} query={query} prefix={CARRIED_PREFIX} name="carried over" />
              <FilterRow variables={CARRIED_FILTERS} query={query} counts={counted(carried, CARRIED_FILTERS)} />
            </div>
            {shown.length === 0 && <span style={{ ...kitMono, color: "var(--text-faint)" }}>No step matches</span>}
            {shown.map(({ row, now }) => (
              <div key={row.key} data-testid="carried-row" style={{ display: "flex", gap: 10, alignItems: "center", fontSize: 13 }}>
                <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--lavender)", minWidth: 24 }}>{row.id}</span>
                <span style={{ flex: 1 }}><Inline text={row.title} /></span>
                <Badge tone={now === "passes" ? "ok" : now === "fails" ? "danger" : "neutral"}>{CARRIED_LABEL[now]}</Badge>
              </div>
            ))}
          </div>
        )}
    </Card>
  );
}

/**
 * Workspace › Rounds (DASH-D1-031): a ticket's manual-test rounds, polled every 5 s so the Live
 * round follows the runner's marks. The view is the URL (memory #381): `?ticket=` (or
 * `?project=&slug=`), `round=` (the selected round), the rounds' `sort=`, `dir=`, `result=` and `repo=`, the
 * step history's `failing=`, `changed=`, `steps.sort=` and `steps.dir=`, the carried-over list's `carried=`,
 * `carried.sort=` and `carried.dir=`, and the picker's `picker.sort=`, `picker.dir=` and
 * `picker.project=`.
 */
export function RoundsScreen() {
  const query = useSearchParams();
  const ticket = query.get("ticket") ?? "";
  const slug = query.get("slug") ?? "";
  const project = query.get("project") ?? "";
  const view: Record<string, string> | null = ticket ? { ticket } : slug && project ? { project, slug } : null;
  const { data, error } = usePoll<RoundsAnswer>("/api/rounds" + (view ? queryString(new URLSearchParams(view)) : ""), 5000);
  const detail = useGet<TicketDetail>(ticket ? "/api/tickets/" + encodeURIComponent(ticket) : null);
  const content = useScrollMemory<HTMLElement>("rounds", data !== null);
  const side = useScrollMemory<HTMLElement>("rounds-picker", data !== null);

  const rounds = roundViews(data?.rounds ?? []);
  const rows = stepRows(rounds);
  const named = rounds.findIndex((r) => r.n === query.get("round"));
  const selected = named >= 0 ? named : defaultRound(rounds);
  const cur = rounds[selected];
  const filters = roundFilters(rounds);
  const shown = sortItems(applyFilters(rounds, filters, query), query, ROUND_SORTS);
  const label = ticket || slug;
  const newest = rounds[rounds.length - 1];
  const title = ticket ? detail.data?.title ?? newest?.note ?? "" : slug;
  const current = rounds[defaultRound(rounds)];
  const currentLink = current ? roundLink(current) : null;

  return (
    <>
      <TopBar crumbs={label ? ["simplex_mind", "Rounds", label] : ["simplex_mind", "Rounds"]}
        actions={currentLink && <Button size="sm" icon={<Icon icon={ListChecks} size={14} />} onClick={() => navigate(currentLink)}>Open current round</Button>} />
      <div style={{ flex: 1, minHeight: 0, display: "flex" }}>
        <aside ref={side} style={{ width: 280, flex: "none", overflow: "auto", padding: 16, borderRight: "2px solid var(--border-default)" }}>
          {data && <Picker tickets={data.tickets} query={query} current={ticket} />}
        </aside>
        <main ref={content} data-testid="rounds" style={{ flex: 1, minWidth: 0, overflow: "auto", padding: 20, display: "flex", flexDirection: "column", gap: 20 }}>
          {error && <ErrorNote what="rounds" error={error} />}
          {!view && <DashedNote testId="pick">Pick a ticket to see its rounds</DashedNote>}
          {view && data === null && !error && <DashedNote testId="loading">Loading rounds…</DashedNote>}
          {view && data !== null && rounds.length === 0 && <DashedNote testId="empty">{keepProductName("No rounds for " + label)}</DashedNote>}
          {view && cur && (
            <>
              <div>
                <div data-testid="rounds-head" style={kitMono}>{label + " · " + plural(rounds.length, "round")}</div>
                <h1 style={{ margin: "6px 0 0", fontFamily: "var(--font-display)", fontSize: "var(--display-lg)", fontWeight: 400, lineHeight: 1, textTransform: "uppercase", color: "var(--phosphor)" }}>{keepProductName(title)}</h1>
              </div>
              <div style={{ display: "flex", gap: 20, alignItems: "flex-end", flexWrap: "wrap" }}>
                <SortControls options={ROUND_SORTS} query={query} />
                <FilterRow variables={filters} query={query} counts={counted(rounds, filters)} />
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill,minmax(200px,1fr))", gap: 14 }}>
                {shown.map((r) => <RoundCard key={r.n} round={r} selected={r.index === selected} />)}
                {shown.length === 0 && <div style={{ ...kitMono, color: "var(--text-faint)" }}>No round matches</div>}
              </div>
              <StepHistory rows={rows} rounds={shown} selected={selected} query={query} />
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(280px,1fr))", gap: 16 }}>
                <Summary round={cur} slugLink={Boolean(ticket)} />
                <Carried rows={rows} rounds={rounds} cur={selected} query={query} />
              </div>
            </>
          )}
        </main>
      </div>
    </>
  );
}
