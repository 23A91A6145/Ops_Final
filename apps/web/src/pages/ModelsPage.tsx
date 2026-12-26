import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ModelSummary, ProviderSummary } from "@ops/contracts";
import { titleCase } from "@ops/shared";
import { useState, type FormEvent } from "react";
import {
  Badge,
  Button,
  Callout,
  Card,
  EmptyState,
  PageHeader,
  Spinner,
  Stat,
  TextInput,
} from "../components/ui";
import { api, ensureCsrf, queryKeys } from "../lib/api";
import { useToast } from "../lib/toast-context";

function capabilityEntries(capabilities: Record<string, boolean>): Array<[string, boolean]> {
  return Object.entries(capabilities).filter(([, value]) => typeof value === "boolean");
}

function capabilityBadges(capabilities: Record<string, boolean>) {
  const entries = capabilityEntries(capabilities);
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

function ProviderKeyForm({
  providerId,
  keyPresent,
}: {
  providerId: string;
  keyPresent: boolean | null;
}) {
  const { notify } = useToast();
  const client = useQueryClient();
  const [key, setKey] = useState("");

  const saveKey = useMutation({
    mutationFn: async () => {
      const trimmed = key.trim();
      if (!trimmed) {
        throw new Error("Enter an API key first.");
      }
      await ensureCsrf();
      return api.updateSettings({ providers: { [providerId]: { api_key: trimmed } } });
    },
    onSuccess: () => {
      setKey("");
      notify(`API key saved for ${providerId}.`, { tone: "ok" });
      void client.invalidateQueries({ queryKey: queryKeys.settings });
      void client.invalidateQueries({ queryKey: queryKeys.providers });
      void client.invalidateQueries({ queryKey: queryKeys.models });
    },
    onError: (error: unknown) => {
      notify(error instanceof Error ? error.message : `Could not save key for ${providerId}.`, {
        tone: "danger",
      });
    },
  });

  const removeKey = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api.updateSettings({ providers: { [providerId]: { remove_key: true } } });
    },
    onSuccess: () => {
      notify(`API key removed for ${providerId}.`, { tone: "ok" });
      void client.invalidateQueries({ queryKey: queryKeys.settings });
      void client.invalidateQueries({ queryKey: queryKeys.providers });
      void client.invalidateQueries({ queryKey: queryKeys.models });
    },
    onError: (error: unknown) => {
      notify(error instanceof Error ? error.message : `Could not remove key for ${providerId}.`, {
        tone: "danger",
      });
    },
  });

  const busy = saveKey.isPending || removeKey.isPending;
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    saveKey.mutate();
  };

  return (
    <form className="mt-3 flex flex-wrap items-end gap-2" onSubmit={submit}>
      <TextInput
        label={`API key for ${providerId}`}
        type="password"
        autoComplete="off"
        placeholder={keyPresent ? "enter a new key to replace" : "paste key"}
        value={key}
        onChange={(event) => setKey(event.target.value)}
        disabled={busy}
        className="min-w-[12rem] flex-1"
      />
      <Button type="submit" size="sm" variant="secondary" disabled={busy || !key.trim()}>
        {saveKey.isPending ? "Saving…" : "Save key"}
      </Button>
      {keyPresent ? (
        <Button
          type="button"
          size="sm"
          variant="danger"
          disabled={busy}
          onClick={() => removeKey.mutate()}
        >
          {removeKey.isPending ? "Removing…" : "Remove key"}
        </Button>
      ) : null}
    </form>
  );
}

function ProviderCard({
  provider,
  keyPresent,
  models,
  canManageKeys,
}: {
  provider: ProviderSummary;
  keyPresent: boolean | null;
  models: ModelSummary[];
  canManageKeys: boolean;
}) {
  return (
    <article className="rounded-ops border border-ops-border bg-ops-alt p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h2 className="truncate text-sm font-semibold">{provider.id}</h2>
          <p className="text-xs text-ops-muted">
            {provider.kind} · {provider.model_count} catalog model{provider.model_count === 1 ? "" : "s"}
          </p>
        </div>
        <div className="flex flex-wrap gap-1">
          <Badge tone={provider.enabled ? "ok" : "danger"}>
            {provider.enabled ? "enabled" : "disabled"}
          </Badge>
          <Badge tone={provider.free ? "accent" : "warn"}>{provider.free ? "free" : "paid"}</Badge>
        </div>
      </div>
      <div className="mt-3">
        <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-ops-muted">
          Declared capabilities
        </p>
        {capabilityBadges(provider.capabilities)}
      </div>
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-ops-muted">
        <span>{models.length} model{models.length === 1 ? "" : "s"} in the registry</span>
        {keyPresent === null ? null : keyPresent ? (
          <Badge tone="ok">key stored</Badge>
        ) : (
          <Badge tone="warn">key missing</Badge>
        )}
      </div>
      {provider.kind === "mock" ? null : canManageKeys ? (
        <ProviderKeyForm providerId={provider.id} keyPresent={keyPresent} />
      ) : (
        <p className="mt-2 text-xs text-ops-muted">
          An admin or owner can save a key above. Keys are encrypted server-side and never returned to this page.
        </p>
      )}
      {models.length > 0 ? (
        <ul className="mt-2 flex flex-wrap gap-1">
          {models.slice(0, 8).map((model) => (
            <li key={model.id} className="rounded bg-ops-bg px-1.5 py-0.5 font-mono text-[11px]">
              {model.id}
            </li>
          ))}
          {models.length > 8 ? (
            <li className="px-1.5 py-0.5 text-[11px] text-ops-muted">
              +{models.length - 8} more
            </li>
          ) : null}
        </ul>
      ) : null}
    </article>
  );
}

