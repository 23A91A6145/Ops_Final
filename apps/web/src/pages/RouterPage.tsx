import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { useState, type FormEvent } from "react";
import { formatDateTime, formatUsd, timeAgo } from "@ops/shared";
import type {
  LabComparison,
  LabResult,
  OptimizerEvaluationRecord,
  OptimizerRouteDecision,
  OptimizerRouteRequest,
} from "@ops/contracts";
import {
  Badge,
  Button,
  Callout,
  Card,
  EmptyState,
  PageHeader,
  Select,
  Spinner,
  TextArea,
  TextInput,
} from "../components/ui";
import { api, ensureCsrf, queryKeys, hasWorkspaceAccess} from "../lib/api";
import { useToast } from "../lib/toast-context";

interface DecisionView {
  timestamp?: string;
  requested_model?: string;
  reason?: string;
  plain_reason?: string;
  attempts?: number | null;
  retries?: number | null;
  switches?: string[];
  fallback_used?: boolean;
  fallback_reason?: string | null;
  selected?: { provider?: string; model?: string } | null;
  execution?: {
    model?: string;
    provider?: string;
    attempts?: number;
    retries?: number;
    failures?: Array<{ model: string; kind: string; message: string }>;
  } | null;
  [key: string]: unknown;
}

const STATUS_TONE: Record<string, "ok" | "danger" | "warn" | "muted"> = {
  ok: "ok",
  failed: "danger",
  blocked: "warn",
};

const ROUTING_POLICIES = [
  "auto",
  "manual",
  "best_quality",
  "balanced",
  "cost_efficient",
  "low_latency",
  "coding_specialist",
  "local_preference",
  "provider_preference",
  "budget_restricted",
] as const;

const EVALUATION_TASK_TYPES = ["code_generation", "debugging", "code_review"] as const;

function statusTone(status: string): "ok" | "danger" | "warn" | "muted" {
  return STATUS_TONE[status] ?? "muted";
}

