import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { App } from "../App";
import { TOKEN_KEY } from "../api";
import type { Issue, Project } from "../api/types";
import { DRAFT_KEY, emptyDraft, noteDraft, NOTE_TITLE_MAX } from "../issues/model";
import { parentOf } from "../shell/back";
import { navSections } from "../shell/Shell";
import { localTime } from "../shell/time";
import { brainTagLine, CHANGED_ELSEWHERE_LINE, DELETED_LINE, draftHasContent, HELD_GONE_LINE, HELD_HIDDEN_LINE, NOTE_REQUIRED, PROJECT_REQUIRED, PROJECTS_WAITING, REPLACE_DRAFT_LINE, SAVE_KEYS } from "./NotesScreen";
import { baseOf, type Note, promotedHref, promotedLabel, sortNotes, TEXT_MAX, textLength } from "./model";

// Notes (DASH-D1-029). The api module is the real one: every request goes through fetch to the stub
// below, a small fake server that keeps the notes (live and deleted), so both the request sent and
// what the screen shows after it are checked.

interface Call { method: string; path: string; body: unknown }

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function project(name: string, active = false): Project {
  return { name, path: "/p/" + name, prefix: name.slice(0, 4).toUpperCase(), branch: name, active, checklists_enabled: true, path_exists: true,
    created_at: null, modified_at: null, dates_estimated: false };
}
// beta stands for the project whose branch the brain checkout is on (the dashboard's own, on the real install)
const PROJECTS = [project("simplex_mind"), project("alpha"), project("beta", true)];

function note(id: string, over: Partial<Note> = {}): Note {
  return { id, project: "alpha", text: "Text of " + id, time: "2026-10-1" + id.slice(-1) + "T10:00:00.000Z", edited: null, pinned: false, promoted: null, ...over };
}

// n1 oldest .. n5 newest; n2 pinned; n3 edited last; n4 promoted to an issue; n5 a simplex_mind note promoted to memory
const NOTES = [
  note("n20261011T100000-000001", { text: "Countdown clips at 1280px.\nSeen on the pass panel." }),
  note("n20261012T100000-000002", { pinned: true, text: "Pinned idea for the board" }),
  note("n20261013T100000-000003", { edited: "2026-10-16T09:00:00.000Z", text: "Edited later about memory recall" }),
  note("n20261014T100000-000004", { promoted: { kind: "issue", id: "ALPH-T9-004" }, text: "Became an issue" }),
  // promoted before the text memory ids (SIMP-D1-180): the whole number it holds still opens the memory
  note("n20261015T100000-000005", { project: "simplex_mind", promoted: { kind: "memory", id: 412 }, text: "Brain note saved to memory" }),
];
const [N1, N2, N3, N4, N5] = NOTES.map((n) => n.id) as [string, string, string, string, string];

interface Srv {
  live: Note[];
  deleted: Note[];
  calls: Call[];
  issues: Issue[];
  /** Answer POST /memory yourself (undefined: saved as ALPH-M-T9-500). */
  memory?: (body: Record<string, unknown>) => Response | undefined;
}

function stub(srv: Srv): void {
  let made = 0;
  vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const body = typeof init?.body === "string" ? JSON.parse(init.body) as Record<string, unknown> : undefined;
    srv.calls.push({ method, path, body });
    if (path === "/api/health") return json({ ok: true, version: "0.1.0", brain_root: "/b", brain_found: true });
    if (path === "/api/projects") return json(PROJECTS);
    if (path === "/api/overview") return json({ open: 0, awaiting_you: 0, pending_checklists: 0, memories_active: 0, per_project: [], resume_line: null, distill_pending: 0, sweep_pending: 0 });
    if (path === "/api/notes" && method === "GET") return json({ notes: srv.live });
    if (path === "/api/notes?deleted=1" && method === "GET") return json({ notes: srv.deleted });
    if (path === "/api/notes" && method === "POST") {
      made += 1;
      const n = note("n20261017T100000-00010" + made, { project: String(body?.project), text: String(body?.text).trim(), time: "2026-10-17T10:00:0" + made + ".000Z" });
      srv.live = [n, ...srv.live];
      return json(n, 201);
    }
    const one = /^\/api\/notes\/([^/]+)(?:\/(restore|memory))?$/.exec(path);
    if (one) {
      const id = decodeURIComponent(one[1] as string);
      const live = srv.live.find((n) => n.id === id);
      if (one[2] === "restore") {
        const d = srv.deleted.find((n) => n.id === id);
        if (!d) return json({ error: "note " + id + " is not deleted" }, 409);
        const { deleted: _d, ...back } = d;
        void _d;
        srv.deleted = srv.deleted.filter((n) => n.id !== id);
        srv.live = [back, ...srv.live];
        return json(back);
      }
      if (!live) return json({ error: "no note " + id }, 404);
      if (one[2] === "memory") {
        const own = srv.memory?.(body ?? {});
        if (own) return own;
        const promoted = { ...live, promoted: { kind: "memory" as const, id: "ALPH-M-T9-500" } };
        srv.live = srv.live.map((n) => (n.id === id ? promoted : n));
        return json({ note: promoted, memory_id: "ALPH-M-T9-500", warning: null });
      }
      if (method === "PATCH") {
        // as the server: an edit whose base is no longer the note's is 409 with the note as it is now
        const { base, ...fields } = body ?? {};
        if (base !== undefined && base !== (live.edited ?? live.time)) return json({ error: "note " + id + " was changed elsewhere since it was opened", note: live }, 409);
        const next = { ...live, ...(fields as Partial<Note>), ...("text" in fields ? { edited: "2026-10-17T11:00:00.000Z" } : {}) };
        srv.live = srv.live.map((n) => (n.id === id ? next : n));
        return json(next);
      }
      if (method === "DELETE") {
        const gone = { ...live, deleted: "2026-10-17T12:00:00.000Z" };
        srv.live = srv.live.filter((n) => n.id !== id);
        srv.deleted = [gone, ...srv.deleted];
        return json(gone);
      }
    }
    // the Issues screen's reads and its create (Make issue)
    if (path.startsWith("/api/issues") && method === "GET") return json({ issues: srv.issues, projects: PROJECTS.map((p) => ({ name: p.name, branch: p.branch, commit: "abc1234" })) });
    if (path === "/api/issues" && method === "POST") {
      const { project: proj, ...rest } = body ?? {};
      const created = { id: "ALPH-T9-050", project: String(proj), severity: "minor", priority: "medium", status: "open", area: "", expected: "", actual: "", repro: [], capture: null,
        capture_path: null, pins: [], pins_fingerprint: "", docs: [], pinned_image_path: null, created_at: "2026-10-17 12:00:00", updated_at: "2026-10-17 12:00:00", notes: null,
        ...(rest as Partial<Issue>) } as Issue;
      srv.issues = [...srv.issues, created];
      return json(created, 201);
    }
    if (path === "/api/templates") return json([]);
    if (path.startsWith("/api/memory?")) return json({ entries: [], total: 0 });
    if (path.startsWith("/api/memory/")) return json({ error: "not here" }, 404);
    return json([]);
  }));
}

