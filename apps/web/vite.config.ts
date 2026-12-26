import { fileURLToPath, URL } from "node:url";
import react from "@vitejs/plugin-react";
import type { ProxyOptions } from "vite";
import { defineConfig } from "vitest/config";

const gateway = process.env.OPS_GATEWAY_URL ?? "http://127.0.0.1:8787";

function proxyTo(target: string): ProxyOptions {
  let reported = false;
  return {
    target,
    changeOrigin: false,
    configure(proxy) {
      proxy.on("error", (error) => {
        if (reported) return;
        reported = true;
        console.error(
          `[ops-web] cannot reach gateway at ${target}: ${error.message}. ` +
            `Start it with ".venv/bin/ops start --mock" or run "npm run dev".`,
        );
      });
      proxy.on("proxyRes", () => {
        reported = false;
      });
    },
  };
}

export default defineConfig({
  base: "/next/",
  plugins: [react()],
  resolve: {
    alias: {
      "@ops/contracts": fileURLToPath(new URL("../../packages/contracts/src/index.ts", import.meta.url)),
      "@ops/shared": fileURLToPath(new URL("../../packages/shared/src/index.ts", import.meta.url)),
      "@ops/sdk": fileURLToPath(new URL("../../packages/sdk/src/index.ts", import.meta.url)),
    },
  },
  server: {
    host: "127.0.0.1",
    port: Number(process.env.OPS_WEB_PORT ?? 5173),
    strictPort: true,
    proxy: {
      "/v1": proxyTo(gateway),
      "/api": proxyTo(gateway),
      "/healthz": proxyTo(gateway),
    },
  },
  preview: {
    host: "127.0.0.1",
    port: Number(process.env.OPS_WEB_PREVIEW_PORT ?? 4173),
    strictPort: true,
  },
  build: {
    outDir: "dist",
    sourcemap: false,
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    css: true,
  },
});
