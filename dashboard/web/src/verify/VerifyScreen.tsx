import * as React from "react";
import { ArrowUpRight, Check, ListFilter, RotateCcw } from "lucide-react";
import { ApiError, apiPost, usePoll } from "../api";
import type { Capture, FailedStep, Issue, IssueAfter, IssueList, IssueProject, IssueSpend, IssueVerify, VerifiedIssue } from "../api/types";
import { useCaptures } from "../captures/CapturesProvider";
import { runnerPath } from "../checklist/route";
import { Badge } from "../components/core/Badge";
import { Button } from "../components/core/Button";
import { Card } from "../components/core/Card";
import { Input } from "../components/forms/Input";
import { Select } from "../components/forms/Select";
import { Icon } from "../components/Icon";
import { SEVERITY_TONE } from "../issues/model";
import { navigate, openItem, queryString, setQuery, useScrollMemory, useSearchParams } from "../router";
import { applyFilters, chosenCount, FilterRow, type FilterVariable } from "../screens/filters";
import { sortItems, SortControls, type SortOption } from "../screens/sort";
import { DashedNote, ErrorNote, ListState } from "../screens/states";
import { useGet } from "../screens/useGet";
import { TopBar } from "../shell/TopBar";
import { kitMono } from "../shell/kit";
import { keepOwnCase } from "../shell/productName";
import { useToast } from "../shell/toast";
import { useWidth } from "../shell/useWidth";
import { CompareView, NO_AFTER_YET, NO_BEFORE, BEFORE_GONE } from "./CompareView";
import {
  afterOptions, ago, fixingSession, type FailedStepRow, nextAfter, NO_AFTER, passNow, QUEUE_SORTS, queueFilters, shortSession, STEP_SORTS,
  stepFilters, STEPS_PREFIX, WAITING,
} from "./model";

/** The queues poll like the other screens (CLAUDE.md.ref: live updates poll every 5 seconds). */
export const VERIFY_POLL_MS = 5000;
/** The queue stands beside the detail from this width (README §2b); below it stacks on top. */
export const QUEUE_BESIDE_MIN_WIDTH = 1100;
export const QUEUE_EMPTY = "Nothing to re-test. Issues land here when the agent marks them fixed.";
export const QUEUE_NONE_MATCH = "No fixed issues match these filters";
export const STEPS_EMPTY = "No failed steps in the pending checklists";
export const STEPS_NONE_MATCH = "No failed steps match these filters";
export const DETAIL_EMPTY = "Re-test queue is empty";
export const NO_SESSION = "No session recorded";
export const STILL_BROKEN_LABEL = "Still broken? What you see now";
/** The disclosure under a refusal that carries the brain's full text (`detail`). */
export const FULL_TEXT = "Full refusal text";

