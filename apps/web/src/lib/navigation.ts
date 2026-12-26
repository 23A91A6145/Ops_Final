import { ROUTES, type AppRoute } from "@ops/contracts";

export const NAV_GROUPS: Array<{ label: string; routes: AppRoute[] }> = [
  {
    label: "Workspace",
    routes: ["home", "projects", "workspace", "session", "mission", "agents", "workflows"],
  },
  {
    label: "AI Intelligence",
    routes: ["router", "models", "providers", "benchmarks", "research"],
  },
  {
    label: "Operations",
    routes: ["quota", "insights", "memory", "settings", "security"],
  },
];

export const AUX_ROUTES: AppRoute[] = ["planner", "extensions", "onboarding"];

export const NAV_ORDER: AppRoute[] = [
  ...NAV_GROUPS.flatMap((group) => group.routes),
  ...AUX_ROUTES,
];

export const ROUTE_ALIASES: Record<string, string> = {
  "/mission": ROUTES.mission.hash,
  "/session": ROUTES.session.hash,
  "/quota": ROUTES.quota.hash,
  "/router": ROUTES.router.hash,
  "/insights": ROUTES.insights.hash,
};

const APPLE_PLATFORM = /Mac|iPhone|iPad|iPod/.test(
  typeof navigator === "undefined" ? "" : navigator.platform,
);

export const SHORTCUT_LABEL = APPLE_PLATFORM ? "⌘ K" : "Ctrl K";

export interface TrailItem {
  label: string;
  to?: string;
}

export function routeTrail(pathname: string): TrailItem[] {
  const entry = (Object.entries(ROUTES) as Array<[AppRoute, (typeof ROUTES)[AppRoute]]>).find(
    ([, route]) => route.hash === pathname,
  );
  if (!entry) {
    return [{ label: "Ops Studio", to: "/" }, { label: "Page not found" }];
  }
  const [key, route] = entry;
  if (key === "home") {
    return [{ label: "Home" }];
  }
  const group = NAV_GROUPS.find((candidate) => candidate.routes.includes(key));
  return [
    { label: "Ops Studio", to: "/" },
    ...(group ? [{ label: group.label }] : []),
    { label: route.title },
  ];
}
