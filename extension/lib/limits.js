// The extension's numbers, in one place (rulings R-D35, R-D37, memory #403).

export const WINDOW_S = 30;                    // what a capture gets: the last 30 s
export const WINDOW_MS = WINDOW_S * 1000;
export const TEXT_MAX = 2000;                  // console text: characters per line
export const LINES_MAX = 200;                  // console text: lines per capture
export const RAW_MAX = 8000;                   // console text: the page's own bound per line, before URLs are reduced
export const MATCH_MS = 5000;                  // a new capture gets the context when it lands within 5 s
export const POLL_MS = 2000;                   // how often an open opted-in tab makes the extension look at /api/captures
export const SENT_KEEP = 200;                  // capture ids remembered as sent (chrome.storage.session)
export const KINDS = ["error", "warn", "log", "info"];
export const SOURCE_TAG = "simplex_mind-console-capture";   // page_hook.js and relay.js carry the same literal
