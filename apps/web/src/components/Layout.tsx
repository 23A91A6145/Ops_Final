import { ROUTES, type AppRoute } from "@ops/contracts";
import { useQuery } from "@tanstack/react-query";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { api, isLocalFirstRun, queryKeys } from "../lib/api";
import { AUX_ROUTES, NAV_GROUPS, SHORTCUT_LABEL } from "../lib/navigation";
import {
  persistRailCollapsed,
  persistRailWidth,
  readRailCollapsed,
  readRailWidth,
} from "../lib/layout-storage";
import { Breadcrumbs } from "./Breadcrumbs";
import { CommandPalette } from "./CommandPalette";
import { NotificationMenu } from "./Toaster";
import { ResizableDivider } from "./ResizableDivider";
import { ShortcutsDialog } from "./ShortcutsDialog";
import { UserMenu } from "./UserMenu";
import { WorkspaceSelector } from "./WorkspaceSelector";
import { ChevronLeftIcon, ChevronRightIcon, CloseIcon, MenuIcon, SearchIcon } from "./icons";
import { Button, Kbd } from "./ui";

const SHORT_LABELS: Record<AppRoute, string> = {
  home: "HM",
  projects: "PR",
  workspace: "CW",
  session: "SE",
  mission: "TK",
  agents: "AG",
  workflows: "WF",
  router: "MO",
  models: "MD",
  providers: "PV",
  benchmarks: "BM",
  research: "RE",
  quota: "UQ",
  insights: "AC",
  memory: "MM",
  settings: "ST",
  security: "SC",
  planner: "PL",
  extensions: "EX",
  onboarding: "OB",
};

function Brand({ compact = false }: { compact?: boolean }) {
  return (
    <span className={`flex items-center gap-2.5 ${compact ? "justify-center" : ""}`}>
      <span className="grid h-9 w-9 place-items-center rounded-ops bg-ops-accent text-sm font-bold text-ops-accent-text shadow-[0_8px_20px_-10px_var(--ops-accent)]">
        O
      </span>
      {compact ? null : (
        <span className="min-w-0">
          <span className="block truncate text-sm font-semibold leading-tight">Ops Studio</span>
          <span className="block truncate text-[11px] text-ops-muted">Local control layer</span>
        </span>
      )}
    </span>
  );
}