function server(live: Note[] = NOTES, deleted: Note[] = []): Srv {
  const srv: Srv = { live: [...live], deleted: [...deleted], calls: [], issues: [] };
  stub(srv);
  return srv;
}

function open(path: string) {
  window.history.replaceState(null, "", path);
  render(<App />);
}

const query = () => new URLSearchParams(window.location.search);
const cardIds = () => screen.queryAllByTestId(/^note-n/).map((c) => c.getAttribute("data-testid")?.slice("note-".length));
const writes = (srv: Srv) => srv.calls.filter((c) => c.method !== "GET");
const card = (id: string) => screen.getByTestId("note-" + id);

beforeEach(() => {
  window.localStorage.setItem(TOKEN_KEY, "tok-9");
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  window.localStorage.clear();
  window.history.replaceState(null, "", "/");
});

describe("Notes route and shell", () => {
  it("is WORKSPACE · Notes in the SideNav and lights up at /notes", async () => {
    server();
    const workspace = navSections([]).find((s) => s.title === "Workspace");
    expect(workspace?.items.map((i) => i.value)).toContain("/notes");
    open("/overview");
    await act(async () => { screen.getByRole("button", { name: "Notes" }).click(); });
    expect(window.location.pathname).toBe("/notes");
    expect(screen.getByRole("button", { name: "Notes" }).className).toContain("spx-sidenav__item--active");
    expect(screen.getByTestId("topbar-line").textContent).toBe('READY. LOAD "Notes",8,1');
    await screen.findByTestId("note-" + N1);
  });

  it("lists the projects with their counts, All first; a project click writes ?project= and the crumbs name it", async () => {
    server();
    open("/notes");
    await screen.findByTestId("note-" + N1);
    const list = screen.getByTestId("notes-projects");
    const rows = within(list).getAllByRole("button").map((b) => b.textContent);
    expect(rows).toEqual(["All projects5", "simplex_mind1", "alpha4", "beta0"]);
    expect(screen.getByTestId("notes-project-all").getAttribute("aria-current")).toBe("true");
    fireEvent.click(screen.getByTestId("notes-project-alpha"));
    expect(query().get("project")).toBe("alpha");
    expect(screen.getByTestId("notes-project-alpha").getAttribute("aria-current")).toBe("true");
    expect(cardIds()).not.toContain(N5);
    expect(screen.getByTestId("topbar-line").textContent).toBe('READY. LOAD "Notes/alpha",8,1');
    fireEvent.click(screen.getByTestId("notes-project-all"));
    expect(query().get("project")).toBeNull();
    expect(cardIds()).toContain(N5);
  });

  it("Back from a note open for editing is the notes with the same filters", () => {
    expect(parentOf("/notes", "?project=alpha&q=x&id=n1")).toBe("/notes?project=alpha&q=x");
    expect(parentOf("/notes", "?project=alpha")).toBeNull();
  });
});

describe("note cards", () => {
  it("show the time, Pinned and promoted badges linking to the issue or the memory, pinned first with a phosphor border", async () => {
    server();
    open("/notes");
    await screen.findByTestId("note-" + N1);
    // newest first, the pinned note lifted to the top
    expect(cardIds()).toEqual([N2, N5, N4, N3, N1]);
    expect(card(N2).getAttribute("data-pinned")).toBe("");
    expect(card(N2).style.border).toContain("var(--phosphor)");
    expect(card(N1).style.border).toContain("var(--border-hair)");
    expect(within(card(N2)).getByText("Pinned")).toBeTruthy();
    expect(within(card(N1)).getByTestId("note-time").textContent).toBe(localTime(NOTES[0]?.time ?? null));
    expect(within(card(N3)).getByTestId("note-edited").textContent).toBe("edited " + localTime("2026-10-16T09:00:00.000Z"));
    const issueLink = within(card(N4)).getByRole("link", { name: "Open issue ALPH-T9-004" });
    expect(issueLink.getAttribute("href")).toBe("/review/issues?id=ALPH-T9-004");
    expect(within(card(N4)).getByTestId("promoted-badge").textContent).toBe("→ issue ALPH-T9-004");
    const memLink = within(card(N5)).getByRole("link", { name: "Open memory 412" });
    expect(memLink.getAttribute("href")).toBe("/memory?id=412");
    // a promoted note is one thing: its two actions are off and say why
    for (const name of ["Make issue", "Save to memory"]) {
      const b = within(card(N4)).getByRole("button", { name }) as HTMLButtonElement;
      expect(b.disabled).toBe(true);
      expect(b.title).toContain("Already promoted to issue ALPH-T9-004");
      expect((within(card(N1)).getByRole("button", { name }) as HTMLButtonElement).disabled).toBe(false);
    }
    // the text keeps its lines
    expect(within(card(N1)).getByTestId("note-text").textContent).toBe("Countdown clips at 1280px.\nSeen on the pass panel.");
    fireEvent.click(memLink);
    expect(window.location.pathname + window.location.search).toBe("/memory?id=412");
  });

  it("pin and unpin send the PATCH and the list follows the answer", async () => {
    const srv = server();
    open("/notes");
    await screen.findByTestId("note-" + N1);
    fireEvent.click(within(card(N1)).getByRole("button", { name: "Pin" }));
    await waitFor(() => expect(writes(srv)).toEqual([{ method: "PATCH", path: "/api/notes/" + N1, body: { pinned: true } }]));
    await waitFor(() => expect(cardIds().slice(0, 2)).toEqual([N2, N1]));
    fireEvent.click(within(card(N2)).getByRole("button", { name: "Unpin" }));
    await waitFor(() => expect(writes(srv).at(-1)).toEqual({ method: "PATCH", path: "/api/notes/" + N2, body: { pinned: false } }));
  });

  it("Edit opens the note in place (?id=), Ctrl+Enter saves the text, Escape cancels", async () => {
    const srv = server();
    open("/notes?project=alpha");
    await screen.findByTestId("note-" + N1);
    fireEvent.click(within(card(N1)).getByRole("button", { name: "Edit" }));
    expect(query().get("id")).toBe(N1);
    expect(query().get("project")).toBe("alpha");
    const box = within(card(N1)).getByLabelText("Edit note") as HTMLTextAreaElement;
    expect(box.value).toBe(NOTES[0]?.text);
    fireEvent.change(box, { target: { value: "Edited words" } });
    fireEvent.keyDown(box, { key: "Escape" });
    await waitFor(() => expect(query().get("id")).toBeNull());
    expect(writes(srv)).toEqual([]);
    expect(within(card(N1)).getByTestId("note-text").textContent).toBe(NOTES[0]?.text);
    fireEvent.click(within(card(N1)).getByRole("button", { name: "Edit" }));
    const again = within(card(N1)).getByLabelText("Edit note");
    fireEvent.change(again, { target: { value: "Edited words" } });
    fireEvent.keyDown(again, { key: "Enter" });   // a plain Enter is a new line, not a save
    expect(writes(srv)).toEqual([]);
    fireEvent.keyDown(again, { key: "Enter", ctrlKey: true });
    // the save names the base it opened with: the note's time, as it was never edited
    await waitFor(() => expect(writes(srv)).toEqual([{ method: "PATCH", path: "/api/notes/" + N1, body: { text: "Edited words", base: NOTES[0]?.time } }]));
    await waitFor(() => expect(query().get("id")).toBeNull());
    await waitFor(() => expect(within(card(N1)).getByTestId("note-text").textContent).toBe("Edited words"));
    expect(query().get("project")).toBe("alpha");
  });
});

