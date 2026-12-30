import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import {
  ACCENTS,
  THEME_META,
  formatPercent,
  formatUsd,
  timeAgo,
} from "@ops/shared";
import type { AgentEventRecord, ApprovalRecord, TaskRecord } from "@ops/contracts";
import {
  Badge,
  Card,
  EmptyState,
  Kbd,
  PageHeader,
  Progress,
  Spinner,
  Stat,
} from "../components/ui";
import { api, queryKeys, hasWorkspaceAccess} from "../lib/api";
import { SHORTCUT_LABEL } from "../lib/navigation";
import { useTheme } from "../lib/theme-context";
import { useWorkspaceSelection } from "../lib/workspace-context";

const QUICK_LINKS = [
  {
    to: "/workspace",
    title: "Coding Workspace",
    description: "Browse files, edit with Monaco, run terminal commands, and review diffs and Git.",
  },
  {
    to: "/tasks",
    title: "Tasks",
    description: "Start a coding task, follow agent steps, and approve high-risk changes.",
  },
  {
    to: "/optimizer",
    title: "Model Optimizer",
    description: "Compare models on measured tasks and inspect routing decisions and circuits.",
  },
  {
    to: "/research",
    title: "Research",
    description: "Read allow-listed documentation with robots checks, caching, and stripping.",
  },
];

function asArray<T>(value: unknown): T[] {
  return Array.isArray(value) ? (value as T[]) : [];
}

function taskTone(status: string): "ok" | "warn" | "danger" | "muted" {
  const value = status.toLowerCase();
  if (value === "done" || value === "completed") return "ok";
  if (value === "failed" || value === "blocked") return "danger";
  if (value === "in_progress" || value === "running" || value === "pending") return "warn";
  return "muted";
}

function modeLabel(mode: string | undefined): string {
  if (mode === "free_only") return "Free only";
  if (mode === "ask_before_paid") return "Ask before paid";
  if (mode === "paid_allowed") return "Paid allowed";
  return mode ?? "server managed";
}

