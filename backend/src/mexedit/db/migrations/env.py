"""Среда Alembic.

Приложение передаёт готовое соединение через config.attributes. Команда разработчика
`uv run alembic revision --autogenerate` берёт адрес базы из alembic.ini.
"""

from __future__ import annotations

from typing import Any, Literal

from alembic import context
from sqlalchemy import Connection, create_engine

import mexedit.db.models  # noqa: F401 - регистрирует таблицы в метаданных
from mexedit.db.base import Base, UtcDateTime


def render_item(type_: str, obj: Any, _: Any) -> str | Literal[False]:
    """В миграциях остаются только типы SQLAlchemy, чтобы они не зависели от будущего кода."""
    if type_ == "type" and isinstance(obj, UtcDateTime):
        return "sa.DateTime()"
    return False


def migrate(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        render_as_batch=True,
        render_item=render_item,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


provided = context.config.attributes.get("connection")
if provided is not None:
    migrate(provided)
else:
    url = context.config.get_main_option("sqlalchemy.url")
    if not url:
        raise RuntimeError("в alembic.ini не задан sqlalchemy.url")
    with create_engine(url).begin() as own:
        migrate(own)
