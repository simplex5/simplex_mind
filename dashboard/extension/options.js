// Options: link the extension to the dashboard by pasting its start URL. Save parses it (lib/link.js)
// and stores {base, token} in chrome.storage.local; Test link calls GET /api/captures with the token.

import { checkedLink, linkHeaders, parseStartUrl } from "./lib/link.js";

const $ = (id) => document.getElementById(id);

function line(el, text, cls) {
  el.textContent = text;
  el.className = cls;
}

async function stored() {
  return (await chrome.storage.local.get("link")).link ?? null;
}

async function show() {
  const link = await stored();
  line($("linked"), link ? link.base : "not linked", link ? "mono" : "mono muted");
}

/** The link to test: the pasted URL when there is one, else the stored one. */
function pasted() {
  const text = $("start").value;
  return text.trim() ? parseStartUrl(text) : null;
}

$("save").addEventListener("click", async () => {
  try {
    const link = parseStartUrl($("start").value);
    await chrome.storage.local.set({ link });
    $("start").value = "";
    line($("result"), "Saved. Test link checks the token.", "ok");
    await show();
  } catch (err) {
    line($("result"), err.message, "bad");
  }
});

$("test").addEventListener("click", async () => {
  let link;
  try {
    link = pasted() ?? (await stored());
    if (!link) return line($("result"), "paste the start URL first", "bad");
    link = checkedLink(link);   // the stored one too: only http://127.0.0.1:<port> or http://localhost:<port>
  } catch (err) {
    return line($("result"), err.message, "bad");
  }
  line($("result"), "testing " + link.base + " ...", "muted");
  try {
    const r = await fetch(link.base + "/api/captures", { headers: linkHeaders(link), cache: "no-store" });
    if (r.ok) {
      const list = await r.json();
      line($("result"), "OK: " + link.base + " answered with " + (Array.isArray(list) ? list.length : 0) + " captures", "ok");
    } else if (r.status === 401) {
      line($("result"), "the dashboard refused the token (401): paste the URL it printed at its last start", "bad");
    } else {
      line($("result"), "the dashboard answered " + r.status, "bad");
    }
  } catch {
    line($("result"), "cannot reach " + link.base + ": is the dashboard running?", "bad");
  }
});

await show();
