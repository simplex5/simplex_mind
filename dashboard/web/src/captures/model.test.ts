import { describe, expect, it } from "vitest";
import type { Capture, Issue } from "../api/types";
import { applyFilters, chosenCount, valueCounts } from "../screens/filters";
import { heldBy } from "../issues/model";
import { captureFilters, fileTypeOf, joinIssues, mapLegacyFilter, takenBands, viaOf, type CaptureRow } from "./model";

function cap(id: string, over: Partial<Capture> = {}): Capture {
  return { id, name: id + ".png", path: "/d/data/captures/" + id + ".png", w: 10, h: 10, time: "2026-10-17T10:00:00.000Z", issue: null, source: null, via: "pasted", ...over };
}

function issue(id: string, project: string, status: Issue["status"]): Issue {
  return { id, project, status, title: id, severity: "major", priority: "high", origin: "user_report", area: "", expected: "", actual: "", repro: [], capture: null, capture_path: null,
    pins: [], pins_fingerprint: "", docs: [], pinned_image_path: null, created_at: "2026-10-01 10:00:00", updated_at: null, notes: null };
}

// local time: 2026-10-17 15:00 wherever the tests run
const NOW = new Date(2026, 9, 17, 15, 0, 0);
const local = (d: number, h = 9) => new Date(2026, 9, d, h, 0, 0).toISOString();

describe("Taken (local calendar days)", () => {
  it("puts today in today, the last 7 and the last 30 days; the 6th day back is the last of the 7; the 29th the last of the 30", () => {
    expect(takenBands(local(17, 0), NOW)).toEqual(["today", "7d", "30d"]);
    expect(takenBands(new Date(2026, 9, 16, 23, 59, 59).toISOString(), NOW)).toEqual(["7d", "30d"]);   // yesterday, 1 s before midnight
    expect(takenBands(local(11, 0), NOW)).toEqual(["7d", "30d"]);
    expect(takenBands(new Date(2026, 9, 10, 23, 59, 59).toISOString(), NOW)).toEqual(["30d"]);
    expect(takenBands(new Date(2026, 8, 18, 0, 0, 0).toISOString(), NOW)).toEqual(["30d"]);           // 29 days back
    expect(takenBands(new Date(2026, 8, 17, 23, 59, 59).toISOString(), NOW)).toEqual(["older"]);
    expect(takenBands(local(18, 10), NOW)).toEqual(["today", "7d", "30d"]);                            // a clock ahead counts as today
    expect(takenBands("not a time", NOW)).toEqual([]);
  });
});

describe("the capture filter variables (DASH-D1-022)", () => {
  const issues = [issue("ALPH-1", "alpha", "open"), issue("ALPH-2", "alpha", "blocked"), issue("SIMP-1", "simplex_mind", "pending_user_verification")];
  const rows: CaptureRow[] = joinIssues([
    cap("a", { issue: "ALPH-1", via: "watched", source: "/s/a.png", time: local(17) }),
    cap("b", { issue: "ALPH-2", via: "dropped", path: "/d/b.jpg", time: local(14) }),
    cap("c", { issue: "SIMP-1", via: "pasted", path: "/d/c.webp", time: local(1) }),
    cap("d", { via: "duplicate", time: new Date(2026, 6, 1).toISOString() }),
    cap("e", { issue: "GONE-1", via: undefined, source: "/s/e.png", path: "/d/e.JPEG", time: local(17) }),   // its issue is not listed
  ], issues);
  const vars = captureFilters(rows, [{ name: "alpha", branch: null, commit: null }, { name: "beta", branch: null, commit: null }], NOW);
  const ids = (q: string) => applyFilters(rows, vars, new URLSearchParams(q)).map((r) => r.id);

  it("joins each capture with its issue's project and status; none for no issue or an unlisted one", () => {
    expect(rows.map((r) => [r.id, r.issue_project, r.issue_status])).toEqual([
      ["a", "alpha", "open"], ["b", "alpha", "blocked"], ["c", "simplex_mind", "pending_user_verification"], ["d", null, null], ["e", null, null],
    ]);
  });

  it("reads via from source when an answer has none, and the file type from the extension", () => {
    expect(rows.find((r) => r.id === "e")?.via).toBe("watched");
    expect(viaOf({ via: undefined, source: null })).toBe("pasted");
    expect(["/x/a.png", "/x/a.jpg", "/x/a.JPEG", "/x/a.webp", "/x/a.gif", "/x/noext", null].map(fileTypeOf)).toEqual(["png", "jpeg", "jpeg", "webp", null, null, null]);
  });

  it("filters each group by its URL key", () => {
    expect(vars.map((v) => v.key)).toEqual(["assignment", "taken", "via", "type", "project", "status"]);
    expect(ids("")).toEqual(["a", "b", "c", "d", "e"]);
    expect(ids("assignment=unassigned")).toEqual(["d"]);
    expect(ids("assignment=assigned")).toEqual(["a", "b", "c", "e"]);
    expect(ids("taken=today")).toEqual(["a", "e"]);
    expect(ids("taken=7d")).toEqual(["a", "b", "e"]);
    expect(ids("taken=30d")).toEqual(["a", "b", "c", "e"]);
    expect(ids("taken=older")).toEqual(["d"]);
    expect(ids("via=watched")).toEqual(["a", "e"]);
    expect(ids("via=duplicate")).toEqual(["d"]);
    expect(ids("type=jpeg")).toEqual(["b", "e"]);
    expect(ids("type=webp")).toEqual(["c"]);
    expect(ids("project=simplex_mind")).toEqual(["c"]);
    expect(ids("status=pending_user_verification")).toEqual(["c"]);
  });

  it("ORs the values within a group and ANDs the groups", () => {
    expect(ids("via=dropped,pasted")).toEqual(["b", "c"]);
    expect(ids("taken=today,older")).toEqual(["a", "d", "e"]);
    expect(ids("via=watched,dropped&type=png")).toEqual(["a"]);
    expect(ids("project=alpha&status=open,blocked&taken=today")).toEqual(["a"]);
    expect(ids("assignment=unassigned,assigned&via=duplicate")).toEqual(["d"]);
    expect(ids("assignment=unassigned&project=alpha")).toEqual([]);
  });

  it("never matches a capture without a listed issue on Project or Ticket status, whichever values are chosen", () => {
    const allProjects = "project=" + vars[4]?.values.map((v) => v.value).join(",");
    const allStatuses = "status=" + vars[5]?.values.map((v) => v.value).join(",");
    expect(ids(allProjects)).toEqual(["a", "b", "c"]);
    expect(ids(allStatuses)).toEqual(["a", "b", "c"]);
  });

  it("offers the registered projects and those of attached issues, and the six issue statuses", () => {
    expect(vars[4]?.values.map((v) => v.value)).toEqual(["alpha", "beta", "simplex_mind"]);
    expect(vars[5]?.values.map((v) => v.label)).toEqual(["Open", "In progress", "Blocked", "Awaiting you", "Done", "Won't fix"]);
  });

  it("counts a capture under every Taken value it falls in", () => {
    expect(valueCounts(rows, vars[1]!)).toEqual({ today: 2, "7d": 3, "30d": 4, older: 1 });
    expect(valueCounts(rows, vars[0]!)).toEqual({ assigned: 4, unassigned: 1 });
  });
});

