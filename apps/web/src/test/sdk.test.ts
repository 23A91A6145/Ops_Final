import { describe, expect, it, vi } from "vitest";
import { OpsClient } from "@ops/sdk";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("OpsClient", () => {
  it("captures CSRF from login and sends it on state-changing requests", async () => {
    const calls: Array<{ url: string; init: RequestInit }> = [];
    const fetchStub = vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
      const url = String(input);
      calls.push({ url, init });
      if (url.endsWith("/auth/login")) {
        return jsonResponse({
          user: { id: "u1", email: "dev@example.com", is_admin: true },
          csrf: "csrf-token",
          expires_at: 1,
        });
      }
      if (url.endsWith("/studio/settings")) {
        return jsonResponse({ settings: {}, mode: "free", gate: {}, privacy: {}, providers: [] });
      }
      return jsonResponse({}, 404);
    });

    const client = new OpsClient({ fetch: fetchStub as unknown as typeof fetch });
    await client.login({ email: "dev@example.com", password: "secret" });
    expect(client.getCsrf()).toBe("csrf-token");

    await client.updateSettings({ mode: "free" });
    const [, headers] = calls;
    const sent = new Headers(headers.init.headers);
    expect(sent.get("x-ops-csrf")).toBe("csrf-token");
    expect(headers.init.method).toBe("PUT");
  });

  it("raises a typed error with the server code", async () => {
    const fetchStub = vi.fn(async () =>
      jsonResponse({ error: { message: "invalid csrf token", code: "csrf_failed" } }, 403),
    );
    const client = new OpsClient({ fetch: fetchStub as unknown as typeof fetch });
    await expect(client.logout()).rejects.toMatchObject({
      status: 403,
      code: "csrf_failed",
    });
  });

  it("posts Router Lab comparisons with CSRF and reads the lab log", async () => {
    const calls: Array<{ url: string; init: RequestInit }> = [];
    const fetchStub = vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
      const url = String(input);
      calls.push({ url, init });
      if (url.endsWith("/router/compare")) {
        return jsonResponse({ comparison_id: "lab-1", results: [] });
      }
      if (url.includes("/router/lab")) {
        return jsonResponse({ comparisons: [], circuits: [], measured: true });
      }
      return jsonResponse({}, 404);
    });
    const client = new OpsClient({ fetch: fetchStub as unknown as typeof fetch });
    client.setCsrf("csrf-lab");
    const result = await client.compareModels({ task: "hello", max_tokens: 16 });
    expect(result.comparison_id).toBe("lab-1");
    const posted = new Headers(calls[0]?.init.headers);
    expect(posted.get("x-ops-csrf")).toBe("csrf-lab");
    expect(calls[0]?.init.method).toBe("POST");

    await client.routerLab(5);
    expect(calls[1]?.url).toBe("/v1/ops/studio/router/lab?limit=5");
  });

  it("classifies, matches, scores, routes, and lists decisions via optimizer endpoints", async () => {
    const calls: Array<{ url: string; init: RequestInit }> = [];
    const fetchStub = vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
      const url = String(input);
      calls.push({ url, init });
      if (url.endsWith("/v1/ops/optimizer/classify")) {
        return jsonResponse({ category: "testing", task_type: "tests", confidence: 0.8 });
      }
      if (url.endsWith("/v1/ops/optimizer/match")) {
        return jsonResponse({ classification: {}, matches: [], matches_detail: [] });
      }
      if (url.endsWith("/v1/ops/optimizer/score")) {
        return jsonResponse({ classification: {}, scores: [] });
      }
      if (url.endsWith("/v1/ops/optimizer/route")) {
        return jsonResponse({ selected_model: "mock/strong", policy: "balanced" });
      }
      if (url.includes("/v1/ops/optimizer/decisions")) {
        return jsonResponse({ decisions: [] });
      }
      return jsonResponse({}, 404);
    });
    const client = new OpsClient({ fetch: fetchStub as unknown as typeof fetch });

    const classification = await client.optimizerClassify({ task_description: "Add tests" });
    expect(classification.category).toBe("testing");
    await client.optimizerMatch({ task_description: "Add tests", model_ids: ["mock/strong"] });
    await client.optimizerScore({ task_description: "Add tests" });
    const decision = await client.optimizerRoute({
      task_description: "Add tests",
      policy: "balanced",
    });
    expect(decision.selected_model).toBe("mock/strong");
    await client.optimizerDecisions(5);

    expect(calls.map((call) => call.url)).toEqual([
      "/v1/ops/optimizer/classify",
      "/v1/ops/optimizer/match",
      "/v1/ops/optimizer/score",
      "/v1/ops/optimizer/route",
      "/v1/ops/optimizer/decisions?limit=5",
    ]);
    expect(JSON.parse(String(calls[3]?.init.body))).toEqual({
      task_description: "Add tests",
      policy: "balanced",
    });
  });

  it("routes with execution and manages optimizer evaluation history", async () => {
    const calls: Array<{ url: string; init: RequestInit }> = [];
    const fetchStub = vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
      const url = String(input);
      calls.push({ url, init });
      if (url.endsWith("/v1/ops/optimizer/route")) {
        return jsonResponse({
          request_id: "req-1",
          selected_model: "mock/strong",
          execution: { request_id: "req-1", model: "mock/strong", provider: "mock" },
        });
      }
      if (url.endsWith("/v1/ops/optimizer/evaluate")) {
        return jsonResponse({ eval_id: "eval_1", status: "completed", results: [] });
      }
      if (url.includes("/v1/ops/optimizer/evaluations?")) {
        return jsonResponse({ evaluations: [], total: 0, limit: 5, offset: 0, has_more: false });
      }
      if (url.includes("/v1/ops/optimizer/evaluations/eval_1/results")) {
        return jsonResponse({ eval_id: "eval_1", results: [], total: 0 });
      }
      if (url.endsWith("/v1/ops/optimizer/evaluations/eval_1")) {
        return jsonResponse({ eval_id: "eval_1", status: "completed" });
      }
      return jsonResponse({}, 404);
    });
    const client = new OpsClient({ fetch: fetchStub as unknown as typeof fetch });
    client.setCsrf("csrf-opt");

    const routed = await client.optimizerRoute({
      task_description: "Add tests",
      policy: "manual",
      preferred_model: "mock/strong",
      execute: true,
    });
    expect(routed.execution?.model).toBe("mock/strong");

    await client.optimizerEvaluate({ task_type: "code_generation", model_ids: ["mock/strong"] });
    await client.optimizerEvaluations({ limit: 5, status: "completed" });
    await client.optimizerEvaluation("eval_1");
    await client.optimizerEvaluationResults("eval_1", { limit: 2, offset: 1 });

    expect(calls.map((call) => call.url)).toEqual([
      "/v1/ops/optimizer/route",
      "/v1/ops/optimizer/evaluate",
      "/v1/ops/optimizer/evaluations?limit=5&status=completed",
      "/v1/ops/optimizer/evaluations/eval_1",
      "/v1/ops/optimizer/evaluations/eval_1/results?limit=2&offset=1",
    ]);
    expect(calls[0]?.init.method).toBe("POST");
    expect(new Headers(calls[0]?.init.headers).get("x-ops-csrf")).toBe("csrf-opt");
    expect(JSON.parse(String(calls[0]?.init.body))).toEqual({
      task_description: "Add tests",
      policy: "manual",
      preferred_model: "mock/strong",
      execute: true,
    });
    expect(JSON.parse(String(calls[1]?.init.body))).toEqual({
      task_type: "code_generation",
      model_ids: ["mock/strong"],
    });
  });

  it("clears CSRF on logout", async () => {
    const fetchStub = vi.fn(async () => jsonResponse({ signed_out: true }));
    const client = new OpsClient({ fetch: fetchStub as unknown as typeof fetch });
    client.setCsrf("abc");
    await client.logout();
    expect(client.getCsrf()).toBeNull();
  });

  it("lists approvals, posts decisions with CSRF, and reads agent trace endpoints", async () => {
    const calls: Array<{ url: string; init: RequestInit }> = [];
    const fetchStub = vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
      const url = String(input);
      calls.push({ url, init });
      if (url.includes("/v1/ops/approvals?")) {
        return jsonResponse({ approvals: [{ id: "appr-1", state: "pending" }] });
      }
      if (url.endsWith("/v1/ops/approvals/appr-1")) {
        return jsonResponse({ id: "appr-1", state: "pending" });
      }
      if (url.endsWith("/v1/ops/approvals/appr-1/decision")) {
        return jsonResponse({ id: "appr-1", state: "approved", resume_required: true });
      }
      if (url.endsWith("/v1/ops/agents/sess-1/events")) {
        return jsonResponse({ session_id: "sess-1", events: [] });
      }
      if (url.endsWith("/v1/ops/checkpoints/sess-1")) {
        return jsonResponse({ session_id: "sess-1", checkpoints: [] });
      }
      return jsonResponse({}, 404);
    });
    const client = new OpsClient({ fetch: fetchStub as unknown as typeof fetch });
    client.setCsrf("csrf-approval");

    const listed = await client.approvals({ session_id: "sess-1", state: "pending" });
    expect(listed.approvals[0]?.id).toBe("appr-1");
    expect(calls[0]?.url).toBe("/v1/ops/approvals?session_id=sess-1&state=pending");

    await client.approval("appr-1");
    const decided = await client.decideApproval("appr-1", {
      decision: "approve",
      note: "looks safe",
    });
    expect(decided.resume_required).toBe(true);
    const decisionCall = calls[2];
    expect(decisionCall?.url).toBe("/v1/ops/approvals/appr-1/decision");
    expect(decisionCall?.init.method).toBe("POST");
    expect(new Headers(decisionCall?.init.headers).get("x-ops-csrf")).toBe("csrf-approval");
    expect(JSON.parse(String(decisionCall?.init.body))).toEqual({
      decision: "approve",
      note: "looks safe",
    });

    await client.agentEvents("sess-1");
    expect(calls[3]?.url).toBe("/v1/ops/agents/sess-1/events");
    await client.checkpoints("sess-1");
    expect(calls[4]?.url).toBe("/v1/ops/checkpoints/sess-1");
  });

  it("calls the workflow APIs with scoped paths, CSRF, and query parameters", async () => {
    const calls: Array<{ url: string; init: RequestInit }> = [];
    const fetchStub = vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
      const url = String(input);
      calls.push({ url, init });
      if (url === "/v1/ops/workflows?status=active&limit=10") {
        return jsonResponse({ workspace_id: "ws-1", count: 1, workflows: [{ workflow_id: "wf-1" }] });
      }
      if (url.endsWith("/release-readiness")) {
        return jsonResponse({ ready_for_release_planning: true, deployment_executed: false });
      }
      if (url.endsWith("/tasks/task-1")) {
        return jsonResponse({ task: { task_id: "task-1", status: "done" }, snapshot: {} });
      }
      return jsonResponse({ workflow_id: "wf-1", deleted: true }, 200);
    });
    const client = new OpsClient({ fetch: fetchStub as unknown as typeof fetch });
    client.setCsrf("csrf-workflow");

    const listed = await client.workflows({ status: "active", limit: 10 });
    expect(listed.count).toBe(1);
    expect(calls[0]?.url).toBe("/v1/ops/workflows?status=active&limit=10");

    await client.createWorkflow({ title: "Ship", goal: "Plan", root: "." });
    expect(calls[1]?.url).toBe("/v1/ops/workflows");
    expect(calls[1]?.init.method).toBe("POST");

    await client.workflow("wf/1");
    expect(calls[2]?.url).toBe("/v1/ops/workflows/wf%2F1");

    await client.setWorkflowStatus("wf-1", { status: "active" });
    expect(calls[3]?.url).toBe("/v1/ops/workflows/wf-1/status");
    expect(JSON.parse(String(calls[3]?.init.body))).toEqual({ status: "active" });

    await client.addWorkflowTask("wf-1", {
      title: "Verify",
      stage: "verification",
      priority: "high",
    });
    expect(calls[4]?.url).toBe("/v1/ops/workflows/wf-1/tasks");

    await client.updateWorkflowTask("wf-1", "task-1", { status: "done" });
    expect(calls[5]?.url).toBe("/v1/ops/workflows/wf-1/tasks/task-1");
    expect(calls[5]?.init.method).toBe("PATCH");

    await client.addWorkflowCitation("wf-1", {
      claim: "Tests pass",
      label: "fact",
      source_url: "https://docs.pytest.org/en/stable/",
      excerpt: "docs",
    });
    expect(calls[6]?.url).toBe("/v1/ops/workflows/wf-1/citations");

    await client.addWorkflowGate("wf-1", {
      name: "release",
      risk: "high",
      summary: "Approve plan only",
    });
    expect(calls[7]?.url).toBe("/v1/ops/workflows/wf-1/gates");

    await client.decideWorkflowGate("wf-1", "gate/1", {
      decision: "approve",
      note: "safe",
    });
    expect(calls[8]?.url).toBe("/v1/ops/workflows/wf-1/gates/gate%2F1/decision");

    const readiness = await client.workflowReleaseReadiness("wf-1");
    expect(readiness.deployment_executed).toBe(false);
    expect(calls[9]?.url).toBe("/v1/ops/workflows/wf-1/release-readiness");

    await client.deleteWorkflow("wf-1");
    expect(calls[10]?.url).toBe("/v1/ops/workflows/wf-1");
    expect(calls[10]?.init.method).toBe("DELETE");

    for (const call of calls.slice(1)) {
      if (call.init.method && call.init.method !== "GET") {
        expect(new Headers(call.init.headers).get("x-ops-csrf")).toBe("csrf-workflow");
      }
    }
  });

  it("calls project APIs with scoped paths, query parameters, and CSRF", async () => {
    const calls: Array<{ url: string; init: RequestInit }> = [];
    const fetchStub = vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
      const url = String(input);
      calls.push({ url, init });
      if (url.startsWith("/v1/ops/projects?") || url.endsWith("/overview")) {
        return jsonResponse({ workspace_id: "ws-1", count: 0, projects: [] });
      }
      if (url === "/v1/ops/projects/import") {
        return jsonResponse({ project: { id: "proj-1" }, import: { imported: true } });
      }
      if (url === "/v1/ops/projects/proj%2F1" && init.method === "DELETE") {
        return jsonResponse({ project_id: "proj/1", deleted: true, files_preserved: true });
      }
      return jsonResponse({ project: { id: "proj-1" } });
    });
    const client = new OpsClient({ fetch: fetchStub as unknown as typeof fetch });
    client.setCsrf("csrf-projects");

    await client.projects({ include_archived: true, limit: 25 });
    expect(calls[0]?.url).toBe("/v1/ops/projects?include_archived=true&limit=25");

    await client.createProject({ name: "Alpha", root: "alpha", description: "First" });
    expect(calls[1]?.url).toBe("/v1/ops/projects");
    expect(calls[1]?.init.method).toBe("POST");
    expect(JSON.parse(String(calls[1]?.init.body))).toEqual({
      name: "Alpha",
      root: "alpha",
      description: "First",
    });

    await client.importProject({
      url: "https://example.test/repo.git",
      target: "repo",
      branch: "main",
    });
    expect(calls[2]?.url).toBe("/v1/ops/projects/import");
    expect(calls[2]?.init.method).toBe("POST");

    await client.project("proj/1");
    expect(calls[3]?.url).toBe("/v1/ops/projects/proj%2F1");

    await client.projectOverview("proj/1");
    expect(calls[4]?.url).toBe("/v1/ops/projects/proj%2F1/overview");

    await client.updateProject("proj/1", { name: "Renamed" });
    expect(calls[5]?.url).toBe("/v1/ops/projects/proj%2F1");
    expect(calls[5]?.init.method).toBe("PATCH");

    await client.archiveProject("proj/1");
    expect(calls[6]?.url).toBe("/v1/ops/projects/proj%2F1/archive");
    expect(calls[6]?.init.method).toBe("POST");

    await client.restoreProject("proj/1");
    expect(calls[7]?.url).toBe("/v1/ops/projects/proj%2F1/restore");
    expect(calls[7]?.init.method).toBe("POST");

    const deleted = await client.deleteProject("proj/1");
    expect(deleted.files_preserved).toBe(true);
    expect(calls[8]?.url).toBe("/v1/ops/projects/proj%2F1");
    expect(calls[8]?.init.method).toBe("DELETE");

    for (const call of calls) {
      if (call.init.method && call.init.method !== "GET") {
        expect(new Headers(call.init.headers).get("x-ops-csrf")).toBe("csrf-projects");
      }
    }
  });

  it("calls read-only Data Hub endpoints with pagination and model encoding", async () => {
    const calls: Array<{ url: string; init: RequestInit }> = [];
    const client = new OpsClient({
      baseUrl: "",
      fetch: (async (input: RequestInfo | URL, init: RequestInit = {}) => {
        calls.push({ url: String(input), init });
        return new Response(
          JSON.stringify({
            scope: "global_catalog",
            items: [],
            total: 0,
            limit: 10,
            offset: 5,
            as_of: "2026-12-22",
            thresholds: {},
            model: "mock/strong",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }) as typeof fetch,
    });

    await client.hubSources({ limit: 10, offset: 5 });
    await client.hubStale({ limit: 10, offset: 5 });
    await client.hubProvenance("mock/strong", { limit: 10, offset: 5 });
    await client.hubRuns({ limit: 10, offset: 5 });

    expect(calls[0]?.url).toBe("/v1/ops/hub/sources?limit=10&offset=5");
    expect(calls[1]?.url).toBe("/v1/ops/hub/stale?limit=10&offset=5");
    expect(calls[2]?.url).toBe("/v1/ops/hub/provenance/mock/strong?limit=10&offset=5");
    expect(calls[3]?.url).toBe("/v1/ops/hub/runs?limit=10&offset=5");
  });
});
