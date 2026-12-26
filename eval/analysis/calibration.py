"""Calibration plots and Brier scores for success predictions.

Writes a CSV of reliability-bin statistics and a PNG reliability diagram using
only the standard library. The plot compares raw logistic outputs with the
fitted Platt calibration.
"""

from __future__ import annotations

import csv
import json
import struct
import zlib
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ops.router.predict import SuccessPredictor, SuccessRecord

BINS = 10
WIDTH = 640
HEIGHT = 480
MARGIN = 48


@dataclass(frozen=True)
class CalibrationResult:
    samples: int
    brier_before: float
    brier_after: float
    ece_before: float
    ece_after: float
    calibration: tuple[float, float]
    bins: tuple[dict[str, float], ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "samples": self.samples,
            "brier_before": round(self.brier_before, 6),
            "brier_after": round(self.brier_after, 6),
            "ece_before": round(self.ece_before, 6),
            "ece_after": round(self.ece_after, 6),
            "platt_slope": round(self.calibration[0], 4),
            "platt_bias": round(self.calibration[1], 4),
            "bins": [dict(item) for item in self.bins],
        }


def _probabilities(predictor: SuccessPredictor, records: Sequence[SuccessRecord]) -> list[float]:
    return [
        predictor.predict(
            row.task_type,
            row.model,
            row.context_tokens,
            row.step_index,
            row.escalation_level,
        )
        for row in records
    ]


def _score(probabilities: Sequence[float], records: Sequence[SuccessRecord]) -> tuple[float, float]:
    if not records:
        return 0.0, 0.0
    brier = 0.0
    gaps = [0.0] * BINS
    counts = [0] * BINS
    for probability, row in zip(probabilities, records, strict=True):
        target = 1.0 if row.success else 0.0
        brier += (probability - target) ** 2
        bucket = min(BINS - 1, int(probability * BINS))
        gaps[bucket] += target - probability
        counts[bucket] += 1
    ece = sum(
        counts[index] / len(records) * abs(gaps[index] / counts[index])
        for index in range(BINS)
        if counts[index]
    )
    return brier / len(records), ece


def analyse(records: Sequence[SuccessRecord]) -> CalibrationResult:
    """Fit Platt calibration and compute before/after Brier and ECE."""

    fitted = SuccessPredictor().fit(list(records))
    raw = SuccessPredictor(
        weights=fitted.weights,
        calibration=(1.0, 0.0),
        samples=fitted.samples,
    )
    before = _probabilities(raw, records)
    after = _probabilities(fitted, records)
    brier_before, ece_before = _score(before, records)
    brier_after, ece_after = _score(after, records)
    bins: list[dict[str, float]] = []
    for index in range(BINS):
        rows = [
            (probability, row)
            for probability, row in zip(after, records, strict=True)
            if min(BINS - 1, int(probability * BINS)) == index
        ]
        lo = index / BINS
        hi = (index + 1) / BINS
        bins.append(
            {
                "bin": float(index),
                "lower": lo,
                "upper": hi,
                "count": float(len(rows)),
                "mean_confidence": (
                    sum(probability for probability, _ in rows) / len(rows) if rows else 0.0
                ),
                "observed_rate": (
                    sum(1.0 for _, row in rows if row.success) / len(rows) if rows else 0.0
                ),
            }
        )
    return CalibrationResult(
        samples=len(records),
        brier_before=brier_before,
        brier_after=brier_after,
        ece_before=ece_before,
        ece_after=ece_after,
        calibration=fitted.calibration,
        bins=tuple(bins),
    )


def _png_chunk(kind: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + kind
        + data
        + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    )


def _blank() -> list[list[tuple[int, int, int]]]:
    return [[(255, 255, 255) for _ in range(WIDTH)] for _ in range(HEIGHT)]


def _point(
    pixels: list[list[tuple[int, int, int]]],
    x: int,
    y: int,
    color: tuple[int, int, int],
) -> None:
    if 0 <= x < WIDTH and 0 <= y < HEIGHT:
        pixels[y][x] = color


