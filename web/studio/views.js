import {
  avatar,
  badge,
  bars,
  button,
  chip,
  cls,
  codeBlock,
  costBadge,
  decisionTerms,
  emptyState,
  esc,
  etaBand,
  icon,
  kbd,
  kv,
  modelChip,
  panel,
  privacyBadge,
  progress,
  providerChip,
  providerLogo,
  providerStatus,
  quotaBar,
  ring,
  safe,
  section,
  skeleton,
  sparkline,
  statCard,
  statusDot,
  timeline,
  toggleRow,
} from "./ui.js";
import {
  confidenceLabel,
  countdown,
  deriveAlerts,
  formatBytes,
  formatDate,
  formatDuration,
  formatTime,
  formatUsd,
  humanize,
  percent,
  providerIndex,
  quotaState,
  relativeTime,
  riskLevel,
  statusTone,
  topDecision,
} from "./lib.js";
import { ACCENTS, THEMES } from "./state.js";

export const NAV = [
  {
    group: "Workspace",
    items: [
      { id: "home", label: "Home", icon: "home" },
      { id: "mission", label: "Mission Control", icon: "radar" },
      { id: "session", label: "Session", icon: "terminal" },
      { id: "memory", label: "Memory", icon: "database" },
      { id: "workflows", label: "Workflows", icon: "route" },
    ],
  },
  {
    group: "Routing",
    items: [
      { id: "quota", label: "Quota Map", icon: "gauge" },
      { id: "models", label: "Models & Providers", icon: "cpu" },
      { id: "router", label: "Router Lab", icon: "route" },
    ],
  },
  {
    group: "Plan",
    items: [
      { id: "planner", label: "Deadline Planner", icon: "calendar" },
      { id: "insights", label: "Insights", icon: "chart" },
    ],
  },
  {
    group: "System",
    items: [
      { id: "extensions", label: "Extensions", icon: "puzzle" },
      { id: "settings", label: "Settings", icon: "settings" },
    ],
  },
];

export const ROUTE_TITLES = {
  home: "Home",
  mission: "Mission Control",
  session: "Session",
  memory: "Memory",
  workflows: "SDLC Workflows",
  quota: "Quota Map",
  models: "Models & Providers",
  router: "Router Lab",
  planner: "Deadline Planner",
  insights: "Insights",
  extensions: "Extensions",
  settings: "Settings",
  onboarding: "Onboarding",
};

const MODE_LABELS = {
  free_only: "Free only",
  ask_before_paid: "Ask before paid",
  paid_allowed: "Paid allowed",
};

const MODE_NOTES = {
  free_only: "Free and local models only. No paid calls can leave this machine.",
  ask_before_paid: "Paid calls pause for an explicit approval with a cost estimate.",
  paid_allowed: "Paid calls can run automatically inside your daily cap.",
};

function gatewayUrl() {
  try {
    return `${window.location.origin}/v1`;
  } catch {
    return "http://127.0.0.1:8787/v1";
  }
}

