import { useQuery } from "@tanstack/react-query";
import { formatDateTime, timeAgo } from "@ops/shared";
import { Link } from "react-router-dom";
import {
  Badge,
  Button,
  Callout,
  Card,
  EmptyState,
  PageHeader,
  Spinner,
  Stat,
} from "../components/ui";
import { api, queryKeys, hasWorkspaceAccess} from "../lib/api";

export function SecurityPage() {
  const auth = useQuery({ queryKey: queryKeys.auth, queryFn: () => api.authStatus() });
  const signedIn = hasWorkspaceAccess(auth.data);
  const user = auth.data?.user ?? null;
  const canAdmin = Boolean(
    signedIn && (user?.is_admin || user?.role === "admin" || user?.role === "owner"),
  );

  const settings = useQuery({
    queryKey: queryKeys.settings,
    queryFn: () => api.settings(),
    enabled: signedIn,
  });
  const members = useQuery({
    queryKey: queryKeys.members,
    queryFn: () => api.members(),
    enabled: canAdmin,
  });
  const audit = useQuery({
    queryKey: queryKeys.audit,
    queryFn: () => api.audit(50),
    enabled: canAdmin,
  });
  const dashboard = useQuery({
    queryKey: queryKeys.dashboard,
    queryFn: () => api.dashboard(),
    enabled: signedIn,
  });

  const privacy = settings.data?.privacy ?? {};
  const mode = settings.data?.mode ?? dashboard.data?.mode ?? "—";
  const gate = settings.data?.gate ?? dashboard.data?.gate ?? {};
  const events = audit.data?.events ?? [];
  const memberRows = members.data?.members ?? [];

  return (
    <div>
      <PageHeader
        eyebrow="Operations"
        title="Security"
        description="Review authentication, role-based access, privacy controls, and workspace audit activity. All data comes from the local gateway."
        actions={
          <Button
            size="sm"
            onClick={() => {
              void auth.refetch();
              void settings.refetch();
              if (canAdmin) {
                void members.refetch();
                void audit.refetch();
              }
              if (signedIn) void dashboard.refetch();
            }}
          >
            Refresh
          </Button>
        }
      />

      {auth.isLoading ? (
        <Spinner label="Checking session" />
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
            <Stat
              label="Session"
              value={signedIn ? "authenticated" : "signed out"}
              hint={signedIn ? `${user?.email ?? "local user"} · ${user?.role ?? "member"}` : "no active session"}
              tone={signedIn ? "ok" : "warn"}
            />
            <Stat
              label="Role"
              value={user?.role ?? "—"}
              hint={canAdmin ? "workspace administration" : "standard workspace member"}
            />
            <Stat
              label="Gate mode"
              value={mode}
              hint={typeof gate.daily_cap_usd === "number" ? `daily cap set` : "server managed"}
            />
            <Stat
              label="Email verified"
              value={signedIn ? (user?.email_verified ? "yes" : "no") : "—"}
              hint="local account verification"
            />
          </div>

          <div className="mt-4 grid gap-4 lg:grid-cols-3">
            <Card
              title="Account & session"
              description="Loopback-scoped cookie session with CSRF headers on mutating requests."
              className="lg:col-span-1"
            >
              {signedIn ? (
                <dl className="space-y-2 text-sm">
                  <div className="flex justify-between gap-3">
                    <dt className="text-ops-muted">Email</dt>
                    <dd className="break-all text-right">{user?.email ?? "—"}</dd>
                  </div>
                  <div className="flex justify-between gap-3">
                    <dt className="text-ops-muted">User id</dt>
                    <dd className="truncate font-mono text-xs">{user?.id ?? "—"}</dd>
                  </div>
                  <div className="flex justify-between gap-3">
                    <dt className="text-ops-muted">Workspace</dt>
                    <dd className="truncate font-mono text-xs">{user?.workspace_id ?? "—"}</dd>
                  </div>
                  <div className="flex justify-between gap-3">
                    <dt className="text-ops-muted">Admin flag</dt>
                    <dd>{user?.is_admin ? "yes" : "no"}</dd>
                  </div>
                  <div className="flex justify-between gap-3">
                    <dt className="text-ops-muted">Last checked</dt>
                    <dd>{timeAgo(auth.dataUpdatedAt)}</dd>
                  </div>
                </dl>
              ) : (
                <EmptyState
                  title="Not signed in"
                  description="Sign in to inspect your workspace session and account security."
                  action={
                    <Link
                      className="inline-flex rounded-ops border border-ops-border bg-ops-alt px-3 py-1.5 text-xs hover:border-ops-accent"
                      to="/onboarding"
                    >
                      Open account
                    </Link>
                  }
                />
              )}
            </Card>

            <Card
              title="Privacy & spend controls"
              description="Server-side settings that gate paid usage, private prompts, and telemetry export."
              className="lg:col-span-2"
            >
              {!signedIn ? (
                <Callout tone="warn" title="Sign in required">
                  <p>
                    <Link className="underline" to="/onboarding">
                      Sign in
                    </Link>{" "}
                    to load server-side privacy settings.
                  </p>
                </Callout>
              ) : settings.isLoading ? (
                <Spinner label="Loading security settings" />
              ) : settings.isError ? (
                <Callout tone="danger" title="Settings unavailable">
                  Could not load privacy settings from the gateway.
                </Callout>
              ) : (
                <dl className="grid gap-2 sm:grid-cols-2">
                  <div className="rounded-ops border border-ops-border bg-ops-alt/70 p-3">
                    <dt className="text-[11px] font-semibold uppercase tracking-wide text-ops-muted">
                      Telemetry opt-in
                    </dt>
                    <dd className="mt-1 text-sm">
                      <Badge tone={privacy.telemetry_opt_in ? "ok" : "warn"}>
                        {privacy.telemetry_opt_in ? "enabled" : "disabled"}
                      </Badge>
                    </dd>
                  </div>
                  <div className="rounded-ops border border-ops-border bg-ops-alt/70 p-3">
                    <dt className="text-[11px] font-semibold uppercase tracking-wide text-ops-muted">
                      Private patterns
                    </dt>
                    <dd className="mt-1 font-mono text-sm">
                      {Array.isArray(privacy.private_patterns) ? privacy.private_patterns.length : 0}
                    </dd>
                  </div>
                  <div className="rounded-ops border border-ops-border bg-ops-alt/70 p-3">
                    <dt className="text-[11px] font-semibold uppercase tracking-wide text-ops-muted">
                      Daily cap
                    </dt>
                    <dd className="mt-1 font-mono text-sm">
                      {typeof gate.daily_cap_usd === "number"
                        ? `$${gate.daily_cap_usd.toFixed(2)}`
                        : "not set"}
                    </dd>
                  </div>
                  <div className="rounded-ops border border-ops-border bg-ops-alt/70 p-3">
                    <dt className="text-[11px] font-semibold uppercase tracking-wide text-ops-muted">
                      Export previews
                    </dt>
                    <dd className="mt-1 text-xs text-ops-muted">
                      Redacted and local; nothing uploads automatically.
                    </dd>
                  </div>
                </dl>
              )}
              <div className="mt-3 flex flex-wrap gap-2">
                <Link
                  className="ops-control inline-flex h-8 items-center rounded-ops border border-ops-border bg-ops-alt px-3 text-xs hover:border-ops-accent"
                  to="/settings"
                >
                  Security settings
                </Link>
                <Link
                  className="ops-control inline-flex h-8 items-center rounded-ops border border-ops-border bg-ops-alt px-3 text-xs hover:border-ops-accent"
                  to="/activity"
                >
                  Activity & exports
                </Link>
              </div>
            </Card>
          </div>

          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            <Card
              title="Workspace members"
              description="Admin-only member directory for role-based access."
              actions={members.data ? <Badge tone="accent">{memberRows.length} members</Badge> : null}
            >
              {!signedIn ? (
                <p className="text-sm text-ops-muted">Sign in to view workspace membership.</p>
              ) : !canAdmin ? (
                <Callout tone="warn" title="Admin role required">
                  Member management is restricted to workspace admins and owners.
                </Callout>
              ) : members.isLoading ? (
                <Spinner label="Loading members" />
              ) : members.isError ? (
                <Callout tone="danger" title="Could not load members">
                  {members.error instanceof Error ? members.error.message : "Unknown error"}
                </Callout>
              ) : memberRows.length === 0 ? (
                <EmptyState title="No members" description="No workspace members were returned." />
              ) : (
                <ul className="space-y-2">
                  {memberRows.map((member) => (
                    <li
                      key={member.id}
                      className="ops-list-row flex flex-wrap items-center justify-between gap-2 rounded-ops border border-ops-border bg-ops-alt/70 p-3"
                    >
                      <div className="min-w-0">
                        <p className="truncate text-sm">{member.email}</p>
                        <p className="font-mono text-[11px] text-ops-muted">{member.id}</p>
                      </div>
                      <div className="flex items-center gap-1.5">
                        <Badge tone={member.role === "owner" ? "accent" : "muted"}>
                          {member.role}
                        </Badge>
                        <Badge tone={member.email_verified ? "ok" : "warn"}>
                          {member.email_verified ? "verified" : "unverified"}
                        </Badge>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </Card>

            <Card
              title="Audit log"
              description="Workspace-scoped authentication and membership changes."
              actions={audit.data ? <Badge tone="accent">{events.length} events</Badge> : null}
            >
              {!signedIn ? (
                <p className="text-sm text-ops-muted">Sign in to view workspace audit events.</p>
              ) : !canAdmin ? (
                <Callout tone="warn" title="Admin role required">
                  Audit history is restricted to workspace admins and owners.
                </Callout>
              ) : audit.isLoading ? (
                <Spinner label="Loading audit log" />
              ) : audit.isError ? (
                <Callout tone="danger" title="Could not load audit log">
                  {audit.error instanceof Error ? audit.error.message : "Unknown error"}
                </Callout>
              ) : events.length === 0 ? (
                <EmptyState title="No audit events" description="Authentication and admin changes appear here." />
              ) : (
                <div className="overflow-x-auto" role="region" aria-label="Audit events" tabIndex={0}>
                  <table className="w-full min-w-[440px] text-left text-xs">
                    <thead className="text-ops-muted">
                      <tr className="border-b border-ops-border">
                        <th scope="col" className="py-2 pr-3 font-medium">Action</th>
                        <th scope="col" className="py-2 pr-3 font-medium">Target</th>
                        <th scope="col" className="py-2 font-medium">When</th>
                      </tr>
                    </thead>
                    <tbody>
                      {events.slice(0, 25).map((event) => (
                        <tr key={event.id} className="border-b border-ops-border/60">
                          <td className="py-2 pr-3 font-mono">{event.action}</td>
                          <td className="py-2 pr-3 font-mono break-all">{event.target ?? "—"}</td>
                          <td className="py-2 text-ops-muted" title={formatDateTime(event.created_at)}>
                            {timeAgo(event.created_at)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          </div>

          <Card
            title="Hardening notes"
            description="Guardrails enforced by the local backend."
            className="mt-4"
          >
            <ul className="list-disc space-y-1 pl-5 text-sm text-ops-muted">
              <li>Loopback-only binding by default; remote exposure requires explicit secure configuration.</li>
              <li>Session cookies are httpOnly and SameSite=Lax; mutating requests require the CSRF token.</li>
              <li>Workspace tools resolve paths within the configured root and run allow-listed terminal commands.</li>
              <li>High-risk diffs and Git mutations pause for explicit approval; no silent paid spend.</li>
            </ul>
          </Card>
        </>
      )}
    </div>
  );
}
