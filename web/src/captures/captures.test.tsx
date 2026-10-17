import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { App } from "../App";
import { TOKEN_KEY } from "../api";
import type { Capture, CaptureDeletion } from "../api/types";
import { BANNER, BANNER_SUB, CONTEXT_REMOVED, DELETE_ACTION, DELETE_TITLE } from "./CapturesScreen";
import { uploadName } from "./CapturesProvider";
import { captureImagePath, useCaptureImage } from "./useCaptureImage";

interface Call { method: string; path: string; init?: RequestInit }

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function cap(id: string, name: string, issue: string | null = null): Capture {
  return { id, name, path: "/d/data/captures/" + id + ".png", w: 1440, h: 900, time: "2026-10-17T14:21:07.000Z", issue, source: null };
}

const SETTINGS = { watch_folder: "/home/u/Pictures/Screenshots", watch_folder_display: "~/Pictures/Screenshots", watch_folder_exists: true };

/** A fetch stub: `captures()` is the inbox each GET /api/captures answers, `issues` GET /api/issues; every call is recorded. */
function stubFetch(captures: () => Capture[], post?: (init?: RequestInit) => Response, issues?: () => unknown): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    calls.push({ method, path, init });
    if (path === "/api/health") return json({ ok: true, version: "0.1.0", brain_root: "/b", brain_found: true });
    if (path === "/api/captures" && method === "POST") return post ? post(init) : json(cap("cnew00000000", "x.png"));
    if (path === "/api/captures") return json(captures());
    if (path === "/api/settings") return json(SETTINGS);
    if (path === "/api/issues" && issues) {
      const got = issues();
      return got instanceof Promise ? got : json(got);
    }
    if (path.endsWith("/image")) return new Response(new Uint8Array([0x89, 0x50, 0x4e, 0x47]), { status: 200, headers: { "Content-Type": "image/png" } });
    if (path.endsWith("/marks")) return json({ marks: null });
    if (path.startsWith("/api/checklists/")) return json({ project: "alpha", path_rel: "t", pending: true, sha256: "a".repeat(64), text: "# Runner\n", reviewed_text: null });
    return json([]);
  }));
  return calls;
}

let urls = 0;
beforeEach(() => {
  urls = 0;
  window.localStorage.setItem(TOKEN_KEY, "tok-9");
  URL.createObjectURL = vi.fn(() => "blob:capture-" + ++urls);
  URL.revokeObjectURL = vi.fn();
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  window.localStorage.clear();
  window.history.replaceState(null, "", "/");
});

const INBOX = [cap("c000000000001", "Screenshot from 2026-10-17 14-40-02.png"), cap("c000000000002", "Screenshot from 2026-10-17 14-24-52.png", "I-02"), cap("c000000000003", "drop.png")];

function open(path: string) {
  window.history.replaceState(null, "", path);
  render(<App />);
}

function paste(files: File[]) {
  const ev = new Event("paste", { bubbles: true, cancelable: true });
  Object.defineProperty(ev, "clipboardData", { value: { files } });
  act(() => { window.dispatchEvent(ev); });
  return ev;
}

