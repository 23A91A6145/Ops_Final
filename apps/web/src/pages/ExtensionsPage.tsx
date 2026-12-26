import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import {
  Badge,
  Button,
  Callout,
  Card,
  PageHeader,
  Stat,
} from "../components/ui";
import { api, queryKeys } from "../lib/api";
import { useToast } from "../lib/toast-context";

const AGENT_CLIENTS = [
  {
    name: "OpenCode",
    note: "OpenAI-compatible provider recipe included in the repo. Point it at the base URL above to get started.",
    status: "recipe",
    tone: "accent" as const,
  },
  {
    name: "Cline",
    note: "Add an OpenAI-compatible profile with the base URL above, model auto, and any local API key string.",
    status: "recipe",
    tone: "muted" as const,
  },
  {
    name: "Continue",
    note: "Use an OpenAI chat/edit model entry pointing at /v1; configure autocomplete and embeddings separately.",
    status: "recipe",
    tone: "muted" as const,
  },
  {
    name: "Aider",
    note: "Set OPENAI_API_BASE to /v1 and select openai/auto for plain chat completion.",
    status: "recipe",
    tone: "muted" as const,
  },
];

const INTEGRATIONS = [
  {
    name: "VS Code extension",
    status: "source + VSIX",
    tone: "ok" as const,
    note: "Loopback-only panel and commands for status, decisions, plans, pins, mode, start/stop, and sign-in. Host UI run is not verified in this build.",
    guide: "docs/guides/vscode.md",
    command: "cd extensions/vscode && npm install && npm test && npm run package",
  },
  {
    name: "Desktop shell",
    status: "source",
    tone: "warn" as const,
    note: "Tauri shell manages the local gateway with tray, notifications, and deep links. Native build needs GTK/WebKit and is not verified in this build.",
    guide: "docs/guides/desktop.md",
    command: "cd desktop && npm install && npm run dev",
  },
];

const PLANNED_SURFACES = [
  { name: "MCP servers", note: "Local registry and trust controls are designed but not enabled in this build." },
  { name: "Skills", note: "Project-scoped skill discovery is not enabled in this build." },
  { name: "Hooks", note: "Pre- and post-run hooks need the extension runtime." },
  { name: "Plugins", note: "Plugin execution is disabled in this build." },
];

const SAFETY_RULES =
  "Use only official APIs. Never bypass provider limits. Keep keys in the local secret store. Treat uploaded content as untrusted.";

