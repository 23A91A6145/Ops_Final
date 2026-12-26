import { useMutation } from "@tanstack/react-query";
import type { PlanAssignment, PlanResponse } from "@ops/contracts";
import { formatDateTime, formatTokens, formatUsd } from "@ops/shared";
import { useState, type FormEvent } from "react";
import {
  Badge,
  Button,
  Callout,
  Card,
  Checkbox,
  EmptyState,
  PageHeader,
  Stat,
  TextArea,
  TextInput,
} from "../components/ui";
import { api, ensureCsrf } from "../lib/api";
import { useToast } from "../lib/toast-context";

function localDateTimeInput(date: Date): string {
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function riskTone(risk: string): "ok" | "warn" | "danger" | "muted" {
  if (risk === "low") return "ok";
  if (risk === "medium") return "warn";
  if (risk === "high") return "danger";
  return "muted";
}

function AssignmentRow({ row }: { row: PlanAssignment }) {
  return (
    <tr className="border-b border-ops-border/60">
      <td className="py-2 pr-3">
        <p className="font-medium">{row.title}</p>
        <p className="text-[11px] text-ops-muted">
          {row.step_id} · {row.reason}
        </p>
      </td>
      <td className="py-2 pr-3 font-mono">
        {row.provider}/{row.model}
      </td>
      <td className="py-2 pr-3 font-mono">{formatDateTime(row.start_iso)}</td>
      <td className="py-2 pr-3 font-mono">{formatDateTime(row.finish_iso)}</td>
      <td className="py-2 pr-3 font-mono">{formatTokens(row.tokens)}</td>
      <td className="py-2 pr-3 font-mono">
        {formatUsd(row.cost_usd)}
        {row.paid ? <Badge tone="warn">paid</Badge> : null}
      </td>
      <td className="py-2">
        <Badge tone={riskTone(row.risk)}>{row.risk}</Badge>
      </td>
    </tr>
  );
}

function PlanResult({ plan }: { plan: PlanResponse }) {
  return (
    <div className="space-y-4">
      <Callout tone={plan.feasible ? "accent" : "danger"} title={plan.summary}>
        {plan.feasible ? "Deadline is feasible under current assumptions." : "Deadline is at risk."}{" "}
        Confidence {plan.confidence_label} ({Number(plan.confidence).toFixed(2)}). Paid approval{" "}
        {plan.needs_paid ? "required" : "not required"}.
      </Callout>

      <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        <Stat label="ETA p50" value={formatDateTime(plan.eta_p50_iso)} hint="median estimate" />
        <Stat label="ETA p90" value={formatDateTime(plan.eta_p90_iso)} hint="upper estimate" />
        <Stat label="Deadline" value={formatDateTime(plan.deadline_iso)} hint="requested deadline" />
        <Stat
          label="Paid boundary"
          value={plan.needs_paid ? "approval needed" : "none"}
          hint={plan.feasible ? "on time" : "at risk"}
        />
      </div>

      <Card
        title="Schedule"
        description="Estimated step assignments; every row is labelled as an estimate."
        actions={<Badge tone="warn">is_estimate</Badge>}
      >
        {plan.schedule.length === 0 ? (
          <EmptyState title="No schedule rows" description="The planner returned no assignments." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-xs">
              <thead className="text-ops-muted">
                <tr className="border-b border-ops-border">
                  <th scope="col" className="py-2 pr-3 font-medium">Step</th>
                  <th scope="col" className="py-2 pr-3 font-medium">Model</th>
                  <th scope="col" className="py-2 pr-3 font-medium">Start</th>
                  <th scope="col" className="py-2 pr-3 font-medium">Finish</th>
                  <th scope="col" className="py-2 pr-3 font-medium">Tokens</th>
                  <th scope="col" className="py-2 pr-3 font-medium">Cost</th>
                  <th scope="col" className="py-2 font-medium">Risk</th>
                </tr>
              </thead>
              <tbody>
                {plan.schedule.map((row) => (
                  <AssignmentRow key={row.step_id} row={row} />
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Risks" description="Planner warnings and assumptions.">
          {plan.risks.length === 0 ? (
            <p className="text-sm text-ops-muted">No risks reported.</p>
          ) : (
            <ul className="space-y-2 text-sm">
              {plan.risks.map((risk) => (
                <li key={`${risk.code}-${risk.message}`} className="flex items-start gap-2">
                  <Badge tone={riskTone(risk.severity)}>{risk.severity}</Badge>
                  <span>{risk.message}</span>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card title="At-risk options" description="Suggested adjustments, never applied automatically.">
          {plan.options.length === 0 ? (
            <p className="text-sm text-ops-muted">No additional options suggested.</p>
          ) : (
            <ul className="list-disc space-y-1 pl-5 text-sm text-ops-muted">
              {plan.options.map((option) => (
                <li key={option}>{option}</li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </div>
  );
}

export function PlannerPage() {
  const { notify } = useToast();
  const [task, setTask] = useState("");
  const [deadline, setDeadline] = useState(() => localDateTimeInput(new Date(Date.now() + 2 * 3600_000)));
  const [projectRoot, setProjectRoot] = useState(".");
  const [isPrivate, setIsPrivate] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [plan, setPlan] = useState<PlanResponse | null>(null);

  const generate = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api.plan({
        task: task.trim(),
        deadline: new Date(deadline).toISOString(),
        project_root: projectRoot.trim() || ".",
        private: isPrivate,
      });
    },
    onSuccess: (result) => {
      setPlan(result);
      setFormError(null);
      notify("Plan generated locally.", { tone: "ok" });
    },
    onError: (error: unknown) => {
      const message = error instanceof Error ? error.message : "Plan request failed.";
      setFormError(message);
      notify(message, { tone: "danger" });
    },
  });

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!task.trim()) {
      setFormError("Task is required.");
      return;
    }
    if (!deadline) {
      setFormError("Deadline is required.");
      return;
    }
    if (Number.isNaN(new Date(deadline).getTime())) {
      setFormError("Deadline must be a valid date and time.");
      return;
    }
    setFormError(null);
    generate.mutate();
  };

  return (
    <div>
      <PageHeader
        title="Planner"
        description="Ask what fits before a deadline. Ops builds an ETA band, per-step schedule, risks, and the exact paid-approval boundary."
      />

      <div className="grid gap-4 lg:grid-cols-[minmax(0,360px)_minmax(0,1fr)]">
        <Card title="Plan a task" description="All times are local. Every duration is an estimate.">
          <form className="space-y-3" onSubmit={submit}>
            <TextArea
              label="Task"
              value={task}
              onChange={(event) => setTask(event.target.value)}
              placeholder="Fix the failing upload tests and verify the suite."
              maxLength={2000}
              required
            />
            <TextInput
              label="Deadline"
              type="datetime-local"
              value={deadline}
              onChange={(event) => setDeadline(event.target.value)}
              required
            />
            <TextInput
              label="Project root"
              value={projectRoot}
              onChange={(event) => setProjectRoot(event.target.value)}
              placeholder="."
            />
            <div className="pb-1">
              <Checkbox
                label="Private work (forces local or no-training models)"
                checked={isPrivate}
                onChange={(event) => setIsPrivate(event.target.checked)}
              />
            </div>
            {formError ? (
              <p role="alert" className="text-xs text-ops-danger">
                {formError}
              </p>
            ) : null}
            <Button type="submit" variant="primary" disabled={generate.isPending}>
              {generate.isPending ? "Generating…" : "Generate plan"}
            </Button>
          </form>
        </Card>

        <section aria-live="polite">
          {plan ? (
            <PlanResult plan={plan} />
          ) : (
            <Card title="Plan result" description="Generated locally from quota, latency, and deadline inputs.">
              <EmptyState
                title="No plan generated"
                description="Set a deadline and generate a plan to see the ETA band, schedule, risks, and paid-approval boundary."
              />
            </Card>
          )}
        </section>
      </div>
    </div>
  );
}
