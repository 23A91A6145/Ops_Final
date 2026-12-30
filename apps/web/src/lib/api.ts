import { QueryClient } from "@tanstack/react-query";
import type { AuthStatus } from "@ops/contracts";
import { createOpsClient } from "@ops/sdk";

export function isLocalFirstRun(auth?: AuthStatus | null): boolean {
  return Boolean(auth && !auth.signed_in && !auth.has_users);
}

export function hasWorkspaceAccess(auth?: AuthStatus | null): boolean {
  if (!auth) {
    return false;
  }
  return Boolean(auth.signed_in || !auth.has_users || auth.enabled === false);
}

export const api = createOpsClient();

export async function ensureCsrf(): Promise<void> {
  if (!api.getCsrf()) {
    await api.session().catch(() => undefined);
  }
}

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 15_000,
      refetchOnWindowFocus: false,
    },
  },
});

export const queryKeys = {
  auth: ["auth", "status"] as const,
  version: ["version"] as const,
  health: ["health"] as const,
  settings: ["settings"] as const,
  tasks: ["tasks"] as const,
  decisions: ["decisions"] as const,
  members: ["auth", "members"] as const,
  audit: ["auth", "audit"] as const,
  dashboard: ["dashboard"] as const,
  providers: ["providers"] as const,
  models: ["models"] as const,
  analytics: (days: number) => ["analytics", days] as const,
  reports: (days: number) => ["reports", days] as const,
  exportPreview: ["export-preview"] as const,
  routerLab: ["router", "lab"] as const,
  optimizerDecisions: ["optimizer", "decisions"] as const,
  optimizerEvaluations: ["optimizer", "evaluations"] as const,
  optimizerEvaluationResults: (evalId: string) =>
    ["optimizer", "evaluations", "results", evalId] as const,
  approvals: ["approvals"] as const,
  memory: (root: string) => ["memory", "entries", root] as const,
  memorySessions: ["memory", "sessions"] as const,
  workflows: ["workflows"] as const,
  workflow: (id: string) => ["workflows", "detail", id] as const,
  workflowReadiness: (id: string) => ["workflows", "readiness", id] as const,
  projects: (includeArchived: boolean) => ["projects", includeArchived] as const,
  project: (id: string) => ["projects", "detail", id] as const,
  projectOverview: (id: string) => ["projects", "overview", id] as const,
  checkpoints: (sessionId: string) => ["checkpoints", sessionId] as const,
  agentEvents: (sessionId: string) => ["agent-events", sessionId] as const,
  hubSources: ["hub", "sources"] as const,
  hubStale: ["hub", "stale"] as const,
  hubRuns: ["hub", "runs"] as const,
  hubProvenance: (model: string) => ["hub", "provenance", model] as const,
};
