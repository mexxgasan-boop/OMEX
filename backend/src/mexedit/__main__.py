"""Точка входа: python -m mexedit. Запускается из Electron, вручную не используется."""

from __future__ import annotations

import logging
import os
import sys

from mexedit.core.control import ControlChannel
from mexedit.server import run


def main() -> None:
    # Канал управления получает собственную копию stdout, а сам stdout перенаправляется в stderr:
    # случайный print сторонней библиотеки не должен испортить протокол.
    channel = ControlChannel(read_fd=0, write_fd=os.dup(1))
    os.dup2(2, 1)
    code = run(channel)
    logging.shutdown()
    sys.stderr.flush()
    # Поток канала управления ждёт в системном вызове чтения; обычное завершение могло бы его ждать.
    os._exit(code)


if __name__ == "__main__":
    main()
