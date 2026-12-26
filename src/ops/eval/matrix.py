"""Resumable outcome-matrix runner for the PART_11 benchmark suite."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import shutil
import sys
import tempfile
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict, dataclass, fields
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

from ops.config import VerifierConfig
from ops.eval.suite import load_manifest, verify_suite
from ops.verifier.runner import Verifier

DIFFICULTY_FACTOR = {"easy": 1.05, "medium": 0.9, "hard": 0.75}
_CODE_BLOCK = re.compile(r"```(?:python|py)?\s*(.*?)```", re.DOTALL)


@dataclass(frozen=True)
class MatrixTask:
    task_id: str
    category: str
    difficulty: str
    timeout_seconds: int
    prompt: str


@dataclass(frozen=True)
class ScheduledRun:
    task_id: str
    model: str
    trial: int
    scheduled_hour: int

    @property
    def key(self) -> tuple[str, str, int]:
        return (self.task_id, self.model, self.trial)


@dataclass(frozen=True)
class MatrixRecord:
    suite_hash: str
    task_id: str
    model: str
    trial: int
    passed: bool
    tokens: int
    latency_ms: float
    cost_usd: float
    error: str | None
    status: str
    scheduled_hour: int
    scheduled_at: str
    is_synthetic: bool
    mode: str

    @property
    def key(self) -> tuple[str, str, int]:
        return (self.task_id, self.model, self.trial)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_tasks(suite_root: str | Path) -> list[MatrixTask]:
    root = Path(suite_root)
    verification = verify_suite(root)
    if not verification["valid"]:
        raise ValueError(f"suite hash mismatch: {verification}")
    tasks = []
    for meta_path in sorted(root.glob("*/*/meta.json")):
        metadata = json.loads(meta_path.read_text(encoding="utf-8"))
        readme = (meta_path.parent / "README.md").read_text(encoding="utf-8")
        tasks.append(
            MatrixTask(
                task_id=str(metadata["id"]),
                category=str(metadata["category"]),
                difficulty=str(metadata["difficulty"]),
                timeout_seconds=int(metadata["timeout_seconds"]),
                prompt=readme,
            )
        )
    return tasks


def build_schedule(
    tasks: Sequence[MatrixTask],
    models: Sequence[str],
    *,
    repetitions: int = 1,
    requests_per_hour: int = 60,
) -> list[ScheduledRun]:
    if repetitions < 1:
        raise ValueError("repetitions must be at least 1")
    if requests_per_hour < 1:
        raise ValueError("requests_per_hour must be at least 1")
    schedule = []
    index = 0
    for task in tasks:
        for model in models:
            for trial in range(1, repetitions + 1):
                schedule.append(
                    ScheduledRun(task.task_id, model, trial, index // requests_per_hour)
                )
                index += 1
    return schedule


def _stable_int(*parts: object) -> int:
    material = "|".join(str(part) for part in parts).encode("utf-8")
    return int.from_bytes(hashlib.sha256(material).digest()[:8], "big")


def _model_quality(model: str) -> float:
    name = model.lower()
    if "strong" in name:
        return 0.93
    if "mid" in name:
        return 0.68
    if "weak" in name:
        return 0.36
    return 0.48 + (_stable_int(model) % 47) / 100.0


def _model_cost(model: str) -> float:
    name = model.lower()
    if "free" in name or "local" in name:
        return 0.0
    if "strong" in name:
        return 0.004
    if "mid" in name:
        return 0.001
    return 0.0005


def _synthetic_record(
    run: ScheduledRun,
    task: MatrixTask,
    *,
    suite_hash: str,
    seed: int,
    start: datetime,
    error_rate: float,
) -> MatrixRecord:
    rng = random.Random(_stable_int(seed, suite_hash, task.task_id, run.model, run.trial))
    quality = _model_quality(run.model) * DIFFICULTY_FACTOR.get(task.difficulty, 0.9)
    error = None
    if rng.random() < error_rate:
        error = ("rate_limit", "timeout", "server")[_stable_int(seed, run.key) % 3]
    passed = error is None and rng.random() < max(0.02, min(0.98, quality))
    tokens = 120 + _stable_int(task.task_id, run.model, run.trial) % 900
    latency = 40.0 + (1.0 - _model_quality(run.model)) * 900.0 + rng.random() * 120.0
    stamp = start + timedelta(hours=run.scheduled_hour)
    return MatrixRecord(
        suite_hash=suite_hash,
        task_id=task.task_id,
        model=run.model,
        trial=run.trial,
        passed=passed,
        tokens=tokens,
        latency_ms=round(latency, 2),
        cost_usd=round(_model_cost(run.model) * tokens / 1000.0, 8),
        error=error,
        status="error" if error else ("passed" if passed else "failed"),
        scheduled_hour=run.scheduled_hour,
        scheduled_at=stamp.isoformat(),
        is_synthetic=True,
        mode="mock",
    )


def extract_code(text: str) -> str:
    match = _CODE_BLOCK.search(text)
    if match:
        return match.group(1).strip() + "\n"
    return text.strip() + "\n"


def _run_hidden_tests(
    task: MatrixTask,
    suite_root: Path,
    candidate: str,
    *,
    timeout_seconds: int,
) -> tuple[bool, str | None]:
    source = suite_root / task.task_id
    hidden = source / "tests_hidden" / "test_solution.py"
    with tempfile.TemporaryDirectory(prefix="ops-eval-") as temporary:
        workspace = Path(temporary)
        (workspace / "starter").mkdir(parents=True)
        (workspace / "starter" / "solution.py").write_text(candidate, encoding="utf-8")
        (workspace / "tests_hidden").mkdir(parents=True)
        shutil.copy2(hidden, workspace / "tests_hidden" / "test_solution.py")
        config = VerifierConfig(enabled=True, timeout_seconds=float(timeout_seconds))
        result = Verifier(config).run(workspace, ["python", "-m", "pytest", "-q", "tests_hidden"])
        error = None if result.passed else (result.summary or "hidden tests failed")
        return result.passed, error


def _live_record(
    run: ScheduledRun,
    task: MatrixTask,
    *,
    suite_root: Path,
    suite_hash: str,
    base_url: str,
    seed: int,
    start: datetime,
    password: str | None,
) -> MatrixRecord:
    headers = {"x-request-id": f"matrix-{_stable_int(seed, run.key)}"}
    if password:
        import base64

        token = base64.b64encode(f"ops:{password}".encode()).decode()
        headers["authorization"] = f"Basic {token}"
    payload = {
        "model": "auto",
        "messages": [{"role": "user", "content": task.prompt}],
        "stream": False,
        "ops": {"pin": run.model},
    }
    started = time.perf_counter()
    error = None
    text = ""
    tokens = 0
    status = "failed"
    try:
        with httpx.Client(base_url=base_url, timeout=120.0) as client:
            response = client.post("/v1/chat/completions", json=payload, headers=headers)
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        if response.status_code >= 400:
            error = f"http_{response.status_code}: {response.text[:200]}"
        else:
            body = response.json()
            choices = body.get("choices") or []
            if choices:
                text = str(choices[0].get("message", {}).get("content") or "")
            tokens = int((body.get("usage") or {}).get("total_tokens") or 0)
    except (httpx.HTTPError, ValueError) as exc:
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        error = f"{type(exc).__name__}: {exc}"[:240]
    if error is None:
        passed, test_error = _run_hidden_tests(
            task,
            suite_root,
            extract_code(text),
            timeout_seconds=task.timeout_seconds,
        )
        if passed:
            status = "passed"
        else:
            error = test_error
    else:
        passed = False
    stamp = start + timedelta(hours=run.scheduled_hour)
    return MatrixRecord(
        suite_hash=suite_hash,
        task_id=task.task_id,
        model=run.model,
        trial=run.trial,
        passed=passed,
        tokens=tokens,
        latency_ms=round(elapsed_ms, 2),
        cost_usd=0.0,
        error=error,
        status=status,
        scheduled_hour=run.scheduled_hour,
        scheduled_at=stamp.isoformat(),
        is_synthetic=False,
        mode="gateway",
    )


def _existing_keys(path: Path) -> set[tuple[str, str, int]]:
    if not path.exists():
        return set()
    keys = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        keys.add((str(item["task_id"]), str(item["model"]), int(item["trial"])))
    return keys


def append_record(path: Path, record: MatrixRecord) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record.as_dict(), sort_keys=True) + "\n")
        handle.flush()


def read_records(path: str | Path) -> list[MatrixRecord]:
    source = Path(path)
    allowed = {field.name for field in fields(MatrixRecord)}
    records = []
    for line in source.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        records.append(MatrixRecord(**{key: item[key] for key in allowed}))
    return records


def run_matrix(
    suite_root: str | Path,
    output: str | Path,
    *,
    models: Sequence[str],
    repetitions: int = 1,
    requests_per_hour: int = 60,
    seed: int = 20261202,
    mode: str = "mock",
    base_url: str = "http://127.0.0.1:8787",
    password: str | None = None,
    error_rate: float = 0.05,
    start: datetime | None = None,
    sleep: Callable[[float], None] = time.sleep,
    hour_seconds: float = 0.0,
    progress: Callable[[int, int], None] | None = None,
) -> dict[str, Any]:
    if mode not in {"mock", "gateway"}:
        raise ValueError("mode must be mock or gateway")
    root = Path(suite_root)
    tasks = load_tasks(root)
    manifest = load_manifest(root)
    suite_hash = str(manifest["suite_hash"])
    schedule = build_schedule(
        tasks,
        models,
        repetitions=repetitions,
        requests_per_hour=requests_per_hour,
    )
    by_id = {task.task_id: task for task in tasks}
    destination = Path(output)
    existing = _existing_keys(destination)
    start_at = start or datetime(2026, 12, 2, tzinfo=UTC)
    written = 0
    skipped = 0
    for index, run in enumerate(schedule, start=1):
        if run.key in existing:
            skipped += 1
            continue
        if (
            hour_seconds > 0
            and index > 1
            and schedule[index - 2].scheduled_hour != run.scheduled_hour
        ):
            sleep(hour_seconds)
        task = by_id[run.task_id]
        if mode == "mock":
            record = _synthetic_record(
                run,
                task,
                suite_hash=suite_hash,
                seed=seed,
                start=start_at,
                error_rate=error_rate,
            )
        else:
            record = _live_record(
                run,
                task,
                suite_root=root,
                suite_hash=suite_hash,
                base_url=base_url,
                seed=seed,
                start=start_at,
                password=password,
            )
        append_record(destination, record)
        written += 1
        if progress:
            progress(index, len(schedule))
    return {
        "output": str(destination),
        "planned": len(schedule),
        "written": written,
        "skipped": skipped,
        "suite_hash": suite_hash,
        "is_synthetic": mode == "mock",
        "mode": mode,
    }


def _models(text: str) -> list[str]:
    values = [item.strip() for item in text.split(",") if item.strip()]
    if not values:
        raise argparse.ArgumentTypeError("at least one model is required")
    return values


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python eval/run_matrix.py",
        description="Run the frozen PART_11 outcome matrix through the Ops gateway.",
    )
    parser.add_argument("--suite", default="eval/tasks")
    parser.add_argument("--output", default="eval/outcomes/matrix.jsonl")
    parser.add_argument("--models", type=_models, required=True)
    parser.add_argument("--repetitions", type=int, default=1)
    parser.add_argument("--requests-per-hour", type=int, default=60)
    parser.add_argument("--seed", type=int, default=20261202)
    parser.add_argument("--mode", choices=("mock", "gateway"), default="mock")
    parser.add_argument("--base-url", default="http://127.0.0.1:8787")
    parser.add_argument("--password")
    parser.add_argument("--error-rate", type=float, default=0.05)
    parser.add_argument("--hour-seconds", type=float, default=0.0)
    return parser


def main(argv: Iterable[str] | None = None) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    result = run_matrix(
        args.suite,
        args.output,
        models=args.models,
        repetitions=args.repetitions,
        requests_per_hour=args.requests_per_hour,
        seed=args.seed,
        mode=args.mode,
        base_url=args.base_url,
        password=args.password,
        error_rate=args.error_rate,
        hour_seconds=args.hour_seconds,
        progress=lambda done, total: print(f"{done}/{total}", file=sys.stderr),
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0
