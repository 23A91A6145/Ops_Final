import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type {
  WorkflowCitationCreateRequest,
  WorkflowGateCreateRequest,
  WorkflowRecord,
  WorkflowSnapshot,
  WorkflowTaskCreateRequest,
  WorkflowTaskRecord,
} from "@ops/contracts";
import { timeAgo } from "@ops/shared";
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
  TextArea,
  TextInput,
} from "../components/ui";
import { api, ensureCsrf, queryKeys } from "../lib/api";
import { useToast } from "../lib/toast-context";

const STAGES = [
  "research",
  "planning",
  "implementation",
  "verification",
  "review",
  "release",
] as const;
const TASK_STATUSES = ["todo", "in_progress", "blocked", "done"] as const;
const WORKFLOW_STATES = [
  "planned",
  "active",
  "blocked",
  "release_ready",
  "completed",
] as const;
const GATE_NAMES = [...STAGES, "merge"] as const;
const RISKS = ["low", "medium", "high"] as const;
const PRIORITIES = ["low", "medium", "high"] as const;
const selectClass =
  "ops-select ops-control w-full rounded-ops border border-ops-border bg-ops-alt px-3 py-2 pr-9 text-sm text-ops-text";

function statusTone(status: string): "ok" | "warn" | "danger" | "accent" | "muted" {
  if (status === "done" || status === "approved" || status === "completed") return "ok";
  if (status === "blocked" || status === "rejected") return "danger";
  if (status === "in_progress" || status === "active" || status === "pending") return "accent";
  if (status === "release_ready") return "warn";
  return "muted";
}

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error ? error.message : fallback;
}

function TaskRow({
  task,
  onStatusChange,
  pending,
}: {
  task: WorkflowTaskRecord;
  onStatusChange: (status: WorkflowTaskRecord["status"]) => void;
  pending: boolean;
}) {
  return (
    <li className="rounded-ops border border-ops-border bg-ops-alt p-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="font-medium">{task.title}</p>
          <div className="mt-1 flex flex-wrap items-center gap-2">
            <Badge tone="accent">{task.stage}</Badge>
            <Badge tone={statusTone(task.status)}>{task.status}</Badge>
            <Badge>priority: {task.priority}</Badge>
            <Badge tone={task.risk === "high" ? "danger" : "muted"}>risk: {task.risk}</Badge>
            {task.estimate_minutes ? (
              <span className="text-xs text-ops-muted">{task.estimate_minutes} min estimate</span>
            ) : null}
          </div>
        </div>
        <label className="block text-xs text-ops-muted">
          <span className="sr-only">Status for {task.title}</span>
          <select
            aria-label={`Status for ${task.title}`}
            className={selectClass}
            value={task.status}
            disabled={pending}
            onChange={(event) => onStatusChange(event.target.value as WorkflowTaskRecord["status"])}
          >
            {TASK_STATUSES.map((status) => (
              <option key={status} value={status}>
                {status}
              </option>
            ))}
          </select>
        </label>
      </div>
    </li>
  );
}

