import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// Built files have fixed names, because the Python server lists every file it may serve.
export default defineConfig({
  base: "/home/",
  plugins: [react(), tailwindcss()],
  server: { proxy: { "/api": "http://localhost:8790", "/fonts": "http://localhost:8790", "/app": "http://localhost:8790" } },
  build: {
    outDir: process.env.PRODROME_UI ?? "../prodrome/ui/home",
    emptyOutDir: true,
    rollupOptions: { output: { entryFileNames: "home.js", chunkFileNames: "[name].js", assetFileNames: "home[extname]", codeSplitting: false } },
  },
});
