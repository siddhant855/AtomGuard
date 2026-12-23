import { defineConfig } from "vite";
export default defineConfig({
  build: { outDir: "../atomguard/static", emptyOutDir: true },
  server: {
    host: "127.0.0.1",
    proxy: {
      "/api": "http://127.0.0.1:8000",
      "/audio": "http://127.0.0.1:8000",
    },
  },
});
