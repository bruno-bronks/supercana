import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// Build estático servido pelo próprio servidor Python, na mesma origem da API (ADR-0021).
export default defineConfig({
  plugins: [react()],
  build: {
    outDir: "dist",
    emptyOutDir: true,
    sourcemap: false,
    assetsInlineLimit: 0, // nada de data: URI: a CSP só permite 'self'
    modulePreload: { polyfill: false }, // sem script injetado fora dos arquivos do build
  },
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.{ts,tsx}"],
    restoreMocks: true,
  },
});
