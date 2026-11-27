"""Modelos da memória pessoal."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

MAX_MEMORY_CHARS = 500
MAX_MEMORIES_PER_USER = 200
DEFAULT_RETENTION_DAYS = 365


class MemoryCategory(StrEnum):
    PREFERENCE = "preference"
    FACT = "fact"
    PERSON = "person"
    ROUTINE = "routine"
    OTHER = "other"


CATEGORY_LABELS = {
    MemoryCategory.PREFERENCE: "preferência",
    MemoryCategory.FACT: "fato",
    MemoryCategory.PERSON: "pessoa",
    MemoryCategory.ROUTINE: "rotina",
    MemoryCategory.OTHER: "outro",
}


class MemorySettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    enabled: bool = False
    retention_days: int = Field(default=DEFAULT_RETENTION_DAYS, ge=1, le=3650)
    allow_remote: bool = False


class MemoryItem(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    category: MemoryCategory
    content: str
    source: str
    created_at: datetime
    updated_at: datetime


class MemoryHistoryEntry(BaseModel):
    model_config = ConfigDict(frozen=True)

    action: str
    actor: str
    memory_id: str | None
    category: str | None
    content_fp: str | None
    ts: datetime
