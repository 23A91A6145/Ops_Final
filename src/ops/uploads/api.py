"""JSON upload request models for the local gateway."""

from __future__ import annotations

import base64
import binascii
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ops.uploads.extract import UploadItem


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UploadFileItem(StrictModel):
    name: str
    content_base64: str
    media_type: str | None = None

    @field_validator("name")
    @classmethod
    def name_not_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("name must not be empty")
        return value

    def decode(self) -> bytes:
        try:
            return base64.b64decode(self.content_base64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError(f"invalid base64 for {self.name}") from exc


class UploadRequest(StrictModel):
    session_id: str | None = None
    files: list[UploadFileItem] = Field(default_factory=list, max_length=2000)

    def as_items(self) -> list[UploadItem]:
        return [
            UploadItem(name=item.name, data=item.decode(), media_type=item.media_type)
            for item in self.files
        ]


class UploadResponse(StrictModel):
    manifest: dict[str, Any]
