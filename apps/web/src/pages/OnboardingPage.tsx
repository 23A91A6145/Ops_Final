import { ROLE_ORDER, type Role, type TokenDelivery } from "@ops/contracts";
import { formatDateTime } from "@ops/shared";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Badge, Button, Card, PageHeader, Select, TextInput } from "../components/ui";
import { api, ensureCsrf, queryKeys } from "../lib/api";
import { useToast } from "../lib/toast-context";

const RANK: Record<Role, number> = { viewer: 0, developer: 1, admin: 2, owner: 3 };

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "request failed";
}

function AuthCard() {
  const queryClient = useQueryClient();
  const { notify } = useToast();
  const auth = useQuery({ queryKey: queryKeys.auth, queryFn: () => api.authStatus() });
  const [mode, setMode] = useState<"login" | "recover">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [resetToken, setResetToken] = useState("");
  const [notice, setNotice] = useState<string | null>(null);

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: queryKeys.auth });
    void queryClient.invalidateQueries({ queryKey: ["auth"] });
  };

  const login = useMutation({
    mutationFn: () => api.login({ email, password }),
    onSuccess: () => {
      setNotice(null);
      notify("Signed in.", { tone: "ok" });
      refresh();
    },
  });

  const signup = useMutation({
    mutationFn: () => api.signup({ email, password }),
    onSuccess: () => {
      setNotice(null);
      notify("Owner account created.", { tone: "ok" });
      refresh();
    },
  });

  const recover = useMutation({
    mutationFn: () => api.requestPasswordReset(email),
    onSuccess: () => {
      setNotice(
        "If the account exists, reset instructions were issued. Locally, run ops auth reset --email <email>.",
      );
      notify("Reset request accepted.", { tone: "info" });
    },
  });

  const reset = useMutation({
    mutationFn: () => api.resetPassword(resetToken, password),
    onSuccess: () => {
      setMode("login");
      setPassword("");
      setNotice("Password updated. Sign in with the new password.");
      notify("Password updated.", { tone: "ok" });
    },
  });

  const hasUsers = auth.data?.has_users ?? true;

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (mode === "recover") {
      recover.mutate();
      return;
    }
    if (hasUsers) {
      login.mutate();
    } else {
      signup.mutate();
    }
  };

  const error = login.error ?? signup.error ?? recover.error ?? reset.error;
  const cardTitle =
    mode === "recover" ? "Reset your password" : hasUsers ? "Sign in" : "Create the owner account";
  const cardDescription =
    mode === "recover"
      ? "Request a reset token for your email, then choose a new password. If delivery is off, run ops auth reset locally."
      : hasUsers
        ? "Use the account created during first run. Sessions use an HttpOnly cookie and CSRF token."
        : "This is the first account. It becomes the workspace owner and can invite the rest of the team.";

  return (
    <Card
      title={cardTitle}
      description={cardDescription}
      className="w-full"
    >
      <form className="space-y-3" onSubmit={submit}>
        <TextInput
          label="Email"
          type="email"
          autoComplete="email"
          required
          value={email}
          onChange={(event) => setEmail(event.target.value)}
        />
        {mode === "login" ? (
          <TextInput
            label="Password"
            type="password"
            autoComplete={hasUsers ? "current-password" : "new-password"}
            minLength={hasUsers ? undefined : 10}
            hint={hasUsers ? undefined : "At least 10 characters. Stored as a salted hash on this machine."}
            required
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        ) : null}

        {mode === "recover" ? (
          <>
            <Button size="sm" onClick={() => recover.mutate()} disabled={recover.isPending || !email}>
              Request reset
            </Button>
            <TextInput
              label="Reset token"
              value={resetToken}
              onChange={(event) => setResetToken(event.target.value)}
            />
            <TextInput
              label="New password"
              type="password"
              autoComplete="new-password"
              minLength={10}
              hint="At least 10 characters."
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
            <Button
              size="sm"
              onClick={() => reset.mutate()}
              disabled={reset.isPending || !resetToken || !password}
            >
              Reset password
            </Button>
          </>
        ) : (
          <Button
            type="submit"
            variant="primary"
            disabled={login.isPending || signup.isPending || !email || !password}
          >
            {hasUsers ? "Sign in" : "Create owner account"}
          </Button>
        )}

        <div className="flex flex-wrap gap-3 text-xs">
          {hasUsers ? (
            <button
              type="button"
              className="font-medium text-ops-accent hover:underline"
              onClick={() => {
                setMode(mode === "recover" ? "login" : "recover");
                setNotice(null);
                setPassword("");
              }}
            >
              {mode === "recover" ? "Back to sign in" : "Forgot password?"}
            </button>
          ) : null}
        </div>

        {error ? (
          <p role="alert" className="rounded-ops border border-ops-danger/40 bg-ops-danger/10 px-3 py-2 text-xs text-ops-danger">
            {errorMessage(error)}
          </p>
        ) : null}
        {notice ? (
          <p className="rounded-ops border border-ops-border bg-ops-alt px-3 py-2 text-xs text-ops-muted">
            {notice}
          </p>
        ) : null}
      </form>
    </Card>
  );
}