describe("Captures screen", () => {
  it("is in the SideNav's REVIEW group under Issues and Checklists and lights up at /review/captures", async () => {
    stubFetch(() => []);
    open("/overview");
    await act(async () => { screen.getByRole("button", { name: "Captures" }).click(); });
    expect(window.location.pathname).toBe("/review/captures");
    expect(screen.getByRole("button", { name: "Captures" }).className).toContain("spx-sidenav__item--active");
    const labels = Array.from(screen.getByRole("navigation").querySelectorAll("button")).map((b) => b.textContent);
    expect(labels.slice(0, 4)).toEqual(["Overview", "Issues", "Checklists", "Captures"]);
  });

  it("shows the Linux banner, its sub-line and the watched folder", async () => {
    stubFetch(() => []);
    open("/review/captures");
    const banner = screen.getByTestId("drop-banner");
    expect(within(banner).getByText("Paste (Ctrl+V) or drop screenshots anywhere on this page")).toBeTruthy();
    expect(BANNER).toBe("Paste (Ctrl+V) or drop screenshots anywhere on this page");
    expect(within(banner).getByText(BANNER_SUB)).toBeTruthy();
    const badge = screen.getByTestId("watch-badge");
    await waitFor(() => expect(badge.textContent).toBe("Watching ~/Pictures/Screenshots"));
    expect(banner.textContent).not.toContain("⌘");
    expect(await screen.findByTestId("empty")).toBeTruthy();
  });

  it("renders a card per capture, NEW on the unassigned ones, and filters Unassigned / Assigned", async () => {
    stubFetch(() => INBOX);
    open("/review/captures");
    const cards = await screen.findAllByTestId("capture-card");
    expect(cards.map((c) => c.querySelector("[title]")?.textContent)).toEqual(INBOX.map((c) => c.name));
    expect(cards.map((c) => within(c).queryByText("New") !== null)).toEqual([true, false, true]);
    expect(cards.map((c) => c.className.includes("spx-card--quiet"))).toEqual([true, false, true]);
    // each thumbnail is the stored image through an object URL
    await waitFor(() => expect(cards[0]?.querySelector("img")?.getAttribute("src")).toMatch(/^blob:capture-/));
    fireEvent.click(screen.getByTestId("captures-filter"));
    fireEvent.click(screen.getByRole("button", { name: "Add Assignment Unassigned" }));
    expect(window.location.search).toBe("?assignment=unassigned");
    expect(screen.getAllByTestId("capture-card").map((c) => c.querySelector("[title]")?.textContent)).toEqual([INBOX[0]?.name, INBOX[2]?.name]);
    fireEvent.click(screen.getByRole("button", { name: "Remove Assignment Unassigned" }));
    expect(screen.getAllByTestId("capture-card")).toHaveLength(3);
  });

  it("offers Unassigned and a disabled + New issue from this, and Unassigned clears an issue", async () => {
    const calls = stubFetch(() => INBOX);
    open("/review/captures");
    await screen.findAllByTestId("capture-card");
    const select = screen.getByLabelText("Assign " + INBOX[1]?.name) as HTMLSelectElement;
    expect(Array.from(select.options).map((o) => [o.textContent, o.disabled])).toEqual([["Unassigned", false], ["I-02", false], ["+ New issue from this", true]]);
    expect(select.value).toBe("I-02");
    fireEvent.change(select, { target: { value: "" } });
    await waitFor(() => expect(calls.some((c) => c.method === "PATCH")).toBe(true));
    const patch = calls.find((c) => c.method === "PATCH");
    expect(patch?.path).toBe("/api/captures/c000000000002");
    expect(patch?.init?.body).toBe('{"issue":null}');
  });

  it("toasts <name> captured for a capture that arrives with a later poll, not for the first answer", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let inbox = [INBOX[2] as Capture];
    stubFetch(() => inbox);
    open("/review/captures");
    await screen.findAllByTestId("capture-card");
    expect(screen.queryByText("drop.png captured")).toBeNull();
    inbox = [cap("c000000000009", "Screenshot from 2026-10-17 15-00-00.png"), ...inbox];
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
    expect(await screen.findByText("Screenshot from 2026-10-17 15-00-00.png captured")).toBeTruthy();
    expect(screen.getAllByTestId("capture-card")).toHaveLength(2);
  });

  it("edits the watched folder from its badge: a refused folder shows the server's error, a good one is saved", async () => {
    stubFetch(() => []);
    const saved = { watch_folder: "/tmp/shots", watch_folder_display: "/tmp/shots", watch_folder_exists: true };
    let current: typeof saved | null = null;
    const put = vi.fn((body: string) => {
      if (JSON.parse(body).watch_folder === "/nope") return json({ error: "no such folder: /nope" }, 400);
      current = saved;
      return json(saved);
    });
    const inner = globalThis.fetch;
    vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) =>
      path === "/api/settings" && init?.method === "PUT" ? put(String(init.body))
        : path === "/api/settings" && current ? json(current) : inner(path, init)));
    open("/review/captures");
    const badge = await screen.findByTestId("watch-badge");
    await waitFor(() => expect(badge.textContent).toBe("Watching ~/Pictures/Screenshots"));
    fireEvent.click(badge);
    const field = screen.getByLabelText("Folder") as HTMLInputElement;
    expect(field.value).toBe("/home/u/Pictures/Screenshots");
    fireEvent.change(field, { target: { value: "/nope" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("no such folder: /nope")).toBeTruthy();
    expect(screen.getByRole("dialog")).toBeTruthy();
    fireEvent.change(field, { target: { value: "/tmp/shots" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(put).toHaveBeenLastCalledWith('{"watch_folder":"/tmp/shots"}');
    await waitFor(() => expect(badge.textContent).toBe("Watching /tmp/shots"));
  });

  it("keeps the watched path's own case in the uppercase badge (the R-D12 span)", async () => {
    stubFetch(() => []);
    open("/review/captures");
    const badge = await screen.findByTestId("watch-badge");
    await waitFor(() => expect(badge.querySelector("[data-own-case]")?.textContent).toBe("~/Pictures/Screenshots"));
    const span = badge.querySelector("[data-own-case]") as HTMLElement;
    // jsdom applies no text-transform to textContent and does not inherit it in getComputedStyle (it
    // answers "none" for any span), so the span's own inline style is what proves the case is kept
    expect(span.style.textTransform).toBe("none");
    expect(badge.querySelector(".spx-badge")?.textContent).toBe("Watching ~/Pictures/Screenshots");
  });

  it("shows a missing folder's path in its own case too", async () => {
    stubFetch(() => []);
    const inner = globalThis.fetch;
    vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => path === "/api/settings"
      ? json({ watch_folder: "/home/u/Pictures/Shots", watch_folder_display: "~/Pictures/Shots", watch_folder_exists: false }) : inner(path, init)));
    open("/review/captures");
    const badge = await screen.findByTestId("watch-badge");
    await waitFor(() => expect(badge.textContent).toBe("Folder missing · ~/Pictures/Shots"));
    const span = badge.querySelector("[data-own-case]") as HTMLElement;
    expect(span.textContent).toBe("~/Pictures/Shots");
    expect(span.style.textTransform).toBe("none");
  });

  it("cuts a long watched folder with an ellipsis inside the banner and keeps the full path, in its case, in the title (DASH-D1-042)", async () => {
    stubFetch(() => []);
    const inner = globalThis.fetch;
    const long = "/home/u/" + "Very-Long-Folder-Name/".repeat(20) + "Shots";
    vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => path === "/api/settings"
      ? json({ watch_folder: long, watch_folder_display: "~" + long.slice(7), watch_folder_exists: true }) : inner(path, init)));
    open("/review/captures");
    const badge = await screen.findByTestId("watch-badge");
    await waitFor(() => expect(badge.textContent).toBe("Watching ~" + long.slice(7)));
    expect(badge.getAttribute("title")).toBe("Watching " + long + "\nChange the watched folder");
    // the button and the badge never grow past the banner; the text shrinks and ends in an ellipsis
    expect(badge.style.maxWidth).toBe("100%");
    expect(badge.style.minWidth).toBe("0px");
    const plate = badge.querySelector(".spx-badge") as HTMLElement;
    expect(plate.style.maxWidth).toBe("100%");
    expect(plate.style.minWidth).toBe("0px");
    const text = screen.getByTestId("watch-badge-text");
    expect([text.style.overflow, text.style.textOverflow, text.style.whiteSpace, text.style.minWidth]).toEqual(["hidden", "ellipsis", "nowrap", "0px"]);
    expect((plate.querySelector(".spx-badge__dot") as HTMLElement).style.flex).toBe("0 0 auto");
    expect((text.querySelector("[data-own-case]") as HTMLElement).style.textTransform).toBe("none");
    expect(screen.getByTestId("drop-banner").style.flexWrap).toBe("wrap");
  });

  it("keeps the case of a path in the dialog's error line", async () => {
    stubFetch(() => []);
    const inner = globalThis.fetch;
    vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => path === "/api/settings" && init?.method === "PUT"
      ? json({ error: "no such folder: /home/simplex/Pictures/Shots" }, 400) : inner(path, init)));
    open("/review/captures");
    fireEvent.click(await screen.findByTestId("watch-badge"));
    fireEvent.change(screen.getByLabelText("Folder"), { target: { value: "/home/simplex/Pictures/Shots" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    const line = await screen.findByText("no such folder: /home/simplex/Pictures/Shots");
    expect(line.hasAttribute("data-own-case")).toBe(true);
    expect(line.style.textTransform).toBe("none");
    expect(line.closest(".spx-field__hint--error")).toBeTruthy();
  });

  it("sends one save for a double Enter, and Save is disabled while it is in flight", async () => {
    stubFetch(() => []);
    let answer: (r: Response) => void = () => undefined;
    const put = vi.fn(() => new Promise<Response>((r) => { answer = r; }));
    const inner = globalThis.fetch;
    vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) =>
      path === "/api/settings" && init?.method === "PUT" ? put() : inner(path, init)));
    open("/review/captures");
    fireEvent.click(await screen.findByTestId("watch-badge"));
    const field = screen.getByLabelText("Folder");
    fireEvent.change(field, { target: { value: "/tmp/shots" } });
    fireEvent.keyDown(field, { key: "Enter" });
    fireEvent.keyDown(field, { key: "Enter" });
    expect(put).toHaveBeenCalledTimes(1);
    expect((screen.getByRole("button", { name: "Save" }) as HTMLButtonElement).disabled).toBe(true);
    await act(async () => { answer(json({ watch_folder: "/tmp/shots", watch_folder_display: "/tmp/shots", watch_folder_exists: true })); });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(put).toHaveBeenCalledTimes(1);
  });

  it("toasts a capture once when a poll brings it before its own upload answers", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const fresh = cap("c00000000000b", "Pasted 15:00:00.png");
    let inbox: Capture[] = [];
    let answer: (r: Response) => void = () => undefined;
    stubFetch(() => inbox, () => { throw new Error("replaced below"); });
    const inner = globalThis.fetch;
    vi.stubGlobal("fetch", vi.fn((path: string, init?: RequestInit) => path === "/api/captures" && init?.method === "POST"
      ? new Promise<Response>((r) => { answer = r; }) : inner(path, init)));
    open("/review/captures");
    await screen.findByTestId("empty");
    paste([new File(["x"], "image.png", { type: "image/png" })]);
    inbox = [fresh];   // stored on the server; the POST answer is still on its way
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
    await screen.findByText("Pasted 15:00:00.png captured");
    await act(async () => { answer(json(fresh)); });
    await act(async () => { await vi.advanceTimersByTimeAsync(100); });
    expect(screen.getAllByText("Pasted 15:00:00.png captured")).toHaveLength(1);
  });
});