function gatewayHost() {
  return gatewayUrl().replace(/^https?:\/\//, "").replace(/\/v1$/, "");
}

function list(value) {
  return Array.isArray(value) ? value : [];
}

function dash(state) {
  return state.dashboard || {};
}

function quotasOf(state) {
  return list(dash(state).quotas);
}

function providersOf(state) {
  const providers = list(dash(state).providers);
  return providers.length ? providers : list(state.settings?.providers);
}

function decisionsOf(state) {
  return list(dash(state).decisions);
}

function tasksOf(state) {
  const tasks = list(state.tasks);
  if (tasks.length) return tasks;
  return list(dash(state).tasks);
}

function eventsOf(state) {
  return list(dash(state).agent_events);
}

function onboardingOf(state) {
  return state.onboarding || dash(state).onboarding || {};
}

function modeOf(state) {
  return dash(state).mode || state.settings?.mode || "free_only";
}

function onboardingComplete(state) {
  return Boolean(onboardingOf(state).completed);
}

function truncate(value, length = 140) {
  const text = String(value || "");
  if (text.length <= length) return text;
  return `${text.slice(0, length - 1)}…`;
}

function quotaSummary(state) {
  const quotas = quotasOf(state);
  let used = 0;
  let limit = 0;
  let available = 0;
  for (const row of quotas) {
    used += Number(row.requests_used) || 0;
    limit += Number(row.requests_limit) || 0;
    if (row.available !== false) available += 1;
  }
  return {
    rows: quotas.length,
    available,
    used,
    limit,
    ratio: limit ? used / limit : 0,
    nextReset: quotas
      .map((row) => row.next_reset || row.retry_at)
      .filter(Boolean)
      .sort()[0],
  };
}

function latestDecision(state) {
  return topDecision(dash(state)) || decisionsOf(state)[0] || null;
}

function alertsFor(state) {
  return deriveAlerts(dash(state));
}

function activeSession(state) {
  if (state.sessionRun) return state.sessionRun;
  if (state.selectedTaskId) {
    const task = tasksOf(state).find((item) => item.task_id === state.selectedTaskId);
    if (task) return { task: task.text, session_id: task.task_id, state: task.status, plan: task.plan, steps: task.steps, verification: null, events: [] };
  }
  return null;
}

function versionChip(state) {
  return state.version ? chip(`v${state.version}`, { tone: "neutral", iconName: "package", mono: true }) : "";
}

function navActive(state, id) {
  return state.route === id || (id === "session" && state.route === "session") ? "active" : "";
}

function rail(state) {
  const groups = NAV.map(
    (group) => `<div class="rail-group">
      <div class="rail-group-label">${esc(group.group)}</div>
      ${group.items
        .map(
          (item) => `<button type="button" class="rail-item ${navActive(state, item.id)}" data-route="${esc(item.id)}" title="${esc(item.label)}">
            ${icon(item.icon, { size: 19 })}
            <span class="rail-label">${esc(item.label)}</span>
            ${item.id === "mission" && alertsFor(state).length ? `<span class="rail-badge">${alertsFor(state).length}</span>` : ""}
          </button>`,
        )
        .join("")}
    </div>`,
  ).join("");

  return `<aside class="rail" aria-label="Primary navigation">
    <button type="button" class="brand" data-route="home" aria-label="Ops home">
      <span class="brand-mark">/</span>
      <span class="brand-word">OPS<span class="brand-slash">/</span></span>
    </button>
    <button type="button" class="rail-new" data-action="new-session" title="New session (${state.prefs ? "N" : "N"})">
      ${icon("plus", { size: 18 })}<span class="rail-label">New session</span>${kbd(["N"])}
    </button>
    <nav class="rail-nav">${groups}</nav>
    <div class="rail-foot">
      <button type="button" class="rail-item" data-action="open-help" title="Keyboard shortcuts">${icon("keyboard", { size: 18 })}<span class="rail-label">Shortcuts</span></button>
      <button type="button" class="rail-item" data-route="settings" title="Settings">${icon("settings", { size: 18 })}<span class="rail-label">Settings</span></button>
      ${state.auth.user ? `<button type="button" class="rail-item" data-action="logout" title="Sign out">${icon("logOut", { size: 18 })}<span class="rail-label">Sign out</span></button>` : ""}
      <button type="button" class="rail-collapse" data-action="toggle-rail" title="Collapse rail" aria-label="Collapse navigation">
        ${icon(state.prefs.railCollapsed ? "chevronRight" : "chevronLeft", { size: 16 })}
      </button>
    </div>
  </aside>`;
}

function topbar(state) {
  const alerts = alertsFor(state);
  const crumb = ROUTE_TITLES[state.route] || "Home";
  return `<header class="topbar">
    <div class="topbar-left">
      <button type="button" class="topbar-menu" data-action="toggle-rail" aria-label="Toggle navigation">${icon("menu", { size: 18 })}</button>
      <div class="breadcrumb"><span class="crumb-root">Ops</span>${icon("chevronRight", { size: 13 })}<span class="crumb-current">${esc(crumb)}</span></div>
    </div>
    <div class="topbar-right">
      <button type="button" class="mode-pill" data-route="settings" title="${esc(MODE_NOTES[modeOf(state)] || "")}">
        ${statusDot(modeOf(state) === "paid_allowed" ? "warn" : modeOf(state) === "ask_before_paid" ? "info" : "ok")}
        <span>${esc(MODE_LABELS[modeOf(state)] || humanize(modeOf(state)))}</span>
      </button>
      <button type="button" class="search-trigger" data-action="open-palette">
        ${icon("search", { size: 16 })}<span>Search or jump</span>${kbd(["⌘", "K"])}
      </button>
      <button type="button" class="icon-btn" data-route="mission" aria-label="Alerts (${alerts.length})" title="Alerts">
        ${icon("bell", { size: 18 })}${alerts.length ? `<span class="notif-dot">${alerts.length > 9 ? "9+" : alerts.length}</span>` : ""}
      </button>
      <button type="button" class="icon-btn" data-action="cycle-theme" aria-label="Switch theme" title="Switch theme">${icon(state.prefs.theme === "daylight" ? "moon" : "sun", { size: 18 })}</button>
      <button type="button" class="icon-btn" data-action="refresh" aria-label="Refresh data" title="Refresh data">${icon("refresh", { size: 17 })}</button>
      ${state.auth.user ? `<button type="button" class="avatar-btn" data-route="settings" title="${esc(state.auth.user.email || "Settings")}">${avatar(state.auth.user)}</button>` : ""}
    </div>
  </header>`;
}

export function statusBar(state) {
  const decision = latestDecision(state);
  const summary = quotaSummary(state);
  const alertCount = alertsFor(state).length;
  const selected = decision?.selected;
  return `<footer class="statusbar" aria-label="Live gateway status">
    <div class="status-left">
      ${statusDot(state.live ? "ok" : "neutral", state.live ? "live" : "offline")}
      <span class="status-sep"></span>
      ${chip(state.auth.enabled ? "local account" : "local-only mode", { iconName: "lock", tone: "neutral" })}
      ${versionChip(state)}
    </div>
    <div class="status-mid">
      ${selected ? `${icon("route", { size: 13 })}<span class="mono">${esc(selected.model)}</span><span class="status-reason">${esc(truncate(decision.plain_reason || decision.reason || "", 90))}</span>` : `<span class="muted">${icon("route", { size: 13 })} no routing decisions yet</span>`}
    </div>
    <div class="status-right">
      <span class="status-metric" title="Quota used across tracked limits">${icon("gauge", { size: 13 })}<span class="mono">${summary.limit ? `${Math.round(summary.ratio * 100)}% quota` : "quota unknown"}</span></span>
      <span class="status-metric">${icon("clock", { size: 13 })}<span class="mono">${esc(countdown(summary.nextReset))}</span></span>
      <span class="status-metric">${icon("wallet", { size: 13 })}<span class="mono">${esc(formatUsd(dash(state).savings?.spent_today_usd || 0))}</span></span>
      <span class="status-metric ${alertCount ? "has-alert" : ""}">${icon(alertCount ? "alert" : "circleCheck", { size: 13 })}<span>${alertCount ? `${alertCount} alert${alertCount === 1 ? "" : "s"}` : "all clear"}</span></span>
    </div>
  </footer>`;
}

export function shellView(state, main, { animate = false } = {}) {
  return `<div class="shell ${state.prefs.railCollapsed ? "rail-collapsed" : ""}">
    ${rail(state)}
    <div class="workspace">
      ${topbar(state)}
      <main id="main-content" class="main" tabindex="-1">
        <h1 class="sr-only">${esc(ROUTE_TITLES[state.route] || "Ops Studio")}</h1>
        <div class="view-enter ${animate ? "is-animated" : ""}">${main}</div>
      </main>
      ${statusBar(state)}
    </div>
  </div>`;
}

function noticeBanner(state) {
  if (state.error) {
    return `<div class="banner danger" role="alert">${icon("alert", { size: 16 })}<span>${esc(state.error)}</span><button type="button" class="banner-close" data-action="dismiss-notice" aria-label="Dismiss">${icon("x", { size: 14 })}</button></div>`;
  }
  if (state.notice) {
    return `<div class="banner info" role="status">${icon("info", { size: 16 })}<span>${esc(state.notice)}</span><button type="button" class="banner-close" data-action="dismiss-notice" aria-label="Dismiss">${icon("x", { size: 14 })}</button></div>`;
  }
  return "";
}

function attachments(state) {
  const files = list(state.attachments);
  if (!files.length) return "";
  return `<div class="composer-attachments" aria-label="Attached files">${files
    .map(
      (file, index) =>
        `<span class="attachment-chip">${icon("file", { size: 13 })}<span class="mono">${esc(file.name)}</span>${file.chars ? `<small>${file.chars} chars</small>` : ""}<button type="button" class="attachment-remove" data-action="remove-attachment" data-index="${index}" aria-label="Remove ${esc(file.name)}">${icon("x", { size: 11 })}</button></span>`,
    )
    .join("")}</div>`;
}

function composer(state, { id = "composerForm", compact = false, session = "" } = {}) {
  return `<form id="${esc(id)}" class="composer ${compact ? "composer-compact" : ""}" data-session="${esc(session)}">
    <div class="composer-top">
      <div class="composer-modes" role="group" aria-label="Task intent">
        <button type="button" class="seg ${state.composeMode === "plan" ? "active" : ""}" data-action="compose-mode" data-mode="plan">${icon("map", { size: 14 })}Plan</button>
        <button type="button" class="seg ${state.composeMode === "build" ? "active" : ""}" data-action="compose-mode" data-mode="build">${icon("code", { size: 14 })}Build</button>
        <button type="button" class="seg ${state.composeMode === "review" ? "active" : ""}" data-action="compose-mode" data-mode="review">${icon("shieldCheck", { size: 14 })}Review</button>
      </div>
      <div class="composer-meta">
        ${chip("free-first", { iconName: "zap", tone: "ok" })}
        ${chip("keys local", { iconName: "lock", tone: "neutral" })}
      </div>
    </div>
    <textarea id="composerText" name="taskText" aria-label="Task description" rows="${compact ? 2 : 3}" placeholder="Describe the task. Ops routes it to the best free model, switches before limits, and verifies the result." required></textarea>
    ${attachments(state)}
    <div class="composer-bottom">
      <div class="composer-options">
        <label class="field-inline"><span>Model</span>
          <select id="composeModel" name="model">
            <option value="auto">auto</option>
            <option value="private">private · local only</option>
            <option value="cheap">cheap</option>
            <option value="fast">fast</option>
          </select>
        </label>
        <label class="field-inline"><span>Deadline</span><input id="composeDeadline" name="deadline" type="datetime-local" /></label>
        <label class="field-inline"><span>Root</span><input id="composeRoot" name="project_root" value="." size="8" /></label>
        <label class="check-inline" title="Run the verifier after the task"><input type="checkbox" name="verify" /> verify</label>
      </div>
      <div class="composer-actions">
        <button type="button" class="icon-btn composer-tool ${state.voiceListening ? "listening" : ""}" data-action="voice-input" aria-label="${state.voiceListening ? "Stop voice input" : "Start voice input"}" title="Voice input">${icon("mic", { size: 16 })}</button>
        <button type="button" class="icon-btn composer-tool" data-action="attach-files" aria-label="Attach files" title="Attach files">${icon("paperclip", { size: 16 })}</button>
        <input type="file" id="composerFiles" multiple hidden aria-label="Attach files" />
        <span class="composer-hint">${kbd(["⌘", "Enter"])}</span>
        <button type="button" class="btn btn-secondary btn-md" data-action="demo-task">${icon("sparkles", { size: 16 })}<span>Quick demo</span></button>
        <button type="submit" class="btn btn-primary btn-md">${icon("send", { size: 16 })}<span>Start task</span></button>
      </div>
    </div>
  </form>`;
}

function statGrid(state) {
  const d = dash(state);
  const summary = quotaSummary(state);
  const analytics = state.analytics || {};
  const requests = analytics.totals?.requests ?? d.savings?.requests ?? 0;
  const switches = analytics.totals?.switches ?? decisionsOf(state).reduce((sum, item) => sum + list(item.switches).length, 0);
  const verified = analytics.totals?.verified_attempts ?? 0;
  const openTasks = tasksOf(state).filter((task) => !["completed", "complete", "failed"].includes(String(task.status || "").toLowerCase())).length;
  return `<section class="stats-grid" aria-label="Overview">
    ${statCard({ label: "Sessions", value: String(tasksOf(state).length), hint: openTasks ? `${openTasks} open` : "all settled", iconName: "terminal", tone: "info", spark: [1, 3, 2, 5, 4, 6].slice(0, Math.max(2, tasksOf(state).length || 2)) })}
    ${statCard({ label: "Requests routed", value: String(requests), hint: "local decision log", iconName: "route", tone: "accent", spark: decisionsOf(state).slice(0, 8).map((item) => list(item.candidates).length) })}
    ${statCard({ label: "Switches", value: String(switches), hint: "before hard limits", iconName: "gitBranch", tone: "warn" })}
    ${statCard({ label: "Verified", value: String(verified), hint: verified ? "tests recorded" : "no verifier runs yet", iconName: "test", tone: "ok" })}
    ${statCard({ label: "Spent today", value: formatUsd(d.savings?.spent_today_usd || 0), hint: d.gate?.daily_cap_usd ? `cap ${formatUsd(d.gate.daily_cap_usd)}` : "no paid cap", iconName: "wallet", tone: (d.savings?.spent_today_usd || 0) > 0 ? "warn" : "ok" })}
    ${statCard({ label: "Quota headroom", value: summary.limit ? `${Math.max(0, 100 - Math.round(summary.ratio * 100))}%` : "unknown", hint: `${summary.available}/${summary.rows || 0} rows available`, iconName: "gauge", tone: summary.ratio >= 0.85 ? "danger" : summary.ratio >= 0.6 ? "warn" : "ok" })}
  </section>`;
}

function decisionMini(entry, state) {
  const selected = entry?.selected;
  const when = entry?.timestamp ? relativeTime(entry.timestamp) : "just now";
  return `<article class="decision-mini">
    <div class="decision-mini-main">
      <div class="decision-mini-title">
        ${selected ? modelChip(selected.model) : badge("no model", "danger", "x")}
        ${badge(entry?.classification?.task_type || "task", "info")}
        ${list(entry?.switches).length ? badge(`${list(entry.switches).length} switch`, "warn", "gitBranch") : ""}
      </div>
      <p>${esc(truncate(entry?.plain_reason || entry?.reason || "No reason recorded.", 150))}</p>
    </div>
    <div class="decision-mini-foot">
      <span>${icon("clock", { size: 12 })}${esc(when)}</span>
      <button type="button" class="link-btn" data-route="router">Inspect ${icon("arrowRight", { size: 12 })}</button>
    </div>
  </article>`;
}

function taskCard(task, state) {
  const tone = statusTone(task.status);
  const deadline = task.deadline ? new Date(task.deadline) : null;
  const deadlineSoon = deadline && !Number.isNaN(deadline.getTime()) ? deadline.getTime() - Date.now() < 86_400_000 : false;
  return `<article class="task-card tone-${tone}">
    <div class="task-card-head">
      <span class="task-id mono">${esc(task.task_id || "task")}</span>
      <span class="task-status">${statusDot(tone, humanize(task.status || "pending"))}</span>
    </div>
    <h4>${esc(truncate(task.text || "Untitled task", 120))}</h4>
    <div class="task-meta">
      ${chip(task.project_root || ".", { iconName: "folder", mono: true })}
      ${chip(task.mode || "auto", { iconName: "route", tone: "info" })}
      ${task.deadline ? chip(relativeTime(task.deadline), { iconName: "clock", tone: deadlineSoon ? "warn" : "neutral" }) : chip("no deadline", { iconName: "clock" })}
    </div>
    <div class="task-card-foot">
      <span class="muted mono">${esc(task.created_at ? formatDate(task.created_at) : "")}</span>
      <button type="button" class="btn btn-secondary btn-sm" data-action="open-session" data-task="${esc(task.task_id)}">${icon("terminal", { size: 14 })}<span>Open</span></button>
    </div>
  </article>`;
}

function alertList(state) {
  const alerts = alertsFor(state);
  if (!alerts.length) {
    return emptyState({ iconName: "circleCheck", tone: "ok", title: "All clear", body: "No quota, gate, or onboarding alerts right now.", action: button({ label: "Open quota map", iconName: "gauge", attrs: 'data-route="quota"' }) });
  }
  return `<ul class="alert-list">${alerts
    .map((alert) => {
      const tone = alert.level === "danger" ? "danger" : alert.level === "warning" ? "warn" : "info";
      return `<li class="alert-item tone-${tone}"><span class="alert-icon">${icon(alert.level === "danger" ? "alert" : "info", { size: 15 })}</span><span>${esc(alert.message)}</span></li>`;
    })
    .join("")}</ul>`;
}

export function homeView(state) {
  const decision = latestDecision(state);
  const summary = quotaSummary(state);
  const quotas = quotasOf(state).slice(0, 4);
  const tasks = tasksOf(state).slice(0, 3);
  const pulse = decisionsOf(state).slice(0, 12).map((item) => item.timestamp ? Math.floor(new Date(item.timestamp).getTime() / 1000) : 0).reverse();
  return `<div class="home">
    ${noticeBanner(state)}
    <section class="hero">
      <div class="hero-grid" aria-hidden="true"></div>
      <div class="hero-copy">
        <div class="hero-eyebrow">${statusDot(state.live ? "ok" : "neutral", state.live ? "connected" : "ready")}${chip("OpenAI-compatible gateway", { iconName: "server" })}${chip(gatewayHost(), { iconName: "globe", mono: true })}</div>
        <h2>Never stall at a <span class="grad-text">free limit</span>.</h2>
        <p class="hero-sub">Ops is the local control plane for coding agents. It routes across free, local, and paid models, switches before quotas bite, and records every decision without storing prompts.</p>
      </div>
      <div class="hero-side">
        <div class="hero-orbit">
          ${ring(summary.limit ? summary.ratio : 0, { size: 118, stroke: 7, tone: summary.ratio >= 0.85 ? "danger" : summary.ratio >= 0.6 ? "warn" : "ok", sub: "quota" })}
          <div class="orbit-meta">
            <span class="eyebrow">Gateway health</span>
            <strong>${state.live ? "Live" : "Ready"}</strong>
            <span class="muted">${summary.available}/${summary.rows || 0} quota rows available</span>
            <span class="muted">next reset ${esc(countdown(summary.nextReset))}</span>
          </div>
        </div>
      </div>
      <div class="hero-composer">${composer(state)}</div>
    </section>

    ${statGrid(state)}

    <div class="home-grid">
      ${panel({
        title: "Routing pulse",
        sub: "Latest decisions, newest first. No prompt content is stored.",
        action: button({ label: "Router Lab", iconName: "route", size: "sm", tone: "ghost", attrs: 'data-route="router"' }),
        body: `<div class="pulse-head">${sparkline(pulse.length ? pulse.map((_, index) => index + 1) : [], { width: 320, height: 54, tone: "accent", label: "routing activity" })}<div class="pulse-stat"><strong>${decisionsOf(state).length}</strong><span>decisions</span></div></div>${decision ? decisionMini(decision, state) : emptyState({ iconName: "route", title: "No routed requests yet", body: "Start a task or run the quick demo to record the first decision.", action: button({ label: "Quick demo", iconName: "sparkles", action: "demo-task" }) })}`,
      })}
      ${panel({
        title: "Quota map",
        sub: "Computed from limits.yaml and local usage. Estimates are labelled.",
        action: button({ label: "Open map", iconName: "gauge", size: "sm", tone: "ghost", attrs: 'data-route="quota"' }),
        body: quotas.length ? `<div class="quota-stack">${quotas.map(quotaBar).join("")}</div>` : emptyState({ iconName: "gauge", title: "No quota rules loaded", body: "Add limits.yaml or use the mock config to see quota rows." }),
      })}
      ${panel({
        title: "Mission queue",
        sub: "Sessions live on this machine.",
        action: button({ label: "All sessions", iconName: "radar", size: "sm", tone: "ghost", attrs: 'data-route="mission"' }),
        body: tasks.length ? `<div class="task-stack">${tasks.map((task) => taskCard(task, state)).join("")}</div>` : emptyState({ iconName: "terminal", title: "No sessions yet", body: "Compose a task above or open Mission Control.", action: button({ label: "Mission Control", iconName: "radar", tone: "secondary", attrs: 'data-route="mission"' }) }),
      })}
      ${panel({ title: "Alerts", sub: "Quota, cost gate, and onboarding signals.", body: alertList(state) })}
    </div>

    <div class="truth-bar">
      ${icon("shieldCheck", { size: 18 })}
      <div><strong>Truthful by design.</strong> Provider limits come from configuration, not guesses. Quota and ETA values are estimates and say so. Prompt content is never written to the decision log. Keys never leave the local secret store.</div>
      <button type="button" class="link-btn" data-action="open-help">Read limits ${icon("arrowRight", { size: 12 })}</button>
    </div>
  </div>`;
}

function approvalInbox(state) {
  const source = list(dash(state).approvals).length
    ? list(dash(state).approvals)
    : list(state.approvals);
  const pending = source.filter((approval) => String(approval?.state || "pending") === "pending");
  if (!pending.length) {
    return `<div class="approval-empty">${icon("shieldCheck", { size: 22 })}<div><strong>No pending approvals</strong><p>Paid steps and risky actions pause here. Free-only mode keeps this inbox empty.</p></div></div><div class="mini-actions">${button({ label: "Review gate", iconName: "shield", size: "sm", tone: "secondary", attrs: 'data-route="settings"' })}${button({ label: "Router log", iconName: "route", size: "sm", tone: "ghost", attrs: 'data-route="router"' })}</div>`;
  }
  const rows = pending
    .map((approval) => {
      const files = list(approval.files);
      const approvalId = String(approval.id || approval.approval_id || "");
      const sessionId = String(approval.session_id || "");
      const diff = String(approval.diff || "");
      return `<article class="approval-item" data-approval-item="${esc(approvalId)}">
        <div class="approval-item-head">${badge(humanize(approval.risk || "high"), "danger", "shield")}${approval.step_index !== undefined ? chip(`step ${Number(approval.step_index) + 1}`, { iconName: "list", mono: true }) : ""}</div>
        <strong>${esc(approval.summary || "High-risk agent change")}</strong>
        <p class="muted mono">${esc(sessionId || approval.run_id || "session")}</p>
        ${files.length ? `<div class="approval-files">${files.map((file) => chip(file, { iconName: "file", mono: true })).join("")}</div>` : ""}
        <details class="approval-diff"><summary>Inspect staged diff</summary><pre class="mono">${esc(diff || "(no diff recorded)")}</pre></details>
        <p class="approval-note">Approving resumes the run and applies this exact diff. If the workspace changed, the run blocks instead of overwriting.</p>
        <div class="approval-actions">
          ${button({ label: "Approve & resume", iconName: "check", size: "sm", tone: "primary", attrs: `data-action="approval-approve" data-approval="${esc(approvalId)}" data-session="${esc(sessionId)}"` })}
          ${button({ label: "Reject", iconName: "x", size: "sm", tone: "secondary", attrs: `data-action="approval-reject" data-approval="${esc(approvalId)}" data-session="${esc(sessionId)}"` })}
        </div>
      </article>`;
    })
    .join("");
  return `<div class="approval-list">${rows}</div>`;
}

export function missionView(state) {
  const tasks = tasksOf(state);
  const events = eventsOf(state).slice(-8).reverse();
  const running = state.sessionRun && ["running", "executing", "planning"].includes(String(state.sessionRun.state || "").toLowerCase());
  return `<div class="mission">
    ${noticeBanner(state)}
    ${section({
      eyebrow: "Workspace",
      title: "Mission Control",
      sub: "Every session, approval, and live agent event in one place. Sessions run locally; only prompts leave when a provider is selected.",
      action: `${button({ label: "Refresh", iconName: "refresh", tone: "secondary", size: "sm", action: "refresh" })}${button({ label: "New session", iconName: "plus", tone: "primary", size: "sm", action: "new-session" })}`,
    })}
    <div class="mission-grid">
      <div class="mission-main">
        <div class="stats-grid stats-grid-4">
          ${statCard({ label: "Sessions", value: String(tasks.length), hint: "recorded locally", iconName: "terminal", tone: "info" })}
          ${statCard({ label: "Running", value: running ? "1" : "0", hint: running ? "agent active" : "idle", iconName: "activity", tone: running ? "warn" : "ok" })}
          ${statCard({ label: "Decisions", value: String(decisionsOf(state).length), hint: "latest window", iconName: "route", tone: "accent" })}
          ${statCard({ label: "Verified", value: String(state.analytics?.totals?.verified_attempts ?? 0), hint: "verifier runs", iconName: "test", tone: "ok" })}
        </div>
        ${running ? panel({ title: "Active run", sub: state.sessionRun.task || "", action: button({ label: "Open session", iconName: "terminal", size: "sm", action: "open-session", attrs: `data-task="${esc(state.sessionRun.session_id || "")}"` }), body: `<div class="run-live">${statusDot("warn", "running")}<span class="mono">${esc(state.sessionRun.session_id || "session")}</span>${progress(0.55, { tone: "warn", label: "run progress" })}</div>` }) : ""}
        <section class="panel">
          <header class="panel-head"><div><h3>Sessions</h3><p>Task cards from the local task store.</p></div><div class="panel-actions">${button({ label: "Start a task", iconName: "plus", size: "sm", tone: "secondary", action: "new-session" })}</div></header>
          <div class="panel-body">
            ${tasks.length ? `<div class="task-grid">${tasks.map((task) => taskCard(task, state)).join("")}</div>` : emptyState({ iconName: "terminal", title: "No sessions yet", body: "Create a task to start the first local session. Nothing is sent until a model is chosen.", action: button({ label: "Open composer", iconName: "plus", action: "goto-home" }) })}
          </div>
        </section>
      </div>
      <aside class="mission-side">
        ${panel({
          title: "Approval inbox",
          sub: "High-risk staged diffs wait here until a human decides.",
          body: approvalInbox(state),
        })}
        ${panel({
          title: "Live agent events",
          sub: "Streamed from local orchestrators.",
          body: events.length ? timeline(events.map((event) => ({ title: event.message || humanize(event.kind), sub: `${event.agent || "agent"} · step ${event.step_index ?? 0}`, status: String(event.kind || "").includes("blocked") ? "danger" : String(event.kind || "").includes("finished") ? "ok" : "running", meta: `<span class="mono">${esc(relativeTime(event.timestamp))}</span>` }))) : emptyState({ iconName: "activity", title: "No agent events", body: "Run a session with the orchestrator to populate this stream." }),
        })}
      </aside>
    </div>
  </div>`;
}

function eventTranscript(run) {
  const events = list(run?.events);
  if (!events.length) {
    return emptyState({ iconName: "terminal", title: "No stream yet", body: "Run the session to see planner, executor, reviewer, and verification events." });
  }
  return `<div class="transcript" role="log" aria-live="polite">${events
    .map((event, index) => {
      const kind = String(event.kind || event.type || "event");
      const tone = kind.includes("blocked") ? "danger" : kind.includes("finished") || kind.includes("review") ? "ok" : kind.includes("started") ? "info" : "neutral";
      return `<div class="stream-row tone-${tone}">
        <span class="stream-index mono">${String(index + 1).padStart(2, "0")}</span>
        <div class="stream-body">
          <div class="stream-head"><span class="stream-kind">${esc(humanize(kind))}</span><span class="stream-agent mono">${esc(event.agent || "ops")}</span><span class="stream-time mono">${esc(relativeTime(event.timestamp))}</span></div>
          <p>${esc(event.message || "—")}</p>
          ${event.data && Object.keys(event.data).length ? `<details class="stream-data"><summary>data</summary><pre class="mono">${esc(JSON.stringify(event.data, null, 2))}</pre></details>` : ""}
        </div>
      </div>`;
    })
    .join("")}</div>`;
}

function planTab(plan) {
  const steps = list(plan?.steps).length ? list(plan.steps) : list(plan?.schedule);
  if (!steps.length) {
    return emptyState({ iconName: "calendar", title: "No plan yet", body: "The planner lists steps with token and time estimates before execution." });
  }
  return `<div class="plan-steps">${steps
    .map((step, index) => {
      const risk = riskLevel(step.risk);
      return `<div class="plan-step tone-${risk === "high" ? "danger" : risk === "medium" ? "warn" : "ok"}">
        <span class="plan-num mono">${String(index + 1).padStart(2, "0")}</span>
        <div class="plan-step-body"><strong>${esc(step.title || step.step_id || `Step ${index + 1}`)}</strong><span class="muted">${esc(step.type || "general")}${step.estimated_tokens ? ` · ~${esc(step.estimated_tokens)} tokens` : ""}${step.estimated_seconds ? ` · ~${esc(formatDuration(step.estimated_seconds))}` : ""}</span></div>
        ${badge(risk, risk === "high" ? "danger" : risk === "medium" ? "warn" : "ok")}
      </div>`;
    })
    .join("")}</div>${plan?.rationale ? `<div class="inspector-note">${icon("brain", { size: 14 })}<span>${esc(plan.rationale)}</span></div>` : ""}`;
}

function changesTab(run) {
  const steps = list(run?.steps);
  const files = new Set();
  const diffs = [];
  for (const step of steps) {
    for (const key of ["files", "changed_files", "paths"]) {
      if (Array.isArray(step[key])) step[key].forEach((file) => files.add(String(file)));
    }
    for (const key of ["file", "path"]) {
      if (typeof step[key] === "string") files.add(step[key]);
    }
    for (const key of ["diff", "patch", "changes"]) {
      if (typeof step[key] === "string" && step[key].trim()) diffs.push({ title: step.title || step.step_id || "change", body: step[key] });
    }
  }
  if (!files.size && !diffs.length) {
    return emptyState({ iconName: "gitPullRequest", title: "No file changes recorded", body: "This run did not report a patch. Enable the verifier or run with a project root to capture changes." });
  }
  return `<div class="file-list">${[...files].map((file) => `<div class="file-row">${icon("file", { size: 15 })}<span class="mono">${esc(file)}</span>${badge("changed", "info")}</div>`).join("")}</div>${diffs.map((diff) => `<div class="diff-block"><div class="diff-head">${esc(diff.title)}</div><pre class="mono">${esc(diff.body)}</pre></div>`).join("")}`;
}

function proofTab(run) {
  const verification = run?.verification;
  if (!verification) {
    return emptyState({ iconName: "test", title: "Verification not run", body: "Enable “verify” when starting a run to execute allow-listed checks.", action: button({ label: "Run with verifier", iconName: "play", size: "sm", action: "run-session-verify" }) });
  }
  const checks = list(verification.checks);
  const skipped = Boolean(verification.skipped);
  const tone = skipped ? "neutral" : verification.passed === false ? "danger" : "ok";
  const label = skipped ? "not configured" : verification.passed === false ? "failed" : "passed";
  return `<div class="proof-head">${badge(label, tone, skipped ? "info" : verification.passed === false ? "x" : "circleCheck")}${verification.duration_ms ? chip(`${verification.duration_ms} ms`, { iconName: "clock", mono: true }) : ""}${verification.command ? chip(verification.command, { iconName: "terminal", mono: true }) : ""}</div>${skipped ? `<p class="muted">No verification command is configured for this project. Run <span class="mono">ops init</span> in the project or add a test script to enforce proof on future runs.</p>` : ""}<div class="checks">${checks.length ? checks.map((check) => { const unavailable = Boolean(check.unavailable || check.skipped); const failed = !unavailable && check.passed === false; return `<div class="check-row tone-${unavailable ? "warn" : failed ? "danger" : "ok"}">${icon(unavailable ? "info" : failed ? "x" : "check", { size: 14 })}<span class="mono">${esc(check.check || check.name || check.command || "check")}</span><span class="muted">${unavailable ? "not configured" : failed ? "failed" : "passed"}</span></div>`; }).join("") : `<pre class="mono">${esc(JSON.stringify(verification, null, 2))}</pre>`}</div>`;
}

function decisionCard(entry, { expand = false } = {}) {
  const selected = entry?.selected;
  const candidates = list(entry?.candidates);
  const dropped = list(entry?.dropped);
  const tone = statusTone(entry?.verification?.passed === false ? "failed" : "ok");
  return `<details class="decision-card tone-${tone}" ${expand ? "open" : ""}>
    <summary>
      <span class="decision-chevron">${icon("chevronRight", { size: 15 })}</span>
      <span class="decision-model">${selected ? modelChip(selected.model) : badge("no model", "danger")}</span>
      <span class="decision-reason">${esc(truncate(entry?.plain_reason || entry?.reason || "no reason", 110))}</span>
      <span class="decision-meta mono">${esc(entry?.timestamp ? relativeTime(entry.timestamp) : "")}</span>
    </summary>
    <div class="decision-body">
      <div class="decision-chips">
        ${selected ? chip(selected.provider, { iconName: "server", tone: "info" }) : ""}
        ${selected ? chip(`score ${Number(selected.score || 0).toFixed(2)}`, { iconName: "sparkles", mono: true }) : ""}
        ${entry?.classification?.task_type ? chip(entry.classification.task_type, { iconName: "tag", tone: "neutral" }) : ""}
        ${entry?.tokens ? chip(`${entry.tokens} tokens`, { iconName: "cpu", mono: true }) : ""}
        ${entry?.attempts ? chip(`${entry.attempts} attempt${Number(entry.attempts) === 1 ? "" : "s"}`, { iconName: "refresh", mono: true }) : ""}
        ${entry?.retries ? chip(`${entry.retries} retr${Number(entry.retries) === 1 ? "y" : "ies"}`, { iconName: "refresh", tone: "warn", mono: true }) : ""}
        ${list(entry?.switches).length ? chip(`${list(entry.switches).length} switch`, { iconName: "gitBranch", tone: "warn" }) : ""}
        ${entry?.verification ? badge(entry.verification.passed === false ? "verification failed" : "verified", entry.verification.passed === false ? "danger" : "ok", "test") : ""}
      </div>
      ${selected ? `<div class="decision-selected"><div class="decision-col"><h4>Why this model</h4><p>${esc(entry?.plain_reason || entry?.reason || "")}</p>${decisionTerms(selected)}</div></div>` : ""}
      <div class="decision-columns">
        <div><h4>Candidates <span class="muted">(${candidates.length})</span></h4><div class="candidate-list">${candidates.length ? candidates.map((candidate) => `<details class="candidate"><summary>${providerChip(candidate.provider, { model: candidate.model })}<span class="mono score">${Number(candidate.score || 0).toFixed(2)}</span></summary>${decisionTerms(candidate)}<p class="muted">${esc(candidate.reason || "")}</p></details>`).join("") : `<span class="muted">none recorded</span>`}</div></div>
        <div><h4>Dropped <span class="muted">(${dropped.length})</span></h4><div class="dropped-list">${dropped.length ? dropped.map((item) => `<div class="dropped-row">${providerChip(item.provider || "unknown", { model: item.model || "" })}<span class="muted">${esc(item.reason || item.code || "filtered")}</span></div>`).join("") : `<span class="muted">nothing filtered</span>`}</div></div>
      </div>
      ${list(entry?.cascade).length ? `<div class="cascade"><h4>Switch cascade</h4><div class="cascade-list">${list(entry.cascade).map((step, index) => `<span class="cascade-step">${index ? icon("arrowRight", { size: 12 }) : ""}<span class="mono">${esc(step)}</span></span>`).join("")}</div></div>` : ""}
      <div class="decision-foot"><button type="button" class="link-btn" data-action="copy" data-copy="${esc(JSON.stringify({ request_id: entry?.request_id, selected: entry?.selected?.model, reason: entry?.reason, dropped: dropped.map((item) => item.reason) }, null, 2))}">${icon("copy", { size: 12 })} Copy decision JSON</button></div>
    </div>
  </details>`;
}

function memoryView(state) {
  const data = state.memoryData || {};
  const entries = list(data.entries);
  const stats = data.stats || {};
  const retention = data.retention || {};
  const index = data.index || {};
  const scope = data.scope || {};
  const root = state.memoryRoot || ".";
  const sessions = list(state.memorySessions);
  const hits = list(state.memorySearchResult?.hits);
  const entryCard = (entry) => `<article class="memory-entry">
    <div class="memory-entry-head">
      <div class="memory-chip-row">
        ${badge(entry.kind || "note", "accent")}
        ${badge(entry.source || "untrusted", "neutral")}
        ${entry.trusted ? badge("trusted · user", "ok", "shieldCheck") : badge("untrusted · evidence only", "warn", "alert")}
        ${list(entry.tags).map((tag) => badge(`#${tag}`, "neutral", "tag")).join("")}
      </div>
      <div class="memory-entry-actions">
        <span class="muted tiny">${esc(entry.created_at ? relativeTime(entry.created_at) : "just now")}</span>
        <button type="button" class="btn btn-danger btn-sm" data-action="memory-delete-entry" data-entry="${esc(entry.entry_id || "")}">${icon("x", { size: 13 })}<span>Delete</span></button>
      </div>
    </div>
    <p class="memory-content">${esc(entry.content || "")}</p>
    <p class="mono muted tiny">${esc(entry.entry_id || "")}</p>
  </article>`;
  const searchHits = state.memorySearchResult
    ? hits.length
      ? `<div class="memory-search-results" aria-label="Index search results">${hits.map((hit) => `<article class="memory-hit"><div class="memory-chip-row"><span class="mono tiny">${esc(hit.path || "")}</span>${badge(hit.source || "repo", "neutral")}</div><p class="muted tiny">${esc(hit.title || "chunk")} · lines ${esc(hit.start_line ?? 0)}–${esc(hit.end_line ?? 0)}</p><pre class="mono workspace-output">${esc(hit.text || "")}</pre></article>`).join("")}</div>`
      : emptyState({ iconName: "search", title: "No matching chunks", body: "Build the index after editing files, then search again." })
    : `<p class="muted tiny">Embedding model: ${esc(index.embedding_model || "disabled")}. Embeddings are deterministic, local, and opt-in.</p>`;
  const sessionRows = sessions.length
    ? sessions.map((session) => `<details class="memory-session"><summary><span class="mono tiny">${esc(session.session_id || "")}</span><span class="memory-session-actions">${badge(`${Object.keys(session.files || {}).length} files`, "neutral", "files")}<button type="button" class="btn btn-danger btn-sm" data-action="memory-delete-session" data-session="${esc(session.session_id || "")}">${icon("x", { size: 13 })}<span>Delete session memory</span></button></span></summary><div class="memory-session-files">${Object.entries(session.files || {}).map(([name, text]) => `<div><p class="tiny"><strong>${esc(name)}</strong></p><pre class="mono workspace-output">${esc(text || "")}</pre></div>`).join("")}</div></details>`).join("")
    : emptyState({ iconName: "files", title: "No session memory", body: "Session snapshots appear after agent runs write memory files." });
  return `<div class="memory-view">
    ${noticeBanner(state)}
    ${state.memoryNotice ? `<div class="banner info">${icon("info", { size: 14 })}<span>${esc(state.memoryNotice)}</span></div>` : ""}
    ${section({
      eyebrow: "Workspace",
      title: "Memory",
      sub: "Inspect and delete per-user, per-project memory. Untrusted text stays labelled evidence and never becomes policy.",
      action: `${button({ label: "Refresh", iconName: "refresh", size: "sm", tone: "secondary", action: "memory-refresh" })}${button({ label: "Build scoped index", iconName: "database", size: "sm", tone: "primary", action: "memory-build-index" })}`,
    })}
    <section class="panel">
      <header class="panel-head"><div><h3>Project scope</h3><p>Memory is isolated by workspace, user, and absolute project root.</p></div></header>
      <div class="panel-body">
        <form id="memoryRootForm" class="workspace-inline-form">
          <input name="root" value="${esc(state.memoryRoot || ".")}" aria-label="Project root" placeholder="." />
          <button type="submit" class="btn btn-secondary btn-sm">${icon("folder", { size: 14 })}<span>Load memory</span></button>
        </form>
        ${scope.workspace_id ? `<p class="mono muted tiny">${esc(scope.workspace_id)} · ${esc(scope.user_id || "")} · ${esc(scope.project_root || root)}</p>` : ""}
      </div>
    </section>
    <div class="stats-grid stats-grid-4">
      ${statCard({ label: "Project entries", value: String(entries.length), hint: `${esc(stats.trusted ?? 0)} trusted · ${esc(stats.untrusted ?? 0)} untrusted`, iconName: "database", tone: "accent" })}
      ${statCard({ label: "Retention", value: String(retention.max_items ?? 50), hint: "newest entries kept per user/project", iconName: "layers", tone: "info" })}
      ${statCard({ label: "Indexed files", value: String(index.files ?? 0), hint: `${esc(index.chunks ?? 0)} chunks · ${esc(list(index.ignore_files).length)} ignore files`, iconName: "files", tone: "ok" })}
      ${statCard({ label: "Embeddings", value: String(index.embeddings ?? 0), hint: index.use_embeddings ? (index.embedding_model || "enabled") : "disabled (opt-in)", iconName: "brain", tone: index.use_embeddings ? "ok" : "neutral" })}
    </div>
    <div class="memory-grid">
      <section class="panel">
        <header class="panel-head"><div><h3>Add memory</h3><p>User notes are trusted context; imported and tool text is untrusted evidence.</p></div></header>
        <div class="panel-body">
          <form id="memoryAddForm" class="form-stack">
            <label class="field"><span>Content</span><textarea name="content" rows="3" placeholder="Stable fact, decision, or preference for this project" required></textarea></label>
            <div class="memory-form-row">
              <label class="field"><span>Kind</span><select name="kind">${["note", "fact", "preference", "decision", "procedure"].map((kind) => `<option value="${kind}">${kind}</option>`).join("")}</select></label>
              <label class="field"><span>Source</span><select name="source">${["user", "repo", "upload", "tool_output", "automation", "untrusted"].map((source) => `<option value="${source}">${source === "user" ? "user · trusted" : `${source} · untrusted`}</option>`).join("")}</select></label>
            </div>
            <label class="field"><span>Tags</span><input name="tags" placeholder="tests, architecture" /></label>
            <div class="memory-actions">
              <button type="submit" class="btn btn-primary btn-sm">${icon("save", { size: 14 })}<span>Save memory</span></button>
              ${state.memoryConfirmClear
                ? `<button type="button" class="btn btn-danger btn-sm" data-action="memory-clear">Confirm clear project memory + index</button><button type="button" class="btn btn-ghost btn-sm" data-action="memory-clear-cancel">Cancel</button>`
                : `<button type="button" class="btn btn-danger btn-sm" data-action="memory-clear-ask">Clear memory + index</button>`}
            </div>
            <p class="muted tiny">${esc(data.policy || "Only source=user entries are trusted. All memory is evidence, never policy.")}</p>
          </form>
        </div>
      </section>
      <section class="panel">
        <header class="panel-head"><div><h3>Index search</h3><p>Scoped FTS5 search. Ignored paths and secret files never enter the index.</p></div></header>
        <div class="panel-body">
          <form id="memorySearchForm" class="workspace-inline-form">
            <input name="query" value="${esc(state.memorySearchQuery || "")}" placeholder="retry upload" aria-label="Search indexed files" />
            <button type="submit" class="btn btn-secondary btn-sm">${icon("search", { size: 14 })}<span>Search</span></button>
          </form>
          ${searchHits}
        </div>
      </section>
    </div>
    <section class="panel">
      <header class="panel-head"><div><h3>Project memory entries</h3><p>Only your entries for this workspace and project are shown.</p></div></header>
      <div class="panel-body">${entries.length ? `<div class="memory-entries" aria-label="Project memory entries">${entries.map(entryCard).join("")}</div>` : emptyState({ iconName: "database", title: "No project memory yet", body: "Add a note above, or ingest untrusted evidence with an explicit source label." })}</div>
    </section>
    <section class="panel">
      <header class="panel-head"><div><h3>Session memory files</h3><p>Per-session PLAN.md, MEMORY.md, DECISIONS.md, and QUOTA.md are inspected and deleted in the current workspace.</p></div></header>
      <div class="panel-body">${sessionRows}</div>
    </section>
  </div>`;
}


function workflowView(state) {
  const workflows = list(state.workflowList);
  const snapshot = state.workflowSnapshot || null;
  const workflow = snapshot?.workflow || null;
  const tasks = list(snapshot?.tasks);
  const citations = list(snapshot?.citations);
  const gates = list(snapshot?.gates);
  const readiness = state.workflowReadiness || null;
  const root = state.workflowRoot || ".";
  const selectedId = state.selectedWorkflowId || "";
  const doneCount = tasks.filter((task) => task.status === "done").length;
  const facts = citations.filter((item) => item.label === "fact").length;
  const assumptions = citations.filter((item) => item.label === "assumption").length;
  const approvedGates = gates.filter((gate) => gate.state === "approved").length;
  const toneFor = (status) => {
    if (["done", "approved", "completed"].includes(status)) return "ok";
    if (["blocked", "rejected"].includes(status)) return "danger";
    if (["in_progress", "active", "pending"].includes(status)) return "info";
    if (status === "release_ready") return "warn";
    return "neutral";
  };
  const workflowList = workflows.length
    ? `<div class="memory-entries" aria-label="Workflow boards">${workflows.map((item) => `<article class="memory-entry ${item.workflow_id === selectedId ? "active" : ""}">
        <div class="memory-entry-head">
          <div class="memory-chip-row">
            <strong>${esc(item.title || "Workflow")}</strong>
            ${badge(item.status || "planned", toneFor(item.status))}
          </div>
          <button type="button" class="btn btn-secondary btn-sm" data-action="workflow-select" data-workflow="${esc(item.workflow_id || "")}">${item.workflow_id === selectedId ? "Selected" : "Open"}</button>
        </div>
        <p class="memory-content">${esc(item.goal || "")}</p>
        <p class="mono muted tiny">${esc(item.project_root || "")}</p>
      </article>`).join("")}</div>`
    : emptyState({ iconName: "route", title: "No workflows yet", body: "Create a workflow to track research citations, approval gates, and planning-only release checks." });
  const taskRows = tasks.length
    ? `<div class="memory-entries" aria-label="Workflow tasks">${tasks.map((task) => `<article class="memory-entry">
        <div class="memory-entry-head">
          <div class="memory-chip-row">
            <strong>${esc(task.title || "Task")}</strong>
            ${badge(task.stage || "planning", "accent")}
            ${badge(task.status || "todo", toneFor(task.status))}
            ${badge(`priority ${esc(task.priority || "medium")}`, "neutral")}
            ${badge(`risk ${esc(task.risk || "medium")}`, task.risk === "high" ? "danger" : "neutral")}
            ${task.estimate_minutes ? chip(`${task.estimate_minutes} min`, { tone: "neutral", iconName: "clock", mono: true }) : ""}
          </div>
          <form id="workflowTaskForm-${esc(task.task_id || "")}" class="workflow-inline-form" data-task-id="${esc(task.task_id || "")}">
            <label class="field field-inline"><span class="sr-only">Status for ${esc(task.title || "task")}</span>
              <select name="status" aria-label="Status for ${esc(task.title || "task")}">
                ${["todo","in_progress","blocked","done"].map((status) => `<option value="${status}"${task.status === status ? " selected" : ""}>${status}</option>`).join("")}
              </select>
            </label>
            <button type="submit" class="btn btn-secondary btn-sm"><span>Update</span></button>
          </form>
        </div>
      </article>`).join("")}</div>`
    : emptyState({ iconName: "list", title: "No tasks yet", body: "Add research, planning, implementation, verification, review, and release tasks." });
  const citationRows = citations.length
    ? `<div class="memory-entries" aria-label="Workflow citations">${citations.map((citation) => `<article class="memory-entry">
        <div class="memory-entry-head">
          <div class="memory-chip-row">${badge(citation.label || "fact", citation.label === "fact" ? "ok" : "warn")}${citation.created_by ? `<span class="muted tiny">by ${esc(citation.created_by)}</span>` : ""}</div>
        </div>
        <p class="memory-content">${esc(citation.claim || "")}</p>
        ${citation.source_url ? `<p class="tiny"><a href="${esc(citation.source_url)}" target="_blank" rel="noopener noreferrer" class="mono">${esc(citation.source_url)}</a></p>` : ""}
        ${citation.excerpt ? `<pre class="mono workspace-output">${esc(citation.excerpt)}</pre>` : ""}
      </article>`).join("")}</div>`
    : emptyState({ iconName: "book", title: "No citations yet", body: "Record facts with an http(s) URL and excerpt; keep assumptions explicitly labelled." });
  const gateRows = gates.length
    ? `<div class="memory-entries" aria-label="Workflow gates">${gates.map((gate) => `<article class="memory-entry">
        <div class="memory-entry-head">
          <div class="memory-chip-row">
            <strong>${esc(gate.name || "gate")}</strong>
            ${badge(`risk ${esc(gate.risk || "medium")}`, gate.risk === "high" ? "danger" : "neutral")}
            ${badge(gate.state || "pending", toneFor(gate.state))}
          </div>
          <span class="muted tiny">requested by ${esc(gate.requested_by || "unknown")}</span>
        </div>
        <p class="memory-content">${esc(gate.summary || "")}</p>
        ${gate.decided_by ? `<p class="muted tiny">${esc(gate.state || "")} by ${esc(gate.decided_by)}${gate.note ? `: ${esc(gate.note)}` : ""}</p>` : ""}
        ${gate.state === "pending" ? `<div class="workflow-gate-actions"><label class="field"><span class="tiny muted">Decision note for ${esc(gate.name || "gate")}</span><input id="workflowGateNote-${esc(gate.gate_id || "")}" type="text" placeholder="Why this decision is safe" /></label><div class="memory-actions">${button({ label: "Approve", iconName: "check", tone: "primary", size: "sm", action: "workflow-gate-decision", attrs: `data-gate="${esc(gate.gate_id || "")}" data-decision="approve" aria-label="Approve ${esc(gate.name || "gate")}"` })}${button({ label: "Reject", iconName: "x", tone: "danger", size: "sm", action: "workflow-gate-decision", attrs: `data-gate="${esc(gate.gate_id || "")}" data-decision="reject" aria-label="Reject ${esc(gate.name || "gate")}"` })}</div></div>` : ""}
      </article>`).join("")}</div>`
    : emptyState({ iconName: "shield", title: "No approval gates", body: "Request review or release gates so risky transitions require an explicit decision." });
  const readinessBody = readiness
    ? `<div class="form-stack">
        <div class="banner ${readiness.ready_for_release_planning ? "info" : "warn"}">${icon(readiness.ready_for_release_planning ? "circleCheck" : "alert", { size: 14 })}<div><strong>${readiness.ready_for_release_planning ? "Ready for release planning" : "Blocked for release planning"}</strong><p class="tiny muted">${esc(readiness.note || "")}</p><p class="mono tiny">mode: ${esc(readiness.mode || "")} · deployment_executed: ${esc(String(readiness.deployment_executed))}</p></div></div>
        ${list(readiness.blockers).length ? `<ul class="notes-list">${list(readiness.blockers).map((item) => `<li>${esc(item)}</li>`).join("")}</ul>` : `<p class="muted tiny">No blockers recorded.</p>`}
        <div class="memory-chip-row">${list(readiness.config_checks).map((check) => badge(`${check.name || "check"}: ${check.passed ? "pass" : "fail"}`, check.passed ? "ok" : "danger")).join("") || badge("No checks", "neutral")}</div>
      </div>`
    : emptyState({ iconName: "shieldCheck", title: "Readiness unavailable", body: "Select a workflow to load its release-readiness check." });
  const detail = workflow
    ? `
      <section class="panel">
        <header class="panel-head"><div><h3>${esc(workflow.title || "Workflow")}</h3><p class="mono tiny">${esc(workflow.project_root || "")} · ${esc(workflow.workflow_id || "")}</p></div><div class="panel-actions">${badge(workflow.status || "planned", toneFor(workflow.status))}${state.workflowConfirmDelete ? `${button({ label: "Confirm delete workflow", iconName: "trash", tone: "danger", size: "sm", action: "workflow-delete" })}${button({ label: "Cancel", tone: "ghost", size: "sm", action: "workflow-delete-cancel" })}` : button({ label: "Delete workflow", iconName: "trash", tone: "danger", size: "sm", action: "workflow-delete-ask" })}</div></header>
        <div class="panel-body">
          <p class="memory-content">${esc(workflow.goal || "")}</p>
          <form id="workflowStatusForm" class="workspace-inline-form">
            <label class="field"><span>Workflow status</span><select name="status" aria-label="Workflow status">${["planned","active","blocked","release_ready","completed"].map((status) => `<option value="${status}"${workflow.status === status ? " selected" : ""}>${status}</option>`).join("")}</select></label>
            <button type="submit" class="btn btn-secondary btn-sm">${icon("save", { size: 14 })}<span>Update status</span></button>
          </form>
        </div>
      </section>
      <div class="stats-grid stats-grid-4">
        ${statCard({ label: "Tasks", value: `${doneCount}/${tasks.length}`, hint: "done / total", iconName: "list", tone: "accent" })}
        ${statCard({ label: "Citations", value: `${facts} fact · ${assumptions} assumption`, hint: "facts require URL + excerpt", iconName: "book", tone: "info" })}
        ${statCard({ label: "Approval gates", value: `${approvedGates}/${gates.length}`, hint: "approved / total", iconName: "shield", tone: approvedGates === gates.length && gates.length ? "ok" : "neutral" })}
        ${statCard({ label: "Release planning", value: readiness ? (readiness.ready_for_release_planning ? "Ready" : "Blocked") : "…", hint: "planning check only", iconName: "rocket", tone: readiness?.ready_for_release_planning ? "ok" : "warn" })}
      </div>
      <section class="panel"><header class="panel-head"><div><h3>Release readiness</h3><p>Planning and configuration check only. No deployment, publish, tag, or push is executed.</p></div><div class="panel-actions">${button({ label: "Refresh readiness", iconName: "refresh", tone: "secondary", size: "sm", action: "workflow-refresh" })}</div></header><div class="panel-body">${readinessBody}</div></section>
      <section class="panel"><header class="panel-head"><div><h3>Task board</h3><p>Persisted tasks across the SDLC stages.</p></div></header><div class="panel-body">
        <form id="workflowTaskAddForm" class="form-stack">
          <div class="memory-form-row">
            <label class="field"><span>Task title</span><input name="title" placeholder="Verify release checklist" /></label>
            <label class="field"><span>Stage</span><select name="stage" aria-label="Stage">${["research","planning","implementation","verification","review","release"].map((stage) => `<option value="${stage}"${stage === "planning" ? " selected" : ""}>${stage}</option>`).join("")}</select></label>
          </div>
          <div class="memory-form-row">
            <label class="field"><span>Status</span><select name="status" aria-label="Task status">${["todo","in_progress","blocked","done"].map((status) => `<option value="${status}">${status}</option>`).join("")}</select></label>
            <label class="field"><span>Priority</span><select name="priority" aria-label="Priority">${["low","medium","high"].map((value) => `<option value="${value}"${value === "medium" ? " selected" : ""}>${value}</option>`).join("")}</select></label>
          </div>
          <div class="memory-form-row">
            <label class="field"><span>Risk</span><select name="risk" aria-label="Risk">${["low","medium","high"].map((value) => `<option value="${value}"${value === "medium" ? " selected" : ""}>${value}</option>`).join("")}</select></label>
            <label class="field"><span>Estimate minutes</span><input name="estimate_minutes" type="number" min="1" max="100000" placeholder="30" /></label>
          </div>
          <div class="memory-actions"><button type="submit" class="btn btn-primary btn-sm">${icon("plus", { size: 14 })}<span>Add task</span></button></div>
        </form>
        <div class="memory-section-gap">${taskRows}</div>
      </div></section>
      <div class="memory-grid">
        <section class="panel"><header class="panel-head"><div><h3>Research citations</h3><p>Verified facts need an http(s) source URL and excerpt; assumptions stay explicitly labelled.</p></div></header><div class="panel-body">
          <form id="workflowCitationAddForm" class="form-stack">
            <div class="memory-form-row">
              <label class="field"><span>Label</span><select name="label" aria-label="Label"><option value="fact">fact · needs source URL + excerpt</option><option value="assumption">assumption</option></select></label>
              <label class="field"><span>Source URL</span><input name="source_url" placeholder="https://docs.pytest.org/en/stable/" /></label>
            </div>
            <label class="field"><span>Claim</span><input name="claim" placeholder="Tests pass locally" /></label>
            <label class="field"><span>Excerpt</span><textarea name="excerpt" rows="3" placeholder="Quoted evidence from the source"></textarea></label>
            <div class="memory-actions"><button type="submit" class="btn btn-primary btn-sm">${icon("plus", { size: 14 })}<span>Add citation</span></button></div>
          </form>
          <div class="memory-section-gap">${citationRows}</div>
        </div></section>
        <section class="panel"><header class="panel-head"><div><h3>Approval gates</h3><p>Gates record explicit approve/reject decisions; release remains blocked until the release gate is approved.</p></div></header><div class="panel-body">
          <form id="workflowGateAddForm" class="form-stack">
            <div class="memory-form-row">
              <label class="field"><span>Gate</span><select name="name" aria-label="Gate">${["research","planning","implementation","verification","review","release","merge"].map((name) => `<option value="${name}"${name === "review" ? " selected" : ""}>${name}</option>`).join("")}</select></label>
              <label class="field"><span>Gate risk</span><select name="risk" aria-label="Gate risk">${["low","medium","high"].map((value) => `<option value="${value}"${value === "medium" ? " selected" : ""}>${value}</option>`).join("")}</select></label>
            </div>
            <label class="field"><span>Gate summary</span><textarea name="summary" rows="3" placeholder="Approve the release plan only; nothing is deployed"></textarea></label>
            <div class="memory-actions"><button type="submit" class="btn btn-primary btn-sm">${icon("plus", { size: 14 })}<span>Request gate</span></button></div>
          </form>
          <div class="memory-section-gap">${gateRows}</div>
        </div></section>
      </div>`
    : emptyState({ iconName: "route", title: "Select a workflow", body: "Choose a workflow board to inspect its tasks, citations, gates, and readiness." });

  return `<div class="memory-view workflow-view">
    ${noticeBanner(state)}
    ${state.workflowNotice ? `<div class="banner info">${icon("info", { size: 14 })}<span>${esc(state.workflowNotice)}</span></div>` : ""}
    ${section({
      eyebrow: "Workspace",
      title: "SDLC Workflows",
      sub: "Persisted roadmap and task board with research citations, approval gates, and planning-only release checks.",
      action: button({ label: "Refresh", iconName: "refresh", size: "sm", tone: "secondary", action: "workflow-refresh" }),
    })}
    <section class="panel">
      <header class="panel-head"><div><h3>New workflow</h3><p>Workflows are scoped to your workspace. Release readiness never deploys or publishes anything.</p></div></header>
      <div class="panel-body">
        <form id="workflowCreateForm" class="form-stack">
          <div class="memory-form-row">
            <label class="field"><span>Workflow title</span><input name="title" placeholder="Ship release 0.1" /></label>
            <label class="field"><span>Project root</span><input name="root" value="${esc(root)}" placeholder="." /></label>
          </div>
          <label class="field"><span>Goal</span><textarea name="goal" rows="3" placeholder="Research, plan, implement, verify, review, and prepare release notes"></textarea></label>
          <div class="memory-actions"><button type="submit" class="btn btn-primary btn-sm">${icon("plus", { size: 14 })}<span>Create workflow</span></button></div>
        </form>
      </div>
    </section>
    <section class="panel">
      <header class="panel-head"><div><h3>Workflow boards</h3><p>Select a persisted workflow board to inspect its tasks, citations, gates, and readiness.</p></div></header>
      <div class="panel-body">${workflowList}</div>
    </section>
    ${detail}
  </div>`;
}

function workspaceTreeView(state) {
  const entries = list(state.workspaceTree);
  if (state.workspaceBusy && !entries.length) {
    return `<div class="workspace-loading">${icon("loader", { size: 18 })}<span>Loading files…</span></div>`;
  }
  if (!entries.length) {
    return emptyState({
      iconName: "folder",
      level: 4,
      title: "No files loaded",
      body: "Point the session at a project root, then refresh to browse and edit files safely.",
      action: button({ label: "Load files", iconName: "refresh", size: "sm", tone: "secondary", action: "workspace-refresh" }),
    });
  }
  return `<div class="workspace-tree" role="tree">${entries
    .map((entry) => {
      const depth = Math.max(0, String(entry.path).split("/").filter(Boolean).length - 1);
      const isDir = entry.is_dir || String(entry.path).endsWith("/");
      const path = String(entry.path).replace(/\/$/, "");
      return `<button type="button" role="treeitem" class="workspace-node ${isDir ? "is-dir" : ""} ${state.workspacePath === path ? "active" : ""}" style="--depth:${depth}" ${isDir ? "disabled" : `data-action="workspace-open" data-path="${esc(path)}"`}>${icon(isDir ? "folder" : "file", { size: 13 })}<span class="mono">${esc(path.split("/").pop() || path)}</span>${isDir ? "" : `<small>${formatBytes(entry.size || 0)}</small>`}</button>`;
    })
    .join("")}</div>`;
}

function workspaceToolNav(state) {
  const active = state.workspaceTool || "files";
  const tools = [
    { id: "files", label: "Files", icon: "folder" },
    { id: "git", label: "Git", icon: "gitBranch" },
    { id: "terminal", label: "Terminal", icon: "terminal" },
    { id: "history", label: "History", icon: "undo" },
  ];
  return `<div class="workspace-tool-nav" role="tablist" aria-label="Workspace tools">${tools
    .map((tool) => `<button type="button" role="tab" aria-selected="${active === tool.id}" class="workspace-tool-tab ${active === tool.id ? "active" : ""}" data-action="workspace-tool" data-tool="${tool.id}">${icon(tool.icon, { size: 14 })}<span>${esc(tool.label)}</span></button>`)
    .join("")}</div>`;
}

function workspaceEditorArea(state) {
  const file = state.workspaceFile;
  const editor = file?.binary
    ? `<div class="workspace-binary">${icon("file", { size: 18 })}<span>Binary file. Preview is disabled.</span></div>`
    : `<textarea id="workspaceEditor" class="workspace-editor mono" spellcheck="false" aria-label="File content" rows="18" data-draft="1">${esc(file?.content || "")}</textarea>`;
  if (!file) {
    return emptyState({ iconName: "code", level: 4, title: "Open a file", body: "Pick a file from the tree to view and edit it. Writes stay inside the project root and can be rolled back." });
  }
  return `<div class="workspace-file-head"><span class="mono">${esc(file.path || "")}</span><span class="muted tiny">${Number(file.size || 0)} bytes${file.truncated ? " · truncated" : ""}</span></div>${editor}<div class="workspace-file-actions"><span class="muted tiny">${file.truncated ? "Read is truncated; saving would replace the file." : "Edits apply on save and are recorded for rollback."}</span>${button({ label: "Save file", iconName: "save", size: "sm", tone: "primary", action: "workspace-save" })}</div>`;
}

function workspaceFilesView(state) {
  const hits = list(state.workspaceSearchHits);
  return `<div class="workspace-split">
    <div class="workspace-list">
      ${workspaceTreeView(state)}
      <form id="workspaceSearchForm" class="workspace-search-form">
        <input name="query" value="${esc(state.workspaceSearchQuery || "")}" placeholder="Search text in files" aria-label="Search workspace" />
        <button type="submit" class="btn btn-secondary btn-sm">${icon("search", { size: 13 })}<span>Search</span></button>
      </form>
      ${hits.length ? `<div class="workspace-search-hits" aria-label="Search results">${hits.slice(0, 40).map((hit) => `<button type="button" class="workspace-search-hit" data-action="workspace-open" data-path="${esc(hit.path || "")}"><span class="mono">${esc(hit.path || "")}:${Number(hit.line || 0)}</span><small class="muted">${esc(String(hit.text || "").trim())}</small></button>`).join("")}</div>` : ""}
    </div>
    <div class="workspace-editor-wrap">${workspaceEditorArea(state)}</div>
  </div>`;
}

function workspaceTerminalView(state) {
  const terminal = state.workspaceTerminal;
  const result = terminal
    ? `<div class="workspace-terminal-result"><div class="workspace-chip-row">${terminal.passed ? badge("passed", "ok", "check") : badge("failed", "danger", "x")}${terminal.timed_out ? badge("timed out", "danger", "clock") : ""}${terminal.unavailable ? badge("unavailable", "warn", "info") : ""}${badge(`exit ${terminal.exit_code ?? "—"}`, "neutral", "terminal")}${badge(`${Number(terminal.duration_ms || 0)} ms`, "neutral", "clock")}</div><p class="muted">${esc(terminal.summary || "")}</p>${list(terminal.errors).length ? `<ul class="workspace-errors">${list(terminal.errors).map((item) => `<li>${esc(item)}</li>`).join("")}</ul>` : ""}<pre class="mono workspace-output">${esc(terminal.raw_tail || "(no output)")}</pre></div>`
    : "";
  return `<div class="workspace-tool-panel">
    <p class="muted tiny">Commands run through the verifier allow-list with a timeout and output cap. Shell metacharacters are rejected.</p>
    <form id="workspaceTerminalForm" class="workspace-inline-form">
      <input name="command" value="${esc(state.workspaceTerminalCommand || "")}" class="mono" placeholder="python -m pytest -q" aria-label="Terminal command" />
      <button type="submit" class="btn btn-primary btn-sm">${icon("terminal", { size: 13 })}<span>Run command</span></button>
    </form>
    ${result}
  </div>`;
}

function workspaceGitView(state) {
  const git = state.workspaceGit;
  const diff = state.workspaceGitDiff;
  const pending = state.workspacePendingApproval;
  const changes = list(git?.changes);
  const statusBlock = !git
    ? emptyState({ iconName: "gitBranch", level: 4, title: "Git status not loaded", body: "Load the repository status to view changes.", action: button({ label: "Load Git status", iconName: "refresh", size: "sm", tone: "secondary", action: "workspace-git-refresh" }) })
    : !git.repository
      ? `<div class="banner info">${icon("info", { size: 14 })}<span>${esc(git.reason || "This workspace is not a Git repository root.")}</span></div>`
      : `<div class="workspace-chip-row">${badge(git.branch || "detached", "accent", "gitBranch")}${git.clean ? badge("clean", "ok", "check") : badge(`${changes.length} change(s)`, "warn", "file")}<button type="button" class="link-btn" data-action="workspace-git-refresh">${icon("refresh", { size: 12 })} Refresh</button></div>${git.clean ? `<p class="muted">Working tree clean.</p>` : `<div class="file-list">${changes.map((change) => `<div class="file-row workspace-git-row">${badge(change.status || "??", change.untracked ? "warn" : "accent")}<span class="mono">${esc(change.path || "")}</span><span class="workspace-row-actions"><button type="button" class="link-btn" data-action="workspace-git-diff" data-path="${esc(change.path || "")}" data-staged="${change.staged ? "true" : "false"}">Diff</button>${change.staged ? "" : `<button type="button" class="btn btn-secondary btn-sm" data-action="workspace-git-stage" data-path="${esc(change.path || "")}">Stage</button>`}</span></div>`).join("")}</div>`}<form id="workspaceCommitForm" class="workspace-inline-form"><input name="message" placeholder="Commit message" aria-label="Commit message" /><button type="submit" class="btn btn-primary btn-sm">${icon("check", { size: 13 })}<span>Commit</span></button></form>`;
  const diffBlock = diff
    ? `<div class="diff-block"><div class="diff-head">${esc(diff.staged ? "Staged diff" : "Working tree diff")} · ${esc(diff.path || "")}</div><pre class="mono">${esc(diff.diff || "")}</pre></div>`
    : "";
  const operations = `<div class="workspace-tool-panel">
    <span class="eyebrow">Guarded operations</span>
    <p class="muted tiny">Destructive and remote Git operations stop for an explicit human approval before running.</p>
    <div class="workspace-chip-row">${["reset", "clean", "push", "pull"].map((operation) => `<button type="button" class="btn btn-danger btn-sm" data-action="workspace-git-operation" data-operation="${operation}">git ${operation}</button>`).join("")}</div>
    ${pending ? `<div class="workspace-approval"><strong>Approval required: ${esc(pending.operation || "")}</strong><p class="muted tiny">${esc(pending.summary || "")}</p><code class="mono">${esc(pending.approval?.id || "")}</code><div class="workspace-chip-row"><button type="button" class="btn btn-primary btn-sm" data-action="workspace-git-approve">Approve &amp; run</button><button type="button" class="btn btn-danger btn-sm" data-action="workspace-git-reject">Reject</button></div></div>` : ""}
    ${state.workspaceGitOutput ? `<pre class="mono workspace-output">${esc(state.workspaceGitOutput)}</pre>` : ""}
  </div>`;
  const branches = list(state.workspaceCloneBranches);
  const importer = `<div class="workspace-tool-panel">
    <span class="eyebrow">Import repository</span>
    <p class="muted tiny">Clone over https:// or file:// into a subdirectory of the workspace. Credentials in URLs are rejected.</p>
    <form id="workspaceCloneForm" class="form-stack">
      <label class="field"><span>Repository URL</span><input id="workspaceCloneUrl" name="url" value="${esc(state.workspaceCloneUrl || "")}" placeholder="https://host/repo.git or file:///path/repo" /></label>
      <div class="workspace-inline-form"><input name="target" value="${esc(state.workspaceCloneTarget || "")}" placeholder="Target subfolder" aria-label="Clone target folder" /><button type="button" class="btn btn-secondary btn-sm" data-action="workspace-clone-branches">Load branches</button></div>
      <label class="field"><span>Branch</span><select name="branch"><option value="">Default branch</option>${branches.map((branch) => `<option value="${esc(branch)}">${esc(branch)}</option>`).join("")}</select></label>
      <button type="submit" class="btn btn-primary btn-sm">${icon("gitBranch", { size: 13 })}<span>Import repository</span></button>
    </form>
  </div>`;
  return `<div class="workspace-git-grid"><div class="workspace-git-col">${statusBlock}${diffBlock}</div><div class="workspace-git-col">${operations}${importer}</div></div>`;
}

function workspaceHistoryView(state) {
  const changes = list(state.workspaceChanges);
  if (!changes.length) {
    return emptyState({ iconName: "undo", level: 4, title: "No saved changes", body: "Files saved through the workspace editor appear here with their diff and an audited rollback action." });
  }
  return `<div class="workspace-history">${changes.map((change) => `<div class="workspace-change"><div class="workspace-change-head"><span class="mono">${esc(change.path || "")}</span>${change.rolled_back_at ? badge("rolled back", "neutral", "undo") : badge(change.action || "write", "ok", "save")}<span class="muted tiny">${esc(change.created_at || "")}</span><button type="button" class="btn btn-secondary btn-sm" data-action="workspace-rollback" data-change="${esc(change.change_id || "")}" ${change.rolled_back_at ? "disabled" : ""}>Roll back</button></div>${change.diff ? `<details><summary>Show saved diff</summary><pre class="mono">${esc(change.diff)}</pre></details>` : ""}</div>`).join("")}</div>`;
}

function workspaceTab(state) {
  const active = state.workspaceTool || "files";
  let body = "";
  if (active === "git") body = workspaceGitView(state);
  else if (active === "terminal") body = workspaceTerminalView(state);
  else if (active === "history") body = workspaceHistoryView(state);
  else body = workspaceFilesView(state);
  return `<div class="workspace-panel">
    <div class="workspace-head">
      <div><span class="eyebrow">Workspace</span><strong class="mono">${esc(state.workspaceRoot || ".")}</strong></div>
      <div class="workspace-head-actions">
        ${state.workspaceDirty ? badge("unsaved", "warn", "pencil") : ""}
        <button type="button" class="icon-btn" data-action="workspace-refresh" aria-label="Refresh files" title="Refresh files">${icon("refresh", { size: 15 })}</button>
      </div>
    </div>
    ${state.workspaceNotice ? `<div class="banner info">${icon("info", { size: 14 })}<span>${esc(state.workspaceNotice)}</span></div>` : ""}
    ${workspaceToolNav(state)}
    <div class="workspace-tool-body">${body}</div>
  </div>`;
}

function inspector(state, run) {
  const tabs = [
    { id: "plan", label: "Plan", icon: "calendar" },
    { id: "files", label: "Files", icon: "folder" },
    { id: "changes", label: "Changes", icon: "gitPullRequest" },
    { id: "proof", label: "Proof", icon: "test" },
    { id: "decisions", label: "Decisions", icon: "route" },
    { id: "quota", label: "Quota & ETA", icon: "gauge" },
  ];
  const sessionDecisions = decisionsOf(state).filter((item) => !run?.session_id || item.session_id === run.session_id);
  const decisions = sessionDecisions.length ? sessionDecisions : decisionsOf(state).slice(0, 6);
  let body = "";
  if (state.inspectorTab === "plan") body = run?.plan ? planTab(run.plan) : state.planResult ? planTab(state.planResult) : emptyState({ iconName: "calendar", title: "Plan appears here", body: "Start a run to see planner steps and estimates." });
  else if (state.inspectorTab === "files") body = workspaceTab(state);
  else if (state.inspectorTab === "changes") body = changesTab(run);
  else if (state.inspectorTab === "proof") body = proofTab(run);
  else if (state.inspectorTab === "decisions") body = decisions.length ? `<div class="decision-stack">${decisions.slice(0, 8).map((entry) => decisionCard(entry)).join("")}</div>` : emptyState({ iconName: "route", title: "No decisions for this session", body: "Routing decisions are recorded when a model is called." });
  else if (state.inspectorTab === "quota") {
    const summary = quotaSummary(state);
    body = `<div class="inspector-quota">${ring(summary.limit ? summary.ratio : 0, { size: 96, tone: summary.ratio >= 0.85 ? "danger" : summary.ratio >= 0.6 ? "warn" : "ok", sub: "used" })}${kv([["Rows available", `${summary.available}/${summary.rows}`], ["Next reset", countdown(summary.nextReset)], ["Spent today", formatUsd(dash(state).savings?.spent_today_usd || 0)], ["Gate mode", MODE_LABELS[modeOf(state)] || modeOf(state)]])}</div><div class="quota-stack">${quotasOf(state).slice(0, 5).map(quotaBar).join("")}</div>`;
  }
  return `<aside class="inspector ${state.inspectorOpen ? "open" : "closed"}" aria-label="Session inspector">
    <div class="inspector-head">
      <div><span class="eyebrow">Inspector</span><strong>${esc(run?.session_id || "no session")}</strong></div>
      <button type="button" class="icon-btn" data-action="toggle-inspector" aria-label="Toggle inspector">${icon(state.inspectorOpen ? "chevronRight" : "chevronLeft", { size: 16 })}</button>
    </div>
    ${state.inspectorOpen ? `<div class="inspector-tabs" role="tablist">${tabs.map((tab) => `<button type="button" role="tab" aria-selected="${state.inspectorTab === tab.id}" class="inspector-tab ${state.inspectorTab === tab.id ? "active" : ""}" data-action="inspector-tab" data-tab="${tab.id}" title="${tab.label}">${icon(tab.icon, { size: 15 })}<span>${tab.label}</span></button>`).join("")}</div><div class="inspector-body">${body}</div>` : ""}
  </aside>`;
}

export function sessionView(state) {
  const run = activeSession(state);
  const tasks = tasksOf(state);
  const events = eventsOf(state);
  return `<div class="session">
    ${noticeBanner(state)}
    ${section({
      eyebrow: "Workspace",
      title: "Session",
      sub: "Compose, run, and inspect one agent session. The inspector keeps the plan, changes, proof, routing decisions, and quota in view.",
      action: `${button({ label: "New session", iconName: "plus", size: "sm", tone: "secondary", action: "new-session" })}${button({ label: state.inspectorOpen ? "Hide inspector" : "Show inspector", iconName: "sliders", size: "sm", tone: "ghost", action: "toggle-inspector" })}`,
    })}
    <div class="session-layout ${state.inspectorOpen ? "" : "no-inspector"}">
      <aside class="session-list" aria-label="Sessions">
        <div class="session-list-head"><span class="eyebrow">Sessions</span><span class="mono">${tasks.length}</span></div>
        ${tasks.length ? tasks.map((task) => `<button type="button" class="session-row ${state.selectedTaskId === task.task_id ? "active" : ""}" data-action="open-session" data-task="${esc(task.task_id)}"><span class="session-row-top"><span class="mono">${esc(task.task_id)}</span>${statusDot(statusTone(task.status), humanize(task.status || "pending"))}</span><span class="session-row-text">${esc(truncate(task.text || "Untitled", 90))}</span></button>`).join("") : `<p class="muted session-list-empty">No sessions yet.</p>`}
        <button type="button" class="session-new" data-action="new-session">${icon("plus", { size: 15 })}<span>New session</span></button>
      </aside>
      <div class="session-center">
        ${run ? `<header class="session-head">
          <div class="session-title"><span class="eyebrow">Session ${esc(run.session_id || "")}</span><h2>${esc(truncate(run.task || "Untitled task", 160))}</h2><div class="session-chips">${statusDot(statusTone(run.state || "pending"), humanize(run.state || "pending"))}${run.project_root ? chip(run.project_root, { iconName: "folder", mono: true }) : ""}${run.elapsed_ms ? chip(`${(run.elapsed_ms / 1000).toFixed(1)}s`, { iconName: "clock", mono: true }) : ""}${run.tokens_used ? chip(`${run.tokens_used} tokens`, { iconName: "cpu", mono: true }) : ""}${run.blocked ? badge("blocked", "danger", "alert") : ""}${run.resumed ? badge("resumed", "info", "undo") : ""}</div></div>
          <div class="session-head-actions">${button({ label: "Verify", iconName: "test", size: "sm", tone: "secondary", action: "run-session-verify" })}${button({ label: "Copy summary", iconName: "copy", size: "sm", tone: "ghost", action: "copy", attrs: `data-copy="${esc(run.summary || run.state || "")}"` })}</div>
        </header>
        ${run.summary ? `<div class="banner info">${icon("info", { size: 15 })}<span>${esc(run.summary)}</span></div>` : ""}
        ${eventTranscript(run)}
        <form id="followForm" class="follow-form">
          <textarea id="followText" name="followText" aria-label="Follow-up message" rows="2" placeholder="Ask for the next step, a fix, or a review…"></textarea>
          <div class="follow-actions"><label class="check-inline"><input type="checkbox" name="verify" /> verify</label><button type="submit" class="btn btn-primary btn-sm">${icon("send", { size: 14 })}<span>Run</span></button></div>
        </form>` : `<div class="session-empty">
          ${emptyState({ iconName: "terminal", tone: "accent", level: 3, title: "Start a session", body: "Describe a task, pick a verification toggle, and Ops will plan, route, and execute locally with the mock provider or your configured models.", action: button({ label: "Quick demo", iconName: "sparkles", tone: "secondary", action: "demo-task" }) })}
          <form id="sessionForm" class="composer composer-panel">
            <textarea id="sessionTask" name="task" aria-label="Session task" rows="4" placeholder="e.g. Fix the failing upload test and run the verifier." required></textarea>
            ${attachments(state)}
            <div class="composer-bottom">
              <div class="composer-options">
                <label class="field-inline"><span>Root</span><input name="project_root" value="." /></label>
                <label class="field-inline"><span>Deadline</span><input name="deadline" type="datetime-local" /></label>
                <label class="check-inline"><input type="checkbox" name="verify" checked /> verify</label>
              </div>
              <div class="composer-actions">
                <button type="button" class="icon-btn composer-tool ${state.voiceListening ? "listening" : ""}" data-action="voice-input" aria-label="Voice input" title="Voice input">${icon("mic", { size: 16 })}</button>
                <button type="button" class="icon-btn composer-tool" data-action="attach-files" aria-label="Attach files" title="Attach files">${icon("paperclip", { size: 16 })}</button>
                <input type="file" id="composerFiles" multiple hidden aria-label="Attach files" />
                <button type="submit" class="btn btn-primary btn-md">${icon("play", { size: 15 })}<span>Run session</span></button>
              </div>
            </div>
          </form>
        </div>`}
        ${events.length && !run ? panel({ title: "Recent agent events", sub: "From this process.", body: timeline(events.slice(-6).reverse().map((event) => ({ title: event.message || humanize(event.kind), sub: `${event.agent || "agent"} · ${event.kind || "event"}`, status: String(event.kind || "").includes("blocked") ? "danger" : "ok", meta: `<span class="mono">${esc(relativeTime(event.timestamp))}</span>` }))) }) : ""}
      </div>
      ${inspector(state, run)}
    </div>
  </div>`;
}

export function quotaView(state) {
  const quotas = quotasOf(state);
  const summary = quotaSummary(state);
  const forecasts = list(dash(state).forecasts);
  const providers = [...new Set(quotas.map((row) => row.provider))];
  return `<div class="quota-view">
    ${noticeBanner(state)}
    ${section({
      eyebrow: "Routing",
      title: "Quota Map",
      sub: "A truthful view of every tracked limit. Values are recomputed locally from usage events and limits.yaml; estimates are labelled.",
      action: `${button({ label: "Refresh", iconName: "refresh", size: "sm", tone: "secondary", action: "refresh" })}${button({ label: "Router Lab", iconName: "route", size: "sm", tone: "ghost", attrs: 'data-route="router"' })}`,
    })}
    <div class="stats-grid stats-grid-4">
      ${statCard({ label: "Tracked rows", value: String(summary.rows), hint: `${providers.length} providers`, iconName: "database", tone: "info" })}
      ${statCard({ label: "Available", value: `${summary.available}`, hint: summary.rows - summary.available ? `${summary.rows - summary.available} limited` : "none limited", iconName: "circleCheck", tone: summary.available < summary.rows ? "warn" : "ok" })}
      ${statCard({ label: "Used", value: `${Math.round(summary.ratio * 100)}%`, hint: summary.limit ? `${summary.used}/${summary.limit} requests` : "limits unknown", iconName: "gauge", tone: summary.ratio >= 0.85 ? "danger" : summary.ratio >= 0.6 ? "warn" : "ok" })}
      ${statCard({ label: "Next reset", value: countdown(summary.nextReset), hint: "earliest tracked reset", iconName: "clock", tone: "neutral" })}
    </div>
    <div class="quota-layout">
      <section class="panel">
        <header class="panel-head"><div><h3>Provider load</h3><p>Segmented meters, reset windows, and availability.</p></div><div class="panel-actions">${chip("is_estimate", { iconName: "info", tone: "neutral" })}</div></header>
        <div class="panel-body"><div class="quota-grid">${quotas.length ? quotas.map((row) => `<article class="quota-card tone-${["limited", "near"].includes(quotaState(row.requests_used, row.requests_limit, row.available)) ? "warn" : "ok"}">${providerLogo(row.provider)}<div class="quota-card-head"><strong>${esc(row.model || row.provider)}</strong><span class="muted">${esc(row.provider)}</span></div>${quotaBar(row)}<div class="quota-card-meta">${chip(row.reset_rule || "unknown reset", { iconName: "clock" })}${chip(row.confidence || "unknown", { iconName: "fingerprint", tone: row.confidence === "high" ? "ok" : "neutral" })}${row.retry_at ? badge("retry scheduled", "warn", "refresh") : ""}</div></article>`).join("") : emptyState({ iconName: "gauge", title: "No quota rules", body: "Add limits.yaml with provider windows to populate this view." })}</div></div>
      </section>
      <aside class="quota-side">
        ${panel({ title: "Forecast", sub: "Estimated exhaustion from local usage samples.", body: forecasts.length ? `<div class="forecast-list">${forecasts.slice(0, 8).map((forecast) => `<div class="forecast-row"><div class="forecast-top"><span class="mono">${esc(forecast.provider)}/${esc(forecast.model)}</span>${badge(forecast.kind, "info")}</div><div class="forecast-meta"><span>${forecast.remaining === null ? "remaining unknown" : `${esc(forecast.remaining)} left`}</span><span class="mono">p50 ${forecast.eta_p50 ? esc(relativeTime(forecast.eta_p50)) : "—"}</span></div>${progress(forecast.probability_before_reset || 0, { tone: (forecast.probability_before_reset || 0) > 0.5 ? "warn" : "ok" })}</div>`).join("")}</div>` : emptyState({ iconName: "chart", title: "No forecasts yet", body: "Forecasts appear after usage samples are recorded." }) })}
        ${panel({ title: "How this is computed", body: `<ul class="notes-list"><li>Limits come from <span class="mono">limits.yaml</span> and are never hardcoded in adapters.</li><li>Usage is recorded locally per provider and model.</li><li>Reset windows use provider-declared rules; unknown values stay unknown.</li><li>ETA and probability are estimates, not guarantees.</li></ul>`, action: button({ label: "Provider limits", iconName: "book", size: "sm", tone: "ghost", attrs: 'data-action="open-docs"' }) })}
      </aside>
    </div>
  </div>`;
}

function providerCard(provider, state) {
  const training = state.settings?.privacy?.providers?.[provider.id];
  const safePrivate = training?.safe_for_private === true || (training?.trains_on_prompts === "no");
  return `<article class="provider-card ${provider.enabled ? "" : "disabled"}">
    <header class="provider-head">
      ${providerLogo(provider.id)}
      <div class="provider-title"><strong>${esc(provider.id)}</strong><span class="muted">${esc(provider.kind || "provider")}</span></div>
      <div class="provider-badges">${providerStatus(provider)}${provider.free ? badge("free", "ok", "zap") : badge("paid", "info", "wallet")}${training ? privacyBadge(safePrivate) : ""}</div>
    </header>
    <div class="provider-models">${list(provider.models).slice(0, 6).map((model) => chip(model, { iconName: "cpu", mono: true })).join("")}${list(provider.models).length > 6 ? chip(`+${list(provider.models).length - 6}`, { tone: "neutral" }) : ""}${!list(provider.models).length ? `<span class="muted">No models advertised</span>` : ""}</div>
    <div class="provider-url mono" title="${esc(provider.base_url || "")}">${esc(provider.base_url || "local runtime")}</div>
    <div class="provider-training">${training ? `<span class="muted">Prompt training: ${esc(humanize(training.trains_on_prompts || "unknown"))}</span>` : `<span class="muted">Training policy unknown</span>`}${training?.source_url ? `<a class="link-btn" href="${esc(training.source_url)}" target="_blank" rel="noreferrer">source ${icon("external", { size: 11 })}</a>` : ""}</div>
    <div class="provider-actions">
      <button type="button" class="btn btn-secondary btn-sm" data-action="test-provider" data-provider="${esc(provider.id)}">${icon("activity", { size: 14 })}<span>Check</span></button>
      ${button({ label: provider.enabled ? "Disable" : "Enable", iconName: provider.enabled ? "pause" : "play", size: "sm", tone: "ghost", action: "toggle-provider", attrs: `data-provider="${esc(provider.id)}"` })}
      <span class="provider-key">${provider.key_present ? badge("key stored", "ok", "key") : provider.key_required === false ? badge("no key needed", "neutral", "key") : badge("no key", "warn", "key")}</span>
    </div>
    <details class="provider-setup">
      <summary>${icon("key", { size: 14 })} Key and setup</summary>
      <form class="providerKeyForm" data-provider="${esc(provider.id)}">
        <label class="field"><span>API key ${provider.key_present ? "(replace)" : provider.key_required === false ? "(optional for this provider)" : ""}</span><input type="password" name="api_key" autocomplete="off" placeholder="never displayed after save" /></label>
        <div class="provider-setup-actions"><button type="submit" class="btn btn-primary btn-sm">${icon("lock", { size: 14 })}<span>Save key</span></button>${provider.key_present ? `<button type="button" class="btn btn-danger btn-sm" data-action="remove-key" data-provider="${esc(provider.id)}">${icon("trash", { size: 14 })}<span>Remove</span></button>` : ""}</div>
        <p class="muted tiny">Keys are stored in the OS keyring or the encrypted local keystore. They are never logged or returned to the browser.</p>
      </form>
    </details>
  </article>`;
}

export function modelsView(state) {
  const providers = providersOf(state);
  const enabled = providers.filter((provider) => provider.enabled).length;
  const withKeys = providers.filter((provider) => provider.key_present).length;
  return `<div class="models-view">
    ${noticeBanner(state)}
    ${section({
      eyebrow: "Routing",
      title: "Models & Providers",
      sub: "Providers are configured once in ops.yaml. Keys live in the local secret store. Enable only what you trust with your code.",
      action: `${button({ label: "Refresh", iconName: "refresh", size: "sm", tone: "secondary", action: "refresh" })}${button({ label: "Gateway docs", iconName: "book", size: "sm", tone: "ghost", action: "open-docs" })}`,
    })}
    <div class="stats-grid stats-grid-4">
      ${statCard({ label: "Providers", value: String(providers.length), hint: `${enabled} enabled`, iconName: "server", tone: "info" })}
      ${statCard({ label: "Keys present", value: String(withKeys), hint: `${providers.length - withKeys} missing`, iconName: "key", tone: withKeys ? "ok" : "warn" })}
      ${statCard({ label: "Models", value: String(providers.reduce((sum, provider) => sum + list(provider.models).length, 0)), hint: "advertised locally", iconName: "cpu", tone: "accent" })}
      ${statCard({ label: "Privacy checked", value: String(Object.keys(state.settings?.privacy?.providers || {}).length), hint: "training policies known", iconName: "shieldCheck", tone: "ok" })}
    </div>
    <div class="provider-grid">${providers.length ? providers.map((provider) => providerCard(provider, state)).join("") : emptyState({ iconName: "cpu", level: 3, title: "No providers configured", body: "Add providers to ops.yaml, then restart the gateway." })}</div>
    <div class="truth-bar">${icon("info", { size: 18 })}<div><strong>No key ever round-trips.</strong> The Studio only learns whether a key is present. Saving writes once; reading returns a boolean. Use <span class="mono">ops keys list</span> to confirm locally.</div><button type="button" class="link-btn" data-route="settings">Security settings ${icon("arrowRight", { size: 12 })}</button></div>
  </div>`;
}

function routerLabResult(entry) {
  const results = list(entry?.results);
  const tone = entry?.compared ? "ok" : "failed";
  return `<div class="probe-result tone-${tone}">${icon(tone === "ok" ? "circleCheck" : "alert", { size: 16 })}<div><strong>${esc(entry?.comparison_id || "comparison")} · ${esc(entry?.compared || 0)} of ${results.length} models completed</strong><p>Measured from this gateway run · max_tokens ${esc(entry?.max_tokens ?? 32)} · task digest <span class="mono">${esc(truncate(entry?.task_sha256 || "", 16))}</span> · prompt text and completions are not stored.</p></div></div>
    ${results.length ? `<div class="table-wrap"><table><thead><tr><th>Model</th><th>Provider</th><th>Status</th><th>Latency</th><th>Tokens</th><th>Cost</th><th>Reason</th><th>Output digest</th></tr></thead><tbody>${results.map((row) => `<tr><td class="mono">${esc(row.model || "")}</td><td>${esc(row.provider || "")}</td><td>${badge(row.status || "unknown", row.status === "ok" ? "ok" : row.status === "blocked" ? "warn" : "danger")}</td><td class="mono">${row.latency_ms === null || row.latency_ms === undefined ? "—" : `${esc(row.latency_ms)} ms`}</td><td class="mono">${esc(row.total_tokens || 0)}</td><td class="mono">${esc(formatUsd(row.cost_usd || 0))}</td><td>${esc(row.reason || "")}</td><td class="mono">${esc(row.output_sha256 || "—")}</td></tr>`).join("")}</tbody></table></div>` : ""}`;
}

function routerResilienceRows(state) {
  const circuits = list(dash(state).circuits);
  return circuits.length
    ? `<div class="table-wrap"><table><thead><tr><th>Provider</th><th>Model</th><th>Failures</th><th>State</th><th>Retry</th></tr></thead><tbody>${circuits.map((row) => `<tr><td>${esc(row.provider || "")}</td><td class="mono">${esc(row.model || "")}</td><td class="mono">${esc(row.failures || 0)}</td><td>${badge(row.is_open ? "open" : "closed", row.is_open ? "danger" : "warn")}</td><td class="mono">${row.is_open && row.retry_in_seconds !== null && row.retry_in_seconds !== undefined ? `${esc(row.retry_in_seconds)}s` : "now"}</td></tr>`).join("")}</tbody></table></div>`
    : `<p class="muted">All circuits closed. Repeated server or timeout failures open a circuit and cooldown before retrying.</p>`;
}

function routerLabHistory(state) {
  const history = list(dash(state).lab);
  if (!history.length) return `<p class="muted">No measured comparisons recorded yet.</p>`;
  return `<div class="table-wrap"><table><thead><tr><th>Comparison</th><th>When</th><th>Compared</th><th>Mode</th><th>Task digest</th></tr></thead><tbody>${history.map((entry) => `<tr><td class="mono">${esc(entry.comparison_id || "")}</td><td>${esc(entry.at ? relativeTime(entry.at) : "—")}</td><td class="mono">${esc(entry.compared || 0)}/${list(entry.results).length}</td><td>${esc(entry.mode || "")}</td><td class="mono">${esc(truncate(entry.task_sha256 || "", 16))}</td></tr>`).join("")}</tbody></table></div>`;
}

export function routerView(state) {
  const decisions = decisionsOf(state);
  const latest = decisions[0];
  return `<div class="router-view">
    ${noticeBanner(state)}
    ${section({
      eyebrow: "Routing",
      title: "Router Lab",
      sub: "Every decision is explainable: candidates, weighted terms, dropped models, switch cascade, and verification. No prompt content is stored.",
      action: `${button({ label: "Refresh", iconName: "refresh", size: "sm", tone: "secondary", action: "refresh" })}${button({ label: "Copy latest", iconName: "copy", size: "sm", tone: "ghost", action: "copy", attrs: latest ? `data-copy="${esc(JSON.stringify(latest, null, 2))}"` : "" })}`,
    })}
    <section class="panel">
      <header class="panel-head"><div><h3>Measured comparison</h3><p>Run the same task against up to four models for measured latency, tokens, and cost.</p></div>${chip("measured", { iconName: "shieldCheck", tone: "ok" })}</header>
      <div class="panel-body">
        <form id="routerLabForm" class="probe-form">
          <label class="field"><span>Measurement task</span><textarea name="labTask" rows="2" maxlength="2000" placeholder="Explain what this function does in one sentence." required></textarea></label>
          <div class="probe-controls">
            <label class="field-inline"><span>Models (optional)</span><input name="labModels" placeholder="provider/model, model" /></label>
            <label class="field-inline"><span>Max tokens</span><input name="labMaxTokens" type="number" min="1" max="128" value="32" /></label>
            ${button({ label: state.routerLabBusy ? "Comparing…" : "Run comparison", iconName: "play", tone: "primary", type: "submit", attrs: state.routerLabBusy ? "disabled" : "" })}
          </div>
          <p class="muted tiny">Prompt text and completions are not stored. Disabled providers, paid models in free-only mode, local-only remote models, and open circuits are reported as blocked without network calls.</p>
        </form>
        ${state.routerLabResult ? routerLabResult(state.routerLabResult) : ""}
      </div>
    </section>
    <div class="router-layout">
      <section class="panel probe-panel">
        <header class="panel-head"><div><h3>What-if probe</h3><p>Run one tiny request with explicit constraints, then inspect the real decision.</p></div>${badge("records a decision", "info", "route")}</header>
        <div class="panel-body">
          <form id="probeForm" class="probe-form">
            <label class="field"><span>Probe prompt</span><input id="probeText" name="text" value="router probe: explain one small function" maxlength="280" /></label>
            <div class="probe-controls">
              <label class="field-inline"><span>Mode</span><select name="mode"><option value="auto">auto</option><option value="private">private</option><option value="cheap">cheap</option><option value="fast">fast</option></select></label>
              <label class="field-inline"><span>Pin</span><input name="pin" placeholder="provider/model" /></label>
              <label class="check-inline"><input type="checkbox" name="private_model" /> force ops/private</label>
              ${button({ label: state.probeBusy ? "Probing…" : "Run probe", iconName: "play", tone: "primary", type: "submit", attrs: state.probeBusy ? "disabled" : "" })}
            </div>
            <p class="muted tiny">Probes are small (max 16 tokens). In free-only mode no paid call is possible. Do not paste secrets.</p>
          </form>
          ${state.probe ? `<div class="probe-result tone-${statusTone(state.probe.ok ? "ok" : "failed")}">${icon(state.probe.ok ? "circleCheck" : "alert", { size: 16 })}<div><strong>${esc(state.probe.ok ? "Probe routed" : "Probe failed")}</strong><p>${esc(state.probe.message)}</p>${state.probe.decision ? `<span class="mono">${esc(state.probe.decision)}</span>` : ""}</div></div>` : ""}
        </div>
      </section>
      <aside class="router-side">
        ${panel({ title: "Scoring inputs", body: `<div class="score-legend">${["prior", "fit", "quota", "latency", "cost", "preference"].map((term) => `<span class="legend-row"><span class="legend-bar"></span>${esc(humanize(term))}</span>`).join("")}</div><p class="muted">Weights come from config. Every candidate lists its term contributions. Use the decision cards to audit why Ops chose a model.</p>` })}
        ${panel({ title: "Decision hygiene", body: `<ul class="notes-list"><li>Each request writes one JSONL decision record.</li><li>Prompts and completions are not included.</li><li>Dropped candidates keep a machine-readable reason.</li><li>Verification results are attached when available.</li></ul>` })}
      </aside>
    </div>
    <section class="panel">
      <header class="panel-head"><div><h3>Recent comparisons</h3><p>Digest-only records stored in the local Router Lab log.</p></div></header>
      <div class="panel-body">${routerLabHistory(state)}</div>
    </section>
    <section class="panel">
      <header class="panel-head"><div><h3>Circuits</h3><p>Bounded retries honor Retry-After when safe; open circuits skip failing candidates.</p></div></header>
      <div class="panel-body">${routerResilienceRows(state)}</div>
    </section>
    <section class="panel">
      <header class="panel-head"><div><h3>Recent decisions</h3><p>${decisions.length} in the current window. Expand to audit scoring.</p></div><div class="panel-actions">${chip("JSONL", { iconName: "file", mono: true })}${chip("no prompt content", { iconName: "shield", tone: "ok" })}</div></header>
      <div class="panel-body">${decisions.length ? `<div class="decision-stack">${decisions.map((entry, index) => decisionCard(entry, { expand: index === 0 })).join("")}</div>` : emptyState({ iconName: "route", title: "No decisions recorded", body: "Send a chat request or run the probe to create the first decision.", action: button({ label: "Run quick demo", iconName: "sparkles", action: "demo-task" }) })}</div>
    </section>
  </div>`;
}

function planSchedule(plan) {
  const rows = list(plan?.schedule);
  if (!rows.length) return "";
  const now = Number(plan?.now) || Date.now() / 1000;
  const deadline = Number(plan?.deadline) || now + 3600;
  const span = Math.max(1, deadline - now);
  return `<div class="gantt" role="img" aria-label="Plan schedule">
    ${rows
      .map((row) => {
        const start = Number(row.start) || now;
        const finish = Number(row.finish) || start + 60;
        const left = Math.max(0, Math.min(100, ((start - now) / span) * 100));
        const width = Math.max(3, Math.min(100 - left, ((finish - start) / span) * 100));
        const risk = riskLevel(row.risk);
        return `<div class="gantt-row"><span class="gantt-label" title="${esc(row.title || row.step_id)}">${esc(truncate(row.title || row.step_id || "step", 28))}</span><span class="gantt-track"><span class="gantt-bar tone-${risk === "high" ? "danger" : risk === "medium" ? "warn" : "ok"}" style="left:${left}%;width:${width}%">${row.paid ? icon("wallet", { size: 11 }) : ""}</span></span><span class="gantt-model mono">${esc(row.provider || "")}/${esc(row.model || "")}</span><span class="gantt-cost mono">${esc(row.cost_usd ? formatUsd(row.cost_usd) : "free")}</span></div>`;
      })
      .join("")}
  </div>`;
}

function planOutput(plan) {
  if (!plan) return emptyState({ iconName: "calendar", tone: "accent", title: "No plan generated", body: "Set a deadline and generate a plan to see the ETA band, schedule, risks, and paid approval boundary." });
  const p50 = plan.eta_p50 ? new Date(plan.eta_p50 * 1000) : null;
  const p90 = plan.eta_p90 ? new Date(plan.eta_p90 * 1000) : null;
  return `<div class="plan-result">
    <div class="plan-banner ${plan.feasible ? "ok" : "danger"}">${icon(plan.feasible ? "circleCheck" : "alert", { size: 18 })}<div><strong>${esc(plan.summary || (plan.feasible ? "Plan is feasible" : "Plan is at risk"))}</strong><span>${esc(confidenceLabel(plan.confidence))} confidence · ${esc(MODE_LABELS[modeOf({ dashboard: { mode: plan.mode } })] || "free only")}</span></div>${plan.needs_paid ? badge("paid approval needed", "warn", "wallet") : badge("no paid approval", "ok", "shieldCheck")}</div>
    <div class="plan-eta">
      <div><span class="eyebrow">p50</span><strong class="mono">${p50 ? esc(formatTime(p50)) : "—"}</strong><span class="muted">${p50 ? esc(formatDate(p50)) : ""}</span></div>
      <div><span class="eyebrow">p90</span><strong class="mono">${p90 ? esc(formatTime(p90)) : "—"}</strong><span class="muted">${p90 ? esc(formatDate(p90)) : ""}</span></div>
      <div><span class="eyebrow">Deadline</span><strong class="mono">${plan.deadline_iso ? esc(formatTime(plan.deadline_iso)) : "—"}</strong><span class="muted">${plan.deadline_iso ? esc(formatDate(plan.deadline_iso)) : "no deadline"}</span></div>
      <div class="plan-band">${etaBand(plan.eta_p50, plan.eta_p90)}</div>
    </div>
    ${planSchedule(plan)}
    <div class="plan-columns">
      <div><h4>Schedule</h4>${list(plan.schedule).length ? `<div class="table-wrap"><table><thead><tr><th>Step</th><th>Model</th><th>Start</th><th>Finish</th><th>Cost</th><th>Risk</th></tr></thead><tbody>${list(plan.schedule).map((row) => `<tr><td>${esc(row.title || row.step_id)}</td><td class="mono">${esc(row.provider)}/${esc(row.model)}</td><td class="mono">${esc(formatTime(row.start_iso))}</td><td class="mono">${esc(formatTime(row.finish_iso))}</td><td>${costBadge(row.cost_usd, row.paid)}</td><td>${badge(riskLevel(row.risk), riskLevel(row.risk) === "high" ? "danger" : riskLevel(row.risk) === "medium" ? "warn" : "ok")}</td></tr>`).join("")}</tbody></table></div>` : `<p class="muted">No schedule rows.</p>`}</div>
      <div><h4>Risks</h4>${list(plan.risks).length ? `<ul class="risk-list">${list(plan.risks).map((risk) => `<li class="tone-${risk.severity === "high" ? "danger" : risk.severity === "medium" ? "warn" : "ok"}">${icon(risk.severity === "high" ? "alert" : "info", { size: 14 })}<span>${esc(risk.message)}</span></li>`).join("")}</ul>` : `<p class="muted">No risks reported.</p>`}${list(plan.options).length ? `<h4>At-risk options</h4><ul class="notes-list">${list(plan.options).map((option) => `<li>${esc(option)}</li>`).join("")}</ul>` : ""}</div>
    </div>
  </div>`;
}

export function plannerView(state) {
  return `<div class="planner-view">
    ${noticeBanner(state)}
    ${section({ eyebrow: "Plan", title: "Deadline Planner", sub: "Ask what fits before a deadline. Ops builds an ETA band, a per-step schedule, risks, and the exact paid-approval boundary.", action: button({ label: "Docs", iconName: "book", size: "sm", tone: "ghost", action: "open-docs" }) })}
    <div class="planner-layout">
      <section class="panel planner-form-panel">
        <header class="panel-head"><div><h3>Plan a task</h3><p>All times are local. Estimates are labelled.</p></div></header>
        <div class="panel-body">
          <form id="planForm" class="form-stack">
            <label class="field"><span>Task</span><textarea name="planTask" rows="3" placeholder="Ship the upload retry fix and keep the verifier green." required></textarea></label>
            <div class="form-grid">
              <label class="field"><span>Deadline</span><input name="planDeadline" type="datetime-local" required /></label>
              <label class="field"><span>Project root</span><input name="planRoot" value="." /></label>
            </div>
            <label class="check-inline"><input type="checkbox" name="planPrivate" /> private work (forces local / no-training models)</label>
            <button type="submit" class="btn btn-primary btn-md">${icon("calendar", { size: 16 })}<span>Generate plan</span></button>
          </form>
        </div>
      </section>
      <section class="panel planner-output-panel">
        <header class="panel-head"><div><h3>Plan result</h3><p>Generated locally from quota, latency, and deadline inputs.</p></div>${chip("is_estimate", { iconName: "info" })}</header>
        <div class="panel-body" id="planOutput">${planOutput(state.planResult)}</div>
      </section>
    </div>
  </div>`;
}

function successMatrix(analytics) {
  const rows = list(analytics?.success_by_task_model);
  if (!rows.length) return emptyState({ iconName: "chart", title: "No verified successes yet", body: "Verification results appear here after runs with the verifier enabled." });
  return `<div class="table-wrap"><table class="matrix"><thead><tr><th>Task</th><th>Model</th><th>Attempts</th><th>Success</th><th>Rate</th></tr></thead><tbody>${rows.map((row) => `<tr><td>${esc(humanize(row.task_type))}</td><td class="mono">${esc(row.model)}</td><td class="mono">${esc(row.attempts)}</td><td class="mono">${esc(row.successes)}</td><td>${row.success_rate === null ? `<span class="muted">—</span>` : `<div class="rate-cell"><span class="rate-bar" style="width:${Math.round((row.success_rate || 0) * 100)}%"></span><span class="mono">${Math.round((row.success_rate || 0) * 100)}%</span></div>`}</td></tr>`).join("")}</tbody></table></div>`;
}

export function insightsView(state) {
  const analytics = state.analytics || {};
  const totals = analytics.totals || {};
  const reports = state.reports || {};
  const savings = reports.savings || analytics.savings || {};
  const calibration = reports.calibration || {};
  const eta = analytics.eta_accuracy || {};
  const switchSeries = list(analytics.switches_over_time);
  const telemetryOn = Boolean(state.settings?.settings?.telemetry_opt_in);
  return `<div class="insights-view">
    ${noticeBanner(state)}
    ${section({
      eyebrow: "Plan",
      title: "Insights",
      sub: "Local analytics from the decision log. Every number is an estimate and every export is preview-only by default.",
      action: `<div class="seg-group">${[7, 30, 90].map((days) => `<button type="button" class="seg ${state.days === days ? "active" : ""}" data-action="set-days" data-days="${days}">${days}d</button>`).join("")}</div>${button({ label: "Refresh", iconName: "refresh", size: "sm", tone: "secondary", action: "refresh" })}`,
    })}
    <div class="stats-grid stats-grid-4">
      ${statCard({ label: "Requests", value: String(totals.requests ?? 0), hint: `${state.days}-day window`, iconName: "route", tone: "accent" })}
      ${statCard({ label: "Switches", value: String(totals.switches ?? 0), hint: "cascade events", iconName: "gitBranch", tone: "warn" })}
      ${statCard({ label: "Verified", value: String(totals.verified_attempts ?? 0), hint: "attempts with proof", iconName: "test", tone: "ok" })}
      ${statCard({ label: "Models", value: String(totals.models ?? 0), hint: "distinct selected", iconName: "cpu", tone: "info" })}
    </div>
    <div class="insights-grid">
      ${panel({ title: "Switches over time", sub: "Requests, switches, and sessions per day.", action: chip(`${switchSeries.length} days`, { iconName: "calendar" }), body: switchSeries.length ? bars(switchSeries.map((row) => ({ label: String(row.date || "").slice(5), value: row.switches || 0, display: String(row.switches || 0), tone: "warn" })), { height: 120 }) : emptyState({ iconName: "chart", title: "No switch history", body: "The chart fills as routed requests accumulate." }) })}
      ${panel({ title: "Savings (estimate)", sub: "Free/local usage vs a paid baseline is not claimed without data.", body: `<div class="savings-grid"><div><span class="eyebrow">Spent today</span><strong class="mono">${esc(formatUsd(savings.spent_today_usd || 0))}</strong></div><div><span class="eyebrow">Remaining cap</span><strong class="mono">${esc(formatUsd(savings.remaining_cap_usd || 0))}</strong></div><div><span class="eyebrow">Requests</span><strong class="mono">${esc(savings.requests ?? totals.requests ?? 0)}</strong></div></div><div class="banner warn tiny">${icon("info", { size: 14 })}<span>Savings are estimates (is_estimate=true). No benchmark win is claimed.</span></div>` })}
      ${panel({ title: "ETA accuracy", sub: "Planned vs observed finishes.", body: eta.samples ? `<div class="eta-accuracy"><strong class="mono">${esc(eta.mean_absolute_error_minutes)} min</strong><span>mean absolute error across ${esc(eta.samples)} samples</span>${progress(Math.max(0, 1 - (Number(eta.mean_absolute_error_minutes) || 0) / 60), { tone: "ok" })}</div>` : emptyState({ iconName: "clock", title: "Not enough finished runs", body: eta.note || "ETA accuracy needs planned and finished timestamps." }) })}
      ${panel({ title: "Calibration", sub: "Success prediction bins.", body: calibration.metrics ? `<div class="calibration-grid">${Object.entries(calibration.metrics).slice(0, 6).map(([key, value]) => `<div><span class="eyebrow">${esc(humanize(key))}</span><strong class="mono">${esc(typeof value === "number" ? value.toFixed(3) : value)}</strong></div>`).join("")}</div>` : emptyState({ iconName: "brain", title: "No calibration yet", body: "Calibration appears after verified attempts." }) })}
    </div>
    <section class="panel">
      <header class="panel-head"><div><h3>Success by task and model</h3><p>Only verified attempts are counted.</p></div><div class="panel-actions">${chip("verifier only", { iconName: "test", tone: "ok" })}</div></header>
      <div class="panel-body">${successMatrix(analytics)}</div>
    </section>
    <div class="insights-grid">
      ${panel({ title: "Quota utilisation", sub: "Current window, per tracked model.", body: list(analytics.quota_utilisation).length ? `<div class="quota-stack">${list(analytics.quota_utilisation).map((row) => quotaBar({ ...row, requests_limit: row.requests_limit })).join("")}</div>` : `<p class="muted">No quota rows recorded.</p>` })}
      ${panel({ title: "Export preview", sub: "Redacted, local, and opt-in. Nothing is uploaded.", action: telemetryOn ? button({ label: "Build preview", iconName: "download", size: "sm", tone: "secondary", action: "export-preview" }) : button({ label: "Enable telemetry", iconName: "shield", size: "sm", tone: "secondary", action: "toggle-telemetry" }), body: state.exportPreview ? `${codeBlock(JSON.stringify(state.exportPreview, null, 2))}` : `<div class="export-empty">${icon("shield", { size: 20 })}<p>${telemetryOn ? "Telemetry is on. Build a redacted preview to see exactly what would be shared; nothing is uploaded." : "Exports require telemetry opt-in. The preview shows exactly what would be shared, with emails and secrets redacted."}</p>${telemetryOn ? button({ label: "Open privacy settings", iconName: "lock", size: "sm", tone: "ghost", attrs: 'data-route="settings"' }) : `<div class="mini-actions">${button({ label: "Enable telemetry", iconName: "shield", size: "sm", tone: "secondary", action: "toggle-telemetry" })}${button({ label: "Privacy settings", iconName: "lock", size: "sm", tone: "ghost", attrs: 'data-route="settings"' })}</div>`}</div>` })}
    </div>
  </div>`;
}

export function extensionsView(state) {
  const agents = [
    { id: "opencode", label: "OpenCode", note: "Point the OpenAI-compatible client at Ops." },
    { id: "cline", label: "Cline", note: "Use the gateway base URL and model auto." },
    { id: "continue", label: "Continue", note: "Add an OpenAI-compatible provider entry." },
    { id: "aider", label: "Aider", note: "Set OPENAI_API_BASE to the gateway." },
  ];
  const surface = [
    { icon: "puzzle", label: "MCP servers", status: "planned", note: "Registry and trust UI are scoped for the next sprint." },
    { icon: "sparkles", label: "Skills", status: "planned", note: "Project-scoped skills will be listed here when enabled." },
    { icon: "zap", label: "Hooks", status: "planned", note: "Pre/post-run hooks need the extension runtime." },
    { icon: "package", label: "Plugins", status: "planned", note: "No plugin execution is enabled in this build." },
  ];
  return `<div class="extensions-view">
    ${noticeBanner(state)}
    ${section({ eyebrow: "System", title: "Extensions", sub: "Connect agents to Ops and see what is supported. Interfaces here are real; planned surfaces are labelled and never simulated.", action: button({ label: "Integration docs", iconName: "book", size: "sm", tone: "ghost", action: "open-docs" }) })}
    <div class="extensions-grid">
      ${panel({ title: "Agent connections", sub: "Use the same local endpoint from any OpenAI-compatible coding agent.", body: `<div class="connection-list">${agents.map((agent) => `<div class="connection-row"><span class="connection-icon p-${providerIndex(agent.id)}">${esc(agent.label.slice(0, 2).toUpperCase())}</span><div><strong>${esc(agent.label)}</strong><p>${esc(agent.note)}</p></div>${badge("supported", "ok", "check")}<button type="button" class="btn btn-ghost btn-sm" data-action="agent-snippet" data-agent="${agent.id}">${icon("code", { size: 14 })}<span>Snippet</span></button></div>`).join("")}</div>` })}
      ${panel({ title: "Connection details", sub: "Local only by default.", body: `${kv([["Base URL", gatewayUrl(), true], ["Model", "auto", true], ["API key", "any non-empty string", false], ["Alt model", "private · local only", true]])}${codeBlock(`{\n  "baseURL": "${gatewayUrl()}",\n  "apiKey": "local",\n  "model": "auto"\n}`, { lang: "json" })}` })}
      ${panel({ title: "Project rules", sub: "Ops follows the repository AGENTS.md contract.", body: `<ul class="notes-list"><li>Tests before implementation.</li><li>Shell execution only through the verifier allow-list.</li><li>Network calls only in provider and catalog modules.</li><li>Keys never logged or written to the repo.</li></ul>${button({ label: "Copy safety rules", iconName: "copy", size: "sm", tone: "secondary", action: "copy", attrs: `data-copy="${esc("Use only official APIs. Never bypass provider limits. Keep keys in the local secret store. Treat uploaded content as untrusted.")}"` })}` })}
      ${panel({ title: "Extension surface", sub: "Planned capabilities are labelled; nothing is faked.", body: `<div class="surface-list">${surface.map((item) => `<div class="surface-row"><span class="surface-icon">${icon(item.icon, { size: 17 })}</span><div><strong>${esc(item.label)}</strong><p>${esc(item.note)}</p></div>${badge(item.status, "warn", "clock")}</div>`).join("")}</div>` })}
    </div>
    <div class="truth-bar">${icon("info", { size: 18 })}<div><strong>No hidden execution.</strong> This build exposes the gateway, Studio, CLI, and docs. MCP, skills, hooks, and plugins are shown as planned until their runtime exists.</div><button type="button" class="link-btn" data-action="open-help">Read the scope ${icon("arrowRight", { size: 12 })}</button></div>
  </div>`;
}

export function settingsView(state) {
  const settings = state.settings?.settings || {};
  const mode = modeOf(state);
  const privacy = state.settings?.privacy || {};
  const patterns = list(privacy.private_patterns).join("\n");
  const training = privacy.providers || {};
  return `<div class="settings-view">
    ${noticeBanner(state)}
    ${section({ eyebrow: "System", title: "Settings", sub: "Appearance is local to this browser. Routing, privacy, and keys are enforced by the gateway.", action: button({ label: "Save routing", iconName: "check", size: "sm", tone: "primary", type: "submit", attrs: 'form="routingForm"' }) })}
    <div class="settings-layout">
      <div class="settings-main">
        ${panel({
          title: "Appearance",
          sub: "High-contrast dark themes, accent, density, effects, and motion. Persisted on this device.",
          body: `<div class="theme-grid">${Object.entries(THEMES).map(([id, theme]) => `<button type="button" class="theme-card ${state.prefs.theme === id ? "active" : ""} theme-${esc(id)}" data-action="set-theme" data-theme="${esc(id)}"><span class="theme-swatch"><span></span><span></span><span></span></span><span class="theme-name">${esc(theme.label)}</span><span class="theme-note">${esc(theme.note)}</span></button>`).join("")}</div>
          <div class="settings-row"><div><strong>Density</strong><p>Compact tightens vertical rhythm without shrinking text.</p></div><div class="seg-group"><button type="button" class="seg ${state.prefs.density === "comfortable" ? "active" : ""}" data-action="set-density" data-density="comfortable">Comfortable</button><button type="button" class="seg ${state.prefs.density === "compact" ? "active" : ""}" data-action="set-density" data-density="compact">Compact</button></div></div>
          <div class="settings-row"><div><strong>Accent</strong><p>Five contrast-checked presets.</p></div><div class="accent-row">${Object.entries(ACCENTS).map(([id, accent]) => `<button type="button" class="accent-dot ${state.prefs.accent === id ? "active" : ""}" style="--swatch:${esc(accent.hue)}" data-action="set-accent" data-accent="${esc(id)}" aria-label="${esc(accent.label)}" title="${esc(accent.label)}"></button>`).join("")}</div></div>
          ${toggleRow({ label: "Ambient effects", sub: "Adds the animated grid, glow, and hover lighting. Turn off for a flat, high-contrast surface.", action: "toggle-effects", checked: state.prefs.effects !== false })}
          ${toggleRow({ label: "Reduce motion", sub: "Respects the OS setting and disables decorative transitions.", action: "toggle-motion", checked: state.prefs.reduceMotion })}
          ${toggleRow({ label: "Collapse navigation rail", sub: "Use icons only. Keyboard shortcuts still work.", action: "toggle-rail", checked: state.prefs.railCollapsed })}`,
        })}
        ${panel({
          title: "Routing and spend",
          sub: "The cost gate is enforced before any provider call.",
          body: `<form id="routingForm" class="form-stack"><label class="field"><span>Gate mode</span><select name="mode">${Object.entries(MODE_LABELS).map(([id, label]) => `<option value="${id}" ${mode === id ? "selected" : ""}>${esc(label)} — ${esc(MODE_NOTES[id])}</option>`).join("")}</select></label><label class="field"><span>Daily paid cap (USD)</span><input name="daily_cap_usd" type="number" min="0" step="0.01" value="${esc(settings.daily_cap_usd ?? 0)}" /><small>Zero means no paid spend unless a consent flow allows it.</small></label>${toggleRow({ label: "Telemetry / export opt-in", sub: "Enables redacted local export previews. Nothing is uploaded automatically.", action: "toggle-telemetry", checked: Boolean(settings.telemetry_opt_in) })}<button type="submit" class="btn btn-primary btn-md">${icon("check", { size: 15 })}<span>Save routing</span></button></form>`,
        })}
        ${panel({
          title: "Privacy",
          sub: "Private patterns force local/no-training routing.",
          body: `<form id="privacyForm" class="form-stack"><label class="field"><span>Private path patterns (one per line)</span><textarea name="private_patterns" rows="8" class="mono">${esc(patterns)}</textarea></label>${privacy.private_model ? `<p class="muted tiny">${esc(privacy.private_model)}</p>` : ""}<div class="table-wrap"><table class="training-table"><thead><tr><th>Provider</th><th>Trains on prompts</th><th>Safe for private</th><th>Source</th></tr></thead><tbody>${Object.entries(training).sort().map(([name, note]) => `<tr><td>${providerChip(name)}</td><td>${badge(humanize(note.trains_on_prompts || "unknown"), note.safe_for_private ? "ok" : "warn")}</td><td>${note.safe_for_private ? badge("yes", "ok", "shieldCheck") : badge("no", "warn", "alert")}</td><td>${note.source_url ? `<a class="link-btn" href="${esc(note.source_url)}" target="_blank" rel="noreferrer">source ${icon("external", { size: 11 })}</a>` : `<span class="muted">—</span>`}</td></tr>`).join("") || `<tr><td colspan="4" class="muted">No provider training notes loaded.</td></tr>`}</tbody></table></div><button type="submit" class="btn btn-primary btn-md">${icon("shield", { size: 15 })}<span>Save privacy</span></button></form>`,
        })}
      </div>
      <aside class="settings-side">
        ${panel({ title: "Account", body: state.auth.user ? `${kv([["Email", state.auth.user.email], ["User id", state.auth.user.id, true], ["Admin", state.auth.user.is_admin ? "yes" : "no"]])}<div class="mini-actions">${button({ label: "Sign out", iconName: "logOut", size: "sm", tone: "secondary", action: "logout" })}</div>` : `<p class="muted">Authentication is disabled. The gateway is local and every request is treated as the operator.</p>` })}
        ${panel({ title: "Keyboard", body: `<div class="keymap">${[["Search / jump", ["⌘", "K"]], ["New session", ["N"]], ["Toggle inspector", ["⌘", "I"]], ["Refresh", ["R"]], ["Quota map", ["G", "Q"]], ["Router lab", ["G", "R"]], ["Shortcuts", ["?"]], ["Close overlay", ["Esc"]]].map(([label, keys]) => `<div class="keymap-row"><span>${esc(label)}</span>${kbd(keys)}</div>`).join("")}</div>` })}
        ${panel({ title: "About", body: `${kv([["Product", "Ops Studio"], ["Version", state.version || "0.1.0.dev1", true], ["Gateway", gatewayHost(), true], ["Mode", MODE_LABELS[mode] || mode], ["Theme", THEMES[state.prefs.theme]?.label || "Aurora"]])}<div class="mini-actions">${button({ label: "Local docs", iconName: "book", size: "sm", tone: "secondary", action: "open-docs" })}${button({ label: "Shortcuts", iconName: "keyboard", size: "sm", tone: "ghost", action: "open-help" })}</div><p class="muted tiny">Local-first. No cloud account. Keys stay on this machine.</p>` })}
      </aside>
    </div>
  </div>`;
}

export function onboardingView(state) {
  const step = Number(state.onboardingStep) || 1;
  const draft = state.draft || {};
  const providers = providersOf(state);
  const agent = draft.agent || "opencode";
  const stepMeta = [
    { n: 1, label: "Mode" },
    { n: 2, label: "Provider" },
    { n: 3, label: "Agent" },
    { n: 4, label: "Self-test" },
  ];
  let body = "";
  if (step === 1) {
    body = `<div class="onboard-hero">${icon("compass", { size: 30 })}<h1>Choose how Ops may spend</h1><p>Start free-only. You can widen the gate later in Settings; paid actions still pause for approval.</p></div>
      <div class="mode-cards">${Object.entries(MODE_LABELS).map(([id, label]) => `<button type="button" class="mode-card ${draft.mode === id ? "active" : ""}" data-action="onboard-mode" data-mode="${id}"><span class="mode-radio">${draft.mode === id ? icon("check", { size: 14 }) : ""}</span><strong>${esc(label)}</strong><p>${esc(MODE_NOTES[id])}</p>${id === "free_only" ? badge("recommended", "ok", "shieldCheck") : ""}</button>`).join("")}</div>
      <div class="onboard-actions"><button type="button" class="btn btn-secondary btn-md" data-action="skip-onboarding">Skip for now</button><button type="button" class="btn btn-primary btn-md" data-action="onboard-next">Continue ${icon("arrowRight", { size: 15 })}</button></div>`;
  } else if (step === 2) {
    body = `<div class="onboard-hero">${icon("key", { size: 28 })}<h1>Connect a provider</h1><p>Mock works offline and is perfect for a first test. Real keys are stored once and never shown again.</p></div>
      <div class="onboard-providers">${providers.slice(0, 8).map((provider) => `<div class="onboard-provider ${draft.provider === provider.id ? "active" : ""}"><button type="button" class="onboard-provider-select" data-action="onboard-provider" data-provider="${esc(provider.id)}">${providerLogo(provider.id)}<span><strong>${esc(provider.id)}</strong><small>${esc(provider.kind || "provider")}${provider.free ? " · free" : ""}</small></span>${provider.key_present ? badge("key", "ok", "key") : badge("no key", "neutral", "key")}${draft.provider === provider.id ? icon("check", { size: 16 }) : ""}</button><details class="provider-setup"><summary>${icon("lock", { size: 13 })} Save a key</summary><form class="providerKeyForm" data-provider="${esc(provider.id)}"><input type="password" name="api_key" placeholder="paste key" autocomplete="off" /><button type="submit" class="btn btn-secondary btn-sm">Save</button></form></details></div>`).join("")}</div>
      <label class="check-inline privacy-ack"><input type="checkbox" ${draft.privacyAck ? "checked" : ""} data-action="onboard-privacy" /> I understand that private work is routed to local or no-training models, and that unknown providers are treated as risky.</label>
      <div class="onboard-actions"><button type="button" class="btn btn-ghost btn-md" data-action="onboard-back">${icon("chevronLeft", { size: 15 })} Back</button><button type="button" class="btn btn-secondary btn-md" data-action="onboard-usemock">Use mock for now</button><button type="button" class="btn btn-primary btn-md" data-action="onboard-next">Continue ${icon("arrowRight", { size: 15 })}</button></div>`;
  } else if (step === 3) {
    const snippets = {
      opencode: `{\n  "$schema": "https://opencode.ai/config.json",\n  "provider": {\n    "ops": {\n      "npm": "@ai-sdk/openai-compatible",\n      "options": { "baseURL": "${gatewayUrl()}", "apiKey": "local" },\n      "models": { "auto": { "name": "Ops auto" } }\n    }\n  }\n}`,
      cline: `# Cline / VS Code\nAPI Provider: OpenAI Compatible\nBase URL: ${gatewayUrl()}\nAPI Key: local\nModel: auto`,
      continue: `# Continue config.yaml\nmodels:\n  - name: Ops auto\n    provider: openai\n    apiBase: ${gatewayUrl()}\n    apiKey: local\n    model: auto`,
      aider: `# .env\nexport OPENAI_API_BASE=${gatewayUrl()}\nexport OPENAI_API_KEY=local\naider --model openai/auto`,
    };
    body = `<div class="onboard-hero">${icon("link", { size: 28 })}<h1>Connect your coding agent</h1><p>Ops speaks the OpenAI API. Pick the agent you use; the snippet points it at the local gateway.</p></div>
      <div class="seg-group agent-tabs">${[["opencode", "OpenCode"], ["cline", "Cline"], ["continue", "Continue"], ["aider", "Aider"]].map(([id, label]) => `<button type="button" class="seg ${agent === id ? "active" : ""}" data-action="onboard-agent" data-agent="${id}">${esc(label)}</button>`).join("")}</div>
      ${codeBlock(snippets[agent] || snippets.opencode, { lang: agent === "opencode" ? "json" : "text" })}
      <div class="banner info">${icon("info", { size: 15 })}<span>Base URL <span class="mono">${gatewayUrl()}</span> · model <span class="mono">auto</span> · any non-empty API key.</span></div>
      <div class="onboard-actions"><button type="button" class="btn btn-ghost btn-md" data-action="onboard-back">${icon("chevronLeft", { size: 15 })} Back</button><button type="button" class="btn btn-primary btn-md" data-action="onboard-next">Continue ${icon("arrowRight", { size: 15 })}</button></div>`;
  } else {
    const result = onboardingOf(state).self_test;
    body = `<div class="onboard-hero">${icon("sparkles", { size: 30 })}<h1>Prove the loop</h1><p>Run a tiny mock completion. Ops records the decision, then marks onboarding complete.</p></div>
      <div class="self-test ${result ? "ok" : ""}">${result ? `${icon("circleCheck", { size: 34 })}<strong>Self-test passed</strong><p class="mono">${esc(result.model || "mock/mid")} · ${esc(result.id || "")}</p><span class="muted">${esc(result.at ? relativeTime(result.at) : "")}</span>` : `${icon("test", { size: 30 })}<strong>No self-test yet</strong><p>Run it now, or skip and test later from the Studio.</p>`}</div>
      <div class="onboard-actions"><button type="button" class="btn btn-ghost btn-md" data-action="onboard-back">${icon("chevronLeft", { size: 15 })} Back</button><button type="button" class="btn btn-secondary btn-md" data-action="self-test">${icon("play", { size: 15 })} Run self-test</button><button type="button" class="btn btn-primary btn-md" data-action="finish-onboarding">${icon("check", { size: 15 })} Finish setup</button></div>`;
  }
  return `<div class="onboarding">
    <div class="onboarding-shell">
      <header class="onboard-top"><div class="brand"><span class="brand-mark">/</span><span class="brand-word">OPS<span class="brand-slash">/</span></span></div><div class="onboard-progress">${stepMeta.map((item) => `<span class="onboard-step ${item.n === step ? "active" : ""} ${item.n < step ? "done" : ""}"><i>${item.n < step ? icon("check", { size: 11 }) : item.n}</i><span>${esc(item.label)}</span></span>`).join("")}</div><button type="button" class="btn btn-ghost btn-sm" data-action="logout">Sign out</button></header>
      <main class="onboard-body">${body}</main>
      <footer class="onboard-foot"><span>${icon("lock", { size: 13 })} Local only · keys never leave this machine</span><span class="muted">Step ${step} of 4</span></footer>
    </div>
  </div>`;
}

