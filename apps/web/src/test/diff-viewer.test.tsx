import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DiffViewer } from "../components/DiffViewer";
import { ThemeProvider } from "../lib/theme";
import { ToastProvider } from "../components/Toaster";
import {
  highlightTokens,
  parseUnifiedDiff,
  summarizeDiff,
} from "../lib/diff";
import { api } from "../lib/api";
import { MissionPage } from "../pages/MissionPage";

const DIFF = [
  "diff --git a/app.py b/app.py",
  "--- a/app.py",
  "+++ b/app.py",
  "@@ -1,3 +1,3 @@",
  "-value = 1  # old",
  '+value = "two"',
  " keep = True",
].join("\n");

afterEach(() => vi.restoreAllMocks());

describe("unified diff parsing", () => {
  it("parses hunks, line numbers, and file summaries", () => {
    const files = parseUnifiedDiff(DIFF);
    expect(files).toHaveLength(1);
    expect(files[0].path).toBe("app.py");
    expect(files[0].hunks[0].lines).toHaveLength(3);
    expect(files[0].hunks[0].lines[0]).toMatchObject({
      kind: "removed",
      oldNumber: 1,
      newNumber: null,
    });
    expect(files[0].hunks[0].lines[1]).toMatchObject({
      kind: "added",
      oldNumber: null,
      newNumber: 1,
    });
    expect(summarizeDiff(files)).toEqual({ files: 1, additions: 1, deletions: 1 });
  });

  it("tokenizes comments, strings, and keywords without HTML injection", () => {
    const tokens = highlightTokens('value = "two"  # note', "python");
    expect(tokens.some((token) => token.kind === "string")).toBe(true);
    expect(tokens.some((token) => token.kind === "comment")).toBe(true);
    expect(parseUnifiedDiff("<script>alert(1)</script>")).toEqual([]);
  });
});