describe("paste and drop", () => {
  it("uploads a pasted image's own bytes with its name, type and the token, then toasts", async () => {
    const calls = stubFetch(() => [], () => json(cap("c00000000000a", "Pasted 15:00:00.png")));
    open("/review/captures");
    await screen.findByTestId("empty");
    const image = new File([new Uint8Array([0x89, 0x50, 0x4e, 0x47])], "image.png", { type: "image/png" });
    const ev = paste([image]);
    expect(ev.defaultPrevented).toBe(true);
    await waitFor(() => expect(calls.some((c) => c.method === "POST")).toBe(true));
    const post = calls.find((c) => c.method === "POST");
    expect(post?.path).toBe("/api/captures");
    expect(post?.init?.body).toBe(image);
    const headers = post?.init?.headers as Record<string, string>;
    expect(headers["Content-Type"]).toBe("image/png");
    expect(headers["X-SM-Token"]).toBe("tok-9");
    expect(decodeURIComponent(headers["X-Filename"] ?? "")).toMatch(/^Pasted \d\d:\d\d:\d\d\.png$/);
    expect(await screen.findByText("Pasted 15:00:00.png captured")).toBeTruthy();
  });

  it("does nothing on a screen that is not a Review screen", async () => {
    const calls = stubFetch(() => []);
    open("/overview");
    await screen.findByText("Server linked");
    const ev = paste([new File(["x"], "a.png", { type: "image/png" })]);
    expect(ev.defaultPrevented).toBe(false);
    await new Promise((r) => setTimeout(r, 20));
    expect(calls.filter((c) => c.path.startsWith("/api/captures"))).toEqual([]);
  });

  it("takes a paste on the checklist runner", async () => {
    const calls = stubFetch(() => []);
    open("/checklists/alpha/2026-10-16/03-2026-10-16_runner-manual-tests.md");
    await screen.findByText("Runner");
    paste([new File(["x"], "shot.png", { type: "image/png" })]);
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.path === "/api/captures")).toBe(true));
    const post = calls.find((c) => c.method === "POST");
    expect((post?.init?.headers as Record<string, string>)["X-Filename"]).toBe("shot.png");
  });

  it("leaves pasted text to the browser", async () => {
    const calls = stubFetch(() => []);
    open("/review/captures");
    await screen.findByTestId("empty");
    const ev = paste([]);
    expect(ev.defaultPrevented).toBe(false);
    await new Promise((r) => setTimeout(r, 20));
    expect(calls.some((c) => c.method === "POST")).toBe(false);
  });

  it("in a text field leaves a paste that carries text to the field, and still takes an image alone", async () => {
    const calls = stubFetch(() => []);
    open("/review/captures");
    await screen.findByTestId("empty");
    const area = document.createElement("textarea");
    document.body.appendChild(area);
    const pasteInto = (target: HTMLElement, types: string[]) => {
      const ev = new Event("paste", { bubbles: true, cancelable: true });
      Object.defineProperty(ev, "clipboardData", { value: { files: [new File(["x"], "image.png", { type: "image/png" })], types } });
      act(() => { target.dispatchEvent(ev); });
      return ev;
    };
    // cells from a spreadsheet: text and a picture of them
    expect(pasteInto(area, ["text/plain", "text/html", "Files"]).defaultPrevented).toBe(false);
    const editable = document.createElement("div");
    editable.contentEditable = "true";
    document.body.appendChild(editable);
    Object.defineProperty(editable, "isContentEditable", { value: true });   // jsdom does not compute it
    expect(pasteInto(editable, ["text/plain", "Files"]).defaultPrevented).toBe(false);
    await new Promise((r) => setTimeout(r, 20));
    expect(calls.some((c) => c.method === "POST")).toBe(false);
    // an image alone in the field, and text with an image outside any field, are uploads
    expect(pasteInto(area, ["Files"]).defaultPrevented).toBe(true);
    expect(pasteInto(document.body, ["text/plain", "Files"]).defaultPrevented).toBe(true);
    await waitFor(() => expect(calls.filter((c) => c.method === "POST")).toHaveLength(2));
    area.remove();
    editable.remove();
  });

  it("uploads dropped files and shows the server's refusal as a danger toast", async () => {
    stubFetch(() => [], () => json({ error: "not a PNG, JPEG or WebP image" }, 415));
    open("/review/captures");
    await screen.findByTestId("empty");
    const ev = new Event("drop", { bubbles: true, cancelable: true });
    Object.defineProperty(ev, "dataTransfer", { value: { types: ["Files"], files: [new File(["text"], "notes.png", { type: "image/png" })] } });
    act(() => { window.dispatchEvent(ev); });
    expect(ev.defaultPrevented).toBe(true);
    expect(await screen.findByText("notes.png: not a PNG, JPEG or WebP image")).toBeTruthy();
  });

  it("names a clipboard image Pasted HH:MM:SS and keeps any other name", () => {
    const at = new Date(2026, 9, 17, 9, 5, 7);
    expect(uploadName({ name: "image.png", type: "image/png" }, at)).toBe("Pasted 09:05:07.png");
    expect(uploadName({ name: "", type: "image/jpeg" }, at)).toBe("Pasted 09:05:07.jpg");
    expect(uploadName({ name: "Screenshot.png", type: "image/png" }, at)).toBe("Screenshot.png");
  });
});

