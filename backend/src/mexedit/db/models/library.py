"""Библиотека материалов и шаблоны оформления."""

from __future__ import annotations

import enum

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from mexedit.db.base import Base, JsonDict, Timestamps, enum_type


class AssetKind(enum.StrEnum):
    EMBLEM = "emblem"
    IMAGE = "image"
    SOUND = "sound"
    MUSIC = "music"
    FONT = "font"


class Asset(Timestamps, Base):
    __tablename__ = "asset_library"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[AssetKind] = mapped_column(enum_type(AssetKind), index=True)
    category: Mapped[str | None] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(200))
    path: Mapped[str] = mapped_column(unique=True)
    is_builtin: Mapped[bool] = mapped_column(default=False)
    is_favorite: Mapped[bool] = mapped_column(default=False)
    width: Mapped[int | None]
    height: Mapped[int | None]


class Template(Timestamps, Base):
    """Сохранённый макет: расположение камеры и игры, стиль субтитров, эмблемы."""

    __tablename__ = "templates"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    layout: Mapped[JsonDict] = mapped_column(default=dict)
    is_builtin: Mapped[bool] = mapped_column(default=False)