function AccountCard({ onDeleted }: { onDeleted: () => void }) {
  const queryClient = useQueryClient();
  const { notify } = useToast();
  const auth = useQuery({ queryKey: queryKeys.auth, queryFn: () => api.authStatus() });
  const user = auth.data?.user ?? null;
  const [token, setToken] = useState("");
  const [password, setPassword] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [delivery, setDelivery] = useState<TokenDelivery | null>(null);

  const verifyRequest = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api.requestEmailVerification();
    },
    onSuccess: (result) => setDelivery(result),
  });

  const verifyConfirm = useMutation({
    mutationFn: () => api.confirmEmailVerification(token),
    onSuccess: () => {
      setToken("");
      setDelivery(null);
      notify("Email verified.", { tone: "ok" });
      void queryClient.invalidateQueries({ queryKey: queryKeys.auth });
    },
  });

  const deleteAccount = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api.deleteAccount(password);
    },
    onSuccess: () => {
      setPassword("");
      notify("Account deleted.", { tone: "warn" });
      queryClient.clear();
      onDeleted();
    },
  });

  const logout = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api.logout();
    },
    onSuccess: () => {
      notify("Signed out of this browser session.", { tone: "ok" });
      queryClient.clear();
      onDeleted();
    },
  });

  if (!user) {
    return null;
  }

  return (
    <Card
      title="Your account"
      description="Email verification, session, and workspace membership."
      actions={
        <Button size="sm" onClick={() => logout.mutate()} disabled={logout.isPending}>
          Sign out
        </Button>
      }
    >
      <dl className="grid gap-3 text-sm sm:grid-cols-2">
        <div className="rounded-ops border border-ops-border bg-ops-alt/60 px-3 py-2">
          <dt className="text-xs text-ops-muted">Email</dt>
          <dd className="mt-0.5 truncate font-medium">{user.email}</dd>
        </div>
        <div className="rounded-ops border border-ops-border bg-ops-alt/60 px-3 py-2">
          <dt className="text-xs text-ops-muted">Role</dt>
          <dd className="mt-0.5">
            <Badge tone={user.role === "owner" ? "accent" : "muted"}>{user.role}</Badge>
          </dd>
        </div>
        <div className="rounded-ops border border-ops-border bg-ops-alt/60 px-3 py-2">
          <dt className="text-xs text-ops-muted">Workspace</dt>
          <dd className="mt-0.5 truncate font-mono text-xs">{user.workspace_id ?? "—"}</dd>
        </div>
        <div className="rounded-ops border border-ops-border bg-ops-alt/60 px-3 py-2">
          <dt className="text-xs text-ops-muted">Email verified</dt>
          <dd className="mt-0.5">
            <Badge tone={user.email_verified ? "ok" : "warn"}>
              {user.email_verified ? "verified" : "unverified"}
            </Badge>
          </dd>
        </div>
      </dl>

      {!user.email_verified ? (
        <div className="mt-3 space-y-2 border-t border-ops-border pt-3">
          <div className="flex flex-wrap gap-2">
            <Button size="sm" onClick={() => verifyRequest.mutate()} disabled={verifyRequest.isPending}>
              Send verification token
            </Button>
          </div>
          {delivery?.token ? (
            <p className="break-all rounded-ops border border-ops-border bg-ops-alt p-2 text-xs">
              Local verify token: <code>{delivery.token}</code>
            </p>
          ) : null}
          <div className="flex flex-wrap items-end gap-2">
            <TextInput
              label="Verification token"
              value={token}
              onChange={(event) => setToken(event.target.value)}
            />
            <Button
              size="sm"
              onClick={() => verifyConfirm.mutate()}
              disabled={verifyConfirm.isPending || !token}
            >
              Confirm
            </Button>
          </div>
        </div>
      ) : null}

      <div className="mt-3 space-y-2 border-t border-ops-border pt-3">
        {confirming ? (
          <>
            <TextInput
              label="Confirm with your password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
            <div className="flex gap-2">
              <Button
                variant="danger"
                size="sm"
                onClick={() => deleteAccount.mutate()}
                disabled={deleteAccount.isPending || !password}
              >
                Delete account
              </Button>
              <Button size="sm" onClick={() => setConfirming(false)}>
                Cancel
              </Button>
            </div>
          </>
        ) : (
          <Button variant="danger" size="sm" onClick={() => setConfirming(true)}>
            Delete account
          </Button>
        )}
        {deleteAccount.error ? (
          <p className="text-xs text-ops-danger">{errorMessage(deleteAccount.error)}</p>
        ) : null}
      </div>
    </Card>
  );
}

