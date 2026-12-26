"""Small-sample paired statistics with no third-party dependencies."""

from __future__ import annotations

import csv
import math
import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from statistics import NormalDist
from typing import Any


def _binomial_two_sided(successes: int, trials: int) -> float:
    if trials <= 0:
        return 1.0
    tail = min(successes, trials - successes)
    probability: float = sum(math.comb(trials, index) for index in range(tail + 1)) / (2**trials)
    result: float = min(1.0, 2.0 * probability)
    return result


def mcnemar(
    baseline: Sequence[bool],
    treatment: Sequence[bool],
    *,
    mid_p_threshold: int = 25,
) -> dict[str, float]:
    if len(baseline) != len(treatment):
        raise ValueError("paired outcomes must have equal length")
    baseline_only = sum(
        1 for left, right in zip(baseline, treatment, strict=True) if left and not right
    )
    treatment_only = sum(
        1 for left, right in zip(baseline, treatment, strict=True) if right and not left
    )
    discordant = baseline_only + treatment_only
    exact = _binomial_two_sided(treatment_only, discordant)
    if discordant >= mid_p_threshold:
        observed = math.comb(discordant, treatment_only) / (2**discordant)
        p_value = max(0.0, min(1.0, exact - observed / 2.0))
        method = "mid-p"
    else:
        p_value = exact
        method = "exact"
    if baseline_only == 0 and treatment_only == 0:
        odds_ratio = 1.0
    elif baseline_only == 0:
        odds_ratio = math.inf
    elif treatment_only == 0:
        odds_ratio = 0.0
    else:
        odds_ratio = treatment_only / baseline_only
    return {
        "baseline_only": float(baseline_only),
        "treatment_only": float(treatment_only),
        "discordant": float(discordant),
        "p_value": p_value,
        "odds_ratio": odds_ratio,
        "method": 0.0 if method == "exact" else 1.0,
    }


def _rank(values: Sequence[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda index: values[index])
    ranks = [0.0] * len(values)
    index = 0
    while index < len(order):
        end = index
        while end + 1 < len(order) and values[order[end + 1]] == values[order[index]]:
            end += 1
        average = (index + end + 2) / 2.0
        for position in range(index, end + 1):
            ranks[order[position]] = average
        index = end + 1
    return ranks


def wilcoxon(differences: Sequence[float]) -> dict[str, float]:
    nonzero = [float(value) for value in differences if value != 0.0]
    n = len(nonzero)
    if n == 0:
        return {"n": 0.0, "statistic": 0.0, "p_value": 1.0, "effect_size": 0.0}
    ranks = _rank([abs(value) for value in nonzero])
    positive = sum(rank for rank, value in zip(ranks, nonzero, strict=True) if value > 0)
    negative = sum(rank for rank, value in zip(ranks, nonzero, strict=True) if value < 0)
    statistic = min(positive, negative)
    expected = n * (n + 1) / 4.0
    variance = n * (n + 1) * (2 * n + 1) / 24.0
    groups: dict[float, int] = {}
    for value in nonzero:
        groups[abs(value)] = groups.get(abs(value), 0) + 1
    tie_correction = sum(count**3 - count for count in groups.values()) / 48.0
    variance = max(1e-12, variance - tie_correction)
    z_value = (abs(positive - expected) - 0.5) / math.sqrt(variance)
    p_value = min(1.0, 2.0 * (1.0 - NormalDist().cdf(abs(z_value))))
    effect = (positive - negative) / (n * (n + 1) / 2.0)
    return {
        "n": float(n),
        "statistic": statistic,
        "p_value": p_value,
        "effect_size": effect,
        "z_value": z_value,
    }


def bootstrap_ci(
    values: Sequence[float],
    *,
    statistic: Callable[[Sequence[float]], float] | None = None,
    resamples: int = 10_000,
    seed: int = 20261202,
    confidence: float = 0.95,
) -> tuple[float, float]:
    if not values:
        raise ValueError("values must not be empty")
    function = statistic or (lambda sample: sum(sample) / len(sample))
    rng = random.Random(seed)
    estimates = [
        function([values[rng.randrange(len(values))] for _ in values]) for _ in range(resamples)
    ]
    estimates.sort()
    alpha = (1.0 - confidence) / 2.0
    low = estimates[int(alpha * (resamples - 1))]
    high = estimates[int((1.0 - alpha) * (resamples - 1))]
    return low, high


def bca_ci(
    values: Sequence[float],
    *,
    statistic: Callable[[Sequence[float]], float] | None = None,
    resamples: int = 10_000,
    seed: int = 20261202,
    confidence: float = 0.95,
) -> tuple[float, float]:
    if len(values) < 2:
        value = float(values[0]) if values else 0.0
        return value, value
    function = statistic or (lambda sample: sum(sample) / len(sample))
    point = function(values)
    rng = random.Random(seed)
    estimates = [
        function([values[rng.randrange(len(values))] for _ in values]) for _ in range(resamples)
    ]
    estimates.sort()
    proportion = sum(1 for estimate in estimates if estimate < point) / resamples
    proportion = min(1.0 - 1e-9, max(1e-9, proportion))
    z0 = NormalDist().inv_cdf(proportion)
    jackknife = [function(list(values[:i]) + list(values[i + 1 :])) for i in range(len(values))]
    mean_jack = sum(jackknife) / len(jackknife)
    numerator = sum((mean_jack - value) ** 3 for value in jackknife)
    denominator = 6.0 * (sum((mean_jack - value) ** 2 for value in jackknife) ** 1.5)
    acceleration = numerator / denominator if denominator else 0.0
    alpha = (1.0 - confidence) / 2.0
    normal = NormalDist()
    bounds = []
    for quantile in (alpha, 1.0 - alpha):
        z_alpha = normal.inv_cdf(quantile)
        adjusted = normal.cdf(z0 + (z0 + z_alpha) / max(1e-9, 1.0 - acceleration * (z0 + z_alpha)))
        bounds.append(estimates[min(resamples - 1, max(0, int(adjusted * (resamples - 1))))])
    return bounds[0], bounds[1]


@dataclass(frozen=True)
class PairedResult:
    n: int
    baseline_rate: float
    treatment_rate: float
    risk_difference: float
    ci_low: float
    ci_high: float
    p_value: float
    effect_size: float
    method: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "n": self.n,
            "baseline_rate": self.baseline_rate,
            "treatment_rate": self.treatment_rate,
            "risk_difference": self.risk_difference,
            "ci_low": self.ci_low,
            "ci_high": self.ci_high,
            "p_value": self.p_value,
            "effect_size": self.effect_size,
            "method": self.method,
        }


