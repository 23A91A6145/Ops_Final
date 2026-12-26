"""Privacy gate: keep private code away from training-risk endpoints.

A provider records whether it trains on prompts as ``yes``, ``no``, ``unknown``,
or ``feedback``. Only ``no`` (or a local runtime) is safe for private work.
``unknown`` and ``feedback`` are treated as unsafe. ``ops/private`` is a local
only virtual model.
"""

from __future__ import annotations

import fnmatch
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

import yaml

DEFAULT_PRIVATE_PATTERNS: tuple[str, ...] = (
    ".ops/**",
    ".git/**",
    "**/.git/**",
    ".env",
    ".env.*",
    "**/.env",
    "**/.env.*",
    "secrets/**",
    "**/secrets/**",
    "keys/**",
    "**/keys/**",
    "*.enc",
    "*.pem",
    "*.key",
)

PRIVATE_SUBSTRINGS = ("secret", "private", "credential")


class TrainingPolicy(StrEnum):
    YES = "yes"
    NO = "no"
    UNKNOWN = "unknown"
    FEEDBACK = "feedback"

    @property
    def safe_for_private(self) -> bool:
        return self == TrainingPolicy.NO


UNSAFE_POLICIES = {TrainingPolicy.YES, TrainingPolicy.UNKNOWN, TrainingPolicy.FEEDBACK}


def parse_policy(value: object) -> TrainingPolicy:
    if value is False:
        return TrainingPolicy.NO
    if value is True:
        return TrainingPolicy.YES
    text = str(value or "unknown").strip().lower()
    try:
        return TrainingPolicy(text)
    except ValueError:
        return TrainingPolicy.UNKNOWN


@dataclass(frozen=True)
class ProviderTraining:
    provider: str
    policy: TrainingPolicy
    source_url: str | None = None
    verified_on: str | None = None
    note: str | None = None

    def as_dict(self) -> dict[str, object]:
        return {
            "provider": self.provider,
            "trains_on_prompts": self.policy.value,
            "source_url": self.source_url,
            "verified_on": self.verified_on,
            "note": self.note,
            "safe_for_private": self.policy.safe_for_private,
        }


@dataclass(frozen=True)
class PrivacyDecision:
    allowed: bool
    reason: str
    provider: str
    policy: TrainingPolicy
    private: bool
    local: bool

    def as_dict(self) -> dict[str, object]:
        return {
            "allowed": self.allowed,
            "reason": self.reason,
            "provider": self.provider,
            "trains_on_prompts": self.policy.value,
            "private": self.private,
            "local": self.local,
        }


@dataclass(frozen=True)
class PathDecision:
    path: str
    private: bool
    matched: str | None

    def as_dict(self) -> dict[str, object]:
        return {"path": self.path, "private": self.private, "matched": self.matched}


DEFAULT_NOTES: dict[str, ProviderTraining] = {
    "mock": ProviderTraining(
        provider="mock",
        policy=TrainingPolicy.NO,
        source_url="local fixture",
        verified_on="2026-12-01",
    ),
    "ollama": ProviderTraining(
        provider="ollama",
        policy=TrainingPolicy.UNKNOWN,
        note="local runtime assumption; confirm upstream terms before remote use",
    ),
}


