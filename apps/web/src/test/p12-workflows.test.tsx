import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { ToastProvider } from "../components/Toaster";
import { ThemeProvider } from "../lib/theme";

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

function renderWorkflows() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/workflows"]}>
        <ThemeProvider>
          <ToastProvider>
            <App />
          </ToastProvider>
        </ThemeProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("Workflows page", () => {
  it("creates, updates, cites, gates, checks readiness, and deletes a workflow", async () => {
    const workflows = [
      {
        workflow_id: "wf-1",
        workspace_id: "ws-1",
        title: "Ship P12",
        goal: "Research, plan, verify, review, and prepare release",
        project_root: "/tmp/project",
        status: "planned",
        created_by: "u1",
        created_at: "2026-12-19T10:00:00Z",
        updated_at: "2026-12-19T10:00:00Z",
      },
    ];
    const tasks: Array<Record<string, unknown>> = [];
    const citations: Array<Record<string, unknown>> = [];
    const gates: Array<Record<string, unknown>> = [];
    const calls: Array<{ url: string; method: string; body: unknown; csrf: string | null }> = [];

    const readiness = () => ({
      ready_for_release_planning: true,
      deployment_executed: false,
      mode: "planning_config_check_only",
      blockers: [],
      tasks: { total: tasks.length, done: 1, unfinished: 0, blocked: 0 },
      citations: { facts: 1, assumptions: 1, total: 2 },
      gates: { total: gates.length, approved: gates.length },
      config_checks: [{ name: "bind_security", passed: true }],
      note: "No deployment, publish, tag, or push is performed. Check local configuration before release planning.",
    });

    const snapshot = (workflowId: string) => {
      const workflow = workflows.find((item) => item.workflow_id === workflowId);
      if (!workflow) {
        return null;
      }
      return {
        workflow,
        tasks: tasks.filter((item) => item.workflow_id === workflowId),
        citations: citations.filter((item) => item.workflow_id === workflowId),
        gates: gates.filter((item) => item.workflow_id === workflowId),
      };
    };

    vi.spyOn(globalThis, "fetch").mockImplementation(
      async (input: RequestInfo | URL, init: RequestInit = {}) => {
        const url = String(input);
        const method = (init.method ?? "GET").toUpperCase();
        const headers = new Headers(init.headers);
        const body = init.body ? JSON.parse(String(init.body)) : null;
        calls.push({ url, method, body, csrf: headers.get("x-ops-csrf") });

        if (url.endsWith("/v1/ops/auth/status")) {
          return jsonResponse({ enabled: true, has_users: true, signed_in: true, user: USER });
        }
        if (url.endsWith("/v1/ops/auth/session")) {
          return jsonResponse({
            user: USER,
            csrf: "csrf-workflow",
            expires_at: 99,
            onboarding: {},
            settings: {},
            members: [],
          });
        }
        if (url.startsWith("/v1/ops/workflows?") && method === "GET") {
          return jsonResponse({
            workspace_id: "ws-1",
            count: workflows.length,
            workflows,
          });
        }
        if (url === "/v1/ops/workflows" && method === "POST") {
          return jsonResponse(snapshot("wf-1"));
        }
        if (url === "/v1/ops/workflows/wf-1/release-readiness" && method === "GET") {
          return jsonResponse(readiness());
        }
        if (url === "/v1/ops/workflows/wf-1" && method === "DELETE") {
          workflows.splice(0, workflows.length);
          return jsonResponse({ workflow_id: "wf-1", deleted: true });
        }
        if (url === "/v1/ops/workflows/wf-1" && method === "GET") {
          const result = snapshot("wf-1");
          return result
            ? jsonResponse(result)
            : jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
        }
        if (url === "/v1/ops/workflows/wf-1/status" && method === "POST") {
          const payload = body as { status: string };
          workflows[0].status = payload.status;
          return jsonResponse(snapshot("wf-1"));
        }
        if (url === "/v1/ops/workflows/wf-1/tasks" && method === "POST") {
          const payload = body as Record<string, unknown>;
          const task = {
            task_id: "task-1",
            workflow_id: "wf-1",
            workspace_id: "ws-1",
            title: payload.title,
            stage: payload.stage,
            status: payload.status,
            priority: payload.priority,
            risk: payload.risk,
            estimate_minutes: payload.estimate_minutes,
            created_at: "2026-12-19T10:01:00Z",
            updated_at: "2026-12-19T10:01:00Z",
          };
          tasks.push(task);
          return jsonResponse({ task, snapshot: snapshot("wf-1") });
        }
        if (url === "/v1/ops/workflows/wf-1/tasks/task-1" && method === "PATCH") {
          const payload = body as Record<string, unknown>;
          Object.assign(tasks[0], payload, { updated_at: "2026-12-19T10:02:00Z" });
          return jsonResponse({ task: tasks[0], snapshot: snapshot("wf-1") });
        }
        if (url === "/v1/ops/workflows/wf-1/citations" && method === "POST") {
          const payload = body as Record<string, unknown>;
          const citation = {
            citation_id: "cit-1",
            workflow_id: "wf-1",
            workspace_id: "ws-1",
            claim: payload.claim,
            label: payload.label,
            source_url: payload.source_url,
            excerpt: payload.excerpt,
            created_by: "u1",
            created_at: "2026-12-19T10:03:00Z",
          };
          citations.push(citation);
          return jsonResponse({ citation, snapshot: snapshot("wf-1") });
        }
        if (url === "/v1/ops/workflows/wf-1/gates" && method === "POST") {
          const payload = body as Record<string, unknown>;
          const gate = {
            gate_id: "gate-1",
            workflow_id: "wf-1",
            workspace_id: "ws-1",
            name: payload.name,
            risk: payload.risk,
            summary: payload.summary,
            state: "pending",
            requested_by: "u1",
            decided_by: null,
            note: "",
            created_at: "2026-12-19T10:04:00Z",
            decided_at: null,
          };
          gates.push(gate);
          return jsonResponse({ gate, snapshot: snapshot("wf-1") });
        }
        if (url === "/v1/ops/workflows/wf-1/gates/gate-1/decision" && method === "POST") {
          const payload = body as { decision: string; note: string };
          Object.assign(gates[0], {
            state: payload.decision === "approve" ? "approved" : "rejected",
            decided_by: "u1",
            note: payload.note,
            decided_at: "2026-12-19T10:05:00Z",
          });
          return jsonResponse({ gate: gates[0], snapshot: snapshot("wf-1") });
        }
        return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
      },
    );

    renderWorkflows();

    expect(await screen.findByRole("heading", { name: "SDLC Workflows" })).toBeInTheDocument();
    expect(await screen.findByText("Ship P12")).toBeInTheDocument();
    expect(await screen.findByText(/Ready for release planning/)).toBeInTheDocument();
    expect(screen.getByText(/deployment_executed: false/)).toBeInTheDocument();

    await userEvent.type(screen.getByLabelText("Workflow title"), "Ship P13");
    await userEvent.type(screen.getByLabelText("Goal"), "Verify release quality");
    await userEvent.click(screen.getByRole("button", { name: "Create workflow" }));
    await waitFor(() => {
      const call = calls.find(
        (item) => item.method === "POST" && item.url === "/v1/ops/workflows",
      );
      expect(call?.body).toMatchObject({
        title: "Ship P13",
        goal: "Verify release quality",
        root: ".",
      });
      expect(call?.csrf).toBe("csrf-workflow");
    });

    await userEvent.type(screen.getByLabelText("Task title"), "Run focused tests");
    await userEvent.selectOptions(screen.getByLabelText("Stage"), "verification");
    await userEvent.selectOptions(screen.getByLabelText("Priority"), "high");
    await userEvent.type(screen.getByLabelText("Estimate minutes"), "30");
    await userEvent.click(screen.getByRole("button", { name: "Add task" }));
    await waitFor(() => {
      const call = calls.find(
        (item) => item.method === "POST" && item.url === "/v1/ops/workflows/wf-1/tasks",
      );
      expect(call?.body).toMatchObject({
        title: "Run focused tests",
        stage: "verification",
        status: "todo",
        priority: "high",
        estimate_minutes: 30,
      });
    });

    const taskList = await screen.findByRole("list", { name: "Workflow tasks" });
    expect(taskList).toBeInTheDocument();
    const taskStatus = screen.getByLabelText("Status for Run focused tests");
    await userEvent.selectOptions(taskStatus, "done");
    await waitFor(() => {
      const call = calls.find(
        (item) => item.method === "PATCH" && item.url === "/v1/ops/workflows/wf-1/tasks/task-1",
      );
      expect(call?.body).toEqual({ status: "done" });
    });

    await userEvent.selectOptions(screen.getByLabelText("Label"), "fact");
    await userEvent.type(
      screen.getByLabelText("Source URL"),
      "https://docs.pytest.org/en/stable/",
    );
    await userEvent.type(screen.getByLabelText("Claim"), "Focused tests pass locally");
    await userEvent.type(screen.getByLabelText("Excerpt"), "pytest documentation");
    await userEvent.click(screen.getByRole("button", { name: "Add citation" }));
    await waitFor(() => {
      const call = calls.find(
        (item) => item.method === "POST" && item.url === "/v1/ops/workflows/wf-1/citations",
      );
      expect(call?.body).toMatchObject({
        claim: "Focused tests pass locally",
        label: "fact",
        source_url: "https://docs.pytest.org/en/stable/",
        excerpt: "pytest documentation",
      });
    });

    await userEvent.selectOptions(screen.getByLabelText("Gate"), "review");
    await userEvent.type(screen.getByLabelText("Gate summary"), "Approve release plan only");
    await userEvent.click(screen.getByRole("button", { name: "Request gate" }));
    const approve = await screen.findByRole("button", { name: "Approve review" });
    await userEvent.type(screen.getByLabelText("Decision note for review"), "plan looks safe");
    await userEvent.click(approve);
    await waitFor(() => {
      const call = calls.find(
        (item) =>
          item.method === "POST" && item.url === "/v1/ops/workflows/wf-1/gates/gate-1/decision",
      );
      expect(call?.body).toEqual({ decision: "approve", note: "plan looks safe" });
    });

    await userEvent.selectOptions(screen.getByLabelText("Workflow status"), "active");
    await waitFor(() => {
      const call = calls.find(
        (item) => item.method === "POST" && item.url === "/v1/ops/workflows/wf-1/status",
      );
      expect(call?.body).toEqual({ status: "active" });
    });

    await userEvent.click(screen.getByRole("button", { name: "Delete workflow" }));
    await userEvent.click(screen.getByRole("button", { name: "Confirm delete workflow" }));
    await waitFor(() => {
      expect(
        calls.some(
          (item) => item.method === "DELETE" && item.url === "/v1/ops/workflows/wf-1",
        ),
      ).toBe(true);
    });
    expect(await screen.findByText("No workflows yet")).toBeInTheDocument();
  });
});