describe("an edit another tab overtook", () => {
  it("a note edited before is opened with its edited stamp as the base, and the save goes through", async () => {
    const srv = server();
    open("/notes");
    await screen.findByTestId("note-" + N3);
    fireEvent.click(within(card(N3)).getByRole("button", { name: "Edit" }));
    const box = within(card(N3)).getByLabelText("Edit note");
    fireEvent.change(box, { target: { value: "Newer words" } });
    fireEvent.keyDown(box, { key: "Enter", ctrlKey: true });
    await waitFor(() => expect(writes(srv)).toEqual([{ method: "PATCH", path: "/api/notes/" + N3, body: { text: "Newer words", base: "2026-10-16T09:00:00.000Z" } }]));
    await waitFor(() => expect(query().get("id")).toBeNull());
    expect(screen.queryByTestId("editor-changed")).toBeNull();
  });

  it("a 409 keeps the user's text, says the note was changed elsewhere, shows the newer text and offers to load it", async () => {
    const srv = server();
    open("/notes");
    await screen.findByTestId("note-" + N1);
    fireEvent.click(within(card(N1)).getByRole("button", { name: "Edit" }));
    const box = within(card(N1)).getByLabelText("Edit note") as HTMLTextAreaElement;
    // another tab saves over it while this editor is open
    srv.live = srv.live.map((n) => (n.id === N1 ? { ...n, text: "Tab B's words", edited: "2026-10-17T09:30:00.000Z" } : n));
    fireEvent.change(box, { target: { value: "Tab A's words" } });
    fireEvent.keyDown(box, { key: "Enter", ctrlKey: true });
    const alert = await within(card(N1)).findByTestId("editor-changed");
    expect(writes(srv)).toEqual([{ method: "PATCH", path: "/api/notes/" + N1, body: { text: "Tab A's words", base: NOTES[0]?.time } }]);
    expect(alert.textContent).toContain(CHANGED_ELSEWHERE_LINE);
    expect(within(alert).getByTestId("editor-newer-text").textContent).toBe("Tab B's words");
    expect(box.value).toBe("Tab A's words");   // nothing the user wrote is dropped
    expect(query().get("id")).toBe(N1);
    expect(srv.live.find((n) => n.id === N1)?.text).toBe("Tab B's words");
    const save = within(card(N1)).getByRole("button", { name: "Save" }) as HTMLButtonElement;
    expect(save.disabled).toBe(true);   // not again over the newer text until it is loaded
    fireEvent.keyDown(box, { key: "Enter", ctrlKey: true });
    expect(writes(srv)).toHaveLength(1);
    fireEvent.click(within(alert).getByRole("button", { name: "Load the newer text" }));
    expect(box.value).toBe("Tab B's words");
    expect(within(card(N1)).queryByTestId("editor-changed")).toBeNull();
    fireEvent.change(box, { target: { value: "Tab B's words, and A's" } });
    fireEvent.click(save);
    await waitFor(() => expect(writes(srv).at(-1)).toEqual({ method: "PATCH", path: "/api/notes/" + N1, body: { text: "Tab B's words, and A's", base: "2026-10-17T09:30:00.000Z" } }));
    await waitFor(() => expect(query().get("id")).toBeNull());
    await waitFor(() => expect(within(card(N1)).getByTestId("note-text").textContent).toBe("Tab B's words, and A's"));
  });

  it("baseOf is the edited stamp, or the time when the note was never edited", () => {
    expect(baseOf(NOTES[0] as Note)).toBe(NOTES[0]?.time);
    expect(baseOf(NOTES[2] as Note)).toBe("2026-10-16T09:00:00.000Z");
  });
});