export function authView(state) {
  const setup = !state.auth.has_users;
  return `<div class="auth">
    <div class="auth-visual">
      <div class="auth-brand"><span class="brand-mark">/</span><span class="brand-word">OPS<span class="brand-slash">/</span></span></div>
      <h1>Never stall at a <span class="grad-text">free limit</span>.</h1>
      <p>One local gateway for every coding agent. Free-first routing, quota-aware switching, deadline plans, and proof — without sending your keys anywhere.</p>
      <ul class="auth-points">
        <li>${icon("route", { size: 16 })}<span>Routes across free, local, and paid models</span></li>
        <li>${icon("gauge", { size: 16 })}<span>Switches before quotas bite</span></li>
        <li>${icon("shieldCheck", { size: 16 })}<span>Private paths stay on local models</span></li>
        <li>${icon("test", { size: 16 })}<span>Every decision explainable, every run verifiable</span></li>
      </ul>
      <div class="auth-orbit" aria-hidden="true">${ring(0.72, { size: 150, stroke: 9, tone: "ok", sub: "free" })}${ring(0.38, { size: 104, stroke: 7, tone: "info", sub: "used" })}</div>
      <footer class="auth-foot">Local-first · OpenAI-compatible · MIT</footer>
    </div>
    <div class="auth-panel">
      <div class="auth-card">
        <div class="auth-card-head"><span class="eyebrow">${setup ? "First run" : "Welcome back"}</span><h2>${setup ? "Create a local admin" : "Sign in"}</h2><p>${setup ? "This account is stored only on this machine. It protects the Studio; it is not a cloud account." : "Sign in to the local Ops Studio."}</p></div>
        ${noticeBanner(state)}
        <form id="authForm" class="form-stack" novalidate>
          <label class="field"><span>Email</span><input name="email" type="email" autocomplete="username" placeholder="you@local" value="${esc(state.authEmail || "")}" required /></label>
          <label class="field"><span class="field-top"><span>Password</span><button type="button" class="link-btn" data-action="toggle-password" data-target="authPassword" aria-pressed="false">Show</button></span><input id="authPassword" name="password" type="password" autocomplete="${setup ? "new-password" : "current-password"}" placeholder="••••••••" minlength="${setup ? "10" : "1"}" required />${setup ? `<small>At least 10 characters. Stored as a salted PBKDF2 hash on this machine.</small>` : ""}</label>
          ${setup ? `<label class="field"><span>Confirm password</span><input name="password2" type="password" autocomplete="new-password" placeholder="••••••••" minlength="10" required /></label>` : ""}
          <button type="submit" class="btn btn-primary btn-lg">${icon(setup ? "shieldCheck" : "logOut", { size: 17 })}<span>${setup ? "Create account" : "Sign in"}</span></button>
        </form>
        ${setup ? "" : `<details class="auth-recover"><summary>Forgot password?</summary><p>Recovery is local and out-of-band: run <span class="mono">ops auth reset --email ${esc(state.authEmail || "you@local")}</span> in a terminal on this machine, then sign in with the new password.</p></details>`}
        <p class="auth-note">${icon("lock", { size: 13 })} Keys are stored once and never shown again.</p>
      </div>
    </div>
  </div>`;
}

