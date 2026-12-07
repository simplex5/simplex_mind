import * as React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, render, screen, within } from "@testing-library/react";
import { App } from "../App";
import { page, SCREEN_LOAD_FAILED, ScreenBoundary, ScreenLoadError } from "./ScreenBoundary";

// The Rounds chunk "is gone": importing its module fails, as a chunk file removed by a rebuild does
// while a tab is open (ruling R-D48). Vitest wraps the factory's error, so the rejection the screen
// sees names the mock, not this message; lazyScreen turns any rejection into a ScreenLoadError.
vi.mock("../rounds/RoundsScreen", () => {
  throw new Error("Failed to fetch dynamically imported module: /assets/RoundsScreen-old.js");
});

/**
 * Keep the errors these tests throw on purpose out of the output: React reports a caught render error
 * on console.error and, in development, as a window error event, which jsdom prints unless cancelled.
 */
function expectErrors(): () => void {
  const logged = vi.spyOn(console, "error").mockImplementation(() => {});
  const cancel = (e: Event) => e.preventDefault();
  window.addEventListener("error", cancel);
  return () => {
    window.removeEventListener("error", cancel);
    logged.mockRestore();
  };
}

function jsonResponse(body: unknown): Response {
  return new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
}

describe("a screen whose chunk does not load (R-D48)", () => {
  let restore: () => void = () => {};
  beforeEach(() => {
    restore = expectErrors();
    vi.stubGlobal("fetch", vi.fn(async (path: string) =>
      jsonResponse(path === "/api/health" ? { ok: true, version: "0.1.0", brain_root: "/tmp/brain", brain_found: true } : [])));
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    restore();
    window.history.replaceState(null, "", "/");
  });

  it("shows the reload note inside the Shell, reloads only when pressed, and the next route renders its screen", async () => {
    const reload = vi.spyOn(page, "reload").mockImplementation(() => {});
    window.history.replaceState(null, "", "/rounds");
    render(<App />);
    const note = await screen.findByTestId("screen-load-failed");
    expect(note.textContent).toContain(SCREEN_LOAD_FAILED);
    expect(screen.queryByTestId("screen-loading")).toBeNull();
    expect(screen.getByRole("button", { name: "Rounds" }).className).toContain("spx-sidenav__item--active");
    expect(reload).not.toHaveBeenCalled();
    act(() => { within(note).getByRole("button", { name: "Reload" }).click(); });
    expect(reload).toHaveBeenCalledTimes(1);
    await act(async () => {
      screen.getByRole("button", { name: "Board" }).click();
    });
    expect(await screen.findByText(/ · drag cards between columns$/)).toBeTruthy();
    expect(screen.queryByTestId("screen-load-failed")).toBeNull();
  });
});

/** Records the error ScreenBoundary threw on, as a boundary above it would. */
class Outer extends React.Component<{ children?: React.ReactNode; onError: (e: unknown) => void }, { failed: boolean }> {
  override state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  override componentDidCatch(error: unknown) {
    this.props.onError(error);
  }
  override render() {
    return this.state.failed ? <p data-testid="outer-caught">caught outside</p> : this.props.children;
  }
}

function Boom({ error }: { error: Error }): React.ReactNode {
  throw error;
}

describe("ScreenBoundary", () => {
  let restore: () => void = () => {};
  beforeEach(() => { restore = expectErrors(); });
  afterEach(() => restore());

  it("throws on an error that is not a failed load, as if it were not there", () => {
    const seen: unknown[] = [];
    const bug = new Error("a screen's own render bug");
    render(<Outer onError={(e) => seen.push(e)}><ScreenBoundary><Boom error={bug} /></ScreenBoundary></Outer>);
    expect(screen.getByTestId("outer-caught")).toBeTruthy();
    expect(screen.queryByTestId("screen-load-failed")).toBeNull();
    expect(seen).toEqual([bug]);
  });

  it("shows the reload note for a ScreenLoadError", () => {
    render(<ScreenBoundary><Boom error={new ScreenLoadError(new TypeError("Failed to fetch"))} /></ScreenBoundary>);
    expect(screen.getByTestId("screen-load-failed").textContent).toContain(SCREEN_LOAD_FAILED);
  });
});
