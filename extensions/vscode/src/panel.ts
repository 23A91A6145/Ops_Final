import * as vscode from "vscode";

import type { DecisionPayload, ForecastRow, OpsStatus, Plan } from "./gateway";

export interface PanelSnapshot {
  status: OpsStatus | null;
  decisions: DecisionPayload | null;
  forecast: ForecastRow[];
  plan: Plan | null;
  error: string | null;
  profile: string;
  signedInAs: string | null;
  live: boolean;
}

export type PanelMessage =
  | { type: "refresh" }
  | { type: "plan" }
  | { type: "studio" }
  | { type: "decisions" }
  | { type: "pin" }
  | { type: "mode" }
  | { type: "signin" };

export class PlanViewProvider implements vscode.WebviewViewProvider {
  static readonly viewId = "ops.planView";

  private view: vscode.WebviewView | null = null;
  private snapshot: PanelSnapshot = {
    status: null,
    decisions: null,
    forecast: [],
    plan: null,
    error: null,
    profile: "unknown",
    signedInAs: null,
    live: false,
  };

  constructor(
    private readonly extensionUri: vscode.Uri,
    private readonly onMessage: (message: PanelMessage) => void
  ) {}

  resolveWebviewView(view: vscode.WebviewView): void {
    this.view = view;
    view.webview.options = {
      enableScripts: true,
      localResourceRoots: [this.extensionUri],
    };
    view.webview.html = html(view.webview);
    view.webview.onDidReceiveMessage((message: PanelMessage) => {
      if (message && typeof message.type === "string") this.onMessage(message);
    });
    this.push();
  }

  setStatus(status: OpsStatus, decisions: DecisionPayload, forecast: ForecastRow[]): void {
    this.snapshot = { ...this.snapshot, status, decisions, forecast, error: null };
    this.push();
  }

  setPlan(plan: Plan): void {
    this.snapshot = { ...this.snapshot, plan, error: null };
    this.push();
  }

  setContext(profile: string, signedInAs: string | null, live: boolean): void {
    this.snapshot = { ...this.snapshot, profile, signedInAs, live };
    this.push();
  }

  setError(message: string): void {
    this.snapshot = { ...this.snapshot, error: message, live: false };
    this.push();
  }

  private push(): void {
    void this.view?.webview.postMessage({ type: "snapshot", snapshot: this.snapshot });
  }
}

