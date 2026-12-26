from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

from ops.config import RouterConfig
from ops.index.embed import cosine, hash_embedding
from ops.providers.base import ChatRequest


class TaskType(StrEnum):
    DEBUG = "debug"
    REFACTOR = "refactor"
    BOILERPLATE = "boilerplate"
    TESTS = "tests"
    DOCS = "docs"
    ARCHITECTURE = "architecture"
    UI = "ui"
    DEVOPS = "devops"
    DATA = "data"
    OTHER = "other"
    TEST_FIX = "test_fix"
    CODE_EDIT = "code_edit"
    ANALYSIS = "analysis"
    DOCUMENTATION = "documentation"
    PLANNING = "planning"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class ClassificationAlternative:
    task_type: TaskType
    confidence: float
    reason: str

    def as_dict(self) -> dict[str, object]:
        return {
            "task_type": self.task_type.value,
            "confidence": self.confidence,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class Classification:
    task_type: TaskType
    confidence: float
    reasons: tuple[str, ...]
    alternatives: tuple[ClassificationAlternative, ...] = ()
    abstain: bool = False

    def as_dict(self) -> dict[str, object]:
        return {
            "task_type": self.task_type.value,
            "confidence": self.confidence,
            "reasons": list(self.reasons),
            "alternatives": [item.as_dict() for item in self.alternatives],
            "abstain": self.abstain,
        }


_RULES: tuple[tuple[TaskType, re.Pattern[str]], ...] = (
    (TaskType.OTHER, re.compile(r"\b(continue|proceed|go on)\b", re.I)),
    (
        TaskType.TESTS,
        re.compile(r"\b(unit tests?|add tests?|write tests?|cover .*pytest|test suite)\b", re.I),
    ),
    (
        TaskType.TEST_FIX,
        re.compile(r"\b(pytest|failing test|test failure|fix the test|traceback)\b", re.I),
    ),
    (
        TaskType.DEBUG,
        re.compile(r"\b(debug|crash|stack trace|traceback|null pointer|error in)\b", re.I),
    ),
    (
        TaskType.REFACTOR,
        re.compile(r"\b(refactor|simplify|extract|clean up|remove duplicate)\b", re.I),
    ),
    (
        TaskType.BOILERPLATE,
        re.compile(r"\b(boilerplate|scaffold|stub|skeleton|template|minimal package)\b", re.I),
    ),
    (
        TaskType.DOCS,
        re.compile(r"\b(docs?|readme|documentation|explain|summari[sz]e|comment)\b", re.I),
    ),
    (
        TaskType.ARCHITECTURE,
        re.compile(r"\b(architecture|adr|design|roadmap|system design|cascade escalation)\b", re.I),
    ),
    (
        TaskType.UI,
        re.compile(r"\b(ui|react|component|button|accessibility|css|layout|style)\b", re.I),
    ),
    (
        TaskType.DEVOPS,
        re.compile(
            r"\b(devops|docker|github actions|workflow|deploy|terraform|ci pipeline)\b", re.I
        ),
    ),
    (
        TaskType.DATA,
        re.compile(r"\b(csv|json|sql|sqlite|dataset|parse|etl|dataframe)\b", re.I),
    ),
    (
        TaskType.CODE_EDIT,
        re.compile(r"\b(edit|patch|implement|add a route|fix a bug)\b", re.I),
    ),
    (
        TaskType.PLANNING,
        re.compile(r"\b(plan|roadmap|milestone)\b", re.I),
    ),
)

_PROTOTYPES: dict[TaskType, tuple[str, ...]] = {
    TaskType.DEBUG: ("debug the traceback and reproduce the crash", "find the null pointer error"),
    TaskType.REFACTOR: ("refactor and simplify the module by extracting helpers", "clean up code"),
    TaskType.BOILERPLATE: (
        "scaffold a boilerplate stub module and template layout",
        "generate skeleton",
    ),
    TaskType.TESTS: (
        "add unit tests and cover the test suite with pytest",
        "write tests for the parser",
    ),
    TaskType.DOCS: ("update the readme and documentation with a summary", "explain the schema"),
    TaskType.ARCHITECTURE: (
        "design the architecture and write an ADR for the system",
        "roadmap design",
    ),
    TaskType.UI: ("build a react component with css layout and accessibility", "style the page"),
    TaskType.DEVOPS: (
        "add a github actions workflow docker deploy and ci pipeline",
        "terraform deploy",
    ),
    TaskType.DATA: (
        "parse the csv dataset with sql sqlite and export json",
        "run a dataframe query",
    ),
    TaskType.OTHER: ("continue with the task and provide the next answer", "please proceed"),
}

_PROTOTYPE_VECTORS = {
    task_type: [hash_embedding(" ".join((sentence, task_type.value))) for sentence in sentences]
    for task_type, sentences in _PROTOTYPES.items()
}


def _text(request: ChatRequest) -> str:
    parts = [str(message.content or "") for message in request.messages]
    for tool in request.tools or []:
        function = tool.get("function") if isinstance(tool, dict) else None
        if isinstance(function, dict) and function.get("name"):
            parts.append(str(function["name"]))
    return " ".join(parts)


def _rule_hit(text: str) -> tuple[TaskType, int, str] | None:
    hits: list[tuple[TaskType, int, str]] = []
    for task_type, pattern in _RULES:
        matches = pattern.findall(text)
        if matches:
            hits.append((task_type, len(matches), f"matched {task_type.value} keywords"))
    if not hits:
        return None
    return max(enumerate(hits), key=lambda item: (item[1][1], -item[0]))[1]


def _prototype_scores(text: str) -> list[tuple[TaskType, float, str]]:
    embedding = hash_embedding(text)
    scores: list[tuple[TaskType, float, str]] = []
    for task_type, vectors in _PROTOTYPE_VECTORS.items():
        value = max(cosine(embedding, vector) for vector in vectors)
        scores.append((task_type, value, f"prototype cosine {value:.3f}"))
    return sorted(scores, key=lambda item: (-item[1], item[0].value))


def classify_task(request: ChatRequest, *, config: RouterConfig | None = None) -> Classification:
    rule_confidence = config.classifier_rule_confidence if config else 0.65
    tool_bonus = config.classifier_tool_bonus if config else 0.15
    min_confidence = config.classifier_min_confidence if config else 0.35
    tau = config.classifier_margin_tau if config else 0.2
    use_embeddings = config.classifier_embeddings_enabled if config else True

    text = _text(request)
    reasons: list[str] = []
    if request.tools:
        reasons.append("tool definitions present")
    hit = _rule_hit(text)
    if hit and hit[0] in {TaskType.UNKNOWN, TaskType.ANALYSIS, TaskType.DOCUMENTATION}:
        hit = None

    ranked = _prototype_scores(text) if use_embeddings else []
    alternatives: list[ClassificationAlternative] = []
    top_task = hit[0] if hit else TaskType.UNKNOWN
    top_confidence = (
        min(0.95, rule_confidence + 0.05 * (hit[1] - 1) + (tool_bonus if request.tools else 0.0))
        if hit
        else 0.0
    )
    if hit:
        reasons.append(hit[2])

    if ranked and (not hit or top_confidence < rule_confidence + 0.15):
        first, second = ranked[0], ranked[1] if len(ranked) > 1 else (ranked[0][0], 0.0, "")
        margin = max(0.0, first[1] - second[1])
        prototype_confidence = max(0.0, min(1.0, 0.5 + margin / (2 * tau)))
        if prototype_confidence > top_confidence:
            top_task = first[0]
            top_confidence = prototype_confidence
            reasons.append(f"prototype selected {first[0].value}")
        for task_type, score, reason in ranked[:3]:
            alternatives.append(
                ClassificationAlternative(task_type, max(0.0, min(1.0, 0.5 + score / 2)), reason)
            )
    elif ranked:
        for task_type, score, reason in ranked[:3]:
            alternatives.append(
                ClassificationAlternative(task_type, max(0.0, min(1.0, 0.5 + score / 2)), reason)
            )

    abstain = (
        top_confidence < min_confidence
        or (hit is not None and hit[0] == TaskType.OTHER)
        or (not hit and len(text.split()) <= 2)
    )
    if abstain:
        top_task = (
            TaskType.OTHER if hit is not None and hit[0] == TaskType.OTHER else TaskType.UNKNOWN
        )
        reasons.append("low confidence")
    if not reasons:
        reasons.append("no keyword or prototype match")
    return Classification(
        top_task,
        round(top_confidence, 4),
        tuple(reasons),
        tuple(alternatives),
        abstain,
    )
