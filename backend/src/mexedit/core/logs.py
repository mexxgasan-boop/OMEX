"""Журнал backend.

`backend.log` содержит всё, `errors.log` — только предупреждения и ошибки, чтобы их не искать.
Имена логгеров повторяют модули (`mexedit.twitch`, `mexedit.export` и т. д.), поэтому по строке
сразу видно, какая подсистема сообщила о проблеме.
"""

from __future__ import annotations

import logging
import re
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path
from types import TracebackType

MASK = "***"
_MAX_BYTES = 5 * 1024 * 1024
_BACKUPS = 5

# Секреты узнаются по окружению, а не только по известным значениям: так в журнал не попадёт
# и токен, о котором этот модуль не предупредили.
_PATTERNS = (
    re.compile(r"(?i)\b(bearer|oauth)([\s:]+)[\w\-.~+/]{8,}=*"),
    re.compile(
        r"(?i)([\"']?\b(?:access_token|refresh_token|id_token|client_secret|device_code|authorization|token|password)"
        r"\b[\"']?)(\s*[:=]\s*)([\"']?)(?!\*\*\*)(?!(?:bearer|oauth)\b)[^\s\"'&,;}]+"
    ),
)

_secrets: set[str] = set()
_lock = threading.Lock()


def register_secret(value: str) -> None:
    """Запоминает значение, которое нельзя выводить ни в каком виде."""
    if value:
        with _lock:
            _secrets.add(value)


def redact(text: str) -> str:
    with _lock:
        known = sorted(_secrets, key=len, reverse=True)
    for secret in known:
        text = text.replace(secret, MASK)
    text = _PATTERNS[0].sub(rf"\1\2{MASK}", text)
    return _PATTERNS[1].sub(rf"\1\2\3{MASK}", text)


class RedactingFormatter(logging.Formatter):
    """Вымарывает секреты из готовой строки, то есть и из трассировок тоже."""

    default_msec_format = "%s.%03d"

    def format(self, record: logging.LogRecord) -> str:
        return redact(super().format(record))


def setup_logging(logs_dir: Path, level: str) -> None:
    formatter = RedactingFormatter("%(asctime)s | %(levelname)-7s | %(name)s | %(message)s")
    handlers: list[logging.Handler] = []
    for name, minimum in (("backend.log", logging.NOTSET), ("errors.log", logging.WARNING)):
        handler = RotatingFileHandler(
            logs_dir / name, maxBytes=_MAX_BYTES, backupCount=_BACKUPS, encoding="utf-8", delay=True
        )
        handler.setLevel(minimum)
        handler.setFormatter(formatter)
        handlers.append(handler)

    root = logging.getLogger()
    for old in root.handlers[:]:
        root.removeHandler(old)
        old.close()
    for new in handlers:
        root.addHandler(new)
    root.setLevel(logging.INFO)
    logging.getLogger("mexedit").setLevel(level.upper())
    # Alembic на уровне INFO пишет по нескольку строк при каждом запуске.
    logging.getLogger("alembic").setLevel(logging.WARNING)
    logging.captureWarnings(True)
    _install_exception_hooks()


def _install_exception_hooks() -> None:
    log = logging.getLogger("mexedit.crash")

    def on_exception(kind: type[BaseException], value: BaseException, trace: TracebackType | None) -> None:
        log.critical("Необработанное исключение", exc_info=(kind, value, trace))

    def on_thread_exception(args: threading.ExceptHookArgs) -> None:
        if args.exc_type is SystemExit:
            return
        name = args.thread.name if args.thread else "?"
        value = args.exc_value or args.exc_type()
        log.critical(
            "Необработанное исключение в потоке %s", name, exc_info=(args.exc_type, value, args.exc_traceback)
        )

    sys.excepthook = on_exception
    threading.excepthook = on_thread_exception
