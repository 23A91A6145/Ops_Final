import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { WorkspacePanel } from "../components/WorkspacePanel";
import { Callout, PageHeader, Spinner } from "../components/ui";
import { api, queryKeys, hasWorkspaceAccess} from "../lib/api";
import { useWorkspaceSelection } from "../lib/workspace-context";

export function WorkspacePage() {
  const auth = useQuery({ queryKey: queryKeys.auth, queryFn: () => api.authStatus() });
  const { selection } = useWorkspaceSelection();
  const signedIn = hasWorkspaceAccess(auth.data);

  return (
    <div>
      <PageHeader
        eyebrow="Workspace"
        title="Coding Workspace"
        description="Work on real project files: browse and search the tree, edit with Monaco, run sandboxed allow-listed terminal commands (network disabled by default), review diffs, stage or commit Git changes (hooks disabled), and roll back saved edits."
      />

      {auth.isLoading ? (
        <Spinner label="Checking session…" />
      ) : !signedIn ? (
        <Callout tone="warn" title="Sign in required">
          <p>
            Workspace tools are scoped to your local account and selected project.{" "}
            <Link className="underline" to="/onboarding">
              Sign in or create the owner account
            </Link>{" "}
            to open {selection.projectName ? `"${selection.projectName}"` : "a project"}.
          </p>
        </Callout>
      ) : (
        <div key={selection.root}>
          <WorkspacePanel />
        </div>
      )}
    </div>
  );
}
