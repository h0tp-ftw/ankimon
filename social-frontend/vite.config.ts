import { defineConfig } from "vite";
import { svelte } from "@sveltejs/vite-plugin-svelte";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  base: "./",
  plugins: [svelte(), tailwindcss()],
  build: {
    outDir: "../src/Ankimon/social/web",
    emptyOutDir: true,
    cssCodeSplit: false,
    rollupOptions: {
      output: {
        emptyOutDir: true,
        entryFileNames: "social.js",
        chunkFileNames: "social-[name].js",
        assetFileNames: (asset) =>
          asset.name?.endsWith(".css") ? "social.css" : "assets/[name][extname]",
      },
    },
  },
});
