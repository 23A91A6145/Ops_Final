import { describe, expect, it } from "vitest";
import { DEFAULT_THEME, ROUTES, THEMES } from "@ops/contracts";
import {
  ACCENTS,
  ACCENT_ORDER,
  THEME_CYCLE_HINT,
  THEME_META,
  appearanceVariables,
  confidenceLabel,
  formatTokens,
  formatUsd,
  nextTheme,
  normalizeAccent,
  normalizeDensity,
  normalizeMotion,
  normalizeTheme,
} from "@ops/shared";

describe("shared tokens and formatting", () => {
  it("keeps Obsidian as the high-contrast default and first in the cycle", () => {
    expect(DEFAULT_THEME).toBe("obsidian");
    expect(THEMES[0]).toBe("obsidian");
    expect(THEME_META.obsidian.highContrast).toBe(true);
    expect(THEME_CYCLE_HINT.startsWith("Cycle Obsidian")).toBe(true);
    expect(THEME_CYCLE_HINT).toContain("Daylight");
  });

  it("cycles through every theme and normalizes unknown values", () => {
    let current = DEFAULT_THEME;
    const seen = new Set([current]);
    for (let index = 0; index < THEMES.length; index += 1) {
      current = nextTheme(current);
      seen.add(current);
    }
    expect(seen.size).toBe(THEMES.length);
    expect(normalizeTheme("ember")).toBe("ember");
    expect(normalizeTheme("not-a-theme")).toBe("obsidian");
    expect(normalizeTheme(null)).toBe("obsidian");
  });

  it("formats money, tokens, and confidence for humans", () => {
    expect(formatUsd(0)).toBe("$0.00");
    expect(formatUsd(0.0042)).toBe("$0.0042");
    expect(formatTokens(1500)).toBe("1.5K");
    expect(formatTokens(2_500_000)).toBe("2.5M");
    expect(confidenceLabel(0.8)).toBe("high");
    expect(confidenceLabel("50%")).toBe("medium");
    expect(confidenceLabel(null)).toBe("unknown");
  });

  it("applies accent, density, and motion tokens", () => {
    expect(ACCENT_ORDER).toHaveLength(5);
    expect(normalizeAccent("rose")).toBe("rose");
    expect(normalizeAccent("nope")).toBe("blue");
    expect(normalizeDensity("compact")).toBe("compact");
    expect(normalizeDensity(undefined)).toBe("comfortable");
    expect(normalizeMotion("reduced")).toBe("reduced");
    expect(normalizeMotion("fast")).toBe("system");

    const vars = appearanceVariables({
      theme: "obsidian",
      accent: "rose",
      density: "compact",
      motion: "reduced",
    });
    expect(vars["--ops-accent"]).toBe(ACCENTS.rose.color);
    expect(vars["--ops-accent-text"]).toBe(ACCENTS.rose.text);
    expect(vars["--ops-bg"]).toMatch(/^#/);
  });

  it("defines a route for every navigation target", () => {
    expect(Object.keys(ROUTES).sort()).toEqual(
      [
        "agents",
        "benchmarks",
        "extensions",
        "home",
        "insights",
        "memory",
        "mission",
        "models",
        "onboarding",
        "planner",
        "projects",
        "providers",
        "quota",
        "research",
        "router",
        "security",
        "session",
        "settings",
        "workflows",
        "workspace",
      ].sort(),
    );
  });
});
