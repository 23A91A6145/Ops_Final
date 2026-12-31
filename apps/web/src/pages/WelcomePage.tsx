import { useMutation, useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Badge, Button, Callout, Card } from "../components/ui";
import { api, ensureCsrf } from "../lib/api";

export function WelcomePage() {
  const health = useQuery({
    queryKey: ["health"],
    queryFn: () => api.health(),
  });
  const demo = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api.runDemo({ project_root: "." });
    },
  });

  const gatewayOnline = health.data?.status === "ok";
  const gatewayLabel = health.isLoading
    ? "Checking gateway…"
    : health.isError || !gatewayOnline
      ? "Gateway offline"
      : "Gateway online";

  return (
    <div className="mx-auto max-w-3xl py-6">
      <section className="ops-card ops-surface-tint relative overflow-hidden p-6 sm:p-8">
        <div className="flex flex-wrap items-center gap-2">
          <p className="ops-eyebrow">Local-first control</p>
          <Badge tone={gatewayOnline ? "ok" : health.isLoading ? "muted" : "danger"}>
            {gatewayLabel}
          </Badge>
        </div>
        <h1 className="mt-3 text-2xl font-semibold tracking-tight sm:text-3xl">
          Welcome to Ops
        </h1>
        <p className="mt-2 max-w-xl text-sm leading-relaxed text-ops-muted">
          Never stall at a free limit. Ops finishes your task by your deadline, inside your
          limits — local-first, with no account required.
        </p>
        <div className="mt-5 flex flex-wrap gap-2">
          <Button
            variant="primary"
            onClick={() => demo.mutate()}
            disabled={demo.isPending}
          >
            {demo.isPending ? "Running demo…" : "Start 60-second demo"}
          </Button>
          <Link
            to="/extensions"
            className="ops-control inline-flex h-9 items-center rounded-ops border border-ops-border bg-ops-alt px-3.5 text-sm hover:border-ops-accent"
          >
            Connect my agent
          </Link>
          <Link
            to="/providers"
            className="ops-control inline-flex h-9 items-center rounded-ops border border-ops-border bg-ops-alt px-3.5 text-sm hover:border-ops-accent"
          >
            Add providers
          </Link>
        </div>
      </section>

      {demo.isError ? (
        <Callout tone="danger" title="Demo failed">
          {demo.error instanceof Error ? demo.error.message : "The demo could not be started."}
        </Callout>
      ) : null}

      {demo.data ? (
        <Card
          title="60-second demo complete"
          description={demo.data.demo.explanation}
          className="mt-4"
          actions={<Badge tone={demo.data.state === "DONE" ? "ok" : "warn"}>{demo.data.state}</Badge>}
        >
          <dl className="grid gap-3 text-sm sm:grid-cols-3">
            <div>
              <dt className="text-xs text-ops-muted">Model switches</dt>
              <dd className="mt-0.5 font-medium">
                {demo.data.demo.model_switches.length > 0
                  ? demo.data.demo.model_switches.join(", ")
                  : "none"}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-ops-muted">Provider A calls</dt>
              <dd className="mt-0.5 font-medium">{demo.data.demo.provider_a_calls}</dd>
            </div>
            <div>
              <dt className="text-xs text-ops-muted">Provider B calls</dt>
              <dd className="mt-0.5 font-medium">{demo.data.demo.provider_b_calls}</dd>
            </div>
          </dl>
          {demo.data.session_id ? (
            <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-ops-border pt-3">
              <span className="text-xs text-ops-muted">
                Session <span className="font-mono">{demo.data.session_id}</span>
              </span>
              <Link
                className="inline-flex rounded-ops border border-ops-border bg-ops-alt px-3 py-1.5 text-xs font-medium hover:border-ops-accent"
                to={`/sessions?session_id=${encodeURIComponent(demo.data.session_id)}&tab=stream`}
              >
                View live stream
              </Link>
              <Link
                className="inline-flex rounded-ops border border-ops-border bg-ops-alt px-3 py-1.5 text-xs font-medium hover:border-ops-accent"
                to={`/sessions?session_id=${encodeURIComponent(demo.data.session_id)}&tab=checkpoints`}
              >
                View checkpoints
              </Link>
            </div>
          ) : null}
        </Card>
      ) : null}
    </div>
  );
}
