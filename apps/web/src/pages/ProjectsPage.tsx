import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { JsonValue, ProjectOverview, ProjectRecord } from "@ops/contracts";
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

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error ? error.message : fallback;
}

function statusTone(status: string): "ok" | "warn" | "muted" {
  if (status === "active") return "ok";
  if (status === "archived") return "warn";
  return "muted";
}

function profileList(value: JsonValue | undefined): string {
  if (Array.isArray(value)) {
    return value.map((item) => String(item)).join(", ");
  }
  return typeof value === "string" ? value : "";
}

function ProjectDetail({
  projectId,
  overview,
}: {
  projectId: string;
  overview: ProjectOverview;
}) {
  const { notify } = useToast();
  const queryClient = useQueryClient();
  const project = overview.project;
  const [name, setName] = useState(project.name);
  const [description, setDescription] = useState(project.description);
  const [defaultBranch, setDefaultBranch] = useState(project.default_branch);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["projects"] });
  };

  const updateProject = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api.updateProject(projectId, {
        name: name.trim(),
        description: description.trim(),
        default_branch: defaultBranch.trim(),
      });
    },
    onSuccess: (result) => {
      refresh();
      notify(`Project "${result.project.name}" updated.`, { tone: "ok" });
    },
    onError: (error: unknown) => {
      notify(errorMessage(error, "Could not update project."), { tone: "danger" });
    },
  });

  const archiveProject = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api.archiveProject(projectId);
    },
    onSuccess: () => {
      refresh();
      notify("Project archived. Files were preserved.", { tone: "ok" });
    },
    onError: (error: unknown) => {
      notify(errorMessage(error, "Could not archive project."), { tone: "danger" });
    },
  });

  const restoreProject = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api.restoreProject(projectId);
    },
    onSuccess: () => {
      refresh();
      notify("Project restored.", { tone: "ok" });
    },
    onError: (error: unknown) => {
      notify(errorMessage(error, "Could not restore project."), { tone: "danger" });
    },
  });

  const deleteProject = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api.deleteProject(projectId);
    },
    onSuccess: () => {
      setConfirmDelete(false);
      refresh();
      notify("Project removed; workspace files were preserved.", { tone: "ok" });
    },
    onError: (error: unknown) => {
      notify(errorMessage(error, "Could not delete project."), { tone: "danger" });
    },
  });

  const saveSettings = (event: FormEvent) => {
    event.preventDefault();
    if (!name.trim()) {
      notify("Enter a project name.", { tone: "warn" });
      return;
    }
    updateProject.mutate();
  };

  const languages = profileList(overview.profile.languages);
  const frameworks = profileList(overview.profile.frameworks);

  return (
    <div className="space-y-4" data-testid="project-detail">
      <Card
        title={project.name}
        description={project.root_path}
        actions={
          <>
            <Badge tone={statusTone(project.status)}>{project.status}</Badge>
            {project.status === "archived" ? (
              <Button
                size="sm"
                variant="primary"
                onClick={() => restoreProject.mutate()}
                disabled={restoreProject.isPending}
                data-testid="project-restore"
              >
                Restore project
              </Button>
            ) : (
              <Button
                size="sm"
                onClick={() => archiveProject.mutate()}
                disabled={archiveProject.isPending}
                data-testid="project-archive"
              >
                Archive project
              </Button>
            )}
            <Button
              size="sm"
              variant="danger"
              onClick={() => setConfirmDelete(true)}
              disabled={confirmDelete}
              data-testid="project-delete"
            >
              Delete project
            </Button>
          </>
        }
      >
        {confirmDelete ? (
          <Callout tone="danger" title="Remove project record?">
            <p>
              This removes the project record only. Files in{" "}
              <span className="break-all font-mono">{project.root_path}</span> are preserved.
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
              <Button
                size="sm"
                variant="danger"
                onClick={() => deleteProject.mutate()}
                disabled={deleteProject.isPending}
                data-testid="project-delete-confirm"
              >
                Confirm delete
              </Button>
              <Button
                size="sm"
                onClick={() => setConfirmDelete(false)}
                disabled={deleteProject.isPending}
                data-testid="project-delete-cancel"
              >
                Cancel
              </Button>
            </div>
          </Callout>
        ) : null}
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Stat label="Tasks" value={overview.tasks.count} />
          <Stat label="Memory entries" value={overview.memory.stats.entries} />
          <Stat label="Workflows" value={overview.workflows.count} />
          <Stat
            label="Files"
            value={overview.files_preserved ? "Preserved" : "Unknown"}
            hint="Deleting a project never deletes workspace files."
          />
        </div>
        <dl className="mt-4 grid gap-2 text-sm sm:grid-cols-2">
          <div>
            <dt className="text-xs text-ops-muted">Description</dt>
            <dd className="break-words">{project.description || "No description"}</dd>
          </div>
          <div>
            <dt className="text-xs text-ops-muted">Repository</dt>
            <dd className="break-all font-mono text-xs">{project.repo_url || "Local project"}</dd>
          </div>
          <div>
            <dt className="text-xs text-ops-muted">Default branch</dt>
            <dd className="font-mono text-xs">{project.default_branch || "Not set"}</dd>
          </div>
          <div>
            <dt className="text-xs text-ops-muted">Languages / frameworks</dt>
            <dd className="text-xs">
              {[languages, frameworks].filter(Boolean).join(" · ") || "Not detected yet"}
            </dd>
          </div>
        </dl>
      </Card>

      <Card
        title="Project settings"
        description="Rename the project, update its description, or record a default branch. Files are never modified here."
      >
        <form
          className="grid gap-3 md:grid-cols-2"
          onSubmit={saveSettings}
          data-testid="project-settings-form"
        >
          <TextInput
            label="Project name"
            value={name}
            onChange={(event) => setName(event.target.value)}
            data-testid="project-edit-name"
          />
          <TextInput
            label="Default branch"
            value={defaultBranch}
            onChange={(event) => setDefaultBranch(event.target.value)}
            placeholder="main"
            data-testid="project-edit-branch"
          />
          <div className="md:col-span-2">
            <TextArea
              label="Description"
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              data-testid="project-edit-description"
            />
          </div>
          <div className="md:col-span-2">
            <Button
              type="submit"
              variant="primary"
              disabled={updateProject.isPending}
              data-testid="project-save"
            >
              Save project
            </Button>
          </div>
        </form>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Tasks" description="Tasks associated with this project root.">
          {overview.tasks.items.length === 0 ? (
            <p className="text-sm text-ops-muted">No tasks recorded for this project.</p>
          ) : (
            <ul className="space-y-2" aria-label="Project tasks">
              {overview.tasks.items.map((task) => (
                <li
                  key={task.task_id}
                  className="rounded-ops border border-ops-border bg-ops-alt p-3"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="break-words font-medium">{task.text}</span>
                    <Badge tone={task.status === "done" ? "ok" : "accent"}>{task.status}</Badge>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card title="Memory" description="User-scoped project memory entries and trust counts.">
          <div className="mb-3 flex flex-wrap gap-2 text-xs text-ops-muted">
            <Badge tone="ok">trusted: {overview.memory.stats.trusted}</Badge>
            <Badge tone="warn">untrusted: {overview.memory.stats.untrusted}</Badge>
          </div>
          {overview.memory.items.length === 0 ? (
            <p className="text-sm text-ops-muted">No memory entries for this project yet.</p>
          ) : (
            <ul className="space-y-2" aria-label="Project memory">
              {overview.memory.items.map((entry) => (
                <li
                  key={entry.entry_id}
                  className="rounded-ops border border-ops-border bg-ops-alt p-3"
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone={entry.trusted ? "ok" : "warn"}>
                      {entry.trusted ? "trusted" : "evidence"}
                    </Badge>
                    <Badge>{entry.kind}</Badge>
                    <Badge>{entry.source}</Badge>
                  </div>
                  <p className="mt-1 break-words text-sm">{entry.content}</p>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card title="Workflows" description="SDLC workflows linked to this project.">
          {overview.workflows.items.length === 0 ? (
            <p className="text-sm text-ops-muted">No workflows linked to this project yet.</p>
          ) : (
            <ul className="space-y-2" aria-label="Project workflows">
              {overview.workflows.items.map((workflow) => (
                <li
                  key={workflow.workflow_id}
                  className="rounded-ops border border-ops-border bg-ops-alt p-3"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="break-words font-medium">{workflow.title}</span>
                    <Badge tone={workflow.status === "completed" ? "ok" : "accent"}>
                      {workflow.status}
                    </Badge>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card title="Activity" description="Recent audit events for this project.">
          {overview.activity.length === 0 ? (
            <p className="text-sm text-ops-muted">No project activity recorded yet.</p>
          ) : (
            <ul className="space-y-2" aria-label="Project activity">
              {overview.activity.map((event) => (
                <li
                  key={event.id}
                  className="rounded-ops border border-ops-border bg-ops-alt p-3 text-sm"
                >
                  <p className="font-medium">{event.action}</p>
                  <p className="break-all text-xs text-ops-muted">
                    {event.target ?? "workspace"}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </div>
  );
}

export function ProjectsPage() {
  const { notify } = useToast();
  const queryClient = useQueryClient();
  const [includeArchived, setIncludeArchived] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [root, setRoot] = useState(".");
  const [description, setDescription] = useState("");
  const [importUrl, setImportUrl] = useState("");
  const [importTarget, setImportTarget] = useState("");
  const [importName, setImportName] = useState("");
  const [importBranch, setImportBranch] = useState("");

  const projects = useQuery({
    queryKey: queryKeys.projects(includeArchived),
    queryFn: () => api.projects({ include_archived: includeArchived, limit: 200 }),
  });

  const rows: ProjectRecord[] = projects.data?.projects ?? [];
  const activeId =
    selectedId && rows.some((project) => project.id === selectedId)
      ? selectedId
      : (rows[0]?.id ?? null);

  const overview = useQuery({
    queryKey: queryKeys.projectOverview(activeId ?? ""),
    queryFn: () => api.projectOverview(activeId as string),
    enabled: Boolean(activeId),
  });

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["projects"] });
  };

  const createProject = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api.createProject({
        name: name.trim(),
        root: root.trim() || ".",
        description: description.trim(),
      });
    },
    onSuccess: (result) => {
      setName("");
      setRoot(".");
      setDescription("");
      setSelectedId(result.project.id);
      refresh();
      notify(`Project "${result.project.name}" created.`, { tone: "ok" });
    },
    onError: (error: unknown) => {
      notify(errorMessage(error, "Could not create project."), { tone: "danger" });
    },
  });

  const importProject = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api.importProject({
        url: importUrl.trim(),
        target: importTarget.trim(),
        name: importName.trim() || null,
        branch: importBranch.trim() || null,
      });
    },
    onSuccess: (result) => {
      setImportUrl("");
      setImportTarget("");
      setImportName("");
      setImportBranch("");
      setSelectedId(result.project.id);
      refresh();
      notify(`Imported project "${result.project.name}".`, { tone: "ok" });
    },
    onError: (error: unknown) => {
      notify(errorMessage(error, "Could not import repository."), { tone: "danger" });
    },
  });

  const submitProject = (event: FormEvent) => {
    event.preventDefault();
    if (!name.trim()) {
      notify("Enter a project name.", { tone: "warn" });
      return;
    }
    createProject.mutate();
  };

  const submitImport = (event: FormEvent) => {
    event.preventDefault();
    if (!importUrl.trim() || !importTarget.trim()) {
      notify("Enter a repository URL and target folder.", { tone: "warn" });
      return;
    }
    importProject.mutate();
  };

  return (
    <div>
      <PageHeader
        title="Projects"
        description="Workspace-scoped projects with repository import, settings, tasks, memory, workflows, and audit activity."
        actions={
          <Button size="sm" aria-pressed={includeArchived} onClick={() => setIncludeArchived((value) => !value)}>
            {includeArchived ? "Hide archived" : "Show archived"}
          </Button>
        }
      />

      <div className="mb-4 grid gap-4 lg:grid-cols-2">
        <Card
          title="New project"
          description="Creates a folder under the workspace when it does not exist yet."
        >
          <form className="grid gap-3" onSubmit={submitProject} data-testid="project-create-form">
            <TextInput
              label="Project name"
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder="Release dashboard"
              data-testid="project-name"
            />
            <TextInput
              label="Project root"
              value={root}
              onChange={(event) => setRoot(event.target.value)}
              placeholder="."
              hint="Relative to the workspace root."
              data-testid="project-root"
            />
            <TextArea
              label="Description"
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              placeholder="What this project contains"
              data-testid="project-description"
            />
            <div>
              <Button
                type="submit"
                variant="primary"
                disabled={createProject.isPending}
                data-testid="project-create-submit"
              >
                Create project
              </Button>
            </div>
          </form>
        </Card>

        <Card
          title="Import repository"
          description="Clones an https or file repository into the workspace without storing credentials."
        >
          <form className="grid gap-3" onSubmit={submitImport} data-testid="project-import-form">
            <TextInput
              label="Repository URL"
              value={importUrl}
              onChange={(event) => setImportUrl(event.target.value)}
              placeholder="https://example.com/org/repo.git"
              data-testid="project-url"
            />
            <div className="grid gap-3 sm:grid-cols-2">
              <TextInput
                label="Target folder"
                value={importTarget}
                onChange={(event) => setImportTarget(event.target.value)}
                placeholder="imported-repo"
                data-testid="project-target"
              />
              <TextInput
                label="Branch (optional)"
                value={importBranch}
                onChange={(event) => setImportBranch(event.target.value)}
                placeholder="main"
                data-testid="project-branch"
              />
            </div>
            <TextInput
              label="Project name (optional)"
              value={importName}
              onChange={(event) => setImportName(event.target.value)}
              placeholder="Defaults to the target folder name"
              data-testid="project-import-name"
            />
            <div>
              <Button
                type="submit"
                variant="primary"
                disabled={importProject.isPending}
                data-testid="project-import-submit"
              >
                Import repository
              </Button>
            </div>
          </form>
        </Card>
      </div>

      <Card
        className="mb-4"
        title="Workspace projects"
        description="Select a project to inspect its tasks, memory, workflows, settings, and activity."
      >
        {projects.isLoading ? (
          <Spinner label="Loading projects" />
        ) : projects.isError ? (
          <Callout tone="danger" title="Projects unavailable">
            {errorMessage(projects.error, "Could not load projects. Sign in and retry.")}
          </Callout>
        ) : rows.length === 0 ? (
          <EmptyState
            title="No projects yet"
            description="Create a project or import a repository to start organizing workspace work."
          />
        ) : (
          <ul className="space-y-2" aria-label="Projects">
            {rows.map((project) => (
              <li
                key={project.id}
                className="flex flex-wrap items-start justify-between gap-3 rounded-ops border border-ops-border bg-ops-alt p-3"
              >
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-medium">{project.name}</span>
                    <Badge tone={statusTone(project.status)}>{project.status}</Badge>
                    {project.default_branch ? <Badge>{project.default_branch}</Badge> : null}
                  </div>
                  <p className="mt-1 break-words text-xs text-ops-muted">
                    {project.description || "No description"}
                  </p>
                  <p className="mt-1 break-all font-mono text-[11px] text-ops-muted">
                    {project.root_path}
                  </p>
                </div>
                <Button
                  size="sm"
                  variant={project.id === activeId ? "primary" : "secondary"}
                  aria-label={`Open ${project.name}`}
                  onClick={() => setSelectedId(project.id)}
                >
                  {project.id === activeId ? "Selected" : "Open"}
                </Button>
              </li>
            ))}
          </ul>
        )}
      </Card>

      {activeId ? (
        overview.isLoading ? (
          <Spinner label="Loading project overview" />
        ) : overview.isError ? (
          <Callout tone="danger" title="Project overview unavailable">
            {errorMessage(overview.error, "Could not load the selected project.")}
          </Callout>
        ) : overview.data ? (
          <ProjectDetail key={activeId} projectId={activeId} overview={overview.data} />
        ) : null
      ) : null}
    </div>
  );
}
