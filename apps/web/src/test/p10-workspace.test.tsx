import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { ToastProvider } from "../components/Toaster";
import { api } from "../lib/api";
import { ThemeProvider } from "../lib/theme";

vi.mock("../components/MonacoEditor", () => ({
  MonacoEditor: ({
    value,
    onChange,
    markers,
  }: {
    value: string;
    onChange?: (value: string) => void;
    markers?: unknown[];
  }) => (
    <textarea
      aria-label="Code editor"
      value={value}
      data-markers={String(markers?.length ?? 0)}
      onChange={(event) => onChange?.(event.target.value)}
    />
  ),
}));

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const USER = {
  id: "u1",
  email: "dev@example.com",
  is_admin: true,
  role: "owner",
  workspace_id: "ws-1",
  email_verified: true,
};

function cleanGit() {
  return {
    repository: true,
    root: "/tmp/workspace/demo",
    branch: "main",
    detached: false,
    clean: true,
    changes: [],
  };
}

function dirtyGit() {
  return {
    ...cleanGit(),
    clean: false,
    changes: [
      {
        path: "app.py",
        status: "M",
        index_status: " ",
        worktree_status: "M",
        staged: false,
        unstaged: true,
        untracked: false,
      },
    ],
  };
}

function renderSession() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/session"]}>
        <ThemeProvider>
          <ToastProvider>
            <App />
          </ToastProvider>
        </ThemeProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

interface Call {
  method: string;
  url: string;
  body: unknown;
  headers: Headers;
}

