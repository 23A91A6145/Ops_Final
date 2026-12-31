import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { formatUsd, timeAgo } from "@ops/shared";
import { lazy, Suspense, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  Badge,
  Button,
  Callout,
  Card,
  EmptyState,
  PageHeader,
  Select,
  Spinner,
  Tabs,
  TextInput,
} from "../components/ui";
import { ResizableDivider } from "../components/ResizableDivider";
import { SessionStream } from "../components/SessionStream";
import { WorkspacePanel } from "../components/WorkspacePanel";
import { api, ensureCsrf, hasWorkspaceAccess, queryKeys } from "../lib/api";
import { persistEditorHeight, readEditorHeight } from "../lib/layout-storage";
import { useToast } from "../lib/toast-context";

const MonacoEditor = lazy(() =>
  import("../components/MonacoEditor").then((module) => ({ default: module.MonacoEditor })),
);

const STARTER = `type ModelChoice = {
  provider: string;
  model: string;
  free: boolean;
};

export function choose(models: ModelChoice[]): ModelChoice | null {
  return models.find((model) => model.free) ?? null;
}
`;

const TABS = ["editor", "tasks", "checkpoints", "stream", "workspace"] as const;

const LANGUAGES = [
  { id: "typescript", label: "TypeScript" },
  { id: "javascript", label: "JavaScript" },
  { id: "json", label: "JSON" },
  { id: "markdown", label: "Markdown" },
  { id: "python", label: "Python" },
  { id: "shell", label: "Shell" },
];

function readStored(key: string, fallback: string): string {
  if (typeof localStorage === "undefined") {
    return fallback;
  }
  return localStorage.getItem(key) ?? fallback;
}

