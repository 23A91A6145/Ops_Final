import type { Config } from "tailwindcss";

export default {
  content: [
    "./index.html",
    "./src/**/*.{ts,tsx}",
    "../../packages/*/src/**/*.{ts,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        ops: {
          bg: "var(--ops-bg)",
          surface: "var(--ops-surface)",
          alt: "var(--ops-surface-alt)",
          border: "var(--ops-border)",
          text: "var(--ops-text)",
          muted: "var(--ops-muted)",
          accent: "var(--ops-accent)",
          "accent-text": "var(--ops-accent-text)",
          ok: "var(--ops-ok)",
          warn: "var(--ops-warn)",
          danger: "var(--ops-danger)",
        },
      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      borderRadius: {
        ops: "0.75rem",
      },
    },
  },
  plugins: [],
} satisfies Config;
