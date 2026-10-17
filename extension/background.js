// The service worker (R-D35): the opted-in origins, the per-tab request buffer, the watch on the
// dashboard's /api/captures, and the posts to POST /api/captures/:id/context. The logic lives in lib/;
// this file is the chrome.* glue.
//
// Staying awake: an MV3 worker sleeps after 30 s without events or extension API calls. While an
// opted-in tab is open and the dashboard is linked, look() runs every POLL_MS and each run calls
// chrome.tabs.query, an extension API call, which resets the idle timer (Chrome 110 and later), so
// the worker stays up for as long as it watches. When it is stopped anyway (a browser or extension
// restart, the platform's own decision), the chrome.alarms alarm (every 30 s, its minimum) or any tab
// event starts the watch again; a capture that lands in that gap is outside the 5 s and is not sent
// on its own (the hotkey still sends to it). With no opted-in tab open the worker is let sleep.
//
// The token: chrome.storage.local is set to TRUSTED_CONTEXTS on install and at every worker start, so
// the content scripts (relay.js runs in pages of opted-in origins) can neither read nor write the link;
// only the worker, the popup and the options page can. Before every request the worker checks the
// stored base again (lib/link.js checkedLink): anything but http://127.0.0.1:<port> or
// http://localhost:<port> is refused, and the refusal is what the popup shows.

import { contextBody, contextUrl } from "./lib/body.js";
import { consoleForCapture } from "./lib/console.js";
import { POLL_MS } from "./lib/limits.js";
import { checkedLink, linkHeaders } from "./lib/link.js";
import { capturesToSend, rememberSent } from "./lib/match.js";
import { NetworkLog } from "./lib/network.js";
import { optInOrigin, originPattern } from "./lib/strip.js";

const ALARM = "watch";
const COMMAND = "send-to-newest";
const net = new NetworkLog();
const tabOrigins = new Map();   // tabId -> the origin of its top-level page
let origins = new Set();        // the opted-in origins (chrome.storage.local `origins`)
let link = null;                // {base, token} (chrome.storage.local `link`, written by the options page)
let since = null;               // the previous look at /api/captures (ms), null when not watching
let timer = null;
let running = false;

function lockStorage() {
  return chrome.storage.local.setAccessLevel({ accessLevel: "TRUSTED_CONTEXTS" });
}

chrome.runtime.onInstalled.addListener(() => {
  lockStorage().catch(() => {});
});

const ready = (async () => {
  await lockStorage();   // before the link is read: content scripts never get storage access
  const got = await chrome.storage.local.get(["origins", "link"]);
  origins = new Set(Array.isArray(got.origins) ? got.origins : []);
  link = got.link ?? null;
  for (const t of await chrome.tabs.query({})) {
    const o = optInOrigin(t.url);
    if (o) tabOrigins.set(t.id, o);
  }
  for (const o of origins) await registerScripts(o).catch(() => {});
  await chrome.alarms.create(ALARM, { periodInMinutes: 0.5 });
})();

// ---- opt-in per origin ------------------------------------------------------------------------

function scriptIds(origin) {
  return { hook: "hook " + origin, relay: "relay " + origin };
}

async function registerScripts(origin) {
  const ids = scriptIds(origin);
  const have = await chrome.scripting.getRegisteredContentScripts({ ids: [ids.hook, ids.relay] });
  if (have.length === 2) return;
  if (have.length) await chrome.scripting.unregisterContentScripts({ ids: have.map((s) => s.id) });
  const matches = [originPattern(origin)];
  await chrome.scripting.registerContentScripts([
    { id: ids.hook, matches, js: ["page_hook.js"], runAt: "document_start", world: "MAIN", persistAcrossSessions: true },
    { id: ids.relay, matches, js: ["relay.js"], runAt: "document_start", persistAcrossSessions: true },
  ]);
}

/** The popup has the origin's permission already (it asked in the click); register and start. */
async function optIn(origin) {
  await ready;
  if (typeof origin !== "string" || optInOrigin(origin) !== origin) throw new Error("not an http or https origin: " + origin);
  await registerScripts(origin);
  origins.add(origin);
  await chrome.storage.local.set({ origins: [...origins] });
  // Pages of the origin open already get the scripts now, without a reload.
  for (const t of await chrome.tabs.query({ url: originPattern(origin) })) {
    await chrome.scripting.executeScript({ target: { tabId: t.id }, files: ["page_hook.js"], world: "MAIN" }).catch(() => {});
    await chrome.scripting.executeScript({ target: { tabId: t.id }, files: ["relay.js"] }).catch(() => {});
  }
  watch();
}

