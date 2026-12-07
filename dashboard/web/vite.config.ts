import { defineConfig } from "vitest/config";
import type { ProxyOptions } from "vite";
import react from "@vitejs/plugin-react";

// The dashboard server (server/__main__.py). It refuses a Host other than 127.0.0.1:<port> or
// localhost:<port>, and a POST whose Origin is not one of those. Only /api is proxied: the
// X-SM-Token header passes through unchanged. localStorage is per origin, so in dev open
// http://localhost:5173/#token=<token> (the printed link with this host and port).
const SERVER = "http://127.0.0.1:4317";
const DEV_PORT = 5173;
const DEV_ORIGINS = new Set([`http://localhost:${DEV_PORT}`, `http://127.0.0.1:${DEV_PORT}`]);

const toServer: ProxyOptions = {
  target: SERVER,
  // Rewrites Host to 127.0.0.1:4317, which the server accepts; the browser's localhost:5173 it would refuse.
  changeOrigin: true,
  configure: (proxy) => {
    // A POST from this dev page carries Origin localhost:5173; present it as the server's own origin.
    // Any other Origin passes through unchanged, so the server still refuses it.
    proxy.on("proxyReq", (proxyReq, req) => {
      const origin = req.headers.origin;
      if (typeof origin === "string" && DEV_ORIGINS.has(origin)) proxyReq.setHeader("origin", SERVER);
    });
  },
};

export default defineConfig({
  plugins: [react()],
  server: {
    port: DEV_PORT,
    strictPort: true,
    proxy: { "/api": toServer },
  },
  build: { outDir: "dist" },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    exclude: [".work/**", "node_modules/**"],
    // a stylesheet imported with ?raw is read as its text (styles.test.ts); every other one stays empty
    css: { include: [/\.css\?raw$/] },
  },
});
