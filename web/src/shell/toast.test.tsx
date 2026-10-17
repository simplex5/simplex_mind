import { afterEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen } from "@testing-library/react";
import { ACTION_TOAST_MS, TOAST_LEFT_PX, TOAST_MAX_WIDTH, TOAST_MS, ToastProvider, useToast, type ShowToast } from "./toast";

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

describe("how long a toast stays (DASH-D1-012 F1)", () => {
  afterEach(() => { vi.useRealTimers(); });

  function stack(): () => ShowToast {
    let show: ShowToast | null = null;
    function Grab() { show = useToast(); return null; }
    render(<ToastProvider><Grab /></ToastProvider>);
    return () => show as unknown as ShowToast;
  }
  const shown = (text: string) => screen.getByTestId("toasts").textContent?.includes(text) ?? false;
  const wait = (ms: number) => act(() => { vi.advanceTimersByTime(ms); });

  it("a plain toast closes after TOAST_MS (3.2 s), hovered or not", () => {
    vi.useFakeTimers();
    const show = stack();
    expect(TOAST_MS).toBe(3200);
    act(() => { show()("Saved", "ok"); });
    fireEvent.mouseEnter(screen.getByText("Saved").closest(".spx-toast") as Element);
    wait(TOAST_MS - 1);
    expect(shown("Saved")).toBe(true);
    wait(1);
    expect(shown("Saved")).toBe(false);
  });

  it("a toast with an action stays about 8 s", () => {
    vi.useFakeTimers();
    const show = stack();
    expect(ACTION_TOAST_MS).toBe(8000);
    act(() => { show()("#4 archived", "ok", { label: "Undo", onAction: () => {} }); });
    wait(TOAST_MS + 1000);
    expect(shown("#4 archived")).toBe(true);
    wait(ACTION_TOAST_MS - TOAST_MS - 1001);
    expect(shown("#4 archived")).toBe(true);
    wait(1);
    expect(shown("#4 archived")).toBe(false);
  });

  it("its time stands still while the pointer is on it, and runs on for what was left once it leaves", () => {
    vi.useFakeTimers();
    const show = stack();
    act(() => { show()("#4 archived", "ok", { label: "Undo", onAction: () => {} }); });
    const toast = screen.getByText("#4 archived").closest(".spx-toast") as Element;
    wait(5000);
    fireEvent.mouseEnter(toast);
    wait(60000);
    expect(shown("#4 archived")).toBe(true);
    fireEvent.mouseLeave(toast);
    wait(ACTION_TOAST_MS - 5000 - 1);
    expect(shown("#4 archived")).toBe(true);
    wait(1);
    expect(shown("#4 archived")).toBe(false);
  });
});