describe("DiffViewer", () => {
  it("renders unified and side-by-side modes with indicators and status", async () => {
    const onOpenFile = vi.fn();
    render(
      <DiffViewer diff={DIFF} status="approved" title="Proposed edit" onOpenFile={onOpenFile} />,
    );

    expect(screen.getByRole("heading", { name: "Proposed edit" })).toBeInTheDocument();
    expect(screen.getByText("approved")).toBeInTheDocument();
    expect(screen.getByLabelText("1 files, 1 additions, 1 deletions")).toBeInTheDocument();
    expect(document.body.textContent).toContain("value = 1  # old");
    expect(document.body.textContent).toContain('value = "two"');
    expect(screen.getByRole("button", { name: "Open app.py in workspace" })).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Side by side" }));
    expect(screen.getByRole("button", { name: "Side by side" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getAllByRole("region").length).toBeGreaterThan(0);
  });

  it("collapses large hunks and handles empty, loading, and error states", async () => {
    const longDiff = [
      "--- a/x.py",
      "+++ b/x.py",
      "@@ -1,5 +1,5 @@",
      "-a",
      "-b",
      "-c",
      "+A",
      "+B",
      "+C",
    ].join("\n");
    const view = render(<DiffViewer diff={longDiff} collapseThreshold={2} />);
    const toggle = screen.getByRole("button", { name: "Show 4 more lines" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(toggle);
    expect(screen.getByRole("button", { name: "Collapse hunk" })).toBeInTheDocument();

    view.rerender(<DiffViewer diff="" />);
    expect(screen.getByText("No changes")).toBeInTheDocument();
  });

  it("renders loading and error states", () => {
    const loading = render(<DiffViewer diff={DIFF} loading />);
    expect(loading.getByText("Loading diff…")).toBeInTheDocument();
    loading.unmount();

    const failed = render(<DiffViewer diff={DIFF} error="fetch failed" />);
    expect(failed.getByText("fetch failed")).toBeInTheDocument();
  });
});

describe("Mission page workspace history", () => {
  it("shows history, previews rollback, and confirms only when safe", async () => {
    const record = {
      change_id: "wchg-1",
      workspace_id: "ws-1",
      project_root: "/work",
      path: "app.py",
      action: "agent.write",
      before_exists: true,
      before_sha256: "a".repeat(64),
      after_sha256: "b".repeat(64),
      diff: DIFF,
      actor_id: "u1",
      created_at: new Date().toISOString(),
      rolled_back_at: null,
      rollback_change_id: null,
      session_id: "session-history",
      task_id: "task-history",
      run_id: "run-history",
      agent_id: "coding",
      approval_id: "",
      origin: "agent",
    };
    vi.spyOn(api, "authStatus").mockResolvedValue({
      enabled: true,
      has_users: true,
      signed_in: true,
      user: {
        id: "u1",
        email: "dev@example.com",
        is_admin: true,
        role: "owner",
        workspace_id: "ws-1",
        email_verified: true,
      },
    } as never);
    vi.spyOn(api, "listTasks").mockResolvedValue({ tasks: [] } as never);
    vi.spyOn(api, "approvals").mockResolvedValue({ approvals: [] } as never);
    vi.spyOn(api, "checkpoints").mockResolvedValue({ checkpoints: [] } as never);
    vi.spyOn(api, "agentEvents").mockResolvedValue({ events: [] } as never);
    vi.spyOn(api, "workspaceChanges").mockResolvedValue({
      root: "/work",
      changes: [record],
      total: 1,
      limit: 25,
      offset: 0,
    } as never);
    const preview = vi.spyOn(api, "previewWorkspaceRollback").mockResolvedValue({
      change_id: "wchg-1",
      path: "app.py",
      action: "agent.write",
      origin: "agent",
      session_id: "session-history",
      task_id: "task-history",
      approval_id: "",
      before_exists: true,
      before_sha256: "a".repeat(64),
      expected_sha256: "b".repeat(64),
      current_exists: true,
      current_sha256: "b".repeat(64),
      can_rollback: true,
      reason: "unchanged",
      diff: DIFF,
      actor: "u1",
    });
    const rollback = vi.spyOn(api, "rollbackWorkspace").mockResolvedValue({
      rolled_back: true,
      change_id: "wchg-1",
      rollback_change_id: "wchg-2",
      path: "app.py",
      diff: DIFF,
      current: {
        path: "app.py",
        action: "write",
        diff: DIFF,
        before_sha256: "b".repeat(64),
        after_sha256: "a".repeat(64),
        before_exists: true,
        change_id: "wchg-2",
      },
    } as never);

    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={["/mission"]}>
          <ThemeProvider>
            <ToastProvider>
              <MissionPage />
            </ToastProvider>
          </ThemeProvider>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await waitFor(() => expect(screen.getByLabelText("Load session")).toBeEnabled());
    await userEvent.type(screen.getByLabelText("Load session"), "session-history");
    await userEvent.click(screen.getByRole("button", { name: "Load session" }));

    expect(await screen.findByText("Workspace history")).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByText(/agent\.write · session session-history/)).toBeInTheDocument(),
    );
    await userEvent.click(screen.getByRole("button", { name: "Preview rollback for app.py" }));
    expect(await screen.findByText("Rollback preview")).toBeInTheDocument();
    expect(screen.getByText("Current digest matches; rollback is safe.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Confirm rollback for app.py" }));
    await waitFor(() => expect(preview).toHaveBeenCalled());
    await waitFor(() =>
      expect(rollback).toHaveBeenCalledWith({
        root: ".",
        change_id: "wchg-1",
        confirm: true,
      }),
    );
  });

  it("blocks confirm button when rollback preview reports a conflict", async () => {
    const record = {
      change_id: "wchg-conflict",
      workspace_id: "ws-1",
      project_root: "/work",
      path: "app.py",
      action: "agent.write",
      before_exists: true,
      before_sha256: "a".repeat(64),
      after_sha256: "b".repeat(64),
      diff: DIFF,
      actor_id: "u1",
      created_at: new Date().toISOString(),
      rolled_back_at: null,
      rollback_change_id: null,
      session_id: "session-conflict",
      task_id: "task-conflict",
      run_id: "run-conflict",
      agent_id: "coding",
      approval_id: "",
      origin: "agent",
    };
    vi.spyOn(api, "authStatus").mockResolvedValue({
      enabled: true,
      has_users: true,
      signed_in: true,
      user: {
        id: "u1",
        email: "dev@example.com",
        is_admin: true,
        role: "owner",
        workspace_id: "ws-1",
        email_verified: true,
      },
    } as never);
    vi.spyOn(api, "listTasks").mockResolvedValue({ tasks: [] } as never);
    vi.spyOn(api, "approvals").mockResolvedValue({ approvals: [] } as never);
    vi.spyOn(api, "checkpoints").mockResolvedValue({ checkpoints: [] } as never);
    vi.spyOn(api, "agentEvents").mockResolvedValue({ events: [] } as never);
    vi.spyOn(api, "workspaceChanges").mockResolvedValue({
      root: "/work",
      changes: [record],
      total: 1,
      limit: 25,
      offset: 0,
    } as never);
    vi.spyOn(api, "previewWorkspaceRollback").mockResolvedValue({
      change_id: "wchg-conflict",
      path: "app.py",
      action: "agent.write",
      origin: "agent",
      session_id: "session-conflict",
      task_id: "task-conflict",
      approval_id: "",
      before_exists: true,
      before_sha256: "a".repeat(64),
      expected_sha256: "b".repeat(64),
      current_exists: true,
      current_sha256: "c".repeat(64),
      can_rollback: false,
      reason: "modified",
      diff: "",
      actor: "u1",
    });

    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={["/mission"]}>
          <ThemeProvider>
            <ToastProvider>
              <MissionPage />
            </ToastProvider>
          </ThemeProvider>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await waitFor(() => expect(screen.getByLabelText("Load session")).toBeEnabled());
    await userEvent.type(screen.getByLabelText("Load session"), "session-conflict");
    await userEvent.click(screen.getByRole("button", { name: "Load session" }));
    await waitFor(() =>
      expect(screen.getByText(/agent\.write · session session-conflict/)).toBeInTheDocument(),
    );
    await userEvent.click(screen.getByRole("button", { name: "Preview rollback for app.py" }));
    expect(
      await screen.findByText("Rollback blocked: modified. Reload before retrying."),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Confirm rollback for app.py" })).toBeDisabled();
  });
});
