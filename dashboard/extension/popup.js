// The popup: the current tab's origin and its opt-in, the link to the dashboard, the buffered counts,
// and "Send to newest capture". The opt-in asks for the origin's permission here, in the click (Chrome
// grants a permission request only during a user gesture); the worker then registers the scripts.

import { originPattern } from "./lib/strip.js";

const $ = (id) => document.getElementById(id);
let tab = null;
let state = null;

function ask(msg) {
  return chrome.runtime.sendMessage(msg);
}

function line(el, text, cls) {
  el.textContent = text;
  el.className = cls;
}

function ago(at) {
  return Math.max(0, Math.round((Date.now() - at) / 1000)) + " s ago";
}

function showSend(r) {
  if (!r) return;
  if (r.ok) line($("result"), "Sent to " + r.capture + ": " + r.console + " console lines, " + r.network + " requests", "ok");
  else line($("result"), r.error ?? "not sent", "bad");
}

async function refresh() {
  state = await ask({ type: "status", tabId: tab?.id ?? null });
  $("origin").textContent = state.origin ?? "not a web page (http or https)";
  $("opt").disabled = state.origin === null;
  $("opt").checked = state.optedIn;
  if (!state.linked) line($("link"), "not linked: paste the start URL in the options", "bad");
  else if (state.link?.ok) line($("link"), state.base + " - linked, " + state.link.captures + " captures", "ok");
  else line($("link"), state.base + " - " + (state.link?.error ?? "not reached"), "bad");
  if (state.optedIn) line($("counts"), state.console + " console lines, " + state.network + " requests", "");
  else line($("counts"), "not captured: this origin is not opted in", "muted");
  $("send").disabled = !state.linked;
  if (state.lastSend && !$("result").textContent) {
    showSend(state.lastSend);
    $("result").textContent += " (" + ago(state.lastSend.at) + ")";
  }
}

$("opt").addEventListener("change", async () => {
  const origin = state.origin;
  const box = $("opt");
  box.disabled = true;
  try {
    if (box.checked) {
      const granted = await chrome.permissions.request({ origins: [originPattern(origin)] });
      if (!granted) {
        box.checked = false;
        line($("result"), "permission for " + origin + " was not given", "bad");
        return;
      }
      await ask({ type: "opt-in", origin });
    } else {
      await ask({ type: "opt-out", origin });
    }
    line($("result"), "", "muted");
    await refresh();
  } finally {
    box.disabled = state.origin === null;
  }
});

$("send").addEventListener("click", async () => {
  $("send").disabled = true;
  line($("result"), "sending...", "muted");
  try {
    showSend(await ask({ type: "send-newest", tabId: tab?.id ?? null }));
    await refresh();
  } finally {
    $("send").disabled = !state?.linked;
  }
});

$("options").addEventListener("click", (e) => {
  e.preventDefault();
  chrome.runtime.openOptionsPage();
});

[tab] = await chrome.tabs.query({ active: true, currentWindow: true });
await refresh();
