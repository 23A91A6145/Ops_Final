import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DiffViewer } from "../components/DiffViewer";
import { SessionStream } from "../components/SessionStream";
import { ToastProvider } from "../components/Toaster";
import { api } from "../lib/api";
import { ThemeProvider } from "../lib/theme";
import { MissionPage } from "../pages/MissionPage";
import { SessionPage } from "../pages/SessionPage";

const TWO_FILE_DIFF = [
  "diff --git a/a.py b/a.py",
  "--- a/a.py",
  "+++ b/a.py",
  "@@ -1 +1 @@",
  "-a = 0",
  "+a = 1",
  "diff --git a/b.py b/b.py",
  "--- a/b.py",
  "+++ b/b.py",
  "@@ -1 +1 @@",
  "-b = 0",
  "+b = 1",
].join("\n");

const USER = {
  id: "u1",
  email: "dev@example.com",
  is_admin: true,
  role: "owner" as const,
  workspace_id: "ws-1",
  email_verified: true,
};

function wrap(ui: React.ReactNode, path = "/mission") {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={[path]}>
        <ThemeProvider>
          <ToastProvider>{ui}</ToastProvider>
        </ThemeProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  api.setCsrf(null);
});

describe("Step 3 per-file diff decisions", () => {
  it("renders per-file accept/reject buttons and decision badges", async () => {
    const onFileDecision = vi.fn();
    const view = render(
      <DiffViewer
        diff={TWO_FILE_DIFF}
        status="proposed"
        title="Proposed diff"
        onFileDecision={onFileDecision}
      />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Accept a.py" }));
    await userEvent.click(screen.getByRole("button", { name: "Reject b.py" }));
    expect(onFileDecision).toHaveBeenNthCalledWith(1, "a.py", "accepted");
    expect(onFileDecision).toHaveBeenNthCalledWith(2, "b.py", "rejected");

    view.rerender(
      <DiffViewer
        diff={TWO_FILE_DIFF}
        status="proposed"
        fileDecisions={{ "a.py": "accepted", "b.py": "rejected" }}
      />,
    );
    expect(screen.getByText("accepted")).toBeInTheDocument();
    expect(screen.getByText("rejected")).toBeInTheDocument();
  });

  it("posts per-file decisions from the mission approval card", async () => {
    api.setCsrf("csrf-test");
    const approval = {
      id: "appr-files",
      approval_id: "appr-files",
      session_id: "sess-files",
      run_id: "run-files",
      step_index: 0,
      action: "agent_patch",
      state: "pending",
      risk: "high",
      summary: "Update two files",
      diff: TWO_FILE_DIFF,
      diff_sha256: "c".repeat(64),
      files: ["a.py", "b.py"],
      payload: {
        actions: [
          { op: "write_file", path: "a.py", content: "a = 1\n" },
          { op: "write_file", path: "b.py", content: "b = 1\n" },
        ],
      },
      requested_at: new Date().toISOString(),
    };
    vi.spyOn(api, "authStatus").mockResolvedValue({
      enabled: true,
      has_users: true,
      signed_in: true,
      user: USER,
    });
    vi.spyOn(api, "listTasks").mockResolvedValue({ tasks: [] } as never);
    vi.spyOn(api, "approvals").mockResolvedValue({ approvals: [approval] } as never);
    vi.spyOn(api, "workspaceChanges").mockResolvedValue({
      root: ".",
      changes: [],
      total: 0,
      limit: 25,
      offset: 0,
    } as never);
    const decideFile = vi.spyOn(api, "decideApprovalFile").mockResolvedValue({
      ...approval,
      payload: { ...approval.payload, file_decisions: { "a.py": "accepted" } },
    } as never);

    wrap(<MissionPage />);
    expect(await screen.findByText("Update two files")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Accept a.py" }));
    await waitFor(() =>
      expect(decideFile).toHaveBeenCalledWith("appr-files", {
        path: "a.py",
        decision: "accept",
      }),
    );
    await userEvent.click(screen.getByRole("button", { name: "Reject b.py" }));
    await waitFor(() =>
      expect(decideFile).toHaveBeenCalledWith("appr-files", {
        path: "b.py",
        decision: "reject",
      }),
    );
  });
});

describe("Step 3 live session stream and checkpoint rewind", () => {
  it("connects to the SSE stream, renders events, and deduplicates by id", async () => {
    const instances: FakeEventSource[] = [];
    class FakeEventSource {
      url: string;
      onopen: ((event: Event) => void) | null = null;
      onmessage: ((event: MessageEvent) => void) | null = null;
      onerror: ((event: Event) => void) | null = null;
      closed = false;

      constructor(url: string) {
        this.url = url;
        instances.push(this);
      }

      close() {
        this.closed = true;
      }
    }
    vi.stubGlobal("EventSource", FakeEventSource);

    render(<SessionStream />);
    await userEvent.type(screen.getByLabelText("Stream session id"), "sess-live");
    await userEvent.click(screen.getByRole("button", { name: "Connect stream" }));
    expect(instances).toHaveLength(1);
    expect(instances[0].url).toBe("/v1/ops/events?session_id=sess-live");

    const event = {
      id: 7,
      kind: "step_started",
      agent: "coding",
      session_id: "sess-live",
      step_index: 1,
      message: "Editing app.py",
      data: {
        actions: [{ op: "write_file", path: "app.py", ok: true }],
        tool_outputs: ["wrote app.py"],
      },
      created_at: new Date().toISOString(),
    };
    act(() => {
      instances[0].onopen?.(new Event("open"));
      instances[0].onmessage?.({
        data: JSON.stringify({ type: "agent_event", data: event }),
      } as MessageEvent);
      instances[0].onmessage?.({
        data: JSON.stringify({ type: "agent_event", data: event }),
      } as MessageEvent);
    });
    expect(await screen.findByText("Editing app.py")).toBeInTheDocument();
    expect(screen.getAllByText("Editing app.py")).toHaveLength(1);
    expect(screen.getByText("write_file app.py · ok")).toBeInTheDocument();
    expect(screen.getByText("wrote app.py")).toBeInTheDocument();
    expect(screen.getByText(/latest step 1/)).toBeInTheDocument();
    expect(screen.getByText("live")).toBeInTheDocument();
  });

  it("auto-connects a session from URL query params and offers recent sessions", async () => {
    const instances: FakeEventSource[] = [];
    class FakeEventSource {
      url: string;
      onopen: ((event: Event) => void) | null = null;
      onmessage: ((event: MessageEvent) => void) | null = null;
      onerror: ((event: Event) => void) | null = null;
      closed = false;

      constructor(url: string) {
        this.url = url;
        instances.push(this);
      }

      close() {
        this.closed = true;
      }
    }
    vi.stubGlobal("EventSource", FakeEventSource);
    vi.spyOn(api, "authStatus").mockResolvedValue({
      enabled: true,
      has_users: true,
      signed_in: true,
      user: USER,
    });
    vi.spyOn(api, "listTasks").mockResolvedValue({ tasks: [] } as never);
    vi.spyOn(api, "memorySessions").mockResolvedValue({
      workspace_id: "ws-1",
      sessions: [
        {
          session_id: "sess-url",
          workspace_id: "ws-1",
          files: {},
          updated_at: "2026-12-30T10:00:00Z",
        },
        {
          session_id: "sess-older",
          workspace_id: "ws-1",
          files: {},
          updated_at: "2026-12-29T10:00:00Z",
        },
      ],
    } as never);
    const checkpoints = vi.spyOn(api, "checkpoints").mockImplementation(async (id) => ({
      session_id: id,
      checkpoints: [
        {
          checkpoint_id: `ckpt-${id}`,
          session_id: id,
          run_id: "run-1",
          step_index: 2,
          created_at: new Date().toISOString(),
          state: "DONE",
          summary: `checkpoint for ${id}`,
          todos: [],
          files_touched: [],
        },
      ],
    }) as never);

    wrap(<SessionPage />, "/sessions?session_id=sess-url&tab=checkpoints");

    expect(screen.getByRole("tab", { name: "Checkpoints" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(await screen.findByText("Step 2 · DONE")).toBeInTheDocument();
    expect(checkpoints).toHaveBeenCalledWith("sess-url");
    expect(await screen.findByText("checkpoint for sess-url")).toBeInTheDocument();
    await waitFor(() => expect(instances).toHaveLength(1));
    expect(instances[0].url).toBe("/v1/ops/events?session_id=sess-url");

    const recent = await screen.findByLabelText("Recent sessions");
    await waitFor(() =>
      expect(screen.getByRole("option", { name: "sess-older" })).toBeInTheDocument(),
    );
    expect(recent).toBeEnabled();
    await userEvent.selectOptions(recent, "sess-older");
    await waitFor(() => expect(checkpoints).toHaveBeenCalledWith("sess-older"));
    expect(await screen.findByText("checkpoint for sess-older")).toBeInTheDocument();
    await waitFor(() =>
      expect(instances.some((item) => item.url === "/v1/ops/events?session_id=sess-older")).toBe(true),
    );
  });

  it("rewinds a checkpoint from the checkpoints tab after confirmation", async () => {
    api.setCsrf("csrf-test");
    vi.spyOn(api, "authStatus").mockResolvedValue({
      enabled: true,
      has_users: true,
      signed_in: true,
      user: USER,
    });
    vi.spyOn(api, "listTasks").mockResolvedValue({ tasks: [] } as never);
    vi.spyOn(api, "checkpoints").mockResolvedValue({
      session_id: "sess-rewind",
      checkpoints: [
        {
          checkpoint_id: "ckpt-1",
          session_id: "sess-rewind",
          run_id: "run-1",
          step_index: 2,
          created_at: new Date().toISOString(),
          state: "DONE",
          summary: "after step 2",
          todos: [],
          files_touched: ["app.py"],
        },
      ],
    } as never);
    const rewind = vi.spyOn(api, "rewindCheckpoint").mockResolvedValue({
      rewound: true,
      session_id: "sess-rewind",
      checkpoint_id: "ckpt-1",
      step_index: 2,
      rolled_back: [
        { change_id: "wchg-2", rollback_change_id: "wchg-3", path: "app.py", diff: "" },
      ],
    });

    wrap(<SessionPage />, "/sessions");
    await userEvent.click(screen.getByRole("tab", { name: "Checkpoints" }));
    const input = await screen.findByLabelText("Session id");
    await userEvent.type(input, "sess-rewind");
    await userEvent.click(screen.getByRole("button", { name: "Load" }));
    expect(await screen.findByText("Step 2 · DONE")).toBeInTheDocument();
    await userEvent.click(
      screen.getByRole("button", { name: "Rewind to checkpoint ckpt-1" }),
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Confirm rewind to checkpoint ckpt-1" }),
    );
    await waitFor(() =>
      expect(rewind).toHaveBeenCalledWith("sess-rewind", {
        checkpoint_id: "ckpt-1",
        confirm: true,
      }),
    );
    expect(
      await screen.findByText("Rewound 1 file change(s) to checkpoint ckpt-1."),
    ).toBeInTheDocument();
  });
});
