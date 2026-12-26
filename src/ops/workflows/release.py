"""Planning-only release readiness checks for persisted SDLC workflows."""

from __future__ import annotations

from typing import Any

from ops.config import AppConfig
from ops.gateway.security import binding_error


def config_checks(config: AppConfig) -> list[dict[str, Any]]:
    binding = binding_error(config.server.host, config.server.password)
    checks: list[dict[str, Any]] = [
        {
            "name": "bind_security",
            "passed": binding is None,
            "detail": binding or "loopback bind or password set",
        },
        {
            "name": "local_token_delivery_disabled",
            "passed": not config.auth.local_token_delivery,
            "detail": "local token delivery disabled"
            if not config.auth.local_token_delivery
            else "local token delivery is enabled",
        },
        {
            "name": "auth_enabled",
            "passed": bool(config.auth.enabled),
            "detail": "authentication enabled" if config.auth.enabled else "auth disabled",
        },
    ]
    return checks


def release_readiness(
    snapshot: dict[str, Any],
    *,
    config_checks_result: list[dict[str, Any]],
) -> dict[str, Any]:
    tasks = list(snapshot.get("tasks") or [])
    citations = list(snapshot.get("citations") or [])
    gates = list(snapshot.get("gates") or [])
    facts = [item for item in citations if item.get("label") == "fact"]
    assumptions = [item for item in citations if item.get("label") == "assumption"]
    blockers: list[str] = []
    unfinished = [task for task in tasks if task.get("status") != "done"]
    blocked = [task for task in tasks if task.get("status") == "blocked"]
    if not tasks:
        blockers.append("workflow has no tasks")
    if unfinished:
        blockers.append(f"{len(unfinished)} task(s) are not done")
    if blocked:
        blockers.append(f"{len(blocked)} task(s) are blocked")
    if not facts:
        blockers.append("no fact-labelled citation with source URL and excerpt")
    pending_gates = [gate for gate in gates if gate.get("state") == "pending"]
    rejected_gates = [gate for gate in gates if gate.get("state") == "rejected"]
    if pending_gates:
        blockers.append(f"{len(pending_gates)} approval gate(s) are pending")
    if rejected_gates:
        blockers.append(f"{len(rejected_gates)} approval gate(s) are rejected")
    release_gates = [gate for gate in gates if gate.get("name") == "release"]
    if not release_gates:
        blockers.append("no release approval gate recorded")
    elif not any(gate.get("state") == "approved" for gate in release_gates):
        blockers.append("release gate is not approved")
    config_blockers = [item["name"] for item in config_checks_result if not item.get("passed")]
    for item in config_blockers:
        blockers.append(f"config check failed: {item}")
    ready = not blockers
    return {
        "workflow_id": snapshot.get("workflow", {}).get("workflow_id"),
        "ready_for_release_planning": ready,
        "deployment_executed": False,
        "mode": "planning_config_check_only",
        "tasks": {
            "total": len(tasks),
            "done": sum(1 for task in tasks if task.get("status") == "done"),
            "unfinished": len(unfinished),
            "blocked": len(blocked),
        },
        "citations": {
            "facts": len(facts),
            "assumptions": len(assumptions),
            "total": len(citations),
        },
        "gates": {
            "total": len(gates),
            "pending": len(pending_gates),
            "rejected": len(rejected_gates),
            "approved": sum(1 for gate in gates if gate.get("state") == "approved"),
        },
        "blockers": blockers,
        "config_checks": config_checks_result,
        "note": (
            "Planning and configuration check only. No deployment, publish, tag, or push "
            "is executed by this endpoint."
        ),
    }
