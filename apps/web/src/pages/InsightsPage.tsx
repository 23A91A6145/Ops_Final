import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { AnalyticsResponse, ReportsResponse } from "@ops/contracts";
import {
  formatPercent,
  formatTokens,
  formatUsd,
  titleCase,
} from "@ops/shared";
import { useState } from "react";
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
import { api, ensureCsrf, queryKeys } from "../lib/api";
import { useToast } from "../lib/toast-context";

const WINDOWS = [7, 30, 90] as const;

function numeric(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function text(value: unknown, fallback = "—"): string {
  return typeof value === "string" && value ? value : fallback;
}

function CalibrationTable({ reports }: { reports: ReportsResponse | undefined }) {
  const metrics = reports?.calibration?.metrics ?? {};
  const entries = Object.entries(metrics).slice(0, 8);
  if (entries.length === 0) {
    return <p className="text-sm text-ops-muted">Calibration appears after verified attempts.</p>;
  }
  return (
    <dl className="grid gap-2 sm:grid-cols-2">
      {entries.map(([key, value]) => (
        <div key={key} className="rounded-ops border border-ops-border bg-ops-alt p-2">
          <dt className="text-[11px] uppercase tracking-wide text-ops-muted">
            {titleCase(key)}
          </dt>
          <dd className="mt-0.5 font-mono text-sm">
            {typeof value === "number" ? value.toFixed(3) : String(value)}
          </dd>
        </div>
      ))}
    </dl>
  );
}

function SuccessTable({ analytics }: { analytics: AnalyticsResponse }) {
  if (analytics.success_by_task_model.length === 0) {
    return (
      <EmptyState
        title="No verified outcomes yet"
        description="Verification results appear after runs with the verifier enabled."
      />
    );
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[520px] text-left text-xs">
        <thead className="text-ops-muted">
          <tr className="border-b border-ops-border">
            <th scope="col" className="py-2 pr-3 font-medium">Task type</th>
            <th scope="col" className="py-2 pr-3 font-medium">Model</th>
            <th scope="col" className="py-2 pr-3 font-medium">Attempts</th>
            <th scope="col" className="py-2 pr-3 font-medium">Successes</th>
            <th scope="col" className="py-2 font-medium">Success rate</th>
          </tr>
        </thead>
        <tbody>
          {analytics.success_by_task_model.map((row) => (
            <tr key={`${row.task_type}/${row.model}`} className="border-b border-ops-border/60">
              <td className="py-2 pr-3">{titleCase(row.task_type)}</td>
              <td className="py-2 pr-3 font-mono break-all">{row.model}</td>
              <td className="py-2 pr-3 font-mono">{row.attempts}</td>
              <td className="py-2 pr-3 font-mono">{row.successes}</td>
              <td className="py-2 font-mono">{formatPercent(row.success_rate, 1)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function SwitchTable({ analytics }: { analytics: AnalyticsResponse }) {
  if (analytics.switches_over_time.length === 0) {
    return (
      <EmptyState
        title="No daily history yet"
        description="Switches and request counts appear here as routed traffic accumulates."
      />
    );
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[420px] text-left text-xs">
        <thead className="text-ops-muted">
          <tr className="border-b border-ops-border">
            <th scope="col" className="py-2 pr-3 font-medium">Date</th>
            <th scope="col" className="py-2 pr-3 font-medium">Requests</th>
            <th scope="col" className="py-2 pr-3 font-medium">Switches</th>
            <th scope="col" className="py-2 font-medium">Sessions</th>
          </tr>
        </thead>
        <tbody>
          {analytics.switches_over_time.map((row) => (
            <tr key={row.date} className="border-b border-ops-border/60">
              <td className="py-2 pr-3 font-mono">{row.date}</td>
              <td className="py-2 pr-3 font-mono">{row.requests ?? 0}</td>
              <td className="py-2 pr-3 font-mono">{row.switches ?? 0}</td>
              <td className="py-2 font-mono">{row.sessions ?? 0}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function QuotaTable({ analytics }: { analytics: AnalyticsResponse }) {
  if (analytics.quota_utilisation.length === 0) {
    return (
      <EmptyState
        title="No tracked quota rows"
        description="Per-model usage appears here once a provider limit is configured."
      />
    );
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[480px] text-left text-xs">
        <thead className="text-ops-muted">
          <tr className="border-b border-ops-border">
            <th scope="col" className="py-2 pr-3 font-medium">Model</th>
            <th scope="col" className="py-2 pr-3 font-medium">Used</th>
            <th scope="col" className="py-2 pr-3 font-medium">Limit</th>
            <th scope="col" className="py-2 pr-3 font-medium">Utilisation</th>
            <th scope="col" className="py-2 font-medium">State</th>
          </tr>
        </thead>
        <tbody>
          {analytics.quota_utilisation.map((row) => (
            <tr key={`${row.provider}/${row.model}`} className="border-b border-ops-border/60">
              <td className="py-2 pr-3 font-mono break-all">
                {row.provider}/{row.model}
              </td>
              <td className="py-2 pr-3 font-mono">{row.requests_used}</td>
              <td className="py-2 pr-3 font-mono">{row.requests_limit ?? "—"}</td>
              <td className="py-2 pr-3 font-mono">{formatPercent(row.utilisation, 1)}</td>
              <td className="py-2">
                <Badge tone={row.available ? "ok" : "warn"}>
                  {row.available ? "available" : "limited"}
                </Badge>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function InsightsPage() {
  const { notify } = useToast();
  const client = useQueryClient();
  const [days, setDays] = useState<number>(7);
  const [preview, setPreview] = useState<Record<string, unknown> | null>(null);

  const analytics = useQuery({
    queryKey: queryKeys.analytics(days),
    queryFn: () => api.analytics(days),
  });
  const reports = useQuery({
    queryKey: queryKeys.reports(days),
    queryFn: () => api.reports(days),
  });
  const settings = useQuery({
    queryKey: queryKeys.settings,
    queryFn: () => api.settings(),
  });

  const telemetryOn = Boolean(settings.data?.settings?.telemetry_opt_in);

  const enableTelemetry = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api.updateSettings({ telemetry_opt_in: true });
    },
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: queryKeys.settings });
      notify("Telemetry opt-in enabled for local export previews.", { tone: "ok" });
    },
    onError: (error: unknown) => {
      notify(error instanceof Error ? error.message : "Could not enable telemetry.", {
        tone: "danger",
      });
    },
  });

  const buildPreview = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api.exportPreview(days);
    },
    onSuccess: (result) => {
      setPreview(result as unknown as Record<string, unknown>);
      notify("Export preview built locally. Nothing was uploaded.", { tone: "ok" });
    },
    onError: (error: unknown) => {
      notify(error instanceof Error ? error.message : "Could not build export preview.", {
        tone: "danger",
      });
    },
  });

  const data = analytics.data;
  const report = reports.data;
  const totals = data?.totals ?? {};
  const savings = report?.savings ?? data?.savings ?? {};
  const eta = data?.eta_accuracy;
  const calibrated = Object.keys(report?.calibration?.metrics ?? {}).length > 0;
  const loading = analytics.isLoading && reports.isLoading;

  return (
    <div>
      <PageHeader
        title="Activity"
        description="Local activity and analytics from the decision log. Every number is an estimate, and export previews are redacted and opt-in."
        actions={
          <>
            <div className="flex gap-1" role="group" aria-label="Analytics window">
              {WINDOWS.map((value) => (
                <Button
                  key={value}
                  size="sm"
                  variant={days === value ? "primary" : "secondary"}
                  aria-pressed={days === value}
                  onClick={() => {
                    setDays(value);
                    setPreview(null);
                  }}
                >
                  {value}d
                </Button>
              ))}
            </div>
            <Button
              size="sm"
              onClick={() => {
                void analytics.refetch();
                void reports.refetch();
                void settings.refetch();
              }}
            >
              Refresh
            </Button>
          </>
        }
      />

      {loading ? (
        <Spinner label="Loading local analytics" />
      ) : analytics.isError ? (
        <Callout tone="danger" title="Insights unavailable">
          Could not load analytics from the gateway.
        </Callout>
      ) : data ? (
        <>
          <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
            <Stat
              label="Requests"
              value={numeric(totals.requests) ?? 0}
              hint={`${days}-day local window`}
            />
            <Stat
              label="Switches"
              value={numeric(totals.switches) ?? 0}
              hint="cascade switches recorded"
            />
            <Stat
              label="Verified attempts"
              value={numeric(totals.verified_attempts) ?? 0}
              hint="attempts with verifier outcome"
            />
            <Stat
              label="Models seen"
              value={numeric(totals.models) ?? 0}
              hint="distinct selected models"
            />
          </div>

          <div className="mt-4 grid gap-4 lg:grid-cols-3">
            <Card
              title="Savings estimate"
              description="Counterfactual savings against a single baseline model."
              className="lg:col-span-2"
              actions={<Badge tone="warn">is_estimate</Badge>}
            >
              <div className="grid gap-3 sm:grid-cols-3">
                <Stat
                  label="Saved estimate"
                  value={formatUsd(numeric(savings.saved_cost_usd))}
                  hint={`baseline: ${text(savings.baseline_model)}`}
                />
                <Stat
                  label="Actual cost"
                  value={formatUsd(numeric(savings.actual_cost_usd))}
                  hint={`${numeric(savings.calls) ?? 0} recorded calls`}
                />
                <Stat
                  label="Tokens (estimated)"
                  value={formatTokens(numeric(savings.tokens))}
                  hint={`${formatTokens(numeric(savings.diverted_tokens))} on diverted calls`}
                />
              </div>
              <p className="mt-3 text-xs text-ops-muted">
                {text(savings.method, "No savings method recorded.")}
              </p>
              <p className="mt-1 text-xs text-ops-muted">
                These are estimates, not benchmark claims or provider-billed amounts.
              </p>
            </Card>

            <Card title="ETA accuracy" description="Planned versus observed finishes.">
              {eta && eta.samples > 0 ? (
                <div className="space-y-2">
                  <Stat
                    label="Mean absolute error"
                    value={`${eta.mean_absolute_error_minutes ?? 0} min`}
                    hint={`${eta.samples} samples`}
                  />
                  <p className="text-xs text-ops-muted">{eta.note}</p>
                </div>
              ) : (
                <EmptyState
                  title="Not enough finished runs"
                  description={eta?.note ?? "ETA accuracy needs planned and finished timestamps."}
                />
              )}
            </Card>
          </div>

          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            <Card title="Success by task and model" description="Only verified attempts are counted.">
              <SuccessTable analytics={data} />
            </Card>
            <Card title="Switches over time" description="Requests, switches, and sessions per day.">
              <SwitchTable analytics={data} />
            </Card>
          </div>

          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            <Card title="Quota utilisation" description="Current tracked window per model.">
              <QuotaTable analytics={data} />
            </Card>
            <Card
              title="Calibration"
              description={
                report?.calibration?.method
                  ? `Method: ${report.calibration.method}`
                  : "Success prediction bins."
              }
              actions={calibrated ? <Badge>{report?.is_estimate ? "estimate" : "local"}</Badge> : null}
            >
              <CalibrationTable reports={report} />
            </Card>
          </div>

          <Card
            title="Export preview"
            description="Redacted, local, and opt-in. Nothing is uploaded automatically."
            className="mt-4"
            actions={
              telemetryOn ? (
                <Button
                  size="sm"
                  onClick={() => buildPreview.mutate()}
                  disabled={buildPreview.isPending}
                >
                  {buildPreview.isPending ? "Building…" : "Build preview"}
                </Button>
              ) : (
                <Button
                  size="sm"
                  onClick={() => enableTelemetry.mutate()}
                  disabled={enableTelemetry.isPending}
                >
                  Enable telemetry opt-in
                </Button>
              )
            }
          >
            {buildPreview.isError ? (
              <Callout tone="danger" title="Export preview requires telemetry opt-in">
                Enable telemetry opt-in in settings before building a preview.
              </Callout>
            ) : preview ? (
              <>
                <p className="mb-2 text-xs text-ops-muted">
                  Schema {text(preview.schema)} · days {String(preview.days ?? days)} · opt-in{" "}
                  {String(preview.opt_in)} · redacted fields:{" "}
                  {Array.isArray(preview.redactions) ? preview.redactions.join(", ") : "—"}
                </p>
                <pre className="max-h-80 overflow-auto whitespace-pre-wrap break-words rounded-ops border border-ops-border bg-ops-bg p-3 font-mono text-[11px]">
                  {JSON.stringify(preview, null, 2)}
                </pre>
              </>
            ) : (
              <div className="flex items-start gap-2 rounded-ops border border-ops-border bg-ops-alt p-3 text-sm text-ops-muted">
                <Badge tone={telemetryOn ? "ok" : "warn"}>
                  {telemetryOn ? "opt-in on" : "opt-in off"}
                </Badge>
                <p>
                  {telemetryOn
                    ? "Telemetry opt-in is enabled. Build a redacted preview to inspect exactly what would be exported; nothing is uploaded."
                    : "Exports require telemetry opt-in. The preview redacts emails, keys, and prompt fields; nothing is uploaded automatically."}
                </p>
              </div>
            )}
          </Card>
        </>
      ) : null}
    </div>
  );
}
