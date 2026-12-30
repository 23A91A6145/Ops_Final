import { useQuery } from "@tanstack/react-query";
import type { LabComparison, LabResult } from "@ops/contracts";
import { formatUsd, timeAgo } from "@ops/shared";
import { useState, type FormEvent } from "react";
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
  TextInput,
} from "../components/ui";
import { api, queryKeys, hasWorkspaceAccess} from "../lib/api";

function provenanceSourceUrl(provenance: Record<string, unknown>): string | null {
  const raw = provenance.source_url;
  if (typeof raw !== "string") return null;
  try {
    const parsed = new URL(raw);
    return parsed.protocol === "http:" || parsed.protocol === "https:" ? parsed.href : null;
  } catch {
    return null;
  }
}

interface ModelAggregate {
  key: string;
  provider: string;
  model: string;
  runs: number;
  ok: number;
  failed: number;
  blocked: number;
  latencies: number[];
  tokens: number;
  cost: number;
}

function aggregate(comparisons: LabComparison[]): ModelAggregate[] {
  const rows = new Map<string, ModelAggregate>();
  for (const entry of comparisons) {
    for (const result of entry.results) {
      const key = `${result.provider}/${result.model}`;
      const current =
        rows.get(key) ??
        {
          key,
          provider: result.provider,
          model: result.model,
          runs: 0,
          ok: 0,
          failed: 0,
          blocked: 0,
          latencies: [],
          tokens: 0,
          cost: 0,
        };
      current.runs += 1;
      if (result.status === "ok") current.ok += 1;
      else if (result.status === "blocked") current.blocked += 1;
      else current.failed += 1;
      if (typeof result.latency_ms === "number") current.latencies.push(result.latency_ms);
      current.tokens += result.total_tokens ?? 0;
      current.cost += result.cost_usd ?? 0;
      rows.set(key, current);
    }
  }
  return [...rows.values()].sort((a, b) => b.runs - a.runs || a.key.localeCompare(b.key));
}

function average(values: number[]): number | null {
  if (values.length === 0) return null;
  return values.reduce((sum, value) => sum + value, 0) / values.length;
}

function ResultRow({ row }: { row: LabResult }) {
  return (
    <tr className="border-b border-ops-border/60">
      <td className="py-2 pr-3 font-mono break-all">{row.model}</td>
      <td className="py-2 pr-3">
        <Badge tone={row.status === "ok" ? "ok" : row.status === "blocked" ? "warn" : "danger"}>
          {row.status}
        </Badge>
      </td>
      <td className="py-2 pr-3 font-mono">{row.latency_ms === null ? "—" : `${row.latency_ms} ms`}</td>
      <td className="py-2 pr-3 font-mono">{row.total_tokens}</td>
      <td className="py-2 pr-3 font-mono">{formatUsd(row.cost_usd)}</td>
      <td className="py-2 pr-3 text-ops-muted">{row.reason}</td>
    </tr>
  );
}

