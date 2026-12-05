import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { ChosenTags, FilterRow, type FilterVariable } from "./filters";

// Clear all (DASH-D1-064, ruling R-D46): the shared filter row ends with one button that drops every
// chip of the list and the list's other filter inputs (`clearKeys`) in one replaceState, and nothing
// else: the sort, the view tab and the open item stay.

interface Row { priority: string; type: string }

const VARIABLES: FilterVariable<Row>[] = [
  { key: "priority", label: "Priority", field: "priority", values: [{ value: "high", label: "High" }, { value: "low", label: "Low" }] },
  { key: "type", label: "Type", field: "type", values: [{ value: "bug", label: "Bug" }] },
];

const search = () => Object.fromEntries(new URLSearchParams(window.location.search));
const query = () => new URLSearchParams(window.location.search);
const clear = () => screen.queryByTestId("filter-clear-all");

/** The row over the URL as it stands, as a screen renders it from useSearchParams. */
function row(url: string, props: { clearKeys?: readonly string[]; clearAll?: boolean } = {}) {
  window.history.replaceState(null, "", url);
  return render(<FilterRow variables={VARIABLES} query={query()} {...props} />);
}

afterEach(() => {
  vi.restoreAllMocks();
  window.history.replaceState(null, "", "/");
});

describe("FilterRow: Clear all (DASH-D1-064)", () => {
  it("is not shown while no filter is set, whatever the sort, the view or the open item", () => {
    row("/board?sort=created&dir=asc&view=archived&show=pending&tab=raw&ticket=T-1&id=4", { clearKeys: ["q", "project"] });
    expect(screen.getByTestId("filter-row")).toBeTruthy();
    expect(clear()).toBeNull();
  });

  it("is shown with a chip set, at the end of the row, in the chip style and named Clear all filters", () => {
    row("/board?type=bug");
    const button = screen.getByRole("button", { name: "Clear all filters" });
    expect(button.dataset.testid).toBe("filter-clear-all");
    expect(button.textContent).toBe("Clear all");
    expect(getComputedStyle(button).textTransform).toBe("uppercase");
    expect(screen.getByTestId("filter-row").lastElementChild).toBe(button);
  });

  it("is shown with only one of the list's other filter inputs set (clearKeys)", () => {
    const { unmount } = row("/board?q=word", { clearKeys: ["q", "project"] });
    expect(clear()).not.toBeNull();
    unmount();
    row("/board?q=word");                                                    // not one of this list's keys: no button
    expect(clear()).toBeNull();
  });

  it("one click drops the chips and the clearKeys in one history replace; sort, dir, the view and the open item stay", () => {
    row("/board?priority=high,low&type=bug&q=word&project=alpha&sort=created&dir=asc&view=archived&ticket=T-1&id=4", { clearKeys: ["q", "project"] });
    const replaces = vi.spyOn(window.history, "replaceState");
    const pushes = vi.spyOn(window.history, "pushState");
    fireEvent.click(screen.getByRole("button", { name: "Clear all filters" }));
    expect(replaces).toHaveBeenCalledTimes(1);
    expect(pushes).not.toHaveBeenCalled();
    expect(search()).toEqual({ sort: "created", dir: "asc", view: "archived", ticket: "T-1", id: "4" });
  });

  it("clearAll={false} leaves it to the list's other row", () => {
    row("/board?type=bug", { clearAll: false });
    expect(clear()).toBeNull();
  });
});

describe("ChosenTags: Clear all (DASH-D1-064)", () => {
  const tags = (url: string, clearKeys?: readonly string[]) => {
    window.history.replaceState(null, "", url);
    return render(<ChosenTags variables={VARIABLES} query={query()} clearKeys={clearKeys} />);
  };

  it("draws nothing with nothing set, and ends the tags with Clear all when a chip is set", () => {
    const { unmount } = tags("/review/issues?sort=created&id=ISS-1");
    expect(screen.queryByTestId("chosen-tags")).toBeNull();
    unmount();
    tags("/review/issues?type=bug&sort=created&id=ISS-1");
    expect(screen.getByTestId("chosen-tags").lastElementChild).toBe(clear());
    fireEvent.click(screen.getByRole("button", { name: "Clear all filters" }));
    expect(search()).toEqual({ sort: "created", id: "ISS-1" });
  });

  it("shows Clear all alone when only a clearKeys key is set", () => {
    tags("/review/issues?q=word", ["q"]);
    expect(screen.queryAllByRole("button", { name: /^Remove / })).toHaveLength(0);
    fireEvent.click(screen.getByRole("button", { name: "Clear all filters" }));
    expect(search()).toEqual({});
  });
});