function Probe({ id }: { id: string | null }) {
  const { url } = useCaptureImage(id);
  return <span data-testid="probe">{url ?? "none"}</span>;
}

describe("useCaptureImage", () => {
  it("fetches the image with the token, shows it as an object URL, and revokes it on unmount", async () => {
    const calls = stubFetch(() => []);
    const { unmount } = render(<Probe id="c000000000001" />);
    await waitFor(() => expect(screen.getByTestId("probe").textContent).toBe("blob:capture-1"));
    const get = calls.find((c) => c.path === captureImagePath("c000000000001"));
    expect(get?.path).toBe("/api/captures/c000000000001/image");
    expect((get?.init?.headers as Record<string, string>)["X-SM-Token"]).toBe("tok-9");
    expect(URL.revokeObjectURL).not.toHaveBeenCalled();
    unmount();
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:capture-1");
  });

  it("revokes the old URL when the id changes", async () => {
    stubFetch(() => []);
    const { rerender } = render(<Probe id="c000000000001" />);
    await waitFor(() => expect(screen.getByTestId("probe").textContent).toBe("blob:capture-1"));
    rerender(<Probe id="c000000000002" />);
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:capture-1");
    await waitFor(() => expect(screen.getByTestId("probe").textContent).toBe("blob:capture-2"));
  });
});

