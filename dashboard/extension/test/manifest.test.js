import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { test } from "node:test";

const dir = new URL("../", import.meta.url);
const manifest = JSON.parse(readFileSync(new URL("manifest.json", dir), "utf8"));

test("Manifest V3 with the permissions the brief names, the dashboard's hosts and per-origin opt-in", () => {
  assert.equal(manifest.manifest_version, 3);
  assert.deepEqual(manifest.permissions, ["storage", "scripting", "webRequest", "tabs", "activeTab", "alarms"]);
  assert.deepEqual(manifest.host_permissions, ["http://127.0.0.1/*", "http://localhost/*"]);
  assert.deepEqual(manifest.optional_host_permissions, ["<all_urls>"]);
  assert.equal(manifest.commands["send-to-newest"].suggested_key.default, "Ctrl+Shift+Y");
  assert.equal(manifest.background.type, "module");
});

test("every file the manifest and the worker name exists", () => {
  const files = [manifest.background.service_worker, manifest.action.default_popup, manifest.options_ui.page,
                 "page_hook.js", "relay.js", "popup.js", "options.js", "ui.css"];
  for (const f of files) assert.ok(existsSync(new URL(f, dir)), f);
  const worker = readFileSync(new URL("background.js", dir), "utf8");
  for (const f of ["page_hook.js", "relay.js"]) assert.ok(worker.includes(`"${f}"`), f);
});
