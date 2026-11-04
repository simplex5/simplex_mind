import { afterEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { App } from "../App";
import type { BoardProfile, Project, Ticket } from "../api/types";
import { PROFILE_KEYS } from "./BoardScreen";
import { CHANGED, LOAD_FAILED, NAME_REQUIRED, NO_PROFILE, PROFILE_KEY, SAVE_PROJECT, withWrites } from "./boardProfiles";

// Board filter profiles (DASH-D1-065, rulings R-D49 and R-D50): saved, named Board views. The chosen
// profile is `?profile=<id>`; choosing one sets its keys in one history replace; the menu says
// `· changed` while the Board differs from it; Save as, Update, Rename and Delete write through
// /api/board-profiles.

interface Call { method: string; path: string; body: unknown }

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

const PROJECTS: Project[] = [
  { name: "alpha", path: "/p/alpha", prefix: "ALPH", branch: "alpha-branch", active: true, checklists_enabled: true, path_exists: true,
    created_at: "2026-09-01T00:00:00Z", modified_at: "2026-10-01T00:00:00Z", dates_estimated: false },
  { name: "beta", path: "/p/beta", prefix: "BETA", branch: "beta-branch", active: false, checklists_enabled: true, path_exists: true,
    created_at: "2026-08-01T00:00:00Z", modified_at: "2026-10-10T00:00:00Z", dates_estimated: false },
];

const ticket = (id: string, over: Partial<Ticket> = {}): Ticket => ({
  id, ticket_type: "bug", status: "open", priority: "medium", title: "Title of " + id, description: null, project: "alpha", how_discovered: null,
  created_at: "2026-10-01 00:00:00", updated_at: "2026-10-02 00:00:00", resolved_at: null, notes: null, origin: null, split_from: null, user_facing: 0, checklist: null,
  subject: null, epic: null, merged_into: null, checklist_project: null, checklist_path_rel: null, findings_total: 0, findings_open: 0, ...over,
});
const TICKETS = [ticket("T-1", { priority: "high" }), ticket("T-2", { ticket_type: "task" })];

const BUGS: BoardProfile = { id: "bp20261018T100000-aaaaaa", name: "Bugs", query: "priority=high&type=bug&open.sort=updated", project: "alpha" };
const ANY: BoardProfile = { id: "bp20261018T100000-bbbbbb", name: "anywhere", query: "q=drag", project: null };

/**
 * The server: /api/board-profiles over `profiles` (POST, PATCH and DELETE change it as the server does),
 * the tickets and the projects. `listed` answers the GET when given (a held answer, an unreadable file).
 */
function stubServer(start: BoardProfile[], { listed, refuse }: { listed?: () => Promise<Response>; refuse?: (call: Call) => Response | undefined } = {}) {
  let profiles = [...start];
  const calls: Call[] = [];
  let n = 0;
  vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const body = typeof init?.body === "string" ? JSON.parse(init.body) : undefined;
    const call = { method, path, body };
    if (path.startsWith("/api/board-profiles")) calls.push(call);
    if (path === "/api/health") return json({ ok: true, version: "0.1.0", brain_root: "/b", brain_found: true });
    if (path === "/api/projects") return json(PROJECTS);
    if (path.startsWith("/api/tickets?")) return json({ tickets: TICKETS, total: TICKETS.length, findings_summary: { open: 0, tickets: 0, top: [], closed_looking: [] } });
    if (path === "/api/tickets/T-1") return json({ ...TICKETS[0], findings: [] });
    if (path.startsWith("/api/rounds")) return json({ rounds: [] });
    if (path === "/api/board-profiles" && method === "GET") return listed ? listed() : json({ profiles });
    // a browser has no event in progress when a fetch answers: React then schedules the write's
    // state update apart from the address change it makes (jsdom still reads the click here)
    if (method !== "GET") {
      await new Promise((resolve) => setTimeout(resolve, 0));   // the answer comes in a later task, as over a network
      noEvent();
    }
    const refused = refuse?.(call);
    if (refused) return refused;
    if (path === "/api/board-profiles" && method === "POST") {
      const made = { id: "bp20261018T120000-00000" + ++n, project: null, ...(body as object) } as BoardProfile;
      profiles = [...profiles, made];
      return json(made, 201);
    }
    const id = decodeURIComponent(path.split("/").pop() ?? "");
    const found = profiles.find((p) => p.id === id);
    if (!found) return json({ error: "no profile " + id }, 404);
    if (method === "PATCH") {
      const got = { ...found, ...(body as object) };
      profiles = profiles.map((p) => (p.id === id ? got : p));
      return json(got);
    }
    if (method === "DELETE") {
      profiles = profiles.filter((p) => p.id !== id);
      return json(found);
    }
    return json({ error: "not found" }, 404);
  }));
  return {
    calls,
    writes: () => calls.filter((c) => c.method !== "GET"),
    reads: () => calls.filter((c) => c.method === "GET").length,
    /** Another tab deletes a profile. */
    removeElsewhere: (id: string) => { profiles = profiles.filter((p) => p.id !== id); },
  };
}