describe("an open editor whose note leaves the list", () => {
  it("stays, with the unsaved text, when another tab promotes it under Not promoted, and says why; then when it is deleted elsewhere", async () => {
    const srv = server();
    open("/notes?promoted=none");
    await screen.findByTestId("note-" + N1);
    fireEvent.click(within(card(N1)).getByRole("button", { name: "Edit" }));
    fireEvent.change(within(card(N1)).getByLabelText("Edit note"), { target: { value: "Unsaved words" } });
    expect(screen.queryByTestId("editor-held")).toBeNull();
    // another tab promotes it; a pin here makes the list poll again
    srv.live = srv.live.map((n) => (n.id === N1 ? { ...n, promoted: { kind: "issue" as const, id: "ALPH-T9-060" } } : n));
    fireEvent.click(within(card(N3)).getByRole("button", { name: "Pin" }));
    await waitFor(() => expect(within(card(N1)).getByTestId("editor-held").textContent).toBe(HELD_HIDDEN_LINE));
    expect((within(card(N1)).getByLabelText("Edit note") as HTMLTextAreaElement).value).toBe("Unsaved words");
    expect(cardIds()).toEqual([N3, N2, N1]);   // the pinned first, then in its sort place
    expect((within(card(N1)).getByRole("button", { name: "Save" }) as HTMLButtonElement).disabled).toBe(false);
    // then it is deleted elsewhere: the text still stays, Save is off, and the line says how to keep it
    srv.live = srv.live.filter((n) => n.id !== N1);
    fireEvent.click(within(card(N3)).getByRole("button", { name: "Unpin" }));
    await waitFor(() => expect(within(card(N1)).getByTestId("editor-held").textContent).toBe(HELD_GONE_LINE));
    expect((within(card(N1)).getByLabelText("Edit note") as HTMLTextAreaElement).value).toBe("Unsaved words");
    expect((within(card(N1)).getByRole("button", { name: "Save" }) as HTMLButtonElement).disabled).toBe(true);
    // closing the editor lets it go
    fireEvent.click(within(card(N1)).getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(cardIds()).not.toContain(N1));
  });
});

