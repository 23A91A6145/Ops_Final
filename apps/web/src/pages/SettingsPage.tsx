import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { StudioSettings } from "@ops/contracts";
import { ACCENTS, ACCENT_ORDER, THEME_META, THEME_ORDER } from "@ops/shared";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  Badge,
  Button,
  Callout,
  Card,
  Checkbox,
  Kbd,
  PageHeader,
  Select,
  Spinner,
  TextArea,
  TextInput,
} from "../components/ui";
import { api, ensureCsrf, queryKeys, hasWorkspaceAccess} from "../lib/api";
import { SHORTCUT_LABEL } from "../lib/navigation";
import { useTheme } from "../lib/theme-context";
import { useToast } from "../lib/toast-context";

type ExportSummary = {
  projects: number;
  tasks: number;
  memory: number;
  workflows: number;
};

function downloadJson(filename: string, value: unknown): boolean {
  if (
    typeof document === "undefined" ||
    typeof URL === "undefined" ||
    typeof URL.createObjectURL !== "function"
  ) {
    return false;
  }
  const blob = new Blob([JSON.stringify(value, null, 2)], {
    type: "application/json",
  });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  if (typeof URL.revokeObjectURL === "function") {
    URL.revokeObjectURL(url);
  }
  return true;
}

function initialServerMode(payload: StudioSettings): string {
  const stored = payload.settings.mode;
  return typeof stored === "string" ? stored : payload.mode;
}

function initialDailyCap(payload: StudioSettings): string {
  const cap = payload.settings.daily_cap_usd;
  return typeof cap === "number" ? String(cap) : "";
}

function initialPatterns(payload: StudioSettings): string {
  const value = payload.settings.private_patterns;
  return Array.isArray(value)
    ? value.filter((item) => typeof item === "string").join("\n")
    : "";
}

function ServerSettingsForm({ payload }: { payload: StudioSettings }) {
  const { notify } = useToast();
  const client = useQueryClient();
  const [mode, setMode] = useState(() => initialServerMode(payload));
  const [dailyCap, setDailyCap] = useState(() => initialDailyCap(payload));
  const [patterns, setPatterns] = useState(() => initialPatterns(payload));
  const [telemetry, setTelemetry] = useState(
    () => payload.settings.telemetry_opt_in === true,
  );

  const saveSettings = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      const patch: Record<string, unknown> = {
        mode,
        private_patterns: patterns
          .split(/[\n,]+/)
          .map((item) => item.trim())
          .filter(Boolean),
        telemetry_opt_in: telemetry,
      };
      if (dailyCap.trim() !== "") {
        const cap = Number(dailyCap);
        if (!Number.isFinite(cap) || cap < 0) {
          throw new Error("Daily paid cap must be zero or greater.");
        }
        patch.daily_cap_usd = cap;
      }
      return api.updateSettings(patch);
    },
    onSuccess: (data) => {
      client.setQueryData(queryKeys.settings, data);
      notify("Server settings saved.", { tone: "ok" });
    },
    onError: (error: unknown) => {
      notify(error instanceof Error ? error.message : "Could not save server settings.", {
        tone: "danger",
      });
    },
  });

  const submitServerSettings = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    saveSettings.mutate();
  };

  return (
    <>
      <form className="space-y-3" onSubmit={submitServerSettings}>
        <div className="grid gap-3 md:grid-cols-2">
          <Select
            label="Gate mode"
            value={mode}
            onChange={(event) => setMode(event.target.value)}
            disabled={saveSettings.isPending}
          >
            <option value="free_only">Free only — local/free models</option>
            <option value="ask_before_paid">Ask before paid — approval gate</option>
            <option value="paid_allowed">Paid allowed — within daily cap</option>
          </Select>
          <TextInput
            label="Daily paid cap (USD)"
            type="number"
            min={0}
            step="0.01"
            placeholder="leave blank to keep current"
            hint="Use 0 to block paid spend; values above 0 require paid mode/consent."
            value={dailyCap}
            onChange={(event) => setDailyCap(event.target.value)}
            disabled={saveSettings.isPending}
          />
        </div>
        <TextArea
          label="Private patterns"
          hint="One pattern per line or comma-separated. Matching prompts stay local."
          value={patterns}
          onChange={(event) => setPatterns(event.target.value)}
          disabled={saveSettings.isPending}
        />
        <div className="py-1">
          <Checkbox
            label="Opt in to redacted telemetry/analytics export previews"
            checked={telemetry}
            onChange={(event) => setTelemetry(event.target.checked)}
            disabled={saveSettings.isPending}
          />
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" variant="primary" disabled={saveSettings.isPending}>
            {saveSettings.isPending ? "Saving…" : "Save server settings"}
          </Button>
          <span className="text-xs text-ops-muted">
            {payload.providers.length} provider
            {payload.providers.length === 1 ? "" : "s"} configured
          </span>
        </div>
      </form>
    </>
  );
}