export function HomePage() {
  const navigate = useNavigate();
  const { theme, accent, density } = useTheme();
  const { selectProject } = useWorkspaceSelection();
  const auth = useQuery({ queryKey: queryKeys.auth, queryFn: () => api.authStatus() });
  const version = useQuery({ queryKey: queryKeys.version, queryFn: () => api.version() });

  const signedIn = hasWorkspaceAccess(auth.data);
  const user = auth.data?.user ?? null;
  const versionLabel = version.data?.version ?? (version.isError ? "unavailable" : "loading…");

  const dashboard = useQuery({
    queryKey: queryKeys.dashboard,
    queryFn: () => api.dashboard(),
    enabled: signedIn,
  });
  const projects = useQuery({
    queryKey: queryKeys.projects(false),
    queryFn: () => api.projects({ limit: 8 }),
    enabled: signedIn,
  });

  const dashboardData = dashboard.data;
  const quotas = dashboardData?.quotas ?? [];
  const providers = dashboardData?.providers ?? [];
  const decisions = dashboardData?.decisions ?? [];
  const circuits = dashboardData?.circuits ?? [];
  const tasks = asArray<TaskRecord>(dashboardData?.tasks);
  const approvals = asArray<ApprovalRecord>(dashboardData?.approvals);
  const agentEvents = asArray<AgentEventRecord>(dashboardData?.agent_events);
  const pendingApprovals = approvals.filter((item) => item.state === "pending");
  const activeTasks = tasks.filter(
    (item) => !["done", "completed", "archived"].includes(item.status.toLowerCase()),
  );
  const savings = dashboardData?.savings ?? {};
  const remainingCap = typeof savings.remaining_cap_usd === "number" ? savings.remaining_cap_usd : null;
  const spentToday = typeof savings.spent_today_usd === "number" ? savings.spent_today_usd : null;
  const projectRows = projects.data?.projects ?? [];
  const availableQuotas = quotas.filter((row) => row.available).length;
  const openCircuits = circuits.filter((row) => row.is_open).length;
  const enabledProviders = providers.filter((row) => row.enabled).length;

  const openProject = (projectId: string, name: string, root: string) => {
    selectProject({ projectId, projectName: name, root: root || "." });
    navigate("/workspace");
  };

  return (
    <div>
      <PageHeader
        eyebrow="Workspace overview"
        title="Home"
        description="Your local control surface for projects, agent tasks, workspace tools, and quota-aware model optimization."
        actions={
          <>
            <Link
              className="ops-control inline-flex h-9 items-center rounded-ops border border-ops-border bg-ops-alt px-3 text-sm hover:border-ops-accent"
              to="/tasks"
            >
              Open Tasks
            </Link>
            <Link
              className="ops-control inline-flex h-9 items-center rounded-ops bg-ops-accent px-3.5 text-sm font-semibold text-ops-accent-text shadow-[0_10px_24px_-14px_var(--ops-accent)] transition-[opacity,transform] hover:opacity-90 active:scale-[0.98]"
              to="/workspace"
            >
              Open Coding Workspace
            </Link>
          </>
        }
      />

      <section className="ops-card ops-surface-tint relative mb-5 overflow-hidden">
        <div className="relative flex flex-wrap items-end justify-between gap-4 p-5 sm:p-6">
          <div className="min-w-0 max-w-2xl">
            <p className="ops-eyebrow">{signedIn ? "Workspace active" : "First run"}</p>
            <h2 className="mt-2 text-xl font-semibold tracking-tight sm:text-2xl">
              {signedIn
                ? `Welcome back${user?.email ? `, ${user.email.split("@")[0]}` : ""}.`
                : "Local-first control, ready when you are."}
            </h2>
            <p className="mt-2 text-sm leading-relaxed text-ops-muted">
              {signedIn
                ? "Continue a task, open a project in the coding workspace, or inspect optimizer, provider, and quota health from one place."
                : "Create the local owner account to unlock workspaces, saved keys, and task history. Nothing leaves this machine without consent."}
            </p>
            <div className="mt-4 flex flex-wrap gap-2">
              <Link
                className="ops-control inline-flex h-9 items-center rounded-ops border border-ops-border bg-ops-alt px-3 text-sm hover:border-ops-accent"
                to={signedIn ? "/sessions" : "/onboarding"}
              >
                {signedIn ? "Open Sessions" : "Create owner account"}
              </Link>
              <Link
                className="ops-control inline-flex h-9 items-center rounded-ops border border-ops-border bg-ops-alt px-3 text-sm hover:border-ops-accent"
                to="/settings"
              >
                Appearance settings
              </Link>
            </div>
          </div>
          <dl className="grid shrink-0 grid-cols-3 gap-x-6 gap-y-2 text-xs sm:text-right">
            <div>
              <dt className="text-ops-muted">Theme</dt>
              <dd className="font-medium">{THEME_META[theme].label}</dd>
            </div>
            <div>
              <dt className="text-ops-muted">Accent</dt>
              <dd className="font-medium">{ACCENTS[accent].label}</dd>
            </div>
            <div>
              <dt className="text-ops-muted">Density</dt>
              <dd className="font-medium capitalize">{density}</dd>
            </div>
          </dl>
        </div>
      </section>

      {signedIn ? (
        dashboard.isLoading && !dashboardData ? (
          <div className="mb-5">
            <Spinner label="Loading workspace overview" />
          </div>
        ) : dashboard.isError ? (
          <Card title="Workspace overview" className="mb-5">
            <p className="text-sm text-ops-danger">
              Dashboard data is unavailable. Start the gateway and refresh this page.
            </p>
          </Card>
        ) : (
          <>
            <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
              <Stat
                label="Active tasks"
                value={activeTasks.length}
                hint={`${tasks.length} recent task${tasks.length === 1 ? "" : "s"} tracked`}
                tone="accent"
              />
              <Stat
                label="Pending approvals"
                value={pendingApprovals.length}
                hint="high-risk changes await review"
                tone={pendingApprovals.length > 0 ? "warn" : "default"}
              />
              <Stat
                label="Projects"
                value={projects.isLoading ? "…" : projectRows.length}
                hint={`${projectRows.filter((row) => row.status === "active").length} active in this workspace`}
              />
              <Stat
                label="Daily cap remaining"
                value={formatUsd(remainingCap)}
                hint={`${modeLabel(dashboardData?.mode)} · spent ${formatUsd(spentToday)}`}
              />
            </div>

            <div className="mt-4 grid gap-4 lg:grid-cols-2">
              <Card
                title="Recent projects"
                description="Workspace-scoped projects ordered by most recent activity."
                actions={
                  <Link className="text-xs text-ops-muted hover:text-ops-text" to="/projects">
                    All projects →
                  </Link>
                }
              >
                {projects.isLoading ? (
                  <Spinner label="Loading projects" />
                ) : projects.isError ? (
                  <p className="text-sm text-ops-muted">Projects are unavailable right now.</p>
                ) : projectRows.length === 0 ? (
                  <EmptyState
                    title="No projects yet"
                    description="Create or import a project to give tasks and coding sessions a persistent root."
                  />
                ) : (
                  <ul className="space-y-2">
                    {projectRows.slice(0, 4).map((project) => (
                      <li
                        key={project.id}
                        className="ops-list-row flex flex-wrap items-center justify-between gap-2 rounded-ops border border-ops-border bg-ops-alt/70 p-3"
                      >
                        <div className="min-w-0">
                          <p className="truncate text-sm font-medium">{project.name}</p>
                          <p className="mt-0.5 truncate font-mono text-[11px] text-ops-muted">
                            {project.root_path} · {timeAgo(project.updated_at)}
                          </p>
                        </div>
                        <div className="flex shrink-0 items-center gap-2">
                          <Badge tone={project.status === "active" ? "ok" : "muted"}>
                            {project.status}
                          </Badge>
                          <button
                            type="button"
                            onClick={() => openProject(project.id, project.name, project.root_path)}
                            className="rounded-ops border border-ops-border px-2 py-1 text-xs text-ops-muted hover:border-ops-accent hover:text-ops-text"
                          >
                            Open
                          </button>
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>

              <Card
                title="Tasks & approvals"
                description="Recent task intake and high-risk changes waiting for a decision."
                actions={
                  <Link className="text-xs text-ops-muted hover:text-ops-text" to="/tasks">
                    Open Tasks →
                  </Link>
                }
              >
                {tasks.length === 0 && pendingApprovals.length === 0 ? (
                  <EmptyState
                    title="No tasks yet"
                    description="Start a coding task to record a plan, steps, verification, and approval gates."
                  />
                ) : (
                  <div className="space-y-3">
                    {pendingApprovals.length > 0 ? (
                      <div className="rounded-ops border border-ops-warn/40 bg-ops-warn/5 p-3">
                        <p className="text-xs font-semibold text-ops-warn">
                          {pendingApprovals.length} pending approval
                          {pendingApprovals.length === 1 ? "" : "s"}
                        </p>
                        <ul className="mt-1.5 space-y-1 text-xs text-ops-muted">
                          {pendingApprovals.slice(0, 2).map((approval) => (
                            <li key={approval.id} className="truncate">
                              {approval.action || "high-risk change"} · {approval.session_id}
                            </li>
                          ))}
                        </ul>
                      </div>
                    ) : null}
                    <ul className="space-y-2">
                      {tasks.slice(0, 4).map((task) => (
                        <li key={task.task_id} className="ops-list-row rounded-ops border border-ops-border p-3">
                          <div className="flex items-start justify-between gap-2">
                            <p className="line-clamp-2 text-sm">{task.text}</p>
                            <Badge tone={taskTone(task.status)}>{task.status}</Badge>
                          </div>
                          <p className="mt-1 font-mono text-[11px] text-ops-muted">
                            {task.task_id} · {task.project_root} · {timeAgo(task.created_at)}
                          </p>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </Card>
            </div>

            <div className="mt-4 grid gap-4 lg:grid-cols-3">
              <Card
                title="Provider health"
                description="Configured providers and whether a key is present server-side."
                actions={
                  <Link className="text-xs text-ops-muted hover:text-ops-text" to="/providers">
                    Providers →
                  </Link>
                }
              >
                {providers.length === 0 ? (
                  <EmptyState
                    title="No providers configured"
                    description="Add providers to ops.yaml, then restart the gateway."
                  />
                ) : (
                  <>
                    <p className="mb-2 text-xs text-ops-muted">
                      {enabledProviders} of {providers.length} providers enabled.
                    </p>
                    <ul className="space-y-2">
                      {providers.slice(0, 5).map((provider) => (
                        <li
                          key={provider.id ?? provider.name}
                          className="flex items-center justify-between gap-2 text-xs"
                        >
                          <span className="truncate font-medium">{provider.id ?? provider.name}</span>
                          <span className="flex items-center gap-1.5">
                            {provider.key_required ? (
                              <Badge tone={provider.key_present ? "ok" : "warn"}>
                                {provider.key_present ? "key set" : "key missing"}
                              </Badge>
                            ) : null}
                            <Badge tone={provider.enabled ? "ok" : "muted"}>
                              {provider.enabled ? "enabled" : "disabled"}
                            </Badge>
                          </span>
                        </li>
                      ))}
                    </ul>
                  </>
                )}
              </Card>

              <Card
                title="Model optimizer"
                description="Quota-aware routing summary from recent decisions and lab runs."
                actions={
                  <Link className="text-xs text-ops-muted hover:text-ops-text" to="/optimizer">
                    Optimizer →
                  </Link>
                }
              >
                <dl className="space-y-2 text-sm">
                  <div className="flex justify-between gap-3">
                    <dt className="text-ops-muted">Mode</dt>
                    <dd>{modeLabel(dashboardData?.mode)}</dd>
                  </div>
                  <div className="flex justify-between gap-3">
                    <dt className="text-ops-muted">Quota rows available</dt>
                    <dd className="font-mono">
                      {availableQuotas} / {quotas.length}
                    </dd>
                  </div>
                  <div className="flex justify-between gap-3">
                    <dt className="text-ops-muted">Recorded decisions</dt>
                    <dd className="font-mono">{decisions.length}</dd>
                  </div>
                  <div className="flex justify-between gap-3">
                    <dt className="text-ops-muted">Open circuits</dt>
                    <dd className="font-mono">{openCircuits}</dd>
                  </div>
                  <div className="flex justify-between gap-3">
                    <dt className="text-ops-muted">Measured comparisons</dt>
                    <dd className="font-mono">{dashboardData?.lab?.length ?? 0}</dd>
                  </div>
                </dl>
                <div className="mt-3 flex flex-wrap gap-3 text-xs">
                  <Link className="text-ops-accent hover:underline" to="/usage">
                    Usage & Quotas
                  </Link>
                  <Link className="text-ops-accent hover:underline" to="/benchmarks">
                    Benchmarks
                  </Link>
                </div>
              </Card>

              <Card
                title="Agent activity"
                description="Recent runtime events across tasks, approvals, and routing."
                actions={
                  <Link className="text-xs text-ops-muted hover:text-ops-text" to="/agents">
                    Agents →
                  </Link>
                }
              >
                {agentEvents.length === 0 ? (
                  <EmptyState
                    title="No agent events recorded"
                    description="Run a task to populate typed orchestrator, approval, and verification events."
                  />
                ) : (
                  <ul className="space-y-2">
                    {agentEvents.slice(0, 4).map((event, index) => (
                      <li
                        key={`${event.session_id}-${event.kind}-${event.step_index}-${index}`}
                        className="rounded-ops border border-ops-border bg-ops-alt/60 p-2.5 text-xs"
                      >
                        <p className="break-words">{event.message || event.kind}</p>
                        <p className="mt-1 text-[11px] text-ops-muted">
                          {event.agent} · {event.kind}
                        </p>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
            </div>

            {quotas.length > 0 ? (
              <Card
                title="Usage overview"
                description="Tracked provider quota windows. Estimates are labelled and reset windows come from limits.yaml."
                className="mt-4"
                actions={
                  <Link
                    className="inline-flex h-8 items-center rounded-ops border border-ops-border px-2.5 text-xs hover:border-ops-accent"
                    to="/usage"
                  >
                    Detailed quotas
                  </Link>
                }
              >
                <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
                  {quotas.slice(0, 6).map((row) => {
                    const used = row.requests_used ?? 0;
                    const limit = row.requests_limit ?? 0;
                    const ratio = limit > 0 ? used / limit : 0;
                    return (
                      <div
                        key={`${row.provider}/${row.model}`}
                        className="rounded-ops border border-ops-border bg-ops-alt/70 p-3"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <p className="truncate text-sm font-medium">{row.model}</p>
                            <p className="text-[11px] text-ops-muted">{row.provider}</p>
                          </div>
                          <Badge tone={row.available ? "ok" : "warn"}>
                            {row.available ? "available" : row.reason || "limited"}
                          </Badge>
                        </div>
                        <div className="mt-2.5">
                          <Progress
                            value={used}
                            max={limit || 100}
                            label={`${row.provider} ${row.model} usage`}
                          />
                        </div>
                        <p className="mt-1.5 font-mono text-[11px] text-ops-muted">
                          {used}
                          {limit ? ` / ${limit}` : ""} requests ·{" "}
                          {formatPercent(ratio, 0)} of tracked window
                        </p>
                      </div>
                    );
                  })}
                </div>
              </Card>
            ) : null}
          </>
        )
      ) : null}

      <div className="mt-5 grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        <Stat
          label="Session"
          value={signedIn ? (user?.email?.split("@")[0] ?? "signed in") : "signed out"}
          hint={
            signedIn
              ? `${user?.role ?? "member"} · ${user?.workspace_id ?? "workspace"}`
              : "cookie session + CSRF"
          }
        />
        <Stat label="Gateway" value={versionLabel} hint="GET /v1/ops/version" />
        <Stat
          label="Appearance"
          value={THEME_META[theme].label}
          hint={`${ACCENTS[accent].label} accent · ${density}`}
        />
        <Stat
          label="Paid spend cap"
          value="Server-managed"
          hint="No silent spend; caps are enforced from server settings"
        />
      </div>

      <div className="mt-6">
        <div className="mb-3 flex items-end justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold tracking-tight">Quick actions</h2>
            <p className="mt-0.5 text-xs text-ops-muted">Jump directly into the primary workspace surfaces.</p>
          </div>
          <Link className="text-xs text-ops-muted hover:text-ops-text" to="/agents">
            Explore agents →
          </Link>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {QUICK_LINKS.map((item) => (
            <Link
              key={item.to}
              to={item.to}
              className="ops-card group block p-4 transition-[border-color,transform] hover:-translate-y-0.5 hover:border-ops-accent"
            >
              <p className="flex items-center justify-between gap-2 text-sm font-semibold">
                {item.title}
                <span
                  aria-hidden="true"
                  className="text-ops-muted transition-colors group-hover:text-ops-accent"
                >
                  →
                </span>
              </p>
              <p className="mt-1 text-xs leading-relaxed text-ops-muted">{item.description}</p>
            </Link>
          ))}
        </div>
      </div>

      <div className="mt-5 grid gap-4 lg:grid-cols-3">
        <Card title="Platform status">
          <ul className="space-y-2.5 text-sm">
            <li className="flex items-center justify-between gap-3">
              <span>React app at /next</span>
              <Badge tone="ok">ready</Badge>
            </li>
            <li className="flex items-center justify-between gap-3">
              <span>Shared contracts + SDK</span>
              <Badge tone="ok">ready</Badge>
            </li>
            <li className="flex items-center justify-between gap-3">
              <span>Auth, roles + workspace settings</span>
              <Badge tone="ok">ready</Badge>
            </li>
            <li className="flex items-center justify-between gap-3">
              <span>Workspace tools + Monaco</span>
              <Badge tone="ok">ready</Badge>
            </li>
            <li className="flex items-center justify-between gap-3">
              <span>Provider keys (server-side)</span>
              <Badge tone="ok">ready</Badge>
            </li>
          </ul>
        </Card>

        <Card title="Session detail">
          {auth.isLoading ? (
            <p className="text-sm text-ops-muted">Checking session…</p>
          ) : auth.isError ? (
            <p className="text-sm text-ops-danger">
              Could not reach the gateway. Start it with `ops start`.
            </p>
          ) : (
            <dl className="space-y-2 text-sm">
              <div className="flex justify-between gap-3">
                <dt className="text-ops-muted">Signed in</dt>
                <dd>{signedIn ? "yes" : "no"}</dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-ops-muted">User</dt>
                <dd className="truncate">{user?.email ?? "—"}</dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-ops-muted">Role</dt>
                <dd>{user?.role ?? "—"}</dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-ops-muted">Workspace</dt>
                <dd className="truncate font-mono text-xs">{user?.workspace_id ?? "—"}</dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-ops-muted">Email verified</dt>
                <dd>{user?.email_verified ? "yes" : "no"}</dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-ops-muted">Checked</dt>
                <dd>{timeAgo(auth.dataUpdatedAt)}</dd>
              </div>
            </dl>
          )}
          <div className="mt-3 flex flex-wrap gap-2 text-sm">
            <Link
              className="ops-control inline-flex h-8 items-center rounded-ops border border-ops-border bg-ops-alt px-3 text-xs hover:border-ops-accent"
              to="/onboarding"
            >
              {signedIn ? "Manage account" : "Sign in or create account"}
            </Link>
            <Link
              className="ops-control inline-flex h-8 items-center rounded-ops border border-ops-border bg-ops-alt px-3 text-xs hover:border-ops-accent"
              to="/security"
            >
              Security overview
            </Link>
          </div>
        </Card>

        <Card title="Keyboard first">
          <p className="text-sm leading-relaxed text-ops-muted">
            Open the command palette with <Kbd>{SHORTCUT_LABEL}</Kbd>. Navigate routes, switch
            themes and accents, and change density without leaving the keyboard.
          </p>
          <div className="mt-4 grid gap-2 text-sm">
            <div className="flex items-center justify-between gap-2 rounded-ops border border-ops-border bg-ops-alt/60 px-3 py-2">
              <span>Command palette</span>
              <Kbd>{SHORTCUT_LABEL}</Kbd>
            </div>
            <div className="flex items-center justify-between gap-2 rounded-ops border border-ops-border bg-ops-alt/60 px-3 py-2">
              <span>Shortcut guide</span>
              <Kbd>?</Kbd>
            </div>
            <Link
              className="ops-control inline-flex h-8 items-center justify-between rounded-ops border border-ops-border bg-ops-alt px-3 text-xs hover:border-ops-accent"
              to="/settings"
            >
              <span>Tune appearance and privacy</span>
              <span aria-hidden="true">→</span>
            </Link>
          </div>
        </Card>
      </div>
    </div>
  );
}