describe("the composer", () => {
  it("saves into the one chosen project on Ctrl+Enter, not on Enter, and says Ctrl+Enter, not the Mac's keys", async () => {
    const srv = server();
    open("/notes?project=beta");
    await screen.findByTestId("composer");
    const composer = screen.getByTestId("composer");
    expect(composer.textContent).toContain(SAVE_KEYS);
    expect(SAVE_KEYS).toBe("Ctrl+Enter to save");
    expect(composer.textContent).not.toContain("⌘");
    expect(within(composer).queryByLabelText("Note project")).toBeNull();   // one project chosen: no question
    const box = within(composer).getByLabelText("New note") as HTMLTextAreaElement;
    expect(box.placeholder).toBe("Jot something about beta…");
    fireEvent.change(box, { target: { value: "  a beta thought  " } });
    fireEvent.keyDown(box, { key: "Enter" });
    expect(writes(srv)).toEqual([]);
    fireEvent.keyDown(box, { key: "Enter", ctrlKey: true });
    await waitFor(() => expect(writes(srv)).toEqual([{ method: "POST", path: "/api/notes", body: { project: "beta", text: "  a beta thought  " } }]));
    await waitFor(() => expect(box.value).toBe(""));
    await waitFor(() => expect(cardIds()).toEqual(["n20261017T100000-000101"]));
  });

  it("with no one project chosen asks which, simplex_mind first; Save note sends it", async () => {
    const srv = server();
    open("/notes");
    const composer = await screen.findByTestId("composer");
    const save = within(composer).getByRole("button", { name: "Save note" }) as HTMLButtonElement;
    const which = await within(composer).findByLabelText("Note project") as HTMLSelectElement;
    expect(which.value).toBe("simplex_mind");
    fireEvent.change(which, { target: { value: "alpha" } });
    fireEvent.change(within(composer).getByLabelText("New note"), { target: { value: "for alpha" } });
    fireEvent.click(save);
    await waitFor(() => expect(writes(srv)).toEqual([{ method: "POST", path: "/api/notes", body: { project: "alpha", text: "for alpha" } }]));
  });

  it("refuses a text over the server's cap before sending it", async () => {
    const srv = server();
    open("/notes?project=alpha");
    const composer = await screen.findByTestId("composer");
    fireEvent.change(within(composer).getByLabelText("New note"), { target: { value: "x".repeat(20001) } });
    expect(composer.textContent).toContain("Over 20000 characters");
    expect((within(composer).getByRole("button", { name: "Save note" }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.keyDown(within(composer).getByLabelText("New note"), { key: "Enter", ctrlKey: true });
    expect(writes(srv)).toEqual([]);
  });
});

describe("Save with no text says what it needs (R-D45)", () => {
  it("the composer's text is starred; Save note with none sends nothing, says so under it and focuses it; typing removes the line", async () => {
    const srv = server();
    open("/notes?project=alpha");
    const composer = await screen.findByTestId("composer");
    const box = within(composer).getByLabelText("New note") as HTMLTextAreaElement;
    expect(box.getAttribute("aria-required")).toBe("true");
    expect(within(composer).getByTestId("required-mark").textContent).toBe("*(required)");
    const save = within(composer).getByRole("button", { name: "Save note" }) as HTMLButtonElement;
    expect(save.disabled).toBe(false);
    expect(within(composer).queryByTestId("note-required")).toBeNull();
    fireEvent.change(box, { target: { value: "   " } });
    save.focus();
    fireEvent.click(save);
    expect(within(composer).getByTestId("note-required").textContent).toBe(NOTE_REQUIRED);
    expect(NOTE_REQUIRED).toBe("Required: write the note");
    expect(document.activeElement).toBe(box);
    fireEvent.change(box, { target: { value: "a thought" } });
    expect(within(composer).queryByTestId("note-required")).toBeNull();
    expect(writes(srv)).toEqual([]);
    fireEvent.click(save);
    await waitFor(() => expect(writes(srv)).toEqual([{ method: "POST", path: "/api/notes", body: { project: "alpha", text: "a thought" } }]));
  });

  it("the editor's text is starred; Save with it emptied sends nothing, says so under it and focuses it; typing removes the line", async () => {
    const srv = server();
    open("/notes");
    await screen.findByTestId("note-" + N1);
    fireEvent.click(within(card(N1)).getByRole("button", { name: "Edit" }));
    const box = within(card(N1)).getByLabelText("Edit note") as HTMLTextAreaElement;
    expect(box.getAttribute("aria-required")).toBe("true");
    expect(within(card(N1)).getByTestId("required-mark").textContent).toBe("*(required)");
    fireEvent.change(box, { target: { value: "" } });
    const save = within(card(N1)).getByRole("button", { name: "Save" }) as HTMLButtonElement;
    expect(save.disabled).toBe(false);
    save.focus();
    fireEvent.click(save);
    expect(within(card(N1)).getByTestId("note-required").textContent).toBe(NOTE_REQUIRED);
    expect(document.activeElement).toBe(box);
    fireEvent.change(box, { target: { value: "Kept words" } });
    expect(within(card(N1)).queryByTestId("note-required")).toBeNull();
    expect(writes(srv)).toEqual([]);
    fireEvent.click(save);
    await waitFor(() => expect(writes(srv)).toEqual([{ method: "PATCH", path: "/api/notes/" + N1, body: { text: "Kept words", base: NOTES[0]?.time } }]));
  });
});

describe("Save note with no project says what it waits for (R-D45)", () => {
  /** The fake server, with /api/projects answered by `projects` instead. */
  const withProjects = (projects: () => Promise<Response>) => {
    const srv = server();
    const inner = globalThis.fetch;
    vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => (path === "/api/projects" ? projects() : inner(path, init))));
    return srv;
  };

  it("with no project to choose, the starred select says Required: choose a project, gets the focus, and nothing is sent", async () => {
    let read = 0;
    const srv = withProjects(async () => { read += 1; return json([]); });
    open("/notes");
    const composer = await screen.findByTestId("composer");
    const which = within(composer).getByLabelText("Note project") as HTMLSelectElement;
    expect(which.getAttribute("aria-required")).toBe("true");
    expect(within(composer).getAllByTestId("required-mark")).toHaveLength(2);   // the text's and the project's
    await waitFor(() => expect(read).toBeGreaterThan(0));
    await act(async () => { await Promise.resolve(); });   // the empty list is read: there is nothing to choose
    fireEvent.change(within(composer).getByLabelText("New note"), { target: { value: "a thought" } });
    const save = within(composer).getByRole("button", { name: "Save note" }) as HTMLButtonElement;
    expect(save.disabled).toBe(false);
    expect(within(composer).queryByText(PROJECT_REQUIRED)).toBeNull();
    save.focus();
    fireEvent.click(save);
    expect(within(composer).getByText(PROJECT_REQUIRED).closest(".spx-field__hint--error")).toBeTruthy();
    expect(PROJECT_REQUIRED).toBe("Required: choose a project");
    expect(document.activeElement).toBe(which);
    expect(within(composer).queryByTestId("note-required")).toBeNull();
    expect(writes(srv)).toEqual([]);
  });

  it("while the project list is loading the line says Waiting for the project list and nothing is sent; once it arrives the line goes and Save sends", async () => {
    let answer: (r: Response) => void = () => undefined;
    let held: Promise<Response> | null = null;
    const srv = withProjects(() => {
      held ??= new Promise<Response>((r) => { answer = r; });
      return held;
    });
    open("/notes");
    const composer = await screen.findByTestId("composer");
    fireEvent.change(within(composer).getByLabelText("New note"), { target: { value: "a thought" } });
    fireEvent.click(within(composer).getByRole("button", { name: "Save note" }));
    expect(within(composer).getByText(PROJECTS_WAITING).closest(".spx-field__hint--error")).toBeTruthy();
    expect(PROJECTS_WAITING).toBe("Waiting for the project list");
    expect(document.activeElement).toBe(within(composer).getByLabelText("Note project"));
    expect(writes(srv)).toEqual([]);
    await act(async () => { answer(json(PROJECTS)); });
    await waitFor(() => expect(within(composer).queryByText(PROJECTS_WAITING)).toBeNull());
    expect(within(composer).queryByText(PROJECT_REQUIRED)).toBeNull();
    expect((within(composer).getByLabelText("Note project") as HTMLSelectElement).value).toBe("simplex_mind");
    fireEvent.click(within(composer).getByRole("button", { name: "Save note" }));
    await waitFor(() => expect(writes(srv)).toEqual([{ method: "POST", path: "/api/notes", body: { project: "simplex_mind", text: "a thought" } }]));
  });
});

describe("the cap counts characters as the server does", () => {
  it("textLength counts code points after the server's trim and line ends, not UTF-16 units", () => {
    expect("😀".length).toBe(2);
    expect(textLength("😀")).toBe(1);
    expect(textLength("  a\r\nb\rc  ")).toBe(5);   // "a\nb\nc", as clean_text makes it
    expect(textLength("😀".repeat(TEXT_MAX))).toBe(TEXT_MAX);
  });

  it("a note of 20000 emoji is not over the cap; one more is", async () => {
    server();
    open("/notes?project=alpha");
    const composer = await screen.findByTestId("composer");
    const box = within(composer).getByLabelText("New note");
    fireEvent.change(box, { target: { value: "😀".repeat(TEXT_MAX) } });
    expect(composer.textContent).not.toContain("Over 20000 characters");
    expect((within(composer).getByRole("button", { name: "Save note" }) as HTMLButtonElement).disabled).toBe(false);
    fireEvent.change(box, { target: { value: "😀".repeat(TEXT_MAX + 1) } });
    expect(composer.textContent).toContain("Over 20000 characters");
  });
});

describe("sort, filter, search, all in the URL", () => {
  it("sorts by Date created newest first by default, Last edited, and the direction; Pinned first can be turned off", async () => {
    server();
    open("/notes");
    await screen.findByTestId("note-" + N1);
    expect(cardIds()).toEqual([N2, N5, N4, N3, N1]);
    fireEvent.click(screen.getByTestId("sort-dir"));
    expect(query().get("dir")).toBe("asc");
    expect(cardIds()).toEqual([N2, N1, N3, N4, N5]);
    fireEvent.change(screen.getByLabelText("Sort"), { target: { value: "edited" } });
    expect(query().get("sort")).toBe("edited");
    expect(query().get("dir")).toBeNull();   // a new sort starts in its own direction
    expect(cardIds()).toEqual([N2, N3, N5, N4, N1]);   // n3 edited on the 16th, after n5 was written
    fireEvent.click(screen.getByRole("switch"));
    expect(query().get("pinfirst")).toBe("0");
    expect(cardIds()).toEqual([N3, N5, N4, N2, N1]);
    fireEvent.click(screen.getByRole("switch"));
    expect(query().get("pinfirst")).toBeNull();
  });

  it("filters by the Pinned, Promoted and Project chips (OR within a group, AND across) and by the search", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    server();
    open("/notes");
    await screen.findByTestId("note-" + N1);
    fireEvent.click(screen.getByRole("button", { name: "Add Promoted To issue" }));
    expect(query().get("promoted")).toBe("issue");
    expect(cardIds()).toEqual([N4]);
    fireEvent.click(screen.getByRole("button", { name: "Add Promoted To memory" }));
    expect(query().get("promoted")).toBe("issue,memory");
    expect(cardIds()).toEqual([N5, N4]);
    fireEvent.click(screen.getByRole("button", { name: "Add Project alpha" }));
    expect(cardIds()).toEqual([N4]);
    fireEvent.click(screen.getByRole("button", { name: "Add Project simplex_mind" }));
    expect(query().get("project")).toBe("simplex_mind,alpha");
    expect(cardIds()).toEqual([N5, N4]);
    expect(screen.getByTestId("notes-project-all").getAttribute("aria-current")).toBeNull();   // two chosen: neither All nor one row
    fireEvent.click(screen.getByRole("button", { name: "Remove Promoted To issue" }));
    fireEvent.click(screen.getByRole("button", { name: "Remove Promoted To memory" }));
    fireEvent.click(screen.getByRole("button", { name: "Add Promoted Not promoted" }));
    expect(cardIds()).toEqual([N2, N3, N1]);
    fireEvent.click(screen.getByRole("button", { name: "Add Pinned Pinned" }));
    expect(cardIds()).toEqual([N2]);
    fireEvent.click(screen.getByRole("button", { name: "Remove Pinned Pinned" }));
    fireEvent.click(screen.getByRole("button", { name: "Add Pinned Not pinned" }));
    expect(cardIds()).toEqual([N3, N1]);
    fireEvent.change(screen.getByLabelText("Search"), { target: { value: "MEMORY" } });
    await act(async () => { vi.advanceTimersByTime(400); });
    expect(query().get("q")).toBe("MEMORY");
    expect(cardIds()).toEqual([N3]);
  });

  it("Clear all wins over a search still waiting in its debounce (DASH-D1-064)", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    server();
    open("/notes?pinned=yes");
    await screen.findByTestId("notes-list");
    fireEvent.change(screen.getByLabelText("Search"), { target: { value: "MEMORY" } });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Clear all filters" })); });
    await act(async () => { vi.advanceTimersByTime(400); });
    expect(query().get("q")).toBeNull();
    expect(query().get("pinned")).toBeNull();
    expect((screen.getByLabelText("Search") as HTMLInputElement).value).toBe("");
  });

  it("reads every key from the URL on load", async () => {
    server();
    open("/notes?project=alpha&promoted=none&sort=edited&dir=asc&pinfirst=0&q=e");
    await screen.findByTestId("note-" + N1);
    expect(cardIds()).toEqual([N1, N2, N3]);
    expect((screen.getByLabelText("Search") as HTMLInputElement).value).toBe("e");
    expect((screen.getByLabelText("Sort") as HTMLSelectElement).value).toBe("edited");
    expect((screen.getByRole("switch") as HTMLInputElement).checked).toBe(false);
    expect(screen.getByTestId("notes-project-alpha").getAttribute("aria-current")).toBe("true");
  });

  it("sortNotes keeps a note with no edit at its written time under Last edited", () => {
    const q = new URLSearchParams("sort=edited&pinfirst=0");
    expect(sortNotes(NOTES, q, false).map((n) => n.id)).toEqual([N3, N5, N4, N2, N1]);
  });
});