function MembersCard({ role }: { role: Role }) {
  const queryClient = useQueryClient();
  const { notify } = useToast();
  const members = useQuery({ queryKey: queryKeys.members, queryFn: () => api.members() });
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [inviteRole, setInviteRole] = useState<Role>("viewer");

  const assignable = ROLE_ORDER.filter((candidate) => RANK[candidate] <= RANK[role]);
  const canManage = RANK[role] >= RANK.admin;

  const invite = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api.inviteMember({ email, password, role: inviteRole });
    },
    onSuccess: () => {
      setEmail("");
      setPassword("");
      notify("Member invited.", { tone: "ok" });
      void queryClient.invalidateQueries({ queryKey: queryKeys.members });
      void queryClient.invalidateQueries({ queryKey: ["auth"] });
    },
  });

  const updateRole = useMutation({
    mutationFn: async ({ userId, next }: { userId: string; next: Role }) => {
      await ensureCsrf();
      return api.updateMemberRole(userId, { role: next });
    },
    onSuccess: () => {
      notify("Member role updated.", { tone: "ok" });
      void queryClient.invalidateQueries({ queryKey: queryKeys.members });
      void queryClient.invalidateQueries({ queryKey: queryKeys.auth });
    },
  });

  if (!canManage) {
    return null;
  }

  return (
    <Card
      title="Workspace members"
      description="Admins invite members and change roles. Owners are protected from removal by hierarchy."
    >
      {members.isLoading ? (
        <p className="text-sm text-ops-muted">Loading members…</p>
      ) : members.isError ? (
        <p className="text-sm text-ops-danger">{errorMessage(members.error)}</p>
      ) : (
        <ul className="divide-y divide-ops-border text-sm">
          {(members.data?.members ?? []).map((member) => (
            <li key={member.id} className="flex flex-wrap items-center gap-2 py-2">
              <span className="min-w-0 flex-1 truncate">
                {member.email}
                {member.email_verified ? null : (
                  <span className="ml-2">
                    <Badge tone="warn">unverified</Badge>
                  </span>
                )}
              </span>
              <Select
                aria-label={`Role for ${member.email}`}
                value={member.role}
                disabled={updateRole.isPending}
                onChange={(event) =>
                  updateRole.mutate({ userId: member.id, next: event.target.value as Role })
                }
              >
                {assignable.map((candidate) => (
                  <option key={candidate} value={candidate}>
                    {candidate}
                  </option>
                ))}
                {assignable.includes(member.role) ? null : (
                  <option value={member.role}>{member.role}</option>
                )}
              </Select>
            </li>
          ))}
        </ul>
      )}

      <form
        className="mt-3 grid gap-2 border-t border-ops-border pt-3 sm:grid-cols-2"
        onSubmit={(event) => {
          event.preventDefault();
          invite.mutate();
        }}
      >
        <TextInput
          label="Member email"
          type="email"
          required
          value={email}
          onChange={(event) => setEmail(event.target.value)}
        />
        <TextInput
          label="Temporary password"
          type="password"
          autoComplete="new-password"
          required
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
        <Select
          label="Role"
          value={inviteRole}
          onChange={(event) => setInviteRole(event.target.value as Role)}
        >
          {assignable.map((candidate) => (
            <option key={candidate} value={candidate}>
              {candidate}
            </option>
          ))}
        </Select>
        <div className="flex items-end">
          <Button
            type="submit"
            variant="primary"
            size="sm"
            disabled={invite.isPending || !email || !password}
          >
            Invite member
          </Button>
        </div>
        {invite.error ? (
          <p className="text-xs text-ops-danger sm:col-span-2">{errorMessage(invite.error)}</p>
        ) : null}
        {updateRole.error ? (
          <p className="text-xs text-ops-danger sm:col-span-2">{errorMessage(updateRole.error)}</p>
        ) : null}
      </form>
    </Card>
  );
}