describe("Captures sort (DASH-D1-018)", () => {
  const TIMED = [
    { ...cap("c00000000000b", "b.png"), time: "2026-10-17T10:00:00.000Z" },
    { ...cap("c00000000000a", "a.png", "I-01"), time: "2026-10-17T12:00:00.000Z" },
    { ...cap("c00000000000c", "c.png"), time: "2026-10-16T09:00:00.000Z" },
  ];
  const names = () => screen.getAllByTestId("capture-card").map((c) => c.querySelector("[title]")?.textContent);

  it("lists newest first by default and oldest first with ?sort=oldest, combined with the Unassigned chip", async () => {
    stubFetch(() => TIMED);
    open("/review/captures");
    await screen.findAllByTestId("capture-card");
    expect(names()).toEqual(["a.png", "b.png", "c.png"]);
    fireEvent.change(screen.getByLabelText("Sort"), { target: { value: "Oldest first" } });
    expect(window.location.search).toBe("?sort=oldest");
    expect(names()).toEqual(["c.png", "b.png", "a.png"]);
    fireEvent.click(screen.getByTestId("captures-filter"));
    fireEvent.click(screen.getByRole("button", { name: "Add Assignment Unassigned" }));
    expect(window.location.search).toBe("?sort=oldest&assignment=unassigned");
    expect(names()).toEqual(["c.png", "b.png"]);
    fireEvent.change(screen.getByLabelText("Sort"), { target: { value: "Newest first" } });
    expect(window.location.search).toBe("?assignment=unassigned");
    expect(names()).toEqual(["b.png", "c.png"]);
  });

  it("keeps the sort and the filter through Back, an old ?filter=unassigned link opening as the Unassigned chip", async () => {
    stubFetch(() => TIMED);
    open("/review/captures?filter=unassigned&sort=oldest");
    await screen.findAllByTestId("capture-card");
    expect(names()).toEqual(["c.png", "b.png"]);
    // mapped once, in place: the old key is gone and the chip is set (and shown, since a chip is set)
    await waitFor(() => expect(window.location.search).toBe("?sort=oldest&assignment=unassigned"));
    expect(screen.getByRole("button", { name: "Remove Assignment Unassigned" })).toBeTruthy();
    expect(screen.getByTestId("captures-filter").getAttribute("aria-label")).toBe("Filters · 1 set");
    await act(async () => { screen.getByRole("button", { name: "Checklists" }).click(); });
    expect(window.location.pathname).toBe("/checklists");
    await act(async () => { screen.getByTestId("back").click(); });
    await waitFor(() => expect(window.location.pathname + window.location.search).toBe("/review/captures?sort=oldest&assignment=unassigned"));
    await waitFor(() => expect(names()).toEqual(["c.png", "b.png"]));
    expect((screen.getByLabelText("Sort") as HTMLSelectElement).value).toBe("Oldest first");
  });
});

/** A drag event on `target` (it bubbles to the window), carrying files when `files` is given. */
function drag(target: EventTarget, type: "dragstart" | "dragend" | "dragover" | "drop", files?: File[]) {
  const ev = new Event(type, { bubbles: true, cancelable: true });
  if (files) Object.defineProperty(ev, "dataTransfer", { value: { types: ["Files"], files } });
  act(() => { target.dispatchEvent(ev); });
  return ev;
}

describe("a drag inside the page (F9)", () => {
  const thumbFile = () => new File([new Uint8Array([0x89, 0x50, 0x4e, 0x47])], "c000000000001.png", { type: "image/png" });
  const posts = (calls: Call[]) => calls.filter((c) => c.method === "POST" && c.path === "/api/captures");

  async function grid() {
    const calls = stubFetch(() => INBOX);
    open("/review/captures");
    const cards = await screen.findAllByTestId("capture-card");
    await waitFor(() => expect(cards[0]?.querySelector("img")).toBeTruthy());
    return { calls, img: cards[0]?.querySelector("img") as HTMLImageElement, target: cards[2] as HTMLElement };
  }

  it("never uploads a capture's thumbnail dropped on another capture", async () => {
    const { calls, img, target } = await grid();
    drag(img, "dragstart");
    expect(drag(target, "dragover", [thumbFile()]).defaultPrevented).toBe(false);
    expect(drag(target, "drop", [thumbFile()]).defaultPrevented).toBe(false);
    drag(img, "dragend");
    await new Promise((r) => setTimeout(r, 20));
    expect(posts(calls)).toEqual([]);
  });

  it("uploads a drop from outside the browser once", async () => {
    const { calls, target } = await grid();
    expect(drag(target, "dragover", [thumbFile()]).defaultPrevented).toBe(true);
    expect(drag(target, "drop", [thumbFile()]).defaultPrevented).toBe(true);
    await waitFor(() => expect(posts(calls)).toHaveLength(1));
    await new Promise((r) => setTimeout(r, 20));
    expect(posts(calls)).toHaveLength(1);
  });

  it("uploads an outside drop again once the in-page drag has ended", async () => {
    const { calls, img, target } = await grid();
    drag(img, "dragstart");
    drag(img, "dragend");                       // dropped outside the window: no drop event here
    expect(drag(target, "drop", [thumbFile()]).defaultPrevented).toBe(true);
    await waitFor(() => expect(posts(calls)).toHaveLength(1));
    // and after an in-page drag that ended in its own drop (which clears the mark too)
    drag(img, "dragstart");
    drag(target, "drop", [thumbFile()]);
    expect(drag(target, "drop", [thumbFile()]).defaultPrevented).toBe(true);
    await waitFor(() => expect(posts(calls)).toHaveLength(2));
  });
});