function WorkflowDetail({
  workflowId,
  snapshot,
}: {
  workflowId: string;
  snapshot: WorkflowSnapshot;
}) {
  const { notify } = useToast();
  const queryClient = useQueryClient();
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [taskTitle, setTaskTitle] = useState("");
  const [taskStage, setTaskStage] = useState<string>("planning");
  const [taskPriority, setTaskPriority] = useState<string>("medium");
  const [taskRisk, setTaskRisk] = useState<string>("medium");
  const [taskEstimate, setTaskEstimate] = useState("");
  const [claim, setClaim] = useState("");
  const [citationLabel, setCitationLabel] = useState<"fact" | "assumption">("fact");
  const [sourceUrl, setSourceUrl] = useState("");
  const [excerpt, setExcerpt] = useState("");
  const [gateName, setGateName] = useState<string>("review");
  const [gateRisk, setGateRisk] = useState<string>("medium");
  const [gateSummary, setGateSummary] = useState("");
  const [gateNotes, setGateNotes] = useState<Record<string, string>>({});

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["workflows"] });
  };

  const readiness = useQuery({
    queryKey: queryKeys.workflowReadiness(workflowId),
    queryFn: () => api.workflowReleaseReadiness(workflowId),
  });

  const setStatus = useMutation({
    mutationFn: async (status: WorkflowRecord["status"]) => {
      await ensureCsrf();
      return api.setWorkflowStatus(workflowId, { status });
    },
    onSuccess: (result) => {
      refresh();
      notify(`Workflow status set to ${result.workflow.status}.`, { tone: "ok" });
    },
    onError: (error: unknown) => {
      notify(errorMessage(error, "Could not update workflow status."), { tone: "danger" });
    },
  });

  const deleteWorkflow = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api.deleteWorkflow(workflowId);
    },
    onSuccess: () => {
      setConfirmDelete(false);
      refresh();
      notify("Workflow deleted.", { tone: "ok" });
    },
    onError: (error: unknown) => {
      notify(errorMessage(error, "Could not delete workflow."), { tone: "danger" });
    },
  });

  const addTask = useMutation({
    mutationFn: async (payload: WorkflowTaskCreateRequest) => {
      await ensureCsrf();
      return api.addWorkflowTask(workflowId, payload);
    },
    onSuccess: (result) => {
      setTaskTitle("");
      setTaskEstimate("");
      refresh();
      notify(`Task "${result.task.title}" added.`, { tone: "ok" });
    },
    onError: (error: unknown) => {
      notify(errorMessage(error, "Could not add task."), { tone: "danger" });
    },
  });

  const updateTask = useMutation({
    mutationFn: async ({
      taskId,
      status,
    }: {
      taskId: string;
      status: WorkflowTaskRecord["status"];
    }) => {
      await ensureCsrf();
      return api.updateWorkflowTask(workflowId, taskId, { status });
    },
    onSuccess: () => {
      refresh();
    },
    onError: (error: unknown) => {
      notify(errorMessage(error, "Could not update task."), { tone: "danger" });
    },
  });

  const addCitation = useMutation({
    mutationFn: async (payload: WorkflowCitationCreateRequest) => {
      await ensureCsrf();
      return api.addWorkflowCitation(workflowId, payload);
    },
    onSuccess: (result) => {
      setClaim("");
      setSourceUrl("");
      setExcerpt("");
      refresh();
      notify(`Saved ${result.citation.label} citation.`, { tone: "ok" });
    },
    onError: (error: unknown) => {
      notify(errorMessage(error, "Could not add citation."), { tone: "danger" });
    },
  });

  const addGate = useMutation({
    mutationFn: async (payload: WorkflowGateCreateRequest) => {
      await ensureCsrf();
      return api.addWorkflowGate(workflowId, payload);
    },
    onSuccess: (result) => {
      setGateSummary("");
      refresh();
      notify(`Requested ${result.gate.name} approval gate.`, { tone: "ok" });
    },
    onError: (error: unknown) => {
      notify(errorMessage(error, "Could not request gate."), { tone: "danger" });
    },
  });

  const decideGate = useMutation({
    mutationFn: async ({
      gateId,
      decision,
    }: {
      gateId: string;
      decision: "approve" | "reject";
    }) => {
      await ensureCsrf();
      return api.decideWorkflowGate(workflowId, gateId, {
        decision,
        note: gateNotes[gateId] ?? "",
      });
    },
    onSuccess: (result) => {
      setGateNotes((current) => ({ ...current, [result.gate.gate_id]: "" }));
      refresh();
      notify(`Gate ${result.gate.name} ${result.gate.state}.`, { tone: "ok" });
    },
    onError: (error: unknown) => {
      notify(errorMessage(error, "Could not decide gate."), { tone: "danger" });
    },
  });

  const tasks = snapshot.tasks;
  const citations = snapshot.citations;
  const gates = snapshot.gates;
  const doneCount = tasks.filter((task) => task.status === "done").length;
  const facts = citations.filter((item) => item.label === "fact").length;
  const assumptions = citations.filter((item) => item.label === "assumption").length;
  const approvedGates = gates.filter((gate) => gate.state === "approved").length;
  const report = readiness.data;

  const submitTask = (event: FormEvent) => {
    event.preventDefault();
    if (!taskTitle.trim()) {
      notify("Enter a task title first.", { tone: "warn" });
      return;
    }
    let estimate: number | null = null;
    if (taskEstimate.trim()) {
      estimate = Number(taskEstimate);
      if (!Number.isInteger(estimate) || estimate < 1 || estimate > 100_000) {
        notify("Estimate must be a whole number between 1 and 100000 minutes.", { tone: "warn" });
        return;
      }
    }
    addTask.mutate({
      title: taskTitle.trim(),
      stage: taskStage as WorkflowTaskCreateRequest["stage"],
      status: "todo",
      priority: taskPriority as WorkflowTaskCreateRequest["priority"],
      risk: taskRisk as WorkflowTaskCreateRequest["risk"],
      estimate_minutes: estimate,
    });
  };

  const submitCitation = (event: FormEvent) => {
    event.preventDefault();
    if (!claim.trim()) {
      notify("Enter a claim first.", { tone: "warn" });
      return;
    }
    addCitation.mutate({
      claim: claim.trim(),
      label: citationLabel,
      source_url: sourceUrl.trim() || null,
      excerpt: excerpt.trim() || null,
    });
  };

  const submitGate = (event: FormEvent) => {
    event.preventDefault();
    if (!gateSummary.trim()) {
      notify("Describe what the gate approves.", { tone: "warn" });
      return;
    }
    addGate.mutate({
      name: gateName as WorkflowGateCreateRequest["name"],
      risk: gateRisk as WorkflowGateCreateRequest["risk"],
      summary: gateSummary.trim(),
    });
  };

  return (
    <div className="space-y-4">
      <Card
        title={snapshot.workflow.title}
        description={`${snapshot.workflow.project_root} · created ${timeAgo(snapshot.workflow.created_at)}`}
        actions={
          <>
            <Badge tone={statusTone(snapshot.workflow.status)}>{snapshot.workflow.status}</Badge>
            {confirmDelete ? (
              <>
                <Button
                  size="sm"
                  variant="danger"
                  disabled={deleteWorkflow.isPending}
                  onClick={() => deleteWorkflow.mutate()}
                >
                  Confirm delete workflow
                </Button>
                <Button size="sm" variant="ghost" onClick={() => setConfirmDelete(false)}>
                  Cancel
                </Button>
              </>
            ) : (
              <Button size="sm" variant="danger" onClick={() => setConfirmDelete(true)}>
                Delete workflow
              </Button>
            )}
          </>
        }
      >
        <p className="whitespace-pre-wrap break-words text-sm">{snapshot.workflow.goal}</p>
        <div className="mt-3 flex flex-wrap items-end gap-3">
          <label className="block space-y-1">
            <span className="block text-xs font-medium text-ops-muted">Workflow status</span>
            <select
              aria-label="Workflow status"
              className={selectClass}
              value={snapshot.workflow.status}
              disabled={setStatus.isPending}
              onChange={(event) =>
                setStatus.mutate(event.target.value as WorkflowRecord["status"])
              }
            >
              {WORKFLOW_STATES.map((status) => (
                <option key={status} value={status}>
                  {status}
                </option>
              ))}
            </select>
          </label>
          <p className="pb-2 font-mono text-[11px] text-ops-muted">
            {snapshot.workflow.workflow_id}
          </p>
        </div>
      </Card>

      <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        <Stat label="Tasks" value={`${doneCount}/${tasks.length}`} hint="done / total" />
        <Stat
          label="Citations"
          value={`${facts} fact · ${assumptions} assumption`}
          hint="facts require URL + excerpt"
        />
        <Stat label="Approval gates" value={`${approvedGates}/${gates.length}`} hint="approved / total" />
        <Stat
          label="Release planning"
          value={report ? (report.ready_for_release_planning ? "Ready" : "Blocked") : "…"}
          hint="planning check only"
        />
      </div>

      <Card
        title="Release readiness"
        description="Planning and configuration check only. No deployment, publish, tag, or push is executed."
        actions={
          <Button size="sm" onClick={() => void readiness.refetch()}>
            Refresh readiness
          </Button>
        }
      >
        {readiness.isLoading ? (
          <Spinner label="Checking release readiness" />
        ) : readiness.isError ? (
          <Callout tone="danger" title="Readiness unavailable">
            {errorMessage(readiness.error, "Could not check release readiness.")}
          </Callout>
        ) : report ? (
          <div className="space-y-3">
            <Callout
              tone={report.ready_for_release_planning ? "accent" : "warn"}
              title={
                report.ready_for_release_planning
                  ? "Ready for release planning"
                  : "Blocked for release planning"
              }
            >
              <p>{report.note}</p>
              <p className="mt-1 font-mono text-xs">
                mode: {report.mode} · deployment_executed: {String(report.deployment_executed)}
              </p>
            </Callout>
            {report.blockers.length ? (
              <ul className="list-disc space-y-1 pl-5 text-sm" aria-label="Release blockers">
                {report.blockers.map((blocker) => (
                  <li key={blocker}>{blocker}</li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-ops-muted">No blockers recorded.</p>
            )}
            <ul className="flex flex-wrap gap-2" aria-label="Release config checks">
              {report.config_checks.map((check) => (
                <li key={check.name}>
                  <Badge tone={check.passed ? "ok" : "danger"}>
                    {check.name}: {check.passed ? "pass" : "fail"}
                  </Badge>
                </li>
              ))}
            </ul>
          </div>
        ) : null}
      </Card>

      <Card title="Task board" description="Persisted tasks across the SDLC stages.">
        <form className="mb-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-6" onSubmit={submitTask}>
          <div className="sm:col-span-2">
            <TextInput
              label="Task title"
              value={taskTitle}
              onChange={(event) => setTaskTitle(event.target.value)}
              placeholder="Verify release checklist"
            />
          </div>
          <label className="block space-y-1">
            <span className="block text-xs font-medium text-ops-muted">Stage</span>
            <select
              aria-label="Stage"
              className={selectClass}
              value={taskStage}
              onChange={(event) => setTaskStage(event.target.value)}
            >
              {STAGES.map((stage) => (
                <option key={stage} value={stage}>
                  {stage}
                </option>
              ))}
            </select>
          </label>
          <label className="block space-y-1">
            <span className="block text-xs font-medium text-ops-muted">Priority</span>
            <select
              aria-label="Priority"
              className={selectClass}
              value={taskPriority}
              onChange={(event) => setTaskPriority(event.target.value)}
            >
              {PRIORITIES.map((priority) => (
                <option key={priority} value={priority}>
                  {priority}
                </option>
              ))}
            </select>
          </label>
          <label className="block space-y-1">
            <span className="block text-xs font-medium text-ops-muted">Risk</span>
            <select
              aria-label="Risk"
              className={selectClass}
              value={taskRisk}
              onChange={(event) => setTaskRisk(event.target.value)}
            >
              {RISKS.map((risk) => (
                <option key={risk} value={risk}>
                  {risk}
                </option>
              ))}
            </select>
          </label>
          <TextInput
            label="Estimate minutes"
            type="number"
            min={1}
            max={100000}
            value={taskEstimate}
            onChange={(event) => setTaskEstimate(event.target.value)}
            placeholder="30"
          />
          <div className="sm:col-span-2 xl:col-span-6">
            <Button type="submit" variant="primary" size="sm" disabled={addTask.isPending}>
              Add task
            </Button>
          </div>
        </form>
        {tasks.length === 0 ? (
          <EmptyState
            title="No tasks yet"
            description="Add research, planning, implementation, verification, review, and release tasks to this board."
          />
        ) : (
          <ul className="space-y-2" aria-label="Workflow tasks">
            {tasks.map((task) => (
              <TaskRow
                key={task.task_id}
                task={task}
                pending={updateTask.isPending}
                onStatusChange={(status) => updateTask.mutate({ taskId: task.task_id, status })}
              />
            ))}
          </ul>
        )}
      </Card>

      <div className="grid gap-4 xl:grid-cols-2">
        <Card
          title="Research citations"
          description="Verified facts need an http(s) source URL and excerpt; assumptions stay explicitly labelled."
        >
          <form className="space-y-3" onSubmit={submitCitation}>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="block space-y-1">
                <span className="block text-xs font-medium text-ops-muted">Label</span>
                <select
                  aria-label="Label"
                  className={selectClass}
                  value={citationLabel}
                  onChange={(event) =>
                    setCitationLabel(event.target.value as "fact" | "assumption")
                  }
                >
                  <option value="fact">fact · needs source URL + excerpt</option>
                  <option value="assumption">assumption</option>
                </select>
              </label>
              <TextInput
                label="Source URL"
                value={sourceUrl}
                onChange={(event) => setSourceUrl(event.target.value)}
                placeholder="https://docs.pytest.org/en/stable/"
              />
            </div>
            <TextInput
              label="Claim"
              value={claim}
              onChange={(event) => setClaim(event.target.value)}
              placeholder="Tests pass locally"
            />
            <TextArea
              label="Excerpt"
              value={excerpt}
              onChange={(event) => setExcerpt(event.target.value)}
              placeholder="Quoted evidence from the source"
            />
            <Button type="submit" variant="primary" size="sm" disabled={addCitation.isPending}>
              Add citation
            </Button>
          </form>
          <div className="mt-4">
            {citations.length === 0 ? (
              <EmptyState
                title="No citations yet"
                description="Record facts with sources and assumptions separately so planning never hides which is which."
              />
            ) : (
              <ul className="space-y-2" aria-label="Workflow citations">
                {citations.map((citation) => (
                  <li
                    key={citation.citation_id}
                    className="rounded-ops border border-ops-border bg-ops-alt p-3"
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge tone={citation.label === "fact" ? "ok" : "warn"}>
                        {citation.label}
                      </Badge>
                      <span className="text-xs text-ops-muted">by {citation.created_by}</span>
                    </div>
                    <p className="mt-2 whitespace-pre-wrap break-words text-sm">{citation.claim}</p>
                    {citation.source_url ? (
                      <a
                        href={citation.source_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="mt-1 block break-all text-xs text-ops-accent underline"
                      >
                        {citation.source_url}
                      </a>
                    ) : null}
                    {citation.excerpt ? (
                      <blockquote className="mt-2 border-l-2 border-ops-border pl-2 text-xs text-ops-muted">
                        {citation.excerpt}
                      </blockquote>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </Card>

        <Card
          title="Approval gates"
          description="Gates record explicit approve/reject decisions; release remains blocked until the release gate is approved."
        >
          <form className="space-y-3" onSubmit={submitGate}>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="block space-y-1">
                <span className="block text-xs font-medium text-ops-muted">Gate</span>
                <select
                  aria-label="Gate"
                  className={selectClass}
                  value={gateName}
                  onChange={(event) => setGateName(event.target.value)}
                >
                  {GATE_NAMES.map((name) => (
                    <option key={name} value={name}>
                      {name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block space-y-1">
                <span className="block text-xs font-medium text-ops-muted">Gate risk</span>
                <select
                  aria-label="Gate risk"
                  className={selectClass}
                  value={gateRisk}
                  onChange={(event) => setGateRisk(event.target.value)}
                >
                  {RISKS.map((risk) => (
                    <option key={risk} value={risk}>
                      {risk}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <TextArea
              label="Gate summary"
              value={gateSummary}
              onChange={(event) => setGateSummary(event.target.value)}
              placeholder="Approve the release plan only; nothing is deployed"
            />
            <Button type="submit" variant="primary" size="sm" disabled={addGate.isPending}>
              Request gate
            </Button>
          </form>
          <div className="mt-4">
            {gates.length === 0 ? (
              <EmptyState
                title="No approval gates"
                description="Request review or release gates so risky transitions require an explicit decision."
              />
            ) : (
              <ul className="space-y-2" aria-label="Workflow gates">
                {gates.map((gate) => (
                  <li
                    key={gate.gate_id}
                    className="rounded-ops border border-ops-border bg-ops-alt p-3"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-medium">{gate.name}</span>
                        <Badge tone={gate.risk === "high" ? "danger" : "muted"}>
                          risk: {gate.risk}
                        </Badge>
                        <Badge tone={statusTone(gate.state)}>{gate.state}</Badge>
                      </div>
                      <span className="text-xs text-ops-muted">
                        requested by {gate.requested_by}
                      </span>
                    </div>
                    <p className="mt-2 whitespace-pre-wrap break-words text-sm">{gate.summary}</p>
                    {gate.decided_by ? (
                      <p className="mt-1 text-xs text-ops-muted">
                        {gate.state} by {gate.decided_by}
                        {gate.note ? `: ${gate.note}` : ""}
                      </p>
                    ) : null}
                    {gate.state === "pending" ? (
                      <div className="mt-3 flex flex-wrap items-end gap-2">
                        <div className="min-w-[12rem] flex-1">
                          <TextInput
                            label={`Decision note for ${gate.name}`}
                            value={gateNotes[gate.gate_id] ?? ""}
                            onChange={(event) =>
                              setGateNotes((current) => ({
                                ...current,
                                [gate.gate_id]: event.target.value,
                              }))
                            }
                            placeholder="Why this decision is safe"
                          />
                        </div>
                        <Button
                          size="sm"
                          variant="primary"
                          aria-label={`Approve ${gate.name}`}
                          disabled={decideGate.isPending}
                          onClick={() => decideGate.mutate({ gateId: gate.gate_id, decision: "approve" })}
                        >
                          Approve
                        </Button>
                        <Button
                          size="sm"
                          variant="danger"
                          aria-label={`Reject ${gate.name}`}
                          disabled={decideGate.isPending}
                          onClick={() => decideGate.mutate({ gateId: gate.gate_id, decision: "reject" })}
                        >
                          Reject
                        </Button>
                      </div>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </Card>
      </div>
    </div>
  );
}

export function WorkflowsPage() {
  const { notify } = useToast();
  const queryClient = useQueryClient();
  const [title, setTitle] = useState("");
  const [goal, setGoal] = useState("");
  const [rootInput, setRootInput] = useState(".");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const workflows = useQuery({
    queryKey: queryKeys.workflows,
    queryFn: () => api.workflows({ limit: 50 }),
  });

  const rows = workflows.data?.workflows ?? [];
  const activeId =
    selectedId && rows.some((item) => item.workflow_id === selectedId)
      ? selectedId
      : (rows[0]?.workflow_id ?? null);

  const snapshot = useQuery({
    queryKey: queryKeys.workflow(activeId ?? ""),
    queryFn: () => api.workflow(activeId as string),
    enabled: Boolean(activeId),
  });

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["workflows"] });
  };

  const createWorkflow = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api.createWorkflow({
        title: title.trim(),
        goal: goal.trim(),
        root: rootInput.trim() || ".",
      });
    },
    onSuccess: (result) => {
      setTitle("");
      setGoal("");
      setSelectedId(result.workflow.workflow_id);
      refresh();
      notify(`Workflow "${result.workflow.title}" created.`, { tone: "ok" });
    },
    onError: (error: unknown) => {
      notify(errorMessage(error, "Could not create workflow."), { tone: "danger" });
    },
  });

  const submitWorkflow = (event: FormEvent) => {
    event.preventDefault();
    if (!title.trim() || !goal.trim()) {
      notify("Enter a workflow title and goal.", { tone: "warn" });
      return;
    }
    createWorkflow.mutate();
  };

  return (
    <div>
      <PageHeader
        title="SDLC Workflows"
        description="Persisted roadmap and task board with research citations, approval gates, and planning-only release checks."
        actions={
          <Button size="sm" onClick={() => refresh()}>
            Refresh
          </Button>
        }
      />

      <Card
        className="mb-4"
        title="New workflow"
        description="Workflows are scoped to your workspace. Release readiness never deploys or publishes anything."
      >
        <form className="grid gap-3 md:grid-cols-3" onSubmit={submitWorkflow} data-testid="workflow-create-form">
          <TextInput
            label="Workflow title"
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            placeholder="Ship release 0.1"
            data-testid="workflow-title"
          />
          <div className="md:col-span-2">
            <TextInput
              label="Project root"
              value={rootInput}
              onChange={(event) => setRootInput(event.target.value)}
              placeholder="."
              data-testid="workflow-root"
            />
          </div>
          <div className="md:col-span-3">
            <TextArea
              label="Goal"
              value={goal}
              onChange={(event) => setGoal(event.target.value)}
              placeholder="Research, plan, implement, verify, review, and prepare release notes"
              data-testid="workflow-goal"
            />
          </div>
          <div className="md:col-span-3">
            <Button type="submit" variant="primary" disabled={createWorkflow.isPending} data-testid="workflow-create-submit">
              Create workflow
            </Button>
          </div>
        </form>
      </Card>

      <Card
        className="mb-4"
        title="Workflow boards"
        description="Select a persisted workflow board to inspect its tasks, citations, gates, and readiness."
      >
        {workflows.isLoading ? (
          <Spinner label="Loading workflows" />
        ) : workflows.isError ? (
          <Callout tone="danger" title="Workflows unavailable">
            {errorMessage(workflows.error, "Could not load workflows. Sign in and retry.")}
          </Callout>
        ) : rows.length === 0 ? (
          <EmptyState
            title="No workflows yet"
            description="Create a workflow above to track research citations, approval gates, and release prep without fake progress."
          />
        ) : (
          <ul className="space-y-2" aria-label="Workflow boards">
            {rows.map((workflow) => (
              <li
                key={workflow.workflow_id}
                className="flex flex-wrap items-start justify-between gap-3 rounded-ops border border-ops-border bg-ops-alt p-3"
              >
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-medium">{workflow.title}</span>
                    <Badge tone={statusTone(workflow.status)}>{workflow.status}</Badge>
                  </div>
                  <p className="mt-1 line-clamp-2 break-words text-xs text-ops-muted">
                    {workflow.goal}
                  </p>
                  <p className="mt-1 font-mono text-[11px] text-ops-muted">
                    {workflow.project_root}
                  </p>
                </div>
                <Button
                  size="sm"
                  variant={workflow.workflow_id === activeId ? "primary" : "secondary"}
                  aria-label={`Open ${workflow.title}`}
                  onClick={() => setSelectedId(workflow.workflow_id)}
                >
                  {workflow.workflow_id === activeId ? "Selected" : "Open"}
                </Button>
              </li>
            ))}
          </ul>
        )}
      </Card>

      {activeId ? (
        snapshot.isLoading ? (
          <Spinner label="Loading workflow board" />
        ) : snapshot.isError ? (
          <Callout tone="danger" title="Workflow unavailable">
            {errorMessage(snapshot.error, "Could not load the selected workflow.")}
          </Callout>
        ) : snapshot.data ? (
          <WorkflowDetail workflowId={activeId} snapshot={snapshot.data} />
        ) : null
      ) : null}
    </div>
  );
}
