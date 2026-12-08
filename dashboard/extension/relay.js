// Isolated world (registered beside page_hook.js for an opted-in origin): carries the page's console ring
// to the service worker. On {type: "sm-dump"} from the worker it posts a dump request with the source tag
// and a fresh id to the page, and answers the worker with the entries of the page's reply to that id,
// or no entries after 1 s. Only messages from this window with the tag and the id are taken.
//
// What it accepts from the page is capped (fix round 1, finding 3), since the page can see the request
// id and post a reply of its own: it listens only while a request is open, looks at no more than
// TAGGED_MAX tagged messages per request (then answers with nothing), takes the newest LINES_MAX entries
// of the one reply it accepts, and keeps of each only {at, kind, text} with the text cut to RAW_MAX.
// A classic script, not a module: the numbers repeat lib/limits.js.

(() => {
  const TAG = "simplex_mind-console-capture";
  const WAIT_MS = 1000;
  const LINES_MAX = 200;
  const RAW_MAX = 8000;
  const KIND_MAX = 8;
  const TAGGED_MAX = 20;
  if (globalThis.__smRelay) return;
  globalThis.__smRelay = true;

  function clean(entries) {
    if (!Array.isArray(entries)) return [];
    const out = [];
    for (const e of entries.slice(-LINES_MAX)) {
      if (!e || typeof e !== "object") continue;
      const text = typeof e.text === "string" ? e.text : (e.text === null || typeof e.text === "object" ? "" : String(e.text));
      out.push({ at: Number(e.at), kind: String(e.kind).slice(0, KIND_MAX), text: text.slice(0, RAW_MAX) });
    }
    return out;
  }

  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (!msg || msg.type !== "sm-dump") return false;
    const id = crypto.randomUUID();
    let tagged = 0;
    const done = (answer) => {
      clearTimeout(timer);
      window.removeEventListener("message", onReply);
      sendResponse(answer);
    };
    const onReply = (e) => {
      if (e.source !== window) return;
      const d = e.data;
      if (!d || typeof d !== "object" || d.source !== TAG) return;
      if (++tagged > TAGGED_MAX) return done({ ok: false, entries: [] });
      if (d.type !== "dump" || d.id !== id) return;
      done({ ok: true, entries: clean(d.entries) });
    };
    const timer = setTimeout(() => done({ ok: false, entries: [] }), WAIT_MS);
    window.addEventListener("message", onReply);
    window.postMessage({ source: TAG, type: "dump-request", id }, window.location.origin);
    return true;   // answers later
  });
})();