/** Bold and code markup off a step title, as the prototype's queue shows it. */
const plain = (title: string) => title.replace(/\*\*|`/g, "");
const stepKey = (s: Pick<FailedStep, "project" | "date" | "name" | "step_id">) => `${s.project}/${s.date}/${s.name}#${s.step_id}`;

/** Rows this page has just moved out of a queue, by key, with when; hidden until a poll sent after that answers. */
type Left = Record<string, number>;
const stillLeft = (left: Left, startedAt: number | null) => (key: string) => left[key] !== undefined && (startedAt ?? 0) <= (left[key] as number);

/**
 * A queue's head: its mono title with the count, then a compact sort (select and arrow) and a filter
 * button naming how many chips are set, which opens the chip row (as a Board column's head).
 */
function QueueHead<T>({ title, name, testId, sorts, filters, query, prefix = "" }: {
  title: string; name: string; testId: string; sorts: readonly SortOption<T>[]; filters: readonly FilterVariable<T>[]; query: URLSearchParams; prefix?: string;
}) {
  const [open, setOpen] = React.useState(false);
  const set = chosenCount(query, filters);
  return (
    <div data-testid={testId} style={{ display: "flex", flexDirection: "column", gap: 8, padding: "14px 16px 8px" }}>
      <div style={kitMono}>{title}</div>
      <div style={{ display: "flex", gap: 4, alignItems: "center" }}>
        <SortControls options={sorts} query={query} prefix={prefix} compact name={name} />
        <Button size="sm" variant="ghost" icon={<Icon icon={ListFilter} size={14} />} aria-expanded={open} aria-label={"Filter " + name + (set ? " · " + set + " set" : "")}
          data-testid={testId + "-filter"} title={open ? "Hide the filters" : "Filter this queue"} style={set ? { color: "var(--phosphor)" } : undefined}
          onClick={() => setOpen((o) => !o)}>{set ? String(set) : null}</Button>
      </div>
      {open && <FilterRow variables={filters} query={query} />}
    </div>
  );
}

function QueueRow({ issue, chosen, now }: { issue: Issue; chosen: boolean; now: number }) {
  const since = ago(issue.updated_at ?? issue.created_at, now);
  return (
    <button type="button" data-testid={"queue-row-" + issue.id} data-focus="inset" aria-current={chosen ? "true" : undefined} onClick={() => openItem("id", issue.id)}
      style={{ all: "unset", boxSizing: "border-box", width: "100%", display: "block", padding: "11px 16px", cursor: "pointer", borderLeft: "3px solid " + (chosen ? "var(--accent)" : "transparent"), background: chosen ? "var(--surface-hover)" : "transparent", borderBottom: "1px solid var(--border-hair)" }}>
      <span style={{ display: "flex", gap: 6, alignItems: "center", flexWrap: "wrap" }}>
        <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)", whiteSpace: "nowrap" }}>{issue.id}</span>
        {issue.severity && <Badge tone={SEVERITY_TONE[issue.severity]}>{issue.severity}</Badge>}
        {since && <span data-testid="updated-ago" title="When the ticket was last written (the brain keeps no time of the fix)" style={{ marginLeft: "auto", fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)", whiteSpace: "nowrap" }}>{"updated " + since + " ago"}</span>}
      </span>
      <span style={{ display: "block", fontSize: 13.5, fontWeight: 500, marginTop: 6, overflowWrap: "anywhere" }}>{issue.title || "Untitled issue"}</span>
      <span style={{ display: "block", fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)", marginTop: 4 }}>{issue.project}</span>
    </button>
  );
}

function StepRow({ step, busy, onPass }: { step: FailedStep; busy: boolean; onPass: () => void }) {
  return (
    <div data-testid={"step-row-" + stepKey(step)} style={{ padding: "8px 16px", borderBottom: "1px solid var(--border-hair)", display: "flex", flexDirection: "column", gap: 6 }}>
      <div style={{ display: "flex", gap: 8, alignItems: "baseline" }}>
        <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, fontWeight: 600, background: "var(--danger)", color: "var(--void)", padding: "0 5px", flex: "none" }}>{step.step_id}</span>
        <span style={{ fontSize: 13, overflowWrap: "anywhere" }}>{plain(step.title)}</span>
      </div>
      <div style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)", overflowWrap: "anywhere" }}>{step.project + " · " + step.name}</div>
      <div style={{ display: "flex", gap: 6 }}>
        <Button size="sm" variant="secondary" disabled={busy} onClick={onPass}>Passes now</Button>
        {/* the runner of its checklist, with ?step= naming the step */}
        <Button size="sm" variant="ghost" onClick={() => navigate(runnerPath(step.project, step.date, step.name) + queryString(new URLSearchParams({ step: step.step_id })))}>Open step</Button>
      </div>
    </div>
  );
}

/** A verdict this page sent and the answer: the issue left the queue. */
export interface Verdict {
  result: IssueVerify["result"];
  issue: VerifiedIssue;
}

/**
 * The open issue (README §2b): `<ID> · fixed in <session>`, its title, Open issue; the compare view
 * with the After screenshot select (the server's pick by default, ruling R-D31); what should be true
 * now and what Claude changed; and the footer's Verified and Still broken (ruling R-D29). A refusal
 * (409: the closure guard, open findings) shows its text here and changes nothing.
 */
