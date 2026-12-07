import { afterEach, describe, expect, it } from "vitest";
import { act, render, screen } from "@testing-library/react";
import { navigate } from "../router";
import { parentOf } from "./back";
import { TopBar } from "./TopBar";

afterEach(() => window.history.replaceState(null, "", "/"));

describe("parentOf", () => {
  it("a ticket panel, a memory entry and the checklist runner have a parent with the filters kept", () => {
    expect(parentOf("/board", "?project=alpha&q=recall&priority=critical,high&ticket=SIMP-D1-001")).toBe("/board?project=alpha&q=recall&priority=critical,high");
    expect(parentOf("/memory", "?q=x&type=fact,decision&imp=7-8&id=12")).toBe("/memory?q=x&type=fact,decision&imp=7-8");
    expect(parentOf("/checklists/app_test2/2026-10-16/01-2026-10-16_x-manual-tests.md", "")).toBe("/checklists?project=app_test2");
    expect(parentOf("/checklists/simplex%20x/2026-10-16/a.md", "")).toBe("/checklists?project=simplex+x");
  });

  it("a list screen is no subsection", () => {
    for (const [path, search] of [["/board", "?project=alpha"], ["/memory", "?q=x"], ["/checklists", "?show=all"], ["/overview", ""], ["/review/captures", "?sort=oldest"]]) {
      expect(parentOf(path as string, search as string)).toBeNull();
    }
  });
});

describe("TopBar Back button", () => {
  it("is hidden on a list with no in-app entry behind it, and shown before the READY. LOAD line once there is one", () => {
    window.history.replaceState(null, "", "/board");
    render(<TopBar crumbs={["simplex_mind", "Board"]} />);
    expect(screen.queryByRole("button", { name: "Back" })).toBeNull();
    act(() => navigate("/memory"));
    const button = screen.getByRole("button", { name: "Back" });
    expect(button.nextElementSibling).toBe(screen.getByTestId("topbar-line"));
    expect(button.querySelector("svg")).toBeTruthy();
  });

  it("is shown on a subsection opened by a deep link (no in-app entry behind it)", () => {
    window.history.replaceState(null, "", "/memory?id=4");
    render(<TopBar crumbs={["simplex_mind", "Memory"]} />);
    expect(screen.getByRole("button", { name: "Back" })).toBeTruthy();
  });

  it("a replace keeps the entry's depth; a push adds one", () => {
    window.history.replaceState(null, "", "/board");
    act(() => navigate("/board?ticket=A"));
    expect(window.history.state.depth).toBe(1);
    act(() => navigate("/board?ticket=A&q=x", { replace: true }));
    expect(window.history.state.depth).toBe(1);
    act(() => navigate("/checklists/a/2026-10-16/x.md"));
    expect(window.history.state.depth).toBe(2);
  });
});
