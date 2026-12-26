import { api, setCsrf } from "./api.js";

const PREFS_KEY = "ops-studio-prefs-v1";

const DEFAULT_PREFS = {
  theme: "obsidian",
  density: "comfortable",
  accent: "violet",
  reduceMotion: false,
  railCollapsed: false,
  effects: true,
};

export const THEMES = {
  obsidian: { label: "Obsidian", base: "dark", note: "Max contrast, deep black" },
  aurora: { label: "Aurora", base: "dark", note: "Violet night sky" },
  midnight: { label: "Midnight", base: "dark", note: "Deep blue focus" },
  graphite: { label: "Graphite", base: "dark", note: "Neutral studio" },
  ember: { label: "Ember", base: "dark", note: "Warm terminal" },
  daylight: { label: "Daylight", base: "light", note: "Bright and crisp" },
};

export const ACCENTS = {
  violet: { label: "Violet", hue: "#8b7bff" },
  blue: { label: "Blue", hue: "#5b8cff" },
  teal: { label: "Teal", hue: "#2dd4bf" },
  amber: { label: "Amber", hue: "#f5b84b" },
  rose: { label: "Rose", hue: "#fb7185" },
};

export function blankState() {
  return {
    route: "home",
    bootstrapped: false,
    loading: true,
    busy: "",
    error: "",
    notice: "",
    auth: { enabled: true, has_users: false, signed_in: false, user: null, csrf: null },
    authEmail: "",
    dashboard: null,
    settings: null,
    reports: null,
    analytics: null,
    exportPreview: null,
    onboarding: null,
    tasks: [],
    approvals: [],
    sessionRun: null,
    taskRuns: {},
    planResult: null,
    selectedTaskId: null,
    selectedSession: null,
    onboardingStep: 1,
    draft: { mode: "free_only", provider: "mock", agent: "opencode", cap: 0, privacyAck: false },
    version: "",
    days: 7,
    prefs: { ...DEFAULT_PREFS },
    paletteOpen: false,
    paletteQuery: "",
    paletteIndex: 0,
    helpOpen: false,
    inspectorOpen: true,
    inspectorTab: "plan",
    composeMode: "plan",
    live: false,
    lastEventAt: 0,
    toasts: [],
    copied: "",
    probe: null,
    probeBusy: false,
    routerLabResult: null,
    routerLabBusy: false,
    extensionFilter: "all",
    workspaceRoot: ".",
    workspaceTree: [],
    workspacePath: "",
    workspaceFile: null,
    workspaceDirty: false,
    workspaceBusy: false,
    workspaceNotice: "",
    workspaceTool: "files",
    workspaceSearchQuery: "",
    workspaceSearchHits: [],
    workspaceTerminalCommand: "",
    workspaceTerminal: null,
    workspaceGit: null,
    workspaceGitDiff: null,
    workspaceGitOutput: "",
    workspaceChanges: [],
    workspacePendingApproval: null,
    workspaceCloneBranches: [],
    workspaceCloneUrl: "",
    workspaceCloneTarget: "",
    memoryRoot: ".",
    memoryData: null,
    memorySessions: [],
    memorySearchQuery: "",
    memorySearchResult: null,
    memoryNotice: "",
    memoryBusy: false,
    memoryConfirmClear: false,
    workflowRoot: ".",
    workflowList: [],
    selectedWorkflowId: null,
    workflowSnapshot: null,
    workflowReadiness: null,
    workflowNotice: "",
    workflowConfirmDelete: false,
    voiceListening: false,
    attachments: [],
  };
}

export const state = blankState();

export function loadPrefs() {
  try {
    const raw = localStorage.getItem(PREFS_KEY);
    if (raw) {
      const saved = JSON.parse(raw);
      if (saved && typeof saved === "object") {
        state.prefs = { ...DEFAULT_PREFS, ...saved };
      }
    }
  } catch {
    state.prefs = { ...DEFAULT_PREFS };
  }
  applyPrefs();
}

export function savePrefs(patch = {}) {
  state.prefs = { ...state.prefs, ...patch };
  try {
    localStorage.setItem(PREFS_KEY, JSON.stringify(state.prefs));
  } catch {
    /* storage can be unavailable in private windows */
  }
  applyPrefs();
}

export function applyPrefs() {
  const root = document.documentElement;
  const theme = THEMES[state.prefs.theme] || THEMES.obsidian;
  root.dataset.theme = THEMES[state.prefs.theme] ? state.prefs.theme : "obsidian";
  root.dataset.base = theme.base;
  root.dataset.density = state.prefs.density === "compact" ? "compact" : "comfortable";
  root.dataset.accent = state.prefs.accent;
  root.dataset.motion = state.prefs.reduceMotion ? "reduced" : "full";
  root.dataset.effects = state.prefs.effects === false ? "off" : "on";
  root.style.colorScheme = theme.base;
}

export function serverTheme() {
  return (THEMES[state.prefs.theme] || THEMES.obsidian).base;
}

