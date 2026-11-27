"""Perfis de voz (nome → profile_id do VoiceStudio) e preferência de voz por usuário."""

from __future__ import annotations

import re
import sqlite3
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from rafael.core.clock import Clock, to_db
from rafael.core.errors import InputValidationError, NotFoundError
from rafael.storage.database import DatabaseAccess

TtsEngine = Literal["browser", "voicestudio"]
_NAME = re.compile(r"[a-z][a-z0-9_]{0,31}")


class VoiceSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    tts_engine: TtsEngine = "browser"
    profile_name: str | None = None


def validate_profile_name(name: str) -> str:
    if not _NAME.fullmatch(name):
        raise InputValidationError("nome de perfil inválido",
                                   public_message="Nome do perfil: letras minúsculas, "
                                   "números e _ (ex.: rafael, voz_feminina).")
    return name


class VoiceProfileRepository:
    def __init__(self, db: DatabaseAccess, clock: Clock) -> None:
        self._db = db
        self._clock = clock

    async def save_profile(self, name: str, profile_id: str) -> None:
        validate_profile_name(name)
        now = to_db(self._clock.now())
        await self._db.transaction(lambda c: c.execute(
            "INSERT INTO voice_profiles (name, profile_id, created_at) VALUES (?, ?, ?)"
            " ON CONFLICT(name) DO UPDATE SET profile_id=excluded.profile_id",
            (name, profile_id, now)))

    async def profiles(self) -> list[dict[str, Any]]:
        rows = await self._db.run(lambda c: c.execute(
            "SELECT name, profile_id, created_at FROM voice_profiles ORDER BY name").fetchall())
        return [dict(row) for row in rows]

    async def profile_id(self, name: str) -> str:
        row = await self._db.run(lambda c: c.execute(
            "SELECT profile_id FROM voice_profiles WHERE name=?", (name,)).fetchone())
        if row is None:
            raise NotFoundError(f"perfil {name}", public_message=f"Perfil de voz '{name}' não "
                                "existe. Crie com: rafael voz importar <arquivo> --nome NOME")
        return str(row["profile_id"])

    async def get_settings(self, user_id: str) -> VoiceSettings:
        row = await self._db.run(lambda c: c.execute(
            "SELECT tts_engine, profile_name FROM voice_settings WHERE user_id=?",
            (user_id,)).fetchone())
        if row is None:
            return VoiceSettings()
        return VoiceSettings(tts_engine=row["tts_engine"], profile_name=row["profile_name"])

    async def update_settings(self, user_id: str, settings: VoiceSettings) -> VoiceSettings:
        if settings.profile_name is not None:
            await self.profile_id(settings.profile_name)  # precisa existir
        now = to_db(self._clock.now())

        def write(conn: sqlite3.Connection) -> None:
            conn.execute(
                "INSERT INTO voice_settings (user_id, tts_engine, profile_name, updated_at)"
                " VALUES (?, ?, ?, ?) ON CONFLICT(user_id) DO UPDATE SET"
                " tts_engine=excluded.tts_engine, profile_name=excluded.profile_name,"
                " updated_at=excluded.updated_at",
                (user_id, settings.tts_engine, settings.profile_name, now))

        await self._db.transaction(write)
        return settings
