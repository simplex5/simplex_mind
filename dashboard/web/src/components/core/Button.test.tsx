import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { Button, type ButtonProps } from "./Button";

describe("Button", () => {
  const variants: NonNullable<ButtonProps["variant"]>[] = ["primary", "secondary", "ghost", "danger"];

  it.each(variants)("renders the %s variant class", (variant) => {
    render(<Button variant={variant}>Save to memory</Button>);
    const button = screen.getByRole("button", { name: "Save to memory" });
    expect(button.classList.contains("spx-btn")).toBe(true);
    expect(button.classList.contains(`spx-btn--${variant}`)).toBe(true);
    for (const other of variants.filter((v) => v !== variant)) expect(button.classList.contains(`spx-btn--${other}`)).toBe(false);
  });

  it("defaults to primary, md", () => {
    render(<Button>Stop</Button>);
    const button = screen.getByRole("button", { name: "Stop" });
    expect(button.className).toContain("spx-btn--primary");
    expect(button.className).toContain("spx-btn--md");
  });
});
