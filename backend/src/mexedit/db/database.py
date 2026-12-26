"""Открытие базы: проверка целостности, резервные копии, откат неудачного обновления схемы."""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import URL, Connection, Engine, create_engine, event, inspect
from sqlalchemy.exc import DatabaseError, OperationalError
from sqlalchemy.orm import Session, sessionmaker

from mexedit.core.errors import StartupError

log = logging.getLogger("mexedit.db")

MIGRATIONS = Path(__file__).parent / "migrations"
_UPGRADE_COPIES_KEPT = 5
_DAILY_COPIES_KEPT = 7
_LOCK_WAIT_S = 10


class Database:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self._sessions = sessionmaker(engine, expire_on_commit=False)

    @contextmanager
    def session(self) -> Iterator[Session]:
        """Одна единица работы: фиксируется при выходе, при исключении откатывается."""
        with self._sessions.begin() as session:
            yield session

    def close(self) -> None:
        self.engine.dispose()


def open_database(path: Path, backups: Path, *, migrations: Path = MIGRATIONS) -> Database:
    """Открывает базу и приводит схему к текущей версии. Данные при любом сбое остаются целы."""
    is_new = not path.exists() or path.stat().st_size == 0
    engine = _create_engine(path)
    try:
        with engine.connect() as connection:
            if not is_new:
                _check_integrity(connection, path)
            backup = _upgrade(connection, path, backups, migrations, is_new=is_new)
    except StartupError:
        engine.dispose()
        raise
    except OperationalError as exc:
        engine.dispose()
        raise StartupError(
            "database_unavailable", f"не удалось открыть базу: {exc.orig}", details={"path": str(path)}
        ) from exc
    except DatabaseError as exc:
        engine.dispose()
        raise _corrupted(path, str(exc.orig)) from exc
    if backup:
        log.info("Схема базы обновлена, копия прежней: %s", backup)
        _drop_old_backups(backups, "schema-*", _UPGRADE_COPIES_KEPT)
    if not is_new:
        _make_daily_copy(path, backups)
    return Database(engine)


def _create_engine(path: Path) -> Engine:
    engine = create_engine(
        URL.create("sqlite", database=str(path)),
        connect_args={"check_same_thread": False, "timeout": _LOCK_WAIT_S},
    )

    @event.listens_for(engine, "connect")
    def configure(connection: Any, _record: Any) -> None:
        with closing(connection.cursor()) as cursor:
            # SQLite по умолчанию не проверяет внешние ключи.
            cursor.execute("PRAGMA foreign_keys = ON")
            # WAL позволяет читать базу во время записи: анализ не блокирует интерфейс.
            cursor.execute("PRAGMA journal_mode = WAL")
            cursor.execute("PRAGMA synchronous = NORMAL")

    return engine


def _check_integrity(connection: Connection, path: Path) -> None:
    verdict = connection.exec_driver_sql("PRAGMA quick_check(1)").scalar()
    if verdict != "ok":
        raise _corrupted(path, str(verdict))


def _corrupted(path: Path, reason: str) -> StartupError:
    return StartupError(
        "database_corrupted", f"база повреждена: {reason}", details={"path": str(path), "reason": reason}
    )


def _upgrade(
    connection: Connection, path: Path, backups: Path, migrations: Path, *, is_new: bool
) -> Path | None:
    config = Config()
    # Процент в пути (папка «100%») ConfigParser принял бы за подстановку.
    config.set_main_option("script_location", str(migrations).replace("%", "%%"))
    config.attributes["connection"] = connection

    scripts = ScriptDirectory.from_config(config)
    head = scripts.get_current_head()
    current = MigrationContext.configure(connection).get_current_revision()
    if current == head:
        return None
    if current is None and inspect(connection).get_table_names():
        raise _corrupted(path, "нет сведений о версии схемы")
    if current is not None and current not in {script.revision for script in scripts.walk_revisions()}:
        raise StartupError(
            "database_newer",
            f"база создана более новой версией MEXEDIT (схема {current})",
            details={"path": str(path), "schema": current},
        )

    # Чтение версии уже открыло транзакцию; миграции должны начать свою.
    connection.rollback()
    backup = None if is_new else _backup(path, backups, f"schema-{current}")
    try:
        # SQLite меняет таблицу, пересоздавая её. Со включёнными ключами удаление старой удалило бы каскадом
        # и все строки, которые на неё ссылаются, поэтому связи проверяются после обновления.
        connection.exec_driver_sql("PRAGMA foreign_keys = OFF")
        command.upgrade(config, "head")
        if lost := connection.exec_driver_sql("PRAGMA foreign_key_check").first():
            raise RuntimeError(f"потеряны связи: {lost}")
        connection.commit()
        connection.exec_driver_sql("PRAGMA foreign_keys = ON")
    except Exception as exc:
        log.exception("Обновление схемы %s -> %s не удалось", current, head)
        connection.rollback()
        if backup:
            _restore(connection, backup)
        raise StartupError(
            "database_migration_failed",
            f"не удалось обновить схему базы: {exc}",
            details={"path": str(path), "backup": str(backup) if backup else None},
        ) from exc
    return backup


def _backup(path: Path, backups: Path, label: str) -> Path:
    backups.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().astimezone().strftime("%Y%m%d-%H%M%S-%f")
    target = backups / f"mexedit-{stamp}-{label}.db"
    # Недописанная копия не должна выглядеть настоящей.
    partial = target.with_suffix(".part")
    try:
        # API копирования учитывает и журнал WAL, ещё не перенесённый в базу. Обычное копирование файла — нет.
        with closing(sqlite3.connect(path)) as source, closing(sqlite3.connect(partial)) as copy:
            source.backup(copy)
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)
    return target


def _make_daily_copy(path: Path, backups: Path) -> None:
    """Раз в день, при первом запуске. Целостность базы к этому времени уже проверена."""
    today = datetime.now().astimezone().strftime("%Y%m%d")
    if any(backups.glob(f"mexedit-{today}-*-daily.db")):
        return
    try:
        log.info("Ежедневная копия базы: %s", _backup(path, backups, "daily"))
    except (OSError, sqlite3.Error) as exc:
        log.warning("Ежедневная копия базы не сделана: %s", exc)
        return
    _drop_old_backups(backups, "daily", _DAILY_COPIES_KEPT)


def _restore(connection: Connection, backup: Path) -> None:
    """Возвращает прежнее содержимое через то же API: файл базы открыт, и заменить его нельзя."""
    raw = connection.connection.driver_connection
    if not isinstance(raw, sqlite3.Connection):
        raise TypeError("ожидалось соединение sqlite3")
    with closing(sqlite3.connect(backup)) as source:
        source.backup(raw)
    log.warning("База восстановлена из копии %s", backup)


def _drop_old_backups(backups: Path, label: str, keep: int) -> None:
    for old in sorted(backups.glob(f"mexedit-*-{label}.db"))[:-keep]:
        try:
            old.unlink()
        except OSError as exc:
            log.warning("Не удалось удалить старую копию %s: %s", old, exc)
