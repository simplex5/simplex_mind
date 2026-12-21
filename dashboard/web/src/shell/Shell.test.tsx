import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { OverviewProvider } from "./overview";
import { NAV_COLLAPSED_KEY, Shell } from "./Shell";

function jsonResponse(body: unknown): Response {
  return new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
}

const toggle = () => screen.getByRole("button", { name: /the menu$/ });

describe("Shell: the collapsible SideNav (DASH-D1-054)", () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.stubGlobal("fetch", vi.fn(async (path: string) =>
      jsonResponse(path === "/api/health" ? { ok: true, version: "0.1.0", brain_root: "/tmp/brain", brain_found: true } : [])));
  });
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    window.localStorage.clear();
  });

  it("starts expanded, and the toggle collapses and expands it, saving each choice", () => {
    render(<OverviewProvider><Shell active="/overview"><p>screen</p></Shell></OverviewProvider>);
    const nav = screen.getByRole("navigation");
    expect(toggle().getAttribute("aria-expanded")).toBe("true");
    expect(nav.className).not.toContain("spx-sidenav--collapsed");

    fireEvent.click(toggle());
    expect(toggle().getAttribute("aria-expanded")).toBe("false");
    expect(toggle().getAttribute("aria-label")).toBe("Show the menu");
    expect(nav.className).toContain("spx-sidenav--collapsed");
    expect(window.localStorage.getItem(NAV_COLLAPSED_KEY)).toBe("1");
    expect(screen.getByText("screen")).toBeTruthy();   // the screen column stays

    fireEvent.click(toggle());
    expect(toggle().getAttribute("aria-expanded")).toBe("true");
    expect(nav.className).not.toContain("spx-sidenav--collapsed");
    expect(window.localStorage.getItem(NAV_COLLAPSED_KEY)).toBe("0");
  });

  it("reads the saved choice on mount", () => {
    window.localStorage.setItem(NAV_COLLAPSED_KEY, "1");
    render(<OverviewProvider><Shell active="/overview" /></OverviewProvider>);
    expect(toggle().getAttribute("aria-expanded")).toBe("false");
    expect(screen.getByRole("navigation").className).toContain("spx-sidenav--collapsed");
  });

  it("renders expanded when storage throws, and the toggle still works", () => {
    window.localStorage.setItem(NAV_COLLAPSED_KEY, "1");   // would collapse it, were it readable
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => { throw new DOMException("blocked", "SecurityError"); });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new DOMException("blocked", "SecurityError"); });
    render(<OverviewProvider><Shell active="/overview" /></OverviewProvider>);
    expect(toggle().getAttribute("aria-expanded")).toBe("true");
    fireEvent.click(toggle());
    expect(toggle().getAttribute("aria-expanded")).toBe("false");
  });
});
