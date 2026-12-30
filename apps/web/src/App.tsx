import { ROUTES } from "@ops/contracts";
import { useQuery } from "@tanstack/react-query";
import type { ReactElement } from "react";
import { Link, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Layout } from "./components/Layout";
import { AgentsPage } from "./pages/AgentsPage";
import { BenchmarksPage } from "./pages/BenchmarksPage";
import { ExtensionsPage } from "./pages/ExtensionsPage";
import { HomePage } from "./pages/HomePage";
import { InsightsPage } from "./pages/InsightsPage";
import { MemoryPage } from "./pages/MemoryPage";
import { MissionPage } from "./pages/MissionPage";
import { ModelsPage } from "./pages/ModelsPage";
import { OnboardingPage } from "./pages/OnboardingPage";
import { PlannerPage } from "./pages/PlannerPage";
import { ProjectsPage } from "./pages/ProjectsPage";
import { ProvidersPage } from "./pages/ProvidersPage";
import { QuotaPage } from "./pages/QuotaPage";
import { ResearchPage } from "./pages/ResearchPage";
import { RouterPage } from "./pages/RouterPage";
import { SecurityPage } from "./pages/SecurityPage";
import { SessionPage } from "./pages/SessionPage";
import { SettingsPage } from "./pages/SettingsPage";
import { WorkflowsPage } from "./pages/WorkflowsPage";
import { WelcomePage } from "./pages/WelcomePage";
import { WorkspacePage } from "./pages/WorkspacePage";
import { Spinner } from "./components/ui";
import { api, hasWorkspaceAccess, isLocalFirstRun, queryKeys } from "./lib/api";
import { ROUTE_ALIASES } from "./lib/navigation";
import { WorkspaceProvider } from "./lib/workspace-context";

function RequireAuth({ children }: { children: ReactElement }) {
  const location = useLocation();
  const auth = useQuery({ queryKey: queryKeys.auth, queryFn: () => api.authStatus() });
  if (auth.isLoading) {
    return (
      <div className="flex items-center gap-2 py-10 text-sm text-ops-muted">
        <Spinner />
        <span>Checking session…</span>
      </div>
    );
  }
  if (!hasWorkspaceAccess(auth.data)) {
    return <Navigate to={ROUTES.onboarding.hash} replace state={{ from: location.pathname }} />;
  }
  return children;
}

function protectedPage(element: ReactElement): ReactElement {
  return <RequireAuth>{element}</RequireAuth>;
}

function HomeGate() {
  const auth = useQuery({ queryKey: queryKeys.auth, queryFn: () => api.authStatus() });
  if (isLocalFirstRun(auth.data)) {
    return <WelcomePage />;
  }
  return <HomePage />;
}

export function App() {
  return (
    <WorkspaceProvider>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<HomeGate />} />
          <Route path={ROUTES.projects.hash} element={protectedPage(<ProjectsPage />)} />
          <Route path={ROUTES.workspace.hash} element={protectedPage(<WorkspacePage />)} />
          <Route path={ROUTES.session.hash} element={protectedPage(<SessionPage />)} />
          <Route path={ROUTES.mission.hash} element={protectedPage(<MissionPage />)} />
          <Route path={ROUTES.agents.hash} element={protectedPage(<AgentsPage />)} />
          <Route path={ROUTES.workflows.hash} element={protectedPage(<WorkflowsPage />)} />

          <Route path={ROUTES.router.hash} element={protectedPage(<RouterPage />)} />
          <Route path={ROUTES.models.hash} element={protectedPage(<ModelsPage />)} />
          <Route path={ROUTES.providers.hash} element={protectedPage(<ProvidersPage />)} />
          <Route path={ROUTES.benchmarks.hash} element={protectedPage(<BenchmarksPage />)} />
          <Route path={ROUTES.research.hash} element={protectedPage(<ResearchPage />)} />

          <Route path={ROUTES.quota.hash} element={protectedPage(<QuotaPage />)} />
          <Route path={ROUTES.insights.hash} element={protectedPage(<InsightsPage />)} />
          <Route path={ROUTES.memory.hash} element={protectedPage(<MemoryPage />)} />
          <Route path={ROUTES.settings.hash} element={protectedPage(<SettingsPage />)} />
          <Route path={ROUTES.security.hash} element={protectedPage(<SecurityPage />)} />

          <Route path={ROUTES.planner.hash} element={protectedPage(<PlannerPage />)} />
          <Route path={ROUTES.extensions.hash} element={protectedPage(<ExtensionsPage />)} />
          <Route path={ROUTES.onboarding.hash} element={<OnboardingPage />} />

          {Object.entries(ROUTE_ALIASES).map(([from, to]) => (
            <Route key={from} path={from} element={<Navigate to={to} replace />} />
          ))}

          <Route
            path="*"
            element={
              <div>
                <h1 className="text-2xl font-semibold">Page not found</h1>
                <p className="mt-2 text-sm text-ops-muted">
                  This route does not exist.{" "}
                  <Link className="underline" to="/">
                    Return home
                  </Link>
                  .
                </p>
              </div>
            }
          />
        </Route>
      </Routes>
    </WorkspaceProvider>
  );
}