function PreferenceToggle({
  modelId,
  preference,
}: {
  modelId: string;
  preference: { enabled: boolean; preferred: boolean; manual: boolean };
}) {
  const { notify } = useToast();
  const client = useQueryClient();

  const setPreference = useMutation({
    mutationFn: async (updates: { enabled?: boolean; preferred?: boolean; manual?: boolean }) => {
      const [providerId, shortModelId] = modelId.split("/", 1) as [string, string];
      return api.setModelPreference(providerId, shortModelId ?? modelId, updates);
    },
    onSuccess: () => {
      notify(`Preference updated for ${modelId}.`, { tone: "ok" });
      void client.invalidateQueries({ queryKey: queryKeys.models });
    },
    onError: (error: unknown) => {
      notify(error instanceof Error ? error.message : `Could not update preference for ${modelId}.`, {
        tone: "danger",
      });
    },
  });

  const busy = setPreference.isPending;

  return (
    <div className="flex flex-wrap items-center gap-2 text-xs">
      <button
        onClick={() => setPreference.mutate({ enabled: !preference.enabled })}
        disabled={busy}
        className="inline-flex items-center gap-1 px-2 py-1 rounded text-xs border border-ops-border"
        title={`Toggle enabled for ${modelId}`}
      >
        <Badge tone={preference.enabled ? "ok" : "danger"}>
          {preference.enabled ? "enabled" : "disabled"}
        </Badge>
      </button>
      <button
        onClick={() => setPreference.mutate({ preferred: !preference.preferred })}
        disabled={busy}
        className="inline-flex items-center gap-1 px-2 py-1 rounded text-xs border border-ops-border"
        title={`Toggle preferred for ${modelId}`}
      >
        <Badge tone={preference.preferred ? "accent" : "muted"}>
          {preference.preferred ? "preferred" : "not preferred"}
        </Badge>
      </button>
      {preference.manual ? (
        <Badge tone="muted">manual</Badge>
      ) : null}
      {busy && <Spinner />}
    </div>
  );
}