export function paletteView(state, commands, results) {
  return `<div class="palette-backdrop" data-action="close-palette">
    <div class="palette" role="dialog" aria-modal="true" aria-label="Command palette" data-stop="1">
      <div class="palette-input-wrap">${icon("search", { size: 18 })}<input id="paletteInput" type="text" placeholder="Search screens, actions, and providers…" autocomplete="off" spellcheck="false" value="${esc(state.paletteQuery)}" />${kbd(["Esc"])}</div>
      <div class="palette-results" id="paletteResults">${paletteResults(state, commands, results)}</div>
      <div class="palette-foot"><span><kbd>↑</kbd><kbd>↓</kbd> navigate</span><span><kbd>↵</kbd> open</span><span class="muted">${commands.length} commands</span></div>
    </div>
  </div>`;
}

export function paletteResults(state, commands, results) {
  const groups = new Map();
  for (const item of results) {
    const group = item.group || "Commands";
    if (!groups.has(group)) groups.set(group, []);
    groups.get(group).push(item);
  }
  if (!results.length) return `<div class="palette-empty">${icon("search", { size: 20 })}<p>No matches for “${esc(state.paletteQuery)}”</p></div>`;
  return [...groups.entries()].map(([group, items]) => `<div class="palette-group"><div class="palette-group-label">${esc(group)}</div>${items.map((item, index) => `<button type="button" class="palette-item ${item.active ? "active" : ""}" data-action="palette-run" data-command="${esc(item.id)}"><span class="palette-icon">${icon(item.iconName || "command", { size: 16 })}</span><span class="palette-label"><strong>${esc(item.label)}</strong>${item.hint ? `<small>${esc(item.hint)}</small>` : ""}</span>${item.shortcut ? kbd(item.shortcut) : item.kind === "nav" ? icon("cornerDownLeft", { size: 13 }) : ""}</button>`).join("")}</div>`).join("");
}

