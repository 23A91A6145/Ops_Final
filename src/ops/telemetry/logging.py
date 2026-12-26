from __future__ import annotations

import json
import re
import sys
from datetime import UTC, datetime
from typing import Any

_SECRET_KEY = re.compile(r"(api[_-]?key|token|password|secret|authorization|cookie)", re.I)


class StructuredLogger:
    def __init__(self, *, name: str = "ops", request_id: str | None = None) -> None:
        self.name = name
        self.request_id = request_id

    def child(self, request_id: str) -> StructuredLogger:
        return StructuredLogger(name=self.name, request_id=request_id)

    def log(self, level: str, event: str, **fields: Any) -> None:
        record: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": level.upper(),
            "logger": self.name,
            "event": event,
            "fields": self.redact(fields),
        }
        if self.request_id:
            record["request_id"] = self.request_id
        print(json.dumps(record, separators=(",", ":")), file=sys.stderr, flush=True)

    def info(self, event: str, **fields: Any) -> None:
        self.log("info", event, **fields)

    def warning(self, event: str, **fields: Any) -> None:
        self.log("warning", event, **fields)

    def error(self, event: str, **fields: Any) -> None:
        self.log("error", event, **fields)

    def redact(self, value: Any) -> Any:
        if isinstance(value, dict):
            return {
                str(key): "[REDACTED]" if _SECRET_KEY.search(str(key)) else self.redact(item)
                for key, item in value.items()
            }
        if isinstance(value, (list, tuple)):
            return [self.redact(item) for item in value]
        if isinstance(value, str):
            return value.replace("\r", "\\r").replace("\n", "\\n")
        return value
