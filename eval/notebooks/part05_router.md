# PART_05 router evaluation notebook

Offline mock-only evaluation for the PART_05 router, classifier, bandit, and cascade. No live provider calls were made.

## Classifier

Source: `tests/fixtures/part05_labelled_prompts.json`.

Command:

```bash
.venv/bin/python -c 'import json; from pathlib import Path; from ops.providers.base import ChatMessage, ChatRequest; from ops.router.classifier import classify_task; rows=json.loads(Path("tests/fixtures/part05_labelled_prompts.json").read_text()); results=[]; [(results.append((r["label"], classify_task(ChatRequest(model="auto", messages=[ChatMessage(role="user", content=r["text"])]))))) for r in rows]; correct=sum(label==result.task_type.value for label,result in results); print(correct, len(rows))'
```

Result: **20/20 correct, 100% accuracy, no misclassifications**.

| Label | Prompts | Correct | Misclassified |
|---|---:|---:|---:|
| test_fix | 1 | 1 | 0 |
| tests | 2 | 2 | 0 |
| debug | 3 | 3 | 0 |
| refactor | 2 | 2 | 0 |
| boilerplate | 2 | 2 | 0 |
| docs | 2 | 2 | 0 |
| architecture | 2 | 2 | 0 |
| ui | 2 | 2 | 0 |
| devops | 2 | 2 | 0 |
| data | 2 | 2 | 0 |

`test_fix` is retained as a compatibility alias for the PART_03 prior key and is handled by the `tests`/`debug` rule path.

## Router bandit simulation

Command:

```bash
.venv/bin/python -m ops.eval.run --suite router --mock --tasks 900 --seed 7
```

Raw report: `.ops/eval/router_7.json`.

Method:

- Seed `7`.
- 900 tasks split across `tests`, `debug`, and `refactor`.
- Mock success rates: `mock/weak=0.3`, `mock/mid=0.6`, `mock/strong=0.9`.
- Policies: `bandit`, `round_robin`, `fixed_order`, `greedy_posterior`.
- One attempt consumes one quota unit, so `tasks_per_quota` is successful tasks per attempt.
- Regret is normalized per task; lower is better.

| Policy | Successes | Attempts | Tasks per quota | Regret |
|---|---:|---:|---:|---:|
| bandit | 719 | 900 | 0.7989 | 0.1127 |
| greedy_posterior | 701 | 900 | 0.7789 | 0.1093 |
| fixed_order | 542 | 900 | 0.6022 | 0.3000 |
| round_robin | 535 | 900 | 0.5944 | 0.3000 |

Final posterior best models:

| Task | Model |
|---|---|
| tests | `mock/strong` |
| debug | `mock/mid` |
| refactor | `mock/strong` |

Acceptance result: the bandit beats `round_robin` and `fixed_order` on tasks-per-quota. `greedy_posterior` has slightly lower regret but also lower tasks-per-quota in this run.

## Smoke report

Command:

```bash
.venv/bin/python -m ops.eval.run --suite smoke --mock
```

Raw report: `.ops/eval/smoke_7.json`.

Result: `status=pass`, `mode=mock`, enabled providers: `mock`.

## Risks

- Twenty prompts are enough for a regression fixture, not for production accuracy claims.
- The simulator uses fixed mock success rates; real provider outcomes can drift.
- A 20-task router run was noisy and did not favour the bandit; the seeded 900-task run is the recorded acceptance result.
- Live OpenCode multi-model validation remains blocked by offline/mock-only scope.
