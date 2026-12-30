import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ProviderCheckResponse, ProviderSummary } from "@ops/contracts";
import { titleCase } from "@ops/shared";
import { useState } from "react";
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
import { api, ensureCsrf, queryKeys, hasWorkspaceAccess} from "../lib/api";
import { useToast } from "../lib/toast-context";

type CheckMode = "test" | "probe";

function capabilityBadges(capabilities: Record<string, boolean> | undefined) {
  const entries = Object.entries(capabilities ?? {}).filter(([, value]) => typeof value === "boolean");
  if (entries.length === 0) {
    return <span className="text-xs text-ops-muted">no declared capabilities</span>;
  }
  return (
    <div className="flex flex-wrap gap-1">
      {entries.map(([name, supported]) => (
        <Badge key={name} tone={supported ? "ok" : "muted"}>
          {titleCase(name)}
          {supported ? "" : ": no"}
        </Badge>
      ))}
    </div>
  );
}

function CheckResult({ result }: { result: ProviderCheckResponse }) {
  const failed = result.status === "failed";
  return (
    <div
      className={`mt-3 rounded-ops border p-3 text-xs ${
        failed ? "border-ops-danger/40 bg-ops-danger/5" : "border-ops-ok/40 bg-ops-ok/5"
      }`}
    >
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={result.live ? "accent" : "muted"}>
          {result.live ? "live model-list probe" : "config check"}
        </Badge>
        <Badge tone={failed ? "danger" : result.live && result.status === "ok" ? "ok" : "muted"}>
          {result.status ?? (result.live ? "live" : "checked")}
        </Badge>
        {result.error_kind ? <Badge tone="danger">{result.error_kind}</Badge> : null}
        <span className="text-ops-muted">checked {result.checked}</span>
      </div>
      <p className="mt-2 leading-relaxed text-ops-muted">{result.message || result.note}</p>
      {typeof result.model_count === "number" ? (
        <p className="mt-1 text-ops-muted">
          Models returned: <span className="font-mono">{result.model_count}</span> · written to catalogue:{" "}
          <span className="font-mono">{result.models_written ?? 0}</span>
        </p>
      ) : null}
      {result.models && result.models.length > 0 ? (
        <ul className="mt-2 flex flex-wrap gap-1">
          {result.models.slice(0, 8).map((model) => (
            <li key={model} className="rounded bg-ops-bg px-1.5 py-0.5 font-mono text-[11px]">
              {model}
            </li>
          ))}
          {result.models.length > 8 ? (
            <li className="px-1.5 py-0.5 text-ops-muted">+{result.models.length - 8} more</li>
          ) : null}
        </ul>
      ) : null}
      <p className="mt-2 text-[11px] text-ops-muted">
        No chat completion or paid generation is sent by either check.
      </p>
    </div>
  );
}

function ProviderCard({
  provider,
  canManage,
  busy,
  result,
  onCheck,
}: {
  provider: ProviderSummary;
  canManage: boolean;
  busy: boolean;
  result?: ProviderCheckResponse;
  onCheck: (mode: CheckMode) => void;
}) {
  return (
    <Card
      title={provider.id}
      description={`${provider.kind} · ${provider.model_count} catalog model${provider.model_count === 1 ? "" : "s"}`}
      actions={
        <>
          <Badge tone={provider.enabled ? "ok" : "danger"}>
            {provider.enabled ? "enabled" : "disabled"}
          </Badge>
          <Badge tone={provider.free ? "accent" : "warn"}>{provider.free ? "free" : "paid"}</Badge>
        </>
      }
    >
      <div>
        <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-ops-muted">
          Declared capabilities
        </p>
        {capabilityBadges(provider.capabilities)}
      </div>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        <span className="text-xs text-ops-muted">
          Key presence is reported by configuration; secrets are never returned to the browser.
        </span>
        {canManage ? (
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="secondary" disabled={busy} onClick={() => onCheck("test")}>
              {busy ? "Checking…" : "Check config"}
            </Button>
            <Button
              size="sm"
              variant="primary"
              disabled={busy || !provider.enabled}
              onClick={() => onCheck("probe")}
            >
              Probe models
            </Button>
          </div>
        ) : null}
      </div>
      {!canManage ? (
        <p className="mt-2 text-xs text-ops-muted">
          Provider checks require an admin or owner role.{" "}
          <Link className="underline" to="/models">
            View models and keys
          </Link>
          .
        </p>
      ) : null}
      {result ? <CheckResult result={result} /> : null}
    </Card>
  );
}

