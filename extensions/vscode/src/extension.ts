import * as vscode from "vscode";

import {
  DecisionPayload,
  ForecastRow,
  GatewayClient,
  GatewayError,
  OpsStatus,
  Plan,
} from "./gateway";
import { PanelMessage, PlanViewProvider } from "./panel";

const MODES = [
  ["free_only", "Free models only"],
  ["ask_before_paid", "Ask before paid calls"],
  ["paid_allowed", "Allow paid calls within cap"],
] as const;

const DEADLINES = ["30m", "1h", "2h", "4h", "1d"];

let controller: OpsController | null = null;

export function activate(context: vscode.ExtensionContext): void {
  controller = new OpsController(context);
  context.subscriptions.push(controller);
}

export function deactivate(): void {
  controller?.dispose();
  controller = null;
}

class OpsController implements vscode.Disposable {
  private readonly client: GatewayClient;
  private readonly panel: PlanViewProvider;
  private readonly statusBar: vscode.StatusBarItem;
  private readonly disposables: vscode.Disposable[] = [];
  private timer: NodeJS.Timeout | null = null;
  private eventAbort: AbortController | null = null;
  private disposed = false;
  private refreshing = false;
  private refreshQueued = false;
  private lastRefresh = 0;
  private live = false;
  private signedInAs: string | null = null;
  private profile = "unknown";

  constructor(private readonly context: vscode.ExtensionContext) {
    this.client = new GatewayClient(
      () => vscode.workspace.getConfiguration("ops").get<string>("gatewayUrl", "http://127.0.0.1:8787"),
      context.secrets
    );
    this.panel = new PlanViewProvider(context.extensionUri, (message) => {
      void this.handlePanelMessage(message);
    });
    this.statusBar = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Left, 100);
    this.statusBar.command = "ops.refresh";
    this.statusBar.text = "$(pulse) Ops starting";
    this.statusBar.show();
    this.disposables.push(this.statusBar);

    const view = vscode.window.registerWebviewViewProvider(PlanViewProvider.viewId, this.panel, {
      webviewOptions: { retainContextWhenHidden: true },
    });
    this.disposables.push(
      view,
      vscode.commands.registerCommand("ops.refresh", () => this.refresh({ notify: true })),
      vscode.commands.registerCommand("ops.showDecisions", () => this.showDecisions()),
      vscode.commands.registerCommand("ops.planTask", () => this.planTask()),
      vscode.commands.registerCommand("ops.pinModel", () => this.pinModel()),
      vscode.commands.registerCommand("ops.switchMode", () => this.switchMode()),
      vscode.commands.registerCommand("ops.openStudio", () => this.openStudio()),
      vscode.commands.registerCommand("ops.startGateway", () => this.runCli("start")),
      vscode.commands.registerCommand("ops.stopGateway", () => this.runCli("stop")),
      vscode.commands.registerCommand("ops.doctor", () => this.runCli("doctor")),
      vscode.commands.registerCommand("ops.signIn", () => this.toggleSignIn()),
      vscode.commands.registerCommand("ops.showStatus", () => this.showStatus()),
      vscode.workspace.onDidChangeConfiguration((event) => {
        if (event.affectsConfiguration("ops")) {
          this.schedule();
          void this.refresh();
        }
      }),
      vscode.workspace.onDidChangeWorkspaceFolders(() => {
        void this.detectProfile();
      })
    );