function NavItems({
  onNavigate,
  collapsed = false,
}: {
  onNavigate?: () => void;
  collapsed?: boolean;
}) {
  const groups = [...NAV_GROUPS, { label: "Utilities", routes: AUX_ROUTES }];
  return (
    <nav aria-label="Primary" className={collapsed ? "space-y-2" : "space-y-4"}>
      {groups.map((group, groupIndex) => (
        <div key={group.label}>
          <p
            className={
              collapsed
                ? "sr-only"
                : "mb-1 px-2 text-[10px] font-semibold uppercase tracking-[0.14em] text-ops-muted"
            }
          >
            {group.label}
          </p>
          {collapsed && groupIndex > 0 ? (
            <div aria-hidden="true" className="mx-auto mb-2 h-px w-7 bg-ops-border" />
          ) : null}
          <ul className="space-y-0.5">
            {group.routes.map((route) => (
              <li key={route}>
                <NavLink
                  to={ROUTES[route].hash}
                  end={route === "home"}
                  onClick={onNavigate}
                  title={`${ROUTES[route].label} — ${ROUTES[route].title}`}
                  data-collapsed={collapsed ? "true" : undefined}
                  className="ops-nav-item block"
                  aria-label={ROUTES[route].label}
                >
                  {collapsed ? (
                    <span aria-hidden="true">{SHORT_LABELS[route]}</span>
                  ) : (
                    ROUTES[route].label
                  )}
                </NavLink>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </nav>
  );
}

export function Layout() {
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [shortcutsOpen, setShortcutsOpen] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [railWidth, setRailWidth] = useState(readRailWidth);
  const [railCollapsed, setRailCollapsed] = useState(readRailCollapsed);
  const location = useLocation();
  const auth = useQuery({ queryKey: queryKeys.auth, queryFn: () => api.authStatus() });
  const firstRun = isLocalFirstRun(auth.data);
  const drawerRef = useRef<HTMLDivElement>(null);
  const drawerCloseRef = useRef<HTMLButtonElement>(null);
  const menuButtonRef = useRef<HTMLButtonElement>(null);
  const restoreFocusRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPaletteOpen((open) => !open);
        return;
      }
      if (event.key !== "?" || paletteOpen || shortcutsOpen || mobileOpen) {
        return;
      }
      const target = event.target;
      if (
        target instanceof HTMLElement &&
        (target.isContentEditable ||
          ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName))
      ) {
        return;
      }
      event.preventDefault();
      setShortcutsOpen(true);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [paletteOpen, shortcutsOpen, mobileOpen]);

  useEffect(() => {
    if (!mobileOpen) {
      return;
    }
    restoreFocusRef.current =
      document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const drawer = drawerRef.current;
    const menuButton = menuButtonRef.current;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const focusables = () =>
      Array.from(
        drawer?.querySelectorAll<HTMLElement>(
          'a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])',
        ) ?? [],
      );
    const timer = window.setTimeout(() => drawerCloseRef.current?.focus(), 0);
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        setMobileOpen(false);
        return;
      }
      if (event.key !== "Tab") {
        return;
      }
      const items = focusables();
      const first = items[0];
      const last = items[items.length - 1];
      if (!first || !last) {
        return;
      }
      const active = document.activeElement;
      if (event.shiftKey && (active === first || !drawer?.contains(active))) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && (active === last || !drawer?.contains(active))) {
        event.preventDefault();
        first.focus();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = previousOverflow;
      if (restoreFocusRef.current && restoreFocusRef.current !== document.body) {
        restoreFocusRef.current.focus();
      } else {
        menuButton?.focus();
      }
    };
  }, [mobileOpen]);

  const title = useMemo(() => {
    return (
      Object.values(ROUTES).find((route) => route.hash === location.pathname)?.title ??
      "Ops Studio"
    );
  }, [location.pathname]);

  useEffect(() => {
    document.title = title === "Ops Studio" ? title : `${title} · Ops Studio`;
  }, [title]);

  const openPalette = () => {
    setMobileOpen(false);
    setPaletteOpen(true);
  };

  const openShortcuts = () => {
    setMobileOpen(false);
    setShortcutsOpen(true);
  };

  const closeShortcuts = useCallback(() => setShortcutsOpen(false), []);

  const changeRailWidth = (next: number) => {
    setRailWidth(next);
    persistRailWidth(next);
  };

  const toggleRail = () => {
    setRailCollapsed((current) => {
      const next = !current;
      persistRailCollapsed(next);
      return next;
    });
  };

  if (firstRun) {
    return (
      <div className="flex min-h-full flex-col" data-testid="first-run-shell">
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50 focus:rounded focus:bg-ops-accent focus:px-3 focus:py-2 focus:text-ops-accent-text"
        >
          Skip to content
        </a>
        <header className="border-b border-ops-border bg-ops-surface/85 backdrop-blur-md">
          <div className="mx-auto flex w-full max-w-[1400px] items-center gap-2 px-4 py-3">
            <Brand />
          </div>
        </header>
        <main id="main" className="min-w-0 flex-1 px-3 py-6 sm:px-5 lg:px-8 lg:py-8">
          <div className="ops-enter mx-auto w-full max-w-[1400px]">
            <Breadcrumbs />
            <Outlet />
          </div>
        </main>
        <footer className="border-t border-ops-border px-4 py-2.5 text-[11px] text-ops-muted">
          <div className="mx-auto w-full max-w-[1400px]">
            Local-first · no paid calls without consent
          </div>
        </footer>
      </div>
    );
  }

  return (
    <div
      className="flex min-h-full flex-col lg:grid"
      style={{
        gridTemplateColumns: `${railCollapsed ? 72 : railWidth}px auto minmax(0, 1fr)`,
      }}
    >
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50 focus:rounded focus:bg-ops-accent focus:px-3 focus:py-2 focus:text-ops-accent-text"
      >
        Skip to content
      </a>

      <aside
        aria-label="Sidebar"
        className="hidden min-w-0 border-r border-ops-border bg-ops-surface/95 lg:flex lg:min-h-screen lg:flex-col"
      >
        <div
          className={`flex items-center border-b border-ops-border py-4 ${
            railCollapsed ? "justify-center px-2" : "justify-between gap-2 px-4"
          }`}
        >
          <Brand compact={railCollapsed} />
          {railCollapsed ? null : (
            <button
              type="button"
              onClick={toggleRail}
              aria-label="Collapse navigation"
              title="Collapse navigation"
              className="ops-control inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-ops border border-ops-border bg-ops-alt text-ops-muted hover:text-ops-text"
            >
              <ChevronLeftIcon className="h-4 w-4" />
            </button>
          )}
        </div>
        {railCollapsed ? (
          <div className="px-2 pt-3">
            <button
              type="button"
              onClick={toggleRail}
              aria-label="Expand navigation"
              title="Expand navigation"
              className="ops-control mx-auto flex h-8 w-8 items-center justify-center rounded-ops border border-ops-border bg-ops-alt text-ops-muted hover:text-ops-text"
            >
              <ChevronRightIcon className="h-4 w-4" />
            </button>
          </div>
        ) : null}
        <div className={`flex-1 overflow-y-auto py-4 ${railCollapsed ? "px-2" : "px-2.5"}`}>
          <NavItems collapsed={railCollapsed} />
        </div>
        {railCollapsed ? null : (
          <div className="border-t border-ops-border px-4 py-3">
            <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-ops-muted">
              Tools
            </p>
            <div className="mt-1.5 flex flex-wrap gap-x-3 gap-y-1 text-xs text-ops-muted">
              <button type="button" onClick={openShortcuts} className="hover:text-ops-text">
                Keyboard shortcuts
              </button>
            </div>
          </div>
        )}
      </aside>

      {!railCollapsed ? (
        <div className="hidden lg:block">
          <ResizableDivider
            orientation="vertical"
            label="Resize navigation rail"
            value={railWidth}
            min={200}
            max={360}
            onChange={changeRailWidth}
          />
        </div>
      ) : (
        <div className="hidden lg:block" aria-hidden="true" />
      )}

      <div className="flex min-w-0 flex-col">
        <header className="sticky top-0 z-30 border-b border-ops-border bg-ops-surface/85 backdrop-blur-md">
          <div className="flex items-center gap-2 px-3 py-2.5 sm:px-4">
            <button
              ref={menuButtonRef}
              type="button"
              className="ops-control inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-ops border border-ops-border bg-ops-alt text-ops-muted hover:text-ops-text lg:hidden"
              aria-label="Menu"
              aria-expanded={mobileOpen}
              onClick={() => setMobileOpen((open) => !open)}
            >
              <MenuIcon className="h-[18px] w-[18px]" />
            </button>
            <p className="min-w-0 flex-1 truncate text-sm font-semibold tracking-tight">{title}</p>
            <WorkspaceSelector />
            <div className="ml-auto flex shrink-0 items-center gap-1.5 sm:gap-2">
              <Button
                variant="secondary"
                size="sm"
                onClick={openPalette}
                aria-label={`Search ${SHORTCUT_LABEL}`}
                className="h-9 whitespace-nowrap px-2 sm:px-2.5"
              >
                <SearchIcon className="h-4 w-4 sm:hidden" />
                <span className="hidden sm:inline">Search</span>{" "}
                <span className="hidden md:inline-flex">
                  <Kbd>{SHORTCUT_LABEL}</Kbd>
                </span>
              </Button>
              <NotificationMenu />
              <UserMenu />
            </div>
          </div>
        </header>

        {mobileOpen ? (
          <div className="fixed inset-0 z-[70] lg:hidden" role="presentation">
            <div
              className="absolute inset-0 bg-black/60"
              onMouseDown={() => setMobileOpen(false)}
              aria-hidden="true"
            />
            <div
              ref={drawerRef}
              role="dialog"
              aria-modal="true"
              aria-label="Navigation"
              className="absolute inset-y-0 left-0 w-72 max-w-[85vw] overflow-y-auto border-r border-ops-border bg-ops-surface p-3 shadow-2xl"
            >
              <div className="mb-3 flex items-center justify-between gap-2">
                <Brand />
                <button
                  ref={drawerCloseRef}
                  type="button"
                  onClick={() => setMobileOpen(false)}
                  className="ops-control inline-flex h-9 w-9 items-center justify-center rounded-ops border border-ops-border bg-ops-alt text-ops-muted hover:text-ops-text"
                  aria-label="Close navigation"
                >
                  <CloseIcon className="h-4 w-4" />
                </button>
              </div>
              <NavItems onNavigate={() => setMobileOpen(false)} />
              <div className="mt-4 border-t border-ops-border pt-3 text-xs text-ops-muted">
                <button
                  type="button"
                  onClick={() => {
                    setMobileOpen(false);
                    setShortcutsOpen(true);
                  }}
                  className="hover:text-ops-text"
                >
                  Keyboard shortcuts
                </button>
              </div>
            </div>
          </div>
        ) : null}

        <main id="main" className="min-w-0 flex-1 px-3 py-6 sm:px-5 lg:px-8 lg:py-8">
          <div className="ops-enter mx-auto w-full max-w-[1400px]">
            <Breadcrumbs />
            <Outlet />
          </div>
        </main>

        <footer className="border-t border-ops-border px-4 py-2.5 text-[11px] text-ops-muted">
          <div className="mx-auto flex w-full max-w-[1400px] items-center justify-between gap-3">
            <span className="truncate">Local-first · no paid calls without consent</span>
            <div className="flex shrink-0 items-center gap-3">
              <button
                type="button"
                onClick={openShortcuts}
                className="hidden hover:text-ops-text sm:inline"
              >
                Keyboard shortcuts
              </button>
              <button
                type="button"
                onClick={openPalette}
                className="hidden hover:text-ops-text sm:inline"
              >
                Command palette
              </button>
            </div>
          </div>
        </footer>
      </div>

      {paletteOpen ? (
        <CommandPalette
          onClose={() => {
            setPaletteOpen(false);
            setMobileOpen(false);
          }}
        />
      ) : null}
      {shortcutsOpen ? <ShortcutsDialog onClose={closeShortcuts} /> : null}
    </div>
  );
}
