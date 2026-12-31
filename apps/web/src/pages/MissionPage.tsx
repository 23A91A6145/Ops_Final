import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { formatUsd, timeAgo } from "@ops/shared";
import type {
  AgentEventRecord,
  AgentRunResponse,
  ApprovalRecord,
  JsonValue,
  WorkspaceChangeRecord,
  WorkspaceRollbackPreviewResponse,
} from "@ops/contracts";
import { Link } from "react-router-dom";
import { useState, type FormEvent } from "react";
import {
  Badge,
  Button,
  Callout,
  Card,
  Checkbox,
  EmptyState,
  PageHeader,
  Spinner,
  Stat,
  TextArea,
  TextInput,
} from "../components/ui";
import { api, ensureCsrf, queryKeys, hasWorkspaceAccess} from "../lib/api";
import { useToast } from "../lib/toast-context";
import { DiffViewer, type FileDecision } from "../components/DiffViewer";

function stateTone(state: string): "ok" | "warn" | "danger" | "muted" | "accent" {
  if (state === "DONE") {
    return "ok";
  }
  if (state === "AWAITING_APPROVAL") {
    return "warn";
  }
  if (state === "BLOCKED" || state === "FAILED") {
    return "danger";
  }
  if (state === "INTAKE" || state === "PLAN") {
    return "accent";
  }
  return "muted";
}

function taskTone(status: string): "ok" | "warn" | "danger" | "muted" | "accent" {
  const value = status.toLowerCase();
  if (value === "done" || value === "completed" || value === "ready") {
    return value === "ready" ? "accent" : "ok";
  }
  if (value === "blocked" || value === "failed" || value === "error") {
    return "danger";
  }
  if (value === "in_progress" || value === "running") {
    return "warn";
  }
  return "muted";
}

function approvalTone(state: string): "ok" | "warn" | "danger" | "muted" {
  if (state === "approved") {
    return "ok";
  }
  if (state === "pending") {
    return "warn";
  }
  if (state === "rejected") {
    return "danger";
  }
  return "muted";
}

function approvalTime(approval: ApprovalRecord): string | null {
  return approval.requested_at ?? approval.created_at ?? approval.at ?? null;
}

function textValue(value: JsonValue | undefined): string {
  if (value === null || value === undefined) {
    return "—";
  }
  if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }
  return JSON.stringify(value);
}

function PendingApprovalCard({
  approval,
  busy,
  onDecision,
  onFileDecision,
  decidingFile,
}: {
  approval: ApprovalRecord;
  busy: boolean;
  onDecision: (approval: ApprovalRecord, decision: "approve" | "reject", note: string) => void;
  onFileDecision?: (approval: ApprovalRecord, path: string, decision: FileDecision) => void;
  decidingFile?: string | null;
}) {
  const [note, setNote] = useState("");
  const rawDecisions = approval.payload?.file_decisions;
  const fileDecisions =
    rawDecisions && typeof rawDecisions === "object" && !Array.isArray(rawDecisions)
      ? (rawDecisions as Record<string, FileDecision>)
      : {};
  return (
    <article className="rounded-ops border border-ops-warn/40 bg-ops-warn/5 p-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 className="text-sm font-semibold">{approval.action || "high-risk change"}</h3>
          <p className="mt-0.5 text-xs text-ops-muted">
            {approval.session_id} · step {approval.step_index} · requested{" "}
            {timeAgo(approvalTime(approval))}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="warn">{approval.risk || "high"} risk</Badge>
          <Badge>{approval.state}</Badge>
        </div>
      </div>
      <p className="mt-2 text-sm">{approval.summary || "Review the staged diff before applying."}</p>
      {approval.files?.length ? (
        <ul className="mt-2 flex flex-wrap gap-1.5" aria-label="Affected files">
          {approval.files.map((file) => (
            <li key={file} className="rounded bg-ops-alt px-1.5 py-0.5 font-mono text-[11px]">
              {file}
            </li>
          ))}
        </ul>
      ) : null}
      {approval.diff ? (
        <details className="mt-2">
          <summary className="cursor-pointer text-xs font-medium text-ops-accent">
            Inspect staged diff
          </summary>
          <div className="mt-2">
            <DiffViewer
              diff={approval.diff}
              status="proposed"
              title="Proposed diff"
              fileDecisions={fileDecisions}
              decidingFile={decidingFile}
              onFileDecision={
                onFileDecision
                  ? (path, decision) => onFileDecision(approval, path, decision)
                  : undefined
              }
            />
          </div>
        </details>
      ) : null}
      <p className="mt-2 text-[11px] text-ops-muted">
        Nothing is written until approved. Diff digest{" "}
        <span className="font-mono">{(approval.diff_sha256 || "—").slice(0, 12)}…</span>
      </p>
      <div className="mt-3 flex flex-wrap items-end gap-2">
        <TextInput
          aria-label={`Decision note for ${approval.id}`}
          placeholder="Decision note (optional)"
          value={note}
          onChange={(event) => setNote(event.target.value)}
          className="min-w-[12rem] flex-1"
        />
        <Button
          size="sm"
          variant="primary"
          disabled={busy}
          onClick={() => onDecision(approval, "approve", note)}
        >
          Approve & resume
        </Button>
        <Button
          size="sm"
          variant="danger"
          disabled={busy}
          onClick={() => onDecision(approval, "reject", note)}
        >
          Reject
        </Button>
      </div>
    </article>
  );
}