async function optOut(origin) {
  await ready;
  const ids = scriptIds(origin);
  const have = await chrome.scripting.getRegisteredContentScripts({ ids: [ids.hook, ids.relay] });
  if (have.length) await chrome.scripting.unregisterContentScripts({ ids: have.map((s) => s.id) });
  origins.delete(origin);
  await chrome.storage.local.set({ origins: [...origins] });
  for (const [tabId, o] of tabOrigins) if (o === origin) net.forget(tabId);
  // 127.0.0.1 and localhost are the manifest's own hosts and cannot be given back: that refusal is expected.
  await chrome.permissions.remove({ origins: [originPattern(origin)] }).catch(() => {});
}

// ---- requests ---------------------------------------------------------------------------------

const ALL = { urls: ["<all_urls>"] };

function isOpted(d) {
  if (d.tabId < 0) return false;   // the extension's own requests and other non-tab requests
  if (d.type === "main_frame") {
    const o = optInOrigin(d.url);
    if (o) tabOrigins.set(d.tabId, o);
    else tabOrigins.delete(d.tabId);
  }
  return origins.has(tabOrigins.get(d.tabId));
}

chrome.webRequest.onBeforeRequest.addListener((d) => {
  ready.then(() => isOpted(d) && net.begin(d));
}, ALL);
chrome.webRequest.onCompleted.addListener((d) => {
  ready.then(() => net.end(d, d.statusCode));
}, ALL);
chrome.webRequest.onErrorOccurred.addListener((d) => {
  ready.then(() => net.end(d, 0));
}, ALL);

chrome.tabs.onUpdated.addListener((tabId, change) => {
  if (change.url) {
    const o = optInOrigin(change.url);
    if (o) tabOrigins.set(tabId, o);
    else tabOrigins.delete(tabId);
  }
  watch();
});
chrome.tabs.onRemoved.addListener((tabId) => {
  tabOrigins.delete(tabId);
  net.forget(tabId);
});
chrome.tabs.onActivated.addListener(() => watch());
chrome.tabs.onCreated.addListener(() => watch());
chrome.alarms.onAlarm.addListener((a) => a.name === ALARM && watch());
chrome.runtime.onStartup.addListener(() => watch());
chrome.storage.onChanged.addListener((changes, area) => {
  if (area !== "local") return;
  if (changes.origins) origins = new Set(changes.origins.newValue ?? []);
  if (changes.link) {
    link = changes.link.newValue ?? null;
    since = null;
  }
  watch();
});

// ---- the dashboard ----------------------------------------------------------------------------

async function failure(r) {
  if (r.status === 401) return "the dashboard refused the token (401): paste the start URL again in the options";
  let why = "";
  try {
    why = (await r.json()).error ?? "";
  } catch {
    // no json body
  }
  return "the dashboard answered " + r.status + (why ? ": " + why : "");
}

async function getCaptures() {
  const dash = checkedLink(link);   // refused unless http://127.0.0.1:<port> or http://localhost:<port>
  let r;
  try {
    r = await fetch(dash.base + "/api/captures", { headers: linkHeaders(dash), cache: "no-store" });
  } catch {
    throw new Error("cannot reach the dashboard at " + dash.base);
  }
  if (!r.ok) throw new Error(await failure(r));
  const list = await r.json();
  return Array.isArray(list) ? list : [];
}

async function optedTabs() {
  const tabs = await chrome.tabs.query({});
  return tabs.filter((t) => origins.has(optInOrigin(t.url)));
}

/** The active tab of the last focused window when it is opted in, else the opted-in tab used last. */
async function targetTab(tabs) {
  const [active] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
  const hit = active && tabs.find((t) => t.id === active.id);
  if (hit) return hit;
  return tabs.reduce((a, b) => ((b.lastAccessed ?? 0) > (a.lastAccessed ?? 0) ? b : a));
}

async function dumpConsole(tabId) {
  try {
    const got = await chrome.tabs.sendMessage(tabId, { type: "sm-dump" }, { frameId: 0 });
    return Array.isArray(got?.entries) ? got.entries : [];
  } catch {
    return [];   // no relay in the page: it was open before the opt-in and could not be injected
  }
}

async function markSent(id) {
  const got = await chrome.storage.session.get("sent");
  await chrome.storage.session.set({ sent: rememberSent(got.sent, id) });
}

async function badge(ok) {
  await chrome.action.setBadgeBackgroundColor({ color: ok ? "#2f6f3e" : "#a3271f" });
  await chrome.action.setBadgeText({ text: ok ? "OK" : "ERR" });
  setTimeout(() => chrome.action.setBadgeText({ text: "" }), 4000);
}