export function SessionPage() {
  const { notify } = useToast();
  const [searchParams, setSearchParams] = useSearchParams();
  const requestedTab = searchParams.get("tab") ?? "";
  const tab = (TABS as readonly string[]).includes(requestedTab) ? requestedTab : "editor";
  const urlSessionId = (searchParams.get("session_id") ?? "").trim();
  const [language, setLanguage] = useState(() => readStored("ops.scratch.lang", "typescript"));
  const [code, setCode] = useState(() => readStored("ops.scratch.code", STARTER));
  const [savedAt, setSavedAt] = useState<string | null>(null);
  const [sessionId, setSessionId] = useState(urlSessionId);
  const submittedId = urlSessionId;
  const [rewindTarget, setRewindTarget] = useState<string | null>(null);
  const [editorHeight, setEditorHeight] = useState(readEditorHeight);
  const queryClient = useQueryClient();

  const auth = useQuery({ queryKey: queryKeys.auth, queryFn: () => api.authStatus() });
  const signedIn = hasWorkspaceAccess(auth.data);

  const tasks = useQuery({
    queryKey: queryKeys.tasks,
    queryFn: () => api.listTasks(),
    enabled: signedIn,
  });
  const memorySessions = useQuery({
    queryKey: queryKeys.memorySessions,
    queryFn: () => api.memorySessions(),
    enabled: signedIn,
  });
  const checkpoints = useQuery({
    queryKey: ["checkpoints", submittedId],
    queryFn: () => api.checkpoints(submittedId),
    enabled: signedIn && submittedId.length > 0,
  });

  const updateParam = (key: string, value: string) => {
    setSearchParams(
      (current) => {
        const next = new URLSearchParams(current);
        if (value) {
          next.set(key, value);
        } else {
          next.delete(key);
        }
        return next;
      },
      { replace: true },
    );
  };

  const setTab = (next: string) => updateParam("tab", next);

  const selectSession = (value: string) => {
    const next = value.trim();
    setSessionId(next);
    updateParam("session_id", next);
  };

  const recentSessions = Array.from(
    new Set([
      ...(memorySessions.data?.sessions ?? [])
        .slice()
        .sort((left, right) => right.updated_at.localeCompare(left.updated_at))
        .map((item) => item.session_id),
      ...(submittedId ? [submittedId] : []),
    ]),
  );

  const rewind = useMutation({
    mutationFn: async (checkpointId: string) => {
      await ensureCsrf();
      return api.rewindCheckpoint(submittedId, {
        checkpoint_id: checkpointId,
        confirm: true,
      });
    },
    onSuccess: (result) => {
      setRewindTarget(null);
      void queryClient.invalidateQueries({ queryKey: ["checkpoints", submittedId] });
      void queryClient.invalidateQueries({ queryKey: queryKeys.agentEvents(submittedId) });
      notify(
        `Rewound ${result.rolled_back.length} file change(s) to checkpoint ${result.checkpoint_id}.`,
        { tone: "ok" },
      );
    },
    onError: (error: unknown) => {
      notify(error instanceof Error ? error.message : "Checkpoint rewind failed.", {
        tone: "danger",
      });
    },
  });

  const save = () => {
    localStorage.setItem("ops.scratch.code", code);
    localStorage.setItem("ops.scratch.lang", language);
    setSavedAt(new Date().toISOString());
    notify("Scratchpad saved locally.", { tone: "ok" });
  };

  const reset = () => {
    setCode(STARTER);
    setLanguage("typescript");
    localStorage.removeItem("ops.scratch.code");
    localStorage.removeItem("ops.scratch.lang");
    setSavedAt(null);
    notify("Scratchpad reset to the starter snippet.", { tone: "info" });
  };

  const changeEditorHeight = (next: number) => {
    setEditorHeight(next);
    persistEditorHeight(next);
  };

  return (
    <div>
      <PageHeader
        title="Sessions"
        description="Edit real project files with Monaco tabs, search, diagnostics, and diffs; run guarded terminal commands, use Git, and roll back saved changes."
      />

      <Tabs
        label="Session views"
        value={tab}
        onChange={setTab}
        idPrefix="session"
        items={[
          { id: "editor", label: "Scratchpad" },
          { id: "tasks", label: "Tasks" },
          { id: "checkpoints", label: "Checkpoints" },
          { id: "stream", label: "Live stream" },
          { id: "workspace", label: "Workspace" },
        ]}
      />

      <div
        role="tabpanel"
        id="session-panel-editor"
        aria-labelledby="session-tab-editor"
        className="mt-4"
        hidden={tab !== "editor"}
      >
        <Card
          title="Local scratchpad"
          description="Stored in this browser only (ops.scratch.*). Monaco runs locally, no CDN."
          actions={
            <div className="flex items-center gap-2">
              <Select
                aria-label="Editor language"
                value={language}
                onChange={(event) => setLanguage(event.target.value)}
                className="w-36"
              >
                {LANGUAGES.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.label}
                  </option>
                ))}
              </Select>
              <Button size="sm" variant="secondary" onClick={reset}>
                Reset
              </Button>
              <Button size="sm" variant="primary" onClick={save}>
                Save
              </Button>
            </div>
          }
        >
          <Suspense fallback={<Spinner label="Loading Monaco editor…" />}>
            <MonacoEditor
              value={code}
              language={language}
              onChange={setCode}
              height={`${editorHeight}px`}
            />
          </Suspense>
          <ResizableDivider
            orientation="horizontal"
            label="Resize editor"
            value={editorHeight}
            min={240}
            max={720}
            onChange={changeEditorHeight}
          />
          <p className="mt-2 text-xs text-ops-muted">
            {savedAt ? `Saved locally at ${timeAgo(savedAt)}.` : "Not saved in this browser yet."}
          </p>
        </Card>
      </div>

      <div
        role="tabpanel"
        id="session-panel-workspace"
        aria-labelledby="session-tab-workspace"
        className="mt-4"
        hidden={tab !== "workspace"}
      >
        {!signedIn ? (
          <Callout tone="warn" title="Sign in required">
            <p>
              <Link className="underline" to="/onboarding">
                Sign in or create the owner account
              </Link>{" "}
              to use workspace tools on project files.
            </p>
          </Callout>
        ) : (
          <WorkspacePanel />
        )}
      </div>

      <div
        role="tabpanel"
        id="session-panel-stream"
        aria-labelledby="session-tab-stream"
        className="mt-4"
        hidden={tab !== "stream"}
      >
        <SessionStream key={submittedId} sessionId={submittedId} />
      </div>

      <div
        role="tabpanel"
        id="session-panel-tasks"
        aria-labelledby="session-tab-tasks"
        className="mt-4"
        hidden={tab !== "tasks"}
      >
        <Card title="Tasks" description="Read-only list from /v1/ops/tasks.">
          {!signedIn ? (
            <Callout tone="warn" title="Sign in required">
              <p>
                <Link className="underline" to="/onboarding">
                  Sign in
                </Link>{" "}
                to read tasks from the gateway.
              </p>
            </Callout>
          ) : tasks.isLoading ? (
            <Spinner label="Loading tasks…" />
          ) : tasks.isError ? (
            <Callout tone="danger" title="Could not load tasks">
              {tasks.error instanceof Error ? tasks.error.message : "Unknown error"}
            </Callout>
          ) : (tasks.data?.tasks.length ?? 0) === 0 ? (
            <EmptyState
              title="No tasks yet"
              description="Start a coding mission and its tasks will appear here."
              action={
                <Link
                  className="inline-flex rounded-ops border border-ops-border bg-ops-alt px-3 py-2 text-sm hover:border-ops-accent"
                  to="/tasks"
                >
                  Open Tasks
                </Link>
              }
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[36rem] text-left text-sm">
                <thead className="text-xs uppercase tracking-wide text-ops-muted">
                  <tr>
                    <th className="px-2 py-2">Task</th>
                    <th className="px-2 py-2">Status</th>
                    <th className="px-2 py-2">Mode</th>
                    <th className="px-2 py-2">Created</th>
                  </tr>
                </thead>
                <tbody>
                  {tasks.data?.tasks.map((task) => (
                    <tr key={task.task_id} className="border-t border-ops-border">
                      <td className="max-w-xs truncate px-2 py-2">{task.text}</td>
                      <td className="px-2 py-2">
                        <Badge tone={task.status === "done" ? "ok" : "muted"}>{task.status}</Badge>
                      </td>
                      <td className="px-2 py-2 text-ops-muted">{task.mode ?? "—"}</td>
                      <td className="px-2 py-2 text-ops-muted">{timeAgo(task.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </div>

      <div
        role="tabpanel"
        id="session-panel-checkpoints"
        aria-labelledby="session-tab-checkpoints"
        className="mt-4"
        hidden={tab !== "checkpoints"}
      >
        <Card
          title="Checkpoints"
          description="Load checkpoints by session id from /v1/ops/checkpoints/{session_id}."
          actions={
            <form
              className="flex flex-wrap items-end gap-2"
              onSubmit={(event) => {
                event.preventDefault();
                selectSession(sessionId);
              }}
            >
              <Select
                aria-label="Recent sessions"
                value=""
                onChange={(event) => {
                  if (event.target.value) {
                    selectSession(event.target.value);
                  }
                }}
                disabled={!signedIn || recentSessions.length === 0}
                className="w-48"
              >
                <option value="">
                  {recentSessions.length > 0 ? "Recent sessions…" : "No recent sessions"}
                </option>
                {recentSessions.map((item) => (
                  <option key={item} value={item}>
                    {item}
                  </option>
                ))}
              </Select>
              <TextInput
                aria-label="Session id"
                placeholder="session id"
                value={sessionId}
                onChange={(event) => setSessionId(event.target.value)}
                className="w-48"
              />
              <Button size="sm" type="submit" variant="secondary" disabled={!signedIn}>
                Load
              </Button>
            </form>
          }
        >
          {!signedIn ? (
            <Callout tone="warn" title="Sign in required">
              <p>
                <Link className="underline" to="/onboarding">
                  Sign in
                </Link>{" "}
                to load session-scoped checkpoints.
              </p>
            </Callout>
          ) : !submittedId ? (
            <EmptyState
              title="No session selected"
              description="Enter a session id above to load its checkpoints."
            />
          ) : checkpoints.isLoading ? (
            <Spinner label="Loading checkpoints…" />
          ) : checkpoints.isError ? (
            <Callout tone="danger" title="Could not load checkpoints">
              {checkpoints.error instanceof Error ? checkpoints.error.message : "Unknown error"}
            </Callout>
          ) : (checkpoints.data?.checkpoints.length ?? 0) === 0 ? (
            <EmptyState title="No checkpoints" description="This session has no saved checkpoints." />
          ) : (
            <ol className="space-y-2">
              {checkpoints.data?.checkpoints.map((checkpoint) => (
                <li key={checkpoint.checkpoint_id} className="rounded-ops border border-ops-border p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-medium">
                      Step {checkpoint.step_index} · {checkpoint.state}
                    </span>
                    <Badge>{timeAgo(checkpoint.created_at)}</Badge>
                  </div>
                  <p className="mt-1 text-sm text-ops-muted">{checkpoint.summary}</p>
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    {rewindTarget === checkpoint.checkpoint_id ? (
                      <>
                        <Button
                          size="sm"
                          variant="danger"
                          disabled={rewind.isPending}
                          aria-label={`Confirm rewind to checkpoint ${checkpoint.checkpoint_id}`}
                          onClick={() => rewind.mutate(checkpoint.checkpoint_id)}
                        >
                          {rewind.isPending ? "Rewinding…" : "Confirm rewind"}
                        </Button>
                        <Button
                          size="sm"
                          variant="secondary"
                          disabled={rewind.isPending}
                          onClick={() => setRewindTarget(null)}
                        >
                          Cancel
                        </Button>
                      </>
                    ) : (
                      <Button
                        size="sm"
                        variant="secondary"
                        disabled={!signedIn || rewind.isPending}
                        aria-label={`Rewind to checkpoint ${checkpoint.checkpoint_id}`}
                        onClick={() => setRewindTarget(checkpoint.checkpoint_id)}
                      >
                        Rewind
                      </Button>
                    )}
                  </div>
                </li>
              ))}
            </ol>
          )}
          <p className="mt-3 text-xs text-ops-muted">Estimated cost display uses {formatUsd(0)} for free-tier.</p>
        </Card>
      </div>
    </div>
  );
}
