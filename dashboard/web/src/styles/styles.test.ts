// The stylesheet rules jsdom cannot show (it applies no stylesheet): checked as text.
import { describe, expect, it } from "vitest";
import styles from "./styles.css?raw";
import focus from "./focus.css?raw";
import scrollbar from "./scrollbar.css?raw";
import select from "../components/forms/Select.css?raw";
import input from "../components/forms/Input.css?raw";
import tabs from "../components/navigation/Tabs.css?raw";
import sidenav from "../components/app/SideNav.css?raw";

/** The declarations of the rule whose selector is exactly `selector`, as a map. */
function rule(css: string, selector: string): Record<string, string> | null {
  const bare = css.replace(/\/\*[\s\S]*?\*\//g, "");
  for (const m of bare.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
    if ((m[1] ?? "").trim() !== selector) continue;
    return Object.fromEntries((m[2] ?? "").split(";").map((d) => d.split(":")).filter((p) => p.length >= 2).map(([k, ...v]) => [(k ?? "").trim(), v.join(":").trim()]));
  }
  return null;
}

describe("keyboard focus ring (DASH-D1-041)", () => {
  it("is global, on :focus-visible only, 2px phosphor offset 2px, and beats an inline all: unset", () => {
    expect(styles).toMatch(/@import "focus\.css";/);
    expect(rule(focus, ":focus-visible")).toEqual({ outline: "2px solid var(--focus-ring)!important", "outline-offset": "2px!important" });
    expect(focus.replace(/\/\*[\s\S]*?\*\//g, "")).not.toMatch(/:focus[^-]|:focus$/m);   // never plain :focus (a mouse click)
  });

  it("draws Select and Input on their box for a keyboard focus only, not the field's own box nor any click", () => {
    for (const [css, box, el] of [[select, ".spx-select", "select"], [input, ".spx-input", "input"]] as const) {
      expect(rule(css, `${box}:has(${el}:focus-visible)`)).toEqual({ outline: "2px solid var(--focus-ring)", "outline-offset": "2px" });
      expect(rule(css, `${box} ${el}:focus-visible`)).toEqual({ outline: "none!important" });
      expect(rule(css, `${box}:focus-within`)).toEqual({ "border-color": "var(--phosphor)" });
    }
  });

  it("has an inset variant for a full-width row inside a scrolling list, which beats the global offset", () => {
    expect(rule(focus, '[data-focus="inset"]:focus-visible')).toEqual({ "outline-offset": "-2px!important" });
    // (0,2,0) with !important against the global rule's (0,1,0) with !important: the variant wins
    const bare = focus.replace(/\/\*[\s\S]*?\*\//g, "");
    expect(bare.indexOf('[data-focus="inset"]:focus-visible')).toBeGreaterThan(bare.indexOf(":focus-visible{"));
  });

  it("keeps the hand-off's inset ring on Tabs and SideNav items, whose outer ring would be clipped", () => {
    expect(rule(tabs, ".spx-tab:focus-visible")).toEqual({ outline: "2px solid var(--focus-ring)!important", "outline-offset": "-2px!important" });
    expect(rule(sidenav, ".spx-sidenav__item:focus-visible")).toEqual({ outline: "2px solid var(--focus-ring)!important", "outline-offset": "-2px!important" });
  });
});

describe("the Select's text and width (DASH-D1-040)", () => {
  it("centres its text as the Input does: a line as tall as its box, in both sizes", () => {
    expect(rule(select, ".spx-select")?.height).toBe("36px");
    expect(rule(select, ".spx-select select")?.["line-height"]).toBe("36px");
    expect(rule(select, ".spx-select select")?.height).toBe("100%");
    expect(rule(select, ".spx-select--compact")?.height).toBe("28px");
    expect(rule(select, ".spx-select--compact select")?.["line-height"]).toBe("28px");
    expect(rule(input, ".spx-input")?.height).toBe("36px");
    expect(rule(input, ".spx-input")?.["align-items"]).toBe("center");
  });

  it("can shrink below its longest option, its shown value cut with an ellipsis", () => {
    const sel = rule(select, ".spx-select select");
    expect(sel?.width).toBe("100%");                 // a percentage width lets a form control's min-content shrink to 0
    expect(sel?.["min-width"]).toBe("0");
    expect(sel?.["text-overflow"]).toBe("ellipsis");
    expect(sel?.overflow).toBe("hidden");
    expect(rule(select, ".spx-select")?.["min-width"]).toBe("0");
    expect(rule(input, ".spx-field")?.["min-width"]).toBe("0");
  });
});

describe("the collapsible SideNav (DASH-D1-054)", () => {
  it("slides to a 40px rail over a --dur-* transition, its panel kept full width and clipped from the left", () => {
    const nav = rule(sidenav, ".spx-sidenav");
    expect([nav?.width, nav?.overflow, nav?.["justify-content"], nav?.transition]).toEqual(["232px", "hidden", "flex-end", "width var(--dur-base) var(--ease-out)"]);
    expect(rule(sidenav, ".spx-sidenav--collapsed")).toEqual({ width: "40px" });
    expect(rule(sidenav, ".spx-sidenav__panel")?.width).toBe("230px");   // 232 less the 2px border
    expect(rule(sidenav, ".spx-sidenav__toggle")?.width).toBe("38px");   // the rail less the 2px border
  });

  it("hides everything but the toggle once collapsed (out of the Tab order too), after the slide", () => {
    const hidden = [".spx-sidenav__mark", ".spx-sidenav__name", ".spx-sidenav__body", ".spx-sidenav__foot"].map((c) => ".spx-sidenav--collapsed " + c).join(",");
    expect(rule(sidenav, hidden)).toEqual({ visibility: "hidden", transition: "visibility 0s var(--dur-base)" });
  });

  it("draws the toggle's keyboard ring inset, as on the items, since the nav clips an outer one", () => {
    expect(rule(sidenav, ".spx-sidenav__toggle:focus-visible")).toEqual({ outline: "2px solid var(--focus-ring)!important", "outline-offset": "-2px!important" });
  });
});

describe("themed scrollbars (DASH-D1-055)", () => {
  const bare = scrollbar.replace(/\/\*[\s\S]*?\*\//g, "");

  it("is imported globally after the tokens", () => {
    expect(styles).toMatch(/@import "tokens\/colors\.css";[\s\S]*@import "scrollbar\.css";/);
  });

  it("styles Chrome's scrollbar parts from tokens: purple thumb, phosphor under the pointer, page-surface track", () => {
    expect(rule(scrollbar, "::-webkit-scrollbar")).toEqual({ width: "10px", height: "10px", background: "var(--surface-page)" });
    expect(rule(scrollbar, "::-webkit-scrollbar-track")).toEqual({ background: "var(--surface-page)" });
    expect(rule(scrollbar, "::-webkit-scrollbar-thumb")).toEqual({ background: "var(--border-default)" });
    expect(rule(scrollbar, "::-webkit-scrollbar-thumb:hover")).toEqual({ background: "var(--phosphor)" });
    expect(rule(scrollbar, "::-webkit-scrollbar-corner")).toEqual({ background: "var(--surface-page)" });
  });

  it("gives the standard properties only where those parts do not exist, since Chrome drops the parts when they are set", () => {
    expect(bare).toMatch(/@supports not selector\(::-webkit-scrollbar\)\{\s*\*\{[^{}]*\}\s*\}/);
    expect(rule(scrollbar, "*")).toEqual({ "scrollbar-width": "thin", "scrollbar-color": "var(--border-default) var(--surface-page)" });
  });

  it("is square, and names no colour of its own", () => {
    expect(bare).not.toMatch(/radius/);
    expect(bare).not.toMatch(/#[0-9a-f]{3,8}\b|rgba?\(|hsla?\(/i);
    const colours = Array.from(bare.matchAll(/(background|scrollbar-color)\s*:\s*([^;}]+)/g), (m) => (m[2] ?? "").trim());
    expect(colours).toHaveLength(6);   // the five parts and scrollbar-color: nothing passes for want of rules
    for (const c of colours) expect(c).toMatch(/^var\(--[\w-]+\)( var\(--[\w-]+\))?$/);
  });
});
