"""Параметры запуска и расположение служебных файлов."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator


class LaunchConfig(BaseModel):
    """То, что Electron передаёт первой строкой stdin.

    Токен намеренно не передаётся через аргументы или переменные окружения: их видят другие
    процессы пользователя.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    token: SecretStr
    data_dir: Path
    videos_dir: Path | None = None
    """Замена системной папке «Видео»: нужна проверкам и разработке."""
    ffmpeg_dir: Path | None = None
    allowed_origins: tuple[str, ...] = Field(min_length=1)
    log_level: Literal["debug", "info", "warning"] = "info"

    @field_validator("token")
    @classmethod
    def _token_is_long(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < 32:
            raise ValueError("токен сессии короче 32 символов")
        return value

    @field_validator("data_dir", "videos_dir", "ffmpeg_dir")
    @classmethod
    def _path_is_absolute(cls, value: Path | None) -> Path | None:
        if value is not None and not value.is_absolute():
            raise ValueError("нужен абсолютный путь")
        return value


@dataclass(frozen=True, slots=True)
class AppPaths:
    """Служебные файлы приложения. Пользовательские папки живут отдельно, в настройках."""

    data_dir: Path

    @property
    def database(self) -> Path:
        return self.data_dir / "mexedit.db"

    @property
    def backups(self) -> Path:
        return self.data_dir / "backups"

    @property
    def covers(self) -> Path:
        return self.data_dir / "covers"

    @property
    def logs(self) -> Path:
        return self.data_dir / "logs"

    def create(self) -> None:
        for folder in (self.data_dir, self.backups, self.covers, self.logs):
            folder.mkdir(parents=True, exist_ok=True)