describe("Delete a capture (F10, Amendment 1: to the system trash)", () => {
  const WATCHED = { ...cap("c000000000001", "Screenshot From 2026-10-17.png"), source: "/home/u/Pictures/Screenshots/Screenshot From 2026-10-17.png" };
  const BELONGS: CaptureDeletion = { trash: [WATCHED.source], remove: [WATCHED.path], original: WATCHED.source, original_kept: null, issue: null, context: null };
  const KEPT: CaptureDeletion = { trash: [WATCHED.path], remove: [], original: null, original_kept: WATCHED.source + " changed since it was captured", issue: "DASH-D1-042", context: null };

  /** The inbox answers `inbox()`; DELETE ?dry_run=1 answers `plan`, DELETE answers `done()`. */
  function stubDelete(inbox: () => Capture[], plan: CaptureDeletion, done: () => Response | Promise<Response>) {
    const calls = stubFetch(inbox);
    const inner = globalThis.fetch;
    vi.stubGlobal("fetch", vi.fn((path: string, init?: RequestInit) => {
      if (init?.method !== "DELETE") return inner(path, init);
      calls.push({ method: "DELETE", path, init });
      return path.endsWith("?dry_run=1") ? Promise.resolve(json(plan)) : done();
    }));
    return calls;
  }

  it("asks with a dry run and lists every path in its own case, then Cancel deletes nothing", async () => {
    const calls = stubDelete(() => [WATCHED], BELONGS, () => json(BELONGS));
    open("/review/captures");
    await screen.findAllByTestId("capture-card");
    const button = screen.getByRole("button", { name: "Delete " + WATCHED.name });
    expect(button.getAttribute("title")).toBe("Delete " + WATCHED.name);
    fireEvent.click(button);
    const dialog = await screen.findByRole("dialog", { name: DELETE_TITLE });
    expect(calls.filter((c) => c.method === "DELETE").map((c) => c.path)).toEqual(["/api/captures/c000000000001?dry_run=1"]);
    const plan = within(dialog).getByTestId("delete-plan");
    expect(plan.textContent).toContain("Moved to the trash: " + WATCHED.source);
    expect(plan.textContent).toContain("Removed (the trash keeps the same image): " + WATCHED.path);
    expect(plan.textContent).not.toContain("The original stays");
    expect(within(plan).queryByTestId("delete-context")).toBeNull();   // no captured context: no line
    const own = Array.from(plan.querySelectorAll("[data-own-case]")).map((e) => e.textContent);
    expect(own).toEqual([WATCHED.name, WATCHED.source, WATCHED.path]);
    expect(Array.from(plan.querySelectorAll<HTMLElement>("[data-own-case]")).every((e) => e.style.textTransform === "none")).toBe(true);
    expect(within(dialog).getByRole("button", { name: DELETE_ACTION }).className).toContain("spx-btn--danger");
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(calls.filter((c) => c.method === "DELETE")).toHaveLength(1);
  });

  it("says on its own line that the captured context is removed with it, apart from the image paths", async () => {
    const WITH = { ...BELONGS, context: "/d/data/captures/c000000000001.context.json" };
    stubDelete(() => [WATCHED], WITH, () => json(WITH));
    open("/review/captures");
    await screen.findAllByTestId("capture-card");
    fireEvent.click(screen.getByRole("button", { name: "Delete " + WATCHED.name }));
    const plan = await screen.findByTestId("delete-plan");
    expect(within(plan).getByTestId("delete-context").textContent).toBe(CONTEXT_REMOVED);
    expect(CONTEXT_REMOVED).toBe("Captured context removed");
    expect(plan.textContent).not.toContain("Removed (the trash keeps the same image): " + WITH.context);
    expect(plan.textContent).not.toContain("Moved to the trash: " + WITH.context);
  });

  it("says why an original stays and names the issue", async () => {
    stubDelete(() => [WATCHED], KEPT, () => json(KEPT));
    open("/review/captures");
    await screen.findAllByTestId("capture-card");
    fireEvent.click(screen.getByRole("button", { name: "Delete " + WATCHED.name }));
    const plan = await screen.findByTestId("delete-plan");
    expect(plan.textContent).toContain("Moved to the trash: " + WATCHED.path);
    expect(plan.textContent).toContain("The original stays: " + KEPT.original_kept);
    expect(plan.textContent).toContain("Attached to DASH-D1-042");
  });

  it("sends one delete for a double press, then refreshes and toasts", async () => {
    let inbox = [WATCHED];
    let answer: (r: Response) => void = () => undefined;
    const calls = stubDelete(() => inbox, BELONGS, () => new Promise<Response>((r) => { answer = r; }));
    open("/review/captures");
    await screen.findAllByTestId("capture-card");
    fireEvent.click(screen.getByRole("button", { name: "Delete " + WATCHED.name }));
    const action = await screen.findByRole("button", { name: DELETE_ACTION });
    fireEvent.click(action);
    fireEvent.click(action);
    const real = () => calls.filter((c) => c.method === "DELETE" && !c.path.includes("dry_run"));
    expect(real()).toHaveLength(1);
    expect(real()[0]?.path).toBe("/api/captures/c000000000001");
    expect((action as HTMLButtonElement).disabled).toBe(true);
    const gets = calls.filter((c) => c.method === "GET" && c.path === "/api/captures").length;
    inbox = [];
    await act(async () => { answer(json(BELONGS)); });
    expect(await screen.findByText(WATCHED.name + " moved to the trash")).toBeTruthy();
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    await waitFor(() => expect(calls.filter((c) => c.method === "GET" && c.path === "/api/captures").length).toBeGreaterThan(gets));
    expect(await screen.findByTestId("empty")).toBeTruthy();
    expect(real()).toHaveLength(1);
  });

  it("toasts that the original was kept", async () => {
    stubDelete(() => [WATCHED], KEPT, () => json(KEPT));
    open("/review/captures");
    await screen.findAllByTestId("capture-card");
    fireEvent.click(screen.getByRole("button", { name: "Delete " + WATCHED.name }));
    fireEvent.click(await screen.findByRole("button", { name: DELETE_ACTION }));
    expect(await screen.findByText(WATCHED.name + " moved to the trash · original kept: " + KEPT.original_kept)).toBeTruthy();
  });

  it("keeps the dialog open with the server's refusal, and toasts it in the danger tone", async () => {
    stubDelete(() => [WATCHED], BELONGS, () => json({ error: "the system trash is not supported here" }, 501));
    open("/review/captures");
    await screen.findAllByTestId("capture-card");
    fireEvent.click(screen.getByRole("button", { name: "Delete " + WATCHED.name }));
    fireEvent.click(await screen.findByRole("button", { name: DELETE_ACTION }));
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toBe("the system trash is not supported here");
    expect(screen.getByRole("dialog", { name: DELETE_TITLE })).toBeTruthy();
    const toastLine = screen.getAllByText("the system trash is not supported here").find((e) => e.closest(".spx-toast"));
    expect(toastLine?.closest(".spx-toast")?.querySelector(".spx-toast__dot")?.getAttribute("style")).toContain("rgb(232, 106, 84)");
    expect((screen.getByRole("button", { name: DELETE_ACTION }) as HTMLButtonElement).disabled).toBe(false);
  });
});