function html(webview: vscode.Webview): string {
  const nonce = randomNonce();
  const csp = [
    "default-src 'none'",
    `style-src ${webview.cspSource} 'unsafe-inline'`,
    `script-src 'nonce-${nonce}'`,
  ].join("; ");
  return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="${csp}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Ops</title>
<style>
  :root { color-scheme: light dark; }
  body { font-family: var(--vscode-font-family); font-size: var(--vscode-font-size); color: var(--vscode-foreground); padding: 12px; margin: 0; }
  h1 { font-size: 1.15em; margin: 0 0 2px; }
  h2 { font-size: .92em; text-transform: uppercase; letter-spacing: .06em; color: var(--vscode-descriptionForeground); margin: 18px 0 6px; }
  .muted { color: var(--vscode-descriptionForeground); }
  .row { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
  .spread { justify-content: space-between; }
  .badge { border: 1px solid var(--vscode-panel-border); border-radius: 999px; padding: 1px 8px; font-size: .82em; }
  .ok { color: var(--vscode-testing-iconPassed); }
  .bad { color: var(--vscode-testing-iconFailed); }
  .warn { color: var(--vscode-editorWarning-foreground); }
  button { background: var(--vscode-button-background); color: var(--vscode-button-foreground); border: 0; padding: 4px 10px; border-radius: 3px; cursor: pointer; }
  button:hover { background: var(--vscode-button-hoverBackground); }
  button.secondary { background: var(--vscode-button-secondaryBackground); color: var(--vscode-button-secondaryForeground); }
  button:disabled { opacity: .5; cursor: default; }
  .facts { display: grid; grid-template-columns: max-content 1fr; gap: 3px 12px; margin: 8px 0 0; }
  .facts dt { color: var(--vscode-descriptionForeground); }
  .facts dd { margin: 0; overflow-wrap: anywhere; }
  .card { border: 1px solid var(--vscode-panel-border); border-radius: 4px; padding: 8px; margin-bottom: 6px; }
  .quota { display: grid; gap: 4px; }
  .quota-row { display: flex; justify-content: space-between; gap: 10px; font-size: .9em; }
  .quota-row span:last-child { color: var(--vscode-descriptionForeground); text-align: right; }
  table { width: 100%; border-collapse: collapse; font-size: .86em; }
  th, td { text-align: left; padding: 3px 5px; border-bottom: 1px solid var(--vscode-panel-border); vertical-align: top; }
  th { color: var(--vscode-descriptionForeground); font-weight: 600; }
  .chip { display: inline-block; border-radius: 999px; padding: 0 6px; font-size: .82em; border: 1px solid var(--vscode-panel-border); }
  .paid { color: var(--vscode-editorWarning-foreground); }
  .risk-low { color: var(--vscode-testing-iconPassed); }
  .risk-medium { color: var(--vscode-editorWarning-foreground); }
  .risk-high { color: var(--vscode-testing-iconFailed); }
  .empty { color: var(--vscode-descriptionForeground); font-style: italic; }
  .notice { border-left: 3px solid var(--vscode-inputValidation-errorBorder); background: var(--vscode-inputValidation-errorBackground); padding: 6px 8px; margin: 8px 0; }
  .decision { border-bottom: 1px solid var(--vscode-panel-border); padding: 5px 0; font-size: .88em; }
  .decision:last-child { border-bottom: 0; }
  pre { white-space: pre-wrap; overflow-wrap: anywhere; }
</style>
</head>
<body>
  <div class="row spread">
    <div>
      <h1>Ops</h1>
      <div class="muted">Never stall at a free limit.</div>
    </div>
    <span id="live" class="badge">starting</span>
  </div>

  <div id="error" class="notice" hidden></div>

  <h2>Gateway</h2>
  <div id="gateway"></div>

  <h2>Quota</h2>
  <div id="quota" class="quota"></div>

  <h2>Plan</h2>
  <div class="row" style="margin-bottom:8px">
    <button id="plan">Plan task</button>
    <button id="refresh" class="secondary">Refresh</button>
    <button id="studio" class="secondary">Open Studio</button>
  </div>
  <div id="plan-body"></div>

  <h2>Decisions</h2>
  <div id="decisions"></div>
  <div class="row" style="margin-top:8px">
    <button id="pin" class="secondary">Pin model</button>
    <button id="mode" class="secondary">Switch mode</button>
    <button id="signin" class="secondary">Sign in</button>
  </div>

<script nonce="${nonce}">
  const vscode = acquireVsCodeApi();
  const $ = (id) => document.getElementById(id);
  let snapshot = null;

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function fmtEta(epoch) {
    if (!epoch) return "unknown";
    const seconds = Math.max(0, epoch - Date.now() / 1000);
    if (seconds < 60) return Math.round(seconds) + "s";
    if (seconds < 3600) return Math.round(seconds / 60) + "m";
    return (seconds / 3600).toFixed(1) + "h";
  }

  function gateway() {
    const root = $("gateway");
    root.replaceChildren();
    const state = snapshot.status;
    if (!state) {
      root.append(el("div", "empty", "Gateway offline."));
      return;
    }
    const facts = el("dl", "facts");
    const rows = [
      ["Version", state.version],
      ["Mode", state.mode || state.gate?.mode || "unknown"],
      ["Models", String(state.catalog_models)],
      ["Providers", state.providers.join(", ") || "none"],
      ["Session", snapshot.paused ? "paused" : "active"],
      ["Pinned", state.pinned_model || "none"],
      ["Workspace", snapshot.profile],
      ["Signed in", snapshot.signedInAs || "no"],
    ];
    for (const [key, value] of rows) {
      facts.append(el("dt", "", key), el("dd", "", value));
    }
    root.append(facts);
  }

  function quota() {
    const root = $("quota");
    root.replaceChildren();
    const rows = snapshot.status?.quota ?? [];
    if (rows.length === 0) {
      root.append(el("div", "empty", "No usage recorded yet."));
      return;
    }
    const forecast = snapshot.forecast ?? [];
    const eta = forecast.reduce((best, row) => {
      if (!row.eta_p50) return best;
      return best === null || row.eta_p50 < best ? row.eta_p50 : best;
    }, null);
    const head = el("div", "row spread");
    head.append(
      el("span", "", rows.filter((row) => row.available).length + " / " + rows.length + " available"),
      el("span", eta ? "warn" : "muted", eta ? "earliest ETA " + fmtEta(eta) : "no exhaustion forecast")
    );
    root.append(head);
    for (const row of rows.slice(0, 8)) {
      const line = el("div", "quota-row");
      line.append(
        el("span", "", row.provider + "/" + row.model),
        el("span", "", row.available ? row.daily_requests + " today" : (row.reason || "blocked"))
      );
      root.append(line);
    }
  }

  function plan() {
    const root = $("plan-body");
    root.replaceChildren();
    const data = snapshot.plan;
    if (!data) {
      root.append(el("div", "empty", "No plan yet. Use “Plan task” to estimate a deadline."));
      return;
    }
    const summary = el("div", "card");
    const top = el("div", "row spread");
    top.append(
      el("span", "", data.task),
      el("span", data.feasible ? "ok" : "bad", data.feasible ? "on time" : "at risk")
    );
    summary.append(top);
    const meta = el("div", "muted");
    meta.textContent =
      "ETA p50 " + fmtEta(data.eta_p50) + " · p90 " + fmtEta(data.eta_p90) +
      " · confidence " + data.confidence_label + " (" + data.confidence.toFixed(2) + ")" +
      (data.is_estimate ? " · estimate" : "");
    summary.append(meta);
    root.append(summary);

    const table = el("table");
    const head = el("tr");
    for (const label of ["Step", "Model", "Finish", "Tokens", "Risk"]) head.append(el("th", "", label));
    table.append(head);
    for (const step of data.schedule.slice(0, 12)) {
      const row = el("tr");
      const title = el("td", "", step.title);
      const model = el("td", "", step.provider + "/" + step.model);
      if (step.paid) model.append(el("span", "chip paid", " paid"));
      row.append(
        title,
        model,
        el("td", "", new Date(step.finish_iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })),
        el("td", "", String(step.tokens)),
        el("td", "risk-" + step.risk, step.risk)
      );
      table.append(row);
    }
    root.append(table);

    if (data.risks.length > 0) {
      const list = el("div", "card");
      list.append(el("strong", "", "Risks"));
      for (const risk of data.risks) {
        list.append(el("div", "risk-" + risk.severity, "[" + risk.severity + "] " + risk.message));
      }
      root.append(list);
    }
    if (data.options.length > 0) {
      const list = el("div", "card");
      list.append(el("strong", "", "Options"));
      for (const option of data.options) {
        list.append(el("div", "muted", option.label || option.message || option.code || "option"));
      }
      root.append(list);
    }
  }

  function decisions() {
    const root = $("decisions");
    root.replaceChildren();
    const rows = snapshot.decisions?.decisions ?? [];
    if (rows.length === 0) {
      root.append(el("div", "empty", "No decisions recorded."));
      return;
    }
    for (const row of rows.slice(0, 6)) {
      const item = el("div", "decision");
      const selected = row.selected ? row.selected.provider + "/" + row.selected.model : "no model";
      item.append(el("div", "", selected));
      item.append(el("div", "muted", row.reason || row.request_id || ""));
      root.append(item);
    }
  }

  function render() {
    const error = $("error");
    if (snapshot.error) {
      error.hidden = false;
      error.textContent = snapshot.error;
    } else {
      error.hidden = true;
    }
    const live = $("live");
    live.textContent = snapshot.live ? "live" : "polling";
    live.className = "badge " + (snapshot.live ? "ok" : "warn");
    $("signin").textContent = snapshot.signedInAs ? "Sign out" : "Sign in";
    gateway();
    quota();
    plan();
    decisions();
  }

  window.addEventListener("message", (event) => {
    if (event.data?.type === "snapshot") {
      snapshot = event.data.snapshot;
      render();
    }
  });
  $("refresh").addEventListener("click", () => vscode.postMessage({ type: "refresh" }));
  $("plan").addEventListener("click", () => vscode.postMessage({ type: "plan" }));
  $("studio").addEventListener("click", () => vscode.postMessage({ type: "studio" }));
  $("pin").addEventListener("click", () => vscode.postMessage({ type: "pin" }));
  $("mode").addEventListener("click", () => vscode.postMessage({ type: "mode" }));
  $("signin").addEventListener("click", () => vscode.postMessage({ type: "signin" }));
</script>
</body>
</html>`;
}

function randomNonce(): string {
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789";
  let value = "";
  for (let index = 0; index < 32; index += 1) {
    value += alphabet[Math.floor(Math.random() * alphabet.length)];
  }
  return value;
}
