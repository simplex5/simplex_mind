import { afterEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { App } from "../App";
import type { ChecklistSummary, Project, Round, RoundsAnswer, RoundsTicket } from "../api/types";
import { parentOf } from "../shell/back";
import { carriedOver, defaultRound, roundLink, roundViews, stepRows } from "./model";

// The Rounds page (DASH-D1-031): the model (step matching across rounds, carried over, the chips'
// tests), and the screen over a stubbed /api/rounds: the cards, the step history and its chips, the
// summary and carried-over cards, the picker, the URL keys and the links to the runner.

function round(n: string, date: string, over: Partial<Round> = {}): Round {
  const name = `01-${date}_rounds-page-manual-tests.md`;
  return {
    n, date, file: { project: "alpha", path_rel: `testing/${date}/completed/${name}`, name, number: "01" }, slug: "rounds-page", note: "Round " + n + " note",
    pending: false, live: false, results: {}, steps: [], ...over,
  };
}

const steps = (...pairs: [string, string][]) => pairs.map(([id, title]) => ({ id, title }));

// Four rounds of ALPH-T9-001, oldest first: A2 is renamed in round 03 (same id, new title), A3 is
// renumbered to A4 in round 03 (new id, same title), round 04 is Live.
const ROUNDS: Round[] = [
  round("01", "2026-10-10", { steps: steps(["A1", "Open the page"], ["A2", "Sort by date"], ["A3", "Filter by project"]), results: { A1: "pass", A2: "fail", A3: "fail" } }),
  round("02", "2026-10-11", { steps: steps(["A1", "Open the page"], ["A2", "Sort by date"], ["A3", "Filter by project"]), results: { A1: "pass", A2: "fail", A3: "pass" } }),
  round("03", "2026-10-12", { steps: steps(["A1", "Open the page"], ["A2", "Sort by round date"], ["A4", "Filter by project"]), results: { A1: "fail", A2: "pass", A4: null } }),
  round("04", "2026-10-13", {
    pending: true, live: true, file: { project: "alpha", path_rel: "testing/2026-10-13/04-2026-10-13_rounds-page-manual-tests.md", name: "04-2026-10-13_rounds-page-manual-tests.md", number: "04" },
    steps: steps(["A1", "Open the page"], ["A2", "Sort by round date"], ["A4", "Filter by project"]), results: { A1: "pass", A2: null, A4: null },
  }),
];

const TICKETS: RoundsTicket[] = [
  { id: "ALPH-T9-001", project: "alpha", rounds: 4, newest: "2026-10-13" },
  { id: "BETA-T9-002", project: "beta", rounds: 1, newest: "2026-10-16" },
  { id: "ALPH-T9-003", project: "alpha", rounds: 2, newest: "2026-10-01" },
];

describe("the model", () => {
  it("matches steps by id and title, so a renamed or renumbered step is a new row", () => {
    const rows = stepRows(ROUNDS);
    expect(rows.map((r) => [r.id, r.title, r.cells.join(" ")])).toEqual([
      ["A1", "Open the page", "pass pass fail pass"],
      ["A2", "Sort by round date", "absent absent pass unmarked"],
      ["A4", "Filter by project", "absent absent unmarked unmarked"],
      ["A2", "Sort by date", "fail fail absent absent"],
      ["A3", "Filter by project", "fail pass absent absent"],
    ]);
    // failing now: its latest pass or fail is a fail; changed: passed in one round, failed in another
    expect(rows.map((r) => [r.failing, r.changed])).toEqual([[false, true], [false, false], [false, false], [true, false], [false, true]]);
  });

  it("collapses whitespace in a title, so a re-wrapped title is the same step", () => {
    const rows = stepRows([round("01", "2026-10-10", { steps: steps(["A1", "Open  the\tpage"]) }), round("02", "2026-10-11", { steps: steps(["A1", "Open the page"]) })]);
    expect(rows).toHaveLength(1);
  });

  it("carries over the steps that failed in the round before, and how they stand now", () => {
    const rows = stepRows(ROUNDS);
    expect(carriedOver(rows, 0)).toEqual([]);
    expect(carriedOver(rows, 1).map((c) => [c.row.id, c.now])).toEqual([["A2", "fails"], ["A3", "passes"]]);
    // round 03: A2 failed in 02 under its old title; the renamed A2 is another step, so it was not re-run
    expect(carriedOver(rows, 2).map((c) => [c.row.id, c.row.title, c.now])).toEqual([["A2", "Sort by date", "not-run"]]);
    expect(carriedOver(rows, 3).map((c) => [c.row.id, c.now])).toEqual([["A1", "passes"]]);
  });

  it("counts each round and tells failures from all passed", () => {
    const views = roundViews([...ROUNDS, round("05", "2026-10-14", { steps: steps(["A1", "x"]), results: { A1: "pass" } })]);
    expect(views.map((v) => [v.pass, v.fail, v.unmarked, v.outcome])).toEqual([
      [1, 2, 0, "failures"], [2, 1, 0, "failures"], [1, 1, 1, "failures"], [1, 0, 2, null], [1, 0, 0, "passed"],
    ]);
  });

  it("selects the Live round when the URL names none, also when a completed round is newer, else the newest", () => {
    const live = round("02", "2026-10-11", { pending: true, live: true });
    expect(defaultRound([round("01", "2026-10-10"), live, round("03", "2026-10-12")])).toBe(1);
    expect(defaultRound([round("01", "2026-10-10"), round("02", "2026-10-11")])).toBe(1);
    expect(defaultRound([round("01", "2026-10-10"), round("02", "2026-10-11"), round("03", "2026-10-12")])).toBe(2);
  });

  it("links a round and a step to the runner by the day folder, completed or pending", () => {
    expect(roundLink(ROUNDS[0] as Round)).toBe("/checklists/alpha/2026-10-10/01-2026-10-10_rounds-page-manual-tests.md");
    expect(roundLink(ROUNDS[3] as Round, "A2")).toBe("/checklists/alpha/2026-10-13/04-2026-10-13_rounds-page-manual-tests.md?step=A2");
    expect(roundLink(round("01", "2026-10-10", { file: { project: "alpha", path_rel: "testing/loose-manual-tests.md", name: "loose-manual-tests.md", number: null } }))).toBeNull();
  });
});

// -- the screen

const PROJECTS: Project[] = [
  { name: "alpha", path: "/p/alpha", prefix: "ALPH", branch: "alpha-branch", active: true, checklists_enabled: true, path_exists: true,
    created_at: null, modified_at: null, dates_estimated: false },
];

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function stubFetch(rounds: Round[] = ROUNDS, extra: Record<string, unknown> = {}): string[] {
  const calls: string[] = [];
  vi.stubGlobal("fetch", vi.fn(async (path: string) => {
    calls.push(path);
    if (path in extra) return json(extra[path]);
    if (path === "/api/health") return json({ ok: true, version: "0.1.0", brain_root: "/b", brain_found: true });
    if (path === "/api/projects") return json(PROJECTS);
    if (path === "/api/overview") return json({ open: 0, awaiting_you: 0, pending_checklists: 0, memories_active: 0, resume_line: null, distill_pending: 0, sweep_pending: 0, per_project: [] });
    if (path === "/api/tickets/ALPH-T9-001") return json({ id: "ALPH-T9-001", title: "Rounds page sorts by date", findings: [] });
    if (path.startsWith("/api/rounds")) {
      const answer: RoundsAnswer = { rounds: path === "/api/rounds" || path.endsWith("NONE-T9-001") ? [] : rounds, tickets: TICKETS };
      return json(answer);
    }
    return json({ error: "not found" }, 404);
  }));
  return calls;
}

afterEach(() => {
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

const search = () => Object.fromEntries(new URLSearchParams(window.location.search));
const cards = () => screen.getAllByTestId("round-card").map((c) => c.getAttribute("data-round"));

async function open(url: string) {
  window.history.replaceState(null, "", url);
  const view = render(<App />);
  await screen.findByTestId("picker");
  return view;
}

describe("the Rounds screen", () => {
  it("is in the SideNav under Workspace and opens with the picker", async () => {
    stubFetch();
    window.history.replaceState(null, "", "/overview");
    render(<App />);
    act(() => screen.getByRole("button", { name: "Rounds" }).click());
    expect(window.location.pathname).toBe("/rounds");
    expect((await screen.findByTestId("pick")).textContent).toContain("Pick a ticket to see its rounds");
  });

  it("shows the header, the cards newest first with Live on the newest pending, and their counts", async () => {
    const calls = stubFetch();
    await open("/rounds?ticket=ALPH-T9-001");
    expect(calls).toContain("/api/rounds?ticket=ALPH-T9-001");
    expect((await screen.findByTestId("rounds-head")).textContent).toContain("ALPH-T9-001 · 4 rounds");
    expect((await screen.findByRole("heading", { level: 1 })).textContent).toContain("Rounds page sorts by date");
    expect(cards()).toEqual(["04", "03", "02", "01"]);
    const live = screen.getAllByTestId("round-card")[0] as HTMLElement;
    expect(within(live).getByText("Live")).toBeTruthy();
    expect((live).getAttribute("aria-pressed")).toBe("true");   // the Live round is selected when the URL names none
    expect((within(live).getByTestId("round-counts")).textContent).toContain("2026-10-13 · 1 pass · 0 fail · 2 unmarked");
    expect(screen.getAllByText("Live")).toHaveLength(1);
    const bar = within(screen.getAllByTestId("round-card")[3] as HTMLElement).getByTestId("round-bar").children;
    expect(parseFloat((bar[0] as HTMLElement).style.width)).toBeCloseTo(100 / 3);   // round 01: 1 pass, 2 fail of 3
    expect(parseFloat((bar[1] as HTMLElement).style.width)).toBeCloseTo(200 / 3);
  });

  it("sorts the rounds by date or round with a direction kept in the URL, and filters them by result", async () => {
    stubFetch();
    const view = await open("/rounds?ticket=ALPH-T9-001");
    await screen.findAllByTestId("round-card");
    fireEvent.click(screen.getByTestId("sort-dir"));
    expect(search().dir).toBe("asc");
    expect(cards()).toEqual(["01", "02", "03", "04"]);
    // the step history's columns follow the cards
    expect(within(screen.getByTestId("step-history")).getAllByRole("columnheader").slice(1).map((h) => h.textContent)).toEqual(["01", "02", "03", "04"]);
    fireEvent.change(screen.getByRole("combobox", { name: "Sort" }), { target: { value: "round" } });
    expect(search()).toMatchObject({ sort: "round" });
    expect(search().dir).toBeUndefined();
    expect(cards()).toEqual(["04", "03", "02", "01"]);
    fireEvent.click(screen.getByRole("button", { name: "Add Result Has failures" }));
    expect(search().result).toBe("failures");
    expect(cards()).toEqual(["03", "02", "01"]);
    view.unmount();
    render(<App />);   // a reload keeps the view
    await screen.findAllByTestId("round-card");
    expect(cards()).toEqual(["03", "02", "01"]);
  });

  it("selects a round from its card into the URL, and shows its summary and what carried over", async () => {
    stubFetch();
    await open("/rounds?ticket=ALPH-T9-001");
    await screen.findAllByTestId("round-card");
    expect(within(screen.getByTestId("carried")).getByText("Carried over from round 03")).toBeTruthy();
    expect(within(screen.getByTestId("carried")).getByText("Now passes")).toBeTruthy();
    fireEvent.click(screen.getAllByTestId("round-card")[1] as HTMLElement);   // round 03
    expect(search().round).toBe("03");
    const summary = screen.getByTestId("round-summary");
    expect((summary).textContent).toContain("01-2026-10-12_rounds-page-manual-tests.md");
    expect((summary).textContent).toContain("Round 03 note");
    const carried = screen.getByTestId("carried");
    expect(within(carried).getByText("Carried over from round 02")).toBeTruthy();
    expect(within(carried).getAllByTestId("carried-row").map((r) => r.textContent)).toEqual(["A2Sort by dateNot re-run"]);
    fireEvent.click(screen.getAllByTestId("round-card")[3] as HTMLElement);   // round 01
    expect(within(screen.getByTestId("carried")).getByText("No earlier round.")).toBeTruthy();
    fireEvent.click(screen.getAllByTestId("round-card")[2] as HTMLElement);   // round 02
    expect(within(screen.getByTestId("carried")).getAllByTestId("carried-row").map((r) => r.textContent)).toEqual([
      "A2Sort by dateStill fails", "A3Filter by projectNow passes",
    ]);
  });

  it("draws the step history and filters it with its chips", async () => {
    stubFetch();
    await open("/rounds?ticket=ALPH-T9-001&dir=asc");
    await screen.findAllByTestId("round-card");
    const rows = () => screen.getAllByTestId("step-row").map((r) => r.getAttribute("data-step") + ":" + [...r.querySelectorAll("td[data-cell]")].map((c) => c.getAttribute("data-cell")).join(","));
    expect(rows()).toEqual([
      "A1:pass,pass,fail,pass", "A2:absent,absent,pass,unmarked", "A4:absent,absent,unmarked,unmarked", "A2:fail,fail,absent,absent", "A3:fail,pass,absent,absent",
    ]);
    fireEvent.click(screen.getByRole("button", { name: "Add Only failing now" }));
    expect(search().failing).toBe("yes");
    expect(rows()).toEqual(["A2:fail,fail,absent,absent"]);
    fireEvent.click(screen.getByRole("button", { name: "Remove Only failing now" }));
    fireEvent.click(screen.getByRole("button", { name: "Add Changed between rounds" }));
    expect(search().changed).toBe("yes");
    expect(rows()).toEqual(["A1:pass,pass,fail,pass", "A3:fail,pass,absent,absent"]);
  });

  it("sorts the step history by step order, title, latest result or failures, each way, in the URL (slice 3 review I2)", async () => {
    stubFetch();
    await open("/rounds?ticket=ALPH-T9-001&dir=asc");
    await screen.findAllByTestId("round-card");
    const rows = () => screen.getAllByTestId("step-row").map((r) => r.getAttribute("data-step") + ":" + [...r.querySelectorAll("td[data-cell]")].map((c) => c.getAttribute("data-cell")).join(","));
    const [a1, a2new, a4, a2old, a3] = ["A1:pass,pass,fail,pass", "A2:absent,absent,pass,unmarked", "A4:absent,absent,unmarked,unmarked", "A2:fail,fail,absent,absent", "A3:fail,pass,absent,absent"];
    const select = screen.getByRole("combobox", { name: "Sort steps" }) as HTMLSelectElement;
    expect([...select.options].map((o) => o.textContent)).toEqual(["Step order", "Title", "Latest result", "Failures"]);
    expect(rows()).toEqual([a1, a2new, a4, a2old, a3]);   // the default: the history's own order
    fireEvent.click(screen.getByTestId("steps.sort-dir"));
    expect(search()["steps.dir"]).toBe("desc");
    expect(rows()).toEqual([a3, a2old, a4, a2new, a1]);
    fireEvent.change(select, { target: { value: "title" } });
    expect([search()["steps.sort"], search()["steps.dir"]]).toEqual(["title", undefined]);
    expect(rows()).toEqual([a4, a3, a1, a2old, a2new]);   // two "Filter by project" rows keep their order
    fireEvent.change(select, { target: { value: "result" } });
    expect(rows()).toEqual([a2old, a4, a1, a2new, a3]);   // failing now, never marked, passing
    fireEvent.change(select, { target: { value: "fails" } });
    expect(rows()).toEqual([a2old, a1, a3, a2new, a4]);   // most failures first by default
    fireEvent.click(screen.getByTestId("steps.sort-dir"));
    expect(rows()).toEqual([a2new, a4, a1, a3, a2old]);
    // the chips still apply under the sort, and the rounds' own sort is apart
    fireEvent.click(screen.getByRole("button", { name: "Add Changed between rounds" }));
    expect(rows()).toEqual([a1, a3]);
    expect(search().dir).toBe("asc");
  });

  it("sorts what carried over by step order, title, how it stands now or failures, in the URL (slice 3 review I2)", async () => {
    stubFetch();
    await open("/rounds?ticket=ALPH-T9-001&round=02");
    await screen.findAllByTestId("round-card");
    const carried = () => within(screen.getByTestId("carried")).getAllByTestId("carried-row").map((r) => r.textContent);
    const [a2, a3] = ["A2Sort by dateStill fails", "A3Filter by projectNow passes"];
    const select = within(screen.getByTestId("carried")).getByRole("combobox", { name: "Sort carried over" }) as HTMLSelectElement;
    expect([...select.options].map((o) => o.textContent)).toEqual(["Step order", "Title", "Now", "Failures"]);
    expect(carried()).toEqual([a2, a3]);
    fireEvent.change(select, { target: { value: "title" } });
    expect(search()["carried.sort"]).toBe("title");
    expect(carried()).toEqual([a3, a2]);
    fireEvent.change(select, { target: { value: "status" } });
    expect(carried()).toEqual([a2, a3]);                    // still fails first
    fireEvent.click(within(screen.getByTestId("carried")).getByTestId("carried.sort-dir"));
    expect(search()["carried.dir"]).toBe("desc");
    expect(carried()).toEqual([a3, a2]);
    fireEvent.change(select, { target: { value: "fails" } });
    expect(carried()).toEqual([a2, a3]);                    // A2 failed twice, A3 once
    // its chips stay under the sort
    fireEvent.click(screen.getByRole("button", { name: "Add Now Now passes" }));
    expect(carried()).toEqual([a3]);
  });

  it("links a square to its step in the runner, and a round to the runner", async () => {
    stubFetch();
    const view = await open("/rounds?ticket=ALPH-T9-001");
    await screen.findAllByTestId("round-card");
    fireEvent.click(screen.getByRole("button", { name: "Round 02 A3 pass" }));
    expect(window.location.pathname + window.location.search).toBe("/checklists/alpha/2026-10-11/01-2026-10-11_rounds-page-manual-tests.md?step=A3");
    view.unmount();
    await open("/rounds?ticket=ALPH-T9-001&round=02");
    await screen.findAllByTestId("round-card");
    fireEvent.click(within(screen.getByTestId("round-summary")).getByRole("button", { name: "Open round" }));
    expect(window.location.pathname).toBe("/checklists/alpha/2026-10-11/01-2026-10-11_rounds-page-manual-tests.md");
    window.history.back();
    await waitFor(() => expect(window.location.pathname).toBe("/rounds"));
    fireEvent.click(await screen.findByRole("button", { name: "Open current round" }));
    expect(window.location.pathname).toBe("/checklists/alpha/2026-10-13/04-2026-10-13_rounds-page-manual-tests.md");
  });

  it("picks a ticket from the picker, sorted by most rounds or newest round and filtered by project", async () => {
    stubFetch();
    await open("/rounds");
    const picked = () => screen.getAllByTestId("picker-row").map((r) => r.textContent?.slice(0, 11));
    expect(picked()).toEqual(["ALPH-T9-001", "ALPH-T9-003", "BETA-T9-002"]);
    fireEvent.change(screen.getByRole("combobox", { name: "Sort tickets" }), { target: { value: "newest" } });
    expect(search()["picker.sort"]).toBe("newest");
    expect(picked()).toEqual(["BETA-T9-002", "ALPH-T9-001", "ALPH-T9-003"]);
    fireEvent.click(screen.getByRole("button", { name: "Add Project beta" }));
    expect(search()["picker.project"]).toBe("beta");
    expect(picked()).toEqual(["BETA-T9-002"]);
    fireEvent.click(screen.getByRole("button", { name: "Remove Project beta" }));
    fireEvent.click(screen.getAllByTestId("picker-row")[1] as HTMLElement);
    expect(search()).toMatchObject({ ticket: "ALPH-T9-001", "picker.sort": "newest" });
    expect((await screen.findByTestId("rounds-head")).textContent).toContain("ALPH-T9-001 · 4 rounds");
    expect((screen.getAllByTestId("picker-row")[1] as HTMLElement).getAttribute("aria-current")).toBe("true");
    window.history.back();   // opening a ticket from no view is a history step
    await waitFor(() => expect(search().ticket).toBeUndefined());
  });

  it("a simplex_mind ticket's picker row reads its project name in lower case, not [object Object] (DASH-D1-066)", async () => {
    const own: RoundsTicket = { id: "SIMP-D1-064", project: "simplex_mind", rounds: 2, newest: "2026-10-17" };
    stubFetch(ROUNDS, { "/api/rounds": { rounds: [], tickets: [own, ...TICKETS] } });
    await open("/rounds");
    const rows = screen.getAllByTestId("picker-row");
    const row = rows.find((r) => r.textContent?.startsWith("SIMP-D1-064")) as HTMLElement;
    expect(row.textContent).toBe("SIMP-D1-064simplex_mind · 2 rounds · 2026-10-17");
    const name = row.querySelector("[data-product-name]") as HTMLElement;
    expect(name.textContent).toBe("simplex_mind");
    expect(getComputedStyle(name).textTransform).toBe("none");
    expect(rows.find((r) => r.textContent?.startsWith("ALPH-T9-001"))?.textContent).toBe("ALPH-T9-001alpha · 4 rounds · 2026-10-13");   // other projects unchanged
  });

  it("opens the rounds of the selected round's slug", async () => {
    const calls = stubFetch();
    await open("/rounds?ticket=ALPH-T9-001");
    await screen.findAllByTestId("round-card");
    fireEvent.click(screen.getByRole("button", { name: "All rounds of rounds-page" }));
    expect(search()).toEqual({ project: "alpha", slug: "rounds-page" });
    await waitFor(() => expect(calls).toContain("/api/rounds?project=alpha&slug=rounds-page"));
    expect((await screen.findByTestId("rounds-head")).textContent).toContain("rounds-page · 4 rounds");
    expect(screen.queryByRole("button", { name: "All rounds of rounds-page" })).toBeNull();
  });

  it("says so when a ticket has no rounds", async () => {
    stubFetch([]);
    await open("/rounds?ticket=ALPH-T9-404");
    expect((await screen.findByTestId("empty")).textContent).toContain("No rounds for ALPH-T9-404");
  });

  it("names each card by its place and by the file's own number, and filters the rounds by project", async () => {
    const other = round("05", "2026-10-14", {
      file: { project: "beta", path_rel: "testing/2026-10-14/completed/07-2026-10-14_x-manual-tests.md", name: "07-2026-10-14_x-manual-tests.md", number: "07" },
    });
    const loose = round("06", "2026-10-15", { file: { project: "alpha", path_rel: "testing/2026-10-15/completed/2026-10-15_y-manual-tests.md", name: "2026-10-15_y-manual-tests.md", number: null } });
    stubFetch([...ROUNDS, other, loose]);
    await open("/rounds?ticket=ALPH-T9-001");
    await screen.findAllByTestId("round-card");
    expect(screen.getAllByTestId("round-name").map((n) => n.textContent)).toEqual([
      "ROUND 06", "ROUND 05 · FILE 07", "ROUND 04 · FILE 04", "ROUND 03 · FILE 01", "ROUND 02 · FILE 01", "ROUND 01 · FILE 01",
    ]);
    const group = screen.getByTestId("filter-repo");
    expect(group.textContent).toContain("alpha · 5");
    expect(group.textContent).toContain("beta · 1");
    fireEvent.click(within(group).getByRole("button", { name: "Add Project beta" }));   // the picker has Project chips of its own
    expect(search().repo).toBe("beta");
    expect(search()["picker.project"]).toBeUndefined();
    expect(cards()).toEqual(["05"]);
    fireEvent.click(within(screen.getByTestId("filter-repo")).getByRole("button", { name: "Add Project alpha" }));
    expect(search().repo).toBe("alpha,beta");
    expect(cards()).toEqual(["06", "05", "04", "03", "02", "01"]);
  });

  it("filters what carried over by its state, with counts, in the URL", async () => {
    stubFetch();
    await open("/rounds?ticket=ALPH-T9-001&round=02");
    await screen.findAllByTestId("round-card");
    const carried = () => within(screen.getByTestId("carried")).getAllByTestId("carried-row").map((r) => r.textContent);
    expect(carried()).toEqual(["A2Sort by dateStill fails", "A3Filter by projectNow passes"]);
    const group = within(screen.getByTestId("carried")).getByTestId("filter-carried");
    expect(group.textContent).toContain("Now passes · 1");
    expect(group.textContent).toContain("Still fails · 1");
    expect(group.textContent).toContain("Not re-run · 0");
    fireEvent.click(screen.getByRole("button", { name: "Add Now Still fails" }));
    expect(search().carried).toBe("fails");
    expect(carried()).toEqual(["A2Sort by dateStill fails"]);
    fireEvent.click(screen.getByRole("button", { name: "Add Now Not re-run" }));
    expect(search().carried).toBe("fails,not-run");
    expect(carried()).toEqual(["A2Sort by dateStill fails"]);
    fireEvent.click(screen.getByRole("button", { name: "Remove Now Still fails" }));
    expect(within(screen.getByTestId("carried")).queryAllByTestId("carried-row")).toEqual([]);
    expect(within(screen.getByTestId("carried")).getByText("No step matches")).toBeTruthy();
  });
});

describe("the links to the Rounds page", () => {
  const detail = (id: string) => ({
    id, ticket_type: "feature", status: "open", priority: "medium", title: "Title of " + id, description: null, project: "alpha", how_discovered: null,
    created_at: "2026-10-01 00:00:00", updated_at: "2026-10-01 00:00:00", resolved_at: null, notes: null, origin: null, split_from: null, user_facing: 0,
    checklist: null, subject: null, epic: null, merged_into: null, checklist_project: null, checklist_path_rel: null, findings: [],
  });
  const board = { "/api/tickets/ALPH-T9-001": detail("ALPH-T9-001"), "/api/tickets/NONE-T9-001": detail("NONE-T9-001") };

  it("opens a ticket's rounds from its Board panel, only when it has any", async () => {
    const calls = stubFetch(ROUNDS, board);
    window.history.replaceState(null, "", "/board?ticket=NONE-T9-001");
    const view = render(<App />);
    await screen.findByText("Title of NONE-T9-001");
    await waitFor(() => expect(calls).toContain("/api/rounds?ticket=NONE-T9-001"));
    await act(async () => { await new Promise((r) => setTimeout(r, 20)); });   // its answer (no rounds) has landed
    expect(screen.queryByRole("button", { name: /^Rounds \(/ })).toBeNull();
    view.unmount();
    window.history.replaceState(null, "", "/board?ticket=ALPH-T9-001");
    render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: "Rounds (4)" }));
    expect(window.location.pathname + window.location.search).toBe("/rounds?ticket=ALPH-T9-001");
  });

  it("opens the rounds of each ticket a checklist's header names from its Checklists row", async () => {
    const row: ChecklistSummary = {
      project: "alpha", name: "01-2026-10-13_rounds-page-manual-tests.md", date: "2026-10-13", path_rel: "testing/2026-10-13/01-2026-10-13_rounds-page-manual-tests.md",
      pending: true, ticket_ids: ["ALPH-T9-001", "ALPH-T9-002"], round_ticket_ids: ["ALPH-T9-001"], verified_against: null, commits_since: null, cites_closed: null, reviewed_exists: false, checklists_enabled: true,
    };
    stubFetch(ROUNDS, { "/api/checklists": [row] });
    window.history.replaceState(null, "", "/checklists");
    render(<App />);
    const links = await screen.findAllByTestId("row-rounds");
    expect(links.map((l) => l.textContent)).toEqual(["Rounds · ALPH-T9-001"]);   // ALPH-T9-002 is only mentioned below the header
    fireEvent.click(links[0] as HTMLElement);
    expect(window.location.pathname + window.location.search).toBe("/rounds?ticket=ALPH-T9-001");
  });

  it("gives a ticket's or a slug's rounds the picker as their parent, its sort and chips kept", () => {
    expect(parentOf("/rounds", "?picker.sort=newest&ticket=ALPH-T9-001&round=02&failing=yes")).toBe("/rounds?picker.sort=newest&failing=yes");
    expect(parentOf("/rounds", "?project=alpha&slug=rounds-page&picker.project=alpha")).toBe("/rounds?picker.project=alpha");
    expect(parentOf("/rounds", "?picker.sort=newest")).toBeNull();
  });
});
