import {
  normalizeAccent,
  normalizeDensity,
  normalizeMotion,
  normalizeTheme,
  type Appearance,
} from "@ops/shared";

const STORAGE = {
  theme: "ops.theme",
  accent: "ops.accent",
  density: "ops.density",
  motion: "ops.motion",
} as const;

function read(key: string): string | null {
  return typeof localStorage === "undefined" ? null : localStorage.getItem(key);
}

export function readInitialAppearance(): Appearance {
  return {
    theme: normalizeTheme(read(STORAGE.theme)),
    accent: normalizeAccent(read(STORAGE.accent)),
    density: normalizeDensity(read(STORAGE.density)),
    motion: normalizeMotion(read(STORAGE.motion)),
  };
}

export function persistAppearance(appearance: Appearance): void {
  if (typeof localStorage === "undefined") {
    return;
  }
  localStorage.setItem(STORAGE.theme, appearance.theme);
  localStorage.setItem(STORAGE.accent, appearance.accent);
  localStorage.setItem(STORAGE.density, appearance.density);
  localStorage.setItem(STORAGE.motion, appearance.motion);
}
