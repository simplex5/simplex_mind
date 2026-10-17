import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { App } from "../App";
import { TOKEN_KEY } from "../api";
import type { Capture } from "../api/types";
import { BANNER, BANNER_SUB } from "./CapturesScreen";
import { uploadName } from "./CapturesProvider";
import { captureImagePath, useCaptureImage } from "./useCaptureImage";

interface Call { method: string; path: string; init?: RequestInit }

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function cap(id: string, name: string, issue: string | null = null): Capture {
  return { id, name, path: "/d/data/captures/" + id + ".png", w: 1440, h: 900, time: "2026-10-17T14:21:07.000Z", issue };
}

const SETTINGS = { watch_folder: "/home/u/Pictures/Screenshots", watch_folder_display: "~/Pictures/Screenshots", watch_folder_exists: true };

/** A fetch stub: `captures()` is the inbox each GET /api/captures answers; every call is recorded. */
function stubFetch(captures: () => Capture[], post?: (init?: RequestInit) => Response): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    calls.push({ method, path, init });
    if (path === "/api/health") return json({ ok: true, version: "0.1.0", brain_root: "/b", brain_found: true });
    if (path === "/api/captures" && method === "POST") return post ? post(init) : json(cap("cnew00000000", "x.png"));
    if (path === "/api/captures") return json(captures());
    if (path === "/api/settings") return json(SETTINGS);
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
  it("is in the SideNav's REVIEW group under Checklists and lights up at /review/captures", async () => {
    stubFetch(() => []);
    open("/overview");
    await act(async () => { screen.getByRole("button", { name: "Captures" }).click(); });
    expect(window.location.pathname).toBe("/review/captures");
    expect(screen.getByRole("button", { name: "Captures" }).className).toContain("spx-sidenav__item--active");
    const labels = Array.from(screen.getByRole("navigation").querySelectorAll("button")).map((b) => b.textContent);
    expect(labels.slice(0, 3)).toEqual(["Overview", "Checklists", "Captures"]);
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

  it("renders a card per capture, NEW on the unassigned ones, and filters All / Unassigned", async () => {
    stubFetch(() => INBOX);
    open("/review/captures");
    const cards = await screen.findAllByTestId("capture-card");
    expect(cards.map((c) => c.querySelector("[title]")?.textContent)).toEqual(INBOX.map((c) => c.name));
    expect(cards.map((c) => within(c).queryByText("New") !== null)).toEqual([true, false, true]);
    expect(cards.map((c) => c.className.includes("spx-card--quiet"))).toEqual([true, false, true]);
    // each thumbnail is the stored image through an object URL
    await waitFor(() => expect(cards[0]?.querySelector("img")?.getAttribute("src")).toMatch(/^blob:capture-/));
    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "Unassigned" } });
    expect(screen.getAllByTestId("capture-card").map((c) => c.querySelector("[title]")?.textContent)).toEqual([INBOX[0]?.name, INBOX[2]?.name]);
    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "All" } });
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

  it("lists newest first by default and oldest first with ?sort=oldest, combined with Unassigned", async () => {
    stubFetch(() => TIMED);
    open("/review/captures");
    await screen.findAllByTestId("capture-card");
    expect(names()).toEqual(["a.png", "b.png", "c.png"]);
    fireEvent.change(screen.getByLabelText("Sort"), { target: { value: "Oldest first" } });
    expect(window.location.search).toBe("?sort=oldest");
    expect(names()).toEqual(["c.png", "b.png", "a.png"]);
    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "Unassigned" } });
    expect(window.location.search).toBe("?sort=oldest&filter=unassigned");
    expect(names()).toEqual(["c.png", "b.png"]);
    fireEvent.change(screen.getByLabelText("Sort"), { target: { value: "Newest first" } });
    expect(window.location.search).toBe("?filter=unassigned");
    expect(names()).toEqual(["b.png", "c.png"]);
  });

  it("keeps the sort and the filter through Back", async () => {
    stubFetch(() => TIMED);
    open("/review/captures?filter=unassigned&sort=oldest");
    await screen.findAllByTestId("capture-card");
    expect(names()).toEqual(["c.png", "b.png"]);
    expect((screen.getByLabelText("Show") as HTMLSelectElement).value).toBe("Unassigned");
    await act(async () => { screen.getByRole("button", { name: "Checklists" }).click(); });
    expect(window.location.pathname).toBe("/checklists");
    await act(async () => { screen.getByTestId("back").click(); });
    await waitFor(() => expect(window.location.pathname + window.location.search).toBe("/review/captures?filter=unassigned&sort=oldest"));
    await waitFor(() => expect(names()).toEqual(["c.png", "b.png"]));
    expect((screen.getByLabelText("Sort") as HTMLSelectElement).value).toBe("Oldest first");
  });
});