    void this.start();
  }

  dispose(): void {
    this.disposed = true;
    this.stopTimers();
    this.eventAbort?.abort();
    for (const disposable of this.disposables) disposable.dispose();
  }

  private async start(): Promise<void> {
    await this.detectProfile();
    const session = await this.client.restoreSession();
    this.signedInAs = session?.user?.email ?? (await this.client.email());
    this.panel.setContext(this.profile, this.signedInAs, false);
    await this.refresh();
    this.schedule();
    this.startEvents();
  }

  private schedule(): void {
    this.stopTimers();
    if (this.disposed) return;
    const seconds = Math.max(
      3,
      vscode.workspace.getConfiguration("ops").get<number>("refreshIntervalSeconds", 8)
    );
    this.timer = setInterval(() => void this.refresh(), seconds * 1000);
  }

  private stopTimers(): void {
    if (this.timer) clearInterval(this.timer);
    this.timer = null;
  }

  private async refresh(options: { notify?: boolean } = {}): Promise<void> {
    if (this.disposed) return;
    if (this.refreshing) {
      this.refreshQueued = true;
      return;
    }
    this.refreshing = true;
    this.lastRefresh = Date.now();
    try {
      const status = await this.client.status();
      const [decisions, forecast] = await Promise.all([
        this.client.decisions(10).catch(() => ({ count: 0, decisions: [] }) as DecisionPayload),
        this.client.forecast().catch(() => [] as ForecastRow[]),
      ]);
      this.panel.setStatus(status, decisions, forecast);
      this.panel.setContext(this.profile, this.signedInAs, this.live);
      this.renderStatus(status, decisions, forecast);
      if (options.notify) vscode.window.setStatusBarMessage("Ops status refreshed.", 2000);
    } catch (error) {
      const gateway = asGatewayError(error);
      this.panel.setError(formatError(gateway));
      this.statusBar.text = "$(warning) Ops offline";
      this.statusBar.tooltip = new vscode.MarkdownString(formatError(gateway));
      this.statusBar.backgroundColor = new vscode.ThemeColor("statusBarItem.warningBackground");
      if (options.notify) {
        const action = await vscode.window.showErrorMessage(
          formatError(gateway),
          "Start gateway",
          "Doctor"
        );
        if (action === "Start gateway") this.runCli("start");
        if (action === "Doctor") this.runCli("doctor");
      }
    } finally {
      this.refreshing = false;
      if (this.refreshQueued) {
        this.refreshQueued = false;
        setTimeout(() => void this.refresh(), 500);
      }
    }
  }

  private renderStatus(status: OpsStatus, decisions: DecisionPayload, forecast: ForecastRow[]): void {
    const total = status.quota.length;
    const available = status.quota.filter((row) => row.available).length;
    const model =
      status.pinned_model ??
      decisions.decisions[0]?.selected?.model ??
      "auto";
    const mode = status.mode ?? status.gate?.mode ?? "unknown";
    const eta = earliestEta(forecast);
    const parts = [model, `${available}/${total || "?"} avail`];
    if (eta !== null) parts.push(`ETA ${formatDuration(eta - Date.now() / 1000)}`);
    this.statusBar.text = `$(pulse) ${parts.join(" · ")}`;
    this.statusBar.backgroundColor = undefined;
    const tooltip = new vscode.MarkdownString();
    tooltip.appendText(`Gateway ${status.version} · ${mode}`);
    tooltip.appendText(`\nSession ${status.paused ? "paused" : "active"}`);
    tooltip.appendText(`\nModels ${available}/${total} available`);
    if (eta !== null) tooltip.appendText(`\nFirst exhaustion ETA ${formatClock(eta)} (estimate)`);
    tooltip.appendText(`\nWorkspace profile ${this.profile}`);
    tooltip.appendText(`\nSigned in ${this.signedInAs ?? "no"}`);
    for (const row of status.quota.filter((item) => !item.available).slice(0, 3)) {
      tooltip.appendText(`\nBlocked ${row.provider}/${row.model}: ${row.reason ?? "limit"}`);
    }
    if (decisions.decisions[0]?.reason) {
      tooltip.appendText(`\nLast decision: ${decisions.decisions[0].reason}`);
    }
    tooltip.appendText("\n\nClick for details. Estimates are not promises.");
    this.statusBar.tooltip = tooltip;
  }

  private async showDecisions(): Promise<void> {
    try {
      const payload = await this.client.decisions(25);
      if (payload.decisions.length === 0) {
        vscode.window.showInformationMessage("Ops has not recorded any decisions yet.");
        return;
      }
      const items = payload.decisions.map((row) => ({
        label: row.selected
          ? `${row.selected.provider ?? "?"}/${row.selected.model ?? "?"}`
          : row.requested_model ?? "decision",
        description: row.reason ?? "",
        detail: `request ${row.request_id ?? "unknown"} · session ${row.session_id ?? "unknown"}${
          row.switches?.length ? ` · ${row.switches.length} switches` : ""
        }`,
      }));
      const picked = await vscode.window.showQuickPick(items, {
        title: "Ops decisions",
        placeHolder: "Recent routing decisions (no prompt text is stored)",
        matchOnDescription: true,
      });
      if (picked) {
        vscode.window.showInformationMessage(picked.detail, { modal: true });
      }
    } catch (error) {
      await this.report(error);
    }
  }

  private async planTask(): Promise<void> {
    const task = await vscode.window.showInputBox({
      title: "Plan a task with a deadline",
      prompt: "What are you trying to finish?",
      placeHolder: "Fix the failing retry tests and verify them",
      ignoreFocusOut: true,
      validateInput: (value) => (value.trim() ? undefined : "Describe the task first."),
    });
    if (!task) return;
    const deadline = await this.pickDeadline();
    if (!deadline) return;
    const taskType = await vscode.window.showQuickPick(
      ["auto", "test_fix", "feature", "debug", "refactor", "docs", "generic"],
      { title: "Task type", placeHolder: "Used for the token and time estimate" }
    );
    if (!taskType) return;
    try {
      const plan = await this.client.plan(task.trim(), deadline, taskType === "auto" ? undefined : taskType);
      this.panel.setPlan(plan);
      await vscode.commands.executeCommand("ops.planView.focus");
      const label = plan.feasible ? "on time" : "at risk";
      vscode.window.setStatusBarMessage(`Ops plan: ${label}. ${plan.summary}`, 5000);
    } catch (error) {
      await this.report(error);
    }
  }

  private async pickDeadline(): Promise<string | undefined> {
    const picked = await vscode.window.showQuickPick(
      [...DEADLINES, "Custom…"],
      { title: "Deadline", placeHolder: "How much time is left?" }
    );
    if (!picked) return undefined;
    if (picked !== "Custom…") return picked;
    return vscode.window.showInputBox({
      title: "Custom deadline",
      prompt: "Use 45m, 2h, 1d, HH:MM, or an ISO-8601 timestamp",
      ignoreFocusOut: true,
      validateInput: (value) => (value.trim() ? undefined : "Enter a deadline."),
    });
  }

  private async pinModel(): Promise<void> {
    try {
      const models = await this.client.models();
      if (models.length === 0) {
        vscode.window.showWarningMessage("No provider models are available to pin.");
        return;
      }
      const picked = await vscode.window.showQuickPick(
        ["$(circle-slash) Unpin", ...models],
        { title: "Pin a model", placeHolder: "Pin overrides routing for the studio-live session" }
      );
      if (!picked) return;
      if (picked.includes("Unpin")) {
        await this.client.studioAction("unpin");
        vscode.window.showInformationMessage("Ops unpinned the session model.");
      } else {
        await this.client.studioAction("pin", picked);
        vscode.window.showInformationMessage(`Ops pinned ${picked}.`);
      }
      await this.refresh();
    } catch (error) {
      await this.report(error);
    }
  }

  private async switchMode(): Promise<void> {
    const current = await this.client
      .status()
      .then((status) => status.mode ?? status.gate?.mode)
      .catch(() => undefined);
    const picked = await vscode.window.showQuickPick(
      MODES.map(([value, label]) => ({
        label,
        description: value === current ? "current" : "",
        value,
      })),
      { title: "Ops mode", placeHolder: "Paid modes still respect the local cap" }
    );
    if (!picked) return;
    if (picked.value !== "free_only") {
      const confirm = await vscode.window.showWarningMessage(
        `Switch to ${picked.label}? Paid calls still need the local daily cap and consent.`,
        { modal: true },
        "Switch"
      );
      if (confirm !== "Switch") return;
    }
    try {
      await this.client.setMode(picked.value);
      vscode.window.showInformationMessage(`Ops mode: ${picked.label}.`);
      await this.refresh();
    } catch (error) {
      await this.report(error);
    }
  }

  private async toggleSignIn(): Promise<void> {
    if (this.signedInAs) {
      await this.client.signOut();
      this.signedInAs = null;
      this.stopEvents();
      this.panel.setContext(this.profile, null, false);
      vscode.window.showInformationMessage("Ops signed out of the local account.");
      return;
    }
    const email = await vscode.window.showInputBox({
      title: "Sign in to Ops Studio",
      prompt: "Local account only. Provider keys stay in the OS keyring.",
      value: (await this.client.email()) ?? "admin@localhost",
      ignoreFocusOut: true,
      validateInput: (value) => (value.includes("@") ? undefined : "Enter an email address."),
    });
    if (!email) return;
    const password = await vscode.window.showInputBox({
      title: "Password",
      prompt: "The extension stores only the local session token, never provider keys.",
      password: true,
      ignoreFocusOut: true,
    });
    if (!password) return;
    try {
      const session = await this.client.signIn(email, password);
      this.signedInAs = session.user?.email ?? email;
      this.panel.setContext(this.profile, this.signedInAs, this.live);
      vscode.window.showInformationMessage(`Signed in as ${this.signedInAs}.`);
      this.startEvents();
      await this.refresh();
    } catch (error) {
      await this.report(error);
    }
  }

  private async showStatus(): Promise<void> {
    try {
      const status = await this.client.status();
      const details = [
        `Gateway ${status.version} at ${this.client.url}`,
        `Mode: ${status.mode ?? status.gate?.mode ?? "unknown"}`,
        `Session: ${status.paused ? "paused" : "active"}`,
        `Models: ${status.quota.filter((row) => row.available).length}/${status.quota.length} available`,
        `Workspace profile: ${this.profile}`,
      ].join("\n");
      await vscode.window.showInformationMessage(details, { modal: true });
    } catch (error) {
      await this.report(error);
    }
  }

  private openStudio(): void {
    const url = `${this.client.url}/app/`;
    void vscode.env.openExternal(vscode.Uri.parse(url));
  }

  private runCli(command: string): void {
    const configured = vscode.workspace.getConfiguration("ops").get<string>("cliPath", "ops");
    const cli = shellQuote(configured.trim() || "ops");
    const terminal =
      vscode.window.terminals.find((item) => item.name === "Ops") ??
      vscode.window.createTerminal({ name: "Ops" });
    terminal.show();
    terminal.sendText(`${cli} ${command}`);
    setTimeout(() => void this.refresh(), 2500);
  }

  private async handlePanelMessage(message: PanelMessage): Promise<void> {
    switch (message.type) {
      case "refresh":
        await this.refresh({ notify: true });
        break;
      case "plan":
        await this.planTask();
        break;
      case "studio":
        this.openStudio();
        break;
      case "decisions":
        await this.showDecisions();
        break;
      case "pin":
        await this.pinModel();
        break;
      case "mode":
        await this.switchMode();
        break;
      case "signin":
        await this.toggleSignIn();
        break;
    }
  }

  private async detectProfile(): Promise<void> {
    const root = vscode.workspace.workspaceFolders?.[0];
    if (!root) {
      this.profile = "no workspace";
      return;
    }
    const candidates: Array<[string, string]> = [
      ["pyproject.toml", "python"],
      ["requirements.txt", "python"],
      ["package.json", "node"],
      ["Cargo.toml", "rust"],
      ["go.mod", "go"],
      ["pom.xml", "java"],
      ["build.gradle", "java"],
    ];
    const found: string[] = [];
    for (const [file, label] of candidates) {
      try {
        await vscode.workspace.fs.stat(vscode.Uri.joinPath(root.uri, file));
        if (!found.includes(label)) found.push(label);
      } catch {
        continue;
      }
    }
    this.profile = found.length > 0 ? found.join(", ") : root.name;
    this.panel.setContext(this.profile, this.signedInAs, this.live);
  }

  private startEvents(): void {
    this.stopEvents();
    if (this.disposed) return;
    const abort = new AbortController();
    this.eventAbort = abort;
    void (async () => {
      let failures = 0;
      while (!this.disposed && !abort.signal.aborted) {
        try {
          for await (const _event of this.client.events(abort.signal)) {
            failures = 0;
            if (!this.live) {
              this.live = true;
              this.panel.setContext(this.profile, this.signedInAs, true);
            }
            if (Date.now() - this.lastRefresh > 2500) void this.refresh();
          }
        } catch (error) {
          this.live = false;
          this.panel.setContext(this.profile, this.signedInAs, false);
          if (error instanceof GatewayError && error.status === 401) return;
          if (abort.signal.aborted) return;
          failures += 1;
          await sleep(Math.min(30000, 2000 * failures));
        }
      }
    })();
  }

  private stopEvents(): void {
    this.eventAbort?.abort();
    this.eventAbort = null;
    this.live = false;
  }

  private async report(error: unknown): Promise<void> {
    const gateway = asGatewayError(error);
    if (gateway instanceof GatewayError && gateway.status === 401) {
      const action = await vscode.window.showErrorMessage(formatError(gateway), "Sign in");
      if (action === "Sign in") await this.toggleSignIn();
      return;
    }
    vscode.window.showErrorMessage(formatError(gateway));
  }
}

function asGatewayError(error: unknown): Error {
  return error instanceof Error ? error : new Error(String(error));
}

function formatError(error: Error): string {
  if (error instanceof GatewayError && error.hint) {
    return `${error.message} ${error.hint}`;
  }
  return error.message;
}

function earliestEta(forecast: ForecastRow[]): number | null {
  let result: number | null = null;
  for (const row of forecast) {
    const eta = row.eta_p50 ?? row.exhausts_at;
    if (typeof eta === "number" && (result === null || eta < result)) result = eta;
  }
  return result;
}

function formatDuration(seconds: number): string {
  const total = Math.max(0, Math.round(seconds));
  if (total < 60) return `${total}s`;
  if (total < 3600) return `${Math.round(total / 60)}m`;
  if (total < 86400) return `${(total / 3600).toFixed(1)}h`;
  return `${(total / 86400).toFixed(1)}d`;
}

function formatClock(epoch: number): string {
  return new Date(epoch * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function shellQuote(value: string): string {
  if (/^[A-Za-z0-9_@%+=:,./-]+$/.test(value)) return value;
  return `'${value.replace(/'/g, `'\\''`)}'`;
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}
