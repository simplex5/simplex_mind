import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { TopBar } from "./TopBar";

describe("TopBar", () => {
  it("renders READY. LOAD with the crumbs after the root, joined by /", () => {
    render(<TopBar crumbs={["simplex_mind", "Checklists", "simplex_mind", "04-statusline"]} />);
    expect(screen.getByTestId("topbar-line").textContent).toBe('READY. LOAD "Checklists/simplex_mind/04-statusline",8,1');
  });

  it("draws the separators in lavender and renders the actions slot", () => {
    render(<TopBar crumbs={["simplex_mind", "Board", "DASH"]} actions={<button>New entry</button>} />);
    const line = screen.getByTestId("topbar-line");
    const separators = Array.from(line.querySelectorAll("span")).filter((s) => s.textContent === "/");
    expect(separators).toHaveLength(1);
    expect(separators[0]?.style.color).toBe("var(--lavender)");
    expect(screen.getByRole("button", { name: "New entry" })).toBeTruthy();
  });
});
