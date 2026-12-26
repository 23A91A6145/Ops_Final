"""Project memory files with atomic writes, size caps, and secret redaction."""

from __future__ import annotations

import os
import re
import shutil
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ops.agents.base import AgentContext, AgentResult, Permission, PermissionSet

FILE_NAMES = ("PLAN.md", "MEMORY.md", "DECISIONS.md", "QUOTA.md")
SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            r"(?i)\b(api[_-]?key|secret|password|passwd|token|authorization)\b"
            r"(\s*[:=]\s*)([^\s,;]+)"
        ),
        r"\1\2[REDACTED]",
    ),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{8,}\b"), "[REDACTED]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"), "[REDACTED]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED]"),
    (re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]+=*"), "Bearer [REDACTED]"),
]


def redact_secrets(text: str) -> str:
    result = text
    for pattern, replacement in SECRET_PATTERNS:
        result = pattern.sub(replacement, result)
    return result


def _safe_session(session_id: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_.-]+", "-", session_id).strip(".-")
    if not cleaned:
        raise ValueError("session id must contain safe characters")
    return cleaned[:120]


def _checkbox(done: bool, title: str) -> str:
    return f"- [{'x' if done else ' '}] {title}"


@dataclass(frozen=True)
class CompactReport:
    session_id: str
    before_chars: int
    after_chars: int
    files: dict[str, str]

    @property
    def saved_chars(self) -> int:
        return max(0, self.before_chars - self.after_chars)

    def as_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "before_chars": self.before_chars,
            "after_chars": self.after_chars,
            "saved_chars": max(0, self.before_chars - self.after_chars),
            "files": dict(self.files),
        }


