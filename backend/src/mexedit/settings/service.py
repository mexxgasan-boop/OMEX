"""Чтение и изменение настроек. В базе лежат только отличия от стандартных значений."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Mapping
from typing import Any

from pydantic import ValidationError
from sqlalchemy import delete, select

from mexedit.core.errors import AppError
from mexedit.core.events import EventBus
from mexedit.db.database import Database
from mexedit.db.models import UserSetting
from mexedit.settings.folders import prepare_folder
from mexedit.settings.schema import SectionName, Settings

log = logging.getLogger("mexedit.settings")

Tree = dict[str, dict[str, Any]]


class SettingsInvalidError(AppError):
    """Недопустимые значения с указанием конкретных полей."""

    def __init__(self, error: ValidationError) -> None:
        super().__init__("settings_invalid", "недопустимое значение настройки", status=422)
        self.fields = [
            {
                "path": ".".join(str(part) for part in item["loc"]),
                "code": item["type"],
                "message": item["msg"],
                "params": {k: v for k, v in item.get("ctx", {}).items() if isinstance(v, str | int | float)},
            }
            for item in error.errors(include_url=False)
        ]


class SettingsService:
    def __init__(self, db: Database, defaults: Settings, events: EventBus) -> None:
        self._db = db
        self._events = events
        self._lock = threading.Lock()
        self._listeners: list[Callable[[], None]] = []
        self.defaults = defaults
        self._current = self._load()

    @property
    def current(self) -> Settings:
        return self._current

    def on_change(self, listener: Callable[[], None]) -> None:
        self._listeners.append(listener)

    def update(self, patch: Mapping[str, Mapping[str, Any]]) -> Settings:
        """Применяет частичное изменение целиком или не применяет вовсе."""
        with self._lock:
            tree = _tree(self._current)
            for section, values in patch.items():
                target = tree.setdefault(section, {})
                for name, value in values.items():
                    merged = isinstance(value, Mapping) and isinstance(target.get(name), dict)
                    target[name] = {**target[name], **value} if merged else value
            updated = self._validate(tree)
            for name, path in updated.storage:
                if path != getattr(self._current.storage, name):
                    setattr(updated.storage, name, prepare_folder(path))
            return self._apply(updated)

    def reset(self, section: SectionName | None = None) -> Settings:
        with self._lock:
            if section is None:
                updated = self.defaults.model_copy(deep=True)
            else:
                updated = self._current.model_copy(deep=True)
                setattr(updated, section, getattr(self.defaults, section).model_copy(deep=True))
            return self._apply(updated)

    def _apply(self, updated: Settings) -> Settings:
        standard, chosen = _flatten(self.defaults), _flatten(updated)
        custom = {key: value for key, value in chosen.items() if value != standard[key]}
        with self._db.session() as session:
            session.execute(delete(UserSetting).where(UserSetting.key.not_in(custom)))
            for key, value in custom.items():
                session.merge(UserSetting(key=key, value=value))
        previous, self._current = _flatten(self._current), updated
        changed = sorted(key for key, value in chosen.items() if value != previous[key])
        if changed:
            log.info("Изменены настройки: %s", ", ".join(changed))
            self._events.publish("settings.changed", updated)
            for listener in self._listeners:
                listener()
        return updated

    def _load(self) -> Settings:
        """Негодные значения (например, из другой версии) заменяются стандартными, остальные сохраняются."""
        with self._db.session() as session:
            rows = {row.key: row.value for row in session.scalars(select(UserSetting))}
        known = _flatten(self.defaults)
        for key in sorted(rows.keys() - known.keys()):
            log.warning("Неизвестная настройка %s пропущена", key)
            del rows[key]
        while True:
            tree = _tree(self.defaults)
            for key, value in rows.items():
                section, name = key.split(".", 1)
                tree[section][name] = value
            try:
                return Settings.model_validate(tree)
            except ValidationError as error:
                bad = _rows_behind(error, rows)
                if not bad:
                    raise
                for key in bad:
                    log.warning("Настройка %s сброшена: значение %r недопустимо", key, rows.pop(key))

    @staticmethod
    def _validate(tree: Tree) -> Settings:
        try:
            return Settings.model_validate(tree)
        except ValidationError as error:
            raise SettingsInvalidError(error) from error


def _tree(settings: Settings) -> Tree:
    tree: Tree = settings.model_dump(mode="json")
    return tree


def _flatten(settings: Settings) -> dict[str, Any]:
    return {
        f"{section}.{name}": value
        for section, values in _tree(settings).items()
        for name, value in values.items()
    }


def _rows_behind(error: ValidationError, rows: Mapping[str, Any]) -> set[str]:
    """Находит сохранённые строки, из-за которых набор не проходит проверку."""
    bad: set[str] = set()
    for item in error.errors():
        location = [str(part) for part in item["loc"]]
        exact = ".".join(location[:2])
        # Ошибка всего раздела (значения противоречат друг другу) указывает только на раздел.
        bad |= {exact} if exact in rows else {key for key in rows if key.startswith(location[0] + ".")}
    return bad