describe("issue groups while the issues are not known", () => {
  it("are pending: they filter nothing and count as unset, the other groups still apply", () => {
    const rows = joinIssues([cap("a", { via: "watched" }), cap("b", { via: "pasted" })], []);
    const vars = captureFilters(rows, [], NOW, "Loading issues…");
    expect(vars.filter((v) => v.pending !== undefined).map((v) => v.key)).toEqual(["project", "status"]);
    const q = new URLSearchParams("status=open&project=alpha&via=watched");
    expect(applyFilters(rows, vars, q).map((r) => r.id)).toEqual(["a"]);
    expect(chosenCount(q, vars)).toBe(1);
  });
});

describe("the old ?filter=unassigned link", () => {
  it("maps to the Unassigned chip once, keeping the other keys and any Assignment already chosen", () => {
    expect(mapLegacyFilter(new URLSearchParams("filter=unassigned&sort=oldest"))?.toString()).toBe("sort=oldest&assignment=unassigned");
    expect(mapLegacyFilter(new URLSearchParams("filter=unassigned&assignment=assigned"))?.toString()).toBe("assignment=assigned%2Cunassigned");
    expect(mapLegacyFilter(new URLSearchParams("filter=unassigned&assignment=unassigned"))?.toString()).toBe("assignment=unassigned");
    expect(mapLegacyFilter(new URLSearchParams("assignment=unassigned"))).toBeNull();
    expect(mapLegacyFilter(new URLSearchParams("filter=all"))).toBeNull();
  });
});

describe("who a capture belongs to (heldBy, DASH-D1-009)", () => {
  const named = (id: string, capture: string, status: Issue["status"] = "open") => ({ ...issue(id, "alpha", status), capture });
  it("is its link, else an open issue whose write-up names it; a done or won't fix write-up holds nothing", () => {
    expect(heldBy(cap("c1", { issue: "ALPH-1" }), [named("ALPH-2", "c1")])).toBe("ALPH-1");   // the link wins
    expect(heldBy(cap("c1"), [named("ALPH-2", "c1")])).toBe("ALPH-2");
    for (const status of ["in_progress", "blocked", "pending_user_verification"] as const) expect(heldBy(cap("c1"), [named("ALPH-2", "c1", status)])).toBe("ALPH-2");
    for (const status of ["done", "wont_fix"] as const) expect(heldBy(cap("c1"), [named("ALPH-2", "c1", status)])).toBeNull();
    expect(heldBy(cap("c1"), [named("ALPH-2", "c9")])).toBeNull();
  });

  it("gives each row its owner, and the owner's project and status", () => {
    const rows = joinIssues([cap("c1"), cap("c2", { issue: "BETA-1" }), cap("c3")], [named("ALPH-2", "c1", "blocked"), issue("BETA-1", "beta", "open")]);
    expect(rows.map((r) => [r.owner, r.issue_project, r.issue_status])).toEqual([["ALPH-2", "alpha", "blocked"], ["BETA-1", "beta", "open"], [null, null, null]]);
    const vars = captureFilters(rows, [], NOW);
    expect(applyFilters(rows, vars, new URLSearchParams("assignment=assigned")).map((r) => r.id)).toEqual(["c1", "c2"]);
  });
});