const EVENT = Object.getOwnPropertyDescriptor(window, "event");

/** window.event as a browser has it when a fetch answers: undefined (restored after each test). */
function noEvent(): void {
  Object.defineProperty(window, "event", { configurable: true, get: () => undefined });
}

afterEach(() => {
  if (EVENT) Object.defineProperty(window, "event", EVENT);
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  window.history.replaceState(null, "", "/");
});

const search = () => Object.fromEntries(new URLSearchParams(window.location.search));
const menu = () => screen.getByLabelText("Profiles") as HTMLSelectElement;
const shown = () => menu().selectedOptions[0]?.textContent;
const names = () => Array.from(menu().options).map((o) => o.textContent);
const dialog = () => within(screen.getByRole("dialog"));
const button = (name: string) => screen.queryByRole("button", { name });

async function openBoard(url: string) {
  window.history.replaceState(null, "", url);
  const view = render(<App />);
  await screen.findByTestId("count-open");
  await waitFor(() => expect(menu().disabled).toBe(false));
  return view;
}

describe("the keys a profile saves (R-D49)", () => {
  it("are the Board's own filter and sort keys from its definitions, never project, ticket, profile or the panel's", () => {
    expect(PROFILE_KEYS.slice(0, 7)).toEqual(["priority", "type", "origin", "size", "circling", "q", "considerations"]);
    for (const col of ["open", "in_progress", "blocked", "awaiting", "done"]) {
      for (const k of ["priority", "type", "sort", "dir"]) expect(PROFILE_KEYS).toContain(col + "." + k);
    }
    expect(PROFILE_KEYS).toHaveLength(7 + 5 * 4);
    for (const k of ["project", "ticket", PROFILE_KEY, "f.state", "notes"]) expect(PROFILE_KEYS).not.toContain(k);
  });
});

describe("Board: the Profiles menu", () => {
  it("is labelled Profiles", async () => {
    stubServer([]);
    await openBoard("/board");
    expect(menu().getAttribute("aria-label")).toBe("Profiles");
    expect(menu().closest("label")?.querySelector(".spx-field__label")?.textContent).toBe("Profiles");
  });
});