export function setTheme(theme) {
  if (!THEMES[theme]) return;
  savePrefs({ theme });
}

export function pushToast(message, tone = "info", detail = "") {
  const id = `${Date.now()}-${Math.random().toString(16).slice(2)}`;
  state.toasts = [...state.toasts.slice(-4), { id, message, tone, detail }];
  window.setTimeout(() => {
    state.toasts = state.toasts.filter((item) => item.id !== id);
    window.dispatchEvent(new CustomEvent("ops:toast-expired"));
  }, tone === "danger" ? 7000 : 4500);
  return id;
}

export function dismissToast(id) {
  state.toasts = state.toasts.filter((item) => item.id !== id);
}

export async function bootstrap() {
  loadPrefs();
  const status = await api.get("/v1/ops/auth/status");
  state.auth.enabled = Boolean(status.enabled);
  state.auth.has_users = Boolean(status.has_users);
  state.auth.signed_in = Boolean(status.signed_in);
  state.auth.user = status.user || null;
  if (!status.enabled) {
    state.auth.signed_in = true;
    state.auth.has_users = true;
    setCsrf(null);
    state.auth.csrf = null;
    state.settings = await api.get("/v1/ops/studio/settings");
    state.dashboard = await api.get("/v1/ops/studio/dashboard");
    state.onboarding = state.dashboard?.onboarding || null;
  } else if (status.signed_in) {
    const session = await api.get("/v1/ops/auth/session");
    setCsrf(session.csrf || null);
    state.auth.csrf = session.csrf || null;
    state.auth.user = session.user || null;
    state.onboarding = session.onboarding || null;
    state.settings = await api.get("/v1/ops/studio/settings");
    state.dashboard = await api.get("/v1/ops/studio/dashboard");
  } else {
    setCsrf(null);
    state.auth.csrf = null;
  }
  state.bootstrapped = true;
  state.loading = false;
}

export async function refreshDashboard() {
  state.dashboard = await api.get("/v1/ops/studio/dashboard");
  if (state.dashboard?.onboarding) state.onboarding = state.dashboard.onboarding;
}

export async function refreshSettings() {
  state.settings = await api.get("/v1/ops/studio/settings");
}

export async function refreshReports(days = state.days) {
  const query = days ? `?days=${encodeURIComponent(days)}` : "";
  state.reports = await api.get(`/v1/ops/studio/reports${query}`);
}

export async function refreshOnboarding() {
  state.onboarding = await api.get("/v1/ops/studio/onboarding");
}

export async function refreshAnalytics(days = state.days) {
  const query = days ? `?days=${encodeURIComponent(days)}` : "";
  state.analytics = await api.get(`/v1/ops/analytics${query}`);
}

export async function refreshTasks(limit = 50) {
  const payload = await api.get(`/v1/ops/tasks?limit=${encodeURIComponent(limit)}`);
  state.tasks = Array.isArray(payload?.tasks) ? payload.tasks : [];
  return state.tasks;
}

export async function refreshApprovals() {
  const payload = await api.get("/v1/ops/approvals?state=pending");
  state.approvals = Array.isArray(payload?.approvals) ? payload.approvals : [];
  return state.approvals;
}

export async function refreshRoute(route = state.route) {
  if (route === "insights") {
    await Promise.all([refreshAnalytics(), refreshReports().catch(() => null)]);
  } else if (route === "mission" || route === "session" || route === "home") {
    await Promise.all([refreshTasks(), refreshApprovals().catch(() => null)]);
  } else if (route === "models" || route === "settings") {
    await refreshSettings();
  } else if (route === "memory") {
    await refreshMemory();
  } else if (route === "workflows") {
    await refreshWorkflows();
  }
}

export async function refreshWorkflows() {
  const payload = await api.get("/v1/ops/workflows?limit=50");
  state.workflowList = Array.isArray(payload?.workflows) ? payload.workflows : [];
  const ids = state.workflowList.map((item) => item.workflow_id);
  if (!state.selectedWorkflowId || !ids.includes(state.selectedWorkflowId)) {
    state.selectedWorkflowId = ids[0] || null;
  }
  if (!state.selectedWorkflowId) {
    state.workflowSnapshot = null;
    state.workflowReadiness = null;
    return;
  }
  const id = encodeURIComponent(state.selectedWorkflowId);
  const [snapshot, readiness] = await Promise.all([
    api.get(`/v1/ops/workflows/${id}`),
    api.get(`/v1/ops/workflows/${id}/release-readiness`),
  ]);
  state.workflowSnapshot = snapshot;
  state.workflowReadiness = readiness;
}

export async function refreshMemory(root = state.memoryRoot || ".") {
  const params = new URLSearchParams({ root });
  const [data, sessions] = await Promise.all([
    api.get(`/v1/ops/memory/entries?${params.toString()}`),
    api.get("/v1/ops/memory/sessions"),
  ]);
  state.memoryData = data;
  state.memorySessions = Array.isArray(sessions?.sessions) ? sessions.sessions : [];
}