def load_training_notes(path: str | Path | None) -> dict[str, ProviderTraining]:
    """Load provider training notes from YAML, falling back to safe defaults."""

    notes = dict(DEFAULT_NOTES)
    if path is None:
        return notes
    source = Path(path)
    if not source.exists():
        return notes
    try:
        raw: Any = yaml.safe_load(source.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return notes
    if not isinstance(raw, dict):
        return notes
    providers = raw.get("providers")
    if not isinstance(providers, dict):
        return notes
    for name, value in providers.items():
        if not isinstance(value, dict):
            continue
        notes[str(name)] = ProviderTraining(
            provider=str(name),
            policy=parse_policy(value.get("trains_on_prompts")),
            source_url=str(value["source_url"]) if value.get("source_url") else None,
            verified_on=str(value["verified_on"]) if value.get("verified_on") else None,
            note=str(value["note"]) if value.get("note") else None,
        )
    return notes


def is_private_path(
    path: str | Path,
    *,
    patterns: Sequence[str] = DEFAULT_PRIVATE_PATTERNS,
    root: str | Path | None = None,
) -> bool:
    candidate = Path(path)
    if root is not None:
        try:
            relative = candidate.resolve().relative_to(Path(root).resolve())
            posix = relative.as_posix()
        except (ValueError, OSError):
            return True
    else:
        posix = candidate.as_posix()
    if posix.startswith("./"):
        posix = posix[2:]
    lowered = posix.lower()
    if any(token in lowered for token in PRIVATE_SUBSTRINGS):
        return True
    return any(fnmatch.fnmatch(posix, pattern) for pattern in patterns)


def classify_path(
    path: str | Path,
    *,
    patterns: Sequence[str] = DEFAULT_PRIVATE_PATTERNS,
    root: str | Path | None = None,
) -> PathDecision:
    candidate = Path(path)
    if root is not None:
        try:
            posix = candidate.resolve().relative_to(Path(root).resolve()).as_posix()
        except (ValueError, OSError):
            return PathDecision(str(path), True, "outside-project")
    else:
        posix = candidate.as_posix()
    if posix.startswith("./"):
        posix = posix[2:]
    lowered = posix.lower()
    for token in PRIVATE_SUBSTRINGS:
        if token in lowered:
            return PathDecision(posix, True, token)
    for pattern in patterns:
        if fnmatch.fnmatch(posix, pattern):
            return PathDecision(posix, True, pattern)
    return PathDecision(posix, False, None)


class PrivacyGate:
    """Decides whether a provider may see a request's content."""

    def __init__(
        self,
        notes: Mapping[str, ProviderTraining] | None = None,
        *,
        allow_feedback_models: bool = False,
        private_patterns: Sequence[str] = DEFAULT_PRIVATE_PATTERNS,
        banner_on_free: bool = True,
    ) -> None:
        self.notes = dict(notes) if notes is not None else dict(DEFAULT_NOTES)
        self.allow_feedback_models = allow_feedback_models
        self.private_patterns = tuple(private_patterns)
        self.banner_on_free = banner_on_free

    @classmethod
    def from_config(cls, config: Any) -> PrivacyGate:
        notes = load_training_notes(config.privacy.training_notes_file)
        return cls(
            notes,
            allow_feedback_models=bool(config.privacy.allow_feedback_models),
            private_patterns=tuple(config.privacy.private_patterns),
            banner_on_free=bool(config.privacy.banner_on_free),
        )

    def policy_for(self, provider: str) -> ProviderTraining:
        return self.notes.get(
            provider,
            ProviderTraining(provider=provider, policy=TrainingPolicy.UNKNOWN),
        )

    def decide(self, provider: str, *, private: bool, local: bool) -> PrivacyDecision:
        note = self.policy_for(provider)
        if private:
            if local:
                return PrivacyDecision(
                    True,
                    "local provider keeps the prompt on this device",
                    provider,
                    note.policy,
                    private,
                    local,
                )
            if note.policy.safe_for_private:
                return PrivacyDecision(
                    True,
                    "provider contract says prompts are not used for training",
                    provider,
                    note.policy,
                    private,
                    local,
                )
            if note.policy == TrainingPolicy.YES:
                reason = "provider trains on prompts and is blocked for private work"
            elif note.policy == TrainingPolicy.FEEDBACK:
                reason = "feedback provider may train on prompts and is blocked for private work"
            else:
                reason = "training policy unknown; blocked for private work"
            return PrivacyDecision(False, reason, provider, note.policy, private, local)
        if note.policy == TrainingPolicy.FEEDBACK and not self.allow_feedback_models:
            return PrivacyDecision(
                False,
                "feedback model blocked for privacy",
                provider,
                note.policy,
                private,
                local,
            )
        return PrivacyDecision(True, "non-private request", provider, note.policy, private, local)

    def banner(
        self,
        provider: str,
        *,
        private: bool,
        local: bool,
        free: bool = True,
    ) -> str | None:
        if private or local or not self.banner_on_free:
            return None
        note = self.policy_for(provider)
        if note.policy == TrainingPolicy.NO and not free:
            return None
        if note.policy == TrainingPolicy.NO:
            return f"Ops is using the free model '{provider}'. Use ops/private for sensitive code."
        risk = (
            "may use prompts for training"
            if note.policy != TrainingPolicy.UNKNOWN
            else "has an unverified training policy"
        )
        return (
            f"Ops is using the stealth model '{provider}', which {risk}. "
            "Use ops/private to keep code local."
        )

    def is_private_path(self, path: str | Path, *, root: str | Path | None = None) -> bool:
        return is_private_path(path, patterns=self.private_patterns, root=root)

    def as_dict(self) -> dict[str, Any]:
        return {
            "providers": {name: note.as_dict() for name, note in sorted(self.notes.items())},
            "allow_feedback_models": self.allow_feedback_models,
            "private_patterns": list(self.private_patterns),
            "private_model": "ops/private is local only",
        }
