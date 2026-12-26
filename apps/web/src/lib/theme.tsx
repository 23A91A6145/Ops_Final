import type { ThemeName } from "@ops/contracts";
import {
  applyAppearance,
  DEFAULT_APPEARANCE,
  nextTheme,
  normalizeAccent,
  normalizeDensity,
  normalizeMotion,
  normalizeTheme,
  type AccentName,
  type Appearance,
  type Density,
  type MotionPreference,
} from "@ops/shared";
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { persistAppearance, readInitialAppearance } from "./appearance-storage";
import { AppearanceContext } from "./theme-context";

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [appearance, setAppearance] = useState<Appearance>(readInitialAppearance);

  useEffect(() => {
    applyAppearance(appearance);
    persistAppearance(appearance);
  }, [appearance]);

  const setTheme = useCallback((theme: ThemeName) => {
    setAppearance((current) => ({ ...current, theme: normalizeTheme(theme) }));
  }, []);
  const setAccent = useCallback((accent: AccentName) => {
    setAppearance((current) => ({ ...current, accent: normalizeAccent(accent) }));
  }, []);
  const setDensity = useCallback((density: Density) => {
    setAppearance((current) => ({ ...current, density: normalizeDensity(density) }));
  }, []);
  const setMotion = useCallback((motion: MotionPreference) => {
    setAppearance((current) => ({ ...current, motion: normalizeMotion(motion) }));
  }, []);
  const cycleTheme = useCallback(() => {
    setAppearance((current) => ({ ...current, theme: nextTheme(current.theme) }));
  }, []);
  const resetAppearance = useCallback(() => {
    setAppearance(DEFAULT_APPEARANCE);
  }, []);

  const value = useMemo(
    () => ({
      ...appearance,
      setTheme,
      setAccent,
      setDensity,
      setMotion,
      cycleTheme,
      resetAppearance,
    }),
    [appearance, setTheme, setAccent, setDensity, setMotion, cycleTheme, resetAppearance],
  );

  return <AppearanceContext.Provider value={value}>{children}</AppearanceContext.Provider>;
}