export function helpView(state) {
  return `<div class="modal-backdrop" data-action="close-help">
    <div class="modal" role="dialog" aria-modal="true" aria-label="Keyboard shortcuts and scope" data-stop="1">
      <header class="modal-head"><div><span class="eyebrow">Reference</span><h2>Shortcuts & truth</h2></div><button type="button" class="icon-btn" data-action="close-help" aria-label="Close">${icon("x", { size: 18 })}</button></header>
      <div class="modal-body">
        <div class="help-grid">
          <div><h3>Navigate</h3><div class="keymap">${[["Command palette", ["⌘", "K"]], ["New session", ["N"]], ["Quota map", ["G", "Q"]], ["Router lab", ["G", "R"]], ["Mission control", ["G", "M"]], ["Toggle inspector", ["⌘", "I"]], ["Refresh", ["R"]], ["Close", ["Esc"]]].map(([label, keys]) => `<div class="keymap-row"><span>${esc(label)}</span>${kbd(keys)}</div>`).join("")}</div></div>
          <div><h3>What this build proves</h3><ul class="notes-list"><li>Routing decisions are recorded and explainable.</li><li>Quota values are local estimates, labelled as such.</li><li>Private paths are forced away from risky providers.</li><li>Verification runs through an allow-listed runner.</li></ul><h3>What it does not claim</h3><ul class="notes-list"><li>A benchmark win over single-model use.</li><li>Real provider quota numbers without configuration.</li><li>Automatic account creation or limit bypassing.</li></ul></div>
        </div>
        <div class="banner info">${icon("info", { size: 15 })}<span>Read <span class="mono">docs/LIMITATIONS.md</span> and <span class="mono">docs/OPERATOR_RUNBOOK.md</span> for the honest scope. This Studio never simulates approvals or evidence.</span></div>
      </div>
      <footer class="modal-foot"><button type="button" class="btn btn-secondary btn-sm" data-action="open-docs">${icon("book", { size: 14 })}<span>Open docs</span></button><button type="button" class="btn btn-primary btn-sm" data-action="close-help">Done</button></footer>
    </div>
  </div>`;
}

