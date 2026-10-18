import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import { App } from "./App";
import { NOT_LINKED } from "./screens/states";

function jsonResponse(body: unknown): Response {
  return new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
}

describe("App routing", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn(async (path: string) =>
      jsonResponse(path === "/api/health" ? { ok: true, version: "0.1.0", brain_root: "/tmp/brain", brain_found: true } : [])));
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    window.history.replaceState(null, "", "/");
  });

  it("redirects / to /overview and renders the Overview screen", async () => {
    window.history.replaceState(null, "", "/");
    render(<App />);
    expect(await screen.findByRole("heading", { name: "Overview" })).toBeTruthy();
    expect(window.location.pathname).toBe("/overview");
    expect(screen.getByRole("button", { name: "Overview" }).className).toContain("spx-sidenav__item--active");
    expect(await screen.findByText("Server linked")).toBeTruthy();
  });

  it("shows Not linked, not Server offline, when health answers 401", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ error: "not linked: open the URL the server printed at start" }), { status: 401 })));
    window.history.replaceState(null, "", "/overview");
    render(<App />);
    const nav = screen.getByRole("navigation");
    expect(await within(nav).findByText(NOT_LINKED)).toBeTruthy();
    // the screen's own read fails the same way and says so in the same words
    expect(within(await screen.findByTestId("error-note")).getByText(NOT_LINKED)).toBeTruthy();
    expect(screen.queryByText("Server offline")).toBeNull();
    expect(screen.queryByText("Server linked")).toBeNull();
  });

  it("shows Server offline when the server cannot be reached", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("Failed to fetch"); }));
    window.history.replaceState(null, "", "/overview");
    render(<App />);
    expect(await screen.findByText("Server offline")).toBeTruthy();
    expect(screen.queryByText("Not linked · open the URL the server printed")).toBeNull();
  });

  it("lights Checklists for a checklist path (project, day, name) and shows its segments in the top bar", async () => {
    const name = "04-2026-10-13_statusline-manual-tests.md";
    vi.stubGlobal("fetch", vi.fn(async (path: string) =>
      jsonResponse(path === "/api/health" ? { ok: true, version: "0.1.0", brain_root: "/tmp/brain", brain_found: true }
        : path === `/api/checklists/simplex_mind/2026-10-13/${name}` ? { project: "simplex_mind", path_rel: "t", pending: true, text: "# Statusline\n", reviewed_text: null }
        : path.endsWith("/marks") ? { marks: null } : [])));
    window.history.replaceState(null, "", `/checklists/simplex_mind/2026-10-13/${name}`);
    render(<App />);
    expect(await screen.findByText("Statusline")).toBeTruthy();
    expect(screen.getByTestId("topbar-line").textContent).toBe(`READY. LOAD "Checklists/simplex_mind/${name}",8,1`);
    expect(screen.getByRole("button", { name: "Checklists" }).className).toContain("spx-sidenav__item--active");
  });

  it("no longer matches the two-segment checklist path P1 had", async () => {
    window.history.replaceState(null, "", "/checklists/simplex_mind/04-statusline");
    render(<App />);
    await waitFor(() => expect(window.location.pathname).toBe("/overview"));
  });

  it("follows a nav click to the new URL", async () => {
    window.history.replaceState(null, "", "/overview");
    render(<App />);
    await act(async () => {
      screen.getByRole("button", { name: "Board" }).click();
    });
    expect(window.location.pathname).toBe("/board");
    expect(await screen.findByText(/ · drag cards between columns$/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Board" }).className).toContain("spx-sidenav__item--active");
  });

  it("shows the loading note inside the Shell until a screen's chunk arrives, then the screen (R-D47)", async () => {
    // Rounds is opened by no other test in this file: its lazy screen has not loaded yet, so the
    // first render suspends (a lazy import resolves on a later tick even when the module is cached).
    vi.stubGlobal("fetch", vi.fn(async (path: string) =>
      jsonResponse(path === "/api/health" ? { ok: true, version: "0.1.0", brain_root: "/tmp/brain", brain_found: true }
        : path === "/api/rounds" ? { rounds: [], tickets: [] } : [])));
    window.history.replaceState(null, "", "/rounds");
    render(<App />);
    expect(screen.getByTestId("screen-loading").textContent).toBe("Loading…");
    expect(screen.getByRole("button", { name: "Rounds" }).className).toContain("spx-sidenav__item--active");
    expect(screen.queryByTestId("pick")).toBeNull();
    expect(await screen.findByTestId("pick")).toBeTruthy();
    expect(screen.queryByTestId("screen-loading")).toBeNull();
  });

  it("lists /api/projects under PROJECTS with each branch on its own line", async () => {
    const projects = [
      { name: "simplex_mind", path: "/b", prefix: "SIMP", branch: "master", active: false, checklists_enabled: true, path_exists: true },
      { name: "alpha", path: "/a", prefix: "ALPH", branch: "alpha-branch", active: true, checklists_enabled: false, path_exists: true },
    ];
    vi.stubGlobal("fetch", vi.fn(async (path: string) =>
      jsonResponse(path === "/api/projects" ? projects : { ok: true, version: "0.1.0", brain_root: "/tmp/brain", brain_found: true })));
    window.history.replaceState(null, "", "/overview");
    render(<App />);
    expect(await within(screen.getByRole("navigation")).findByText("alpha")).toBeTruthy();
    expect(screen.getAllByTestId("project-branch").map((n) => n.textContent)).toEqual(["master", "alpha-branch"]);
  });
});
