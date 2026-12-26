import assert from "node:assert/strict";
import test from "node:test";

import {
  clamp,
  compactNumber,
  confidenceLabel,
  countdown,
  deriveAlerts,
  estimateTokens,
  formatDuration,
  formatUsd,
  fuzzyScore,
  humanize,
  initials,
  parseLines,
  percent,
  planBar,
  providerIndex,
  quotaState,
  relativeTime,
  riskLevel,
  statusTone,
  topDecision,
} from "../lib.js";

test("percent clamps and handles unknown limits", () => {
  assert.equal(percent(5, 10), 50);
  assert.equal(percent(15, 10), 100);
  assert.equal(percent(0, 0), 0);
  assert.equal(percent(1, 0), 100);
  assert.equal(percent("bad", 10), 0);
});

test("duration and currency stay readable", () => {
  assert.equal(formatDuration(0), "0s");
  assert.equal(formatDuration(65), "1m 5s");
  assert.equal(formatDuration(3660), "1h 1m");
  assert.match(formatUsd(1.234567), /\$1\.2346/);
});

test("risk and confidence levels are constrained", () => {
  assert.equal(riskLevel("HIGH"), "high");
  assert.equal(riskLevel("unexpected"), "medium");
  assert.equal(confidenceLabel(0.8), "high");
  assert.equal(confidenceLabel(0.55), "medium");
  assert.equal(confidenceLabel(0.2), "low");
  assert.equal(clamp(-1), 0);
});

test("deriveAlerts surfaces exhaustion and onboarding", () => {
  const alerts = deriveAlerts({
    onboarding: { completed: false },
    gate: { mode: "free_only" },
    quotas: [
      {
        provider: "groq",
        model: "groq/llama",
        available: false,
        reason: "quota exhausted",
        requests_used: 10,
        requests_limit: 10,
      },
    ],
    forecasts: [
      {
        provider: "groq",
        model: "groq/llama",
        kind: "requests",
        remaining: 0,
      },
    ],
  });
  assert.ok(alerts.some((alert) => alert.level === "danger"));
  assert.ok(alerts.some((alert) => alert.message.includes("Finish onboarding")));
});

test("topDecision and planBar produce stable values", () => {
  assert.equal(topDecision({ decisions: [] }), null);
  assert.equal(topDecision({ decisions: [{ selected: { model: "mock/mid" } }] }).selected.model, "mock/mid");
  const bar = planBar({ now: 0, deadline: 100, eta_p50: 40, eta_p90: 70, feasible: true });
  assert.deepEqual(bar, { p50: 40, p90: 70, feasible: true });
});

test("display helpers keep numbers and names compact", () => {
  assert.equal(compactNumber(999), "999");
  assert.equal(compactNumber(1200), "1.2k");
  assert.equal(compactNumber(2_400_000), "2.4M");
  assert.equal(initials("mock"), "MO");
  assert.equal(initials("large language model"), "LL");
  assert.equal(initials(""), "·");
  assert.equal(humanize("free_only"), "Free only");
  assert.equal(humanize(null), "Unknown");
  assert.equal(estimateTokens("abcdefgh"), 2);
  assert.deepEqual(parseLines(" a\n\n b \n"), ["a", "b"]);
});

test("time and quota helpers degrade safely", () => {
  const now = Date.parse("2026-01-01T12:00:00Z");
  assert.equal(relativeTime(now, now), "just now");
  assert.equal(relativeTime(now - 65_000, now), "1m ago");
  assert.equal(relativeTime("not-a-date", now), "unknown");
  assert.equal(countdown(now + 3_600_000, now), "1h");
  assert.equal(countdown(null, now), "no reset");
  assert.equal(quotaState(0, 10), "healthy");
  assert.equal(quotaState(7, 10), "watch");
  assert.equal(quotaState(9, 10), "near");
  assert.equal(quotaState(10, 10), "limited");
  assert.equal(quotaState(1, 0), "unknown");
});

test("status tones and provider colours are deterministic", () => {
  assert.equal(statusTone("completed"), "ok");
  assert.equal(statusTone("failed"), "danger");
  assert.equal(statusTone("running"), "warn");
  assert.equal(statusTone("planned"), "info");
  assert.equal(statusTone("anything-else"), "neutral");
  assert.equal(providerIndex("mock"), providerIndex("mock"));
  assert.ok(providerIndex("groq") >= 1 && providerIndex("groq") <= 7);
});

test("fuzzyScore ranks direct matches over subsequences", () => {
  assert.ok(fuzzyScore("quota", "Quota Map") > fuzzyScore("qm", "Quota Map"));
  assert.equal(fuzzyScore("zzz", "Quota Map"), -1);
  assert.equal(fuzzyScore("", "anything"), 0);
});