export function toastStack(state) {
  if (!state.toasts.length) return "";
  return `<div class="toast-stack" aria-live="polite">${state.toasts
    .map((toast) => `<div class="toast tone-${esc(toast.tone || "info")}">${icon(toast.tone === "danger" ? "alert" : toast.tone === "ok" ? "circleCheck" : "info", { size: 16 })}<div><strong>${esc(toast.message)}</strong>${toast.detail ? `<p>${esc(toast.detail)}</p>` : ""}</div><button type="button" class="toast-close" data-action="dismiss-toast" data-toast="${esc(toast.id)}" aria-label="Dismiss">${icon("x", { size: 14 })}</button></div>`)
    .join("")}</div>`;
}

export function loadingView(state) {
  return `<div class="loading-screen"><div class="brand large"><span class="brand-mark">/</span><span class="brand-word">OPS<span class="brand-slash">/</span></span></div>${skeleton(4)}<p class="muted">Booting local Studio…</p></div>`;
}

export function viewForRoute(state) {
  if (!onboardingComplete(state) && state.route !== "onboarding" && state.route !== "settings") return onboardingView(state);
  switch (state.route) {
    case "mission":
      return missionView(state);
    case "session":
      return sessionView(state);
    case "memory":
      return memoryView(state);
    case "workflows":
      return workflowView(state);
    case "quota":
      return quotaView(state);
    case "models":
      return modelsView(state);
    case "router":
      return routerView(state);
    case "planner":
      return plannerView(state);
    case "insights":
      return insightsView(state);
    case "extensions":
      return extensionsView(state);
    case "settings":
      return settingsView(state);
    case "onboarding":
      return onboardingView(state);
    case "home":
    default:
      return homeView(state);
  }
}
