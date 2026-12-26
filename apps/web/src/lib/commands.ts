import { ROUTES } from "@ops/contracts";
import { ACCENT_ORDER, THEME_ORDER, titleCase } from "@ops/shared";
import { useCallback, useMemo } from "react";
import { useNavigate } from "react-router-dom";
import { NAV_ORDER } from "./navigation";
import { useTheme } from "./theme-context";
import { useToast } from "./toast-context";

export interface Command {
  id: string;
  label: string;
  hint?: string;
  group: string;
  keywords?: string[];
  run: () => void;
}

export function scoreCommand(query: string, command: Command): number {
  const needle = query.trim().toLowerCase();
  if (!needle) {
    return 1;
  }
  const haystack = [command.label, command.hint ?? "", command.group, ...(command.keywords ?? [])]
    .join(" ")
    .toLowerCase();
  if (haystack.includes(needle)) {
    return 100 - haystack.indexOf(needle);
  }
  let score = 0;
  let cursor = 0;
  for (const char of needle) {
    const found = haystack.indexOf(char, cursor);
    if (found === -1) {
      return 0;
    }
    score += found === cursor ? 3 : 1;
    cursor = found + 1;
  }
  return score;
}

export function useCommands(): Command[] {
  const navigate = useNavigate();
  const { notify } = useToast();
  const { theme, accent, density, cycleTheme, setTheme, setAccent, setDensity, setMotion } =
    useTheme();

  const copyUrl = useCallback(() => {
    if (typeof navigator === "undefined" || !navigator.clipboard) {
      notify("Clipboard is not available in this browser.", { tone: "warn" });
      return;
    }
    void navigator.clipboard
      .writeText(window.location.href)
      .then(() => notify("Current URL copied to the clipboard.", { tone: "ok" }))
      .catch(() => notify("Could not copy the current URL.", { tone: "danger" }));
  }, [notify]);

  return useMemo(() => {
    const routeCommands: Command[] = NAV_ORDER.map((route) => ({
      id: `go-${route}`,
      label: `Go to ${ROUTES[route].title}`,
      hint: ROUTES[route].hash,
      group: "Navigate",
      keywords: [route, ROUTES[route].label],
      run: () => navigate(ROUTES[route].hash),
    }));
    const themeCommands: Command[] = THEME_ORDER.map((name) => ({
      id: `theme-${name}`,
      label: `Theme: ${titleCase(name)}`,
      hint: name === theme ? "current" : undefined,
      group: "Appearance",
      keywords: ["theme", "appearance", "color"],
      run: () => setTheme(name),
    }));
    const accentCommands: Command[] = ACCENT_ORDER.map((name) => ({
      id: `accent-${name}`,
      label: `Accent: ${titleCase(name)}`,
      hint: name === accent ? "current" : undefined,
      group: "Appearance",
      keywords: ["accent", "color"],
      run: () => setAccent(name),
    }));
    return [
      ...routeCommands,
      {
        id: "cycle-theme",
        label: "Cycle theme",
        hint: theme,
        group: "Appearance",
        keywords: ["theme", "next", "cycle"],
        run: cycleTheme,
      },
      ...themeCommands,
      ...accentCommands,
      {
        id: "toggle-density",
        label: density === "compact" ? "Use comfortable density" : "Use compact density",
        group: "Appearance",
        keywords: ["density", "spacing", "compact"],
        run: () => setDensity(density === "compact" ? "comfortable" : "compact"),
      },
      {
        id: "reduce-motion",
        label: "Use reduced motion",
        group: "Accessibility",
        keywords: ["motion", "animation", "reduce"],
        run: () => setMotion("reduced"),
      },
      {
        id: "system-motion",
        label: "Follow system motion",
        group: "Accessibility",
        keywords: ["motion", "animation", "system"],
        run: () => setMotion("system"),
      },
      {
        id: "copy-url",
        label: "Copy current URL",
        group: "Actions",
        keywords: ["copy", "link", "share"],
        run: copyUrl,
      },
    ];
  }, [
    navigate,
    theme,
    accent,
    density,
    cycleTheme,
    setTheme,
    setAccent,
    setDensity,
    setMotion,
    copyUrl,
  ]);
}
