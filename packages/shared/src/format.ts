const numberFormat = new Intl.NumberFormat("en-US");

export function formatUsd(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  if (value === 0) {
    return "$0.00";
  }
  if (Math.abs(value) < 0.01) {
    return `$${value.toFixed(4)}`;
  }
  return `$${value.toFixed(2)}`;
}

export function formatTokens(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  if (value >= 1_000_000) {
    return `${(value / 1_000_000).toFixed(1)}M`;
  }
  if (value >= 1_000) {
    return `${(value / 1_000).toFixed(1)}K`;
  }
  return numberFormat.format(value);
}

export function formatPercent(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  return `${(value * 100).toFixed(digits)}%`;
}

export function confidenceLabel(value: number | string | null | undefined): string {
  const numeric =
    typeof value === "string" ? Number.parseFloat(value.replace("%", "")) : value ?? NaN;
  if (Number.isNaN(numeric)) {
    return "unknown";
  }
  const scaled = numeric > 1 ? numeric / 100 : numeric;
  if (scaled >= 0.75) {
    return "high";
  }
  if (scaled >= 0.45) {
    return "medium";
  }
  return "low";
}

export function timeAgo(value: number | string | Date | null | undefined): string {
  if (value === null || value === undefined) {
    return "—";
  }
  const stamp =
    value instanceof Date
      ? value.getTime()
      : typeof value === "number"
        ? value * (value < 1e12 ? 1000 : 1)
        : Date.parse(value);
  if (Number.isNaN(stamp)) {
    return "—";
  }
  const seconds = Math.round((Date.now() - stamp) / 1000);
  if (seconds < 0) {
    return "just now";
  }
  if (seconds < 60) {
    return `${seconds}s ago`;
  }
  if (seconds < 3600) {
    return `${Math.round(seconds / 60)}m ago`;
  }
  if (seconds < 86_400) {
    return `${Math.round(seconds / 3600)}h ago`;
  }
  return `${Math.round(seconds / 86_400)}d ago`;
}

const dateTimeFormat = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  hour: "numeric",
  minute: "2-digit",
});

export function formatDateTime(value: number | string | Date | null | undefined): string {
  if (value === null || value === undefined) {
    return "—";
  }
  const stamp =
    value instanceof Date
      ? value.getTime()
      : typeof value === "number"
        ? value * (value < 1e12 ? 1000 : 1)
        : Date.parse(value);
  if (Number.isNaN(stamp)) {
    return "—";
  }
  return dateTimeFormat.format(new Date(stamp));
}

export function truncate(value: string, max = 120): string {
  if (value.length <= max) {
    return value;
  }
  return `${value.slice(0, Math.max(0, max - 1))}…`;
}

export function titleCase(value: string): string {
  return value
    .replace(/[-_]+/g, " ")
    .replace(/\b\w/g, (char) => char.toUpperCase());
}