function ResultTable({ results }: { results: LabResult[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[720px] text-left text-xs">
        <thead className="text-ops-muted">
          <tr className="border-b border-ops-border">
            <th scope="col" className="py-2 pr-3 font-medium">Model</th>
            <th scope="col" className="py-2 pr-3 font-medium">Provider</th>
            <th scope="col" className="py-2 pr-3 font-medium">Status</th>
            <th scope="col" className="py-2 pr-3 font-medium">Latency</th>
            <th scope="col" className="py-2 pr-3 font-medium">Tokens</th>
            <th scope="col" className="py-2 pr-3 font-medium">Cost</th>
            <th scope="col" className="py-2 pr-3 font-medium">Reason</th>
            <th scope="col" className="py-2 font-medium">Output digest</th>
          </tr>
        </thead>
        <tbody>
          {results.map((row) => (
            <tr key={`${row.provider}/${row.model}`} className="border-b border-ops-border/60">
              <td className="py-2 pr-3 font-mono break-all">{row.model}</td>
              <td className="py-2 pr-3">{row.provider}</td>
              <td className="py-2 pr-3">
                <Badge tone={statusTone(row.status)}>{row.status}</Badge>
                {row.measured ? null : <span className="ml-1 text-ops-muted">not sent</span>}
              </td>
              <td className="py-2 pr-3 font-mono">
                {row.latency_ms === null ? "—" : `${row.latency_ms} ms`}
              </td>
              <td className="py-2 pr-3 font-mono">
                {row.total_tokens}
                <span className="text-ops-muted">
                  {" "}
                  ({row.prompt_tokens}/{row.completion_tokens})
                </span>
              </td>
              <td className="py-2 pr-3 font-mono">{formatUsd(row.cost_usd)}</td>
              <td className="py-2 pr-3">{row.reason}</td>
              <td className="py-2 font-mono break-all">
                {row.output_sha256 ?? "—"}
                {row.output_sha256 ? (
                  <span className="block text-ops-muted">{row.output_chars} chars</span>
                ) : null}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ComparisonCard({ entry, heading }: { entry: LabComparison; heading: string }) {
  return (
    <Card
      title={heading}
      description={`${entry.comparison_id} · ${timeAgo(entry.at)} · task ${entry.task_sha256.slice(0, 12)}… (${entry.task_chars} chars)`}
      actions={
        <>
          <Badge tone="ok">measured</Badge>
          <Badge tone="muted">{entry.mode}</Badge>
        </>
      }
    >
      <p className="mb-3 text-xs text-ops-muted">
        {entry.compared} of {entry.results.length} models completed · max_tokens {entry.max_tokens}.
        Latency and token counts are measured from this gateway; cost uses configured prices.
        Prompt text and completions are not stored.
      </p>
      <ResultTable results={entry.results} />
    </Card>
  );
}

export function RouterPage() {
  const { notify } = useToast();
  const client = useQueryClient();
  const [task, setTask] = useState("");
  const [models, setModels] = useState("");
  const [maxTokens, setMaxTokens] = useState("32");
  const [latest, setLatest] = useState<LabComparison | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [routingTask, setRoutingTask] = useState("");
  const [routingPolicy, setRoutingPolicy] = useState("auto");
  const [routingPreferred, setRoutingPreferred] = useState("");
  const [routingExecution, setRoutingExecution] = useState<"preview" | "execute">("preview");
  const [routingResult, setRoutingResult] = useState<OptimizerRouteDecision | null>(null);
  const [routingError, setRoutingError] = useState<string | null>(null);
  const [evaluationTaskType, setEvaluationTaskType] = useState("code_generation");
  const [evaluationModels, setEvaluationModels] = useState("");
  const [evaluationError, setEvaluationError] = useState<string | null>(null);
  const [selectedEvalId, setSelectedEvalId] = useState<string | null>(null);
  const [latestEvaluation, setLatestEvaluation] = useState<OptimizerEvaluationRecord | null>(
    null,
  );

  const auth = useQuery({ queryKey: queryKeys.auth, queryFn: () => api.authStatus() });
  const signedIn = hasWorkspaceAccess(auth.data);

  const lab = useQuery({
    queryKey: queryKeys.routerLab,
    queryFn: () => api.routerLab(10),
    enabled: signedIn,
  });
  const dashboard = useQuery({
    queryKey: queryKeys.dashboard,
    queryFn: () => api.dashboard(),
  });
  const optimizerHistory = useQuery({
    queryKey: queryKeys.optimizerDecisions,
    queryFn: () => api.optimizerDecisions(20),
    enabled: signedIn,
  });
  const evaluations = useQuery({
    queryKey: queryKeys.optimizerEvaluations,
    queryFn: () => api.optimizerEvaluations({ limit: 10 }),
    enabled: signedIn,
  });
  const evaluationResults = useQuery({
    queryKey: queryKeys.optimizerEvaluationResults(selectedEvalId ?? "none"),
    queryFn: () => api.optimizerEvaluationResults(selectedEvalId as string),
    enabled: signedIn && Boolean(selectedEvalId),
  });

  const compare = useMutation({
    mutationFn: async (payload: { task: string; models?: string[]; max_tokens?: number }) => {
      await ensureCsrf();
      return api.compareModels(payload);
    },
    onSuccess: (entry) => {
      setLatest(entry);
      setFormError(null);
      notify(`Comparison ${entry.comparison_id} recorded.`, { tone: "ok" });
      void client.invalidateQueries({ queryKey: queryKeys.routerLab });
      void client.invalidateQueries({ queryKey: queryKeys.dashboard });
    },
    onError: (error: unknown) => {
      const message = error instanceof Error ? error.message : "Comparison request failed.";
      setFormError(message);
      notify(message, { tone: "danger" });
    },
  });

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const text = task.trim();
    if (!text) {
      setFormError("Task is required.");
      return;
    }
    if (text.length > 2000) {
      setFormError("Task must be 2000 characters or fewer.");
      return;
    }
    const modelList = models
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean);
    if (modelList.length > 4) {
      setFormError("Choose at most 4 models to compare.");
      return;
    }
    const tokens = Number.parseInt(maxTokens, 10);
    const boundedTokens = Number.isFinite(tokens) ? Math.max(1, Math.min(128, tokens)) : 32;
    compare.mutate({
      task: text,
      max_tokens: boundedTokens,
      ...(modelList.length ? { models: modelList } : {}),
    });
  };

  const routeTask = useMutation({
    mutationFn: async (payload: OptimizerRouteRequest) => {
      if (payload.execute) {
        await ensureCsrf();
      }
      return api.optimizerRoute(payload);
    },
    onSuccess: (decision, payload) => {
      setRoutingResult(decision);
      setRoutingError(null);
      if (payload.execute) {
        notify(`Executed ${decision.execution?.model ?? decision.selected_model ?? "route"}.`, {
          tone: "ok",
        });
      }
      void client.invalidateQueries({ queryKey: queryKeys.optimizerDecisions });
      void client.invalidateQueries({ queryKey: queryKeys.dashboard });
    },
    onError: (error: unknown) => {
      const message = error instanceof Error ? error.message : "Routing request failed.";
      setRoutingError(message);
      notify(message, { tone: "danger" });
    },
  });

  const submitRouting = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const text = routingTask.trim();
    if (!text) {
      setRoutingError("Routing task is required.");
      return;
    }
    if (text.length > 2000) {
      setRoutingError("Routing task must be 2000 characters or fewer.");
      return;
    }
    const preferred = routingPreferred.trim();
    if (routingPolicy === "manual" && !preferred) {
      setRoutingError("Manual policy requires a preferred model.");
      return;
    }
    routeTask.mutate({
      task_description: text,
      policy: routingPolicy,
      ...(preferred ? { preferred_model: preferred } : {}),
      ...(routingExecution === "execute" ? { execute: true } : {}),
    });
  };

  const runEvaluation = useMutation({
    mutationFn: async (payload: { task_type: string; model_ids?: string[] }) => {
      await ensureCsrf();
      return api.optimizerEvaluate(payload);
    },
    onSuccess: (record) => {
      setLatestEvaluation(record);
      setSelectedEvalId(record.eval_id);
      setEvaluationError(null);
      notify(`Evaluation ${record.eval_id} completed.`, { tone: "ok" });
      void client.invalidateQueries({ queryKey: queryKeys.optimizerEvaluations });
    },
    onError: (error: unknown) => {
      const message = error instanceof Error ? error.message : "Evaluation request failed.";
      setEvaluationError(message);
      notify(message, { tone: "danger" });
    },
  });

  const submitEvaluation = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const modelList = evaluationModels
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean);
    runEvaluation.mutate({
      task_type: evaluationTaskType,
      ...(modelList.length ? { model_ids: modelList } : {}),
    });
  };

  const comparisons = lab.data?.comparisons ?? [];
  const circuits = lab.data?.circuits ?? [];
  const fallbackDecisions = ((dashboard.data?.decisions ?? []) as unknown as DecisionView[]).slice(
    0,
    8,
  );
  const optimizerDecisionEntries = optimizerHistory.data?.decisions as
    | DecisionView[]
    | undefined;
  const routingHistory = (optimizerDecisionEntries ?? fallbackDecisions).slice(0, 12);
  const evaluationRuns = evaluations.data?.evaluations ?? [];
  const selectedResults =
    evaluationResults.data ??
    (latestEvaluation && latestEvaluation.eval_id === selectedEvalId
      ? {
          eval_id: latestEvaluation.eval_id,
          task_type: latestEvaluation.task_type,
          benchmark_version: latestEvaluation.benchmark_version,
          status: latestEvaluation.status,
          summary: latestEvaluation.summary,
          error: latestEvaluation.error,
          results: latestEvaluation.results ?? [],
          total: latestEvaluation.result_count,
          limit: latestEvaluation.result_count,
          offset: 0,
          has_more: false,
        }
      : null);
  const active = latest ?? comparisons[0] ?? null;
  const history = latest
    ? comparisons.filter((item) => item.comparison_id !== latest.comparison_id)
    : comparisons.slice(1);

  return (
    <div>
      <PageHeader
        title="Model Optimizer"
        description="Run the same task against candidate models for measured side-by-side results, and inspect resilience, circuits, and recent routing decisions."
        actions={
          <Button
            size="sm"
            onClick={() => {
              void lab.refetch();
              void dashboard.refetch();
              void optimizerHistory.refetch();
              void evaluations.refetch();
              if (selectedEvalId) {
                void evaluationResults.refetch();
              }
            }}
          >
            Refresh
          </Button>
        }
      />

      {auth.isLoading ? (
        <Spinner label="Checking session" />
      ) : !signedIn ? (
        <Callout tone="warn" title="Sign in required">
          Router Lab comparisons require a signed-in workspace session.{" "}
          <Link className="underline" to="/onboarding">
            Sign in
          </Link>{" "}
          to run a measured comparison.
        </Callout>
      ) : (
        <>
          <div className="grid gap-4 lg:grid-cols-3">
            <Card
              title="Measured comparison"
              description="One task, up to 4 models, tiny token budget. Prompt text is never stored."
              className="lg:col-span-2"
              actions={<Badge tone="ok">measured evidence</Badge>}
            >
              <form className="space-y-3" onSubmit={submit}>
                <TextArea
                  label="Task"
                  hint={`${task.trim().length}/2000 characters · max_tokens capped at 128`}
                  value={task}
                  maxLength={2000}
                  rows={3}
                  required
                  placeholder="Explain what this function does in one sentence."
                  onChange={(event) => setTask(event.target.value)}
                />
                <div className="grid gap-3 md:grid-cols-2">
                  <TextInput
                    label="Models (optional)"
                    hint="Comma-separated provider/model or model ids; blank compares enabled models."
                    value={models}
                    placeholder="mock/tiny, local/qwen"
                    onChange={(event) => setModels(event.target.value)}
                  />
                  <TextInput
                    label="Max tokens"
                    type="number"
                    min={1}
                    max={128}
                    value={maxTokens}
                    onChange={(event) => setMaxTokens(event.target.value)}
                  />
                </div>
                {formError ? (
                  <p role="alert" className="text-xs text-ops-danger">
                    {formError}
                  </p>
                ) : null}
                <div className="flex flex-wrap items-center gap-2">
                  <Button type="submit" variant="primary" disabled={compare.isPending}>
                    {compare.isPending ? "Running comparison…" : "Run comparison"}
                  </Button>
                  <span className="text-xs text-ops-muted">
                    Disabled providers, paid models in free-only mode, local-only remote models,
                    and open circuits are reported as blocked without network calls.
                  </span>
                </div>
              </form>
            </Card>

            <Card
              title="Resilience"
              description="Retries are bounded with backoff; circuits skip failing candidates until cooldown."
            >
              <div className="grid gap-2 text-xs">
                <div className="rounded-ops border border-ops-border bg-ops-alt p-3">
                  <p className="font-medium">Bounded retries</p>
                  <p className="mt-1 text-ops-muted">
                    Server and timeout errors retry the same candidate with backoff. Rate limits
                    honor Retry-After when safe and may switch candidates.
                  </p>
                </div>
                <div className="rounded-ops border border-ops-border bg-ops-alt p-3">
                  <p className="font-medium">Circuit breaker</p>
                  <p className="mt-1 text-ops-muted">
                    Repeated failures open a per-model circuit; a half-open probe closes it on
                    success. Decision records include attempts and retries.
                  </p>
                </div>
              </div>
            </Card>
          </div>

          <div className="mt-4">
            <Card
              title="Intelligent routing preview"
              description="Classify a task, score eligible models, and explain the route; optionally execute it through the selected provider with fallback and retries."
              actions={
                <Badge tone="muted">
                  {routingResult
                    ? routingExecution === "execute"
                      ? `${routingResult.policy} · executed`
                      : routingResult.policy
                    : "dry run"}
                </Badge>
              }
            >
              <form className="space-y-3" onSubmit={submitRouting}>
                <TextArea
                  label="Routing task"
                  hint={`${routingTask.trim().length}/2000 characters`}
                  value={routingTask}
                  maxLength={2000}
                  rows={2}
                  placeholder="Refactor the parser and add unit tests."
                  onChange={(event) => setRoutingTask(event.target.value)}
                />
                <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
                  <Select
                    label="Routing policy"
                    value={routingPolicy}
                    onChange={(event) => setRoutingPolicy(event.target.value)}
                  >
                    {ROUTING_POLICIES.map((item) => (
                      <option key={item} value={item}>
                        {item}
                      </option>
                    ))}
                  </Select>
                  <TextInput
                    label="Preferred model"
                    hint="Optional model id; required for manual policy."
                    value={routingPreferred}
                    placeholder="mock/strong"
                    onChange={(event) => setRoutingPreferred(event.target.value)}
                  />
                  <Select
                    label="Execution"
                    hint="Dry run never calls a provider."
                    value={routingExecution}
                    onChange={(event) =>
                      setRoutingExecution(event.target.value === "execute" ? "execute" : "preview")
                    }
                  >
                    <option value="preview">Dry run (no provider call)</option>
                    <option value="execute">Execute through provider</option>
                  </Select>
                  <div className="flex items-end">
                    <Button type="submit" disabled={routeTask.isPending}>
                      {routingExecution === "execute"
                        ? routeTask.isPending
                          ? "Executing…"
                          : "Execute route"
                        : routeTask.isPending
                          ? "Routing…"
                          : "Explain route"}
                    </Button>
                  </div>
                </div>
                {routingError ? (
                  <p role="alert" className="text-xs text-ops-danger">
                    {routingError}
                  </p>
                ) : null}
              </form>
              {routingResult ? (
                <>
                  <div className="mt-4 grid gap-3 lg:grid-cols-3">
                    <div className="rounded-ops border border-ops-border bg-ops-alt p-3 text-xs">
                      <p className="font-medium">Selected route</p>
                      <p className="mt-1 font-mono break-all">
                        {routingResult.selected_model ?? "no eligible model"}
                      </p>
                      <p className="mt-1 text-ops-muted">
                        {routingResult.selected_provider ?? "—"} · policy {routingResult.policy}
                        {routingResult.fallback_used
                          ? ` · fallback: ${routingResult.fallback_reason ?? "yes"}`
                          : ""}
                      </p>
                      <p className="mt-1 text-ops-muted">
                        estimated latency{" "}
                        {routingResult.estimated_latency_ms === null
                          ? "—"
                          : `${routingResult.estimated_latency_ms} ms`}{" "}
                        · estimated cost{" "}
                        {routingResult.estimated_cost === null
                          ? "—"
                          : formatUsd(routingResult.estimated_cost)}
                      </p>
                    </div>
                    <div className="rounded-ops border border-ops-border bg-ops-alt p-3 text-xs">
                      <p className="font-medium">Task classification</p>
                      <p className="mt-1">
                        {routingResult.classification.category} ·{" "}
                        {routingResult.classification.task_type}
                      </p>
                      <p className="mt-1 text-ops-muted">
                        confidence {routingResult.classification.confidence} · complexity{" "}
                        {routingResult.classification.complexity}
                      </p>
                    </div>
                    <div className="rounded-ops border border-ops-border bg-ops-alt p-3 text-xs">
                      <p className="font-medium">Explanation</p>
                      <p className="mt-1 text-ops-muted">{routingResult.explanation}</p>
                    </div>
                  </div>
                  {routingResult.eligible_models.length > 0 ? (
                    <div className="mt-4 overflow-x-auto">
                      <table className="w-full min-w-[420px] text-left text-xs">
                        <thead className="text-ops-muted">
                          <tr className="border-b border-ops-border">
                            <th scope="col" className="py-2 pr-3 font-medium">
                              Eligible model
                            </th>
                            <th scope="col" className="py-2 pr-3 font-medium">
                              Score
                            </th>
                            <th scope="col" className="py-2 pr-3 font-medium">
                              Quality
                            </th>
                            <th scope="col" className="py-2 font-medium">
                              Context fit
                            </th>
                          </tr>
                        </thead>
                        <tbody>
                          {routingResult.eligible_models.map((score) => (
                            <tr
                              key={score.model_id}
                              className="border-b border-ops-border/60"
                            >
                              <td className="py-2 pr-3 font-mono break-all">{score.model_id}</td>
                              <td className="py-2 pr-3 font-mono">
                                {score.total_score.toFixed(3)}
                              </td>
                              <td className="py-2 pr-3 font-mono">
                                {score.components.expected_quality.toFixed(2)}
                              </td>
                              <td className="py-2 font-mono">
                                {score.components.context_compatibility.toFixed(2)}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : null}
                  {routingResult.execution ? (
                    <div className="mt-4 rounded-ops border border-ops-border bg-ops-alt p-3 text-xs">
                      <p className="font-medium">Execution result</p>
                      <p className="mt-1 font-mono break-all">
                        {routingResult.execution.provider}/{routingResult.execution.model} via{" "}
                        {routingResult.execution.provider_model} · attempts{" "}
                        {routingResult.execution.attempts} · retries{" "}
                        {routingResult.execution.retries}
                      </p>
                      {routingResult.execution.switches.length > 0 ? (
                        <p className="mt-1 text-ops-muted">
                          Switches: {routingResult.execution.switches.join(", ")}
                        </p>
                      ) : null}
                      {routingResult.execution.failures.length > 0 ? (
                        <ul className="mt-1 list-disc space-y-1 pl-4 text-ops-danger">
                          {routingResult.execution.failures.map((failure, index) => (
                            <li key={`${failure.model}-${failure.kind}-${index}`}>
                              {failure.model}: {failure.kind} — {failure.message}
                            </li>
                          ))}
                        </ul>
                      ) : null}
                      <p className="mt-2 whitespace-pre-wrap break-words text-ops-muted">
                        {routingResult.execution.content ?? "(no content)"}
                      </p>
                    </div>
                  ) : null}
                </>
              ) : null}
            </Card>
          </div>

          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            <Card
              title="Model evaluations"
              description="Run a deterministic mock benchmark suite on selected models. Synthetic only; no provider keys or live calls."
            >
              <form className="space-y-3" onSubmit={submitEvaluation}>
                <div className="grid gap-3 md:grid-cols-2">
                  <Select
                    label="Evaluation task type"
                    value={evaluationTaskType}
                    onChange={(event) => setEvaluationTaskType(event.target.value)}
                  >
                    {EVALUATION_TASK_TYPES.map((item) => (
                      <option key={item} value={item}>
                        {item}
                      </option>
                    ))}
                  </Select>
                  <TextInput
                    label="Evaluation models"
                    hint="Optional comma-separated model ids; blank evaluates all enabled models."
                    value={evaluationModels}
                    placeholder="mock/strong, mock/mid"
                    onChange={(event) => setEvaluationModels(event.target.value)}
                  />
                </div>
                {evaluationError ? (
                  <p role="alert" className="text-xs text-ops-danger">
                    {evaluationError}
                  </p>
                ) : null}
                <div className="flex flex-wrap items-center gap-2">
                  <Button type="submit" variant="primary" disabled={runEvaluation.isPending}>
                    {runEvaluation.isPending ? "Evaluating…" : "Run evaluation"}
                  </Button>
                  <span className="text-xs text-ops-muted">
                    Results are persisted locally with workspace scope and benchmark version.
                  </span>
                </div>
              </form>
            </Card>

            <Card
              title="Evaluation history"
              description="Stored evaluation runs with per-case results. Mock/synthetic, deterministic, and safe to re-run."
            >
              {evaluations.isLoading ? (
                <Spinner label="Loading evaluations" />
              ) : evaluations.isError ? (
                <Callout tone="danger" title="Evaluations unavailable">
                  Could not load evaluations:{" "}
                  {evaluations.error instanceof Error
                    ? evaluations.error.message
                    : "request failed"}
                  .
                </Callout>
              ) : evaluationRuns.length === 0 ? (
                <EmptyState
                  title="No evaluations recorded"
                  description="Run a mock benchmark above to persist the first evaluation."
                />
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[480px] text-left text-xs">
                    <thead className="text-ops-muted">
                      <tr className="border-b border-ops-border">
                        <th scope="col" className="py-2 pr-3 font-medium">Eval</th>
                        <th scope="col" className="py-2 pr-3 font-medium">Task type</th>
                        <th scope="col" className="py-2 pr-3 font-medium">Status</th>
                        <th scope="col" className="py-2 pr-3 font-medium">Models</th>
                        <th scope="col" className="py-2 pr-3 font-medium">Cases</th>
                        <th scope="col" className="py-2 font-medium">When</th>
                      </tr>
                    </thead>
                    <tbody>
                      {evaluationRuns.map((entry) => (
                        <tr key={entry.eval_id} className="border-b border-ops-border/60">
                          <td className="py-2 pr-3">
                            <button
                              type="button"
                              className="font-mono underline"
                              onClick={() => setSelectedEvalId(entry.eval_id)}
                            >
                              {entry.eval_id}
                            </button>
                          </td>
                          <td className="py-2 pr-3">{entry.task_type}</td>
                          <td className="py-2 pr-3">
                            <Badge tone={entry.status === "completed" ? "ok" : entry.status === "failed" ? "danger" : "warn"}>
                              {entry.status}
                            </Badge>
                          </td>
                          <td className="py-2 pr-3 break-all">
                            {entry.models.map((model) => model.model_id).join(", ")}
                          </td>
                          <td className="py-2 pr-3 font-mono">{entry.result_count}</td>
                          <td className="py-2">{timeAgo(entry.completed_at ?? entry.created_at)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          </div>

          {selectedEvalId ? (
            <div className="mt-4">
              <Card
                title={`Evaluation results · ${selectedEvalId}`}
                description="Deterministic per-case mock results. Output digests only; no prompt or completion text."
                actions={<Badge tone="muted">{selectedResults?.benchmark_version ?? "benchmarks-v1"}</Badge>}
              >
                {evaluationResults.isLoading && !selectedResults ? (
                  <Spinner label="Loading evaluation results" />
                ) : evaluationResults.isError && !selectedResults ? (
                  <Callout tone="danger" title="Evaluation results unavailable">
                    Could not load results:{" "}
                    {evaluationResults.error instanceof Error
                      ? evaluationResults.error.message
                      : "request failed"}
                    .
                  </Callout>
                ) : selectedResults ? (
                  <>
                    <p className="mb-3 text-xs text-ops-muted">
                      {selectedResults.task_type} · status {selectedResults.status} ·{" "}
                      {selectedResults.total} cases
                      {selectedResults.summary
                        ? ` · avg success ${selectedResults.summary.avg_success_rate} · avg correctness ${selectedResults.summary.avg_correctness}`
                        : ""}
                      {selectedResults.error ? ` · error: ${selectedResults.error}` : ""}
                    </p>
                    {selectedResults.results.length === 0 ? (
                      <EmptyState
                        title="No results recorded"
                        description="This evaluation has no per-case results."
                      />
                    ) : (
                      <div className="overflow-x-auto">
                        <table className="w-full min-w-[720px] text-left text-xs">
                          <thead className="text-ops-muted">
                            <tr className="border-b border-ops-border">
                              <th scope="col" className="py-2 pr-3 font-medium">Task</th>
                              <th scope="col" className="py-2 pr-3 font-medium">Model</th>
                              <th scope="col" className="py-2 pr-3 font-medium">Provider</th>
                              <th scope="col" className="py-2 pr-3 font-medium">Status</th>
                              <th scope="col" className="py-2 pr-3 font-medium">Correctness</th>
                              <th scope="col" className="py-2 pr-3 font-medium">Tool</th>
                              <th scope="col" className="py-2 pr-3 font-medium">Latency</th>
                              <th scope="col" className="py-2 font-medium">Error</th>
                            </tr>
                          </thead>
                          <tbody>
                            {selectedResults.results.map((row, index) => (
                              <tr
                                key={`${row.task_id}-${row.model_id}-${index}`}
                                className="border-b border-ops-border/60"
                              >
                                <td className="py-2 pr-3 font-mono break-all">{row.task_id}</td>
                                <td className="py-2 pr-3 font-mono break-all">{row.model_id}</td>
                                <td className="py-2 pr-3">{row.provider}</td>
                                <td className="py-2 pr-3">
                                  <Badge tone={row.success ? "ok" : "danger"}>
                                    {row.success ? "pass" : "fail"}
                                  </Badge>
                                </td>
                                <td className="py-2 pr-3 font-mono">
                                  {row.correctness_score.toFixed(2)}
                                </td>
                                <td className="py-2 pr-3">{row.tool_success ? "yes" : "no"}</td>
                                <td className="py-2 pr-3 font-mono">
                                  {row.latency_ms === null ? "—" : `${row.latency_ms} ms`}
                                </td>
                                <td className="py-2">{row.error_message ?? "—"}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </>
                ) : (
                  <EmptyState
                    title="Select an evaluation"
                    description="Choose an evaluation run to inspect its per-case results."
                  />
                )}
              </Card>
            </div>
          ) : null}

          <div className="mt-4 space-y-4">
            {lab.isLoading ? (
              <Spinner label="Loading Router Lab records" />
            ) : lab.isError ? (
              <Callout tone="danger" title="Router Lab unavailable">
                Could not load comparison records:{" "}
                {lab.error instanceof Error ? lab.error.message : "request failed"}.
              </Callout>
            ) : active ? (
              <ComparisonCard entry={active} heading="Latest measured comparison" />
            ) : (
              <Card title="Latest measured comparison">
                <EmptyState
                  title="No comparisons recorded"
                  description="Run a task above to capture measured latency, tokens, and cost across models."
                />
              </Card>
            )}

            <Card
              title="Recent comparisons"
              description="Measured runs stored in the local Router Lab JSONL log. No prompt text is included."
            >
              {history.length === 0 ? (
                <EmptyState
                  title="No earlier comparisons"
                  description="Older comparison records will appear here with digest-only task references."
                />
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[640px] text-left text-xs">
                    <thead className="text-ops-muted">
                      <tr className="border-b border-ops-border">
                        <th scope="col" className="py-2 pr-3 font-medium">Comparison</th>
                        <th scope="col" className="py-2 pr-3 font-medium">When</th>
                        <th scope="col" className="py-2 pr-3 font-medium">Compared</th>
                        <th scope="col" className="py-2 pr-3 font-medium">Mode</th>
                        <th scope="col" className="py-2 pr-3 font-medium">Task digest</th>
                        <th scope="col" className="py-2 font-medium">Models</th>
                      </tr>
                    </thead>
                    <tbody>
                      {history.map((entry) => (
                        <tr key={entry.comparison_id} className="border-b border-ops-border/60">
                          <td className="py-2 pr-3 font-mono">{entry.comparison_id}</td>
                          <td className="py-2 pr-3">{timeAgo(entry.at)}</td>
                          <td className="py-2 pr-3 font-mono">
                            {entry.compared}/{entry.results.length}
                          </td>
                          <td className="py-2 pr-3">{entry.mode}</td>
                          <td className="py-2 pr-3 font-mono break-all">
                            {entry.task_sha256.slice(0, 16)}…
                          </td>
                          <td className="py-2 break-all">
                            {entry.results.map((row) => row.model).join(", ")}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>

            <div className="grid gap-4 lg:grid-cols-2">
              <Card
                title="Circuits"
                description="Open circuits are skipped until their cooldown elapses."
              >
                {circuits.length === 0 ? (
                  <EmptyState
                    title="All circuits closed"
                    description="No provider/model failure state is currently tracked."
                  />
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full min-w-[420px] text-left text-xs">
                      <thead className="text-ops-muted">
                        <tr className="border-b border-ops-border">
                          <th scope="col" className="py-2 pr-3 font-medium">Provider</th>
                          <th scope="col" className="py-2 pr-3 font-medium">Model</th>
                          <th scope="col" className="py-2 pr-3 font-medium">Failures</th>
                          <th scope="col" className="py-2 pr-3 font-medium">State</th>
                          <th scope="col" className="py-2 font-medium">Retry</th>
                        </tr>
                      </thead>
                      <tbody>
                        {circuits.map((row) => (
                          <tr
                            key={`${row.provider}/${row.model}`}
                            className="border-b border-ops-border/60"
                          >
                            <td className="py-2 pr-3">{row.provider}</td>
                            <td className="py-2 pr-3 font-mono break-all">{row.model}</td>
                            <td className="py-2 pr-3 font-mono">{row.failures}</td>
                            <td className="py-2 pr-3">
                              <Badge tone={row.is_open ? "danger" : "warn"}>
                                {row.is_open ? "open" : "closed"}
                              </Badge>
                            </td>
                            <td className="py-2 font-mono">
                              {row.is_open
                                ? row.retry_in_seconds !== null
                                  ? `${row.retry_in_seconds}s`
                                  : formatDateTime(row.open_until)
                                : "now"}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </Card>

              <Card
                title="Routing history"
                description="Every routed request records candidates, drops, attempts, retries, switches, and the selected model without prompt content."
              >
                {routingHistory.length === 0 ? (
                  <EmptyState
                    title="No decisions recorded"
                    description="Explain or execute a route to create the first explain record."
                  />
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full min-w-[620px] text-left text-xs">
                      <thead className="text-ops-muted">
                        <tr className="border-b border-ops-border">
                          <th scope="col" className="py-2 pr-3 font-medium">When</th>
                          <th scope="col" className="py-2 pr-3 font-medium">Selected</th>
                          <th scope="col" className="py-2 pr-3 font-medium">Attempts</th>
                          <th scope="col" className="py-2 pr-3 font-medium">Retries</th>
                          <th scope="col" className="py-2 pr-3 font-medium">Switches</th>
                          <th scope="col" className="py-2 font-medium">Reason</th>
                        </tr>
                      </thead>
                      <tbody>
                        {routingHistory.map((entry, index) => (
                          <tr
                            key={`${entry.timestamp ?? "decision"}-${index}`}
                            className="border-b border-ops-border/60"
                          >
                            <td className="py-2 pr-3 whitespace-nowrap">
                              {timeAgo(entry.timestamp ?? null)}
                            </td>
                            <td className="py-2 pr-3 font-mono break-all">
                              {entry.selected
                                ? `${entry.selected.provider ?? ""}/${entry.selected.model ?? ""}`
                                : "no model"}
                              {entry.fallback_used ? (
                                <span className="block text-ops-muted">
                                  fallback: {entry.fallback_reason ?? "yes"}
                                </span>
                              ) : null}
                            </td>
                            <td className="py-2 pr-3 font-mono">{entry.attempts ?? "—"}</td>
                            <td className="py-2 pr-3 font-mono">{entry.retries ?? "—"}</td>
                            <td className="py-2 pr-3 font-mono break-all">
                              {entry.switches && entry.switches.length > 0
                                ? entry.switches.join(", ")
                                : "—"}
                            </td>
                            <td className="py-2">
                              {entry.plain_reason ?? entry.reason ?? "—"}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </Card>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
