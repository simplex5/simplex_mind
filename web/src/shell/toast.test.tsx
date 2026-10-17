import { describe, expect, it } from "vitest";
import { act, render, screen } from "@testing-library/react";
import { TOAST_LEFT_PX, TOAST_MAX_WIDTH, ToastProvider, useToast, type ShowToast } from "./toast";

describe("the toast stack (DASH-D1-039)", () => {
  it("is at most 480px wide, or the window less its left offset and 16px, and wraps a long message anywhere", () => {
    expect(TOAST_LEFT_PX).toBe(264);
    expect(TOAST_MAX_WIDTH).toBe("min(480px, calc(100vw - 280px))");   // 280 = the 264px offset + 16px
    let show: ShowToast | null = null;
    function Grab() { show = useToast(); return null; }
    render(<ToastProvider><Grab /></ToastProvider>);
    const long = "cannot read /home/u/projects/a/very/long/path/without/any/spaces/" + "x".repeat(300) + ".md";
    act(() => { show?.(long, "danger"); });
    const stack = screen.getByTestId("toasts");
    expect(stack.textContent).toContain(long);
    expect(stack.style.overflowWrap).toBe("anywhere");
    expect(stack.style.left).toBe("264px");
    // the whole rendered value, as jsdom serialises it: the same sum, its terms reordered
    expect(stack.style.maxWidth).toBe("min(480px, -280px + 100vw)");
  });
});
