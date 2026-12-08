import { describe, expect, it } from "vitest";
import { render } from "@testing-library/react";
import { Select } from "./Select";

const shape = (s: HTMLSelectElement) => Array.from(s.children).map((c) => c instanceof HTMLOptGroupElement
  ? [c.label, Array.from(c.children).map((o) => [(o as HTMLOptionElement).value, o.textContent])]
  : [(c as HTMLOptionElement).value, c.textContent, (c as HTMLOptionElement).disabled, (c as HTMLOptionElement).title]);

describe("Select options and option groups (DASH-D1-009)", () => {
  it("draws strings and pairs as before: no optgroup, no title", () => {
    const { container } = render(<Select aria-label="Sort" defaultValue="b" options={["a", { value: "b", label: "Bee" }, { value: "c", label: "Sea", disabled: true }]} />);
    const s = container.querySelector("select") as HTMLSelectElement;
    expect(shape(s)).toEqual([["a", "a", false, ""], ["b", "Bee", false, ""], ["c", "Sea", true, ""]]);
    expect(s.querySelector("optgroup")).toBeNull();
    expect(s.value).toBe("b");
  });

  it("draws a group as an optgroup in its place, with strings or pairs inside, and an option's title", () => {
    const { container } = render(<Select aria-label="Pick" value="y2" onChange={() => undefined} options={[
      { value: "", label: "None" },
      { group: "alpha", options: [{ value: "x1", label: "X one" }, "x2"] },
      { group: "beta", options: [{ value: "y2", label: "Y two" }] },
      { value: "__last", label: "Last", disabled: true, title: "Why not" },
    ]} />);
    const s = container.querySelector("select") as HTMLSelectElement;
    expect(shape(s)).toEqual([
      ["", "None", false, ""],
      ["alpha", [["x1", "X one"], ["x2", "x2"]]],
      ["beta", [["y2", "Y two"]]],
      ["__last", "Last", true, "Why not"],
    ]);
    expect(s.value).toBe("y2");   // an option inside a group is chosen as any other
  });
});

describe("Select required and error (DASH-D1-059)", () => {
  it("required draws a star after the label, read as (required), and sets aria-required; error replaces the hint", () => {
    const { container } = render(<Select label="Project" required hint="Which database" error="Required: choose a project" options={["", "alpha"]} />);
    const s = container.querySelector("select") as HTMLSelectElement;
    expect(s.getAttribute("aria-required")).toBe("true");
    const mark = container.querySelector("[data-testid='required-mark']") as HTMLElement;
    expect(mark.textContent).toBe("*(required)");
    expect(mark.parentElement?.className).toBe("spx-field__label");
    expect(container.querySelector(".spx-field__hint--error")?.textContent).toBe("Required: choose a project");
    expect(container.textContent).not.toContain("Which database");
    expect(container.querySelector(".spx-select")?.className).toContain("spx-select--error");
  });

  it("without them nothing changes: no star, no aria-required, the hint shows", () => {
    const { container } = render(<Select label="Sort" hint="Newest first" options={["a"]} />);
    expect(container.querySelector("[data-testid='required-mark']")).toBeNull();
    expect((container.querySelector("select") as HTMLSelectElement).hasAttribute("aria-required")).toBe(false);
    expect(container.querySelector(".spx-field__hint")?.textContent).toBe("Newest first");
    expect(container.querySelector(".spx-select")?.className).not.toContain("spx-select--error");
  });
});