describe("Duplicate a capture (DASH-D1-038)", () => {
  it("posts the duplicate, toasts its name, and the poll that brings it does not toast it as captured", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const original = cap("c000000000001", "shot.png");
    const copy = cap("c0000000000c1", "shot (copy).png");
    let inbox = [original];
    const calls = stubFetch(() => inbox);
    const inner = globalThis.fetch;
    vi.stubGlobal("fetch", vi.fn((path: string, init?: RequestInit) => {
      if (!path.endsWith("/duplicate")) return inner(path, init);
      calls.push({ method: init?.method ?? "GET", path, init });
      inbox = [copy, original];
      return Promise.resolve(json(copy));
    }));
    open("/review/captures");
    await screen.findAllByTestId("capture-card");
    fireEvent.click(screen.getByRole("button", { name: "Duplicate shot.png" }));
    expect(await screen.findByText("Duplicated as shot (copy).png")).toBeTruthy();
    const post = calls.find((c) => c.path.endsWith("/duplicate"));
    expect(post?.method).toBe("POST");
    expect(post?.path).toBe("/api/captures/c000000000001/duplicate");
    expect(post?.init?.body).toBeUndefined();
    await waitFor(() => expect(screen.getAllByTestId("capture-card")).toHaveLength(2));
    // a toast stays TOAST_MS (3.2 s): look right after the refresh, and right after the next poll
    await act(async () => { await vi.advanceTimersByTimeAsync(50); });
    expect(screen.queryByText("shot (copy).png captured")).toBeNull();
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
    expect(screen.queryByText("shot (copy).png captured")).toBeNull();
  });
});

