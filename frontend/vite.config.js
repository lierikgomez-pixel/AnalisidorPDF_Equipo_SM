import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  base: "/dist/",
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "^/api": "http://127.0.0.1:5000",
    },
  },
  build: {
    outDir: "../static/dist",
    emptyOutDir: true,
  },
});