class MemoryStore:
    def __init__(self, root: str | Path, *, max_file_chars: int = 20_000) -> None:
        self.root = Path(root)
        self.max_file_chars = max_file_chars

    def session_dir(self, session_id: str, workspace_id: str | None = None) -> Path:
        safe_session = _safe_session(session_id)
        if workspace_id:
            workspace = _safe_session(workspace_id)
            scoped = self.root / workspace / safe_session
            if scoped.exists():
                return scoped
            legacy = self.root / safe_session
            if workspace == "workspace_default" and legacy.exists():
                return legacy
            return scoped
        return self.root / safe_session

    def path(self, session_id: str, name: str, *, workspace_id: str | None = None) -> Path:
        if name not in FILE_NAMES:
            raise ValueError(f"unknown memory file: {name}")
        return self.session_dir(session_id, workspace_id) / name

    def _write_atomic(self, path: Path, content: str) -> None:
        if len(content) > self.max_file_chars:
            marker = f"\n\n...[truncated at {self.max_file_chars} chars]...\n"
            content = content[: max(0, self.max_file_chars - len(marker))] + marker
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_name(f".{path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp")
        temp.write_text(content, encoding="utf-8")
        os.chmod(temp, 0o600)
        os.replace(temp, path)

    def write(
        self, session_id: str, name: str, content: str, *, workspace_id: str | None = None
    ) -> Path:
        target = self.path(session_id, name, workspace_id=workspace_id)
        self._write_atomic(target, redact_secrets(content).strip() + "\n")
        return target

    def read(self, session_id: str, name: str, *, workspace_id: str | None = None) -> str:
        path = self.path(session_id, name, workspace_id=workspace_id)
        return path.read_text(encoding="utf-8") if path.exists() else ""

    def show(self, session_id: str, *, workspace_id: str | None = None) -> dict[str, str]:
        return {name: self.read(session_id, name, workspace_id=workspace_id) for name in FILE_NAMES}

    def delete_session(self, session_id: str, *, workspace_id: str | None = None) -> bool:
        target = self.session_dir(session_id, workspace_id)
        root = self.root.resolve()
        if target.is_symlink() or not target.resolve().is_relative_to(root):
            raise ValueError("memory session escapes the memory root")
        if not target.is_dir():
            return False
        shutil.rmtree(target)
        return True

    def list_sessions(
        self, *, workspace_id: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        base = self.root / _safe_session(workspace_id) if workspace_id else self.root
        if workspace_id and not base.is_dir():
            if workspace_id == "workspace_default" and self.root.is_dir():
                base = self.root
            else:
                return []
        if not base.is_dir():
            return []
        sessions: list[dict[str, Any]] = []
        for child in base.iterdir():
            if (
                not child.is_dir()
                or child.is_symlink()
                or child.name.startswith(".")
                or len(sessions) >= max(1, min(500, limit))
            ):
                continue
            files = {
                name: (child / name).read_text(encoding="utf-8")
                for name in FILE_NAMES
                if (child / name).is_file() and not (child / name).is_symlink()
            }
            if not files:
                continue
            sessions.append(
                {
                    "session_id": child.name,
                    "workspace_id": workspace_id,
                    "files": files,
                    "updated_at": max((child / name).stat().st_mtime for name in files),
                }
            )
        sessions.sort(key=lambda item: float(item["updated_at"]), reverse=True)
        for item in sessions:
            item["updated_at"] = time.strftime(
                "%Y-%m-%dT%H:%M:%SZ", time.gmtime(float(item["updated_at"]))
            )
        return sessions

    def write_plan(
        self,
        session_id: str,
        *,
        task: str,
        steps: list[dict[str, Any]],
        current_step: int = 0,
        summary: str = "",
        workspace_id: str | None = None,
    ) -> str:
        lines = ["# Plan", "", f"Task: {task}", ""]
        if summary:
            lines.extend([summary, ""])
        for index, step in enumerate(steps):
            done = index < current_step
            title = str(step.get("title") or step.get("id") or f"step {index + 1}")
            step_type = str(step.get("type", "general"))
            lines.append(_checkbox(done, f"{title} ({step_type})"))
        if not steps:
            lines.append("- [ ] Inspect the task")
        content = "\n".join(lines) + "\n"
        self.write(session_id, "PLAN.md", content, workspace_id=workspace_id)
        return content

    def write_snapshot(
        self,
        session_id: str,
        *,
        task: str,
        steps: list[dict[str, Any]],
        current_step: int = 0,
        summary: str = "",
        facts: list[str] | None = None,
        decisions: list[str] | None = None,
        quota: dict[str, Any] | None = None,
        workspace_id: str | None = None,
    ) -> dict[str, str]:
        self.write_plan(
            session_id,
            task=task,
            steps=steps,
            current_step=current_step,
            summary=summary,
            workspace_id=workspace_id,
        )
        memory_lines = ["# Memory", "", f"Task: {task}", ""]
        for fact in facts or []:
            memory_lines.append(f"- {fact}")
        if not facts:
            memory_lines.append("- No stable facts yet.")
        self.write(
            session_id, "MEMORY.md", "\n".join(memory_lines) + "\n", workspace_id=workspace_id
        )

        decision_lines = ["# Decisions", ""]
        for index, item in enumerate(decisions or [], start=1):
            decision_lines.extend([f"## D-{index}", "", item, ""])
        if not decisions:
            decision_lines.append("No decisions recorded.")
        self.write(
            session_id, "DECISIONS.md", "\n".join(decision_lines) + "\n", workspace_id=workspace_id
        )

        quota_lines = ["# Quota", ""]
        for key, value in sorted((quota or {}).items()):
            quota_lines.append(f"- {key}: {value}")
        if not quota:
            quota_lines.append("- No quota snapshot yet.")
        self.write(session_id, "QUOTA.md", "\n".join(quota_lines) + "\n", workspace_id=workspace_id)
        return self.show(session_id, workspace_id=workspace_id)

    def compact(self, session_id: str, *, workspace_id: str | None = None) -> CompactReport:
        before = self.show(session_id, workspace_id=workspace_id)
        files: dict[str, str] = {}
        before_chars = sum(len(value) for value in before.values())
        for name in FILE_NAMES:
            text = before[name]
            seen: set[str] = set()
            kept: list[str] = []
            for line in text.splitlines():
                key = line.strip()
                if key and not key.startswith("#") and key in seen:
                    continue
                if key:
                    seen.add(key)
                kept.append(line)
            content = "\n".join(kept).strip() + "\n"
            self.write(session_id, name, content, workspace_id=workspace_id)
            files[name] = content
        after_chars = sum(len(value) for value in files.values())
        return CompactReport(
            session_id=session_id,
            before_chars=before_chars,
            after_chars=after_chars,
            files=files,
        )


class MemoryAgent:
    name = "memory"
    permissions = PermissionSet.of(Permission.READ_FILES, Permission.WRITE_FILES)

    def __init__(self, store: MemoryStore) -> None:
        self.store = store

    async def run(self, ctx: AgentContext) -> AgentResult:
        ctx.require(Permission.WRITE_FILES)
        steps = ctx.metadata.get("steps")
        if not isinstance(steps, list):
            steps = []
        facts = [str(item) for item in ctx.metadata.get("facts", []) if str(item)]
        decisions = [str(item) for item in ctx.metadata.get("decisions", []) if str(item)]
        quota = ctx.metadata.get("quota")
        workspace_id = ctx.metadata.get("workspace_id")
        workspace = str(workspace_id) if workspace_id else None
        snapshot = self.store.write_snapshot(
            ctx.session_id,
            task=ctx.task,
            steps=[step for step in steps if isinstance(step, dict)],
            current_step=ctx.step_index,
            summary=ctx.summary,
            facts=facts,
            decisions=decisions,
            quota=quota if isinstance(quota, dict) else None,
            workspace_id=workspace,
        )
        return AgentResult(
            agent=self.name,
            success=True,
            summary=f"updated {len(snapshot)} memory file(s)",
            data={"files": sorted(snapshot)},
        )
