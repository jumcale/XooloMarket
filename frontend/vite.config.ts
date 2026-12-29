/// <reference types="vitest/config" />
import { readFileSync } from "node:fs";
import { fileURLToPath, URL } from "node:url";

import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// In dev, /api and /media are proxied to FastAPI so the browser sees one origin
// (the refresh cookie and CSRF header then work exactly as they will in production).
const apiTarget = process.env.VITE_API_PROXY_TARGET ?? "http://localhost:8000";

// `npm run preview` serves the build under the production policy, so a page that breaks it fails in
// the browser tests and not on the live site.
const caddyfile = readFileSync(new URL("./Caddyfile", import.meta.url), "utf8");
const csp = /Content-Security-Policy "(.+)"/.exec(caddyfile)?.[1]?.replace(/\{\$\w+\}/g, "");
if (!csp) throw new Error("No Content-Security-Policy in Caddyfile");

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
  server: {
    port: 5173,
    strictPort: true,
    proxy: {
      "/api": { target: apiTarget, changeOrigin: false },
      "/media": { target: apiTarget, changeOrigin: false },
    },
  },
  preview: {
    port: 4173,
    strictPort: true,
    headers: { "Content-Security-Policy": csp },
  },
  test: {
    include: ["src/**/*.test.{ts,tsx}"], // e2e/ belongs to Playwright
    environment: "jsdom",
    globals: true,
    setupFiles: ["./vitest.setup.ts"],
    css: true,
    testTimeout: 20_000,
  },
});
