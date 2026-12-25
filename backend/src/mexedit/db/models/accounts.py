"""Настройки пользователя и подключённый Twitch."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from mexedit.db.base import Base, JsonList, Timestamps, utcnow


class UserSetting(Base):
    """Одна настройка — одна строка. Хранятся только значения, отличные от стандартных."""

    __tablename__ = "user_settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class TwitchAccount(Timestamps, Base):
    __tablename__ = "twitch_accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    twitch_user_id: Mapped[str] = mapped_column(String(32), unique=True)
    login: Mapped[str] = mapped_column(String(64))
    display_name: Mapped[str] = mapped_column(String(64))
    avatar_url: Mapped[str | None]
    scopes: Mapped[JsonList] = mapped_column(default=list)
    protected_tokens: Mapped[bytes] = mapped_column(LargeBinary)
    """Токены только в зашифрованном виде (Windows DPAPI). Открытый текст сюда писать нельзя."""
    token_expires_at: Mapped[datetime | None]
