const invoke = window.__TAURI__.core.invoke;

const dot = document.getElementById("service-dot");
const detail = document.getElementById("gateway-detail");
const version = document.getElementById("gateway-version");
const mode = document.getElementById("gateway-mode");
const uptime = document.getElementById("gateway-uptime");
const quota = document.getElementById("quota");
const decisions = document.getElementById("decisions");
const notice = document.getElementById("notice");
const autostart = document.getElementById("autostart");
const startButton = document.getElementById("start");
const stopButton = document.getElementById("stop");

function setNotice(message) {
  notice.textContent = message || "";
}

function formatUptime(seconds) {
  if (seconds == null) return "—";
  const total = Math.max(0, Math.floor(seconds));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  if (hours > 0) return `${hours}h ${minutes}m`;
  return `${minutes}m ${total % 60}s`;
}

function renderQuota(rows) {
  quota.replaceChildren();
  if (!Array.isArray(rows) || rows.length === 0) {
    quota.textContent = "No quota rows yet.";
    return;
  }
  for (const row of rows.slice(0, 8)) {
    const item = document.createElement("div");
    item.className = "quota-row";
    const name = document.createElement("span");
    name.textContent = `${row.provider}/${row.model}`;
    const state = document.createElement("span");
    state.textContent = `${row.daily_requests ?? 0} today · ${row.minute_requests ?? 0} this minute · ${row.available ? "available" : row.reason || "blocked"}`;
    item.append(name, state);
    quota.append(item);
  }
}

function renderDecisions(payload) {
  decisions.replaceChildren();
  const rows = Array.isArray(payload?.decisions) ? payload.decisions : [];
  if (rows.length === 0) {
    decisions.textContent = "No decisions recorded.";
    return;
  }
  for (const row of rows.slice(0, 5)) {
    const item = document.createElement("div");
    item.className = "decision-row";
    const name = document.createElement("span");
    name.textContent = row.selected?.model || row.requested_model || "decision";
    const state = document.createElement("span");
    state.textContent = row.reason || row.request_id || "";
    item.append(name, state);
    decisions.append(item);
  }
}

function render(snapshot) {
  const health = snapshot.health;
  const managed = snapshot.managed;
  if (!health) {
    dot.className = "dot bad";
    detail.textContent = "Gateway is not healthy. Start it to use Studio.";
    version.textContent = "—";
    uptime.textContent = "—";
    renderQuota([]);
    renderDecisions(null);
    return;
  }
  dot.className = "dot ok";
  detail.textContent = managed ? "Managed by the desktop app." : "Running outside the desktop app.";
  version.textContent = health.version || "—";
  mode.textContent = snapshot.mode || "—";
  uptime.textContent = formatUptime(snapshot.uptime_seconds);
  renderQuota(snapshot.status?.quota);
  renderDecisions(snapshot.decisions);
}

async function refresh() {
  try {
    const snapshot = await invoke("gateway_snapshot");
    render(snapshot);
    startButton.disabled = Boolean(snapshot.health);
    stopButton.disabled = !snapshot.managed;
    setNotice("");
  } catch (error) {
    dot.className = "dot bad";
    detail.textContent = String(error);
    startButton.disabled = false;
    stopButton.disabled = true;
  }
}

async function action(name, fn) {
  setNotice("");
  try {
    await fn();
    await refresh();
  } catch (error) {
    setNotice(`${name}: ${error}`);
  }
}

startButton.addEventListener("click", () => action("Start failed", () => invoke("gateway_start")));
stopButton.addEventListener("click", () => action("Stop failed", () => invoke("gateway_stop")));
document.getElementById("open-studio").addEventListener("click", () =>
  action("Could not open Studio", () => invoke("open_studio"))
);
autostart.addEventListener("change", () =>
  action("Could not update login setting", () => invoke("set_autostart", { enabled: autostart.checked }))
);

async function loadAutostart() {
  try {
    autostart.checked = Boolean(await invoke("autostart_status"));
  } catch {
    autostart.disabled = true;
  }
}

loadAutostart();
refresh();
setInterval(refresh, 5000);
