"""Канал управления между Electron и backend: строки JSON через stdin и stdout.

Electron → backend: первая строка — параметры запуска, затем команда {"cmd": "shutdown"}.
Backend → Electron: одно событие ready или fatal.

Закрытие stdin означает, что Electron завершился, в том числе аварийно: операционная система
закрывает канал сама, поэтому «осиротевший» backend не остаётся работать в фоне.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from collections.abc import Callable
from typing import Any

from pydantic import ValidationError

from mexedit.core.config import LaunchConfig
from mexedit.core.errors import StartupError

log = logging.getLogger("mexedit.control")

_MAX_LINE = 64 * 1024


class ControlChannel:
    def __init__(self, read_fd: int, write_fd: int) -> None:
        # Чтение идёт мимо sys.stdin: поток, ждущий в буферизованном чтении, держит его блокировку
        # и мешает интерпретатору завершиться.
        self._read_fd = read_fd
        self._write_fd = write_fd
        self._buffer = b""

    def read_config(self) -> LaunchConfig:
        line = self._read_line()
        if line is None:
            raise StartupError("bad_launch", "параметры запуска не получены")
        try:
            return LaunchConfig.model_validate_json(line)
        except ValidationError as exc:
            # Сами значения не выводятся: среди них токен сессии.
            places = ", ".join(".".join(map(str, item["loc"])) or "?" for item in exc.errors())
            raise StartupError("bad_launch", f"неверные параметры запуска: {places}") from None

    def send(self, event: str, **data: Any) -> None:
        line = json.dumps({"event": event, **data}, ensure_ascii=True) + "\n"
        os.write(self._write_fd, line.encode("ascii"))

    def watch(self, on_shutdown: Callable[[str], None]) -> None:
        """Ждёт команды завершения или закрытия канала в фоновом потоке."""

        def loop() -> None:
            while (line := self._read_line()) is not None:
                try:
                    command = json.loads(line).get("cmd")
                except (ValueError, AttributeError):
                    log.warning("Непонятная команда управления пропущена")
                    continue
                if command == "shutdown":
                    on_shutdown("команда Electron")
                    return
                log.warning("Неизвестная команда управления: %s", command)
            on_shutdown("Electron закрыл канал")

        threading.Thread(target=loop, name="control", daemon=True).start()

    def _read_line(self) -> bytes | None:
        while b"\n" not in self._buffer:
            try:
                chunk = os.read(self._read_fd, 4096)
            except OSError:
                return None
            if not chunk or len(self._buffer) > _MAX_LINE:
                return None
            self._buffer += chunk
        line, self._buffer = self._buffer.split(b"\n", 1)
        return line
