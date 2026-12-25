"""Ошибки приложения.

У каждой ошибки есть машинный код: интерфейс переводит его на язык пользователя,
а текст исключения остаётся для журнала и как запасной вариант.
"""

from __future__ import annotations

from collections.abc import Mapping

Details = Mapping[str, str | int | float | bool | None]


class AppError(Exception):
    """Ожидаемая ошибка, о которой нужно внятно сообщить пользователю."""

    def __init__(self, code: str, message: str, *, status: int = 400, details: Details | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.details: dict[str, str | int | float | bool | None] = dict(details or {})


class StartupError(AppError):
    """Backend не может начать работу. Код уходит в Electron, а оттуда — на экран."""