/** Post `tab`'s last 30 s to capture `captureId`; the result is kept as `lastSend` for the popup. */
async function send(captureId, tab) {
  let dash;
  try {
    dash = checkedLink(link);   // refused unless http://127.0.0.1:<port> or http://localhost:<port>
  } catch (err) {
    const refused = { at: Date.now(), capture: captureId, origin: null, console: 0, network: 0, ok: false, error: err.message };
    await chrome.storage.session.set({ lastSend: refused });
    await badge(false);
    return refused;
  }
  const entries = await dumpConsole(tab.id);
  const now = Date.now();
  const body = contextBody({ consoleEntries: entries, networkEntries: net.entries(tab.id, now), pageUrl: tab.url, now });
  const result = { at: now, capture: captureId, origin: body.page.origin, console: body.console.length,
                   network: body.network.length, ok: false, error: null };
  try {
    const r = await fetch(contextUrl(dash.base, captureId), {
      method: "POST", headers: linkHeaders(dash, true), body: JSON.stringify(body), cache: "no-store",
    });
    result.ok = r.ok;
    if (!r.ok) result.error = await failure(r);
    if (r.ok || r.status === 404) await markSent(captureId);   // sent, or gone: never again on its own
  } catch {
    result.error = "cannot reach the dashboard at " + dash.base;
  }
  await chrome.storage.session.set({ lastSend: result });
  await badge(result.ok);
  return result;
}

// ---- the watch --------------------------------------------------------------------------------

function watch() {
  if (!running && !timer) timer = setTimeout(look, 0);
}

async function look() {
  timer = null;
  running = true;
  let again = false;
  try {
    await ready;
    const tabs = await optedTabs();   // an extension API call: it keeps the worker awake while it watches
    if (!link || !tabs.length) {
      since = null;
      return;
    }
    again = true;
    const list = await getCaptures();
    const now = Date.now();
    const sent = new Set((await chrome.storage.session.get("sent")).sent ?? []);
    const due = capturesToSend(list, { now, since, sent });
    since = now;
    await chrome.storage.session.set({ lastLook: { at: now, ok: true, error: null } });
    if (due.length) {
      const tab = await targetTab(tabs);
      for (const c of due) await send(c.id, tab);
    }
  } catch (err) {
    await chrome.storage.session.set({ lastLook: { at: Date.now(), ok: false, error: String(err?.message ?? err) } });
  } finally {
    running = false;
    if (again && !timer) timer = setTimeout(look, POLL_MS);
  }
}

/** The hotkey and the popup's button: the newest capture gets the last 30 s of `tabId` (when it is
 * opted in) or of the target tab. */
async function sendNewest(tabId) {
  await ready;
  if (!link) return { ok: false, error: "not linked: paste the dashboard's start URL in the options" };
  const tabs = await optedTabs();
  if (!tabs.length) return { ok: false, error: "no tab of an opted-in origin is open" };
  const tab = tabs.find((t) => t.id === tabId) ?? (await targetTab(tabs));
  let list;
  try {
    list = await getCaptures();
  } catch (err) {
    return { ok: false, error: err.message };
  }
  if (!list.length) return { ok: false, error: "the dashboard has no capture yet" };
  return send(list[0].id, tab);
}

chrome.commands.onCommand.addListener((command) => {
  if (command === COMMAND) sendNewest(null);
});

// ---- the popup --------------------------------------------------------------------------------

async function status(tabId) {
  await ready;
  const tab = tabId == null ? null : await chrome.tabs.get(tabId).catch(() => null);
  const origin = tab ? optInOrigin(tab.url) : null;
  const optedIn = origin !== null && origins.has(origin);
  const now = Date.now();
  const out = {
    origin, optedIn, linked: link !== null, base: link?.base ?? null, link: null,
    console: null, network: null, ...(await chrome.storage.session.get(["lastLook", "lastSend"])),
  };
  if (link) {
    try {
      out.link = { ok: true, captures: (await getCaptures()).length };
    } catch (err) {
      out.link = { ok: false, error: err.message };
    }
  }
  if (optedIn) {
    out.console = consoleForCapture(await dumpConsole(tab.id), Date.now()).length;
    out.network = net.entries(tab.id, now).length;
  }
  return out;
}

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  // Only the extension's own pages (popup, options) talk to the worker; its content scripts never do.
  if (sender.id !== chrome.runtime.id || !String(sender.url ?? "").startsWith(chrome.runtime.getURL(""))) return false;
  const run = {
    "status": () => status(msg.tabId),
    "opt-in": () => optIn(msg.origin).then(() => ({ ok: true })),
    "opt-out": () => optOut(msg.origin).then(() => ({ ok: true })),
    "send-newest": () => sendNewest(msg.tabId),
  }[msg?.type];
  if (!run) return false;
  run().then(sendResponse, (err) => sendResponse({ ok: false, error: String(err?.message ?? err) }));
  return true;
});

ready.then(watch);