function installWorkspaceMock(options: { git?: ReturnType<typeof cleanGit> | ReturnType<typeof dirtyGit> } = {}) {
  const calls: Call[] = [];
  const files: Record<string, string> = {
    "keep.py": "value = 1\n",
    "app.py": "# app.py\n",
  };
  const fileShas: Record<string, string> = {
    "keep.py": "a".repeat(64),
    "app.py": "b".repeat(64),
  };
  let currentGit = options.git ?? cleanGit();
  let changes: Array<Record<string, unknown>> = [];
  let currentRoot = "demo";
  let approvalState = "pending";

  vi.spyOn(globalThis, "fetch").mockImplementation(
    async (input: RequestInfo | URL, init: RequestInit = {}) => {
      const url = new URL(String(input), "http://localhost");
      const method = (init.method ?? "GET").toUpperCase();
      const body =
        typeof init.body === "string" && init.body ? (JSON.parse(init.body) as unknown) : undefined;
      calls.push({ method, url: url.toString(), body, headers: new Headers(init.headers) });
      const pathname = url.pathname;

      if (pathname === "/v1/ops/auth/status") {
        return jsonResponse({ enabled: true, has_users: true, signed_in: true, user: USER });
      }
      if (pathname === "/v1/ops/auth/session") {
        return jsonResponse({
          user: USER,
          csrf: "csrf-p10",
          expires_at: 99,
          onboarding: {},
          settings: {},
          members: [],
        });
      }
      if (pathname === "/v1/ops/version") {
        return jsonResponse({ version: "0.1.0-test" });
      }
      if (pathname === "/v1/ops/workspace/project") {
        return jsonResponse({
          valid: true,
          root: currentRoot,
          languages: ["python"],
          frameworks: ["pytest"],
          ignore_files: [".gitignore"],
          profile: {},
          git: currentGit,
        });
      }
      if (pathname === "/v1/ops/workspace/tree") {
        return jsonResponse({
          root: currentRoot,
          path: ".",
          entries: [
            { path: "app.py", size: 10, is_dir: false },
            { path: "keep.py", size: 10, is_dir: false },
            { path: "src", size: 0, is_dir: true },
          ],
        });
      }
      if (pathname === "/v1/ops/workspace/changes" && method === "GET") {
        return jsonResponse({ root: currentRoot, changes });
      }
      if (pathname === "/v1/ops/workspace/file" && method === "GET") {
        const requested = url.searchParams.get("path") || "keep.py";
        const content = files[requested] ?? `# ${requested}\n`;
        return jsonResponse({
          path: requested,
          size: content.length,
          binary: false,
          truncated: false,
          sha256: fileShas[requested] ?? "a".repeat(64),
          content,
        });
      }
      if (pathname === "/v1/ops/workspace/file" && method === "PUT") {
        const payload = body as { path: string; content: string; expected_sha256?: string | null };
        const expected = payload.expected_sha256 ?? null;
        if (expected !== null && expected !== "" && expected !== fileShas[payload.path]) {
          return jsonResponse(
            { error: { message: "file changed since it was read", code: "workspace_conflict" } },
            409,
          );
        }
        const beforeExists = Boolean(files[payload.path]);
        files[payload.path] = payload.content;
        fileShas[payload.path] = "c".repeat(64);
        const record = {
          change_id: "wchg-1111",
          workspace_id: "ws-1",
          project_root: currentRoot,
          path: payload.path,
          action: "write",
          before_exists: beforeExists,
          before_sha256: "b".repeat(64),
          after_sha256: "c".repeat(64),
          diff: `--- a/${payload.path}\n+++ b/${payload.path}\n+${payload.content.trim()}`,
          actor_id: "u1",
          created_at: "2026-12-19T00:00:00+00:00",
          rolled_back_at: null,
          rollback_change_id: null,
        };
        changes = [record, ...changes];
        return jsonResponse({ ...record, change_id: record.change_id });
      }
      if (pathname === "/v1/ops/workspace/file/download") {
        const requested = url.searchParams.get("path") || "keep.py";
        const content = files[requested] ?? `# ${requested}\n`;
        return new Response(new TextEncoder().encode(content), {
          headers: {
            "Content-Disposition": `attachment; filename="${requested}"`,
            "X-Content-SHA256": fileShas[requested] ?? "a".repeat(64),
          },
        });
      }
      if (pathname === "/v1/ops/workspace/file/upload") {
        const payload = body as { path: string; content_base64: string };
        const binary = atob(payload.content_base64);
        let content = "";
        for (let index = 0; index < binary.length; index += 1) {
          content += String.fromCharCode(binary.charCodeAt(index));
        }
        files[payload.path] = content;
        fileShas[payload.path] = "d".repeat(64);
        const record = {
          change_id: "wchg-upload",
          workspace_id: "ws-1",
          project_root: currentRoot,
          path: payload.path,
          action: "write",
          before_exists: false,
          before_sha256: "",
          after_sha256: fileShas[payload.path],
          diff: "",
          actor_id: "u1",
          created_at: "2026-12-19T00:00:00+00:00",
          rolled_back_at: null,
          rollback_change_id: null,
        };
        changes = [record, ...changes];
        return jsonResponse({ ...record, change_id: record.change_id });
      }
      if (pathname === "/v1/ops/workspace/file/delete") {
        const payload = body as { path: string; expected_sha256?: string | null };
        const expected = payload.expected_sha256 ?? null;
        if (expected !== null && expected !== fileShas[payload.path]) {
          return jsonResponse(
            { error: { message: "file changed since it was read", code: "workspace_conflict" } },
            409,
          );
        }
        const beforeExists = Boolean(files[payload.path]);
        const beforeSha256 = fileShas[payload.path] ?? "";
        delete files[payload.path];
        delete fileShas[payload.path];
        const record = {
          change_id: "wchg-delete",
          workspace_id: "ws-1",
          project_root: currentRoot,
          path: payload.path,
          action: "delete",
          before_exists: beforeExists,
          before_sha256: beforeSha256,
          after_sha256: "",
          diff: "",
          actor_id: "u1",
          created_at: "2026-12-19T00:00:00+00:00",
          rolled_back_at: null,
          rollback_change_id: null,
        };
        return jsonResponse({ ...record, change_id: record.change_id });
      }
      if (pathname === "/v1/ops/workspace/search") {
        const payload = body as { query: string };
        return jsonResponse({
          query: payload.query,
          hits: [{ path: "keep.py", line: 1, text: "value = 1" }],
        });
      }
      if (pathname === "/v1/ops/workspace/rollback") {
        const payload = body as { change_id: string };
        files["keep.py"] = "value = 1\n";
        changes = changes.map((item) =>
          item.change_id === payload.change_id
            ? {
                ...item,
                rolled_back_at: "2026-12-19T00:01:00+00:00",
                rollback_change_id: "wchg-2222",
              }
            : item,
        );
        return jsonResponse({
          rolled_back: true,
          change_id: payload.change_id,
          rollback_change_id: "wchg-2222",
          path: "keep.py",
          diff: "--- a/keep.py\n+++ b/keep.py\n-value = 2\n+value = 1",
          current: {
            path: "keep.py",
            action: "rollback",
            diff: "",
            before_sha256: "c".repeat(64),
            after_sha256: "b".repeat(64),
            before_exists: true,
            change_id: "wchg-2222",
          },
        });
      }
      if (pathname === "/v1/ops/workspace/terminal") {
        const payload = body as { command: string };
        if (payload.command.includes("&&")) {
          return jsonResponse({
            root: currentRoot,
            check: "terminal",
            command: ["python"],
            passed: false,
            failed: 1,
            errors: ["shell metacharacters rejected"],
            summary: "terminal failed",
            raw_tail: "",
            exit_code: null,
            timed_out: false,
            unavailable: false,
            duration_ms: 0,
          });
        }
        return jsonResponse({
          root: currentRoot,
          check: "terminal",
          command: ["python", "-m", "pytest", "-q"],
          passed: true,
          failed: 0,
          errors: [],
          summary: "terminal passed",
          raw_tail: "1 passed in 0.01s",
          exit_code: 0,
          timed_out: false,
          unavailable: false,
          duration_ms: 12,
        });
      }
      if (pathname === "/v1/ops/workspace/git/status") {
        return jsonResponse(currentGit);
      }
      if (pathname === "/v1/ops/workspace/git/diff") {
        return jsonResponse({
          path: url.searchParams.get("path") || "app.py",
          staged: url.searchParams.get("staged") === "true",
          diff: "--- a/app.py\n+++ b/app.py\n-value = 1\n+value = 2",
          truncated: false,
        });
      }
      if (pathname === "/v1/ops/workspace/git/stage") {
        const payload = body as { paths: string[] };
        currentGit = {
          ...dirtyGit(),
          changes: dirtyGit().changes.map((change) =>
            payload.paths.includes(change.path)
              ? { ...change, status: "M ", index_status: "M", worktree_status: " ", staged: true, unstaged: false }
              : change,
          ),
        };
        return jsonResponse(currentGit);
      }
      if (pathname === "/v1/ops/workspace/git/commit") {
        currentGit = cleanGit();
        return jsonResponse({
          committed: true,
          message: "update app",
          output: "[main abc123] update app",
          truncated: false,
          status: currentGit,
        });
      }
      if (pathname === "/v1/ops/workspace/git/branches") {
        const remoteUrl = url.searchParams.get("url");
        return jsonResponse(
          remoteUrl
            ? { url: remoteUrl, branches: ["main", "feature"], truncated: false }
            : { current: "main", branches: ["main", "feature"] },
        );
      }
      if (pathname === "/v1/ops/workspace/git/clone") {
        const payload = body as { target: string; branch: string | null };
        currentRoot = `demo/${payload.target}`;
        return jsonResponse({
          imported: true,
          root: currentRoot,
          url: "file:///tmp/source",
          branch: payload.branch || "",
          output: "Cloned",
          truncated: false,
          project: { name: "imported" },
        });
      }
      if (pathname === "/v1/ops/workspace/git/operation") {
        const payload = body as { operation: string; approval_id?: string | null };
        if (!payload.approval_id) {
          approvalState = "pending";
          return jsonResponse({
            executed: false,
            approval_required: true,
            summary: "Discard uncommitted changes with git reset --hard HEAD",
            approval: {
              id: "appr-git-1",
              session_id: "workspace-git:ws-1",
              run_id: "git-run",
              step_index: -1,
              action: "git.reset",
              state: "pending",
              risk: "high",
              summary: "Reset working tree",
              diff: "",
              diff_sha256: "",
              files: [],
            },
          });
        }
        if (approvalState !== "approved") {
          return jsonResponse({ error: { message: "approval is pending", code: "approval_not_approved" } }, 409);
        }
        currentGit = cleanGit();
        return jsonResponse({
          executed: true,
          approval_required: false,
          approval_id: payload.approval_id,
          result: {
            operation: payload.operation,
            summary: "reset complete",
            output: "HEAD is now at abc123 initial",
            truncated: false,
            status: currentGit,
          },
        });
      }
      if (pathname.startsWith("/v1/ops/approvals/") && pathname.endsWith("/decision")) {
        const payload = body as { decision: string };
        approvalState = payload.decision === "approve" ? "approved" : "rejected";
        return jsonResponse({
          id: "appr-git-1",
          session_id: "workspace-git:ws-1",
          run_id: "git-run",
          step_index: -1,
          action: "git.reset",
          state: approvalState,
          risk: "high",
          summary: "Reset working tree",
          diff: "",
          diff_sha256: "",
          files: [],
          resume_required: false,
        });
      }
      return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
    },
  );
  return { calls };
}

