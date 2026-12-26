import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api, queryKeys } from "../lib/api";
import { useWorkspaceSelection } from "../lib/workspace-context";

export function WorkspaceSelector() {
  const auth = useQuery({ queryKey: queryKeys.auth, queryFn: () => api.authStatus() });
  const signedIn = auth.data?.signed_in ?? false;
  const projects = useQuery({
    queryKey: queryKeys.projects(false),
    queryFn: () => api.projects({ limit: 100 }),
    enabled: signedIn,
  });
  const { selection, selectProject } = useWorkspaceSelection();

  if (!signedIn) {
    return (
      <span className="hidden items-center gap-1.5 rounded-ops border border-ops-border bg-ops-alt/70 px-2.5 py-1.5 text-[11px] text-ops-muted xl:inline-flex">
        <span className="h-1.5 w-1.5 rounded-full bg-ops-muted" aria-hidden="true" />
        Local workspace
      </span>
    );
  }

  const rows = projects.data?.projects ?? [];
  const selected = rows.find((row) => row.id === selection.projectId);

  return (
    <label className="hidden min-w-0 items-center gap-2 md:flex">
      <span className="sr-only">Workspace project</span>
      <select
        aria-label="Workspace project"
        value={selected ? selected.id : ""}
        onChange={(event) => {
          const project = rows.find((row) => row.id === event.target.value);
          if (!project) {
            selectProject({ projectId: null, projectName: null, root: "." });
            return;
          }
          selectProject({
            projectId: project.id,
            projectName: project.name,
            root: project.root_path || ".",
          });
        }}
        className="ops-control h-9 max-w-[12.5rem] rounded-ops border border-ops-border bg-ops-alt px-2.5 text-xs text-ops-text"
      >
        <option value="">
          {projects.isLoading
            ? "Loading projects…"
            : `Workspace root (${auth.data?.user?.workspace_id?.slice(0, 8) ?? "local"})`}
        </option>
        {rows.map((project) => (
          <option key={project.id} value={project.id}>
            {project.name}
            {project.status === "archived" ? " (archived)" : ""}
          </option>
        ))}
      </select>
      {selection.projectId ? (
        <Link
          to="/workspace"
          className="rounded-ops px-1.5 py-1 text-[11px] text-ops-muted hover:bg-ops-alt hover:text-ops-text"
        >
          Open
        </Link>
      ) : null}
    </label>
  );
}
