import { useQuery } from "@tanstack/react-query";
import type { AgentEventRecord } from "@ops/contracts";

import { Link } from "react-router-dom";
import {
  Badge,
  Callout,
  Card,
  EmptyState,
  PageHeader,
  Spinner,
  Stat,
} from "../components/ui";
import { api, queryKeys, hasWorkspaceAccess} from "../lib/api";

const AGENTS = [
  {
    name: "Orchestrator",
    role: "Plans bounded steps, stages file edits, pauses high-risk diffs for approval, saves checkpoints, and resumes safely.",
    entry: { label: "Open Tasks", to: "/tasks" },
    badge: "approval gated",
  },
  {
    name: "Researcher",
    role: "Fetches allow-listed documentation URLs with robots checks, caching, and prompt-injection stripping. Never fetches arbitrary hosts.",
    entry: { label: "Open Research", to: "/research" },
    badge: "allow-list only",
  },
  {
    name: "Planner",
    role: "Estimates per-step tokens and duration, builds a feasible schedule against quota windows, and identifies the paid-approval boundary.",
    entry: { label: "Open Planner", to: "/planner" },
    badge: "estimate only",
  },
  {
    name: "Workspace",
    role: "Reads and edits workspace-bounded files through guarded tools with saved diffs, bubblewrap-sandboxed terminal checks (network off by default), and hook-disabled Git operations.",
    entry: { label: "Open Workspace", to: "/workspace" },
    badge: "sandboxed (fail-closed)",
  },
  {
    name: "SDLC Workflows",
    role: "Connects Requirements, Research, Design, Plan, Build, Test, Review, Approval gates, and planning-only Release Readiness with persisted state.",
    entry: { label: "Open Workflows", to: "/workflows" },
    badge: "release gated",
  },
];

function eventKey(event: AgentEventRecord, index: number): string {
  return `${event.session_id}-${event.kind}-${event.step_index}-${index}`;
}

export function AgentsPage() {
  const auth = useQuery({ queryKey: queryKeys.auth, queryFn: () => api.authStatus() });
  const signedIn = hasWorkspaceAccess(auth.data);
  const dashboard = useQuery({
    queryKey: queryKeys.dashboard,
    queryFn: () => api.dashboard(),
    enabled: signedIn,
  });

  const events = Array.isArray(dashboard.data?.agent_events)
    ? (dashboard.data.agent_events as AgentEventRecord[])
    : [];
  const tasks = Array.isArray(dashboard.data?.tasks) ? (dashboard.data.tasks as unknown[]) : [];
  const approvals = Array.isArray(dashboard.data?.approvals)
    ? (dashboard.data.approvals as unknown[])
    : [];
  const sessions = new Set(events.map((event) => event.session_id).filter(Boolean));

  return (
    <div>
      <PageHeader
        eyebrow="Workspace"
        title="Agents"
        description="The resident agents that power Ops Studio, with the real runtime activity recorded by the local gateway."
        actions={
          <Link
            className="ops-control inline-flex h-8 items-center rounded-ops border border-ops-border bg-ops-alt px-3 text-xs hover:border-ops-accent"
            to="/tasks"
          >
            Start a task
          </Link>
        }
      />

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {AGENTS.map((agent) => (
          <Card key={agent.name} title={agent.name} actions={<Badge tone="accent">{agent.badge}</Badge>}>
            <p className="text-xs leading-relaxed text-ops-muted">{agent.role}</p>
            <Link
              className="mt-3 inline-flex text-xs font-medium text-ops-accent hover:underline"
              to={agent.entry.to}
            >
              {agent.entry.label} →
            </Link>
          </Card>
        ))}
      </div>

      <div className="mt-4 grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        <Stat
          label="Runtime events"
          value={signedIn ? (dashboard.isLoading ? "…" : events.length) : "—"}
          hint="recent workspace-scoped events"
        />
        <Stat
          label="Sessions observed"
          value={signedIn ? (dashboard.isLoading ? "…" : sessions.size) : "—"}
          hint="distinct session ids in events"
        />
        <Stat
          label="Tracked tasks"
          value={signedIn ? (dashboard.isLoading ? "…" : tasks.length) : "—"}
          hint="recent task records"
        />
        <Stat
          label="Pending approvals"
          value={signedIn ? (dashboard.isLoading ? "…" : approvals.length) : "—"}
          hint="high-risk changes to review"
        />
      </div>

      <Card
        title="Runtime activity"
        description="Latest typed orchestrator, routing, approval, and verification events reported by /v1/ops/studio/dashboard."
        className="mt-4"
        actions={
          <Link className="text-xs text-ops-muted hover:text-ops-text" to="/activity">
            Full activity →
          </Link>
        }
      >
        {!signedIn ? (
          <Callout tone="warn" title="Sign in required">
            <p>
              Agent activity is workspace-scoped.{" "}
              <Link className="underline" to="/onboarding">
                Sign in
              </Link>{" "}
              to inspect runtime events.
            </p>
          </Callout>
        ) : dashboard.isLoading ? (
          <Spinner label="Loading agent activity" />
        ) : dashboard.isError ? (
          <Callout tone="danger" title="Agent activity unavailable">
            Could not load the dashboard from the gateway.
          </Callout>
        ) : events.length === 0 ? (
          <EmptyState
            title="No agent events recorded yet"
            description="Run a task or start a mission to record typed runtime events."
            action={
              <Link
                className="inline-flex rounded-ops border border-ops-border bg-ops-alt px-3 py-1.5 text-xs hover:border-ops-accent"
                to="/tasks"
              >
                Open Tasks
              </Link>
            }
          />
        ) : (
          <ul className="space-y-2" aria-label="Agent events">
            {events.slice(0, 30).map((event, index) => (
              <li
                key={eventKey(event, index)}
                className="ops-list-row rounded-ops border border-ops-border bg-ops-alt/70 p-3"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone="accent">{event.agent}</Badge>
                  <Badge>{event.kind}</Badge>
                  <span className="font-mono text-[11px] text-ops-muted">
                    {event.session_id} · step {event.step_index}
                  </span>
                </div>
                <p className="mt-1.5 break-words text-sm">{event.message || event.kind}</p>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