def paired_binary(
    baseline: Sequence[bool],
    treatment: Sequence[bool],
    *,
    seed: int = 20261202,
    resamples: int = 10_000,
) -> PairedResult:
    if len(baseline) != len(treatment) or not baseline:
        raise ValueError("paired outcomes must be non-empty and equal length")
    differences = [
        float(right) - float(left) for left, right in zip(baseline, treatment, strict=True)
    ]
    test = mcnemar(baseline, treatment)
    low, high = bca_ci(differences, resamples=resamples, seed=seed)
    return PairedResult(
        n=len(baseline),
        baseline_rate=sum(baseline) / len(baseline),
        treatment_rate=sum(treatment) / len(treatment),
        risk_difference=sum(differences) / len(differences),
        ci_low=low,
        ci_high=high,
        p_value=test["p_value"],
        effect_size=float(test["odds_ratio"]),
        method="mid-p McNemar" if test["method"] == 1.0 else "exact McNemar",
    )


def holm(p_values: Sequence[float]) -> list[float]:
    indexed = sorted(enumerate(p_values), key=lambda item: item[1])
    adjusted = [1.0] * len(p_values)
    running = 0.0
    for rank, (index, value) in enumerate(indexed):
        candidate = min(1.0, (len(p_values) - rank) * value)
        running = max(running, candidate)
        adjusted[index] = running
    return adjusted


def write_csv(path: str | Path, rows: Sequence[dict[str, Any]]) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        target.write_text("", encoding="utf-8")
        return target
    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return target


def write_markdown(path: str | Path, rows: Sequence[dict[str, Any]], caption: str) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        target.write_text(f"# {caption}\n\nNo rows.\n", encoding="utf-8")
        return target
    columns = list(rows[0])
    lines = [f"# {caption}", "", "| " + " | ".join(columns) + " |"]
    lines.append("|" + "|".join("---" for _ in columns) + "|")
    for row in rows:
        lines.append("| " + " | ".join(str(row.get(column, "")) for column in columns) + " |")
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def write_svg_bar_chart(
    path: str | Path,
    *,
    title: str,
    labels: Sequence[str],
    values: Sequence[float],
    caption: str,
    width: int = 900,
    height: int = 420,
) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    maximum = max(values, default=1.0) or 1.0
    left = 60
    bottom = height - 70
    chart_width = width - 120
    bar_width = chart_width / max(1, len(values))
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        f'<text x="{left}" y="28" font-family="sans-serif" font-size="18">{title}</text>',
    ]
    for index, (label, value) in enumerate(zip(labels, values, strict=True)):
        x_value = left + index * bar_width + 8
        bar_height = (bottom - 50) * max(0.0, value) / maximum
        y_value = bottom - bar_height
        parts.append(
            f'<rect x="{x_value:.1f}" y="{y_value:.1f}" width="{bar_width - 16:.1f}" '
            f'height="{bar_height:.1f}" fill="#2f6fed"/>'
        )
        parts.append(
            f'<text x="{x_value + (bar_width - 16) / 2:.1f}" y="{y_value - 6:.1f}" '
            f'font-family="sans-serif" font-size="11" text-anchor="middle">{value:.3f}</text>'
        )
        parts.append(
            f'<text x="{x_value + (bar_width - 16) / 2:.1f}" y="{bottom + 18:.1f}" '
            f'font-family="sans-serif" font-size="10" text-anchor="middle">{label}</text>'
        )
    parts.append(
        f'<text x="{left}" y="{height - 18}" font-family="sans-serif" font-size="10">'
        f"{caption}</text>"
    )
    parts.append("</svg>")
    target.write_text("\n".join(parts) + "\n", encoding="utf-8")
    return target