export function MissionPage() {
  const { notify } = useToast();
  const client = useQueryClient();
  const [task, setTask] = useState("");
  const [mode, setMode] = useState<"plan" | "build">("build");
  const [projectRoot, setProjectRoot] = useState(".");
  const [verify, setVerify] = useState(true);
  const [formError, setFormError] = useState<string | null>(null);
  const [sessionInput, setSessionInput] = useState("");
  const [activeSessionId, setActiveSessionId] = useState("");
  const [run, setRun] = useState<AgentRunResponse | null>(null);
  const [historyPath, setHistoryPath] = useState<string | null>(null);
  const [preview, setPreview] = useState<WorkspaceRollbackPreviewResponse | null>(null);
  const [previewFor, setPreviewFor] = useState<string | null>(null);
  const [busyRollback, setBusyRollback] = useState("");

  const auth = useQuery({ queryKey: queryKeys.auth, queryFn: () => api.authStatus() });
  const signedIn = hasWorkspaceAccess(auth.data);

  const tasks = useQuery({
    queryKey: queryKeys.tasks,
    queryFn: () => api.listTasks(),
    enabled: signedIn,
  });
  const approvals = useQuery({
    queryKey: queryKeys.approvals,
    queryFn: () => api.approvals(),
    enabled: signedIn,
  });
  const checkpoints = useQuery({
    queryKey: queryKeys.checkpoints(activeSessionId),
    queryFn: () => api.checkpoints(activeSessionId),
    enabled: signedIn && activeSessionId.length > 0,
  });
  const events = useQuery({
    queryKey: queryKeys.agentEvents(activeSessionId),
    queryFn: () => api.agentEvents(activeSessionId),
    enabled: signedIn && activeSessionId.length > 0,
  });
  const history = useQuery({
    queryKey: ["workspace-history", projectRoot, activeSessionId, historyPath],
    queryFn: () =>
      api.workspaceChanges({
        root: projectRoot,
        limit: 25,
        ...(activeSessionId ? { session_id: activeSessionId } : {}),
        ...(historyPath ? { path: historyPath } : {}),
      }),
    enabled: signedIn,
  });

  const refreshSession = (sessionId: string) => {
    void client.invalidateQueries({ queryKey: queryKeys.approvals });
    void client.invalidateQueries({ queryKey: queryKeys.memorySessions });
    void client.invalidateQueries({ queryKey: ["workspace-history"] });
    if (sessionId) {
      void client.invalidateQueries({ queryKey: queryKeys.checkpoints(sessionId) });
      void client.invalidateQueries({ queryKey: queryKeys.agentEvents(sessionId) });
    }
  };

  const refreshAll = () => {
    refreshSession(activeSessionId);
    void client.invalidateQueries({ queryKey: queryKeys.approvals });
    void client.invalidateQueries({ queryKey: queryKeys.tasks });
    if (activeSessionId) {
      void checkpoints.refetch();
      void events.refetch();
    }
    void approvals.refetch();
    void tasks.refetch();
    void history.refetch();
  };

  const showPreview = async (record: WorkspaceChangeRecord) => {
    setBusyRollback(record.change_id);
    setPreview(null);
    setPreviewFor(record.change_id);
    try {
      await ensureCsrf();
      setPreview(await api.previewWorkspaceRollback({ root: projectRoot, change_id: record.change_id }));
    } catch (caught) {
      notify(caught instanceof Error ? caught.message : "Rollback preview failed.", {
        tone: "danger",
      });
    } finally {
      setBusyRollback("");
    }
  };

  const confirmRollback = async (record: WorkspaceChangeRecord) => {
    setBusyRollback(record.change_id);
    try {
      await ensureCsrf();
      await api.rollbackWorkspace({
        root: projectRoot,
        change_id: record.change_id,
        confirm: true,
      });
      setPreview(null);
      setPreviewFor(null);
      notify(`Restored ${record.path}.`, { tone: "ok" });
      await Promise.all([history.refetch(), events.refetch(), checkpoints.refetch()]);
    } catch (caught) {
      notify(caught instanceof Error ? caught.message : "Rollback failed.", { tone: "danger" });
    } finally {
      setBusyRollback("");
    }
  };

  const startRun = useMutation({
    mutationFn: async (payload: {
      task: string;
      project_root: string;
      verify: boolean;
      mode: "plan" | "build";
    }) => {
      await ensureCsrf();
      return api.runAgent(payload);
    },
    onSuccess: (data) => {
      setRun(data);
      setActiveSessionId(data.session_id);
      setSessionInput(data.session_id);
      setFormError(null);
      refreshSession(data.session_id);
      notify(
        data.state === "AWAITING_APPROVAL"
          ? "Mission paused for approval before applying the diff."
          : `Mission ${data.state.toLowerCase().replace(/_/g, " ")}.`,
        { tone: data.state === "BLOCKED" ? "danger" : data.state === "AWAITING_APPROVAL" ? "warn" : "ok" },
      );
    },
    onError: (error: unknown) => {
      const message = error instanceof Error ? error.message : "Mission run failed.";
      setFormError(message);
      notify(message, { tone: "danger" });
    },
  });

  const resumeRun = useMutation({
    mutationFn: async (sessionId: string) => {
      await ensureCsrf();
      return api.resumeRun(sessionId);
    },
    onSuccess: (data) => {
      setRun(data);
      setActiveSessionId(data.session_id);
      setSessionInput(data.session_id);
      refreshSession(data.session_id);
      notify(`Mission ${data.state.toLowerCase().replace(/_/g, " ")}.`, {
        tone: data.state === "BLOCKED" ? "danger" : data.state === "DONE" ? "ok" : "info",
      });
    },
    onError: (error: unknown) => {
      notify(error instanceof Error ? error.message : "Resume failed.", { tone: "danger" });
    },
  });

  const cancelRun = useMutation({
    mutationFn: async (sessionId: string) => {
      await ensureCsrf();
      return api.cancelRun(sessionId);
    },
    onSuccess: () => {
      refreshSession(activeSessionId);
      notify("Cancellation requested; the run stops at the next safe boundary.", {
        tone: "warn",
      });
    },
    onError: (error: unknown) => {
      notify(error instanceof Error ? error.message : "Cancel failed.", { tone: "danger" });
    },
  });

  const decide = useMutation({
    mutationFn: async (input: {
      approval: ApprovalRecord;
      decision: "approve" | "reject";
      note: string;
    }) => {
      await ensureCsrf();
      const decided = await api.decideApproval(input.approval.id, {
        decision: input.decision,
        ...(input.note.trim() ? { note: input.note.trim() } : {}),
      });
      const resumed = await api.resumeRun(input.approval.session_id);
      return { decided, run: resumed, decision: input.decision };
    },
    onSuccess: ({ run: resumed, decision }) => {
      setRun(resumed);
      setActiveSessionId(resumed.session_id);
      setSessionInput(resumed.session_id);
      refreshSession(resumed.session_id);
      notify(
        decision === "approve"
          ? resumed.state === "DONE"
            ? "Approval granted and mission completed."
            : "Approval granted; mission resumed."
          : "Approval rejected; mission blocked.",
        { tone: decision === "approve" ? "ok" : "danger" },
      );
    },
    onError: (error: unknown) => {
      notify(error instanceof Error ? error.message : "Approval decision failed.", {
        tone: "danger",
      });
    },
    onSettled: (_data, _error, variables) => {
      if (variables) {
        refreshSession(variables.approval.session_id);
      } else {
        refreshSession(activeSessionId);
      }
    },
  });

  const decideFile = useMutation({
    mutationFn: async (input: {
      approval: ApprovalRecord;
      path: string;
      decision: FileDecision;
    }) => {
      await ensureCsrf();
      return api.decideApprovalFile(input.approval.id, {
        path: input.path,
        decision: input.decision === "accepted" ? "accept" : "reject",
      });
    },
    onSuccess: (record, input) => {
      void client.invalidateQueries({ queryKey: queryKeys.approvals });
      client.setQueriesData<{ approvals: ApprovalRecord[] }>(
        { queryKey: queryKeys.approvals },
        (current) =>
          current
            ? {
                approvals: current.approvals.map((item) =>
                  item.id === record.id ? record : item,
                ),
              }
            : current,
      );
      notify(
        `${input.path} ${input.decision} for approval ${record.id}.`,
        { tone: input.decision === "accepted" ? "ok" : "warn" },
      );
    },
    onError: (error: unknown) => {
      notify(error instanceof Error ? error.message : "File decision failed.", {
        tone: "danger",
      });
    },
  });

  const submitRun = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const text = task.trim();
    if (!text) {
      setFormError("Task is required.");
      return;
    }
    setFormError(null);
    startRun.mutate({
      task: text,
      project_root: projectRoot.trim() || ".",
      verify,
      mode,
    });
  };

  const loadSession = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const id = sessionInput.trim();
    if (!id) {
      notify("Enter a session id to inspect.", { tone: "warn" });
      return;
    }
    setRun(null);
    setPreview(null);
    setPreviewFor(null);
    setActiveSessionId(id);
  };

  const approvalRows = approvals.data?.approvals ?? [];
  const taskRows = tasks.data?.tasks ?? [];
  const pending = approvalRows.filter((item) => item.state === "pending");
  const decided = approvalRows.filter((item) => item.state !== "pending");
  const checkpointRows = checkpoints.data?.checkpoints ?? [];
  const latestCheckpoint = checkpointRows[0] ?? null;
  const sessionState = run?.state ?? latestCheckpoint?.state ?? "";
  const eventRows: AgentEventRecord[] =
    events.data?.events?.length ? events.data.events : (run?.events ?? []);
  const manifest = run?.pending_approval ? run.pending_approval : null;

  return (
    <div>
      <PageHeader
        title="Tasks"
        description="Run and supervise coding missions with typed state, workspace-bounded edits, approval gates for high-risk diffs, and checkpoints you can resume."
        actions={
          <Button size="sm" variant="secondary" onClick={refreshAll} disabled={!signedIn}>
            Refresh
          </Button>
        }
      />

      {!auth.isLoading && !signedIn ? (
        <Callout tone="warn" title="Sign in required">
          <p>
            Mission runs are workspace-scoped.{" "}
            <Link className="underline" to="/onboarding">
              Sign in or create the owner account
            </Link>{" "}
            to start a run, inspect checkpoints, and decide approvals.
          </p>
        </Callout>
      ) : null}

      <Card
        title="Start a coding mission"
        description="The orchestrator plans bounded steps, stages edits, and pauses for approval before applying high-risk diffs. Nothing is written during planning."
      >
        <form className="space-y-3" onSubmit={submitRun}>
          <div className="flex flex-wrap items-center gap-2">
            <span id="mission-mode-label" className="text-xs font-medium text-ops-muted">
              Mode
            </span>
            <div
              role="group"
              aria-labelledby="mission-mode-label"
              className="inline-flex overflow-hidden rounded-ops border border-ops-border"
            >
              <button
                type="button"
                aria-pressed={mode === "plan"}
                onClick={() => setMode("plan")}
                disabled={!signedIn || startRun.isPending}
                className={`px-3 py-1.5 text-xs font-medium ${
                  mode === "plan"
                    ? "bg-ops-accent text-ops-accent-text"
                    : "bg-ops-alt text-ops-muted hover:text-ops-text"
                }`}
              >
                Plan
              </button>
              <button
                type="button"
                aria-pressed={mode === "build"}
                onClick={() => setMode("build")}
                disabled={!signedIn || startRun.isPending}
                className={`px-3 py-1.5 text-xs font-medium ${
                  mode === "build"
                    ? "bg-ops-accent text-ops-accent-text"
                    : "bg-ops-alt text-ops-muted hover:text-ops-text"
                }`}
              >
                Build
              </button>
            </div>
            <span className="text-xs text-ops-muted">
              {mode === "plan"
                ? "Plan is read-only: files and shell commands are blocked."
                : "Build edits files under the active permission rules."}
            </span>
          </div>
          <TextArea
            label="Task"
            placeholder="Describe the change, target module, and verification expectation."
            value={task}
            onChange={(event) => setTask(event.target.value)}
            disabled={!signedIn || startRun.isPending}
          />
          <div className="grid gap-3 md:grid-cols-[minmax(0,1fr)_auto] md:items-end">
            <TextInput
              label="Project root"
              hint="Resolved inside the workspace; traversal outside the workspace is rejected."
              value={projectRoot}
              onChange={(event) => setProjectRoot(event.target.value)}
              disabled={!signedIn || startRun.isPending}
            />
            <div className="pb-2">
              <Checkbox
                label="Verify after edits"
                checked={verify}
                onChange={(event) => setVerify(event.target.checked)}
                disabled={!signedIn || startRun.isPending}
              />
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <Button
              type="submit"
              variant="primary"
              disabled={!signedIn || startRun.isPending || !task.trim()}
            >
              {startRun.isPending ? "Running…" : "Run mission"}
            </Button>
            {formError ? (
              <p role="alert" className="text-xs text-ops-danger">
                {formError}
              </p>
            ) : null}
          </div>
        </form>
      </Card>

      <Card
        title="Task board"
        description="Persisted task intake for this workspace. Load a stored task into the mission form to run or inspect it."
        className="mt-4"
        actions={
          taskRows.length > 0 ? (
            <Badge tone="accent">
              {taskRows.length} task{taskRows.length === 1 ? "" : "s"}
            </Badge>
          ) : (
            <Badge>empty</Badge>
          )
        }
      >
        {!signedIn ? (
          <EmptyState
            title="Sign in to view tasks"
            description="Task records are workspace-scoped and require a signed-in session."
          />
        ) : tasks.isLoading ? (
          <Spinner label="Loading tasks…" />
        ) : tasks.isError ? (
          <Callout tone="danger" title="Could not load tasks">
            {tasks.error instanceof Error ? tasks.error.message : "Unknown error"}
          </Callout>
        ) : taskRows.length === 0 ? (
          <EmptyState
            title="No stored tasks yet"
            description="Submitted tasks appear here with their persisted status, project root, and plan summary."
          />
        ) : (
          <ul className="space-y-2" aria-label="Task board">
            {taskRows.slice(0, 25).map((item) => (
              <li
                key={item.task_id}
                className="rounded-ops border border-ops-border bg-ops-alt p-3"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="break-words text-sm font-medium">
                      {item.text.length > 260 ? `${item.text.slice(0, 260)}…` : item.text}
                    </p>
                    <p className="mt-1 text-xs text-ops-muted">
                      <span className="font-mono">{item.task_id}</span> · root{" "}
                      <span className="font-mono">{item.project_root}</span> ·{" "}
                      {timeAgo(item.created_at)}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone={taskTone(item.status)}>{item.status}</Badge>
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => {
                        setTask(item.text);
                        setProjectRoot(item.project_root || ".");
                        setFormError(null);
                        notify("Task loaded into the mission form.", { tone: "info" });
                      }}
                    >
                      Load task
                    </Button>
                  </div>
                </div>
                {Array.isArray(item.plan) && item.plan.length > 0 ? (
                  <p className="mt-2 text-xs text-ops-muted">
                    {item.plan.length} planned step{item.plan.length === 1 ? "" : "s"}
                  </p>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </Card>

      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Card
          title="Run control"
          description="Typed state and supervision for the active session."
          className="lg:col-span-2"
          actions={
            sessionState ? (
              <Badge tone={stateTone(sessionState)}>{sessionState}</Badge>
            ) : (
              <Badge>idle</Badge>
            )
          }
        >
          {!activeSessionId ? (
            <EmptyState
              title="No active mission"
              description="Start a mission above or load an existing session to inspect checkpoints, events, and pending approvals."
            />
          ) : (
            <>
              <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
                <Stat label="Session" value={activeSessionId} hint={run?.task_id ? `task ${run.task_id}` : "workspace scoped"} />
                <Stat
                  label="State"
                  value={sessionState || (checkpoints.isLoading ? "loading…" : "unknown")}
                  hint={run?.run_id ? `run ${run.run_id}` : "from latest run/checkpoint"}
                />
                <Stat
                  label="Elapsed"
                  value={run?.elapsed_ms !== undefined ? `${(run.elapsed_ms / 1000).toFixed(1)}s` : "—"}
                  hint={`${run?.tokens_used ?? 0} tokens routed`}
                />
                <Stat
                  label="Spend"
                  value={formatUsd(0)}
                  hint="free-first routing; paid spend never silent"
                />
              </div>

              {run?.summary ? (
                <div className="mt-3">
                  <Callout
                    tone={
                      run.state === "BLOCKED"
                        ? "danger"
                        : run.state === "AWAITING_APPROVAL"
                          ? "warn"
                          : "accent"
                    }
                    title={run.state === "AWAITING_APPROVAL" ? "Waiting for review" : "Summary"}
                  >
                    {run.summary}
                  </Callout>
                </div>
              ) : null}

              {manifest ? (
                <p className="mt-2 text-xs text-ops-muted">
                  Pending approval: <span className="font-mono">{manifest}</span>
                </p>
              ) : null}

              {!run && checkpoints.isLoading ? (
                <div className="mt-3">
                  <Spinner label="Loading checkpoints…" />
                </div>
              ) : null}
              {!run && checkpoints.isError ? (
                <div className="mt-3">
                  <Callout tone="danger" title="Could not load checkpoints">
                    {checkpoints.error instanceof Error ? checkpoints.error.message : "Unknown error"}
                  </Callout>
                </div>
              ) : null}
              {!run && latestCheckpoint ? (
                <p className="mt-3 text-xs text-ops-muted">
                  Latest checkpoint: step {latestCheckpoint.step_index} · {latestCheckpoint.summary} ·{" "}
                  {timeAgo(latestCheckpoint.created_at)}
                </p>
              ) : null}

              <div className="mt-3 flex flex-wrap gap-2">
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={resumeRun.isPending || cancelRun.isPending}
                  onClick={() => resumeRun.mutate(activeSessionId)}
                >
                  {resumeRun.isPending ? "Resuming…" : "Resume run"}
                </Button>
                <Button
                  size="sm"
                  variant="danger"
                  disabled={cancelRun.isPending || resumeRun.isPending}
                  onClick={() => cancelRun.mutate(activeSessionId)}
                >
                  {cancelRun.isPending ? "Cancelling…" : "Cancel run"}
                </Button>
                <Link
                  className="inline-flex rounded-ops border border-ops-border bg-ops-alt px-3 py-1.5 text-xs font-medium hover:border-ops-accent"
                  to={`/sessions?session_id=${encodeURIComponent(activeSessionId)}&tab=stream`}
                >
                  View live stream
                </Link>
                <Link
                  className="inline-flex rounded-ops border border-ops-border bg-ops-alt px-3 py-1.5 text-xs font-medium hover:border-ops-accent"
                  to={`/sessions?session_id=${encodeURIComponent(activeSessionId)}&tab=checkpoints`}
                >
                  View checkpoints
                </Link>
              </div>
            </>
          )}

          <form className="mt-4 flex flex-wrap items-end gap-2 border-t border-ops-border pt-3" onSubmit={loadSession}>
            <TextInput
              label="Load session"
              placeholder="session id"
              value={sessionInput}
              onChange={(event) => setSessionInput(event.target.value)}
              disabled={!signedIn}
              className="w-56"
            />
            <Button size="sm" type="submit" variant="secondary" disabled={!signedIn || !sessionInput.trim()}>
              Load session
            </Button>
          </form>
        </Card>

        <Card
          title="Plan"
          description="Bounded steps from the latest run."
          actions={run?.plan?.source ? <Badge>{run.plan.source}</Badge> : null}
        >
          {run?.plan?.steps?.length ? (
            <ol className="space-y-2 text-sm">
              {run.plan.steps.map((step, index) => (
                <li key={step.id ?? `${index}`} className="rounded-ops border border-ops-border p-2">
                  <div className="flex items-start justify-between gap-2">
                    <span className="font-medium">
                      {index + 1}. {step.title ?? "step"}
                    </span>
                    <Badge tone={step.risk === "high" ? "warn" : "muted"}>{step.risk ?? "medium"}</Badge>
                  </div>
                  <p className="mt-1 text-xs text-ops-muted">
                    {step.type ?? "general"} · est. {step.estimated_tokens ?? 0} tokens ·{" "}
                    {step.estimated_seconds ?? 0}s (estimate)
                  </p>
                </li>
              ))}
            </ol>
          ) : (
            <EmptyState
              title="No plan loaded"
              description="Run a mission to see its bounded steps and estimates. Estimates are labelled, not guarantees."
            />
          )}
        </Card>
      </div>

      <Card
        title="Pending approvals"
        description="High-risk diffs pause before applying. Approving resumes the same session; rejecting blocks it without writing."
        className="mt-4"
        actions={
          pending.length > 0 ? (
            <Badge tone="warn">{pending.length} pending</Badge>
          ) : (
            <Badge tone="ok">clear</Badge>
          )
        }
      >
        {!signedIn ? (
          <EmptyState
            title="Sign in to review approvals"
            description="Approval records are workspace-scoped and require a signed-in session."
          />
        ) : approvals.isLoading ? (
          <Spinner label="Loading approvals…" />
        ) : approvals.isError ? (
          <Callout tone="danger" title="Could not load approvals">
            {approvals.error instanceof Error ? approvals.error.message : "Unknown error"}
          </Callout>
        ) : pending.length === 0 ? (
          <EmptyState
            title="No pending approvals"
            description="High-risk changes will appear here with a staged diff before anything is written."
          />
        ) : (
          <div className="space-y-3">
            {pending.map((approval) => (
              <PendingApprovalCard
                key={approval.id}
                approval={approval}
                busy={decide.isPending}
                decidingFile={decideFile.isPending ? decideFile.variables?.path ?? null : null}
                onDecision={(item, decision, note) =>
                  decide.mutate({ approval: item, decision, note })
                }
                onFileDecision={(item, path, decision) =>
                  decideFile.mutate({ approval: item, path, decision })
                }
              />
            ))}
          </div>
        )}
        {decided.length > 0 ? (
          <details className="mt-4">
            <summary className="cursor-pointer text-xs font-medium text-ops-muted">
              Decision history ({decided.length})
            </summary>
            <ul className="mt-2 space-y-2">
              {decided.slice(0, 25).map((approval) => (
                <li
                  key={approval.id}
                  className="rounded-ops border border-ops-border p-2 text-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-medium">
                      {approval.action || "change"} · {approval.session_id}
                    </span>
                    <Badge tone={approvalTone(approval.state)}>{approval.state}</Badge>
                  </div>
                  <p className="mt-1 text-ops-muted">
                    {approval.decided_by ? `Decided by ${approval.decided_by} · ` : ""}
                    {approval.decided_at ? timeAgo(approval.decided_at) : ""}
                    {approval.note ? ` · ${approval.note}` : ""}
                  </p>
                </li>
              ))}
            </ul>
          </details>
        ) : null}
      </Card>

      {activeSessionId ? (
        <div className="mt-4 grid gap-4 lg:grid-cols-2">
          <Card
            title="Steps, diffs, and verification"
            description="Recorded trace for the active run. Staged diffs are retained even when approval is pending."
            actions={run?.verification?.passed !== undefined ? (
              <Badge tone={run.verification.passed ? "ok" : "danger"}>
                verification {textValue(run.verification.passed)}
              </Badge>
            ) : null}
          >
            {run?.verification && Object.keys(run.verification).length > 0 ? (
              <p className="mb-3 text-xs text-ops-muted">
                {textValue(run.verification.summary)} · {textValue(run.verification.passed)}
              </p>
            ) : null}
            {run?.steps?.length ? (
              <ol className="space-y-3">
                {run.steps.map((step, index) => (
                  <li
                    key={`${step.id ?? "step"}-${step.index ?? index}`}
                    className="rounded-ops border border-ops-border p-3"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <h3 className="text-sm font-semibold">
                          Step {(step.index ?? index) + 1}: {step.title ?? step.id ?? "step"}
                        </h3>
                        <p className="text-xs text-ops-muted">
                          {step.type ?? "general"} · {step.risk ?? "medium"} risk
                        </p>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {step.approval_id ? <Badge tone="warn">approved change</Badge> : null}
                        <Badge tone={step.success ? "ok" : "danger"}>
                          {step.success ? "succeeded" : "failed"}
                        </Badge>
                      </div>
                    </div>
                    <p className="mt-2 text-sm">{step.summary ?? "—"}</p>
                    {step.files_touched?.length ? (
                      <ul className="mt-2 flex flex-wrap gap-1.5" aria-label="Files touched">
                        {step.files_touched.map((file) => (
                          <li key={file}>
                            <button
                              type="button"
                              className="rounded bg-ops-alt px-1.5 py-0.5 font-mono text-[11px] underline decoration-dotted"
                              aria-label={`Show workspace history for ${file}`}
                              onClick={() => setHistoryPath(file)}
                            >
                              {file}
                            </button>
                          </li>
                        ))}
                      </ul>
                    ) : null}
                    {step.approval_id ? (
                      <p className="mt-2 text-[11px] text-ops-muted">
                        Approval <span className="font-mono">{step.approval_id}</span>
                      </p>
                    ) : null}
                    {step.diff ? (
                      <details className="mt-2">
                        <summary className="cursor-pointer text-xs font-medium text-ops-accent">
                          Inspect applied diff
                        </summary>
                         <div className="mt-2">
                           <DiffViewer
                             diff={step.diff}
                             status={step.approval_id ? "approved" : "applied"}
                             title={step.approval_id ? "Approved and applied diff" : "Applied diff"}
                           />
                         </div>
                      </details>
                    ) : null}
                  </li>
                ))}
              </ol>
            ) : (
              <EmptyState
                title="No steps recorded yet"
                description="Completed or paused steps appear here with files touched, diffs, and verification evidence."
              />
            )}
          </Card>

          <div className="space-y-4">
            <Card title="Checkpoints" description="Saved state boundaries for resume and audit.">
              {checkpoints.isLoading ? (
                <Spinner label="Loading checkpoints…" />
              ) : checkpoints.isError ? (
                <Callout tone="danger" title="Could not load checkpoints">
                  {checkpoints.error instanceof Error ? checkpoints.error.message : "Unknown error"}
                </Callout>
              ) : checkpointRows.length === 0 ? (
                <EmptyState
                  title="No checkpoints"
                  description="A checkpoint is stored before and after each step."
                />
              ) : (
                <ol className="space-y-2">
                  {checkpointRows.map((checkpoint) => (
                    <li
                      key={checkpoint.checkpoint_id}
                      className="rounded-ops border border-ops-border p-2 text-sm"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-medium">
                          Step {checkpoint.step_index} · {checkpoint.state}
                        </span>
                        <Badge>{timeAgo(checkpoint.created_at)}</Badge>
                      </div>
                      <p className="mt-1 text-xs text-ops-muted">{checkpoint.summary}</p>
                    </li>
                  ))}
                </ol>
              )}
            </Card>

            <Card
              title="Workspace history"
              description="Applied agent edits and workspace saves with before/after digests. Preview a change before an authorized, digest-checked rollback."
              actions={
                historyPath ? (
                  <Button size="sm" variant="secondary" onClick={() => setHistoryPath(null)}>
                    Clear file filter
                  </Button>
                ) : (
                  <Badge tone="accent">{history.data?.total ?? 0} changes</Badge>
                )
              }
            >
              {!signedIn ? (
                <EmptyState
                  title="Sign in to view history"
                  description="Workspace changes are scoped to the signed-in workspace."
                />
              ) : history.isLoading ? (
                <Spinner label="Loading workspace history…" />
              ) : history.isError ? (
                <Callout tone="danger" title="Could not load workspace history">
                  {history.error instanceof Error ? history.error.message : "Unknown error"}
                </Callout>
              ) : history.data?.changes.length === 0 ? (
                <EmptyState
                  title="No recorded changes"
                  description="Applied agent edits and workspace saves appear here with rollback previews."
                />
              ) : (
                <ol className="max-h-[32rem] space-y-2 overflow-auto">
                  {(history.data?.changes ?? []).map((record) => (
                    <li
                      key={record.change_id}
                      className="rounded-ops border border-ops-border p-2 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-mono">{record.path}</span>
                        <span className="flex flex-wrap items-center gap-1.5">
                          <Badge tone={record.origin === "agent" ? "accent" : "muted"}>
                            {record.origin}
                          </Badge>
                          {record.rolled_back_at ? <Badge tone="warn">rolled back</Badge> : null}
                        </span>
                      </div>
                      <p className="mt-1 text-ops-muted">
                        {record.action} · session {record.session_id || "—"} · task{" "}
                        {record.task_id || "—"} · {timeAgo(record.created_at)}
                      </p>
                      <div className="mt-1 flex flex-wrap items-center gap-2">
                        <Button
                          size="sm"
                          variant="secondary"
                          aria-label={`Preview rollback for ${record.path}`}
                          disabled={Boolean(busyRollback) || Boolean(record.rolled_back_at)}
                          onClick={() => void showPreview(record)}
                        >
                          {busyRollback === record.change_id ? "Previewing…" : "Preview rollback"}
                        </Button>
                        <span className="font-mono text-[10px] text-ops-muted">
                          {(record.after_sha256 || "—").slice(0, 12)}…
                        </span>
                      </div>
                      {previewFor === record.change_id && preview ? (
                        <div className="mt-2 space-y-2">
                          <p
                            className={
                              preview.can_rollback ? "text-xs text-ops-ok" : "text-xs text-ops-danger"
                            }
                          >
                            {preview.reason === "unchanged"
                              ? "Current digest matches; rollback is safe."
                              : `Rollback blocked: ${preview.reason}. Reload before retrying.`}
                          </p>
                          <DiffViewer
                            diff={preview.diff}
                            status="proposed"
                            title="Rollback preview"
                          />
                          <Button
                            size="sm"
                            variant="danger"
                            aria-label={`Confirm rollback for ${record.path}`}
                            disabled={!preview.can_rollback || Boolean(busyRollback)}
                            onClick={() => void confirmRollback(record)}
                          >
                            {busyRollback === record.change_id ? "Restoring…" : "Confirm rollback"}
                          </Button>
                        </div>
                      ) : null}
                    </li>
                  ))}
                </ol>
              )}
            </Card>

            <Card title="Trace events" description="Typed runtime events, including approval requests and applied changes.">
              {events.isLoading && eventRows.length === 0 ? (
                <Spinner label="Loading events…" />
              ) : events.isError && eventRows.length === 0 ? (
                <Callout tone="danger" title="Could not load events">
                  {events.error instanceof Error ? events.error.message : "Unknown error"}
                </Callout>
              ) : eventRows.length === 0 ? (
                <EmptyState
                  title="No events yet"
                  description="State transitions, step outcomes, and approval gates are recorded here."
                />
              ) : (
                <ol className="max-h-96 space-y-1.5 overflow-auto text-xs">
                  {eventRows.slice(-60).map((event, index) => (
                    <li
                      key={`${event.kind}-${event.step_index}-${index}`}
                      className="rounded border border-ops-border px-2 py-1.5"
                    >
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge
                          tone={
                            event.kind.includes("blocked")
                              ? "danger"
                              : event.kind.includes("approval")
                                ? "warn"
                                : "muted"
                          }
                        >
                          {event.kind}
                        </Badge>
                        <span className="text-ops-muted">
                          step {event.step_index} · {event.agent}
                        </span>
                      </div>
                      {event.message ? <p className="mt-1">{event.message}</p> : null}
                    </li>
                  ))}
                </ol>
              )}
            </Card>
          </div>
        </div>
      ) : null}
    </div>
  );
}
