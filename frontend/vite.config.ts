import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// Plain config. rollup is swapped for @rollup/wasm-node through the
// "overrides" block in package.json (Smart App Control blocks native rollup).
export default defineConfig({
  plugins: [react(), tailwindcss()],
});
