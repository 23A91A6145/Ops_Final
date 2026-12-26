import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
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

function renderProjects() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/projects"]}>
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

describe("Projects page", () => {
  it("creates, imports, edits, archives, restores, and deletes projects with scoped overview data", async () => {
    const projects: Array<Record<string, unknown>> = [
      {
        id: "proj-alpha",
        name: "Alpha",
        root_path: "/tmp/workspace/alpha",
        workspace_id: "ws-1",
        description: "First project",
        status: "active",
        repo_url: "",
        default_branch: "main",
        created_at: "2026-12-19T10:00:00Z",
        updated_at: "2026-12-19T10:00:00Z",
      },
    ];
    const calls: Array<{ url: string; method: string; body: unknown; csrf: string | null }> = [];

    const overview = (project: Record<string, unknown>) => ({
      project,
      profile: { languages: ["TypeScript"], frameworks: ["React"] },
      tasks: {
        count: project.id === "proj-alpha" ? 1 : 0,
        items:
          project.id === "proj-alpha"
            ? [
                {
                  task_id: "task-1",
                  text: "Ship the Projects workspace",
                  project_root: project.root_path,
                  status: "in_progress",
                  created_at: "2026-12-19T10:05:00Z",
                  deadline: null,
                  mode: null,
                  privacy: null,
                  plan: [],
                  steps: [],
                },
              ]
            : [],
      },
      memory: {
        stats: {
          entries: project.id === "proj-alpha" ? 1 : 0,
          trusted: project.id === "proj-alpha" ? 1 : 0,
          untrusted: 0,
          max_items: 50,
        },
        items:
          project.id === "proj-alpha"
            ? [
                {
                  entry_id: "mem-1",
                  workspace_id: "ws-1",
                  user_id: "u1",
                  project_root: project.root_path,
                  kind: "preference",
                  content: "Prefer Vitest for UI checks",
                  source: "user",
                  trusted: true,
                  tags: [],
                  created_at: "2026-12-19T10:06:00Z",
                  updated_at: "2026-12-19T10:06:00Z",
                },
              ]
            : [],
      },
      workflows: {
        count: project.id === "proj-alpha" ? 1 : 0,
        items:
          project.id === "proj-alpha"
            ? [
                {
                  workflow_id: "wf-1",
                  workspace_id: "ws-1",
                  title: "Release plan",
                  goal: "Plan only",
                  project_root: project.root_path,
                  status: "active",
                  created_by: "u1",
                  created_at: "2026-12-19T10:07:00Z",
                  updated_at: "2026-12-19T10:07:00Z",
                },
              ]
            : [],
      },
      activity: [
        {
          id: "evt-1",
          workspace_id: "ws-1",
          actor_id: "u1",
          action: "project.create",
          target: project.id,
          metadata: {},
          created_at: 1_800_000_000,
        },
      ],
      files_preserved: true,
    });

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
            csrf: "csrf-projects",
            expires_at: 99,
            onboarding: {},
            settings: {},
            members: [],
          });
        }
        if (url.startsWith("/v1/ops/projects?") && method === "GET") {
          const includeArchived = url.includes("include_archived=true");
          const visible = projects.filter(
            (project) => includeArchived || project.status === "active",
          );
          return jsonResponse({ workspace_id: "ws-1", count: visible.length, projects: visible });
        }
        if (url === "/v1/ops/projects" && method === "POST") {
          const payload = body as { name: string; root: string; description: string };
          const project = {
            id: "proj-beta",
            name: payload.name,
            root_path: `/tmp/workspace/${payload.root}`,
            workspace_id: "ws-1",
            description: payload.description,
            status: "active",
            repo_url: "",
            default_branch: "",
            created_at: "2026-12-19T11:00:00Z",
            updated_at: "2026-12-19T11:00:00Z",
          };
          projects.unshift(project);
          return jsonResponse({ project });
        }
        if (url === "/v1/ops/projects/import" && method === "POST") {
          const payload = body as {
            url: string;
            target: string;
            name: string | null;
            branch: string | null;
          };
          const project = {
            id: "proj-imported",
            name: payload.name ?? payload.target,
            root_path: `/tmp/workspace/${payload.target}`,
            workspace_id: "ws-1",
            description: "",
            status: "active",
            repo_url: payload.url,
            default_branch: payload.branch ?? "main",
            created_at: "2026-12-19T11:05:00Z",
            updated_at: "2026-12-19T11:05:00Z",
          };
          projects.push(project);
          return jsonResponse({
            project,
            import: {
              imported: true,
              root: project.root_path,
              url: payload.url,
              branch: "main",
              output: "",
              truncated: false,
              project: {},
            },
          });
        }
        const overviewMatch = url.match(/^\/v1\/ops\/projects\/([^/]+)\/overview$/);
        if (overviewMatch && method === "GET") {
          const project = projects.find((item) => item.id === decodeURIComponent(overviewMatch[1]));
          return project
            ? jsonResponse(overview(project))
            : jsonResponse({ error: { message: "project not found", code: "not_found" } }, 404);
        }
        const archiveMatch = url.match(/^\/v1\/ops\/projects\/([^/]+)\/(archive|restore)$/);
        if (archiveMatch && method === "POST") {
          const project = projects.find((item) => item.id === decodeURIComponent(archiveMatch[1]));
          if (!project) {
            return jsonResponse({ error: { message: "project not found", code: "not_found" } }, 404);
          }
          project.status = archiveMatch[2] === "archive" ? "archived" : "active";
          project.updated_at = "2026-12-19T11:30:00Z";
          return jsonResponse({ project });
        }
        const projectMatch = url.match(/^\/v1\/ops\/projects\/([^/]+)$/);
        if (projectMatch) {
          const index = projects.findIndex(
            (item) => item.id === decodeURIComponent(projectMatch[1]),
          );
          if (index < 0) {
            return jsonResponse({ error: { message: "project not found", code: "not_found" } }, 404);
          }
          if (method === "PATCH") {
            Object.assign(projects[index], body, { updated_at: "2026-12-19T11:20:00Z" });
            return jsonResponse({ project: projects[index] });
          }
          if (method === "DELETE") {
            const [removed] = projects.splice(index, 1);
            return jsonResponse({
              project_id: removed.id,
              deleted: true,
              files_preserved: true,
            });
          }
          if (method === "GET") {
            return jsonResponse({ project: projects[index] });
          }
        }
        return jsonResponse({ error: { message: "not found", code: "not_found" } }, 404);
      },
    );

    renderProjects();

    expect(await screen.findByRole("heading", { name: "Projects" })).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Open Alpha" })).toBeInTheDocument();
    expect(await screen.findByText("Ship the Projects workspace")).toBeInTheDocument();
    expect(screen.getByText("Prefer Vitest for UI checks")).toBeInTheDocument();
    expect(screen.getByText("Release plan")).toBeInTheDocument();
    expect(screen.getByText("project.create")).toBeInTheDocument();
    expect(screen.getByText("TypeScript · React")).toBeInTheDocument();

    await userEvent.type(screen.getByTestId("project-name"), "Beta");
    await userEvent.clear(screen.getByTestId("project-root"));
    await userEvent.type(screen.getByTestId("project-root"), "beta");
    await userEvent.type(screen.getByTestId("project-description"), "Second project");
    await userEvent.click(screen.getByTestId("project-create-submit"));
    await waitFor(() => {
      const call = calls.find(
        (item) => item.method === "POST" && item.url === "/v1/ops/projects",
      );
      expect(call?.body).toEqual({
        name: "Beta",
        root: "beta",
        description: "Second project",
      });
      expect(call?.csrf).toBe("csrf-projects");
    });
    expect((await screen.findAllByText("Second project")).length).toBeGreaterThan(0);

    await userEvent.type(
      screen.getByTestId("project-url"),
      "https://example.test/team/repo.git",
    );
    await userEvent.type(screen.getByTestId("project-target"), "repo");
    await userEvent.type(screen.getByTestId("project-import-name"), "Imported Repo");
    await userEvent.click(screen.getByTestId("project-import-submit"));
    await waitFor(() => {
      const call = calls.find(
        (item) => item.method === "POST" && item.url === "/v1/ops/projects/import",
      );
      expect(call?.body).toEqual({
        url: "https://example.test/team/repo.git",
        target: "repo",
        name: "Imported Repo",
        branch: null,
      });
      expect(call?.csrf).toBe("csrf-projects");
    });
    expect((await screen.findAllByText("Imported Repo")).length).toBeGreaterThan(0);

    await userEvent.click(screen.getByRole("button", { name: "Open Alpha" }));
    await waitFor(() =>
      expect(screen.getByTestId("project-settings-form")).toBeInTheDocument(),
    );
    await userEvent.clear(screen.getByTestId("project-edit-name"));
    await userEvent.type(screen.getByTestId("project-edit-name"), "Alpha Two");
    await userEvent.clear(screen.getByTestId("project-edit-description"));
    await userEvent.type(screen.getByTestId("project-edit-description"), "Updated scope");
    await userEvent.clear(screen.getByTestId("project-edit-branch"));
    await userEvent.type(screen.getByTestId("project-edit-branch"), "develop");
    await userEvent.click(screen.getByTestId("project-save"));
    await waitFor(() => {
      const call = calls.find(
        (item) => item.method === "PATCH" && item.url === "/v1/ops/projects/proj-alpha",
      );
      expect(call?.body).toEqual({
        name: "Alpha Two",
        description: "Updated scope",
        default_branch: "develop",
      });
      expect(call?.csrf).toBe("csrf-projects");
    });

    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Open Alpha Two" })).toBeInTheDocument(),
    );
    await userEvent.click(screen.getByTestId("project-archive"));
    await waitFor(() => {
      const call = calls.find(
        (item) => item.method === "POST" && item.url === "/v1/ops/projects/proj-alpha/archive",
      );
      expect(call?.csrf).toBe("csrf-projects");
    });
    await waitFor(() =>
      expect(screen.queryByRole("button", { name: "Open Alpha Two" })).not.toBeInTheDocument(),
    );

    await userEvent.click(screen.getByRole("button", { name: "Show archived" }));
    expect(await screen.findByRole("button", { name: "Open Alpha Two" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Open Alpha Two" }));
    const restore = await screen.findByTestId("project-restore");
    const detail = screen.getByTestId("project-detail");
    expect(within(detail).getByText("archived")).toBeInTheDocument();
    await userEvent.click(restore);
    await waitFor(() => {
      const call = calls.find(
        (item) => item.method === "POST" && item.url === "/v1/ops/projects/proj-alpha/restore",
      );
      expect(call?.csrf).toBe("csrf-projects");
    });

    await userEvent.click(screen.getByTestId("project-delete"));
    expect(screen.getByTestId("project-delete-confirm")).toBeInTheDocument();
    await userEvent.click(screen.getByTestId("project-delete-confirm"));
    await waitFor(() => {
      const call = calls.find(
        (item) => item.method === "DELETE" && item.url === "/v1/ops/projects/proj-alpha",
      );
      expect(call?.csrf).toBe("csrf-projects");
    });
    await waitFor(() =>
      expect(screen.queryByRole("button", { name: "Open Alpha Two" })).not.toBeInTheDocument(),
    );

    for (const call of calls.filter((item) => item.method !== "GET")) {
      expect(call.csrf).toBe("csrf-projects");
    }
  });
});
