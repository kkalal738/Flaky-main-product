import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      // proxy A2A calls so the browser doesn't deal with CORS
      // Default A2A entrypoint: FlakyHunter (orchestrator).
      // It internally calls research_agent via MCP.
      "/a2a": {
        target: "http://localhost:10020",
        changeOrigin: true,
        rewrite: (p) => p.replace(/^\/a2a/, ""),
      },
    },
  },
});
