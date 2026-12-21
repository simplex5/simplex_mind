import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { Dialog } from "./Dialog";

describe("Dialog", () => {
  it("keeps the stylesheet's width by default, and takes an optional width (R-D28)", () => {
    const { rerender } = render(<Dialog open title="T">body</Dialog>);
    expect(screen.getByRole("dialog").getAttribute("style")).toBeNull();
    rerender(<Dialog open title="T" width="min(640px, 94vw)">body</Dialog>);
    expect(screen.getByRole("dialog").style.width).toBe("min(640px, 94vw)");
  });
});
