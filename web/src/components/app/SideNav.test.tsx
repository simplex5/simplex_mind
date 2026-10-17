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