describe("Board: Save as profile", () => {
  it("saves the Board keys and the project (ticked by default), chooses the new profile and says so", async () => {
    const server = stubServer([]);
    await openBoard("/board?project=alpha&type=bug,task&q=drag&open.sort=created&awaiting.priority=high&ticket=T-1&f.state=open&notes=oldest");
    expect(names()).toEqual([NO_PROFILE]);
    expect(shown()).toBe(NO_PROFILE);
    fireEvent.click(button("Save as profile")!);
    const box = dialog().getByLabelText(SAVE_PROJECT) as HTMLInputElement;
    expect([box.checked, box.disabled]).toEqual([true, false]);
    fireEvent.change(dialog().getByLabelText(/^Name/), { target: { value: "  Drag work  " } });
    fireEvent.click(dialog().getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(server.writes()).toEqual([{ method: "POST", path: "/api/board-profiles",
      body: { name: "Drag work", query: "type=bug,task&q=drag&open.sort=created&awaiting.priority=high", project: "alpha" } }]);
    expect(search()).toEqual({ project: "alpha", type: "bug,task", q: "drag", "open.sort": "created", "awaiting.priority": "high", ticket: "T-1",
      "f.state": "open", notes: "oldest", [PROFILE_KEY]: "bp20261018T120000-000001" });
    expect(shown()).toBe("Drag work");                                        // just saved: not changed
    expect(button("Update")).toBeNull();
    expect(await screen.findByText("Profile Drag work saved")).toBeTruthy();
  });

  it("with All projects the checkbox is off and unticked and no project is saved; unticked with a project, none is either", async () => {
    const server = stubServer([]);
    const view = await openBoard("/board?priority=low");
    fireEvent.click(button("Save as profile")!);
    const box = dialog().getByLabelText(SAVE_PROJECT) as HTMLInputElement;
    expect([box.checked, box.disabled]).toEqual([false, true]);
    fireEvent.change(dialog().getByLabelText(/^Name/), { target: { value: "Low" } });
    fireEvent.keyDown(dialog().getByLabelText(/^Name/), { key: "Enter" });
    await waitFor(() => expect(server.writes()).toHaveLength(1));
    expect(server.writes()[0]?.body).toEqual({ name: "Low", query: "priority=low", project: null });
    view.unmount();
    window.history.replaceState(null, "", "/board?project=beta&priority=low");
    render(<App />);
    await waitFor(() => expect(menu().disabled).toBe(false));
    fireEvent.click(button("Save as profile")!);
    fireEvent.click(dialog().getByLabelText(SAVE_PROJECT));
    fireEvent.change(dialog().getByLabelText(/^Name/), { target: { value: "Low anywhere" } });
    fireEvent.click(dialog().getByRole("button", { name: "Save" }));
    await waitFor(() => expect(server.writes()).toHaveLength(2));
    expect(server.writes()[1]?.body).toEqual({ name: "Low anywhere", query: "priority=low", project: null });
  });

  it("Save with no name sends nothing, says what it needs under the starred field and focuses it; typing removes the line (R-D45)", async () => {
    const server = stubServer([]);
    await openBoard("/board");
    fireEvent.click(button("Save as profile")!);
    const name = dialog().getByLabelText(/^Name/) as HTMLInputElement;
    expect(name.getAttribute("aria-required")).toBe("true");
    expect(dialog().getByTestId("required-mark")).toBeTruthy();
    fireEvent.change(name, { target: { value: "   " } });
    fireEvent.click(dialog().getByRole("button", { name: "Save" }));
    expect(dialog().getByText(NAME_REQUIRED)).toBeTruthy();
    expect(NAME_REQUIRED).toBe("Required: write a name");
    expect(document.activeElement).toBe(name);
    expect(server.writes()).toEqual([]);
    fireEvent.change(name, { target: { value: "B" } });
    expect(dialog().queryByText(NAME_REQUIRED)).toBeNull();
  });

  it("a refusal (a name taken) stays in the dialog with what was typed, and nothing is chosen", async () => {
    stubServer([BUGS], { refuse: (c) => (c.method === "POST" ? json({ error: "a profile named Bugs exists already" }, 400) : undefined) });
    await openBoard("/board?type=task");
    fireEvent.click(button("Save as profile")!);
    fireEvent.change(dialog().getByLabelText(/^Name/), { target: { value: "bugs" } });
    fireEvent.click(dialog().getByRole("button", { name: "Save" }));
    expect(await dialog().findByText("a profile named Bugs exists already")).toBeTruthy();
    expect((dialog().getByLabelText(/^Name/) as HTMLInputElement).value).toBe("bugs");
    expect(search()).toEqual({ type: "task" });
    fireEvent.click(dialog().getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});

describe("Board: choosing a profile", () => {
  it("lists the profiles by name; without profile= nothing is chosen, even when the Board matches one", async () => {
    stubServer([BUGS, ANY]);
    await openBoard("/board?project=alpha&priority=high&type=bug&open.sort=updated");
    expect(names()).toEqual([NO_PROFILE, "anywhere", "Bugs"]);
    expect(shown()).toBe(NO_PROFILE);
    expect([button("Update"), button("Rename"), button("Delete")]).toEqual([null, null, null]);
  });

  it("sets its keys and clears the others in one history replace, sets profile, and with its project already chosen keeps the open ticket", async () => {
    stubServer([BUGS, ANY]);
    await openBoard("/board?project=alpha&circling=yes&q=old&awaiting.sort=tokens&ticket=T-1&notes=oldest");
    await screen.findByTestId("ticket-panel");
    const replaces = vi.spyOn(window.history, "replaceState");
    const pushes = vi.spyOn(window.history, "pushState");
    fireEvent.change(menu(), { target: { value: BUGS.id } });
    expect(replaces).toHaveBeenCalledTimes(1);
    expect(pushes).not.toHaveBeenCalled();
    expect(search()).toEqual({ project: "alpha", priority: "high", type: "bug", "open.sort": "updated", ticket: "T-1", notes: "oldest", [PROFILE_KEY]: BUGS.id });
    expect(shown()).toBe("Bugs");
    expect(screen.getByTestId("ticket-panel")).toBeTruthy();
    expect(button("Update")).toBeNull();
    expect([button("Rename"), button("Delete")].every(Boolean)).toBe(true);
  });

  it("a saved project other than the Board's switches it as the Project select does: the open ticket closes, in the same one replace", async () => {
    stubServer([BUGS, ANY]);
    await openBoard("/board?project=beta&circling=yes&ticket=T-1&notes=oldest");
    await screen.findByTestId("ticket-panel");
    const replaces = vi.spyOn(window.history, "replaceState");
    fireEvent.change(menu(), { target: { value: BUGS.id } });
    expect(replaces).toHaveBeenCalledTimes(1);
    expect(search()).toEqual({ project: "alpha", priority: "high", type: "bug", "open.sort": "updated", notes: "oldest", [PROFILE_KEY]: BUGS.id });
    expect(screen.queryByTestId("ticket-panel")).toBeNull();
  });

  it("a profile with no project keeps the project as it is, and the open ticket", async () => {
    stubServer([BUGS, ANY]);
    await openBoard("/board?project=beta&type=bug&ticket=T-1");
    fireEvent.change(menu(), { target: { value: ANY.id } });
    expect(search()).toEqual({ project: "beta", q: "drag", ticket: "T-1", [PROFILE_KEY]: ANY.id });
    expect(shown()).toBe("anywhere");
    expect(screen.getByTestId("ticket-panel")).toBeTruthy();
  });

  it("the chosen profile again: nothing while unchanged; while changed it is applied again, its project with it", async () => {
    stubServer([BUGS, ANY]);
    await openBoard(`/board?project=alpha&priority=high&type=bug&open.sort=updated&${PROFILE_KEY}=${BUGS.id}&ticket=T-1`);
    const replaces = vi.spyOn(window.history, "replaceState");
    fireEvent.change(menu(), { target: { value: BUGS.id } });
    expect(replaces).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Add Origin none" }));
    fireEvent.change(screen.getByLabelText("Filter"), { target: { value: "word" } });
    expect(shown()).toBe("Bugs" + CHANGED);
    // the changed mark is an entry of its own, which cannot be chosen; the profile below it can
    expect(names()).toEqual([NO_PROFILE, "anywhere", "Bugs" + CHANGED, "Bugs"]);
    expect(menu().selectedOptions[0]?.disabled).toBe(true);
    replaces.mockClear();
    fireEvent.change(menu(), { target: { value: BUGS.id } });
    expect(replaces).toHaveBeenCalledTimes(1);
    expect(search()).toEqual({ project: "alpha", priority: "high", type: "bug", "open.sort": "updated", ticket: "T-1", [PROFILE_KEY]: BUGS.id });
    expect(shown()).toBe("Bugs");
    expect(names()).toEqual([NO_PROFILE, "anywhere", "Bugs"]);
    // changed by its project: applied again, the project switches back and the open ticket closes
    fireEvent.change(screen.getByLabelText("Project"), { target: { value: "beta" } });
    expect(shown()).toBe("Bugs" + CHANGED);
    fireEvent.change(menu(), { target: { value: BUGS.id } });
    expect(search()).toEqual({ project: "alpha", priority: "high", type: "bug", "open.sort": "updated", [PROFILE_KEY]: BUGS.id });
    expect(shown()).toBe("Bugs");
  });

  it("No profile takes profile out of the address and changes no filter", async () => {
    stubServer([BUGS]);
    await openBoard(`/board?project=alpha&priority=high&type=bug&open.sort=updated&${PROFILE_KEY}=${BUGS.id}`);
    expect(shown()).toBe("Bugs");
    fireEvent.change(menu(), { target: { value: "" } });
    expect(search()).toEqual({ project: "alpha", priority: "high", type: "bug", "open.sort": "updated" });
    expect(shown()).toBe(NO_PROFILE);
  });

  it("a reload keeps the chosen profile", async () => {
    stubServer([BUGS]);
    const view = await openBoard("/board");
    fireEvent.change(menu(), { target: { value: BUGS.id } });
    view.unmount();
    render(<App />);
    await waitFor(() => expect(shown()).toBe("Bugs"));
    expect(search()[PROFILE_KEY]).toBe(BUGS.id);
  });
});

describe("Board: · changed and Update", () => {
  it("reads changed when a saved key, a key it does not hold or its saved project differs", async () => {
    stubServer([BUGS, ANY]);
    await openBoard("/board");
    fireEvent.change(menu(), { target: { value: BUGS.id } });
    expect(shown()).toBe("Bugs");
    fireEvent.click(screen.getByRole("button", { name: "Add Origin none" }));     // a key the profile does not hold
    expect(shown()).toBe("Bugs" + CHANGED);
    expect(menu().hasAttribute("data-changed")).toBe(true);
    expect(button("Update")).not.toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Remove Origin none" }));
    expect(shown()).toBe("Bugs");
    fireEvent.change(screen.getByLabelText("Project"), { target: { value: "beta" } });   // its saved project
    expect(shown()).toBe("Bugs" + CHANGED);
    fireEvent.change(screen.getByLabelText("Project"), { target: { value: "alpha" } });
    fireEvent.change(await screen.findByLabelText("Sort Open"), { target: { value: "created" } });   // a saved key
    expect(shown()).toBe("Bugs" + CHANGED);
    // a profile with no project is not changed by the project
    fireEvent.change(menu(), { target: { value: ANY.id } });
    fireEvent.change(screen.getByLabelText("Project"), { target: { value: "beta" } });
    expect(shown()).toBe("anywhere");
  });

  it("Clear all keeps the chosen profile, which then reads changed", async () => {
    stubServer([BUGS]);
    await openBoard(`/board?project=alpha&priority=high&type=bug&open.sort=updated&${PROFILE_KEY}=${BUGS.id}`);
    fireEvent.click(screen.getByRole("button", { name: "Clear all filters" }));
    expect(search()).toEqual({ "open.sort": "updated", [PROFILE_KEY]: BUGS.id });
    expect(shown()).toBe("Bugs" + CHANGED);
  });

  it("Update overwrites the chosen profile's keys and project with the Board's, and it reads unchanged after", async () => {
    const server = stubServer([BUGS]);
    await openBoard(`/board?project=alpha&priority=high&type=bug&open.sort=updated&${PROFILE_KEY}=${BUGS.id}&ticket=T-1`);
    fireEvent.click(screen.getByRole("button", { name: "Add Priority Critical" }));
    fireEvent.change(screen.getByLabelText("Filter"), { target: { value: "x y" } });
    fireEvent.click(button("Update")!);
    await waitFor(() => expect(shown()).toBe("Bugs"));
    expect(server.writes()).toEqual([{ method: "PATCH", path: "/api/board-profiles/" + BUGS.id,
      body: { query: "priority=critical,high&type=bug&q=x+y&open.sort=updated", project: "alpha" } }]);
    expect(button("Update")).toBeNull();
    expect(await screen.findByText("Profile Bugs updated")).toBeTruthy();
  });

  it("Update keeps the profile's choice of saving a project: none for a profile saved without one", async () => {
    const server = stubServer([ANY]);
    await openBoard(`/board?project=beta&q=drag&${PROFILE_KEY}=${ANY.id}`);
    fireEvent.click(screen.getByRole("button", { name: "Add Type Task" }));
    fireEvent.click(button("Update")!);
    await waitFor(() => expect(server.writes()).toHaveLength(1));
    expect(server.writes()[0]?.body).toEqual({ query: "type=task&q=drag", project: null });
  });
});

describe("Board: Rename and Delete", () => {
  it("Rename opens with the name, saves the new one and the menu shows it", async () => {
    const server = stubServer([BUGS, ANY]);
    await openBoard(`/board?${PROFILE_KEY}=${ANY.id}&q=drag`);
    fireEvent.click(button("Rename")!);
    const name = dialog().getByLabelText(/^Name/) as HTMLInputElement;
    expect(name.value).toBe("anywhere");
    expect(dialog().queryByLabelText(SAVE_PROJECT)).toBeNull();
    fireEvent.change(name, { target: { value: "" } });
    fireEvent.click(dialog().getByRole("button", { name: "Save" }));
    expect(dialog().getByText(NAME_REQUIRED)).toBeTruthy();
    fireEvent.change(name, { target: { value: "Zed drag" } });
    fireEvent.click(dialog().getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(server.writes()).toEqual([{ method: "PATCH", path: "/api/board-profiles/" + ANY.id, body: { name: "Zed drag" } }]);
    expect(names()).toEqual([NO_PROFILE, "Bugs", "Zed drag"]);
    expect(shown()).toBe("Zed drag");
    expect(await screen.findByText("Profile renamed to Zed drag")).toBeTruthy();
  });

  it("Delete asks first, naming the profile; Cancel sends nothing; Delete removes it and takes profile out of the address, filters kept", async () => {
    const server = stubServer([BUGS, ANY]);
    await openBoard(`/board?project=alpha&priority=high&type=bug&open.sort=updated&${PROFILE_KEY}=${BUGS.id}`);
    fireEvent.click(button("Delete")!);
    expect(dialog().getByTestId("delete-profile-line").textContent).toBe("Delete the profile Bugs. The Board keeps its filters as they are.");
    fireEvent.click(dialog().getByRole("button", { name: "Cancel" }));
    expect(server.writes()).toEqual([]);
    fireEvent.click(button("Delete")!);
    fireEvent.click(dialog().getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(server.writes()).toEqual([{ method: "DELETE", path: "/api/board-profiles/" + BUGS.id, body: undefined }]);
    expect(search()).toEqual({ project: "alpha", priority: "high", type: "bug", "open.sort": "updated" });
    expect(names()).toEqual([NO_PROFILE, "anywhere"]);
    expect(await screen.findByText("Profile Bugs deleted")).toBeTruthy();
  });

  it("a refused delete stays in the dialog", async () => {
    stubServer([BUGS], { refuse: (c) => (c.method === "DELETE" ? json({ error: "data/board-profiles.json is not valid JSON" }, 409) : undefined) });
    await openBoard(`/board?${PROFILE_KEY}=${BUGS.id}`);
    fireEvent.click(button("Delete")!);
    fireEvent.click(dialog().getByRole("button", { name: "Delete" }));
    expect(await dialog().findByRole("alert")).toBeTruthy();
    expect(search()[PROFILE_KEY]).toBe(BUGS.id);
  });
});

describe("Board: a Save while the list loads", () => {
  it("keeps the saved profile chosen and listed when the list answers after it", async () => {
    let answer: (r: Response) => void = () => undefined;
    const server = stubServer([BUGS], { listed: () => new Promise<Response>((resolve) => { answer = resolve; }) });
    window.history.replaceState(null, "", "/board?type=task");
    render(<App />);
    await screen.findByTestId("count-open");
    expect(menu().disabled).toBe(true);
    fireEvent.click(button("Save as profile")!);
    fireEvent.change(dialog().getByLabelText(/^Name/), { target: { value: "Tasks" } });
    fireEvent.click(dialog().getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    const made = "bp20261018T120000-000001";
    expect(server.writes()).toHaveLength(1);
    expect(search()).toEqual({ type: "task", [PROFILE_KEY]: made });
    // the list's answer was read before the Save: it does not hold the new profile
    await act(async () => { answer(json({ profiles: [BUGS] })); });
    await waitFor(() => expect(names()).toEqual([NO_PROFILE, "Bugs", "Tasks"]));
    expect(search()).toEqual({ type: "task", [PROFILE_KEY]: made });
    expect(shown()).toBe("Tasks");
  });

  it("withWrites lays the page's writes over a list: added, replaced, deleted", () => {
    const renamed = { ...ANY, name: "Zed" };
    const made: BoardProfile = { id: "bp20261018T120000-000009", name: "New", query: "", project: null };
    expect(withWrites([BUGS, ANY], new Map<string, BoardProfile | null>([[ANY.id, renamed], [made.id, made]]))).toEqual([BUGS, made, renamed]);
    expect(withWrites([BUGS, ANY], new Map([[BUGS.id, null]]))).toEqual([ANY]);
  });
});

describe("Board: a profile= that names no profile", () => {
  it("is dropped with one history replace once the list has answered; while it loads nothing is decided", async () => {
    let answer: (r: Response) => void = () => undefined;
    stubServer([BUGS], { listed: () => new Promise<Response>((resolve) => { answer = resolve; }) });
    window.history.replaceState(null, "", `/board?type=bug&${PROFILE_KEY}=bp20261018T000000-dead00`);
    render(<App />);
    await screen.findByTestId("count-open");
    expect(menu().disabled).toBe(true);
    expect(shown()).toBe("Loading profiles…");
    expect(search()[PROFILE_KEY]).toBe("bp20261018T000000-dead00");
    const replaces = vi.spyOn(window.history, "replaceState");
    await act(async () => { answer(json({ profiles: [BUGS] })); });
    await waitFor(() => expect(search()).toEqual({ type: "bug" }));
    expect(replaces).toHaveBeenCalledTimes(1);
    expect(shown()).toBe(NO_PROFILE);
  });

  it("is dropped when the file cannot be read, whose reason the menu shows", async () => {
    stubServer([], { listed: async () => json({ profiles: [], error: "/d/data/board-profiles.json is not valid JSON (x): fix it by hand or remove it" }) });
    await openBoard(`/board?${PROFILE_KEY}=${BUGS.id}`);
    await waitFor(() => expect(search()).toEqual({}));
    expect(screen.getByText(/board-profiles\.json is not valid JSON/)).toBeTruthy();
  });

  it("is kept while the list cannot be read at all, whose reason the menu shows", async () => {
    stubServer([], { listed: async () => json({ error: "server down" }, 500) });
    window.history.replaceState(null, "", `/board?${PROFILE_KEY}=${BUGS.id}`);
    render(<App />);
    await waitFor(() => expect(shown()).toBe("Profiles unavailable"));
    expect(menu().disabled).toBe(true);
    expect(search()[PROFILE_KEY]).toBe(BUGS.id);
    expect(screen.getByText(LOAD_FAILED + "server down")).toBeTruthy();
  });
});

describe("Board: a failed list read", () => {
  it("stays said under the menu after a Save shows the new profile alone, until a read succeeds", async () => {
    let n = 0;
    const server = stubServer([BUGS], { listed: async () => (++n === 1 ? json({ error: "server down" }, 500) : json({ profiles: [BUGS] })) });
    window.history.replaceState(null, "", "/board?type=task");
    render(<App />);
    await screen.findByText(LOAD_FAILED + "server down");
    fireEvent.click(button("Save as profile")!);
    fireEvent.change(dialog().getByLabelText(/^Name/), { target: { value: "Tasks" } });
    fireEvent.click(dialog().getByRole("button", { name: "Save" }));
    await waitFor(() => expect(names()).toEqual([NO_PROFILE, "Tasks"]));
    expect(search()[PROFILE_KEY]).toBe("bp20261018T120000-000001");
    expect(screen.getByText(LOAD_FAILED + "server down")).toBeTruthy();       // the list is not all
    // another tab deletes it; the Rename's 404 reads the list again, which now answers
    server.removeElsewhere("bp20261018T120000-000001");
    fireEvent.click(button("Rename")!);
    fireEvent.change(dialog().getByLabelText(/^Name/), { target: { value: "Tasks 2" } });
    fireEvent.click(dialog().getByRole("button", { name: "Save" }));
    await waitFor(() => expect(names()).toEqual([NO_PROFILE, "Bugs"]));
    expect(screen.queryByText(LOAD_FAILED + "server down")).toBeNull();
  });
});

describe("Board: a profile deleted in another tab", () => {
  const url = `/board?project=alpha&priority=high&type=bug&open.sort=updated&${PROFILE_KEY}=${BUGS.id}`;

  it("Update's 404 takes profile out of the address, says so and reads the list again; the filters stay", async () => {
    const server = stubServer([BUGS, ANY]);
    await openBoard(url);
    server.removeElsewhere(BUGS.id);
    fireEvent.click(screen.getByRole("button", { name: "Add Origin none" }));
    fireEvent.click(button("Update")!);
    await waitFor(() => expect(search()[PROFILE_KEY]).toBeUndefined());
    expect(search()).toEqual({ project: "alpha", priority: "high", type: "bug", origin: "none", "open.sort": "updated" });
    expect(await screen.findByText("no profile " + BUGS.id)).toBeTruthy();
    await waitFor(() => expect(server.reads()).toBe(2));
    expect(names()).toEqual([NO_PROFILE, "anywhere"]);
    expect([button("Update"), button("Rename"), button("Delete")]).toEqual([null, null, null]);
  });

  it("Rename's and Delete's 404 close the dialog, take profile out of the address and read the list again", async () => {
    for (const action of ["Rename", "Delete"] as const) {
      const server = stubServer([BUGS, ANY]);
      const view = await openBoard(url);
      server.removeElsewhere(BUGS.id);
      fireEvent.click(button(action)!);
      if (action === "Rename") fireEvent.change(dialog().getByLabelText(/^Name/), { target: { value: "Other" } });
      fireEvent.click(dialog().getByRole("button", { name: action === "Rename" ? "Save" : "Delete" }));
      await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
      expect(search()).toEqual({ project: "alpha", priority: "high", type: "bug", "open.sort": "updated" });
      await waitFor(() => expect(server.reads()).toBe(2));
      expect(names()).toEqual([NO_PROFILE, "anywhere"]);
      view.unmount();
      vi.unstubAllGlobals();
    }
  });
});