function Detail({ issue, captures, issues, onVerdict }: { issue: Issue; captures: readonly Capture[] | null; issues: readonly Issue[]; onVerdict: (v: Verdict) => void }) {
  const base = "/api/issues/" + encodeURIComponent(issue.id);
  const spend = useGet<IssueSpend>(base + "/spend");
  const auto = usePoll<IssueAfter>(base + "/after", VERIFY_POLL_MS);
  const [choice, setChoice] = React.useState<string | undefined>(undefined);
  const [text, setText] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [refusal, setRefusal] = React.useState<{ message: string; detail: string | null } | null>(null);
  const list = captures ?? [];
  const autoCapture = auto.data?.capture ?? null;
  const afterId = choice !== undefined ? choice || null : autoCapture?.id ?? null;
  const afterCapture = afterId ? list.find((c) => c.id === afterId) ?? (autoCapture?.id === afterId ? autoCapture : null) : null;
  const beforeId = issue.capture && issue.capture_path ? issue.capture : null;
  const beforeCapture = beforeId ? list.find((c) => c.id === beforeId) ?? null : null;
  const options = afterOptions(list, issue.capture, issues);
  if (afterId && !options.some((o) => o.value === afterId)) options.push({ value: afterId, label: afterCapture ? afterCapture.name : afterId });
  const history = Array.isArray(spend.data?.history) ? spend.data.history : null;
  const fix = fixingSession(history);

  const send = async (result: IssueVerify["result"]) => {
    const note = text.trim();
    const body: IssueVerify = note ? { result, note } : { result };
    setBusy(true);
    setRefusal(null);
    try {
      const answer = await apiPost<VerifiedIssue>(base + "/verify", body);
      onVerdict({ result, issue: answer });
    } catch (err) {
      setRefusal({ message: err instanceof Error ? err.message : String(err), detail: err instanceof ApiError ? err.detail : null });
      setBusy(false);
    }
  };

  return (
    <div data-testid="verify-detail" style={{ display: "flex", flexDirection: "column", gap: 18, minWidth: 0, maxWidth: 1100 }}>
      <div style={{ display: "flex", gap: 12, alignItems: "flex-end", flexWrap: "wrap" }}>
        <div style={{ flex: "1 1 320px", minWidth: 0 }}>
          <div data-testid="fixed-in" style={kitMono} title={fix?.session ?? undefined}>{issue.id + " · " + (fix?.session ? "fixed in " + shortSession(fix.session) : "fixed")}</div>
          <h2 style={{ margin: "6px 0 0", fontFamily: "var(--font-display)", fontSize: "var(--display-md)", fontWeight: 400, lineHeight: 1.1, textTransform: "uppercase", color: "var(--phosphor)", overflowWrap: "anywhere" }}>{issue.title || "Untitled issue"}</h2>
        </div>
        <Button size="sm" variant="ghost" icon={<Icon icon={ArrowUpRight} size={14} />} onClick={() => navigate("/review/issues?id=" + encodeURIComponent(issue.id))}>Open issue</Button>
      </div>
      <CompareView before={{ id: beforeId, capture: beforeCapture, missing: issue.capture ? BEFORE_GONE : NO_BEFORE }} after={{ id: afterId, capture: afterCapture, missing: NO_AFTER_YET }} />
      <div style={{ display: "flex", gap: 10, alignItems: "flex-end", flexWrap: "wrap" }}>
        <div style={{ flex: "1 1 260px" }}>
          <Select label="After screenshot" aria-label="After screenshot" value={afterId ?? NO_AFTER} options={options} onChange={(e) => setChoice(e.target.value)} />
        </div>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(260px,1fr))", gap: 16 }}>
        <Card quiet label="What should be true now" data-testid="expected-card">
          <div style={{ display: "flex", flexDirection: "column", gap: 8, fontSize: 13.5 }}>
            {issue.expected.trim()
              ? <div style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{issue.expected}</div>
              : <span style={{ fontSize: 13, color: "var(--text-faint)" }}>No expected result written</span>}
            {issue.repro.length > 0 && <ol style={{ margin: 0, paddingLeft: 20, color: "var(--text-muted)", fontSize: 13 }}>{issue.repro.map((s, k) => <li key={k}>{s}</li>)}</ol>}
          </div>
        </Card>
        <Card quiet label="What the agent changed" data-testid="changed-card">
          {spend.error ? <ErrorNote what="session history" error={spend.error} />
            : history === null ? <span style={{ fontSize: 13, color: "var(--text-faint)" }}>Loading…</span>
            : fix ? (
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                <div style={{ fontSize: 13.5, overflowWrap: "anywhere" }}>{fix.summary}</div>
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>{fix.files.map((f) => <span key={f} style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--lavender)", border: "1px solid var(--border-soft)", padding: "1px 6px", overflowWrap: "anywhere" }}>{f}</span>)}</div>
              </div>
            ) : <span style={{ fontSize: 13, color: "var(--text-faint)" }}>{NO_SESSION}</span>}
        </Card>
      </div>
      <div data-testid="verify-footer" style={{ borderTop: "2px solid var(--border-default)", paddingTop: 16, display: "flex", flexDirection: "column", gap: 10 }}>
        <div style={{ display: "flex", gap: 12, alignItems: "flex-end", flexWrap: "wrap" }}>
          <Button icon={<Icon icon={Check} size={16} />} disabled={busy} onClick={() => void send("verified")}>Verified</Button>
          <div style={{ flex: "1 1 260px" }}><Input label={STILL_BROKEN_LABEL} aria-label={STILL_BROKEN_LABEL} value={text} disabled={busy} onChange={(e) => setText(e.target.value)} /></div>
          <Button variant="danger" icon={<Icon icon={RotateCcw} size={16} />} disabled={busy} onClick={() => void send("still broken")}>Still broken</Button>
        </div>
        {refusal !== null && (
          <div role="alert" data-testid="verify-refusal" style={{ border: "2px solid var(--danger)", padding: "8px 12px", display: "flex", flexDirection: "column", gap: 8 }}>
            <div data-testid="verify-refusal-message" style={{ fontSize: 13, color: "var(--danger)", overflowWrap: "anywhere" }}>{keepOwnCase(refusal.message)}</div>
            {refusal.detail !== null && (
              <details data-testid="verify-refusal-detail">
                <summary style={{ ...kitMono, cursor: "pointer" }}>{FULL_TEXT}</summary>
                <pre style={{ margin: "8px 0 0", padding: "8px 10px", background: "var(--void)", fontFamily: "var(--font-mono)", fontSize: 12, color: "var(--text-muted)", whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{refusal.detail}</pre>
              </details>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

/**
 * Review › Verify (README §2b; DASH-D1-010, DASH-D1-028): the issues Claude marked fixed
 * (pending_user_verification), and the checklist steps marked fail, each queue with its sort and
 * chips; and the open issue's before and after. The view is the URL (memory #381): `?id=` the open
 * issue (the first of the queue as sorted is written there when none is), `sort=`, `dir=`, `project=`, `severity=` for the
 * issue queue, `steps.sort=`, `steps.dir=`, `steps.project=` for the steps, `view=slider`. After a
 * verdict the issue leaves the queue and the next one opens.
 */
export function VerifyScreen() {
  const query = useSearchParams();
  const width = useWidth();
  const beside = width >= QUEUE_BESIDE_MIN_WIDTH;
  const toast = useToast();
  const poll = usePoll<IssueList>("/api/issues", VERIFY_POLL_MS);
  const stepsPoll = usePoll<FailedStep[]>("/api/verify/failed-steps", VERIFY_POLL_MS);
  const captures = useCaptures();
  const [answered, setAnswered] = React.useState<Left>({});
  const [passed, setPassed] = React.useState<Left>({});
  const [passing, setPassing] = React.useState<Record<string, boolean>>({});
  const data = poll.data && Array.isArray(poll.data.issues) ? poll.data : null;
  const projects: IssueProject[] = data && Array.isArray(data.projects) ? data.projects : [];
  const gone = stillLeft(answered, poll.startedAt);
  const waiting = (data?.issues ?? []).filter((i) => i.status === WAITING && !gone(i.id));
  const filters = queueFilters(waiting, projects);
  const list = sortItems(applyFilters(waiting, filters, query), query, QUEUE_SORTS);
  const id = query.get("id");
  const current = id ? waiting.find((i) => i.id === id) ?? null : list[0] ?? null;
  // Without ?id= the first of the queue is opened, and written to the URL at once (a replace), so the
  // open issue changes only by the user's choice or after their own verdict, never because a poll
  // re-sorted the queue under them.
  const firstPick = !id && data !== null ? list[0]?.id ?? null : null;
  React.useEffect(() => {
    if (firstPick) setQuery({ id: firstPick });
  }, [firstPick]);

  const stepsData = Array.isArray(stepsPoll.data) ? stepsPoll.data : null;
  const stepGone = stillLeft(passed, stepsPoll.startedAt);
  const steps: FailedStepRow[] = (stepsData ?? []).map((s, order) => ({ ...s, order })).filter((s) => !stepGone(stepKey(s)));
  const sFilters = stepFilters(steps, projects);
  const stepList = sortItems(applyFilters(steps, sFilters, query), query, STEP_SORTS, STEPS_PREFIX);
  const queueRef = useScrollMemory<HTMLDivElement>("verify-queue", data !== null);
  const now = Date.now();

  const onVerdict = ({ result, issue }: Verdict) => {
    setAnswered((a) => ({ ...a, [issue.id]: Date.now() }));
    if (issue.warning) toast(keepOwnCase(issue.warning), "warn");
    else if (result === "verified") toast(issue.id + " verified");
    else toast(issue.id + " reopened", "warn");
    poll.refresh();
    setQuery({ id: nextAfter(list, issue.id) });
  };

  const pass = async (step: FailedStep) => {
    const key = stepKey(step);
    setPassing((p) => ({ ...p, [key]: true }));
    try {
      await passNow(step);
      setPassed((p) => ({ ...p, [key]: Date.now() }));
      toast(step.step_id + " now passes");
      stepsPoll.refresh();
    } catch (err) {
      toast(keepOwnCase(step.step_id + ": " + (err instanceof Error ? err.message : String(err))), "danger");
      stepsPoll.refresh();
    } finally {
      setPassing((p) => {
        const { [key]: _done, ...rest } = p;
        void _done;
        return rest;
      });
    }
  };

  let detail: React.ReactNode;
  if (current) {
    detail = <Detail key={current.id} issue={current} captures={captures.captures} issues={data?.issues ?? []} onVerdict={onVerdict} />;
  } else if (poll.error && data === null) {
    detail = <ErrorNote what="issues" error={poll.error} />;
  } else if (data === null) {
    detail = <DashedNote testId="loading">Loading issues…</DashedNote>;
  } else if (id) {
    detail = <DashedNote testId="not-waiting">{id + " is not waiting for your check"}</DashedNote>;
  } else {
    detail = <DashedNote testId="detail-empty">{DETAIL_EMPTY}</DashedNote>;
  }

  const queueTitle = "Fixed · waiting for you · " + (list.length === waiting.length ? list.length : list.length + " of " + waiting.length);
  const stepsTitle = "Failed steps to re-run · " + (stepList.length === steps.length ? stepList.length : stepList.length + " of " + steps.length);
  return (
    <>
      <TopBar crumbs={["simplex_mind", "Review", "Verify"]} />
      <div style={{ flex: 1, minHeight: 0, display: "grid", gridTemplateColumns: beside ? "280px minmax(0,1fr)" : "minmax(0,1fr)", gridTemplateRows: beside ? "minmax(0,1fr)" : "auto", overflow: beside ? "hidden" : "auto", alignContent: "start" }}>
        <div ref={queueRef} data-testid="verify-queue" style={{ borderRight: beside ? "1px solid var(--border-soft)" : 0, borderBottom: beside ? 0 : "1px solid var(--border-soft)", maxHeight: beside ? "none" : 260, overflow: "auto", minHeight: 0 }}>
          <QueueHead title={queueTitle} name="fixed issues" testId="queue-head" sorts={QUEUE_SORTS} filters={filters} query={query} />
          {(list.length === 0 || poll.error) && (
            <div style={{ padding: "0 16px 12px" }}>
              <ListState what="issues" data={data} error={poll.error} count={list.length} empty={waiting.length ? QUEUE_NONE_MATCH : QUEUE_EMPTY} />
            </div>
          )}
          {list.map((i) => <QueueRow key={i.id} issue={i} chosen={i.id === current?.id} now={now} />)}
          <div style={{ height: 10 }} />
          <QueueHead title={stepsTitle} name="failed steps" testId="steps-head" sorts={STEP_SORTS} filters={sFilters} query={query} prefix={STEPS_PREFIX} />
          {(stepList.length === 0 || stepsPoll.error) && (
            <div style={{ padding: "0 16px 12px" }}>
              <ListState what="failed steps" data={stepsData} error={stepsPoll.error} count={stepList.length} empty={steps.length ? STEPS_NONE_MATCH : STEPS_EMPTY} />
            </div>
          )}
          {stepList.map((s) => <StepRow key={stepKey(s)} step={s} busy={Boolean(passing[stepKey(s)])} onPass={() => void pass(s)} />)}
        </div>
        <main data-testid="verify-pane" style={{ padding: 20, overflow: beside ? "auto" : "visible", minWidth: 0, minHeight: 0 }}>{detail}</main>
      </div>
    </>
  );
}

