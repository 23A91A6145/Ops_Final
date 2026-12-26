from __future__ import annotations

import random
from pathlib import Path

from ops.config import AppConfig
from ops.eval.router_eval import compare_policies, simulate_bandit
from ops.router.bandit import ThompsonBandit
from ops.router.predict import SuccessPredictor, SuccessRecord
from ops.router.priors import Prior, Priors


def test_bandit_learns_from_verifier_feedback(config: AppConfig) -> None:
    bandit = ThompsonBandit(config.router, seed=3)
    before = bandit.mean("tests", "mock/strong")
    for _ in range(80):
        bandit.update("tests", "mock/strong", True)
        bandit.update("tests", "mock/weak", False)
    assert bandit.mean("tests", "mock/strong") > before
    assert bandit.mean("tests", "mock/strong") > bandit.mean("tests", "mock/weak")
    sample = bandit.sample("tests", "mock/strong")
    assert 0.0 <= sample <= 1.0


def test_bandit_uses_priors_as_cold_start(config: AppConfig) -> None:
    priors = Priors([Prior("tests", "mock/strong", 0.9, ("swebench",), ())])
    bandit = ThompsonBandit(config.router, seed=9, priors=priors)
    assert bandit.mean("tests", "mock/strong") > bandit.mean("tests", "mock/weak")


def test_bandit_persists_stats(config: AppConfig, tmp_path: Path) -> None:
    bandit = ThompsonBandit(config.router, seed=5)
    bandit.update("debug", "mock/mid", True)
    path = bandit.save(tmp_path / "bandit.json")
    loaded = ThompsonBandit.load(path, config.router, seed=5)
    assert loaded.mean("debug", "mock/mid") == bandit.mean("debug", "mock/mid")


def test_success_predictor_learns_and_calibrates(tmp_path: Path) -> None:
    rng = random.Random(11)
    records: list[SuccessRecord] = []
    for model, rate in (("mock/weak", 0.2), ("mock/mid", 0.55), ("mock/strong", 0.9)):
        for _ in range(120):
            records.append(
                SuccessRecord(
                    task_type="tests",
                    model=model,
                    context_tokens=rng.randint(500, 4000),
                    step_index=rng.randint(0, 3),
                    escalation_level=rng.randint(0, 2),
                    success=rng.random() < rate,
                )
            )
    predictor = SuccessPredictor().fit(records, seed=11)
    weak = predictor.predict("tests", "mock/weak", context_tokens=2000)
    strong = predictor.predict("tests", "mock/strong", context_tokens=2000)
    assert weak < strong
    assert 0.0 <= weak <= 1.0
    assert 0.0 <= strong <= 1.0
    path = predictor.save(tmp_path / "success.json")
    loaded = SuccessPredictor.load(path)
    assert abs(loaded.predict("tests", "mock/strong", 2000) - strong) < 1e-6


def test_bandit_simulation_converges_to_best_model() -> None:
    report = simulate_bandit(
        seed=7,
        tasks_per_type=400,
        success_rates={"mock/weak": 0.3, "mock/mid": 0.6, "mock/strong": 0.9},
    )
    assert report.best_models["tests"] == "mock/strong"
    assert report.regret["bandit"] < report.regret["fixed_order"]


def test_policy_comparison_reports_tasks_per_quota() -> None:
    report = compare_policies(
        seed=13,
        tasks=1200,
        success_rates={"mock/weak": 0.3, "mock/mid": 0.6, "mock/strong": 0.9},
    )
    assert report.tasks_per_quota["bandit"] > report.tasks_per_quota["fixed_order"]
    assert set(report.tasks_per_quota) >= {"bandit", "round_robin", "fixed_order"}
