import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, render, screen } from "@testing-library/react";
import { App } from "./App";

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

  it("redirects / to /overview and renders the Overview placeholder", async () => {
    window.history.replaceState(null, "", "/");
    render(<App />);
    expect(await screen.findByText("OVERVIEW · NOT LOADED YET · DASH-D1-005")).toBeTruthy();
    expect(window.location.pathname).toBe("/overview");
    expect(screen.getByRole("button", { name: "Overview" }).className).toContain("spx-sidenav__item--active");
    expect(await screen.findByText("Server linked")).toBeTruthy();
  });

  it("shows Not linked, not Server offline, when health answers 401", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ error: "not linked: open the URL the server printed at start" }), { status: 401 })));
    window.history.replaceState(null, "", "/overview");
    render(<App />);
    expect(await screen.findByText("Not linked · open the URL the server printed")).toBeTruthy();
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

  it("lights Checklists for a checklist path and shows its segments in the top bar", async () => {
    window.history.replaceState(null, "", "/checklists/simplex_mind/04-statusline");
    render(<App />);
    expect(await screen.findByText("CHECKLISTS · NOT LOADED YET · DASH-D1-004")).toBeTruthy();
    expect(screen.getByTestId("topbar-line").textContent).toBe('READY. LOAD "Checklists/simplex_mind/04-statusline",8,1');
    expect(screen.getByRole("button", { name: "Checklists" }).className).toContain("spx-sidenav__item--active");
  });

  it("follows a nav click to the new URL", async () => {
    window.history.replaceState(null, "", "/overview");
    render(<App />);
    await act(async () => {
      screen.getByRole("button", { name: "Board" }).click();
    });
    expect(window.location.pathname).toBe("/board");
    expect(screen.getByText("BOARD · NOT LOADED YET · DASH-D1-005")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Board" }).className).toContain("spx-sidenav__item--active");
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
    expect(await screen.findByText("alpha")).toBeTruthy();
    expect(screen.getAllByTestId("project-branch").map((n) => n.textContent)).toEqual(["master", "alpha-branch"]);
  });
});
