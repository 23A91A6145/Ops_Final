from __future__ import annotations

import json
from pathlib import Path

from ops.config import AppConfig
from ops.context.builder import ContextBuilder
from ops.index.retrieve import IndexStore

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES = REPO_ROOT / "fixtures"


def test_recorded_tasks_meet_token_saving_target(config: AppConfig) -> None:
    tasks = json.loads((FIXTURES / "tasks.json").read_text(encoding="utf-8"))
    root = FIXTURES / "projects"
    paths = [path for path in root.rglob("*") if path.is_file()]
    store = IndexStore(config.storage.index, config.index)
    store.index(root, paths, exclude_globs=config.index.exclude_globs)
    builder = ContextBuilder(config, store)
    summary = "languages=python,javascript,markdown; commands=[]"
    plan = "Prepare context, inspect project, then propose next safe step."
    for task in tasks:
        built = builder.build(
            task["task"],
            step_type=task["type"],
            project_summary=summary,
            plan_summary=plan,
        )
        assert built.tokens_saved_pct / 100 >= task["token_saving_target"]
        evidence = {f"{block.path}:{block.lines}" for block in built.blocks if block.path}
        assert task["expected_evidence"][0] in evidence
