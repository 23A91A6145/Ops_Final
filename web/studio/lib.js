export function clamp(value, minimum = 0, maximum = 1) {
  const number = Number(value);
  if (!Number.isFinite(number)) return minimum;
  return Math.min(maximum, Math.max(minimum, number));
}

export function percent(value, limit) {
  const used = Number(value) || 0;
  const cap = Number(limit) || 0;
  if (cap <= 0) return used > 0 ? 100 : 0;
  return Math.round(clamp(used / cap) * 100);
}

export function formatDuration(seconds) {
  const total = Math.max(0, Math.round(Number(seconds) || 0));
  if (total < 60) return `${total}s`;
  const minutes = Math.floor(total / 60);
  const rest = total % 60;
  if (minutes < 60) return rest ? `${minutes}m ${rest}s` : `${minutes}m`;
  const hours = Math.floor(minutes / 60);
  const minuteRest = minutes % 60;
  return minuteRest ? `${hours}h ${minuteRest}m` : `${hours}h`;
}

export function formatTime(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return new Intl.DateTimeFormat(undefined, {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  }).format(date);
}

export function formatDate(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return new Intl.DateTimeFormat(undefined, {
    year: "numeric",
    month: "short",
    day: "2-digit",
  }).format(date);
}

export function formatUsd(value) {
  const number = Number(value) || 0;
  return new Intl.NumberFormat(undefined, {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 4,
  }).format(number);
}