describe("delete is soft", () => {
  it("Delete moves the note to Deleted with an Undo toast that restores it", async () => {
    const srv = server();
    open("/notes");
    await screen.findByTestId("note-" + N1);
    fireEvent.click(within(card(N1)).getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(writes(srv)).toEqual([{ method: "DELETE", path: "/api/notes/" + N1, body: undefined }]));
    await waitFor(() => expect(cardIds()).not.toContain(N1));
    const toast = await screen.findByText(DELETED_LINE);
    expect(DELETED_LINE).toBe("Deleted notes are kept: open Deleted to restore one.");
    fireEvent.click(within(toast.closest("[role=status]") as HTMLElement).getByRole("button", { name: "Undo" }));
    await waitFor(() => expect(writes(srv).at(-1)).toEqual({ method: "POST", path: "/api/notes/" + N1 + "/restore", body: {} }));
    await waitFor(() => expect(cardIds()).toContain(N1));
  });

  it("Forward to a note deleted in this tab while its editor was open brings no editor back (DASH-D1-029 F5)", async () => {
    const srv = server();
    open("/notes");
    await screen.findByTestId("note-" + N1);
    fireEvent.click(within(card(N1)).getByRole("button", { name: "Edit" }));
    await waitFor(() => expect(query().get("id")).toBe(N1));
    fireEvent.click(within(card(N1)).getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(writes(srv)).toEqual([{ method: "DELETE", path: "/api/notes/" + N1, body: undefined }]));
    await waitFor(() => expect(query().get("id")).toBeNull());
    await waitFor(() => expect(cardIds()).not.toContain(N1));
    await act(async () => { window.history.forward(); });
    await waitFor(() => expect(query().get("id")).toBe(N1));
    expect(screen.queryByTestId("editor-held")).toBeNull();
    expect(cardIds()).not.toContain(N1);
  });

  it("the Deleted view lists them by date deleted with its own sort, and Restore brings one back", async () => {
    const gone = [
      note("n20261001T100000-00000a", { text: "deleted first", deleted: "2026-10-02T10:00:00.000Z" }),
      note("n20261003T100000-00000b", { text: "deleted second", deleted: "2026-10-09T10:00:00.000Z", project: "beta" }),
    ];
    const srv = server(NOTES, gone);
    open("/notes");
    await screen.findByTestId("note-" + N1);
    fireEvent.click(screen.getByRole("tab", { name: "Deleted" }));
    expect(query().get("view")).toBe("deleted");
    await screen.findByTestId("note-n20261001T100000-00000a");
    expect(srv.calls.some((c) => c.path === "/api/notes?deleted=1")).toBe(true);
    expect(screen.queryByTestId("composer")).toBeNull();
    expect(cardIds()).toEqual(["n20261003T100000-00000b", "n20261001T100000-00000a"]);
    const sort = screen.getByLabelText("Sort") as HTMLSelectElement;
    expect(Array.from(sort.options).map((o) => o.textContent)).toEqual(["Date deleted", "Date created", "Last edited"]);
    expect(within(card("n20261003T100000-00000b")).getByTestId("note-deleted").textContent).toBe("deleted " + localTime("2026-10-09T10:00:00.000Z"));
    expect(screen.getByTestId("topbar-line").textContent).toBe('READY. LOAD "Notes/Deleted",8,1');
    fireEvent.click(screen.getByTestId("sort-dir"));
    expect(cardIds()).toEqual(["n20261001T100000-00000a", "n20261003T100000-00000b"]);
    fireEvent.click(screen.getByRole("button", { name: "Add Project beta" }));
    expect(cardIds()).toEqual(["n20261003T100000-00000b"]);
    fireEvent.click(within(card("n20261003T100000-00000b")).getByRole("button", { name: "Restore" }));
    await waitFor(() => expect(writes(srv)).toEqual([{ method: "POST", path: "/api/notes/n20261003T100000-00000b/restore", body: {} }]));
    await waitFor(() => expect(cardIds()).toEqual([]));
    expect(await screen.findByText("Note restored")).toBeTruthy();
  });
});