beforeEach(() => {
  api.setCsrf(null);
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("Workspace tools page", () => {
  it("opens a real file, searches, saves with a diff, and rolls back with audit", async () => {
    const { calls } = installWorkspaceMock();
    renderSession();
    await userEvent.click(await screen.findByRole("tab", { name: "Workspace" }));
    const workspacePanel = screen.getByRole("tabpanel", { name: "Workspace" });
    expect(await within(workspacePanel).findByText("pytest")).toBeInTheDocument();

    await userEvent.click(await within(workspacePanel).findByRole("button", { name: "keep.py" }));
    const editor = (await within(workspacePanel).findByLabelText("Code editor")) as HTMLTextAreaElement;
    expect(editor.value).toBe("value = 1\n");

    await userEvent.clear(editor);
    await userEvent.type(editor, "value = 2");
    await userEvent.click(within(workspacePanel).getByRole("button", { name: "Save file" }));
    expect((await within(workspacePanel).findAllByText("Saved keep.py")).length).toBeGreaterThan(0);
    expect(within(workspacePanel).getAllByText(/\+value = 2/).length).toBeGreaterThan(0);
    const saveCall = calls.find(
      (call) => call.method === "PUT" && call.url.endsWith("/v1/ops/workspace/file"),
    );
    expect(saveCall?.body).toMatchObject({ path: "keep.py", content: "value = 2" });
    expect(saveCall?.headers.get("x-ops-csrf")).toBe("csrf-p10");

    const searchInput = within(workspacePanel).getByLabelText("Search workspace");
    await userEvent.type(searchInput, "value");
    await userEvent.click(screen.getByRole("button", { name: "Search" }));
    expect(await within(workspacePanel).findByText("keep.py:1")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("tab", { name: "History" }));
    const historyPanel = screen.getByRole("tabpanel", { name: /History/ });
    await userEvent.click(within(historyPanel).getByRole("button", { name: "Roll back" }));
    expect(await screen.findByText("rolled back")).toBeInTheDocument();
    expect(screen.getByText("Rolled back keep.py.")).toBeInTheDocument();
    const rollbackCall = calls.find((call) => call.url.endsWith("/v1/ops/workspace/rollback"));
    expect(rollbackCall?.body).toEqual({
      root: "demo",
      change_id: "wchg-1111",
      confirm: true,
    });

    await userEvent.click(screen.getByRole("tab", { name: "Files" }));
    const restored = (await within(workspacePanel).findByLabelText("Code editor")) as HTMLTextAreaElement;
    await waitFor(() => expect(restored.value).toBe("value = 1\n"));
  });

  it("runs allow-listed terminal commands and imports a repository branch", async () => {
    const { calls } = installWorkspaceMock();
    renderSession();
    await userEvent.click(await screen.findByRole("tab", { name: "Workspace" }));
    await screen.findByText("pytest");

    await userEvent.click(screen.getByRole("tab", { name: "Terminal" }));
    const terminalPanel = screen.getByRole("tabpanel", { name: "Terminal" });
    await userEvent.type(within(terminalPanel).getByLabelText("Terminal command"), "python -m pytest -q");
    await userEvent.click(within(terminalPanel).getByRole("button", { name: "Run command" }));
    expect(await within(terminalPanel).findByText("1 passed in 0.01s")).toBeInTheDocument();
    expect(within(terminalPanel).getByText("passed")).toBeInTheDocument();

    await userEvent.clear(within(terminalPanel).getByLabelText("Terminal command"));
    await userEvent.type(within(terminalPanel).getByLabelText("Terminal command"), "python -m pytest && id");
    await userEvent.click(within(terminalPanel).getByRole("button", { name: "Run command" }));
    expect(await within(terminalPanel).findByText("shell metacharacters rejected")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("tab", { name: "Git" }));
    const gitPanel = screen.getByRole("tabpanel", { name: "Git" });
    await userEvent.type(within(gitPanel).getByLabelText("Repository URL"), "file:///tmp/source");
    await userEvent.type(within(gitPanel).getByLabelText("Clone target folder"), "imported");
    await userEvent.click(within(gitPanel).getByRole("button", { name: "Load branches" }));
    const branchSelect = await within(gitPanel).findByLabelText("Clone branch");
    expect(branchSelect).toHaveValue("main");
    await userEvent.selectOptions(branchSelect, "feature");
    await userEvent.click(within(gitPanel).getByRole("button", { name: "Import repository" }));
    await waitFor(() =>
      expect(
        calls.some(
          (call) =>
            call.url.endsWith("/v1/ops/workspace/git/clone") &&
            (call.body as { branch?: string }).branch === "feature",
        ),
      ).toBe(true),
    );
  });

  it("stages, commits, and gates destructive Git operations behind approval", async () => {
    const { calls } = installWorkspaceMock({ git: dirtyGit() });
    renderSession();
    await userEvent.click(await screen.findByRole("tab", { name: "Workspace" }));
    await screen.findByText("pytest");

    await userEvent.click(screen.getByRole("tab", { name: "Git" }));
    const gitPanel = screen.getByRole("tabpanel", { name: "Git" });
    expect(await within(gitPanel).findByText("app.py")).toBeInTheDocument();
    await userEvent.click(within(gitPanel).getByRole("button", { name: "Diff" }));
    expect(await within(gitPanel).findByText(/\+value = 2/)).toBeInTheDocument();
    await userEvent.click(within(gitPanel).getByRole("button", { name: "Stage" }));
    await waitFor(() =>
      expect(within(gitPanel).getByRole("button", { name: "Staged" })).toBeDisabled(),
    );

    await userEvent.type(within(gitPanel).getByLabelText("Commit message"), "update app");
    await userEvent.click(within(gitPanel).getByRole("button", { name: "Commit" }));
    expect(await within(gitPanel).findByText("Working tree clean.")).toBeInTheDocument();

    await userEvent.click(within(gitPanel).getByRole("button", { name: "git reset" }));
    expect(await within(gitPanel).findByText("Approval required: reset")).toBeInTheDocument();
    await userEvent.click(within(gitPanel).getByRole("button", { name: "Approve & run" }));
    expect(await within(gitPanel).findByText("HEAD is now at abc123 initial")).toBeInTheDocument();

    const operationCalls = calls.filter((call) => call.url.endsWith("/v1/ops/workspace/git/operation"));
    expect(operationCalls[0]?.body).toEqual({ root: "demo", operation: "reset", approval_id: null });
    expect(operationCalls[1]?.body).toEqual({
      root: "demo",
      operation: "reset",
      approval_id: "appr-git-1",
    });
    const decision = calls.find((call) => call.url.endsWith("/decision"));
    expect(decision?.body).toEqual({ decision: "approve" });
  });

  it("creates a new workspace file and uploads a text file", async () => {
    const { calls } = installWorkspaceMock();
    renderSession();
    await userEvent.click(await screen.findByRole("tab", { name: "Workspace" }));
    const workspacePanel = screen.getByRole("tabpanel", { name: "Workspace" });
    await screen.findByText("pytest");

    await userEvent.type(within(workspacePanel).getByLabelText("New file path"), "new.py");
    await userEvent.click(within(workspacePanel).getByRole("button", { name: "New file" }));
    const editor = (await within(workspacePanel).findByLabelText("Code editor")) as HTMLTextAreaElement;
    await userEvent.type(editor, "hello");
    await userEvent.click(within(workspacePanel).getByRole("button", { name: "Save file" }));
    await waitFor(() =>
      expect(
        calls.some(
          (call) =>
            call.method === "PUT" &&
            call.url.endsWith("/v1/ops/workspace/file") &&
            (call.body as { path?: string }).path === "new.py" &&
            (call.body as { expected_sha256?: string }).expected_sha256 === "",
        ),
      ).toBe(true),
    );

    const uploadInput = within(workspacePanel).getByLabelText("Upload file");
    await userEvent.upload(uploadInput, new File(["uploaded\n"], "uploaded.txt"));
    await userEvent.click(within(workspacePanel).getByRole("button", { name: "Upload" }));
    await waitFor(() =>
      expect(
        calls.some(
          (call) =>
            call.url.endsWith("/v1/ops/workspace/file/upload") &&
            (call.body as { path?: string }).path === "uploaded.txt",
        ),
      ).toBe(true),
    );
    expect(await within(workspacePanel).findByLabelText("Code editor")).toBeInTheDocument();
  });
});