export function formatBytes(value) {
  const bytes = Math.max(0, Number(value) || 0);
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1).replace(/\.0$/, "")} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1).replace(/\.0$/, "")} MB`;
}

export function compactNumber(value) {
  const number = Number(value) || 0;
  const abs = Math.abs(number);
  if (abs >= 1_000_000) return `${(number / 1_000_000).toFixed(1).replace(/\.0$/, "")}M`;
  if (abs >= 1_000) return `${(number / 1_000).toFixed(1).replace(/\.0$/, "")}k`;
  return String(Math.round(number));
}

export function initials(value) {
  const words = String(value || "")
    .split(/[^a-zA-Z0-9]+/)
    .filter(Boolean);
  if (!words.length) return "·";
  if (words.length === 1) return words[0].slice(0, 2).toUpperCase();
  return (words[0][0] + words[1][0]).toUpperCase();
}

export function humanize(value) {
  const text = String(value ?? "")
    .replace(/[_-]+/g, " ")
    .trim();
  if (!text) return "Unknown";
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export function relativeTime(value, now = Date.now()) {
  let stamp = value;
  if (typeof value === "string") {
    stamp = new Date(value).getTime();
  } else if (typeof value === "number") {
    stamp = value < 1e12 ? value * 1000 : value;
  }
  if (stamp === undefined || stamp === null || !Number.isFinite(Number(stamp))) return "unknown";
  const delta = Math.round((now - Number(stamp)) / 1000);
  if (!Number.isFinite(delta)) return "unknown";
  if (delta < 5) return "just now";
  if (delta < 60) return `${delta}s ago`;
  if (delta < 3600) return `${Math.floor(delta / 60)}m ago`;
  if (delta < 86400) return `${Math.floor(delta / 3600)}h ago`;
  return `${Math.floor(delta / 86400)}d ago`;
}

export function secondsUntil(value, now = Date.now()) {
  if (value === undefined || value === null) return null;
  const stamp = typeof value === "number" ? (value < 1e12 ? value * 1000 : value) : new Date(value).getTime();
  if (!Number.isFinite(stamp)) return null;
  return Math.round((stamp - now) / 1000);
}

export function countdown(value, now = Date.now()) {
  const seconds = secondsUntil(value, now);
  if (seconds === null) return "no reset";
  if (seconds <= 0) return "resetting";
  if (seconds < 3600) return `${Math.ceil(seconds / 60)}m`;
  if (seconds < 86400) return `${Math.ceil(seconds / 3600)}h`;
  return `${Math.ceil(seconds / 86400)}d`;
}

export function quotaState(used, limit, available = true) {
  if (available === false) return "limited";
  const cap = Number(limit) || 0;
  if (cap <= 0) return "unknown";
  const ratio = clamp(Number(used) / cap);
  if (ratio >= 0.95) return "limited";
  if (ratio >= 0.85) return "near";
  if (ratio >= 0.6) return "watch";
  return "healthy";
}

export function statusTone(status) {
  const value = String(status || "").toLowerCase();
  if (["completed", "complete", "success", "passed", "ok", "healthy", "available", "signed_in"].includes(value)) {
    return "ok";
  }
  if (["failed", "error", "blocked", "denied", "limited", "exhausted", "danger"].includes(value)) {
    return "danger";
  }
  if (["running", "pending", "queued", "waiting", "watch", "warn", "warning"].includes(value)) {
    return "warn";
  }
  if (["info", "planned", "paused", "unknown"].includes(value)) return "info";
  return "neutral";
}

export function providerIndex(name) {
  const text = String(name || "");
  let hash = 0;
  for (let index = 0; index < text.length; index += 1) {
    hash = (hash * 31 + text.charCodeAt(index)) % 7;
  }
  return hash + 1;
}

export function fuzzyScore(query, text) {
  const needle = String(query || "").trim().toLowerCase();
  const haystack = String(text || "").toLowerCase();
  if (!needle) return 0;
  if (!haystack) return -1;
  const direct = haystack.indexOf(needle);
  if (direct >= 0) return 1000 - direct;
  let score = 0;
  let cursor = 0;
  for (const char of needle) {
    const found = haystack.indexOf(char, cursor);
    if (found < 0) return -1;
    score += Math.max(1, 30 - (found - cursor));
    cursor = found + 1;
  }
  return score;
}

export function estimateTokens(text) {
  return Math.max(1, Math.ceil(String(text || "").length / 4));
}

export function parseLines(value) {
  return String(value || "")
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
}

export function safePercent(value) {
  const number = Number(value);
  if (!Number.isFinite(number)) return 0;
  return Math.round(clamp(number) * 100);
}

export function riskLevel(value) {
  const level = String(value || "medium").toLowerCase();
  return ["low", "medium", "high"].includes(level) ? level : "medium";
}

export function confidenceLabel(value) {
  const confidence = clamp(value, 0, 1);
  if (confidence >= 0.75) return "high";
  if (confidence >= 0.5) return "medium";
  return "low";
}

export function deriveAlerts(dashboard) {
  const alerts = [];
  const gate = dashboard?.gate || {};
  if (gate.mode && gate.mode !== "free_only") {
    alerts.push({
      level: "info",
      message: `Cost gate is ${gate.mode.replaceAll("_", " ")}. Paid steps still need consent.`,
    });
  }
  for (const quota of dashboard?.quotas || []) {
    const used = percent(quota.requests_used, quota.requests_limit);
    if (!quota.available) {
      alerts.push({
        level: "danger",
        message: `${quota.provider}/${quota.model} is unavailable: ${quota.reason || "quota exhausted"}.`,
      });
    } else if (used >= 80) {
      alerts.push({
        level: "warning",
        message: `${quota.provider}/${quota.model} is ${used}% used before reset.`,
      });
    }
  }
  for (const forecast of dashboard?.forecasts || []) {
    const remaining = Number(forecast.remaining);
    if (Number.isFinite(remaining) && remaining <= 0) {
      alerts.push({
        level: "danger",
        message: `${forecast.provider}/${forecast.model}: no ${forecast.kind} quota left before reset.`,
      });
    } else if (forecast.eta_p50) {
      const eta = Number(forecast.eta_p50) - Date.now() / 1000;
      if (eta > 0 && (forecast.probability_before_reset || 0) >= 0.5) {
        alerts.push({
          level: "warning",
          message: `${forecast.provider}/${forecast.model} may run out in ${formatDuration(eta)}.`,
        });
      }
    }
  }
  const onboarding = dashboard?.onboarding || {};
  if (onboarding.completed === false) {
    alerts.push({ level: "info", message: "Finish onboarding to run the first task." });
  }
  return alerts.slice(0, 6);
}

export function topDecision(dashboard) {
  const decisions = dashboard?.decisions || [];
  if (!decisions.length) return null;
  return decisions[0];
}

export function planBar(plan) {
  const now = plan?.now === undefined || plan?.now === null ? Date.now() / 1000 : Number(plan.now);
  const deadline =
    plan?.deadline === undefined || plan?.deadline === null ? now + 1 : Number(plan.deadline);
  const p50 =
    plan?.eta_p50 === undefined || plan?.eta_p50 === null ? now : Number(plan.eta_p50);
  const p90 =
    plan?.eta_p90 === undefined || plan?.eta_p90 === null ? p50 : Number(plan.eta_p90);
  const span = Math.max(1, deadline - now);
  return {
    p50: Math.round(clamp((p50 - now) / span) * 100),
    p90: Math.round(clamp((p90 - now) / span) * 100),
    feasible: Boolean(plan?.feasible),
  };
}