export function BenchmarksPage() {
  const [modelInput, setModelInput] = useState("mock/strong");
  const [selectedModel, setSelectedModel] = useState("mock/strong");
  const auth = useQuery({ queryKey: queryKeys.auth, queryFn: () => api.authStatus() });
  const signedIn = hasWorkspaceAccess(auth.data);
  const lab = useQuery({
    queryKey: queryKeys.routerLab,
    queryFn: () => api.routerLab(20),
    enabled: signedIn,
  });
  const stale = useQuery({
    queryKey: queryKeys.hubStale,
    queryFn: () => api.hubStale({ limit: 10, offset: 0 }),
    enabled: signedIn,
  });
  const runs = useQuery({
    queryKey: queryKeys.hubRuns,
    queryFn: () => api.hubRuns({ limit: 10, offset: 0 }),
    enabled: signedIn,
  });
  const provenance = useQuery({
    queryKey: queryKeys.hubProvenance(selectedModel),
    queryFn: () => api.hubProvenance(selectedModel, { limit: 25, offset: 0 }),
    enabled: signedIn && selectedModel.trim().length > 0,
    retry: false,
  });

  const submitModel = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const trimmed = modelInput.trim();
    if (trimmed) {
      setSelectedModel(trimmed);
    }
  };

  const comparisons = lab.data?.comparisons ?? [];
  const rows = aggregate(comparisons);
  const measured = comparisons.filter((entry) => entry.measured).length;
  const completedRuns = comparisons.reduce((sum, entry) => sum + entry.compared, 0);
  const modelCount = rows.length;

  return (
    <div>
      <PageHeader
        eyebrow="AI Intelligence"
        title="Benchmarks"
        description="Measured side-by-side model comparisons recorded by the local Router Lab. Only real gateway-measured outcomes are aggregated; nothing is simulated or uploaded."
        actions={
          <Link
            className="ops-control inline-flex h-8 items-center rounded-ops border border-ops-border bg-ops-alt px-3 text-xs hover:border-ops-accent"
            to="/optimizer"
          >
            Run comparison in Model Optimizer
          </Link>
        }
      />

      <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        <Stat
          label="Comparisons"
          value={signedIn ? (lab.isLoading ? "…" : comparisons.length) : "—"}
          hint={`${measured} flagged measured`}
        />
        <Stat
          label="Completed runs"
          value={signedIn ? (lab.isLoading ? "…" : completedRuns) : "—"}
          hint="successful model results"
        />
        <Stat
          label="Models measured"
          value={signedIn ? (lab.isLoading ? "…" : modelCount) : "—"}
          hint="distinct provider/model pairs"
        />
        <Stat
          label="Recorded cost"
          value={formatUsd(rows.reduce((sum, row) => sum + row.cost, 0))}
          hint="from configured prices"
        />
      </div>

      {!signedIn ? (
        <Callout tone="warn" title="Sign in required">
          <p>
            Benchmark history is workspace-scoped.{" "}
            <Link className="underline" to="/onboarding">
              Sign in
            </Link>{" "}
            to inspect measured comparisons.
          </p>
        </Callout>
      ) : lab.isLoading ? (
        <Spinner label="Loading measured comparisons" />
      ) : lab.isError ? (
        <Callout tone="danger" title="Benchmarks unavailable">
          Could not load Router Lab history from the gateway.
        </Callout>
      ) : (
        <>
          <Card
            title="Model summary"
            description="Aggregated from recorded comparison results. A blocked result means a quota, mode, or policy rule prevented the call."
            className="mt-4"
            actions={<Badge>{modelCount} models</Badge>}
          >
            {rows.length === 0 ? (
              <EmptyState
                title="No benchmark results yet"
                description="Run a comparison in the Model Optimizer with two or more models to populate measured results."
                action={
                  <Link
                    className="inline-flex rounded-ops border border-ops-border bg-ops-alt px-3 py-1.5 text-xs hover:border-ops-accent"
                    to="/optimizer"
                  >
                    Open Model Optimizer
                  </Link>
                }
              />
            ) : (
              <div className="overflow-x-auto" role="region" aria-label="Model benchmark summary" tabIndex={0}>
                <table className="w-full min-w-[720px] text-left text-xs">
                  <thead className="text-ops-muted">
                    <tr className="border-b border-ops-border">
                      <th scope="col" className="py-2 pr-3 font-medium">Model</th>
                      <th scope="col" className="py-2 pr-3 font-medium">Provider</th>
                      <th scope="col" className="py-2 pr-3 font-medium">Runs</th>
                      <th scope="col" className="py-2 pr-3 font-medium">OK / blocked / failed</th>
                      <th scope="col" className="py-2 pr-3 font-medium">Avg latency</th>
                      <th scope="col" className="py-2 pr-3 font-medium">Tokens</th>
                      <th scope="col" className="py-2 font-medium">Cost</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((row) => {
                      const avg = average(row.latencies);
                      return (
                        <tr key={row.key} className="border-b border-ops-border/60">
                          <td className="py-2 pr-3 font-mono break-all">{row.model}</td>
                          <td className="py-2 pr-3">{row.provider}</td>
                          <td className="py-2 pr-3 font-mono">{row.runs}</td>
                          <td className="py-2 pr-3 font-mono">
                            <span className="text-ops-ok">{row.ok}</span> /{" "}
                            <span className="text-ops-warn">{row.blocked}</span> /{" "}
                            <span className="text-ops-danger">{row.failed}</span>
                          </td>
                          <td className="py-2 pr-3 font-mono">
                            {avg === null ? "—" : `${Math.round(avg)} ms`}
                          </td>
                          <td className="py-2 pr-3 font-mono">{row.tokens}</td>
                          <td className="py-2 font-mono">{formatUsd(row.cost)}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </Card>

          <Card
            title="Recent comparisons"
            description="Each comparison stores task digests and measured result metadata, never prompt or completion text."
            className="mt-4"
          >
            {comparisons.length === 0 ? (
              <EmptyState
                title="No comparisons recorded"
                description="Measured comparisons appear here once you run them from the Model Optimizer."
              />
            ) : (
              <ul className="space-y-3">
                {comparisons.slice(0, 10).map((entry) => (
                  <li key={entry.comparison_id} className="rounded-ops border border-ops-border bg-ops-alt/60 p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="min-w-0">
                        <p className="font-mono text-xs">{entry.comparison_id}</p>
                        <p className="mt-0.5 text-[11px] text-ops-muted">
                          {timeAgo(entry.at)} · {entry.compared} of {entry.results.length} completed · max_tokens {entry.max_tokens} · task{" "}
                          {entry.task_sha256.slice(0, 12)}…
                        </p>
                      </div>
                      <div className="flex flex-wrap gap-1">
                        <Badge tone={entry.measured ? "ok" : "muted"}>
                          {entry.measured ? "measured" : "not measured"}
                        </Badge>
                        <Badge tone="accent">{entry.mode}</Badge>
                      </div>
                    </div>
                    <div className="mt-3 overflow-x-auto">
                      <table className="w-full min-w-[600px] text-left text-xs">
                        <thead className="text-ops-muted">
                          <tr className="border-b border-ops-border">
                            <th scope="col" className="py-2 pr-3 font-medium">Model</th>
                            <th scope="col" className="py-2 pr-3 font-medium">Status</th>
                            <th scope="col" className="py-2 pr-3 font-medium">Latency</th>
                            <th scope="col" className="py-2 pr-3 font-medium">Tokens</th>
                            <th scope="col" className="py-2 pr-3 font-medium">Cost</th>
                            <th scope="col" className="py-2 pr-3 font-medium">Reason</th>
                          </tr>
                        </thead>
                        <tbody>
                          {entry.results.map((row) => (
                            <ResultRow key={`${entry.comparison_id}-${row.provider}-${row.model}`} row={row} />
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Card>

          <Card
            title="Data Hub provenance & freshness"
            description="Imported catalog and benchmark datums from the global read-only Data Hub. These are distinct from locally measured Router Lab comparisons and are not live-verified."
            className="mt-4"
            actions={<Badge>imported · global catalog</Badge>}
          >
            {stale.data && stale.data.total > 0 ? (
              <div className="mb-3">
                <Callout
                  tone="warn"
                  title={`${stale.data.total} stale Data Hub item${stale.data.total === 1 ? "" : "s"}`}
                >
                  Imported records older than their freshness threshold (as of {stale.data.as_of}) should not be treated as authoritative.
                </Callout>
              </div>
            ) : null}

            <form className="mb-3 flex flex-wrap items-end gap-2" onSubmit={submitModel}>
              <TextInput
                label="Model provenance lookup"
                placeholder="mock/strong"
                value={modelInput}
                onChange={(event) => setModelInput(event.target.value)}
                className="w-64"
              />
              <Button type="submit" size="sm" variant="secondary" disabled={!modelInput.trim()}>
                Inspect provenance
              </Button>
            </form>

            {provenance.isLoading ? (
              <Spinner label="Loading provenance…" />
            ) : provenance.isError ? (
              <Callout tone="warn" title="No imported provenance">
                No Data Hub provenance records were found for <span className="font-mono">{selectedModel}</span>.
              </Callout>
            ) : (provenance.data?.items ?? []).length === 0 ? (
              <EmptyState
                title="No provenance records"
                description="Seed or run the offline Data Hub collector to inspect imported benchmark provenance."
              />
            ) : (
              <ul className="space-y-2" aria-label="Data Hub provenance">
                {(provenance.data?.items ?? []).map((item, index) => {
                  const href = provenanceSourceUrl(item.provenance);
                  const confidence =
                    typeof item.provenance.confidence === "string"
                      ? item.provenance.confidence
                      : "unrated";
                  return (
                    <li
                      key={`${item.kind}-${item.subject}-${item.key}-${index}`}
                      className="rounded-ops border border-ops-border bg-ops-alt/60 p-3 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-mono">
                          {item.kind} · {item.key}
                        </span>
                        <div className="flex flex-wrap gap-1">
                          <Badge tone="muted">imported</Badge>
                          <Badge tone={confidence === "high" ? "ok" : "warn"}>{confidence}</Badge>
                        </div>
                      </div>
                      <p className="mt-1 text-ops-muted">
                        observed {item.observed_at || item.valid_from || "unknown"} · quality{" "}
                        {item.quality.toFixed(2)}
                        {item.unit ? ` · ${item.unit}` : ""}
                      </p>
                      {href ? (
                        <a
                          className="mt-1 inline-block break-all font-mono text-[11px] text-ops-accent hover:underline"
                          href={href}
                          target="_blank"
                          rel="noreferrer noopener"
                        >
                          {href}
                        </a>
                      ) : null}
                    </li>
                  );
                })}
              </ul>
            )}

            <div className="mt-4 border-t border-ops-border pt-3">
              <p className="mb-2 text-xs font-medium text-ops-muted">
                Recent Data Hub ingestion runs ({runs.data?.total ?? 0})
              </p>
              {runs.isLoading ? (
                <Spinner label="Loading ingestion runs…" />
              ) : runs.isError ? (
                <p className="text-xs text-ops-danger">Could not load ingestion run history.</p>
              ) : (runs.data?.items ?? []).length === 0 ? (
                <p className="text-xs text-ops-muted">No ingestion runs recorded yet.</p>
              ) : (
                <ul className="space-y-1 text-xs" aria-label="Recent ingestion runs">
                  {(runs.data?.items ?? []).slice(0, 5).map((run) => (
                    <li key={run.run_id} className="flex flex-wrap items-center justify-between gap-2">
                      <span>
                        <span className="font-mono">{run.collector}</span> · {run.items_written}/
                        {run.items_seen} written
                      </span>
                      <span className="flex items-center gap-2 text-ops-muted">
                        <Badge tone={run.status === "ok" ? "ok" : "danger"}>{run.status}</Badge>
                        <span>{timeAgo(run.started_at)}</span>
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </Card>
        </>
      )}
    </div>
  );
}