export function ProvidersPage() {
  const { notify } = useToast();
  const client = useQueryClient();
  const [results, setResults] = useState<Record<string, ProviderCheckResponse>>({});
  const [pendingKey, setPendingKey] = useState<string | null>(null);

  const auth = useQuery({ queryKey: queryKeys.auth, queryFn: () => api.authStatus() });
  const signedIn = hasWorkspaceAccess(auth.data);
  const role = auth.data?.user?.role;
  const canManage = Boolean(
    signedIn && (auth.data?.user?.is_admin || role === "admin" || role === "owner"),
  );

  const providers = useQuery({
    queryKey: queryKeys.providers,
    queryFn: () => api.providers(),
  });

  const check = useMutation({
    mutationFn: async (input: { name: string; mode: CheckMode }) => {
      await ensureCsrf();
      return input.mode === "test"
        ? api.testProvider(input.name)
        : api.probeProvider(input.name);
    },
    onMutate: (input) => {
      setPendingKey(`${input.name}:${input.mode}`);
    },
    onSuccess: (result, input) => {
      setResults((current) => ({ ...current, [input.name]: result }));
      if (input.mode === "probe") {
        void client.invalidateQueries({ queryKey: queryKeys.models });
        void client.invalidateQueries({ queryKey: queryKeys.providers });
      }
      notify(
        result.status === "failed"
          ? `Probe failed for ${input.name}.`
          : input.mode === "test"
            ? `Configuration checked for ${input.name}.`
            : `Model-list probe completed for ${input.name}.`,
        { tone: result.status === "failed" ? "danger" : "ok" },
      );
    },
    onError: (error: unknown) => {
      notify(error instanceof Error ? error.message : "Provider check failed.", {
        tone: "danger",
      });
    },
    onSettled: () => {
      setPendingKey(null);
    },
  });

  const rows = providers.data?.items ?? [];
  const enabled = rows.filter((row) => row.enabled).length;
  const free = rows.filter((row) => row.free).length;

  return (
    <div>
      <PageHeader
        eyebrow="AI Intelligence"
        title="Providers"
        description="Inspect configured provider capabilities and run configuration checks or live model-list probes. Checks require an admin or owner session and never send chat completions."
        actions={
          <>
            <Button
              size="sm"
              onClick={() => {
                void providers.refetch();
              }}
            >
              Refresh
            </Button>
            <Link
              className="ops-control inline-flex h-8 items-center rounded-ops border border-ops-border bg-ops-alt px-3 text-xs hover:border-ops-accent"
              to="/models"
            >
              Keys & models
            </Link>
          </>
        }
      />

      <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        <Stat
          label="Providers"
          value={providers.isLoading ? "…" : rows.length}
          hint={`${enabled} enabled`}
        />
        <Stat
          label="Free-tier"
          value={providers.isLoading ? "…" : free}
          hint="listed as free in config"
        />
        <Stat
          label="Role"
          value={signedIn ? (role ?? "member") : "signed out"}
          hint={canManage ? "checks enabled" : "read-only view"}
        />
        <Stat
          label="Checks run"
          value={Object.keys(results).length}
          hint="this browser session"
        />
      </div>

      <div className="mt-4">
        {providers.isLoading ? (
          <Spinner label="Loading providers" />
        ) : providers.isError ? (
          <Callout tone="danger" title="Providers unavailable">
            Could not load providers from the gateway.
          </Callout>
        ) : rows.length === 0 ? (
          <EmptyState
            title="No providers configured"
            description="Add providers to ops.yaml, then restart the gateway."
          />
        ) : (
          <div className="grid gap-4 lg:grid-cols-2">
            {rows.map((provider) => {
              const busy = pendingKey?.startsWith(`${provider.id}:`) ?? false;
              return (
                <ProviderCard
                  key={provider.id}
                  provider={provider}
                  canManage={canManage}
                  busy={busy || check.isPending}
                  result={results[provider.id]}
                  onCheck={(mode) => check.mutate({ name: provider.id, mode })}
                />
              );
            })}
          </div>
        )}
      </div>

      <Card
        title="Secret handling"
        description="How provider credentials and probe results are persisted."
        className="mt-4"
      >
        <ul className="list-disc space-y-1 pl-5 text-sm text-ops-muted">
          <li>API keys are stored server-side in the local secret store and never returned by the API.</li>
          <li>Configuration checks are local-only and report key presence, capabilities, and health.</li>
          <li>Live probes request the provider model list only; they do not generate completions or spend tokens.</li>
          <li>
            Add, replace, or remove keys on the{" "}
            <Link className="underline" to="/models">
              Models
            </Link>{" "}
            page.
          </li>
        </ul>
      </Card>
    </div>
  );
}
