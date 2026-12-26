import { DEFAULT_THEME, THEMES, type ThemeName } from "@ops/contracts";

export interface ThemeMeta {
  name: ThemeName;
  label: string;
  mode: "dark" | "light";
  highContrast: boolean;
}

export interface ThemeTokens {
  bg: string;
  surface: string;
  surfaceAlt: string;
  border: string;
  text: string;
  muted: string;
  accent: string;
  accentText: string;
  ok: string;
  warn: string;
  danger: string;
}

export const THEME_META: Record<ThemeName, ThemeMeta> = {
  obsidian: { name: "obsidian", label: "Obsidian", mode: "dark", highContrast: true },
  aurora: { name: "aurora", label: "Aurora", mode: "dark", highContrast: false },
  midnight: { name: "midnight", label: "Midnight", mode: "dark", highContrast: false },
  graphite: { name: "graphite", label: "Graphite", mode: "dark", highContrast: false },
  ember: { name: "ember", label: "Ember", mode: "dark", highContrast: false },
  daylight: { name: "daylight", label: "Daylight", mode: "light", highContrast: false },
};

export const THEME_ORDER: readonly ThemeName[] = THEMES;

export const THEME_TOKENS: Record<ThemeName, ThemeTokens> = {
  obsidian: {
    bg: "#07080b",
    surface: "#0e1015",
    surfaceAlt: "#151922",
    border: "#2a3040",
    text: "#f5f7fb",
    muted: "#a6adbd",
    accent: "#7aa2ff",
    accentText: "#06101f",
    ok: "#46d39a",
    warn: "#f3c969",
    danger: "#ff6b81",
  },
  aurora: {
    bg: "#08110f",
    surface: "#0d1b18",
    surfaceAlt: "#122722",
    border: "#25433b",
    text: "#eafff7",
    muted: "#9fc4b8",
    accent: "#5ee7b5",
    accentText: "#03130d",
    ok: "#6ef0b8",
    warn: "#ffd479",
    danger: "#ff7d8f",
  },
  midnight: {
    bg: "#0a0f24",
    surface: "#111834",
    surfaceAlt: "#172046",
    border: "#2b3a6b",
    text: "#eef2ff",
    muted: "#a6b2d8",
    accent: "#8ea6ff",
    accentText: "#070d21",
    ok: "#7ee2b8",
    warn: "#f6cf76",
    danger: "#ff8095",
  },
  graphite: {
    bg: "#101112",
    surface: "#17191b",
    surfaceAlt: "#1f2225",
    border: "#34383d",
    text: "#f2f3f5",
    muted: "#abadb3",
    accent: "#c9d1d9",
    accentText: "#0b0c0d",
    ok: "#8bd5a4",
    warn: "#e8c87a",
    danger: "#f08a97",
  },
  ember: {
    bg: "#130c0a",
    surface: "#1d1310",
    surfaceAlt: "#2a1b16",
    border: "#4a3026",
    text: "#fff3ec",
    muted: "#d3ab98",
    accent: "#ff9a5a",
    accentText: "#1c0a02",
    ok: "#8fd6a0",
    warn: "#ffcf6b",
    danger: "#ff7a6b",
  },
  daylight: {
    bg: "#f7f8fb",
    surface: "#ffffff",
    surfaceAlt: "#eef1f7",
    border: "#d3d9e5",
    text: "#161a22",
    muted: "#57607a",
    accent: "#2f5cff",
    accentText: "#ffffff",
    ok: "#1f8f5f",
    warn: "#9a6b00",
    danger: "#c0353f",
  },
};

export const THEME_CYCLE_HINT = `Cycle ${THEME_ORDER.map((name) => THEME_META[name].label).join(", ")}`;

export function normalizeTheme(value: string | null | undefined): ThemeName {
  if (value && value in THEME_META) {
    return value as ThemeName;
  }
  return DEFAULT_THEME;
}