describe("Save to memory", () => {
  it("the dialog offers the brain's types and an importance, shows the scope, and sends it; the note is then promoted", async () => {
    const srv = server();
    open("/notes");
    await screen.findByTestId("note-" + N1);
    fireEvent.click(within(card(N1)).getByRole("button", { name: "Save to memory" }));
    const dialog = screen.getByRole("dialog", { name: "Save note to memory" });
    const type = within(dialog).getByLabelText("Type") as HTMLSelectElement;
    expect(Array.from(type.options).map((o) => o.value)).toEqual(["fact", "preference", "event", "insight", "task", "relationship", "decision"]);
    const importance = within(dialog).getByLabelText("Importance") as HTMLSelectElement;
    expect(importance.value).toBe("5");
    expect(Array.from(importance.options).map((o) => o.value)).toEqual(["1", "2", "3", "4", "5", "6", "7", "8", "9", "10"]);
    // the scope: the note's project (the default) or you, the two the server takes
    const scope = within(dialog).getByLabelText("Scope") as HTMLSelectElement;
    expect([scope.value, Array.from(scope.options).map((o) => o.value)]).toEqual(["alpha", ["alpha", "you"]]);
    // the brain's tag bug (SIMP-D1-104) is said in small print: it tags with its own branch's project
    expect(within(dialog).getByTestId("memory-tag-note").textContent).toBe(brainTagLine("beta"));
    expect(brainTagLine("beta")).toBe("The brain also tags it project:beta, its own branch's project, not the note's (SIMP-D1-104).");
    fireEvent.change(type, { target: { value: "decision" } });
    fireEvent.change(importance, { target: { value: "8" } });
    // Cancel sends nothing
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(writes(srv)).toEqual([]);
    fireEvent.click(within(card(N1)).getByRole("button", { name: "Save to memory" }));
    const again = screen.getByRole("dialog");
    expect((within(again).getByLabelText("Type") as HTMLSelectElement).value).toBe("fact");   // a fresh dialog
    fireEvent.change(within(again).getByLabelText("Type"), { target: { value: "decision" } });
    fireEvent.change(within(again).getByLabelText("Importance"), { target: { value: "8" } });
    fireEvent.click(within(again).getByRole("button", { name: "Save to memory" }));
    await waitFor(() => expect(writes(srv)).toEqual([{ method: "POST", path: "/api/notes/" + N1 + "/memory", body: { type: "decision", importance: 8, scope: "alpha" } }]));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(await screen.findByText("Saved to memory as ALPH-M-T9-500")).toBeTruthy();
    await waitFor(() => expect(within(card(N1)).getByTestId("promoted-badge").textContent).toBe("→ memory ALPH-M-T9-500"));
  });

  it("a simplex_mind note's scope is simplex_mind (SIMP-D1-180: no global)", async () => {
    const srv = server([note("n20261016T100000-000009", { project: "simplex_mind", text: "brain only" })]);
    open("/notes");
    await screen.findByTestId("note-n20261016T100000-000009");
    fireEvent.click(screen.getByRole("button", { name: "Save to memory" }));
    expect((within(screen.getByRole("dialog")).getByLabelText("Scope") as HTMLSelectElement).value).toBe("simplex_mind");
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Save to memory" }));
    await waitFor(() => expect(writes(srv).at(-1)?.body).toEqual({ type: "fact", importance: 5, scope: "simplex_mind" }));
  });

  it("the scope can be you, the user's own rules: it is sent, and a fresh dialog starts at the note's project again", async () => {
    const srv = server([note("n20261016T100000-00000a", { project: "beta", text: "a rule about how the user works" })]);
    open("/notes");
    await screen.findByTestId("note-n20261016T100000-00000a");
    fireEvent.click(screen.getByRole("button", { name: "Save to memory" }));
    fireEvent.change(within(screen.getByRole("dialog")).getByLabelText("Scope"), { target: { value: "you" } });
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Cancel" }));
    fireEvent.click(screen.getByRole("button", { name: "Save to memory" }));
    expect((within(screen.getByRole("dialog")).getByLabelText("Scope") as HTMLSelectElement).value).toBe("beta");
    fireEvent.change(within(screen.getByRole("dialog")).getByLabelText("Scope"), { target: { value: "you" } });
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Save to memory" }));
    await waitFor(() => expect(writes(srv).at(-1)?.body).toEqual({ type: "fact", importance: 5, scope: "you" }));
  });

  it("a memory a note was promoted to is named by its text id, or the whole number of one promoted before them", () => {
    expect(promotedLabel({ kind: "memory", id: "SIMP-M-D1-012" })).toBe("memory SIMP-M-D1-012");
    expect(promotedHref({ kind: "memory", id: "SIMP-M-D1-012" })).toBe("/memory?id=SIMP-M-D1-012");
    expect(promotedLabel({ kind: "memory", id: 471 })).toBe("memory 471");
    expect(promotedHref({ kind: "memory", id: 471 })).toBe("/memory?id=471");
  });

  it("a note of the project the brain's branch is on gets the tag it should: no small print then", async () => {
    server([note("n20261016T100000-000008", { project: "beta", text: "beta only" })]);
    open("/notes");
    await screen.findByTestId("note-n20261016T100000-000008");
    await waitFor(() => expect(screen.getByTestId("notes-project-alpha")).toBeTruthy());   // alpha comes only from /api/projects: the active project is known
    fireEvent.click(screen.getByRole("button", { name: "Save to memory" }));
    expect((within(screen.getByRole("dialog")).getByLabelText("Scope") as HTMLSelectElement).value).toBe("beta");
    expect(within(screen.getByRole("dialog")).queryByTestId("memory-tag-note")).toBeNull();
  });

  it("a near-duplicate refusal stays in the dialog with the memories it names, each a link", async () => {
    const srv = server();
    srv.memory = () => json({ error: "Refused: near-duplicate of ALPH-M-T9-077 (90% of this entry's words are already in it, scope alpha)", ids: ["ALPH-M-T9-077"] }, 409);
    open("/notes");
    await screen.findByTestId("note-" + N1);
    fireEvent.click(within(card(N1)).getByRole("button", { name: "Save to memory" }));
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Save to memory" }));
    const refusal = await screen.findByTestId("memory-refusal");
    expect(refusal.textContent).toContain("Refused: near-duplicate of ALPH-M-T9-077");
    const link = within(refusal).getByRole("link", { name: "Open memory ALPH-M-T9-077" });
    expect(link.getAttribute("href")).toBe("/memory?id=ALPH-M-T9-077");
    expect(screen.getByRole("dialog")).toBeTruthy();
    expect(within(card(N1)).queryByTestId("promoted-badge")).toBeNull();
  });
});