function AuditCard({ role }: { role: Role }) {
  const audit = useQuery({
    queryKey: queryKeys.audit,
    queryFn: () => api.audit(25),
    enabled: RANK[role] >= RANK.admin,
  });

  if (RANK[role] < RANK.admin) {
    return null;
  }

  return (
    <Card title="Recent audit events" description="Workspace-scoped auth and membership changes.">
      {audit.isLoading ? (
        <p className="text-sm text-ops-muted">Loading audit log…</p>
      ) : audit.isError ? (
        <p className="text-sm text-ops-danger">{errorMessage(audit.error)}</p>
      ) : (audit.data?.events.length ?? 0) === 0 ? (
        <p className="text-sm text-ops-muted">No events recorded yet.</p>
      ) : (
        <ul className="space-y-1 text-xs">
          {audit.data?.events.map((event) => (
            <li key={event.id} className="flex flex-wrap justify-between gap-2">
              <span className="font-medium">{event.action}</span>
              <span className="text-ops-muted">
                {formatDateTime(event.created_at)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

export function OnboardingPage() {
  const auth = useQuery({ queryKey: queryKeys.auth, queryFn: () => api.authStatus() });
  const user = auth.data?.user ?? null;

  return (
    <div>
      <PageHeader
        title="Onboarding"
        description="Create the local owner account, verify email, and manage workspace roles. Sessions stay on this machine; provider keys are encrypted server-side."
        actions={
          <Badge tone={user ? "ok" : "accent"}>{user ? "Signed in" : "First run"}</Badge>
        }
      />

      {auth.isLoading ? (
        <p className="text-sm text-ops-muted">Checking account state…</p>
      ) : auth.isError ? (
        <p className="text-sm text-ops-danger">
          Could not reach the gateway. Start it with `ops start`.
        </p>
      ) : user ? (
        <div className="grid gap-4 lg:grid-cols-2">
          <AccountCard
            onDeleted={() => {
              void auth.refetch();
            }}
          />
          <MembersCard role={user.role} />
          <AuditCard role={user.role} />
        </div>
      ) : (
        <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_340px]">
          <AuthCard />
          <aside className="ops-card p-5">
            <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-ops-accent">
              Local by default
            </p>
            <h2 className="mt-1.5 text-base font-semibold tracking-tight">What signing in unlocks</h2>
            <ul className="mt-3 space-y-3 text-sm">
              <li>
                <p className="font-medium">Owner workspace</p>
                <p className="mt-0.5 text-xs leading-relaxed text-ops-muted">
                  One local account owns tasks, runs, saved workflows, and settings. Invite teammates later by role.
                </p>
              </li>
              <li>
                <p className="font-medium">Encrypted provider keys</p>
                <p className="mt-0.5 text-xs leading-relaxed text-ops-muted">
                  Keys are stored server-side in the OS keyring or encrypted keystore and never in the browser.
                </p>
              </li>
              <li>
                <p className="font-medium">Cookie session + CSRF</p>
                <p className="mt-0.5 text-xs leading-relaxed text-ops-muted">
                  Sessions use an HttpOnly cookie with a CSRF token on every mutating request.
                </p>
              </li>
            </ul>
          </aside>
        </div>
      )}
    </div>
  );
}
