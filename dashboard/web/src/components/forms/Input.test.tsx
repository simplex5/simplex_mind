import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { Input } from "./Input";

describe("Input required (DASH-D1-059)", () => {
  it("draws a star after the label, read as (required), and sets aria-required", () => {
    render(<Input label="Title" required />);
    const input = screen.getByRole("textbox");
    expect(input.getAttribute("aria-required")).toBe("true");
    const mark = screen.getByTestId("required-mark");
    expect(mark.textContent).toBe("*(required)");
    expect(mark.querySelector("[aria-hidden='true']")?.textContent).toBe("*");
    expect(mark.parentElement?.className).toBe("spx-field__label");
    expect(screen.getByRole("textbox", { name: /^Title\s*\(required\)$/ })).toBe(input);   // the star itself is hidden from a screen reader
  });

  it("without it nothing changes: no star, no aria-required", () => {
    render(<Input label="Area" hint="Optional" />);
    expect(screen.queryByTestId("required-mark")).toBeNull();
    expect(screen.getByRole("textbox").hasAttribute("aria-required")).toBe(false);
    expect(screen.getByText("Optional")).toBeTruthy();
  });
});
