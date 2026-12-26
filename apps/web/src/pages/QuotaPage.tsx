import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { formatDateTime, formatPercent, formatUsd, timeAgo } from "@ops/shared";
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
import { api, queryKeys } from "../lib/api";

const MODE_LABELS: Record<string, string> = {
  free_only: "Free only",
  ask_before_paid: "Ask before paid",
  paid_allowed: "Paid allowed",
};

function quotaTone(available: boolean): "ok" | "warn" {
  return available ? "ok" : "warn";
}

export function QuotaPage() {
  const dashboard = useQuery({
    queryKey: queryKeys.dashboard,
    queryFn: () => api.dashboard(),
  });

  const data = dashboard.data;
  const quotas = data?.quotas ?? [];
  const forecasts = data?.forecasts ?? [];
  const mode = data?.mode ?? "free_only";
  const gate = data?.gate ?? {};
  const savings = data?.savings ?? {};
  const available = quotas.filter((row) => row.available).length;
  const providers = new Set(quotas.map((row) => row.provider)).size;
  const nextReset = quotas
    .map((row) => row.next_reset)
    .filter((value): value is number => typeof value === "number" && value > 0)
    .sort((a, b) => a - b)[0];
  const remainingCap =
    typeof savings.remaining_cap_usd === "number" ? savings.remaining_cap_usd : null;
  const spentToday =
    typeof savings.spent_today_usd === "number" ? savings.spent_today_usd : null;
  const dailyCap = typeof gate.daily_cap_usd === "number" ? gate.daily_cap_usd : null;

  return (
    <div>
      <PageHeader
        title="Usage & Quotas"
        description="A truthful map of tracked provider limits, reset windows, and estimated exhaustion. Estimates are labelled and limits come from limits.yaml."
        actions={
          <>
            <Button size="sm" onClick={() => dashboard.refetch()}>
              Refresh
            </Button>
            <Link
              className="inline-flex rounded-ops border border-ops-border px-3 py-1.5 text-xs hover:border-ops-accent"
              to="/optimizer"
            >
              Model Optimizer
            </Link>
          </>
        }
      />

      {dashboard.isLoading ? (
        <Spinner label="Loading quota map" />
      ) : dashboard.isError ? (
        <Callout tone="danger" title="Quota map unavailable">
          Could not reach the gateway. Start it with <span className="font-mono">ops start</span>.
        </Callout>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
            <Stat
              label="Tracked rows"
              value={quotas.length}
              hint={`${providers} provider${providers === 1 ? "" : "s"}`}
            />
            <Stat
              label="Available"
              value={available}
              hint={
                quotas.length - available > 0
                  ? `${quotas.length - available} limited`
                  : "none limited"
              }
            />
            <Stat
              label="Next reset"
              value={nextReset ? formatDateTime(nextReset) : "—"}
              hint="earliest tracked reset"
            />
            <Stat
              label="Daily cap remaining"
              value={formatUsd(remainingCap)}
              hint={`${MODE_LABELS[mode] ?? mode} · ${formatUsd(dailyCap)} cap · spent ${formatUsd(spentToday)}`}
            />
          </div>

          <div className="mt-4 grid gap-4 lg:grid-cols-3">
            <Card
              title="Provider load"
              description="Segmented usage, reset windows, and availability."
              className="lg:col-span-2"
              actions={<Badge tone="muted">estimate</Badge>}
            >
              {quotas.length === 0 ? (
                <EmptyState
                  title="No quota rules"
                  description="Add limits.yaml with provider windows to populate this view."
                />
              ) : (
                <div className="grid gap-3 md:grid-cols-2">
                  {quotas.map((row) => {
                    const requestsUsed = row.requests_used ?? 0;
                    const requestsLimit = row.requests_limit ?? null;
                    const ratio =
                      requestsLimit && requestsLimit > 0
                        ? Math.min(1, requestsUsed / requestsLimit)
                        : 0;
                    return (
                      <article
                        key={`${row.provider}/${row.model}`}
                        className="rounded-ops border border-ops-border bg-ops-alt p-3"
                      >
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div className="min-w-0">
                            <h3 className="truncate text-sm font-semibold">{row.model}</h3>
                            <p className="text-xs text-ops-muted">{row.provider}</p>
                          </div>
                          <Badge tone={quotaTone(row.available)}>
                            {row.available ? "available" : (row.reason ?? "limited")}
                          </Badge>
                        </div>
                        <div
                          className="mt-3 h-2 overflow-hidden rounded-full bg-ops-border"
                          role="img"
                          aria-label={`Usage ${Math.round(ratio * 100)} percent`}
                        >
                          <div
                            className={`h-full ${ratio >= 0.85 ? "bg-ops-danger" : ratio >= 0.6 ? "bg-ops-warn" : "bg-ops-ok"}`}
                            style={{ width: `${Math.round(ratio * 100)}%` }}
                          />
                        </div>
                        <dl className="mt-3 grid grid-cols-2 gap-2 text-xs">
                          <div>
                            <dt className="text-ops-muted">Requests</dt>
                            <dd className="font-mono">
                              {requestsUsed}
                              {requestsLimit ? ` / ${requestsLimit}` : ""}
                            </dd>
                          </div>
                          <div>
                            <dt className="text-ops-muted">Tokens</dt>
                            <dd className="font-mono">
                              {row.tokens_used ?? 0}
                              {row.tokens_limit ? ` / ${row.tokens_limit}` : ""}
                            </dd>
                          </div>
                          <div>
                            <dt className="text-ops-muted">Next reset</dt>
                            <dd className="font-mono">{formatDateTime(row.next_reset)}</dd>
                          </div>
                          <div>
                            <dt className="text-ops-muted">Reset rule</dt>
                            <dd>{row.reset_rule || "unknown"}</dd>
                          </div>
                        </dl>
                        <div className="mt-2 flex flex-wrap gap-2">
                          <Badge tone={row.confidence === "high" ? "ok" : "muted"}>
                            {row.confidence || "unknown"}
                          </Badge>
                          {row.retry_at ? (
                            <Badge tone="warn">retry {formatDateTime(row.retry_at)}</Badge>
                          ) : null}
                        </div>
                      </article>
                    );
                  })}
                </div>
              )}
            </Card>

            <div className="space-y-4">
              <Card
                title="Forecast"
                description="Estimated exhaustion from local usage samples."
                actions={<Badge tone="muted">estimate</Badge>}
              >
                {forecasts.length === 0 ? (
                  <EmptyState
                    title="No forecasts yet"
                    description="Forecasts appear after usage samples are recorded."
                  />
                ) : (
                  <ul className="space-y-3">
                    {forecasts.slice(0, 8).map((row, index) => (
                      <li
                        key={`${row.provider}/${row.model}/${row.kind}/${index}`}
                        className="rounded-ops border border-ops-border p-3 text-xs"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="break-all font-mono">
                            {row.provider}/{row.model}
                          </span>
                          <Badge tone="accent">{row.kind}</Badge>
                        </div>
                        <dl className="mt-2 grid grid-cols-2 gap-2">
                          <div>
                            <dt className="text-ops-muted">Remaining</dt>
                            <dd className="font-mono">
                              {row.remaining === null || row.remaining === undefined
                                ? "unknown"
                                : row.remaining}
                            </dd>
                          </div>
                          <div>
                            <dt className="text-ops-muted">Risk before reset</dt>
                            <dd className="font-mono">
                              {formatPercent(row.probability_before_reset ?? null)}
                            </dd>
                          </div>
                          <div>
                            <dt className="text-ops-muted">ETA p50</dt>
                            <dd>
                              {row.eta_p50
                                ? `${timeAgo(row.eta_p50)} · ${formatDateTime(row.eta_p50)}`
                                : "—"}
                            </dd>
                          </div>
                          <div>
                            <dt className="text-ops-muted">ETA p90</dt>
                            <dd>
                              {row.eta_p90
                                ? `${timeAgo(row.eta_p90)} · ${formatDateTime(row.eta_p90)}`
                                : "—"}
                            </dd>
                          </div>
                        </dl>
                        {row.cold_start ? (
                          <p className="mt-2 text-ops-muted">Cold start: still learning the rate.</p>
                        ) : null}
                      </li>
                    ))}
                  </ul>
                )}
              </Card>

              <Callout title="How this is computed">
                <ul className="list-disc space-y-1 pl-4">
                  <li>Limits come from limits.yaml and are never hardcoded in adapters.</li>
                  <li>Usage is recorded locally per provider and model.</li>
                  <li>Reset windows use provider-declared rules; unknown values stay unknown.</li>
                  <li>ETA and probability are estimates, not guarantees.</li>
                </ul>
              </Callout>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
