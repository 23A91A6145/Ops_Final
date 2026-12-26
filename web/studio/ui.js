import { icon } from "./icons.js";
import {
  clamp,
  compactNumber,
  countdown,
  formatDuration,
  formatUsd,
  humanize,
  initials,
  percent,
  providerIndex,
  quotaState,
  relativeTime,
  safePercent,
  statusTone,
} from "./lib.js";

export function esc(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

export function cls(...values) {
  return values.filter(Boolean).join(" ");
}

export function badge(text, tone = "neutral", iconName = "") {
  return `<span class="badge tone-${esc(tone)}">${iconName ? icon(iconName, { size: 12 }) : ""}<span>${esc(text)}</span></span>`;
}

export function chip(text, { tone = "neutral", iconName = "", mono = false } = {}) {
  return `<span class="chip tone-${esc(tone)}${mono ? " mono" : ""}">${iconName ? icon(iconName, { size: 13 }) : ""}${esc(text)}</span>`;
}

export function kbd(keys) {
  const list = Array.isArray(keys) ? keys : [keys];
  return `<span class="kbd-group">${list.map((key) => `<kbd>${esc(key)}</kbd>`).join("")}</span>`;
}

export function button({
  label,
  iconName = "",
  tone = "secondary",
  size = "md",
  action = "",
  attrs = "",
  type = "button",
  iconOnly = false,
} = {}) {
  return `<button type="${type}" class="btn btn-${esc(tone)} btn-${esc(size)}${iconOnly ? " btn-icon" : ""}"${action ? ` data-action="${esc(action)}"` : ""} ${attrs}>${iconName ? icon(iconName, { size: size === "sm" ? 15 : 17 }) : ""}${iconOnly ? `<span class="sr-only">${esc(label)}</span>` : label ? `<span>${esc(label)}</span>` : ""}</button>`;
}

export function providerLogo(name, size = "md") {
  return `<span class="provider-logo logo-${size} p-${providerIndex(name)}" aria-hidden="true">${esc(initials(name))}</span>`;
}

export function providerChip(provider, { model = "" } = {}) {
  return `<span class="provider-chip p-${providerIndex(provider)}"><i></i>${esc(provider)}${model ? `<span class="muted">/${esc(model)}</span>` : ""}</span>`;
}

export function modelChip(model) {
  return `<span class="model-chip mono">${icon("cpu", { size: 12 })}${esc(model || "unknown")}</span>`;
}

export function statusDot(tone = "neutral", label = "") {
  return `<span class="status-dot tone-${esc(tone)} ${label ? "has-label" : ""}">${label ? `<i></i><span>${esc(label)}</span>` : "<i></i>"}</span>`;
}

export function ring(value, { size = 64, stroke = 6, tone = "accent", label = "", sub = "" } = {}) {
  const pct = Math.round(clamp(value) * 100);
  return `<div class="ring-wrap" style="--ring-size:${Number(size)}px">
    <svg class="ring" viewBox="0 0 42 42" width="${Number(size)}" height="${Number(size)}" role="img" aria-label="${esc(label || `${pct} percent`)}">
      <circle class="ring-track" cx="21" cy="21" r="17.5" fill="none" stroke-width="${Number(stroke)}"/>
      <circle class="ring-value tone-${esc(tone)}" cx="21" cy="21" r="17.5" fill="none" stroke-width="${Number(stroke)}" pathLength="100" stroke-dasharray="${pct} 100" transform="rotate(-90 21 21)"/>
    </svg>
    <span class="ring-label"><strong>${pct}%</strong>${sub ? `<small>${esc(sub)}</small>` : ""}</span>
  </div>`;
}

export function sparkline(values, { width = 140, height = 40, tone = "accent", label = "" } = {}) {
  const list = (values || []).map((value) => Number(value) || 0);
  if (!list.length) return `<div class="spark-empty">no samples</div>`;
  const max = Math.max(...list, 1);
  const min = Math.min(...list, 0);
  const span = Math.max(1, max - min);
  const step = list.length > 1 ? width / (list.length - 1) : width;
  const points = list.map((value, index) => {
    const x = list.length > 1 ? index * step : width / 2;
    const y = height - 3 - ((value - min) / span) * (height - 6);
    return [x, y];
  });
  const line = points.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
  const area = `0,${height} ${line} ${width},${height}`;
  return `<svg class="sparkline tone-${esc(tone)}" viewBox="0 0 ${width} ${height}" width="${width}" height="${height}" role="img" aria-label="${esc(label || "trend")}" preserveAspectRatio="none">
    <polygon class="spark-area" points="${area}"/>
    <polyline class="spark-line" points="${line}"/>
  </svg>`;
}

export function bars(items, { height = 110, emptyLabel = "No data yet" } = {}) {
  const list = (items || []).filter((item) => item && item.label !== undefined);
  if (!list.length) return `<div class="chart-empty">${esc(emptyLabel)}</div>`;
  const max = Math.max(...list.map((item) => Number(item.value) || 0), 1);
  return `<div class="bars" style="--bars-height:${Number(height)}px" role="img" aria-label="bar chart">
    ${list
      .map((item) => {
        const pct = Math.round(((Number(item.value) || 0) / max) * 100);
        return `<div class="bar-col" title="${esc(item.label)}: ${esc(item.value)}">
          <span class="bar-value">${esc(item.display ?? compactNumber(item.value))}</span>
          <span class="bar-track"><span class="bar-fill tone-${esc(item.tone || "accent")}" style="height:${pct}%"></span></span>
          <span class="bar-label">${esc(item.label)}</span>
        </div>`;
      })
      .join("")}
  </div>`;
}

export function progress(value, { tone = "accent", label = "" } = {}) {
  const pct = Math.round(clamp(value) * 100);
  return `<div class="progress-wrap"${label ? ` aria-label="${esc(label)}"` : ""}>
    <div class="progress"><span class="tone-${esc(tone)}" style="width:${pct}%"></span></div>
    <span class="progress-value mono">${pct}%</span>
  </div>`;
}

export function statCard({ label, value, hint = "", iconName = "", tone = "neutral", spark = null, delta = "" }) {
  return `<article class="stat-card tone-${esc(tone)}">
    <div class="stat-head"><span>${esc(label)}</span>${iconName ? `<span class="stat-icon">${icon(iconName, { size: 16 })}</span>` : ""}</div>
    <div class="stat-value">${esc(value)}</div>
    <div class="stat-foot">${delta ? `<span class="delta">${esc(delta)}</span>` : ""}<span>${esc(hint)}</span>${spark ? sparkline(spark, { width: 96, height: 26, tone, label: `${label} trend` }) : ""}</div>
  </article>`;
}

export function section({ eyebrow = "", title, sub = "", action = "", id = "" } = {}) {
  return `<header class="section-head"${id ? ` id="${esc(id)}"` : ""}>
    <div>${eyebrow ? `<div class="eyebrow">${esc(eyebrow)}</div>` : ""}<h2>${esc(title)}</h2>${sub ? `<p>${esc(sub)}</p>` : ""}</div>
    ${action ? `<div class="section-actions">${action}</div>` : ""}
  </header>`;
}

export function panel({ title = "", sub = "", body = "", action = "", className = "", id = "" } = {}) {
  return `<section class="panel ${esc(className)}"${id ? ` id="${esc(id)}"` : ""}>
    ${title ? `<header class="panel-head"><div><h3>${esc(title)}</h3>${sub ? `<p>${esc(sub)}</p>` : ""}</div>${action ? `<div class="panel-actions">${action}</div>` : ""}</header>` : ""}
    <div class="panel-body">${body}</div>
  </section>`;
}

export function emptyState({ iconName = "sparkles", title, body = "", action = "", tone = "accent", level = 4 } = {}) {
  const tag = `h${Math.min(6, Math.max(2, Number(level) || 4))}`;
  return `<div class="empty-state tone-${esc(tone)}">
    <span class="empty-icon">${icon(iconName, { size: 26 })}</span>
    <${tag}>${esc(title)}</${tag}>
    ${body ? `<p>${esc(body)}</p>` : ""}
    ${action ? `<div class="empty-action">${action}</div>` : ""}
  </div>`;
}

export function skeleton(lines = 3) {
  return `<div class="skeleton" aria-hidden="true">${Array.from({ length: lines }, (_, index) => `<span style="width:${88 - index * 11}%"></span>`).join("")}</div>`;
}

export function kv(rows) {
  return `<dl class="kv">${rows
    .map(([key, value, mono = false]) => `<div><dt>${esc(key)}</dt><dd class="${mono ? "mono" : ""}">${value === undefined || value === null || value === "" ? "—" : typeof value === "string" ? esc(value) : value}</dd></div>`)
    .join("")}</dl>`;
}

export function quotaBar(row) {
  const used = Number(row?.requests_used) || 0;
  const limit = Number(row?.requests_limit) || 0;
  const state = quotaState(used, limit, row?.available !== false);
  const pct = limit ? percent(used, limit) : 0;
  const tones = { healthy: "ok", watch: "info", near: "warn", limited: "danger", unknown: "neutral" };
  return `<div class="quota-row tone-${tones[state]}">
    <div class="quota-head">
      <span class="quota-name">${providerChip(row?.provider || "unknown", { model: row?.model || "" })}</span>
      <span class="quota-state">${statusDot(tones[state], humanize(state))}</span>
    </div>
    <div class="quota-meter">
      <div class="progress"><span class="tone-${tones[state]}" style="width:${pct}%"></span></div>
      <span class="mono">${limit ? `${used}/${limit}` : used ? `${used}/?` : "no data"}</span>
    </div>
    <div class="quota-foot">
      <span>${esc(row?.reason || (state === "unknown" ? "quota unknown" : `${pct}% used`))}</span>
      <span class="mono">${esc(countdown(row?.next_reset || row?.retry_at))}</span>
    </div>
  </div>`;
}

export function providerStatus(provider) {
  if (!provider.enabled) return badge("disabled", "neutral", "pause");
  if (provider.health?.ok === false || provider.health?.status === "down") return badge("down", "danger", "circleAlert");
  if (provider.health?.ok === true || provider.health?.status === "ok") return badge("online", "ok", "circleCheck");
  if (provider.key_present) return badge("ready", "info", "key");
  return badge("needs key", "warn", "key");
}

export function costBadge(cost, paid = false) {
  const value = Number(cost) || 0;
  if (paid) return badge(`${formatUsd(value)} paid`, "warn", "wallet");
  return badge(value ? formatUsd(value) : "free", value ? "info" : "ok", value ? "wallet" : "check");
}

export function privacyBadge(safe) {
  return safe ? badge("private safe", "ok", "shieldCheck") : badge("training risk", "warn", "alert");
}

export function decisionTerms(candidate) {
  const terms = Array.isArray(candidate?.terms) ? candidate.terms : [];
  if (!terms.length) return `<span class="muted">no score terms recorded</span>`;
  const max = Math.max(...terms.map((term) => Math.abs(Number(term.value) || 0)), 0.0001);
  return `<div class="term-list">${terms
    .slice(0, 8)
    .map((term) => {
      const value = Number(term.value) || 0;
      const width = Math.round((Math.abs(value) / max) * 100);
      return `<div class="term"><span class="term-name">${esc(humanize(term.term))}</span><span class="term-track"><span class="term-fill ${value >= 0 ? "positive" : "negative"}" style="width:${width}%"></span></span><span class="term-value mono">${value.toFixed(2)}</span></div>`;
    })
    .join("")}</div>`;
}

export function etaBand(p50, p90, now = Date.now() / 1000) {
  const low = Number(p50) || now;
  const high = Number(p90) || low;
  const span = Math.max(high - now, 1);
  return `<div class="eta-band" role="img" aria-label="ETA p50 ${formatDuration(low - now)}, p90 ${formatDuration(high - now)}">
    <span class="eta-track"><span class="eta-fill" style="width:100%"></span><span class="eta-p50" style="left:${Math.min(100, Math.round(((low - now) / span) * 100))}%"></span></span>
    <span class="eta-labels"><span class="mono">p50 ${esc(formatDuration(low - now))}</span><span class="mono">p90 ${esc(formatDuration(high - now))}</span></span>
  </div>`;
}

export function toggleRow({ label, sub = "", action, checked = false, tone = "accent", attrs = "" }) {
  return `<div class="toggle-row">
    <div><strong>${esc(label)}</strong>${sub ? `<p>${esc(sub)}</p>` : ""}</div>
    <button type="button" class="switch ${checked ? "on" : ""} tone-${esc(tone)}" role="switch" aria-checked="${checked ? "true" : "false"}" aria-label="${esc(label)}" data-action="${esc(action)}" ${attrs}><span></span></button>
  </div>`;
}

export function codeBlock(code, { lang = "json", copy = true } = {}) {
  return `<div class="code-block">
    <div class="code-head"><span class="mono">${esc(lang)}</span>${copy ? `<button type="button" class="btn btn-ghost btn-sm" data-action="copy" data-copy="${esc(code)}">${icon("copy", { size: 14 })}<span>Copy</span></button>` : ""}</div>
    <pre class="mono"><code>${esc(code)}</code></pre>
  </div>`;
}

export function timeline(items) {
  if (!items || !items.length) return `<div class="chart-empty">No steps yet</div>`;
  return `<ol class="timeline">${items
    .map((item) => {
      const tone = statusTone(item.status || item.risk || "pending");
      return `<li class="timeline-item tone-${tone}">
        <span class="timeline-marker">${icon(item.iconName || (tone === "ok" ? "check" : tone === "danger" ? "x" : "dot"), { size: 13 })}</span>
        <div class="timeline-body"><strong>${esc(item.title || "Step")}</strong>${item.sub ? `<p>${esc(item.sub)}</p>` : ""}</div>
        ${item.meta ? `<span class="timeline-meta">${item.meta}</span>` : ""}
      </li>`;
    })
    .join("")}</ol>`;
}

export function avatar(user) {
  const label = user?.email ? String(user.email).slice(0, 2).toUpperCase() : "OP";
  return `<span class="avatar" title="${esc(user?.email || "local operator")}">${esc(label)}</span>`;
}

export function trend(values) {
  const list = (values || []).map((value) => Number(value) || 0);
  if (list.length < 2) return "flat";
  return list[list.length - 1] >= list[0] ? "up" : "down";
}

export function timeAgo(value) {
  return relativeTime(value);
}

export function safe(value, fallback = "—") {
  return value === undefined || value === null || value === "" ? fallback : value;
}

export function pct(value) {
  return `${safePercent(value)}%`;
}

export function usd(value) {
  return formatUsd(value);
}

export { icon };
