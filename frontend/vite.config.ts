import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { VitePWA } from "vite-plugin-pwa";

// `npm run build:app` (mode "app") builds the standalone, installable app:
// the simulation runs in the browser and no backend is needed.
export default defineConfig(({ mode }) => ({
  base: mode === "app" || mode === "artifact" ? "./" : "/",
  plugins: [
    react(),
    VitePWA({
      registerType: "autoUpdate",
      disable: mode !== "app",
      includeAssets: ["icon.svg", "apple-touch-icon.png"],
      manifest: {
        name: "SIP Monte Carlo Simulator",
        short_name: "SIP Sim",
        description: "See the range of outcomes for your SIP across 10,000 simulated market paths.",
        theme_color: "#1b64be",
        background_color: "#f6f7f9",
        display: "standalone",
        start_url: ".",
        scope: ".",
        icons: [
          { src: "icon-192.png", sizes: "192x192", type: "image/png" },
          { src: "icon-512.png", sizes: "512x512", type: "image/png" },
          { src: "icon-maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
        ],
      },
      workbox: { globPatterns: ["**/*.{js,css,html,svg,png,webmanifest}"] },
    }),
  ],
  worker: { format: "es" },
  server: { port: 5173, host: true },
  preview: { port: 5173, host: true },
}));
