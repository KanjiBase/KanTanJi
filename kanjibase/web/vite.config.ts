/// <reference types="vitest" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The UI lives under the data server's mount point (/db, see backend/server.py),
// served by the backend itself in production. In development the backend runs
// separately (uvicorn server:app on :8000) and /db/api is proxied to it.
export default defineConfig({
  base: "/db/",
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { "/db/api": "http://localhost:8000" },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
  },
});
