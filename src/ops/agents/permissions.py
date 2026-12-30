"""Allow/ask/deny permission rules and Plan/Build mode enforcement."""

from __future__ import annotations

import fnmatch
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class AgentMode(StrEnum):
    PLAN = "plan"
    BUILD = "build"


class RuleAction(StrEnum):
    ALLOW = "allow"
    ASK = "ask"
    DENY = "deny"


class Tool(StrEnum):
    READ_FILES = "fs.read"
    WRITE_FILES = "fs.write"
    SHELL = "shell"
    NET = "net"


_TOOLS = {item.value for item in Tool}
_ACTIONS = {item.value for item in RuleAction}


@dataclass(frozen=True)
class PermissionRule:
    tool: str
    pattern: str
    action: RuleAction

    def matches(self, tool: str, target: str) -> bool:
        return self.tool == tool and fnmatch.fnmatchcase(target, self.pattern)


DEFAULT_RULES: tuple[PermissionRule, ...] = (
    PermissionRule("shell", "rm -rf *", RuleAction.DENY),
    PermissionRule("shell", "rm -fr *", RuleAction.DENY),
    PermissionRule("shell", "git push*", RuleAction.ASK),
    PermissionRule("shell", "git reset --hard*", RuleAction.ASK),
    PermissionRule("fs.write", ".env", RuleAction.DENY),
    PermissionRule("fs.write", ".env.*", RuleAction.DENY),
    PermissionRule("fs.write", "*.env", RuleAction.DENY),
    PermissionRule("fs.write", "*/.env*", RuleAction.DENY),
)


@dataclass(frozen=True)
class PermissionDecision:
    action: RuleAction
    tool: str
    target: str
    rule: PermissionRule | None = None
    reason: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "action": self.action.value,
            "tool": self.tool,
            "target": self.target,
            "pattern": self.rule.pattern if self.rule else None,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class PermissionPolicy:
    rules: tuple[PermissionRule, ...] = DEFAULT_RULES
    default: RuleAction = RuleAction.ALLOW

    def decide(
        self,
        tool: str,
        target: str,
        *,
        mode: AgentMode | str = AgentMode.BUILD,
    ) -> PermissionDecision:
        mode_value = AgentMode(mode)
        if mode_value is AgentMode.PLAN and tool in {
            Tool.WRITE_FILES.value,
            Tool.SHELL.value,
            Tool.NET.value,
        }:
            return PermissionDecision(
                RuleAction.DENY,
                tool,
                target,
                reason=f"plan mode is read-only ({tool})",
            )
        matches = [rule for rule in self.rules if rule.matches(tool, target)]
        for rule in matches:
            if rule.action is RuleAction.DENY:
                return PermissionDecision(
                    rule.action,
                    tool,
                    target,
                    rule,
                    f"denied by rule {rule.tool} {rule.pattern}",
                )
        for rule in matches:
            if rule.action is RuleAction.ASK:
                return PermissionDecision(
                    rule.action,
                    tool,
                    target,
                    rule,
                    f"approval required by rule {rule.tool} {rule.pattern}",
                )
        for rule in matches:
            if rule.action is RuleAction.ALLOW:
                return PermissionDecision(
                    rule.action,
                    tool,
                    target,
                    rule,
                    f"allowed by rule {rule.tool} {rule.pattern}",
                )
        return PermissionDecision(self.default, tool, target, reason="default policy")


DEFAULT_POLICY = PermissionPolicy()


def policy_from_rules(
    raw: Any,
    *,
    base: PermissionPolicy | None = None,
) -> PermissionPolicy:
    """Parse custom allow/ask/deny rules, keeping the built-in safety defaults."""
    if raw is None:
        return base or DEFAULT_POLICY
    if not isinstance(raw, list):
        raise ValueError("permission_rules must be a list")
    parsed: list[PermissionRule] = []
    for item in raw:
        if not isinstance(item, Mapping):
            raise ValueError("each permission rule must be an object")
        tool = str(item.get("tool") or "").strip()
        pattern = str(item.get("match") or item.get("pattern") or "").strip()
        action_raw = str(item.get("action") or "").strip().lower()
        if tool not in _TOOLS:
            raise ValueError(f"unknown permission tool: {tool or '(empty)'}")
        if not pattern:
            raise ValueError("permission rule match pattern is required")
        if action_raw not in _ACTIONS:
            raise ValueError(f"unknown permission action: {action_raw or '(empty)'}")
        parsed.append(PermissionRule(tool, pattern, RuleAction(action_raw)))
    defaults = (base or DEFAULT_POLICY).rules
    return PermissionPolicy(
        rules=tuple(parsed) + tuple(defaults),
        default=(base or DEFAULT_POLICY).default,
    )
