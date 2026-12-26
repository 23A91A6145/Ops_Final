import { defineConfig, mergeConfig } from "vitest/config";
import viteConfig from "./vite.config.ts";

export default mergeConfig(
  viteConfig,
  defineConfig({
    test: {
      testTimeout: 15_000,
      coverage: {
        provider: "v8",
        reporter: ["text", "json-summary"],
        reportsDirectory: "./coverage",
        include: ["src/**/*.{ts,tsx}"],
        exclude: ["src/test/**", "src/main.tsx", "src/vite-env.d.ts"],
        thresholds: {
          lines: 60,
          statements: 60,
          functions: 55,
          branches: 50,
        },
      },
    },
  }),
);