export function ModelsPage() {
  const providers = useQuery({
    queryKey: queryKeys.providers,
    queryFn: () => api.providers(),
  });
  const models = useQuery({
    queryKey: queryKeys.models,
    queryFn: () => api.models({ limit: 200 }),
  });
  const settings = useQuery({
    queryKey: queryKeys.settings,
    queryFn: () => api.settings(),
  });
  const auth = useQuery({
    queryKey: queryKeys.auth,
    queryFn: () => api.authStatus(),
  });

  const role = auth.data?.user?.role;
  const canManageKeys = Boolean(
    auth.data?.signed_in && (auth.data.user?.is_admin || role === "admin" || role === "owner"),
  );

  const [searchQuery, setSearchQuery] = useState("");
  const [preferences, setPreferences] = useState<Map<string, { enabled: boolean; preferred: boolean; manual: boolean }>>(
    new Map()
  );

  const providerRows = providers.data?.items ?? [];
  const allModels = models.data?.items ?? [];
  const filteredModels = allModels.filter((model) =>
    model.id.toLowerCase().includes(searchQuery.toLowerCase()) ||
    model.provider.toLowerCase().includes(searchQuery.toLowerCase())
  );
  const enabled = providerRows.filter((row) => row.enabled).length;
  const keyMap = new Map(
    (settings.data?.providers ?? []).map((row) => [row.id ?? row.name ?? "", row.key_present]),
  );
  const keyCount = providerRows.filter((row) => keyMap.get(row.id) === true).length;
  const loading = providers.isLoading || models.isLoading;
  const failed = providers.isError || models.isError;

  return (
    <div>
      <PageHeader
        title="Models"
        description="Browse, search, and manage models across providers. Preferences are persisted and survive catalog refresh."
        actions={
          <>
            <Button
              size="sm"
              onClick={() => {
                void providers.refetch();
                void models.refetch();
                void settings.refetch();
                setPreferences(new Map());
              }}
            >
              Refresh
            </Button>
          </>
        }
      />

      {loading && providerRows.length === 0 ? (
        <Spinner label="Loading providers and models" />
      ) : failed ? (
        <Callout tone="danger" title="Models unavailable">
          Could not load providers or models from the gateway.
        </Callout>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
            <Stat label="Providers" value={providerRows.length} hint={`${enabled} enabled`} />
            <Stat label="Models" value={filteredModels.length} hint="filtered from catalogue" />
            <Stat
              label="Keys present"
              value={keyCount}
              hint={`${providerRows.length - keyCount} missing`}
            />
            <Stat
              label="Free providers"
              value={providerRows.filter((row) => row.free).length}
              hint="listed in provider config"
            />
          </div>

          <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <span className="text-xs font-semibold text-ops-muted">Filter</span>
              <TextInput
                label="Search models"
                placeholder="Search by model name or provider…"
                value={searchQuery}
                onChange={(event) => setSearchQuery(event.target.value)}
                className="w-[220px]"
              />
            </div>
            <p className="text-xs text-ops-muted">
              {filteredModels.length} of {allModels.length} model{allModels.length === 1 ? "" : "s"} shown
            </p>
          </div>

          <Card
            title="Providers"
            description="Provider enablement and declared capabilities from the local configuration."
            className="mt-4"
            actions={<Badge>configuration</Badge>}
          >
            {providerRows.length === 0 ? (
              <EmptyState
                title="No providers configured"
                description="Add providers to ops.yaml, then restart the gateway."
              />
            ) : (
              <div className="grid gap-3 lg:grid-cols-2">
                {providerRows.map((provider) => (
                  <ProviderCard
                    key={provider.id}
                    provider={provider}
                    keyPresent={keyMap.get(provider.id) ?? null}
                    models={allModels.filter((model) => model.provider === provider.id)}
                    canManageKeys={canManageKeys}
                  />
                ))}
              </div>
            )}
          </Card>

          <Card
            title="Model catalogue"
            description="Effective per-model capabilities exposed by /v1/ops/models. Use the toggles to enable/disable or set preferences."
            className="mt-4"
            actions={<Badge tone="accent">{filteredModels.length} models</Badge>}
          >
            {filteredModels.length === 0 ? (
              <EmptyState
                title="No models match filter"
                description="Try clearing the search or probing a provider to populate the catalogue."
              />
            ) : (
              <div
                className="overflow-x-auto focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ops-accent"
                role="region"
                aria-label="Model catalogue table"
                tabIndex={0}
              >
                <table className="w-full min-w-[720px] text-left text-xs">
                  <thead className="text-ops-muted">
                    <tr className="border-b border-ops-border">
                      <th scope="col" className="py-2 pr-3 font-medium">Model</th>
                      <th scope="col" className="py-2 pr-3 font-medium">Provider</th>
                      <th scope="col" className="py-2 pr-3 font-medium">Context</th>
                      <th scope="col" className="py-2 pr-3 font-medium">Pricing / 1K</th>
                      <th scope="col" className="py-2 pr-3 font-medium">Tools</th>
                      <th scope="col" className="py-2 font-medium">Capabilities</th>
                      <th scope="col" className="py-2 pr-3 font-medium">Preferences</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredModels.map((model) => {
                      const pref = preferences.get(model.id);
                      const enabled = pref?.enabled ?? true;
                      const preferred = pref?.preferred ?? false;
                      return (
                        <tr key={model.id} className="border-b border-ops-border/60">
                          <td className="py-2 pr-3 font-mono break-all">
                            {model.id}
                            {model.free ? (
                              <Badge tone="accent">free</Badge>
                            ) : null}
                          </td>
                          <td className="py-2 pr-3">{model.provider}</td>
                          <td className="py-2 pr-3 font-mono">
                            {model.context_window === null
                              ? "—"
                              : model.context_window.toLocaleString()}
                          </td>
                          <td className="py-2 pr-3 font-mono">
                            {model.price_in === null && model.price_out === null
                              ? "—"
                              : `${model.price_in ?? 0} / ${model.price_out ?? 0}`}
                          </td>
                          <td className="py-2 pr-3">
                            <Badge tone={model.tools ? "ok" : "muted"}>
                              {model.tools ? "tools" : "no tools"}
                            </Badge>
                          </td>
                          <td className="py-2">{capabilityBadges(model.capabilities)}</td>
                          <td className="py-2 pr-3">
                            <PreferenceToggle
                              modelId={model.id}
                              preference={{
                                enabled,
                                preferred,
                                manual: pref?.manual ?? false,
                              }}
                            />
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