export function ExtensionsPage() {
  const { notify } = useToast();
  const [copied, setCopied] = useState<string | null>(null);
  const version = useQuery({ queryKey: queryKeys.version, queryFn: () => api.version() });
  const baseUrl = `${window.location.origin}/v1`;
  const snippet = JSON.stringify(
    {
      baseURL: baseUrl,
      apiKey: "local",
      model: "auto",
    },
    null,
    2,
  );

  const copy = async (label: string, value: string) => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(label);
      notify(`${label} copied to the clipboard.`, { tone: "ok" });
    } catch {
      notify(`Could not copy ${label.toLowerCase()}.`, { tone: "danger" });
    }
  };

  return (
    <div>
      <PageHeader
        title="Extensions"
        description="Connect OpenAI-compatible coding agents to Ops, copy a ready connection snippet, and see which integration surfaces ship today."
      />

      <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        <Stat label="Base URL" value={`${window.location.origin}/v1`} hint="local gateway" />
        <Stat
          label="Version"
          value={version.data?.version ?? (version.isError ? "unavailable" : "loading…")}
          hint="GET /v1/ops/version"
        />
        <Stat label="Model" value="auto" hint="router selects per request" />
        <Stat label="API key" value="local" hint="any non-empty local string" />
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card
          title="Connection details"
          description="Use the same local endpoint from any OpenAI-compatible client."
          actions={
            <Button size="sm" onClick={() => void copy("Connection JSON", snippet)}>
              {copied === "Connection JSON" ? "Copied" : "Copy JSON"}
            </Button>
          }
        >
          <dl className="mb-3 grid gap-2 text-sm sm:grid-cols-2">
            <div>
              <dt className="text-xs text-ops-muted">Base URL</dt>
              <dd className="font-mono break-all">{baseUrl}</dd>
            </div>
            <div>
              <dt className="text-xs text-ops-muted">Model</dt>
              <dd className="font-mono">auto</dd>
            </div>
            <div>
              <dt className="text-xs text-ops-muted">API key</dt>
              <dd className="font-mono">local</dd>
            </div>
            <div>
              <dt className="text-xs text-ops-muted">Alternate private model</dt>
              <dd className="font-mono">ops/private</dd>
            </div>
          </dl>
          <pre tabIndex={0} className="overflow-auto rounded-ops border border-ops-border bg-ops-bg p-3 font-mono text-[11px]">
            {snippet}
          </pre>
        </Card>

        <Card
          title="Agent clients"
          description="OpenAI-compatible clients that can target this gateway with the connection settings on the left."
          actions={<Badge tone="ok">supported</Badge>}
        >
          <ul className="space-y-2">
            {AGENT_CLIENTS.map((client) => (
              <li
                key={client.name}
                className="flex flex-wrap items-start justify-between gap-2 rounded-ops border border-ops-border bg-ops-alt p-3"
              >
                <div className="min-w-0">
                  <p className="text-sm font-medium">{client.name}</p>
                  <p className="text-xs text-ops-muted">{client.note}</p>
                </div>
                <Badge tone={client.tone}>{client.status}</Badge>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <Card
        title="Bundled integrations"
        description="First-party surfaces included in this repository."
        className="mt-4"
      >
        <div className="grid gap-3 lg:grid-cols-2">
          {INTEGRATIONS.map((integration) => (
            <article
              key={integration.name}
              className="rounded-ops border border-ops-border bg-ops-alt p-3"
            >
              <div className="flex flex-wrap items-start justify-between gap-2">
                <h3 className="text-sm font-semibold">{integration.name}</h3>
                <Badge tone={integration.tone}>{integration.status}</Badge>
              </div>
              <p className="mt-1 text-xs text-ops-muted">{integration.note}</p>
              <pre tabIndex={0} className="mt-2 overflow-auto rounded-ops border border-ops-border bg-ops-bg p-2 font-mono text-[11px]">
                {integration.command}
              </pre>
              <p className="mt-1 font-mono text-[11px] text-ops-muted">
                Guide: {integration.guide}
              </p>
            </article>
          ))}
        </div>
      </Card>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card
          title="Project rules"
          description="Ops follows the repository AGENTS.md contract."
          actions={
            <Button size="sm" onClick={() => void copy("Safety rules", SAFETY_RULES)}>
              {copied === "Safety rules" ? "Copied" : "Copy safety rules"}
            </Button>
          }
        >
          <ul className="list-disc space-y-1 pl-5 text-sm text-ops-muted">
            <li>Run tests before and after implementation.</li>
            <li>Shell execution only through the verifier allow-list.</li>
            <li>Provider network calls stay in provider and catalog modules.</li>
            <li>Keys are never logged or written to the repository.</li>
          </ul>
        </Card>

        <Card
          title="Extension surface"
          description="Capabilities reserved for a later release; nothing is simulated."
          actions={<Badge tone="warn">planned</Badge>}
        >
          <ul className="space-y-2">
            {PLANNED_SURFACES.map((surface) => (
              <li
                key={surface.name}
                className="flex flex-wrap items-start justify-between gap-2 rounded-ops border border-ops-border bg-ops-alt p-3"
              >
                <div className="min-w-0">
                  <p className="text-sm font-medium">{surface.name}</p>
                  <p className="text-xs text-ops-muted">{surface.note}</p>
                </div>
                <Badge tone="warn">planned</Badge>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <Callout tone="warn" title="No hidden execution">
        This build exposes the gateway, Studio, CLI, desktop shell, VS Code extension, and docs.
        MCP, skills, hooks, and plugins stay planned until their runtime exists. The terminal is
        allow-listed and bounded, not an OS sandbox.
      </Callout>
    </div>
  );
}