describe("Captures filters (DASH-D1-022)", () => {
  const now = Date.now();
  const ROWS: Capture[] = [
    { ...cap("c0000000000f1", "watched.png", "ALPH-T9-001"), time: new Date(now).toISOString(), source: "/home/u/Pictures/Screenshots/watched.png", via: "watched" },
    { ...cap("c0000000000f2", "dropped.jpg", "SIMP-T9-004"), path: "/d/data/captures/c0000000000f2.jpg", time: new Date(now - 40 * 86400000).toISOString(), via: "dropped" },
    { ...cap("c0000000000f3", "pasted.png"), time: new Date(now).toISOString(), via: "pasted" },
  ];
  const ISSUES = {
    issues: [{ id: "ALPH-T9-001", project: "alpha", status: "in_progress" }, { id: "SIMP-T9-004", project: "simplex_mind", status: "pending_user_verification" }],
    projects: [{ name: "simplex_mind", branch: null, commit: null }, { name: "alpha", branch: null, commit: null }],
  };
  const names = () => screen.getAllByTestId("capture-card").map((c) => c.querySelector("[title]")?.textContent);
  const chip = (name: string) => screen.getByRole("button", { name });

  it("reads all projects' issues, shows every group with counts, and ANDs the groups in the URL", async () => {
    const calls = stubFetch(() => ROWS, undefined, () => ISSUES);
    open("/review/captures");
    await screen.findAllByTestId("capture-card");
    expect(calls.some((c) => c.method === "GET" && c.path === "/api/issues")).toBe(true);
    expect(screen.queryByTestId("filter-row")).toBeNull();                       // folded until asked for
    fireEvent.click(screen.getByTestId("captures-filter"));
    await waitFor(() => expect(screen.getByRole("group", { name: "Project" }).textContent).toContain("alpha · 1"));
    const groups = Array.from(screen.getByTestId("filter-row").querySelectorAll('[role="group"]')).map((g) => g.getAttribute("aria-label"));
    expect(groups).toEqual(["Assignment", "Taken", "Source", "File type", "Project", "Ticket status"]);
    expect(within(screen.getByRole("group", { name: "Taken" })).getAllByRole("button").map((b) => b.textContent))
      .toEqual(["+ Today · 2", "+ Last 7 days · 2", "+ Last 30 days · 2", "+ Older · 1"]);
    expect(within(screen.getByRole("group", { name: "Source" })).getAllByRole("button").map((b) => b.textContent))
      .toEqual(["+ Watched folder · 1", "+ Pasted · 1", "+ Dropped · 1", "+ Duplicate · 0"]);
    expect(within(screen.getByRole("group", { name: "File type" })).getAllByRole("button").map((b) => b.textContent)).toEqual(["+ PNG · 2", "+ JPEG · 1", "+ WebP · 0"]);
    expect(screen.getByRole("group", { name: "Ticket status" }).textContent).toContain("+ Awaiting you · 1");

    fireEvent.click(chip("Add Source Watched folder"));
    fireEvent.click(chip("Add Source Dropped"));
    expect(window.location.search).toBe("?via=watched,dropped");
    expect(names()).toEqual(["watched.png", "dropped.jpg"]);
    fireEvent.click(chip("Add Taken Today"));
    expect(window.location.search).toBe("?via=watched,dropped&taken=today");
    expect(names()).toEqual(["watched.png"]);
    fireEvent.click(chip("Remove Taken Today"));
    fireEvent.click(chip("Add Project simplex_mind"));
    expect(names()).toEqual(["dropped.jpg"]);
    fireEvent.click(chip("Add Ticket status In progress"));
    expect(window.location.search).toBe("?via=watched,dropped&project=simplex_mind&status=in_progress");
    expect(screen.queryAllByTestId("capture-card")).toHaveLength(0);
    expect(screen.getByTestId("empty").textContent).toBe("No captures match these filters");
    expect(screen.getByTestId("captures-filter").getAttribute("aria-label")).toBe("Filters · 4 set");
  });

  it("opens with the URL's chips set and the row shown; a capture with no issue matches no Project or Ticket status", async () => {
    stubFetch(() => ROWS, undefined, () => ISSUES);
    open("/review/captures?type=png&status=in_progress,pending_user_verification");
    await waitFor(() => expect(names()).toEqual(["watched.png"]));
    expect(screen.getByTestId("filter-row")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Remove File type PNG" })).toBeTruthy();
  });

  it("while the issues are loading, Project and Ticket status wait: they say so, filter nothing and count as unset", async () => {
    let answer: (r: Response) => void = () => {};
    stubFetch(() => ROWS, undefined, () => new Promise<Response>((r) => { answer = r; }));
    open("/review/captures?project=alpha&status=in_progress&via=watched,pasted");
    await waitFor(() => expect(names()).toEqual(["watched.png", "pasted.png"]));   // only Source applies
    expect(screen.getByTestId("filter-pending-project").textContent).toBe("Loading issues…");
    expect(screen.getByTestId("filter-pending-status").textContent).toBe("Loading issues…");
    expect(screen.getByTestId("captures-filter").getAttribute("aria-label")).toBe("Filters · 2 set");
    expect(window.location.search).toBe("?project=alpha&status=in_progress&via=watched,pasted");   // kept for when they arrive
    await act(async () => { answer(json(ISSUES)); });
    await waitFor(() => expect(names()).toEqual(["watched.png"]));                  // alpha AND in progress AND watched/pasted
    expect(screen.queryByTestId("filter-pending-project")).toBeNull();
    expect(screen.getByRole("button", { name: "Remove Project alpha" })).toBeTruthy();
    expect(screen.getByTestId("captures-filter").getAttribute("aria-label")).toBe("Filters · 4 set");
  });

  it("when the issues cannot be read, both issue groups show why and filter nothing, a project as a status", async () => {
    stubFetch(() => ROWS, undefined, () => Promise.resolve(json({ error: "brain unreachable" }, 500)));
    open("/review/captures?status=in_progress");
    await waitFor(() => expect(screen.getByTestId("filter-pending-status").textContent).toBe("Cannot load issues: brain unreachable"));
    expect(names()).toHaveLength(3);
    expect(screen.getByTestId("filter-pending-project").textContent).toBe("Cannot load issues: brain unreachable");
  });

  it("an answer that is not an issue list counts as unreadable, not as loading", async () => {
    stubFetch(() => ROWS, undefined, () => ({ surprise: true }));
    open("/review/captures?project=alpha");
    await waitFor(() => expect(screen.getByTestId("filter-pending-project").textContent).toBe("Cannot load issues: the answer is not an issue list"));
    expect(names()).toHaveLength(3);
  });
});

describe("how an upload came in (X-Capture-Via, DASH-D1-022)", () => {
  it("sends pasted for a paste and dropped for a drop", async () => {
    const calls = stubFetch(() => []);
    open("/review/captures");
    await screen.findByTestId("empty");
    paste([new File([new Uint8Array([0x89, 0x50, 0x4e, 0x47])], "image.png", { type: "image/png" })]);
    const ev = new Event("drop", { bubbles: true, cancelable: true });
    Object.defineProperty(ev, "dataTransfer", { value: { types: ["Files"], files: [new File(["x"], "d.png", { type: "image/png" })] } });
    act(() => { window.dispatchEvent(ev); });
    await waitFor(() => expect(calls.filter((c) => c.method === "POST")).toHaveLength(2));
    const vias = calls.filter((c) => c.method === "POST").map((c) => (c.init?.headers as Record<string, string>)["X-Capture-Via"]);
    expect(vias).toEqual(["pasted", "dropped"]);
  });
});
