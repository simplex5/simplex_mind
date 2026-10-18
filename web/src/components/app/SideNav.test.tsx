import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { SideNav } from "./SideNav";

const sections = [
  { items: [{ value: "/overview", label: "Overview" }] },
  { title: "Workspace", items: [{ value: "/board", label: "Board" }, { value: "/memory", label: "Memory", count: 12 }] },
];

describe("SideNav", () => {
  it("marks only the item whose value is active", () => {
    render(<SideNav sections={sections} value="/board" />);
    expect(screen.getByRole("button", { name: "Board" }).className).toContain("spx-sidenav__item--active");
    expect(screen.getByRole("button", { name: "Overview" }).className).not.toContain("spx-sidenav__item--active");
    expect(screen.getByRole("button", { name: /Memory/ }).className).not.toContain("spx-sidenav__item--active");
  });

  it("reports the clicked item's value", () => {
    const onChange = vi.fn();
    render(<SideNav sections={sections} value="/overview" onChange={onChange} />);
    fireEvent.click(screen.getByRole("button", { name: /Memory/ }));
    expect(onChange).toHaveBeenCalledWith("/memory");
  });
});

describe("SideNav: the collapse toggle (DASH-D1-054)", () => {
  it("draws no toggle when the caller does not handle it", () => {
    render(<SideNav sections={sections} />);
    expect(screen.queryByRole("button", { name: /the menu$/ })).toBeNull();
  });

  it("is labelled for its action, says whether the menu is open, and asks for the other state", () => {
    const onCollapsedChange = vi.fn();
    const { rerender } = render(<SideNav sections={sections} onCollapsedChange={onCollapsedChange} />);
    const hide = screen.getByRole("button", { name: "Hide the menu" });
    expect([hide.getAttribute("title"), hide.getAttribute("aria-expanded")]).toEqual(["Hide the menu", "true"]);
    expect(screen.getByRole("navigation").className).not.toContain("spx-sidenav--collapsed");
    fireEvent.click(hide);
    expect(onCollapsedChange).toHaveBeenLastCalledWith(true);

    rerender(<SideNav sections={sections} collapsed onCollapsedChange={onCollapsedChange} />);
    const show = screen.getByRole("button", { name: "Show the menu" });
    expect(show).toBe(hide);   // the same element, so keyboard focus stays on it across the toggle
    expect([show.getAttribute("title"), show.getAttribute("aria-expanded")]).toEqual(["Show the menu", "false"]);
    expect(screen.getByRole("navigation").className).toContain("spx-sidenav--collapsed");
    fireEvent.click(show);
    expect(onCollapsedChange).toHaveBeenLastCalledWith(false);
  });

  it("names the panel it shows and hides with aria-controls: the body holding the items, an id of its own per nav", () => {
    const { container } = render(<><SideNav sections={sections} onCollapsedChange={vi.fn()} /><SideNav sections={sections} onCollapsedChange={vi.fn()} /></>);
    const toggles = screen.getAllByRole("button", { name: "Hide the menu" });
    const ids = toggles.map((t) => t.getAttribute("aria-controls"));
    expect(ids[0]).toBeTruthy();
    expect(ids[0]).not.toBe(ids[1]);
    toggles.forEach((t, i) => {
      const body = document.getElementById(t.getAttribute("aria-controls") ?? "") as HTMLElement;
      expect(body.className).toBe("spx-sidenav__body");
      expect(body.closest("nav")).toBe(container.querySelectorAll("nav")[i]);
      expect(body.querySelectorAll(".spx-sidenav__item").length).toBeGreaterThan(0);
    });
  });

  it("is reachable and pressable from the keyboard: a focusable native button", () => {
    // jsdom does not turn Enter or Space into a click; the browser does for a native <button>
    // (proven with a real keypress in the piece's Playwright check), so this pins the element kind.
    render(<SideNav sections={sections} onCollapsedChange={() => undefined} />);
    const hide = screen.getByRole("button", { name: "Hide the menu" });
    expect([hide.tagName, hide.getAttribute("type"), hide.tabIndex]).toEqual(["BUTTON", "button", 0]);
    hide.focus();
    expect(document.activeElement).toBe(hide);
  });
});