def _line(
    pixels: list[list[tuple[int, int, int]]],
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    color: tuple[int, int, int],
) -> None:
    dx = abs(x1 - x0)
    dy = abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx - dy
    while True:
        _point(pixels, x0, y0, color)
        if x0 == x1 and y0 == y1:
            break
        doubled = 2 * err
        if doubled > -dy:
            err -= dy
            x0 += sx
        if doubled < dx:
            err += dx
            y0 += sy


def _encode_png(pixels: list[list[tuple[int, int, int]]]) -> bytes:
    raw = bytearray()
    for row in pixels:
        raw.append(0)
        for red, green, blue in row:
            raw.extend((red, green, blue))
    header = struct.pack(">IIBBBBB", WIDTH, HEIGHT, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", header)
        + _png_chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + _png_chunk(b"IEND", b"")
    )


def _canvas(result: CalibrationResult) -> bytes:
    pixels = _blank()
    plot = WIDTH - 2 * MARGIN
    span = HEIGHT - 2 * MARGIN

    def coords(value: float) -> tuple[int, int]:
        x = MARGIN + int(max(0.0, min(1.0, value)) * plot)
        y = HEIGHT - MARGIN - int(max(0.0, min(1.0, value)) * span)
        return x, y

    for offset in range(0, BINS + 1):
        value = offset / BINS
        x, _ = coords(value)
        _, y = coords(value)
        _line(pixels, x, MARGIN, x, HEIGHT - MARGIN, (230, 230, 230))
        _line(pixels, MARGIN, y, WIDTH - MARGIN, y, (230, 230, 230))
    _line(pixels, MARGIN, HEIGHT - MARGIN, WIDTH - MARGIN, MARGIN, (170, 170, 170))
    _line(pixels, MARGIN, HEIGHT - MARGIN, WIDTH - MARGIN, HEIGHT - MARGIN, (0, 0, 0))
    _line(pixels, MARGIN, MARGIN, MARGIN, HEIGHT - MARGIN, (0, 0, 0))

    points = [coords(item["mean_confidence"]) for item in result.bins if item["count"] > 0]
    observed = [coords(item["observed_rate"]) for item in result.bins if item["count"] > 0]
    for (x0, y0), (x1, y1) in zip(points, points[1:], strict=False):
        _line(pixels, x0, y0, x1, y1, (30, 80, 200))
    for x, y in observed:
        for dx in range(-3, 4):
            for dy in range(-3, 4):
                if dx * dx + dy * dy <= 9:
                    _point(pixels, x + dx, y + dy, (200, 40, 40))
    return _encode_png(pixels)


def save_report(
    records: Sequence[SuccessRecord],
    output_dir: str | Path,
    *,
    name: str = "all",
) -> dict[str, Path]:
    """Write calibration CSV, PNG, and summary JSON; return their paths."""

    target = Path(output_dir)
    target.mkdir(parents=True, exist_ok=True)
    result = analyse(records)
    csv_path = target / f"calibration_{name}.csv"
    png_path = target / f"calibration_{name}.png"
    json_path = target / f"calibration_{name}.json"
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "bin",
                "lower",
                "upper",
                "count",
                "mean_confidence",
                "observed_rate",
            ],
        )
        writer.writeheader()
        for item in result.bins:
            writer.writerow(item)
    png_path.write_bytes(_canvas(result))
    json_path.write_text(json.dumps(result.as_dict(), sort_keys=True, indent=2), encoding="utf-8")
    return {"csv": csv_path, "png": png_path, "json": json_path}


def load_records(path: str | Path) -> list[SuccessRecord]:
    raw: Any = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError("calibration records must be a JSON list")
    return [SuccessRecord.from_dict(item) for item in raw if isinstance(item, dict)]


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="success calibration report")
    parser.add_argument("records")
    parser.add_argument("--out", default=".ops/eval")
    parser.add_argument("--name", default="all")
    args = parser.parse_args()
    paths = save_report(load_records(args.records), args.out, name=args.name)
    print(json.dumps({key: str(value) for key, value in paths.items()}, indent=2))