export function SettingsPage() {
  const { notify } = useToast();
  const {
    theme,
    accent,
    density,
    motion,
    setTheme,
    setAccent,
    setDensity,
    setMotion,
    resetAppearance,
  } = useTheme();

  const auth = useQuery({
    queryKey: queryKeys.auth,
    queryFn: () => api.authStatus(),
  });
  const signedIn = hasWorkspaceAccess(auth.data);
  const serverSettings = useQuery({
    queryKey: queryKeys.settings,
    queryFn: () => api.settings(),
    enabled: signedIn,
  });

  const [exportSummary, setExportSummary] = useState<ExportSummary | null>(null);

  const exportAccount = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api.exportAccount();
    },
    onSuccess: (data) => {
      const filename = `ops-account-export-${data.generated_at.slice(0, 10)}.json`;
      const downloaded = downloadJson(filename, data);
      setExportSummary({
        projects: data.projects.length,
        tasks: data.tasks.length,
        memory: data.memory_entries.length,
        workflows: data.workflows.length,
      });
      notify(
        downloaded ? `Account export downloaded as ${filename}.` : "Account export is ready.",
        { tone: "ok" },
      );
    },
    onError: (error: unknown) => {
      notify(error instanceof Error ? error.message : "Could not export account data.", {
        tone: "danger",
      });
    },
  });

  return (
    <div>
      <PageHeader
        title="Settings"
        description="Client appearance, server-side privacy/cost controls, and account data export."
        actions={
          <Button size="sm" onClick={resetAppearance}>
            Reset appearance
          </Button>
        }
      />

      <div className="grid gap-4 lg:grid-cols-3">
        <Card
          title="Theme"
          description="Obsidian is the default and persists locally."
          className="lg:col-span-2"
        >
          <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
            {THEME_ORDER.map((name) => {
              const meta = THEME_META[name];
              const active = name === theme;
              return (
                <button
                  key={name}
                  type="button"
                  onClick={() => setTheme(name)}
                  aria-pressed={active}
                  className={`rounded-ops border p-3 text-left ${
                    active ? "border-ops-accent" : "border-ops-border hover:border-ops-accent/60"
                  }`}
                >
                  <span className="flex items-center justify-between gap-2">
                    <span className="font-medium">{meta.label}</span>
                    {active ? <Badge tone="accent">active</Badge> : <Badge>{meta.mode}</Badge>}
                  </span>
                  <span className="mt-1 block text-xs text-ops-muted">
                    {meta.mode} ·{" "}
                    {meta.highContrast ? "high contrast" : "standard contrast"}
                  </span>
                </button>
              );
            })}
          </div>
        </Card>

        <Card title="Accent" description="Overrides the theme accent.">
          <div className="grid grid-cols-5 gap-2">
            {ACCENT_ORDER.map((name) => {
              const meta = ACCENTS[name];
              const active = name === accent;
              return (
                <button
                  key={name}
                  type="button"
                  onClick={() => setAccent(name)}
                  aria-pressed={active}
                  aria-label={`Accent ${meta.label}`}
                  title={meta.label}
                  className={`grid h-10 place-items-center rounded-ops border ${
                    active ? "border-ops-text" : "border-ops-border"
                  }`}
                  style={{ background: meta.color, color: meta.text }}
                >
                  {active ? "✓" : ""}
                </button>
              );
            })}
          </div>
          <p className="mt-2 text-xs text-ops-muted">Current: {ACCENTS[accent].label}</p>
        </Card>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card title="Density">
          <div className="flex flex-wrap gap-2">
            <Button
              variant={density === "comfortable" ? "primary" : "secondary"}
              size="sm"
              aria-pressed={density === "comfortable"}
              onClick={() => setDensity("comfortable")}
            >
              Comfortable
            </Button>
            <Button
              variant={density === "compact" ? "primary" : "secondary"}
              size="sm"
              aria-pressed={density === "compact"}
              onClick={() => setDensity("compact")}
            >
              Compact
            </Button>
          </div>
          <p className="mt-2 text-xs text-ops-muted">
            Compact reduces card and navigation padding without hiding content.
          </p>
        </Card>

        <Card title="Motion">
          <div className="flex flex-wrap gap-2">
            <Button
              variant={motion === "system" ? "primary" : "secondary"}
              size="sm"
              aria-pressed={motion === "system"}
              onClick={() => setMotion("system")}
            >
              Follow system
            </Button>
            <Button
              variant={motion === "reduced" ? "primary" : "secondary"}
              size="sm"
              aria-pressed={motion === "reduced"}
              onClick={() => setMotion("reduced")}
            >
              Reduced motion
            </Button>
          </div>
          <p className="mt-2 text-xs text-ops-muted">
            Reduced motion disables transitions and animations regardless of OS settings.
          </p>
        </Card>
      </div>

      <Card
        title="Server settings"
        description="Cost gate mode, daily paid cap, private patterns, and telemetry opt-in are stored server-side."
        className="mt-4"
        actions={
          serverSettings.data ? (
            <Badge tone="accent">mode: {serverSettings.data.mode}</Badge>
          ) : null
        }
      >
        {!auth.isLoading && !signedIn ? (
          <Callout tone="warn" title="Sign in required">
            <p>
              <Link className="underline" to="/onboarding">
                Sign in or create the owner account
              </Link>{" "}
              to manage server-side settings.
            </p>
          </Callout>
        ) : serverSettings.isLoading ? (
          <Spinner label="Loading server settings…" />
        ) : serverSettings.isError ? (
          <Callout tone="danger" title="Could not load server settings">
            {serverSettings.error instanceof Error
              ? serverSettings.error.message
              : "Unknown error"}
          </Callout>
        ) : serverSettings.data ? (
          <ServerSettingsForm payload={serverSettings.data} />
        ) : null}
        <p className="mt-3 text-xs text-ops-muted">
          Provider keys and free-tier defaults live on{" "}
          <Link className="underline hover:text-ops-text" to="/models">
            Models
          </Link>
          . Nothing sensitive is stored in this browser.
        </p>
      </Card>

      <Card
        title="Account data export"
        description="Download a JSON copy of your account preferences plus workspace-scoped projects, tasks, workflows, and your memory entries."
        className="mt-4"
      >
        {!auth.isLoading && !signedIn ? (
          <Callout tone="warn" title="Sign in required">
            <p>
              <Link className="underline" to="/onboarding">
                Sign in
              </Link>{" "}
              to export account data.
            </p>
          </Callout>
        ) : (
          <>
            <div className="flex flex-wrap items-center gap-3">
              <Button
                variant="secondary"
                onClick={() => exportAccount.mutate()}
                disabled={!signedIn || exportAccount.isPending}
              >
                {exportAccount.isPending ? "Building export…" : "Export account data"}
              </Button>
              {exportSummary ? (
                <span className="text-xs text-ops-muted" data-testid="export-summary">
                  {exportSummary.projects} projects · {exportSummary.tasks} tasks ·{" "}
                  {exportSummary.memory} memory entries · {exportSummary.workflows} workflows
                </span>
              ) : null}
            </div>
            <p className="mt-2 text-xs text-ops-muted">
              The export contains no password hashes, session/reset tokens, or provider API
              keys, and never includes other members or workspaces.
            </p>
          </>
        )}
      </Card>

      <Card title="Component preview" className="mt-4">
        <div className="flex flex-wrap items-center gap-3">
          <Button variant="primary">Primary</Button>
          <Button variant="secondary">Secondary</Button>
          <Button variant="ghost">Ghost</Button>
          <Button variant="danger">Danger</Button>
          <Badge tone="ok">ok</Badge>
          <Badge tone="warn">warn</Badge>
          <Badge tone="danger">danger</Badge>
          <Kbd>{SHORTCUT_LABEL}</Kbd>
        </div>
      </Card>
    </div>
  );
}