export function nextTheme(current: ThemeName): ThemeName {
  const index = THEME_ORDER.indexOf(current);
  return THEME_ORDER[(index + 1) % THEME_ORDER.length] ?? DEFAULT_THEME;
}

export function themeVariables(theme: ThemeName): Record<string, string> {
  const tokens = THEME_TOKENS[theme];
  return {
    "--ops-bg": tokens.bg,
    "--ops-surface": tokens.surface,
    "--ops-surface-alt": tokens.surfaceAlt,
    "--ops-border": tokens.border,
    "--ops-text": tokens.text,
    "--ops-muted": tokens.muted,
    "--ops-accent": tokens.accent,
    "--ops-accent-text": tokens.accentText,
    "--ops-ok": tokens.ok,
    "--ops-warn": tokens.warn,
    "--ops-danger": tokens.danger,
  };
}

export function applyTheme(theme: ThemeName, root?: HTMLElement): void {
  const target = root ?? (typeof document === "undefined" ? undefined : document.documentElement);
  if (!target) {
    return;
  }
  target.dataset.theme = theme;
  for (const [key, value] of Object.entries(themeVariables(theme))) {
    target.style.setProperty(key, value);
  }
}

export type AccentName = "blue" | "teal" | "violet" | "amber" | "rose";
export type Density = "comfortable" | "compact";
export type MotionPreference = "system" | "reduced";

export interface AccentMeta {
  name: AccentName;
  label: string;
  color: string;
  text: string;
}

export const ACCENTS: Record<AccentName, AccentMeta> = {
  blue: { name: "blue", label: "Blue", color: "#7aa2ff", text: "#06101f" },
  teal: { name: "teal", label: "Teal", color: "#5ee7b5", text: "#03130d" },
  violet: { name: "violet", label: "Violet", color: "#b79cff", text: "#120726" },
  amber: { name: "amber", label: "Amber", color: "#ffc46b", text: "#1f1200" },
  rose: { name: "rose", label: "Rose", color: "#ff8fb0", text: "#25030f" },
};

export const ACCENT_ORDER: readonly AccentName[] = ["blue", "teal", "violet", "amber", "rose"];
export const DEFAULT_ACCENT: AccentName = "blue";
export const DEFAULT_DENSITY: Density = "comfortable";
export const DEFAULT_MOTION: MotionPreference = "system";

export function normalizeAccent(value: string | null | undefined): AccentName {
  if (value && value in ACCENTS) {
    return value as AccentName;
  }
  return DEFAULT_ACCENT;
}

export function normalizeDensity(value: string | null | undefined): Density {
  return value === "compact" ? "compact" : DEFAULT_DENSITY;
}

export function normalizeMotion(value: string | null | undefined): MotionPreference {
  return value === "reduced" ? "reduced" : DEFAULT_MOTION;
}

export interface Appearance {
  theme: ThemeName;
  accent: AccentName;
  density: Density;
  motion: MotionPreference;
}

export const DEFAULT_APPEARANCE: Appearance = {
  theme: DEFAULT_THEME,
  accent: DEFAULT_ACCENT,
  density: DEFAULT_DENSITY,
  motion: DEFAULT_MOTION,
};

export function appearanceVariables(appearance: Appearance): Record<string, string> {
  const accent = ACCENTS[appearance.accent];
  return {
    ...themeVariables(appearance.theme),
    "--ops-accent": accent.color,
    "--ops-accent-text": accent.text,
  };
}

export function applyAppearance(appearance: Appearance, root?: HTMLElement): void {
  const target = root ?? (typeof document === "undefined" ? undefined : document.documentElement);
  if (!target) {
    return;
  }
  target.dataset.theme = appearance.theme;
  target.dataset.accent = appearance.accent;
  target.dataset.density = appearance.density;
  target.dataset.motion = appearance.motion;
  for (const [key, value] of Object.entries(appearanceVariables(appearance))) {
    target.style.setProperty(key, value);
  }
}
