import type { ThemeName } from "@ops/contracts";
import type { AccentName, Density, MotionPreference } from "@ops/shared";
import { createContext, useContext } from "react";

export interface AppearanceContextValue {
  theme: ThemeName;
  accent: AccentName;
  density: Density;
  motion: MotionPreference;
  setTheme: (theme: ThemeName) => void;
  setAccent: (accent: AccentName) => void;
  setDensity: (density: Density) => void;
  setMotion: (motion: MotionPreference) => void;
  cycleTheme: () => void;
  resetAppearance: () => void;
}

export const AppearanceContext = createContext<AppearanceContextValue | null>(null);

export function useTheme(): AppearanceContextValue {
  const value = useContext(AppearanceContext);
  if (!value) {
    throw new Error("useTheme must be used inside ThemeProvider");
  }
  return value;
}