describe("Make issue", () => {
  it("opens the Issues new form prefilled from the note; its first save promotes the note to the ticket", async () => {
    const srv = server();
    window.localStorage.setItem(DRAFT_KEY, JSON.stringify({ project: "beta", title: "older draft" }));
    open("/notes");
    await screen.findByTestId("note-" + N1);
    fireEvent.click(within(card(N1)).getByRole("button", { name: "Make issue" }));
    // the older unsaved draft is not replaced without asking
    const ask = screen.getByRole("dialog", { name: "Replace the unsaved new issue?" });
    expect(within(ask).getByTestId("replace-draft-line").textContent).toBe(REPLACE_DRAFT_LINE);
    fireEvent.click(within(ask).getByRole("button", { name: "Replace the draft" }));
    expect(window.location.pathname).toBe("/review/issues");
    expect(query().get("id")).toBe("new");
    expect(query().get("from_note")).toBe(N1);
    const editor = await screen.findByTestId("issue-editor");
    expect((within(editor).getByLabelText("Title") as HTMLInputElement).value).toBe("Countdown clips at 1280px.");
    expect((within(editor).getByLabelText("Actual") as HTMLTextAreaElement).value).toBe("Countdown clips at 1280px.\nSeen on the pass panel.");
    expect((within(editor).getByLabelText("Project") as HTMLSelectElement).value).toBe("alpha");
    expect(writes(srv)).toEqual([]);
    fireEvent.click(within(editor).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(writes(srv).map((c) => c.method + " " + c.path)).toEqual(["POST /api/issues", "PATCH /api/notes/" + N1]));
    expect(writes(srv)[1]?.body).toEqual({ promoted: { kind: "issue", id: "ALPH-T9-050" } });
    await waitFor(() => expect(query().get("id")).toBe("ALPH-T9-050"));
    expect(query().get("from_note")).toBeNull();
    expect(srv.live.find((n) => n.id === N1)?.promoted).toEqual({ kind: "issue", id: "ALPH-T9-050" });
  });

  it("Cancel in the ask keeps the unsaved draft and stays on Notes; with no unsaved draft nothing is asked", async () => {
    server();
    const older = JSON.stringify({ ...emptyDraft("beta"), actual: "half written" });
    window.localStorage.setItem(DRAFT_KEY, older);
    open("/notes");
    await screen.findByTestId("note-" + N1);
    fireEvent.click(within(card(N1)).getByRole("button", { name: "Make issue" }));
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(window.location.pathname).toBe("/notes");
    expect(window.localStorage.getItem(DRAFT_KEY)).toBe(older);
    // a draft holding only a project is nothing to lose
    window.localStorage.setItem(DRAFT_KEY, JSON.stringify(emptyDraft("beta")));
    fireEvent.click(within(card(N1)).getByRole("button", { name: "Make issue" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(window.location.pathname + window.location.search).toBe("/review/issues?id=new&from_note=" + N1);
    expect(JSON.parse(window.localStorage.getItem(DRAFT_KEY) ?? "{}")).toMatchObject({ project: "alpha", title: "Countdown clips at 1280px." });
  });

  it("draftHasContent: anything written or chosen past the project counts", () => {
    expect(draftHasContent(null)).toBe(false);
    expect(draftHasContent(emptyDraft("alpha"))).toBe(false);
    for (const over of [{ title: "t" }, { area: "a" }, { expected: "e" }, { actual: "x" }, { repro: ["s"] }, { docs: ["d.md"] }, { capture: "c0123456789ab" }, { severity: "major" as const }]) {
      expect(draftHasContent({ ...emptyDraft("alpha"), ...over })).toBe(true);
    }
  });

  it("a new form a note opened, closed unsaved, takes its from_note key with it", async () => {
    server();
    open("/review/issues?id=new&from_note=" + N1);
    const editor = await screen.findByTestId("issue-editor");
    fireEvent.click(within(editor).getByRole("button", { name: "Close" }));
    await waitFor(() => expect(query().get("id")).toBeNull());
    await waitFor(() => expect(query().get("from_note")).toBeNull());
  });

  it("noteDraft takes the first non-blank line, at most 80 characters, and the whole text as Actual", () => {
    const d = noteDraft({ project: "alpha", text: "\n   \n  " + "w".repeat(90) + "\nmore" });
    expect(d.title).toBe("w".repeat(NOTE_TITLE_MAX));
    expect(d.actual).toBe("\n   \n  " + "w".repeat(90) + "\nmore");
    expect(d.project).toBe("alpha");
    expect(promotedHref({ kind: "issue", id: "A B" })).toBe("/review/issues?id=A%20B");
  });

  it("noteDraft counts the title's 80 in characters and never cuts an emoji in half", () => {
    const d = noteDraft({ project: "alpha", text: "x".repeat(79) + "😀😀 tail" });
    expect(d.title).toBe("x".repeat(79) + "😀");
    expect(/[\uD800-\uDBFF](?![\uDC00-\uDFFF])/.test(d.title)).toBe(false);   // no half of a pair left
  });
});
